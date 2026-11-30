"""준비사항(금식·복약) 보조 채점.

정답 시트의 금식·복약 칸은 원문 요약이라 문장이 같은지로 채점할 수 없다. 그래서 다음 세 가지만 자동으로 본다.
1. 정답에 안내가 있는데 결과에 없는가 (누락), 정답에 없는데 결과에 있는가 (정답에 없는 안내)
2. **숫자·시간·단위**(`4시간`, `11:30`, `5일`, `500cc`)가 보존됐는가, 같은 종류인데 값이 다른가(충돌)
3. **조건어**(중단, 금지, 필요하지 않음, 문의·상의, 제외, 가능 등)가 보존됐는가

완전한 판정이 아니다. 충돌·누락·정답에 없는 확정 안내는 사람이 원문과 대조할 표본으로 `instruction_cases.csv`에 남긴다.
정답은 요약이고 끝이 `...`로 잘린 것도 있으므로, 보존률은 "정답에 적힌 토큰이 결과에 있는가"만 본다(결과가 더 자세한 것은 벌점이 아니다).
"""
import re
import unicodedata
from dataclasses import dataclass

from .model import PredDoc, PredInstruction, TruthDoc

CATEGORIES = ('fasting', 'medication')
CATEGORY_LABEL = {'fasting': '금식·식사', 'medication': '복약'}
NONE_MARKS = {'', '-', '–', '—'}

# 숫자 토큰: (종류, 값). 앞의 규칙이 먼저 글자를 소비해 같은 숫자를 두 번 세지 않는다.
_NUMBER_RULES = (
    ('clock', re.compile(r'(?<!\d)(\d{1,2})\s*:\s*(\d{2})')),
    ('clock', re.compile(r'(?<!\d)(\d{1,2})\s*시\s*(\d{1,2})\s*분')),
    ('hour', re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*시간')),
    ('clock', re.compile(r'(?<!\d)(\d{1,2})\s*시(?!\s*간)')),
    ('minute', re.compile(r'(?<![\d.])(\d+)\s*분')),
    ('week', re.compile(r'(?<![\d.])(\d+)\s*주')),
    ('day', re.compile(r'(?<![\d.])(?<!월)(?<!월 )(\d+)\s*일')),
    ('volume', re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(?:cc|CC|ml|mL|ML|㎖)')),
    ('cup', re.compile(r'(?<![\d.])(\d+)\s*컵')),
    ('dose', re.compile(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(?:mg|MG|g|정|알|포|캡슐)')),
    ('count', re.compile(r'(?<![\d.])(\d+)\s*(?:회|번)')),
)

# 조건어 묶음: 정답에 있는 묶음이 결과에도 있어야 보존으로 센다.
_TERM_RULES = {
    '금식': re.compile(r'금식|굶|공복'),
    '중단': re.compile(r'중단|금지|하지\s*마|마십시오|마세요|드시지\s*마|복용\s*안|투약\s*안|먹지\s*마'),
    '불필요': re.compile(r'필요\s*(?:하지\s*)?(?:않|없)'),
    '물허용': re.compile(r'(?:소량|조금|약간)?\s*의?\s*물.{0,8}(?:드셔도|섭취하셔도|마셔도|가능|됩니다)|물은\s*(?:조금|소량)'),
    '상의': re.compile(r'상의|문의|주치의|담당\s*의|의사'),
    '제외': re.compile(r'제외|단,|다만|이외|그\s*외|경우'),
    '복용가능': re.compile(r'복용\s*(?:하셔도|가능|하세요|하십시오|하시기)|평소(?:와|대로)|드셔도'),
}
_MEDICATION_WORDS = re.compile(r'복용|투약|복약|약물|당뇨약|혈압약|항응고|아스피린|메트포르민|메트폴민|메포민')


def _normalize(text: str) -> str:
    return unicodedata.normalize('NFKC', text or '')


def number_tokens(text: str) -> set[tuple[str, str]]:
    remaining = _normalize(text)
    found: set[tuple[str, str]] = set()
    for kind, pattern in _NUMBER_RULES:
        def take(match):
            if kind == 'clock':
                hour = int(match.group(1))
                minute = int(match.group(2)) if match.lastindex and match.lastindex >= 2 else 0
                found.add((kind, f'{hour:02d}:{minute:02d}'))
            else:
                value = match.group(1)
                found.add((kind, value[:-2] if value.endswith('.0') else value))
            return ' ' * len(match.group(0))
        remaining = pattern.sub(take, remaining)
    return found


def term_tokens(text: str) -> set[str]:
    normalized = _normalize(text)
    return {name for name, pattern in _TERM_RULES.items() if pattern.search(normalized)}


def is_none(text: str | None) -> bool:
    return (text or '').strip() in NONE_MARKS


def _truncated(text: str) -> bool:
    return text.rstrip().endswith(('...', '…'))


def belongs_to(item: PredInstruction, category: str) -> bool:
    """결과의 준비사항 한 줄이 금식·복약 중 어느 쪽인가. 분류가 틀려도 글자로 한 번 더 본다."""
    text = _normalize(item.text)
    if category == 'fasting':
        return item.category == 'fasting' or bool(re.search(r'금식|공복|굶', text))
    return item.category == 'medication' or bool(_MEDICATION_WORDS.search(text))


@dataclass
class InstructionCase:
    variant: str
    doc_id: str
    field: str                 # fasting / medication
    importance: str
    truth_text: str
    pred_text: str
    pred_state: str            # none / confirmed / flagged
    outcome: str
    number_hit: int = 0
    number_total: int = 0
    term_hit: int = 0
    term_total: int = 0
    conflict: str = ''         # 충돌한 숫자 종류
    truth_truncated: bool = False
    needs_human_check: bool = False
    truth_event_id: str = ''   # 문서 단위라 항상 빈 값 (제외 목록과 같은 모양을 맞추기 위함)


OUTCOMES = (
    'correct_none', 'missed', 'extra_confirmed', 'extra_flagged',
    'complete_confirmed', 'complete_flagged', 'partial_confirmed', 'partial_flagged',
    'conflict_confirmed', 'conflict_flagged',
)
CHECK_OUTCOMES = {'missed', 'extra_confirmed', 'partial_confirmed', 'conflict_confirmed', 'conflict_flagged'}


def score_category(variant: str, doc_id: str, category: str, truth_text: str, items: list[PredInstruction]) -> InstructionCase:
    mine = [item for item in items if belongs_to(item, category)]
    truth_present = not is_none(truth_text)
    pred_text = ' ‖ '.join(item.text.strip().replace('\n', ' ') for item in mine)
    confirmed = any(not item.needs_review for item in mine)
    state = 'none' if not mine else ('confirmed' if confirmed else 'flagged')
    case = InstructionCase(
        variant=variant, doc_id=doc_id, field=category, importance='집중',
        truth_text=truth_text, pred_text=pred_text, pred_state=state, outcome='',
        truth_truncated=_truncated(truth_text))

    if not truth_present:
        case.outcome = 'correct_none' if not mine else ('extra_confirmed' if confirmed else 'extra_flagged')
        case.needs_human_check = case.outcome in CHECK_OUTCOMES
        return case

    truth_numbers, truth_terms = number_tokens(truth_text), term_tokens(truth_text)
    case.number_total, case.term_total = len(truth_numbers), len(truth_terms)
    if not mine:
        case.outcome = 'missed'
        case.needs_human_check = True
        return case

    pred_numbers, pred_terms = number_tokens(pred_text), term_tokens(pred_text)
    case.number_hit = len(truth_numbers & pred_numbers)
    case.term_hit = len(truth_terms & pred_terms)
    conflicts = sorted(
        kind for kind in {k for k, _ in truth_numbers}
        if any(k == kind for k, _ in pred_numbers) and not any(
            (k, v) in pred_numbers for k, v in truth_numbers if k == kind))
    case.conflict = ','.join(conflicts)
    complete = case.number_hit == case.number_total and case.term_hit == case.term_total
    suffix = 'confirmed' if confirmed else 'flagged'
    if conflicts:
        case.outcome = f'conflict_{suffix}'
    else:
        case.outcome = f'{"complete" if complete else "partial"}_{suffix}'
    case.needs_human_check = case.outcome in CHECK_OUTCOMES
    return case


def evaluate_instructions(variant: str, truth: TruthDoc, pred: PredDoc | None) -> list[InstructionCase]:
    items = [] if pred is None else pred.instructions
    cases = []
    for category, text in (('fasting', truth.fasting_text), ('medication', truth.medication_text)):
        if text is None:  # 정답 시트에 그 열이 없음
            continue
        cases.append(score_category(variant, truth.doc_id, category, text, items))
    return cases
