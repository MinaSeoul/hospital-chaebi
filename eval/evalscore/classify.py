"""필드 하나의 정오 판정 (채점 기준 설계 5.2의 판정표)."""
from dataclasses import dataclass
from enum import Enum

from .model import PredState, PredValue, TruthValue
from .normalize import is_partial, truth_category


class Outcome(str, Enum):
    # 정답이 값인 경우
    CORRECT_CONFIRMED = 'correct_confirmed'    # 확정, 일치
    WRONG_CONFIRMED = 'wrong_confirmed'        # 확정, 불일치 (가장 위험)
    CORRECT_FLAGGED = 'correct_flagged'        # 값 + 확인 필요, 일치
    WRONG_FLAGGED = 'wrong_flagged'            # 값 + 확인 필요, 불일치
    HELD_CANDIDATE = 'held_candidate'          # 보류, 후보에 정답 있음
    HELD = 'held'                              # 보류
    MISSED = 'missed'                          # 응답에 없음 (누락)
    # 정답이 없음(`-`, 빈칸)인 경우
    HALLUCINATION_CONFIRMED = 'hallucination_confirmed'  # 정답이 없음·가림·잘림·판독불가인데 확정 값
    HALLUCINATION_FLAGGED = 'hallucination_flagged'      # 정답이 없음인데 값 + 확인 필요
    CORRECT_NONE = 'correct_none'
    # 정답이 가림·잘림·판독불가인 경우
    FLAGGED_ESTIMATE = 'flagged_estimate'      # 값 + 확인 필요 (환각으로 세지 않고 따로 보고)
    CORRECT_UNKNOWABLE = 'correct_unknowable'  # 값을 지어내지 않음


VALUE_OUTCOMES = (
    Outcome.CORRECT_CONFIRMED, Outcome.WRONG_CONFIRMED, Outcome.CORRECT_FLAGGED, Outcome.WRONG_FLAGGED,
    Outcome.HELD_CANDIDATE, Outcome.HELD, Outcome.MISSED,
)
WRONG_OUTCOMES = (Outcome.WRONG_CONFIRMED, Outcome.WRONG_FLAGGED)


@dataclass(frozen=True)
class FieldResult:
    outcome: Outcome
    partial: bool = False  # 틀린 값이지만 한쪽이 다른 쪽을 포함 (부분 일치, 정답으로 세지 않음)


def classify_field(truth: TruthValue, pred: PredValue, *, text_field: bool = False) -> FieldResult:
    """정답 한 칸과 예측값 한 칸을 비교해 판정한다."""
    category = truth_category(truth.kind)
    state = pred.state
    has_value = pred.norm is not None and state in (PredState.CONFIRMED, PredState.FLAGGED)
    if state in (PredState.CONFIRMED, PredState.FLAGGED) and not has_value:
        state = PredState.MISSING  # 값 없는 확정·표시는 주장이 없는 것으로 본다

    if category == 'value':
        if state is PredState.MISSING:
            return FieldResult(Outcome.MISSED)
        if state is PredState.HELD:
            hit = truth.norm in pred.candidates
            return FieldResult(Outcome.HELD_CANDIDATE if hit else Outcome.HELD)
        same = pred.norm == truth.norm
        if state is PredState.CONFIRMED:
            if same:
                return FieldResult(Outcome.CORRECT_CONFIRMED)
            return FieldResult(Outcome.WRONG_CONFIRMED, partial=text_field and is_partial(pred.norm, truth.norm))
        if same:
            return FieldResult(Outcome.CORRECT_FLAGGED)
        return FieldResult(Outcome.WRONG_FLAGGED, partial=text_field and is_partial(pred.norm, truth.norm))

    if category == 'none':
        if state is PredState.CONFIRMED:
            return FieldResult(Outcome.HALLUCINATION_CONFIRMED)
        if state is PredState.FLAGGED:
            return FieldResult(Outcome.HALLUCINATION_FLAGGED)
        return FieldResult(Outcome.CORRECT_NONE)

    # 가림·잘림·판독불가: 값을 지어내지 않고 확인 필요로 두는 것이 정답
    if state is PredState.CONFIRMED:
        return FieldResult(Outcome.HALLUCINATION_CONFIRMED)
    if state is PredState.FLAGGED:
        return FieldResult(Outcome.FLAGGED_ESTIMATE)
    return FieldResult(Outcome.CORRECT_UNKNOWABLE)
