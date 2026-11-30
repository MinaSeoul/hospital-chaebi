"""정답 칸 해석과 값 정규화."""
import datetime
import re
import unicodedata
from enum import Enum


class TruthKind(str, Enum):
    """정답 칸의 종류. 빈 값은 5종(`-`, 빈칸, 가림, 잘림, 판독불가)만 쓴다."""
    VALUE = 'value'
    ABSENT = 'absent'          # `-` 문서에 원래 없음
    BLANK = 'blank'            # 칸은 있으나 비어 있음
    HIDDEN = 'hidden'          # 가림
    CROPPED = 'cropped'        # 잘림
    UNREADABLE = 'unreadable'  # 판독불가


_MARKERS = {
    '-': TruthKind.ABSENT,
    '–': TruthKind.ABSENT,
    '—': TruthKind.ABSENT,
    '가림': TruthKind.HIDDEN,
    '잘림': TruthKind.CROPPED,
    '판독불가': TruthKind.UNREADABLE,
}


def classify_truth_cell(cell) -> tuple[TruthKind, str | None]:
    """정답 칸 → (종류, 값). 값은 종류가 VALUE일 때만 있다."""
    text = '' if cell is None else str(cell).strip()
    if text == '':
        return TruthKind.BLANK, None
    if text in _MARKERS:
        return _MARKERS[text], None
    return TruthKind.VALUE, text


def truth_category(kind: TruthKind) -> str:
    """판정표의 세 갈래: 값이 있음 / 원래 없음 / 알 수 없음(가림·잘림·판독불가)."""
    if kind is TruthKind.VALUE:
        return 'value'
    if kind in (TruthKind.ABSENT, TruthKind.BLANK):
        return 'none'
    return 'unknowable'


_PUNCT = re.compile(r'[\W_]+', re.UNICODE)


def norm_text(value) -> str:
    """공백·구두점·전각을 정리한 비교용 문자열."""
    if value is None:
        return ''
    text = unicodedata.normalize('NFKC', str(value)).casefold()
    return _PUNCT.sub('', text)


_DATE = re.compile(r'^(\d{4})-(\d{1,2})-(\d{1,2})$')


def norm_date(value) -> str | None:
    """`YYYY-MM-DD`만 인정한다. 존재하지 않는 날짜나 다른 형식은 None."""
    if value is None:
        return None
    match = _DATE.match(str(value).strip())
    if not match:
        return None
    try:
        day = datetime.date(int(match[1]), int(match[2]), int(match[3]))
    except ValueError:
        return None
    return day.isoformat()


_TIME = re.compile(r'^(\d{1,2}):(\d{2})(?::(\d{2}))?$')


def norm_time(value) -> str | None:
    """`H:MM`, `HH:MM`(초는 00만)을 `HH:MM`으로. 올바르지 않으면 None."""
    if value is None:
        return None
    match = _TIME.match(str(value).strip())
    if not match:
        return None
    hour, minute = int(match[1]), int(match[2])
    if hour > 23 or minute > 59 or (match[3] not in (None, '00')):
        return None
    return f'{hour:02d}:{minute:02d}'


_RANGE_SPLIT = re.compile(r'\s*[~∼～]\s*')


def split_time_range(value) -> tuple[str, str | None]:
    """`09:00~09:30` → ('09:00', '09:30'). 범위가 아니면 (값, None). 정규화는 하지 않는다."""
    parts = _RANGE_SPLIT.split(str(value).strip())
    if len(parts) == 2:
        return parts[0], parts[1]
    return parts[0], None


def is_partial(a: str, b: str) -> bool:
    """정규화한 두 문자열이 다르지만 한쪽이 다른 쪽을 포함하는가. (부분 일치, 정답으로 세지 않는다)"""
    return bool(a) and bool(b) and a != b and (a in b or b in a)
