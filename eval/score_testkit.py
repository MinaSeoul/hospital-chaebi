"""채점 도구 시험용 조립 도구 (시험 파일이 아니다)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from evalscore.model import (  # noqa: E402
    MISSING_PRED, PredEvent, PredState, PredValue, TruthEvent, TruthValue,
)
from evalscore.normalize import (  # noqa: E402
    TruthKind, classify_truth_cell, norm_date, norm_text, norm_time,
)

_NORMALIZERS = {'date': norm_date, 'time': norm_time, 'text': norm_text}


def tv(cell, kind: str = 'text') -> TruthValue:
    """정답 칸 문자열 → TruthValue. kind: date | time | text"""
    truth_kind, raw = classify_truth_cell(cell)
    norm = _NORMALIZERS[kind](raw) if truth_kind is TruthKind.VALUE else None
    return TruthValue(truth_kind, raw, norm)


def tevent(doc='D1', eid='1', name='-', date='-', appt='-', check_in='-', arrive_by='-',
           division='이번 예약', appt_end=None) -> TruthEvent:
    return TruthEvent(
        doc_id=doc, event_id=eid, division=division,
        name=tv(name), date=tv(date, 'date'), appt=tv(appt, 'time'),
        appt_end=tv(appt_end, 'time') if appt_end else TruthValue(TruthKind.BLANK),
        check_in=tv(check_in, 'time'), arrive_by=tv(arrive_by, 'time'),
    )


def pv(state: str, value=None, cands=(), kind: str = 'text') -> PredValue:
    """예측값. state: confirmed | flagged | held | missing"""
    normalizer = _NORMALIZERS[kind]
    norm = normalizer(value) if value is not None else None
    return PredValue(
        state=PredState(state), raw=value, norm=norm,
        candidates=tuple(normalizer(c) for c in cands))


def pevent(eid='a1', kind='exam', name=None, date=None, appt=None, check_in=None, arrive_by=None,
           appt_end=None) -> PredEvent:
    return PredEvent(
        event_id=eid, kind=kind,
        name=name or MISSING_PRED, date=date or MISSING_PRED, appt=appt or MISSING_PRED,
        appt_end=appt_end or MISSING_PRED, check_in=check_in or MISSING_PRED,
        arrive_by=arrive_by or MISSING_PRED)


# ---- VisitPlan JSON 조립 ----

def jfield(value, needs_review=False, status=None, candidates=None, reason=None) -> dict:
    item = {'value': value, 'needs_review': needs_review,
            'status': status or ('needs_review' if needs_review else 'extracted'),
            'review_reason': reason, 'confidence': None, 'evidence_ids': []}
    if candidates is not None:
        item['candidates'] = [{'value': v, 'raw_text': v, 'mark': 'handwritten', 'evidence_ids': []} for v in candidates]
    return item


def jtime(kind, start, end=None, needs_review=False, candidates=None) -> dict:
    item = jfield(start, needs_review, candidates=candidates)
    item.update({'kind': kind, 'start': start, 'end': end})
    del item['value']
    return item


def jevent(eid='a1', kind='exam', fields=None, times=None) -> dict:
    return {'event_id': eid, 'kind': kind, 'fields': fields or {}, 'times': times or []}


def jplan(events=None, doc_type='exam_appointment') -> dict:
    return {'schema_version': '1.0', 'document_id': 'p1', 'document': {'doc_type': doc_type},
            'events': events or [], 'instructions': [], 'contacts': [], 'evidence': []}
