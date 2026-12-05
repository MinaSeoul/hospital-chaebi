"""AI layout for preparation cards: splitting, grouping, group titles, emoji and keywords only.

The model never rewrites instruction text. It cuts each instruction into consecutive pieces (one action per
piece), decides which pieces belong in one box, a short title and representative emoji for that box, an
optional emoji for each piece that differs from the box emoji (with a red X when it forbids something), the
keywords to colour, and whether a piece is only an explanation with nothing for the patient to do.
Piece text is always sliced from the source, never taken from the model. Keywords are kept only when they
appear verbatim. A layout that fails validation is rejected so the app falls back to grouping by category.
"""
import hashlib
import json
import os
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass, replace

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI

MAX_ITEMS = 40
MAX_TEXT_CHARS = 1200
MAX_TITLE_CHARS = 12
MAX_SEGMENTS = 8
MAX_KEYWORDS = 2
MAX_KEYWORD_CHARS = 12
# 칠한 글자가 문장의 이 비율을 넘으면 강조가 강조 구실을 못 하므로 뒤의 키워드는 버린다.
MAX_KEYWORD_SHARE = 0.3
CACHE_MAX_ITEMS = 500

# 고를 수 있는 이모지. 이 밖의 값은 받지 않는다.
EMOJI = [
    '🍚', '💧', '💊', '💉', '🪪', '💳', '📄', '💿', '👓', '🦷', '🧑‍🤝‍🧑', '🚗', '🚭', '🍺', '💄', '💍',
    '🛁', '👕', '🧴', '📱', '💰', '😷', '🤰', '🤧', '🩸', '🏥', '⏰', '📍', '📞', '👩‍⚕️', '🛏️', '🚶',
    '🏠', '🩹', '🧊', '🎒', '⚠️', '📌', '🚻', '🦽',
]
# 약에는 X를 붙이지 않는다. ‘임의로 중단하지 마세요’를 ‘먹지 마세요’로 잘못 읽을 수 있다.
NEVER_PROHIBITED = {'💊', '💉', '👩‍⚕️', '⚠️', '📌', '📞', '🏥', '⏰', '📍'}
# 제목에 숫자를 쓰지 않는다. 날짜·시각·용량은 원문 본문에서만 보여 준다.
TITLE_PATTERN = re.compile(r'^[가-힣·\s/()]+$')
# 금지·중단·제거·필수가 들어 있는 조각은 ‘설명’으로 낮춰 보이지 않게 한다.
MUST_ACT = re.compile(r'마세요|마십시오|말아|금지|금식|금주|금연|중단|중지|제거|지우|빼|삼가|반드시|꼭|필수|지참')

SYSTEM_PROMPT = """너는 병원 검사·수술·진료 준비 안내문 목록을 고령 환자가 한눈에 보도록 화면에 배치하는 도우미다.
안내 문장은 절대 바꾸거나 다시 쓰지 않는다. 너는 자를 곳, 묶음, 묶음 제목, 이모지, 강조할 키워드, 설명·준비물 여부만 정한다.

1. 조각(items.segments): 안내 하나에 환자가 할 일이 여러 개 섞여 있으면, 할 일 하나마다 한 조각이 되도록 원문을 순서대로 자른다.
   - 조각의 text는 원문을 그대로 복사한 연속된 부분이다. 모든 조각을 순서대로 이어 붙이면 원문과 글자 하나 다르지 않아야 한다.
   - 문장 끝(‘…세요.’, ‘…니다.’)에서 자르는 것이 기본이다. 한 문장 안에서는 ‘수술복으로 갈아입고 목걸이…제거하여’처럼
     전혀 다른 일(옷 갈아입기와 장신구 빼기)이 이어질 때만 ‘…고’ 뒤에서 자른다. 낱말 가운데서 자르지 않는다.
   - 할 일이 하나뿐이면 조각 하나(원문 전체)로 둔다. ‘설명을 듣고 동의서를 확인합니다’, ‘장소에서 대기하시고 연락이 가능하도록’처럼
     한 흐름의 일이나 같은 행동의 이유·예외는 자르지 않는다.
   - 예: ‘2. 수술 당일 (12 월 4 일 금요일) 수술복으로 갈아입고 목걸이, 반지, 귀걸이, 틀니, 안경, 보청기 등은 제거하여 보호자에게 맡겨주세요. 화장과 매니큐어도 제거해 주세요.’
     → [‘2. 수술 당일 (12 월 4 일 금요일) 수술복으로 갈아입고 ’, ‘목걸이, 반지, 귀걸이, 틀니, 안경, 보청기 등은 제거하여 보호자에게 맡겨주세요. ’, ‘화장과 매니큐어도 제거해 주세요.’]
   - 조각 id는 ‘안내id#번호’(0부터)다. 예: 안내 c3의 조각은 c3#0, c3#1, c3#2.
2. 설명(info): 환자가 따로 할 일이 없는 설명·절차 소개면 true. 예: ‘수술실 이동 전 환자 확인 및 수술 부위 확인을 진행합니다.’,
   ‘수술 후 회복실을 거쳐 상태에 따라 병실로 이동합니다.’ 해야 할 일·하지 말 일이 있으면 false.
3. 묶음(groups): 같은 주제의 조각을 한 상자로 묶는다. 주어진 category는 참고만 하고 조각의 실제 뜻으로 판단한다.
   - 한 안내에서 나온 조각이라도 주제가 다르면 다른 묶음에 넣을 수 있다(예: 수술복 → 수술 당일 준비, 화장 제거 → 주의사항).
   - ‘금식 시작 시간, 당일 약 복용 등은 환자별로 다를 수 있으므로 담당 의료진의 별도 안내를 확인해 주십시오’는 약 안내가 아니라 ‘의료진 확인’ 안내다.
   - 접수·도착 안내가 여러 개면 한 묶음이다. 금식 전날·당일 안내도 한 묶음이다. 설명 조각은 ‘수술 진행’처럼 설명끼리 묶는다.
   - 모든 조각 id는 정확히 한 묶음에 한 번만 넣는다. 묶음 안 순서는 원문 순서를 따른다.
   - 묶음은 환자가 챙길 순서(접수·도착, 금식, 복약, 준비물, 당일 준비, 주의사항, 그 밖, 설명)로 놓는다.
4. 묶음 제목(title): 한국어 2~10자. 숫자·날짜·시각을 쓰지 않는다.
   예: 접수·도착, 금식, 복약, 준비물, 수술 당일 준비, 주의사항, 보호자 안내, 의료진 확인, 수술 진행.
5. 묶음 이모지(groups.emoji): 그 묶음을 대표하는 이모지 하나. 상자 맨 위 제목 옆에 한 번만 보인다.
   묶음마다 서로 다른 이모지를 쓴다(두 상자가 같은 이모지면 구분이 안 된다).
   예: 접수·도착 🏥, 금식 🍚(prohibited true), 복약 💊, 준비물 🎒, 수술 당일 준비 👕, 주의사항 ⚠️, 보호자 안내 🧑‍🤝‍🧑,
       의료진 확인 👩‍⚕️, 수술 진행 🛏️, 수술 후 안내 🩹.
6. 조각 이모지(segments.emoji): 그 조각의 핵심 대상이 묶음 이모지와 ‘다르고’ 딱 맞는 이모지가 있을 때만 고른다.
   묶음 이모지와 같아지거나 딱 맞는 것이 없으면 빈 문자열 ""로 둔다. 같은 이모지가 줄마다 반복되면 안 된다.
   예: 준비물(🎒) 안의 ‘신분증 지참’ 🪪, ‘복용하시는 약 가져오세요’ 💊. 접수·도착(🏥) 안의 ‘30분 전까지 도착’ ⏰, ‘원무과에서 접수’ "".
       주의사항(⚠️) 안의 ‘화장과 매니큐어도 제거해 주세요’ 💄, ‘목걸이, 반지 … 제거하여’ 💍, ‘금주하십시오’ 🍺. 수술복 갈아입기 👕.
7. 금지 표시(prohibited): 그 이모지의 대상을 ‘하지 말라·빼라·지우라’는 조각일 때만 true.
   예: 금식 🍚, 금주 🍺, 화장·매니큐어 제거 💄, 장신구 제거 💍, 운전하지 마세요 🚗. 약(💊 💉)은 언제나 false. 이모지가 ""이면 false.
8. 키워드(segments.keywords): 병원 안내문을 읽는 환자가 ‘놓치면 위험하거나 일을 그르치는’ 낱말만 조각마다 0~2개 고른다.
   화면에서 로즈색으로 칠해진다. 많이 칠할수록 아무것도 눈에 띄지 않으므로, 대부분의 조각은 0~1개면 충분하다.
   - 조각 text에 있는 글자를 띄어쓰기까지 ‘그대로’ 복사한다. 하나에 2~8글자. 구절·문장·괄호 속 날짜 전체를 고르지 않는다.
   - 설명 조각(info true)은 고르지 않는다.
   - 고를 것: 언제(‘수술 전날’, ‘수술 당일’, ‘30분 전까지’), 하지 말 것·뺄 것(‘금식’, ‘중단’, ‘제거’, ‘금주’), 꼭 챙길 물건(‘신분증’).
   - 고르지 말 것: 장소·사람·흔한 행동(‘병실’, ‘대기’, ‘장소’, ‘연락’, ‘보호자’, ‘직원의 도움’, ‘준비사항’), 어미(‘해 주십시오’).
9. 준비물(segments.bring): 환자가 병원에 ‘가져갈 물건’을 챙기라는 조각만 true. 화면에서 이 조각에만 체크칸이 생긴다.
   - true 예: ‘신분증을 지참하세요’, ‘복용하시는 약을 가져오세요’, ‘약 봉투·처방전을 챙겨 오세요’, ‘슬리퍼, 세면도구를 준비하세요’, ‘검사 결과지를 가져오세요’.
   - false 예: 금식, 약 복용·중단, 도착·접수, 수술복 갈아입기, 장신구·화장 제거, 동의서·안내문 확인, 보호자 대기, 설명 조각.
   - 준비물 조각은 되도록 ‘준비물’(🎒) 묶음에 모은다.
"""

_SEGMENT_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['text', 'emoji', 'prohibited', 'keywords', 'info', 'bring'],
    'properties': {
        'text': {'type': 'string'},
        'emoji': {'type': 'string', 'enum': ['', *EMOJI]},
        'prohibited': {'type': 'boolean'},
        'keywords': {'type': 'array', 'items': {'type': 'string'}},
        'info': {'type': 'boolean'},
        'bring': {'type': 'boolean'},
    },
}

OUTPUT_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['groups', 'items'],
    'properties': {
        'groups': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False,
            'required': ['title', 'emoji', 'prohibited', 'item_ids'],
            'properties': {
                'title': {'type': 'string'},
                'emoji': {'type': 'string', 'enum': EMOJI},
                'prohibited': {'type': 'boolean'},
                'item_ids': {'type': 'array', 'items': {'type': 'string'}},
            },
        }},
        'items': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False,
            'required': ['id', 'segments'],
            'properties': {
                'id': {'type': 'string'},
                'segments': {'type': 'array', 'items': _SEGMENT_SCHEMA},
            },
        }},
    },
}


@dataclass(frozen=True)
class LayoutItem:
    id: str
    category: str
    text: str
    condition: str | None = None


@dataclass(frozen=True)
class LayoutMark:
    emoji: str
    prohibited: bool


@dataclass(frozen=True)
class UnitLayout:
    """화면 한 줄. 안내 하나를 자른 조각(자르지 않았으면 안내 전체)."""
    item_id: str
    index: int
    count: int
    # 원문에서 잘라 낸 글자 그대로(모델이 보낸 글자를 쓰지 않는다)
    text: str
    # 묶음 이모지와 다른 조각 이모지. 없으면 None
    mark: LayoutMark | None
    # 원문에 글자 그대로 있는 키워드만
    keywords: tuple[str, ...]
    # 환자가 할 일이 없는 설명
    info: bool
    # 병원에 가져갈 물건(준비물). 이 조각에만 체크칸을 둔다
    bring: bool = False


@dataclass(frozen=True)
class LayoutGroup:
    title: str
    emoji: str
    prohibited: bool
    # 조각 id(‘안내id#번호’)
    item_ids: tuple[str, ...]


@dataclass(frozen=True)
class Layout:
    groups: tuple[LayoutGroup, ...]
    units: dict[str, UnitLayout]


class GuideLayoutError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def _mark(emoji, prohibited) -> LayoutMark | None:
    if emoji not in EMOJI or not isinstance(prohibited, bool):
        return None
    return LayoutMark(emoji, prohibited and emoji not in NEVER_PROHIBITED)


def _keywords(text: str, raw) -> tuple[str, ...]:
    """원문에 글자 그대로 있는 키워드만 남긴다. 어긋난 키워드는 버리고 배치 전체는 살린다."""
    if not isinstance(raw, list):
        return ()
    kept: list[str] = []
    budget = max(MAX_KEYWORD_CHARS, len(text) * MAX_KEYWORD_SHARE)
    for word in raw:
        if (isinstance(word, str) and word.strip() and len(word) <= MAX_KEYWORD_CHARS
                and word in text and word != text and word not in kept and len(kept) < MAX_KEYWORDS
                and sum(map(len, kept)) + len(word) <= budget):
            kept.append(word)
    return tuple(kept)


def _squash(text: str) -> str:
    return re.sub(r'\s+', '', text)


def slice_segments(source: str, pieces: list) -> list[str] | None:
    """모델이 자른 조각을 원문에서 다시 잘라 낸다. 이어 붙인 글이 원문과 다르면 None(자르지 않는다).

    공백 차이는 허용하되, 돌려주는 조각은 언제나 원문의 글자 그대로다.
    """
    if not pieces or any(not isinstance(p, str) or not _squash(p) for p in pieces):
        return None
    if _squash(''.join(pieces)) != _squash(source):
        return None
    out: list[str] = []
    at = 0
    for piece in pieces:
        need = len(_squash(piece))
        start = at
        while need:
            if not source[at].isspace():
                need -= 1
            at += 1
        out.append(source[start:at].strip())
    return out


def validate_layout(items: list[LayoutItem], answer: dict) -> Layout | None:
    """모델 답을 검사한다. 묶음이 어긋나면 None(앱은 종류별 묶음으로 보여 준다).

    한 안내의 조각이 원문과 맞지 않으면 그 안내만 자르지 않고, 처음 나온 묶음 자리에 통째로 둔다.
    """
    by_id = {item.id: item for item in items}
    order = {item.id: index for index, item in enumerate(items)}
    try:
        raw_groups, raw_items = answer['groups'], answer['items']
    except (KeyError, TypeError):
        return None
    if not isinstance(raw_groups, list) or not isinstance(raw_items, list) or not raw_groups:
        return None

    units: dict[str, UnitLayout] = {}
    done_items: set[str] = set()
    collapsed: set[str] = set()
    for row in raw_items:
        if not isinstance(row, dict) or row.get('id') not in by_id or row['id'] in done_items:
            return None
        item = by_id[row['id']]
        done_items.add(item.id)
        segments = row.get('segments')
        if not isinstance(segments, list) or not segments or not all(isinstance(g, dict) for g in segments):
            return None
        texts = slice_segments(item.text, [g.get('text') for g in segments]) if len(segments) <= MAX_SEGMENTS else None
        if texts is None:
            # 자른 곳이 원문과 맞지 않으면 자르지 않는다. 키워드는 원문 전체에서 다시 확인한다.
            collapsed.add(item.id)
            texts = [item.text.strip()]
            segments = [{**segments[0], 'keywords': [k for g in segments for k in (g.get('keywords') or [])],
                         'info': False, 'bring': any(g.get('bring') is True for g in segments)}]
        for index, (segment, text) in enumerate(zip(segments, texts)):
            emoji, prohibited = segment.get('emoji'), segment.get('prohibited')
            mark = None if emoji == '' else _mark(emoji, prohibited)
            if emoji != '' and mark is None:
                return None
            info = segment.get('info') is True and not MUST_ACT.search(text)
            keywords = () if info else _keywords(text, segment.get('keywords'))
            bring = segment.get('bring') is True and not info
            units[f'{item.id}#{index}'] = UnitLayout(item.id, index, len(texts), text, mark, keywords, info, bring)
    if done_items != set(by_id):
        return None

    def unit_key(unit_id: str):
        unit = units[unit_id]
        return order[unit.item_id], unit.index

    seen: set[str] = set()
    groups: list[LayoutGroup] = []
    for group in raw_groups:
        if not isinstance(group, dict):
            return None
        title = group.get('title')
        ids = group.get('item_ids')
        mark = _mark(group.get('emoji'), group.get('prohibited'))
        if (not isinstance(title, str) or not isinstance(ids, list) or mark is None
                or not title.strip() or len(title.strip()) > MAX_TITLE_CHARS or not TITLE_PATTERN.match(title.strip())):
            return None
        kept: list[str] = []
        for unit_id in ids:
            if not isinstance(unit_id, str):
                return None
            item_id = unit_id.split('#', 1)[0]
            if item_id in collapsed:
                # 자르지 않은 안내는 처음 나온 묶음에만 둔다.
                unit_id = f'{item_id}#0'
                if unit_id in seen or unit_id in kept:
                    continue
            if unit_id not in units or unit_id in seen or unit_id in kept:
                return None
            kept.append(unit_id)
        if not kept:
            continue
        seen.update(kept)
        # 묶음 안의 순서는 원래 안내 순서를 지킨다(전날 → 당일).
        groups.append(LayoutGroup(title.strip(), mark.emoji, mark.prohibited, tuple(sorted(kept, key=unit_key))))
    if not groups or seen != set(units):
        return None
    # 묶음 제목과 같은 이모지는 줄마다 되풀이하지 않는다.
    for group in groups:
        for unit_id in group.item_ids:
            unit = units[unit_id]
            if unit.mark and unit.mark.emoji == group.emoji:
                units[unit_id] = replace(unit, mark=None)
    return Layout(tuple(groups), units)


class _Cache:
    def __init__(self, max_items: int):
        self.max_items = max_items
        self.items: OrderedDict[str, Layout | None] = OrderedDict()
        self.lock = threading.Lock()

    @staticmethod
    def key(items: list[LayoutItem]) -> str:
        raw = json.dumps([[i.id, i.category, i.text, i.condition] for i in items], ensure_ascii=False)
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()

    def get(self, key: str) -> tuple[bool, Layout | None]:
        with self.lock:
            if key not in self.items:
                return False, None
            self.items.move_to_end(key)
            return True, self.items[key]

    def put(self, key: str, value: Layout | None) -> None:
        with self.lock:
            self.items[key] = value
            self.items.move_to_end(key)
            while len(self.items) > self.max_items:
                self.items.popitem(last=False)

    def clear(self) -> None:
        with self.lock:
            self.items.clear()


cache = _Cache(CACHE_MAX_ITEMS)


def deployment_name() -> str:
    for name in ('AZURE_OPENAI_LAYOUT_DEPLOYMENT', 'AZURE_OPENAI_PLAIN_DEPLOYMENT', 'AZURE_OPENAI_DEPLOYMENT'):
        value = os.environ.get(name, '').strip()
        if value:
            return value
    raise GuideLayoutError(503, 'layout_not_configured', '안내 배치 기능이 아직 설정되지 않았어요.')


def create_client() -> OpenAI:
    endpoint = os.environ.get('AZURE_OPENAI_ENDPOINT', '').rstrip('/')
    key = os.environ.get('AZURE_OPENAI_KEY', '')
    if not endpoint or not key:
        raise GuideLayoutError(503, 'layout_not_configured', '안내 배치 기능이 아직 설정되지 않았어요.')
    base_url = endpoint + '/' if endpoint.endswith('/openai/v1') else endpoint + '/openai/v1/'
    # 조각 글자까지 받아야 해서 쉬운 말보다 오래 걸릴 수 있다.
    return OpenAI(api_key=key, base_url=base_url, max_retries=0,
                  timeout=float(os.environ.get('LAYOUT_TIMEOUT_SECONDS', '45')))


def validate_request(items: list[LayoutItem]) -> None:
    if not items:
        raise GuideLayoutError(400, 'layout_items_required', '배치할 안내를 한 개 이상 보내 주세요.')
    if len(items) > MAX_ITEMS:
        raise GuideLayoutError(400, 'layout_too_many_items', f'안내는 한 번에 {MAX_ITEMS}개까지 보낼 수 있어요.')
    if len({item.id for item in items}) != len(items):
        raise GuideLayoutError(400, 'layout_duplicate_id', '안내 ID가 겹치지 않게 보내 주세요.')
    for item in items:
        if not item.text.strip() or len(item.text) + len(item.condition or '') > MAX_TEXT_CHARS:
            raise GuideLayoutError(400, 'layout_text_invalid', f'안내 문장은 1~{MAX_TEXT_CHARS}자여야 해요.')


def _ask_model(items: list[LayoutItem], client: OpenAI) -> dict:
    payload = [{'id': i.id, 'category': i.category, 'text': i.text, 'condition': i.condition} for i in items]
    options = {}
    effort = os.environ.get('LAYOUT_REASONING_EFFORT', os.environ.get('PLAIN_REASONING_EFFORT', '')).strip()
    if effort:
        options['reasoning_effort'] = effort
    try:
        response = client.chat.completions.create(
            **options,
            model=deployment_name(),
            messages=[{'role': 'system', 'content': SYSTEM_PROMPT},
                      {'role': 'user', 'content': json.dumps({'items': payload}, ensure_ascii=False)}],
            response_format={'type': 'json_schema',
                             'json_schema': {'name': 'guide_layout', 'strict': True, 'schema': OUTPUT_SCHEMA}},
        )
    except APITimeoutError:
        raise GuideLayoutError(504, 'layout_timeout', '안내를 배치하는 데 시간이 오래 걸려요.') from None
    except (APIConnectionError, APIError):
        raise GuideLayoutError(503, 'layout_unavailable', '지금은 안내를 배치할 수 없어요.') from None
    try:
        answer = json.loads(response.choices[0].message.content or '')
    except (TypeError, ValueError, IndexError):
        raise GuideLayoutError(502, 'layout_invalid_response', '안내 배치를 받지 못했어요.') from None
    if not isinstance(answer, dict):
        raise GuideLayoutError(502, 'layout_invalid_response', '안내 배치를 받지 못했어요.')
    return answer


def arrange(items: list[LayoutItem], client: OpenAI | None = None) -> tuple[Layout | None, bool]:
    """(배치, 캐시 사용 여부). 검사에 실패한 배치는 None으로 돌려준다."""
    validate_request(items)
    key = cache.key(items)
    hit, layout = cache.get(key)
    if hit:
        return layout, True
    layout = validate_layout(items, _ask_model(items, client or create_client()))
    # 검사에 실패한 답은 저장하지 않는다. 다음에 화면을 열면 다시 물어본다.
    if layout is not None:
        cache.put(key, layout)
    return layout, False
