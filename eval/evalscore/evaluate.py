"""문서 한 건의 채점: 일정 매칭 → 필드 판정 → 섞임·종류 혼동 표시."""
from dataclasses import dataclass, field

from .classify import WRONG_OUTCOMES, classify_field
from .instructions import evaluate_instructions
from .match import match_events
from .model import (
    FIELD_IMPORTANCE, FIELD_ORDER, IMPORTANCE_BASIC, MISSING_PRED, TIME_FIELDS, PredDoc, TruthDoc,
)
from .normalize import TruthKind

SCOPE_OUT = '범위밖'
SCOPES_IN = ('진료예약', '검사예약')
DOC_TYPE_OUT = 'out_of_scope'


@dataclass
class FieldCase:
    variant: str
    doc_id: str
    truth_event_id: str
    pred_event_id: str
    field: str
    importance: str
    truth_kind: str
    truth_raw: str
    pred_state: str
    pred_raw: str
    outcome: str
    partial: bool = False         # 틀린 값이지만 한쪽이 다른 쪽을 포함
    kind_confusion: bool = False  # 접수·도착·예약 시각을 서로 바꿔 냄
    mixed: bool = False           # 같은 문서의 다른 일정의 값을 가져옴


@dataclass
class DocResult:
    variant: str
    doc_id: str
    scope: str = ''
    usage: str = ''
    confirm_status: str = ''      # 정답 시트의 확인 상태 (확인 / 미확인 등). 결과표를 정답 검수 구분별로 나눌 때 쓴다
    judgement: str = ''           # ok / false_rejection / wrong_in_scope / no_prediction / ''
    pred_doc_type: str = ''
    n_truth_events: int = 0
    n_pred_events: int = 0
    missed_events: list[str] = field(default_factory=list)     # 정답에는 있는데 매칭 못 한 일정
    spurious_events: list[str] = field(default_factory=list)   # 예측에만 있는 일정
    ambiguous_events: list[str] = field(default_factory=list)  # 일정명을 못 써서 구별되지 않아 매칭하지 않은 정답
    cases: list[FieldCase] = field(default_factory=list)
    instruction_cases: list = field(default_factory=list)  # 준비사항(금식·복약) 보조 채점


def judge_doc(scope: str, pred_doc: PredDoc | None) -> str:
    if pred_doc is None:
        return 'no_prediction'
    rejected = pred_doc.doc_type == DOC_TYPE_OUT
    if scope == SCOPE_OUT:
        return 'ok' if rejected else 'wrong_in_scope'
    if scope in SCOPES_IN:
        return 'false_rejection' if rejected else 'ok'
    return ''


def evaluate_doc(variant: str, truth_doc: TruthDoc, pred_doc: PredDoc | None) -> DocResult:
    preds = [] if pred_doc is None else pred_doc.events
    matched = match_events(truth_doc.events, preds)
    pair = dict(matched.pairs)
    result = DocResult(
        variant=variant,
        doc_id=truth_doc.doc_id,
        scope=truth_doc.scope,
        usage=truth_doc.usage,
        confirm_status=truth_doc.confirm_status,
        judgement=judge_doc(truth_doc.scope, pred_doc),
        pred_doc_type='' if pred_doc is None else pred_doc.doc_type,
        n_truth_events=len(truth_doc.events),
        n_pred_events=len(preds),
        missed_events=[truth_doc.events[i].event_id for i in matched.unmatched_truth],
        spurious_events=[preds[j].event_id for j in matched.unmatched_pred],
        ambiguous_events=[truth_doc.events[i].event_id for i in matched.ambiguous_truth],
    )
    result.instruction_cases = evaluate_instructions(variant, truth_doc, pred_doc)
    for ti, truth in enumerate(truth_doc.events):
        pred = preds[pair[ti]] if ti in pair else None
        names = list(FIELD_ORDER) + (['appt_end'] if truth.appt_end.kind is TruthKind.VALUE else [])
        for name in names:
            truth_value = getattr(truth, name)
            pred_value = getattr(pred, name) if pred is not None else MISSING_PRED
            judged = classify_field(truth_value, pred_value, text_field=(name == 'name'))
            confusion = mixed = False
            if judged.outcome in WRONG_OUTCOMES and pred_value.norm is not None:
                if name in TIME_FIELDS:
                    confusion = any(
                        getattr(truth, other).kind is TruthKind.VALUE and getattr(truth, other).norm == pred_value.norm
                        for other in TIME_FIELDS if other != name)
                mixed = any(
                    other is not truth and getattr(other, name).kind is TruthKind.VALUE
                    and getattr(other, name).norm == pred_value.norm
                    for other in truth_doc.events)
            result.cases.append(FieldCase(
                variant=variant,
                doc_id=truth_doc.doc_id,
                truth_event_id=truth.event_id,
                pred_event_id='' if pred is None else pred.event_id,
                field=name,
                importance=FIELD_IMPORTANCE.get(name, IMPORTANCE_BASIC),
                truth_kind=truth_value.kind.value,
                truth_raw=truth_value.raw or '',
                pred_state=pred_value.state.value,
                pred_raw=pred_value.raw or '',
                outcome=judged.outcome.value,
                partial=judged.partial,
                kind_confusion=confusion,
                mixed=mixed,
            ))
    return result
