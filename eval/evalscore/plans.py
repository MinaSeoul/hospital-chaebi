"""예측 읽기: VisitPlan JSON → 채점용 예측값."""
import json
from pathlib import Path

from .model import MISSING_PRED, PredDoc, PredEvent, PredInstruction, PredState, PredValue
from .normalize import norm_date, norm_text, norm_time

_TIME_KIND_FIELD = {'appointment': 'appt', 'check_in': 'check_in', 'arrive_by': 'arrive_by'}


def _build(value, item: dict, normalizer) -> PredValue:
    """값 하나를 상태가 있는 예측값으로. 확인 표시를 내지 않는 출력(A)은 값이 있으면 확정으로 본다."""
    needs_review = bool(item.get('needs_review', False))
    candidates = []
    for cand in item.get('candidates') or []:
        if isinstance(cand, dict):
            norm = normalizer(cand.get('value'))
            if norm is not None:
                candidates.append(norm)
    reason = item.get('review_reason')
    if value is None and item.get('status') == 'absent' and not candidates:
        return MISSING_PRED
    if value is not None:
        norm = normalizer(value)
        if norm is None:  # 형식이 틀린 값은 어떤 정답과도 일치하지 않는다
            norm = '\0' + norm_text(value)
        state = PredState.FLAGGED if needs_review else PredState.CONFIRMED
        return PredValue(state, str(value), norm, tuple(candidates), reason)
    if needs_review or candidates:
        return PredValue(PredState.HELD, None, None, tuple(candidates), reason)
    return MISSING_PRED


def _first_claim(values: list[PredValue]) -> PredValue:
    for value in values:
        if value.state is not PredState.MISSING:
            return value
    return MISSING_PRED


def event_from_dict(raw: dict) -> PredEvent:
    fields = raw.get('fields') or {}
    name_candidates = [
        _build((fields.get(key) or {}).get('value'), fields.get(key) or {}, norm_text)
        for key in ('exam_name', 'department') if isinstance(fields.get(key), dict)
    ]
    times: dict[str, list[PredValue]] = {'appt': [], 'check_in': [], 'arrive_by': [], 'appt_end': []}
    for item in raw.get('times') or []:
        if not isinstance(item, dict):
            continue
        field_key = _TIME_KIND_FIELD.get(item.get('kind'))
        if not field_key:
            continue
        times[field_key].append(_build(item.get('start'), item, norm_time))
        if field_key == 'appt' and item.get('end') is not None:
            end_item = dict(item)
            end_item['candidates'] = []
            times['appt_end'].append(_build(item.get('end'), end_item, norm_time))
    date_item = fields.get('date') if isinstance(fields.get('date'), dict) else {}
    return PredEvent(
        event_id=str(raw.get('event_id') or ''),
        kind=str(raw.get('kind') or ''),
        name=_first_claim(name_candidates),
        date=_build(date_item.get('value'), date_item, norm_date),
        appt=_first_claim(times['appt']),
        appt_end=_first_claim(times['appt_end']),
        check_in=_first_claim(times['check_in']),
        arrive_by=_first_claim(times['arrive_by']),
    )


def plan_from_dict(doc_id: str, data: dict) -> PredDoc:
    document = data.get('document') or {}
    return PredDoc(
        doc_id=doc_id,
        doc_type=str(document.get('doc_type') or ''),
        events=[event_from_dict(e) for e in data.get('events') or [] if isinstance(e, dict)],
        instructions=[
            PredInstruction(
                category=str(item.get('category') or ''),
                text=str(item.get('text') or ''),
                needs_review=bool(item.get('needs_review', False)),
            )
            for item in data.get('instructions') or [] if isinstance(item, dict) and item.get('text')],
    )


def doc_id_from_path(path: Path) -> str:
    name = path.name
    for suffix in ('.plan.json', '.json'):
        if name.endswith(suffix):
            return name[:-len(suffix)]
    return path.stem


def load_plans(directory: Path) -> dict[str, PredDoc]:
    """폴더의 `{문서ID}.plan.json`(또는 `{문서ID}.json`)을 모두 읽는다."""
    plans: dict[str, PredDoc] = {}
    for path in sorted(Path(directory).glob('*.json')):
        doc_id = doc_id_from_path(path)
        plans[doc_id] = plan_from_dict(doc_id, json.loads(path.read_text(encoding='utf-8')))
    return plans
