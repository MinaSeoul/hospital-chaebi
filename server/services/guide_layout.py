"""AI layout for preparation cards: grouping, group titles and emoji only.

The model never rewrites instruction text. It decides which instructions belong in one box, a short
title for that box, and an emoji for the box and for each instruction (with a red X when the instruction
forbids something). Anything that fails validation is rejected so the app falls back to grouping by category.
"""
import hashlib
import json
import os
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI

MAX_ITEMS = 40
MAX_TEXT_CHARS = 1200
MAX_TITLE_CHARS = 12
CACHE_MAX_ITEMS = 500

# 고를 수 있는 이모지. 이 밖의 값은 받지 않는다.
EMOJI = [
    '🍚', '💧', '💊', '💉', '🪪', '💳', '📄', '💿', '👓', '🦷', '🧑‍🤝‍🧑', '🚗', '🚭', '🍺', '💄', '💍',
    '🛁', '👕', '🧴', '📱', '💰', '😷', '🤰', '🤧', '🩸', '🏥', '⏰', '📍', '📞', '👩‍⚕️', '🛏️', '🚶',
    '🏠', '🩹', '🧊', '🎒', '⚠️', '📌',
]
# 약에는 X를 붙이지 않는다. ‘임의로 중단하지 마세요’를 ‘먹지 마세요’로 잘못 읽을 수 있다.
NEVER_PROHIBITED = {'💊', '💉', '👩‍⚕️', '⚠️', '📌', '📞', '🏥', '⏰', '📍'}
# 제목에 숫자를 쓰지 않는다. 날짜·시각·용량은 원문 본문에서만 보여 준다.
TITLE_PATTERN = re.compile(r'^[가-힣·\s/()]+$')

SYSTEM_PROMPT = """너는 병원 준비 안내 목록을 고령 환자가 한눈에 보도록 화면에 배치하는 도우미다.
안내 문장은 절대 바꾸거나 다시 쓰지 않는다. 너는 묶음, 묶음 제목, 이모지만 정한다.

1. 묶음(groups): 같은 주제의 안내를 한 상자로 묶는다. 주어진 category는 참고만 하고 문장의 실제 뜻으로 판단한다.
   - 예: ‘금식 시작 시간, 당일 약 복용 등은 환자별로 다를 수 있으므로 담당 의료진의 별도 안내를 확인해 주십시오’는
     약 안내가 아니라 ‘의료진에게 확인’하라는 안내다.
   - 접수·도착 안내가 여러 개면 한 묶음이다. 금식 전날·당일 안내도 한 묶음이다.
   - 모든 id는 정확히 한 묶음에 한 번만 넣는다. 묶음 안 순서는 입력 순서를 따른다.
   - 묶음은 환자가 챙길 순서(접수·도착, 금식, 복약, 준비물, 주의사항, 그 밖)로 놓는다.
2. 묶음 제목(title): 한국어 2~10자. 숫자·날짜·시각을 쓰지 않는다. 예: 접수·도착, 금식, 복약, 준비물, 주의사항, 의료진 확인.
3. 이모지(emoji): 주어진 목록에서만 고른다. 문장의 핵심 대상에 맞춘다(신분증 🪪, 보험증 💳, 보호자 동반 🧑‍🤝‍🧑, 의료진 확인 👩‍⚕️, 금식 🍚).
4. 금지 표시(prohibited): 그 안내가 이모지의 대상을 ‘하지 말라·빼라·지우라’고 할 때만 true.
   예: 금식 🍚 true, 금주 🍺 true, 화장·매니큐어를 지우고 오세요 💄 true, 운전하지 마세요 🚗 true.
   허용하거나 가져오라는 안내는 false. 약(💊 💉)은 언제나 false.
"""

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
            'required': ['id', 'emoji', 'prohibited'],
            'properties': {
                'id': {'type': 'string'},
                'emoji': {'type': 'string', 'enum': EMOJI},
                'prohibited': {'type': 'boolean'},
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
class LayoutGroup:
    title: str
    emoji: str
    prohibited: bool
    item_ids: tuple[str, ...]


@dataclass(frozen=True)
class Layout:
    groups: tuple[LayoutGroup, ...]
    items: dict[str, LayoutMark]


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


def validate_layout(items: list[LayoutItem], answer: dict) -> Layout | None:
    """모델 답을 검사한다. 하나라도 어긋나면 None(앱은 종류별 묶음으로 보여 준다)."""
    order = {item.id: index for index, item in enumerate(items)}
    try:
        raw_groups, raw_items = answer['groups'], answer['items']
    except (KeyError, TypeError):
        return None
    if not isinstance(raw_groups, list) or not isinstance(raw_items, list) or not raw_groups:
        return None
    seen: set[str] = set()
    groups: list[LayoutGroup] = []
    for group in raw_groups:
        if not isinstance(group, dict):
            return None
        title = group.get('title')
        ids = group.get('item_ids')
        mark = _mark(group.get('emoji'), group.get('prohibited'))
        if (not isinstance(title, str) or not isinstance(ids, list) or mark is None or not ids
                or not title.strip() or len(title.strip()) > MAX_TITLE_CHARS or not TITLE_PATTERN.match(title.strip())):
            return None
        if any(not isinstance(i, str) or i not in order or i in seen for i in ids):
            return None
        seen.update(ids)
        # 묶음 안의 순서는 원래 안내 순서를 지킨다(전날 → 당일).
        groups.append(LayoutGroup(title.strip(), mark.emoji, mark.prohibited, tuple(sorted(ids, key=order.__getitem__))))
    if seen != set(order):
        return None
    marks: dict[str, LayoutMark] = {}
    for row in raw_items:
        if not isinstance(row, dict) or row.get('id') not in order or row['id'] in marks:
            return None
        mark = _mark(row.get('emoji'), row.get('prohibited'))
        if mark is None:
            return None
        marks[row['id']] = mark
    if set(marks) != set(order):
        return None
    return Layout(tuple(groups), marks)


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
    return OpenAI(api_key=key, base_url=base_url, max_retries=0,
                  timeout=float(os.environ.get('LAYOUT_TIMEOUT_SECONDS', '20')))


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
