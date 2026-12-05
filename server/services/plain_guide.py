import hashlib
import json
import os
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from openai import APIConnectionError, APIError, APITimeoutError, OpenAI

MAX_ITEMS = 30
MAX_TEXT_CHARS = 600
MAX_TERMS = 10
CACHE_MAX_ITEMS = 500

_NUMBER = re.compile(r'\d+(?:[.:]\d+)?')
_SPACES = re.compile(r'\s+')
# 앱 tidyText.ts의 MARKS와 같은 기호를 쓴다.
_LIST_MARK = re.compile(r'^[\s■□●○◆◇▶▷►★☆※•·✓✔√☞⊙←→➔↳*\-]*(?:\d{1,2}[.)](?!\d))?\s*')
# 줄 맨 앞이 아닌 곳의 목록 번호. "소변을 보신 후 2) 이 종이를", "1)1시간 일찍"처럼 원문 중간에 있거나
# 줄마다 붙은 번호는 쉬운 말에서 빠지는 것이 정상이므로 숫자 비교에서 뺀다. "(30일)"처럼 괄호 안의 숫자는 남긴다.
_LIST_NUMBER = re.compile(r'(?:^|(?<=\s))\d{1,2}\)|^[ \t]*\d{1,2}\.(?!\d)', re.MULTILINE)
_PARENS = re.compile(r'[()]')
# "복용하지 마시고, 메트포르민 성분 약은"처럼 '고' 뒤 쉼표가 있어도 앞뒤를 다른 절로 본다.
_CLAUSE_COMMA = re.compile(r'(?<=[가-힣]고),(?=\s)')
_NEGATIONS = ('않', '마세요', '마십시오', '말고', '말아', '금지', '금식', '불가', '없', '제외', '중단', '못', '멈추', '끊', '삼가', '안 ')
_NEGATION = re.compile(r'지\s*(?:마|말)|안\s*(?:되|돼|됩)|안 |않|마세요|마십시오|말고|말아|금지|금식|불가|없|제외|빼고'
                       r'|중단|못|멈추|끊|삼가')
_EXCEPTION = re.compile(r'(?<![가-힣])단\s*,|(?<![가-힣])단\s|다만|예외|제외|빼고')
_SENTENCE_END = re.compile(r'[.!?。]+(?:\s|$)')
_CLAUSE_END = re.compile(r'[.!?。]+(?:\s|$)|(?<=[가-힣])(?:고|며|면서|지만|(?<!되)도록)\s')
_TOPIC = re.compile(r'(?<![가-힣])([가-힣]{1,6}?)(?:은|는|도|을|를)(?=[\s,.)]|$)(?!\s*위(?:해|하여))')
_TOPIC_SKIP = frozenset(('것', '수', '때', '분', '이', '그', '저', '데', '바', '중', '후', '전', '날', '정'))
_VERB_ENDINGS = tuple('하되있없시드받주오가보게히')
_PROHIBITION = re.compile(r'지\s*(?:마|말)|안\s*(?:되|돼|됩)|않|마세요|마십시오|말고|말아|금지|금식|삼가|중단|제외|빼고|피하|피해')
_TERM = re.compile(r'[A-Za-z][A-Za-z0-9]*(?:[-+][A-Za-z0-9]+)*')
_INTAKE = ('물', '음료', '커피', '우유', '주스', '껌', '사탕', '술', '담배')
_ASK_VERB = re.compile(r'물어\s*(?:보|봐|봤|볼|본|봅)')
_WATER_MENTION = re.compile(r'물(?!어\s*(?:보|봐|봤|볼|본|봅))')
_PERIODS = ('오전', '오후', '전날', '당일', '다음날', '이후', '이전', '부터', '까지', '기준')
_SCOPE_WORDS = ('모두', '전부', '반드시', '항상', '절대')
_ACTION_WORDS = ('상의', '문의', '연락', '응급실')
_REASSURANCE_WORDS = ('걱정', '안심')
_UNITS = ('시간', '개월', 'mL', 'ml', 'mg', 'mm', 'cm', '분', '초', '일', '주', '시', 'L', 'g',
          '컵', '잔', '알', '정', '회', '번', '%')
_AMOUNT = re.compile(r'(\d+(?:\.\d+)?)(?:\s*([~\-])\s*(\d+(?:\.\d+)?))?\s*('
                     + '|'.join(re.escape(u) for u in sorted(_UNITS, key=len, reverse=True)) + ')')
_MEDICINE_FILE = Path(__file__).resolve().parent.parent / 'data' / 'medicine_terms.json'


def _load_medicines() -> tuple[re.Pattern, dict[str, int]]:
    groups = json.loads(_MEDICINE_FILE.read_text(encoding='utf-8'))['groups']
    names: dict[str, int] = {}
    for index, group in enumerate(groups):
        for name in group:
            if len(_SPACES.sub('', name)) > 2:
                names[_SPACES.sub('', name).casefold()] = index
    variants = sorted({name for group in groups for name in group if len(_SPACES.sub('', name)) > 2},
                      key=lambda n: len(_SPACES.sub('', n)), reverse=True)
    body = '|'.join(r'\s*'.join(re.escape(ch) for ch in _SPACES.sub('', v)) for v in variants)
    pattern = re.compile(rf'(?<![가-힣A-Za-z0-9])(?:{body})(?![A-Za-z0-9])', re.IGNORECASE)
    return pattern, names


_MEDICINE_PATTERN, _MEDICINE_GROUPS = _load_medicines()


SYSTEM_PROMPT = """너는 병원 준비 안내문을 고령 환자가 이해하기 쉬운 한국어로 바꿔 쓰는 도우미다.

반드시 지킬 규칙
1. 원문에 없는 지시, 이유, 의학적 조언을 더하지 않는다. 원문 내용을 빼지도 않는다. 원문에 물·음료 이야기가 없으면 물·음료를 마셔도 되는지 쓰지 않는다.
2. 숫자, 시각, 기간, 횟수는 원문의 아라비아 숫자를 그대로 쓴다. 계산하거나 바꾸지 않는다. "검사 4시간 전"을 실제 시각으로 바꾸지 않는다.
3. 오전·오후, 전날·당일, 부터·까지 같은 시점 표현을 그대로 남긴다.
4. 금지·부정 표현(하지 마세요, 드시면 안 됩니다 등)은 뜻이 바뀌지 않게 분명히 남긴다.
5. 조건(condition)이 주어지면 그 조건 문구를 바꾸지 않고 문장 앞에 그대로 쓴다.
6. "단", "다만", "제외", "예외" 같은 예외 표현은 빠뜨리지 않는다.
7. 일반인이 뜻을 알기 어려운 의학 전문용어(예: 부종, 과민성, 항응고제)만 쉬운 말로 바꾸거나 괄호로 짧게 풀이한다. 금식·복용·채혈·수납·접수·내원·지참처럼 병원에서 흔히 쓰는 말은 풀어 쓰지 않고 그대로 둔다. 약 이름·검사 이름·수술 이름과 영어로 적힌 말(CT, Metformin 등)은 그대로 둔다. protected_terms에 있는 말은 글자 그대로 쓴다.
8. 존댓말(~하세요, ~해 주세요)로 짧게 쓴다. 원문보다 길게 늘이지 않는다. 바꿀 전문용어가 없으면 딱딱한 어미(~하십시오, ~바랍니다)만 다듬는다. 한 항목은 1~3문장. 문장 앞 목록 번호(1., 2.)와 기호(■, ★, •)는 쓰지 않는다.
9. 원문이 잘려 있거나 뜻을 알 수 없으면 plain_text를 null로 둔다.
10. 숫자와 단위는 원문 그대로 쓴다. 48시간을 이틀로, 30분을 반 시간으로 바꾸지 않는다.
11. 약 이름과 검사 이름은 원문 표기 그대로 쓴다. 메트폴민을 메트포민으로 고치지 않는다. 쉬운 풀이가 필요하면 이름을 남기고 괄호 안에 덧붙인다. 예: 혈당 강하제(혈당을 낮추는 약)
13. "~을 기준으로", "~ 기준" 같은 기준 표현은 그대로 쓴다.
12. 원문에 없는 강조 단어(모두, 반드시, 절대)나 안심 문구(걱정, 안심)를 넣지 않는다.

입력의 id를 그대로 돌려준다.

예시
입력: {"text": "당뇨환자의 경우 혈당 강하제를 복용하지 마십시오. 단, 다른 약은 소량의 물과 함께 드십시오.", "condition": "당뇨환자의 경우"}
출력: "당뇨환자의 경우 혈당 강하제(혈당을 낮추는 약)는 복용하지 마세요. 단, 다른 약은 소량의 물과 함께 드세요."
(condition "당뇨환자의 경우"를 글자 하나 바꾸지 않고 맨 앞에 그대로 썼다. 전문용어인 혈당 강하제만 괄호로 풀이하고, 흔히 쓰는 복용은 그대로 두었다.)"""

OUTPUT_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['items'],
    'properties': {'items': {'type': 'array', 'items': {
        'type': 'object',
        'additionalProperties': False,
        'required': ['id', 'plain_text'],
        'properties': {'id': {'type': 'string'}, 'plain_text': {'type': ['string', 'null']}},
    }}},
}


class PlainGuideError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


@dataclass(frozen=True)
class GuideItem:
    id: str
    category: str
    text: str
    condition: str | None
    protected_terms: tuple[str, ...] = ()


@dataclass(frozen=True)
class PlainResult:
    id: str
    plain_text: str | None
    reason: str | None


def _norm(text: str | None) -> str:
    return _SPACES.sub('', text or '')


def _terms(text: str) -> set[str]:
    return {term.casefold() for term in _TERM.findall(text or '') if len(term) >= 2}


def _amounts(text: str) -> list[str]:
    found = []
    for low, dash, high, unit in _AMOUNT.findall(text or ''):
        unit = 'ml' if unit.casefold() == 'ml' else unit
        amount = str(float(low)).rstrip('0').rstrip('.')
        if dash:
            amount += '~' + str(float(high)).rstrip('0').rstrip('.')
        found.append(amount + unit)
    return sorted(found)


def _medicines(text: str) -> set[int]:
    return {_MEDICINE_GROUPS[_SPACES.sub('', m.group(0)).casefold()] for m in _MEDICINE_PATTERN.finditer(text or '')}


def _has_word(word: str, text: str) -> bool:
    return re.search(rf'(?<![가-힣]){re.escape(word)}', text) is not None


def _added(words: tuple[str, ...], source: str, plain: str) -> bool:
    return any(word in plain and word not in source for word in words)


def _dropped(words: tuple[str, ...], source: str, plain: str) -> bool:
    return any(_has_word(word, source) and not _has_word(word, plain)
               and not (word == '문의' and _ASK_VERB.search(plain)) for word in words)


def _intake_terms(text: str) -> set[str]:
    # Inquiry verbs are not water intake. Check every occurrence so an actual
    # water mention alongside "물어보세요" still participates in validation.
    return {word for word in _INTAKE if (_WATER_MENTION.search(text) if word == '물' else word in text)}


def _numbers(text: str) -> list[str]:
    return sorted(n.replace(':', '').replace('.', '') for n in _NUMBER.findall(text or ''))


def _negated(text: str) -> bool:
    return _NEGATION.search(text) is not None


def _medicine_polarity(text: str) -> dict[int, set[bool]]:
    found: dict[int, set[bool]] = {}
    for clause in _CLAUSE_END.split(text):
        for group in _medicines(clause):
            found.setdefault(group, set()).add(_negated(clause))
    return found


def _topic_polarity(text: str) -> dict[str, set[bool]]:
    found: dict[str, set[bool]] = {}
    for clause in _CLAUSE_END.split(text):
        for stem in _TOPIC.findall(clause):
            if stem in _TOPIC_SKIP or stem.endswith(_VERB_ENDINGS) or stem.endswith('에'):
                continue
            found.setdefault(stem, set()).add(_PROHIBITION.search(clause) is not None)
    return found


def _exception_polarity(text: str) -> list[bool]:
    found = []
    for sentence in _SENTENCE_END.split(text):
        marker = _EXCEPTION.search(sentence)
        if marker:
            found.append(_negated(sentence[marker.end():]))
    return sorted(found)


def validate(item: GuideItem, plain: str | None) -> str | None:
    if not plain or not plain.strip():
        return 'empty'
    # 조건은 본문에서 뽑은 문구인 경우가 많다. 본문에 이미 있는 조건 줄을 다시 붙이면 숫자가 두 번 세어진다.
    condition_lines = [line for line in (item.condition or '').splitlines() if line.strip()]
    extra = ' '.join(line for line in condition_lines if _norm(line) not in _norm(item.text))
    text = _LIST_MARK.sub('', item.text)
    source = _SPACES.sub(' ', f'{text} {extra}')
    numbered_source = _SPACES.sub(' ', f'{_LIST_NUMBER.sub(" ", text)} {extra}')
    plain = _SPACES.sub(' ', plain)
    if len(plain) > max(3 * len(source), 120):
        return 'too_long'
    # 조건이 여러 줄로 떨어져 있으면 줄마다 글자 그대로 남았는지 본다.
    if any(_norm(line) not in _norm(plain) for line in condition_lines):
        return 'condition_missing'
    if any(_norm(term).casefold() not in _norm(plain).casefold() for term in item.protected_terms if term.strip()):
        return 'term_missing'
    if _terms(source) - _terms(plain):
        return 'term_missing'
    if _terms(plain) - _terms(source):
        return 'term_added'
    if _numbers(_LIST_NUMBER.sub(' ', _LIST_MARK.sub('', plain))) != _numbers(numbered_source):
        return 'numbers_changed'
    if any(word in source for word in _NEGATIONS) and not any(word in plain for word in _NEGATIONS):
        return 'negation_missing'
    # '중단 하십시오'의 '단 '처럼 낱말 가운데의 '단'은 예외 표현이 아니다.
    if _EXCEPTION.search(source) and not _EXCEPTION.search(plain):
        return 'exception_missing'
    if any(word in source and word not in plain for word in _PERIODS):
        return 'timing_changed'
    if _intake_terms(plain) - _intake_terms(source):
        return 'content_added'
    if _intake_terms(source) - _intake_terms(plain):
        return 'content_missing'
    # "( 11:30 )시"와 "11:30시"처럼 괄호만 다른 숫자·단위는 같게 본다.
    if _amounts(_PARENS.sub(' ', _LIST_MARK.sub('', plain))) != _amounts(_PARENS.sub(' ', source)):
        return 'unit_changed'
    if _medicines(source) - _medicines(plain):
        return 'medicine_missing'
    if _medicines(plain) - _medicines(source):
        return 'medicine_added'
    body = _CLAUSE_COMMA.sub('', _SPACES.sub(' ', _LIST_MARK.sub('', item.text)))
    plain = _CLAUSE_COMMA.sub('', plain)
    body_medicines, plain_medicines = _medicine_polarity(body), _medicine_polarity(plain)
    if any(plain_medicines.get(group) != polarity for group, polarity in body_medicines.items()):
        return 'negation_changed'
    plain_exceptions = _exception_polarity(plain)
    if any(plain_exceptions.count(p) < _exception_polarity(body).count(p) for p in (True, False)):
        return 'exception_changed'
    body_topics, plain_topics = _topic_polarity(body), _topic_polarity(plain)
    if any(stem in plain_topics and plain_topics[stem] != polarity for stem, polarity in body_topics.items()):
        return 'negation_changed'
    if _dropped(_ACTION_WORDS, source, plain):
        return 'action_missing'
    if _added(_SCOPE_WORDS, source, plain):
        return 'scope_added'
    if _added(_REASSURANCE_WORDS, source, plain):
        return 'reassurance_added'
    return None


class _Cache:
    def __init__(self, max_items: int):
        self.max_items = max_items
        self.items: OrderedDict[str, tuple[str | None, str | None]] = OrderedDict()
        self.lock = threading.Lock()

    @staticmethod
    def key(item: GuideItem) -> str:
        raw = json.dumps([item.category, item.text, item.condition, list(item.protected_terms)], ensure_ascii=False)
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()

    def get(self, key: str) -> tuple[str | None, str | None] | None:
        with self.lock:
            if key not in self.items:
                return None
            self.items.move_to_end(key)
            return self.items[key]

    def put(self, key: str, value: tuple[str | None, str | None]) -> None:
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
    deployment = os.environ.get('AZURE_OPENAI_PLAIN_DEPLOYMENT', '').strip()
    if not deployment:
        raise PlainGuideError(503, 'plain_not_configured', '쉬운 설명 기능이 아직 설정되지 않았어요.')
    return deployment


def create_client() -> OpenAI:
    endpoint = os.environ.get('AZURE_OPENAI_ENDPOINT', '').rstrip('/')
    key = os.environ.get('AZURE_OPENAI_KEY', '')
    if not endpoint or not key:
        raise PlainGuideError(503, 'plain_not_configured', '쉬운 설명 기능이 아직 설정되지 않았어요.')
    base_url = endpoint + '/' if endpoint.endswith('/openai/v1') else endpoint + '/openai/v1/'
    return OpenAI(api_key=key, base_url=base_url, max_retries=0,
                  timeout=float(os.environ.get('PLAIN_TIMEOUT_SECONDS', '20')))


def validate_request(items: list[GuideItem]) -> None:
    if not items:
        raise PlainGuideError(400, 'plain_items_required', '바꿀 안내를 한 개 이상 보내 주세요.')
    if len(items) > MAX_ITEMS:
        raise PlainGuideError(400, 'plain_too_many_items', f'안내는 한 번에 {MAX_ITEMS}개까지 보낼 수 있어요.')
    if len({item.id for item in items}) != len(items):
        raise PlainGuideError(400, 'plain_duplicate_id', '안내 ID가 겹치지 않게 보내 주세요.')
    for item in items:
        if not item.text.strip() or len(item.text) + len(item.condition or '') > MAX_TEXT_CHARS:
            raise PlainGuideError(400, 'plain_text_invalid', f'안내 문장은 1~{MAX_TEXT_CHARS}자여야 해요.')
        if len(item.protected_terms) > MAX_TERMS or any(len(t) > 64 for t in item.protected_terms):
            raise PlainGuideError(400, 'plain_terms_invalid', f'지킬 단어는 {MAX_TERMS}개, 64자까지 보낼 수 있어요.')


def _ask_model(items: list[GuideItem], client: OpenAI) -> dict[str, str | None]:
    payload = [{'id': item.id, 'category': item.category, 'text': item.text, 'condition': item.condition,
                'protected_terms': list(item.protected_terms)} for item in items]
    options = {}
    effort = os.environ.get('PLAIN_REASONING_EFFORT', '').strip()
    if effort:
        options['reasoning_effort'] = effort
    try:
        response = client.chat.completions.create(
            **options,
            model=deployment_name(),
            messages=[{'role': 'system', 'content': SYSTEM_PROMPT},
                      {'role': 'user', 'content': json.dumps({'items': payload}, ensure_ascii=False)}],
            response_format={'type': 'json_schema',
                             'json_schema': {'name': 'plain_guides', 'strict': True, 'schema': OUTPUT_SCHEMA}},
        )
    except APITimeoutError:
        raise PlainGuideError(504, 'plain_timeout', '쉬운 설명을 만드는 데 시간이 오래 걸려요. 원문을 확인해 주세요.') from None
    except (APIConnectionError, APIError):
        raise PlainGuideError(503, 'plain_unavailable', '지금은 쉬운 설명을 만들 수 없어요. 원문을 확인해 주세요.') from None
    try:
        rows = json.loads(response.choices[0].message.content or '')['items']
        return {row['id']: row['plain_text'] for row in rows if isinstance(row, dict) and isinstance(row.get('id'), str)}
    except (KeyError, TypeError, ValueError, IndexError):
        raise PlainGuideError(502, 'plain_invalid_response', '쉬운 설명을 만들지 못했어요. 원문을 확인해 주세요.') from None


def simplify(items: list[GuideItem], client: OpenAI | None = None) -> tuple[list[PlainResult], int]:
    validate_request(items)
    found: dict[str, tuple[str | None, str | None]] = {}
    missing: list[GuideItem] = []
    for item in items:
        cached = cache.get(cache.key(item))
        if cached is None:
            missing.append(item)
        else:
            found[item.id] = cached
    if missing:
        answers = _ask_model(missing, client or create_client())
        for item in missing:
            plain = answers.get(item.id)
            plain = plain.strip() if isinstance(plain, str) and plain.strip() else None
            reason = validate(item, plain) if plain else 'model_declined'
            found[item.id] = (None, reason) if reason else (plain, None)
            cache.put(cache.key(item), found[item.id])
    results = [PlainResult(item.id, *found[item.id]) for item in items]
    return results, len(items) - len(missing)
