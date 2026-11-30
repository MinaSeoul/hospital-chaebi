"""채점에 쓰는 자료 구조."""
from dataclasses import dataclass, field
from enum import Enum

from .normalize import TruthKind

IMPORTANCE_FOCUS = '집중'
IMPORTANCE_BASIC = '기본'

# 채점 대상 필드와 의료 중요도. (진료의 등 결과에 없는 필드는 채점하지 않는다)
FIELD_IMPORTANCE = {
    'date': IMPORTANCE_FOCUS,
    'appt': IMPORTANCE_FOCUS,
    'check_in': IMPORTANCE_BASIC,
    'arrive_by': IMPORTANCE_BASIC,
    'name': IMPORTANCE_BASIC,
}
FIELD_LABEL = {
    'date': '날짜', 'appt': '예약 시각', 'appt_end': '예약 끝 시각',
    'check_in': '접수 시각', 'arrive_by': '도착 시각', 'name': '일정명',
}
FIELD_ORDER = ('date', 'appt', 'check_in', 'arrive_by', 'name')
TIME_FIELDS = ('appt', 'check_in', 'arrive_by')


class PredState(str, Enum):
    """예측값의 4가지 상태."""
    CONFIRMED = 'confirmed'  # 값 있음, 확인 필요 아님
    FLAGGED = 'flagged'      # 값 있음, 확인 필요
    HELD = 'held'            # 값 없음(null), 확인 필요 (후보가 있을 수 있음)
    MISSING = 'missing'      # 응답에 없음


@dataclass(frozen=True)
class TruthValue:
    kind: TruthKind
    raw: str | None = None
    norm: str | None = None  # 비교용 정규화 값 (kind가 VALUE일 때만)


@dataclass(frozen=True)
class PredValue:
    state: PredState = PredState.MISSING
    raw: str | None = None
    norm: str | None = None
    candidates: tuple[str, ...] = ()  # 정규화한 후보 값
    reason: str | None = None


MISSING_PRED = PredValue()


@dataclass
class TruthEvent:
    doc_id: str
    event_id: str
    division: str = ''  # 이번 예약 / 다음 예약
    name: TruthValue = field(default_factory=lambda: TruthValue(TruthKind.BLANK))
    date: TruthValue = field(default_factory=lambda: TruthValue(TruthKind.BLANK))
    appt: TruthValue = field(default_factory=lambda: TruthValue(TruthKind.BLANK))
    appt_end: TruthValue = field(default_factory=lambda: TruthValue(TruthKind.BLANK))
    check_in: TruthValue = field(default_factory=lambda: TruthValue(TruthKind.BLANK))
    arrive_by: TruthValue = field(default_factory=lambda: TruthValue(TruthKind.BLANK))
    relative_note: str = ''


@dataclass
class TruthDoc:
    doc_id: str
    scope: str = ''           # 진료예약 / 검사예약 / 범위밖
    usage: str = ''           # 학습 / 기존양식 / dev / test
    confirm_status: str = ''  # 미확인 / 검토 중 / 확정
    events: list[TruthEvent] = field(default_factory=list)
    # 준비사항 요약 정답 (① 문서별 시트). None이면 시트에 그 열이 없어 채점하지 않는다. '-'·빈칸은 "안내 없음".
    fasting_text: str | None = None
    medication_text: str | None = None


@dataclass
class PredEvent:
    event_id: str
    kind: str = ''
    name: PredValue = MISSING_PRED
    date: PredValue = MISSING_PRED
    appt: PredValue = MISSING_PRED
    appt_end: PredValue = MISSING_PRED
    check_in: PredValue = MISSING_PRED
    arrive_by: PredValue = MISSING_PRED


@dataclass(frozen=True)
class PredInstruction:
    category: str = ''        # fasting / medication / caution / ... (모델·서버가 붙인 분류)
    text: str = ''
    needs_review: bool = False


@dataclass
class PredDoc:
    doc_id: str
    doc_type: str = ''
    events: list[PredEvent] = field(default_factory=list)
    instructions: list[PredInstruction] = field(default_factory=list)


@dataclass(frozen=True)
class TruthProblem:
    """정답 시트에서 찾은 문제. 채점 전에 사람이 고쳐야 한다."""
    doc_id: str
    event_id: str
    column: str
    value: str
    message: str
