"""모델 출력을 코드로 검증하고 VisitPlan v1.0으로 바꾼다.

AI가 아니라 코드가 확인하는 것
- 날짜 YYYY-MM-DD, 시각 HH:MM 형식과 실제 존재하는 날짜인지
- 인용한 근거 ID가 실제 OCR 결과에 있는지 (없는 ID는 지운다)
- raw_text와 값이 인용한 근거 원문에 실제로 들어 있는지
- 준비사항이 가리키는 일정 ID가 실제로 있는지
- confidence는 커스텀 모델이 준 실제 점수만 쓰고, 없으면 null

확인되지 않은 값은 지우지 않고 needs_review로 표시해 앱이 "확인이 필요해요"로 보여 주게 한다.
형식이 틀리거나 원문으로 입증되지 않은 날짜·시각은 null로 바꾼다.
"""
import json
import re
import unicodedata
from datetime import date

from ..schemas.visit_plan import VisitPlan
from .vision import CANDIDATE_MARKS, REVIEW_REASONS, EvidenceItem, VisionResult
from .evidence_validation import dates_for_quote, instruction_supported, times_in


SCHEMA_VERSION = '1.0'
# 정백팀 OCR 결과의 quality.review_threshold와 같은 기준
REVIEW_THRESHOLD = 0.8
HOSPITAL_MERGE_POLICY = 'same-hospital-1'
_TIME = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
_SPACES = re.compile(r'\s+')
_CUSTOM_FIELD_TARGET = {
    'appointment_date': 'date',
    'department': 'department',
    'exam_name': 'exam_name',
    'location': 'location',
    'appointment_time': 'appointment',
    'arrival_time': 'arrive_by',
}


class HospitalMergeError(ValueError):
    MESSAGES = {
        'hospital_mismatch': '병원명이 서로 달라 함께 정리할 수 없어요. 병원별로 나누어 보내 주세요.',
        'hospital_unconfirmed': '병원이 같은지 확인할 수 없어요. 안내문을 한 장씩 보내 주세요.',
    }

    def __init__(self, code):
        self.code = code
        super().__init__(self.MESSAGES[code])


def _hospital_key(value: str) -> str | None:
    """Formatting only: retain all name/branch/legal-entity characters."""
    value = unicodedata.normalize('NFKC', value).casefold()
    depth = 0
    for char in value:
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth < 0:
                return None
    if depth:
        return None
    key = re.sub(r'\s+', '', value).replace('(', '').replace(')', '')
    if key in {'병원', '의원', '의료원', '의료센터', '종합병원', '대학병원', 'unknown', '미상', '없음'}:
        return None
    return key if any(char.isalnum() for char in key) else None


def _norm(text: str | None) -> str:
    return _SPACES.sub('', text or '').casefold()


def _digits(text: str | None) -> str:
    return re.sub(r'\D', '', text or '')


def _valid_date(value: str) -> bool:
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _hhmm(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if re.fullmatch(r'\d{1}:\d{2}', value):
        value = '0' + value
    if re.fullmatch(r'\d{2}:\d{2}:\d{2}', value):
        value = value[:5]
    return value if _TIME.fullmatch(value) else '__invalid__'


class _Checker:
    """문서 1건의 근거 목록으로 값마다 검증 메타데이터를 만든다."""

    def __init__(self, evidence: dict[str, EvidenceItem]):
        self.evidence = evidence

    def ids(self, raw_ids: list) -> list[str]:
        seen: list[str] = []
        for evidence_id in raw_ids or []:
            if isinstance(evidence_id, str) and evidence_id in self.evidence and evidence_id not in seen:
                seen.append(evidence_id)
        return seen

    def contains(self, ids: list[str], text: str | None, *, digits: bool = False) -> bool:
        """Only textual evidence can establish a value; a mark is not text."""
        if not text:
            return True
        needle = _digits(text) if digits else _norm(text)
        if not needle:
            return True
        for evidence_id in ids:
            item = self.evidence[evidence_id]
            if item.kind == 'selection_mark':
                continue
            haystack = _digits(item.text) if digits else _norm(item.text)
            if needle in haystack:
                return True
        return False

    def exact_text(self, ids: list[str], text: str) -> bool:
        texts = [self.evidence[i].text for i in ids if self.evidence[i].kind != 'selection_mark']
        return instruction_supported(texts, text)

    def date_supported(self, ids: list[str], raw_text: str | None, value: str) -> bool:
        if not raw_text:
            return False
        supported = set()
        for evidence_id in ids:
            item = self.evidence[evidence_id]
            if item.kind != 'selection_mark':
                supported.update(dates_for_quote(item.text, raw_text))
        return supported == {value}

    def temporal(self, ids: list[str], raw_text: str | None, values: set[str], parser) -> bool:
        return bool(raw_text and values and self.contains(ids, raw_text)
                    and parser(raw_text) == values)

    def checkbox_supported(self, ids: list[str], candidates: list[dict]) -> bool:
        # Both the selected mark and textual choice must be cited. The visual
        # association remains the model's task, so ambiguous/low-score marks
        # must never be upgraded by the code.
        all_ids = self.ids(ids + [i for c in candidates for i in c['evidence_ids']])
        marks = [self.evidence[i] for i in all_ids if self.evidence[i].kind == 'selection_mark']
        return bool(marks) and all(m.state == 'selected' and m.selection_confidence is not None
                                   and m.selection_confidence >= REVIEW_THRESHOLD for m in marks)

    def confidence(self, target: str, value: str | None) -> float | None:
        """같은 필드·같은 값을 커스텀 모델이 뽑았으면 그 실제 점수. 모델이 인용하지 않았어도 찾는다."""
        if value is None:
            return None
        for item in self.evidence.values():
            if item.kind != 'custom_field' or _CUSTOM_FIELD_TARGET.get(item.field_name or '') != target:
                continue
            candidate = item.field_value
            if target in {'appointment', 'arrive_by'}:
                candidate = _hhmm(candidate)
            if item.confidence is not None and _norm(candidate) == _norm(value):
                return item.confidence
        return None

    def weak_text(self, ids: list[str], text: str | None) -> bool:
        """OCR이 자신 없는 글자가 값(raw_text) 안에 있는지."""
        haystack = _norm(text)
        if not haystack:
            return False
        return any(_norm(word) in haystack for i in ids for word in self.evidence[i].low_confidence_words)


def _score_check(checker: _Checker, ids: list[str], target: str, value: str | None, raw_text: str | None,
                 status: str, reason: str | None) -> tuple[str, str | None, float | None]:
    """OCR·커스텀 모델 점수로 한 번 더 확인한다. 확인된 값에만 실제 점수를 붙인다."""
    if status != 'extracted':
        return status, reason, None
    if any(checker.evidence[i].input_needs_review for i in ids):
        return 'needs_review', 'insufficient_evidence', checker.confidence(target, value)
    confidence = checker.confidence(target, value)
    if confidence is not None and confidence < REVIEW_THRESHOLD:
        return 'needs_review', 'low_confidence', confidence
    if checker.weak_text(ids, raw_text):
        return 'needs_review', 'low_confidence', confidence
    return status, reason, confidence


def _candidates(checker: _Checker, raw: list, target: str) -> list[dict]:
    """모델이 준 후보를 검증한다. 형식이 틀린 후보 값은 null, 없는 근거 ID는 지운다."""
    checked = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        value, raw_text = item.get('value'), item.get('raw_text') or None
        if target == 'date' and value is not None and not _valid_date(value):
            value = None
        elif target == 'time':
            value = _hhmm(value)
            value = None if value == '__invalid__' else value
        if value is None and not raw_text:
            continue
        mark = item.get('mark') if item.get('mark') in CANDIDATE_MARKS else 'unknown'
        checked.append({'value': value, 'raw_text': raw_text, 'mark': mark,
                        'evidence_ids': checker.ids(item.get('evidence_ids'))})
    return checked


def _resolve_candidates(value: str | None, status: str, reason: str | None,
                        candidates: list[dict]) -> tuple[str | None, str, str | None, bool]:
    """후보가 서로 다른 값으로 갈리면 확정하지 않는다 (노션 규칙: 확인 필요 값은 null, 후보는 보존).

    반환: (값, 상태, 사유, 후보를 응답에 남길지)
    """
    distinct = {_norm(c['value']) for c in candidates if c['value'] is not None}
    if len(distinct) >= 2:
        keep_reason = reason if status == 'needs_review' and reason in {'ambiguous', 'conflict'} else 'conflict'
        return None, 'needs_review', keep_reason, True
    # 손글씨·체크·지운 값처럼 인쇄 값이 아닌 표시가 있으면 앱이 알 수 있게 남긴다.
    return value, status, reason, (bool(candidates) and status != 'extracted') or any(c['mark'] != 'printed' for c in candidates)


def _meta(status: str, ids: list[str], reason: str | None, confidence: float | None = None) -> dict:
    needs_review = status != 'extracted'
    if needs_review and reason not in REVIEW_REASONS:
        reason = 'ambiguous'
    return {
        'confidence': confidence,
        'status': 'needs_review' if needs_review else 'extracted',
        'evidence_ids': ids,
        'needs_review': needs_review,
        'review_reason': reason if needs_review else None,
    }


def _check_field(checker: _Checker, item: dict, target: str) -> tuple[str | None, dict] | None:
    """일정 필드·병원 이름 하나를 검증한다. 문서에 없는 필드면 None."""
    status, reason = item.get('status'), item.get('review_reason')
    value, raw_text = item.get('value'), item.get('raw_text')
    if status == 'absent' and value is None and not raw_text:
        return None
    ids = checker.ids(item.get('evidence_ids'))
    if status not in {'extracted', 'needs_review'}:
        status = 'needs_review'

    if target == 'date' and value is not None and not _valid_date(value):
        value, status, reason = None, 'needs_review', 'invalid_format'
    elif not ids:
        status, reason = 'needs_review', reason or 'insufficient_evidence'
    elif not checker.contains(ids, raw_text):
        status, reason = 'needs_review', 'insufficient_evidence'
    elif target != 'date' and not checker.contains(ids, value):
        # 진료과·검사명·장소·병원은 근거 원문에 그 글자가 있어야 한다.
        status, reason = 'needs_review', 'insufficient_evidence'

    if target == 'date' and value is not None and not checker.date_supported(ids, raw_text, value):
        value, status, reason = None, 'needs_review', 'insufficient_evidence'

    if value is None and status == 'extracted':
        status, reason = 'needs_review', 'incomplete'
    candidates = _candidates(checker, item.get('candidates'), 'date' if target == 'date' else 'text')
    if any(c['mark'] == 'checkbox' for c in candidates) and not checker.checkbox_supported(ids, candidates):
        status, reason = 'needs_review', 'insufficient_evidence'
    value, status, reason, keep = _resolve_candidates(value, status, reason, candidates)
    status, reason, confidence = _score_check(checker, ids, target, value, raw_text, status, reason)
    meta = _meta(status, ids, reason, confidence)
    if keep:
        meta['candidates'] = candidates
    return value, meta


def _check_time(checker: _Checker, item: dict) -> dict | None:
    status, reason = item.get('status'), item.get('review_reason')
    raw_text = item.get('raw_text')
    start, end = _hhmm(item.get('start')), _hhmm(item.get('end'))
    if status == 'absent' and start is None and end is None and not raw_text:
        return None
    ids = checker.ids(item.get('evidence_ids'))
    if status not in {'extracted', 'needs_review'}:
        status = 'needs_review'

    if '__invalid__' in (start, end):
        start = None if start == '__invalid__' else start
        end = None if end == '__invalid__' else end
        status, reason = 'needs_review', 'invalid_format'
    elif start and end and end < start:
        status, reason = 'needs_review', 'invalid_format'
    elif not ids:
        status, reason = 'needs_review', reason or 'insufficient_evidence'
    elif not checker.contains(ids, raw_text):
        status, reason = 'needs_review', 'insufficient_evidence'

    if start is None and status == 'extracted':
        status, reason = 'needs_review', 'incomplete'
    if (start or end) and not checker.temporal(ids, raw_text, {v for v in (start, end) if v}, times_in):
        start, end, status, reason = None, None, 'needs_review', 'insufficient_evidence'
    kind = item.get('kind') if item.get('kind') in {'appointment', 'check_in', 'arrive_by', 'unknown'} else 'unknown'
    candidates = _candidates(checker, item.get('candidates'), 'time')
    if any(c['mark'] == 'checkbox' for c in candidates) and not checker.checkbox_supported(ids, candidates):
        start, end, status, reason = None, None, 'needs_review', 'insufficient_evidence'
    start, status, reason, keep = _resolve_candidates(start, status, reason, candidates)
    if start is None:
        end = None  # 시작 시각을 확정하지 못하면 끝 시각도 확정하지 않는다.
    status, reason, confidence = _score_check(checker, ids, kind, start, raw_text, status, reason)
    checked = {'kind': kind, 'start': start, 'end': end, **_meta(status, ids, reason, confidence)}
    if keep:
        checked['candidates'] = candidates
    return checked


class _EvidenceRegistry:
    """문서마다 E1, E2...였던 근거 ID를 계획 전체에서 e1, e2...로 바꾼다. 인용된 근거만 담는다."""

    def __init__(self) -> None:
        self.items: list[dict] = []
        self._ids: dict[tuple[int, str], str] = {}

    def map(self, document_index: int, page_offset: int, item: EvidenceItem) -> str:
        key = (document_index, item.short_id)
        if key not in self._ids:
            new_id = f'e{len(self.items) + 1}'
            self._ids[key] = new_id
            if item.kind == 'selection_mark':
                source = 'checkbox'
                text = f'[체크박스: {item.state}]'
            else:
                source = 'handwritten' if item.handwritten else 'printed'
                text = item.text
            self.items.append({
                'id': new_id,
                'page': page_offset + item.page,
                'text': text,
                'bbox': [round(float(v), 6) for v in item.bbox] if item.bbox else None,
                'source': source,
            })
        return self._ids[key]


def _sort_key(event: dict) -> tuple[str, str]:
    day = (event['fields'].get('date') or {}).get('value') or '9999-99-99'
    times = event['times']
    start = next((t['start'] for kind in ('appointment', 'check_in', 'arrive_by', 'unknown')
                  for t in times if t['kind'] == kind and t['start']), None) or '99:99'
    return day, start


def validate_hospital_merge(results: list[VisionResult]) -> None:
    if len(results) <= 1:
        return  # single-document behavior, including unknown hospital, is unchanged
    keys = []
    for result in results:
        checked = _check_field(_Checker(result.evidence), result.output.get('hospital') or {}, 'hospital')
        key = None
        if checked and checked[0] and not checked[1]['needs_review']:
            key = _hospital_key(checked[0])
        keys.append(key)
    if len({key for key in keys if key is not None}) > 1:
        raise HospitalMergeError('hospital_mismatch')
    if any(key is None for key in keys):
        raise HospitalMergeError('hospital_unconfirmed')


def build_plan(plan_id: str, results: list[VisionResult], page_counts: list[int],
               file_ids: list[list[str]], completeness: str = 'unknown') -> VisitPlan:
    """문서별 해석 결과를 검증해 하나의 VisitPlan v1.0으로 합친다.

    여러 문서를 합칠 때 같은 일정이 겹치는지 판단하는 통합 단계는 아직 없다(다음 단계).
    지금은 일정을 날짜·시각순으로 모으기만 한다.
    """
    validate_hospital_merge(results)
    registry = _EvidenceRegistry()
    events: list[dict] = []
    instructions: list[dict] = []
    contacts: list[dict] = []
    doc_types: list[str] = []
    hospital: str | None = None
    page_offset = 0

    for index, result in enumerate(results):
        checker = _Checker(result.evidence)
        out = result.output

        def remap(ids: list[str]) -> list[str]:
            return [registry.map(index, page_offset, result.evidence[i]) for i in ids]

        doc_types.append(out.get('doc_type') or 'unknown')
        hospital_check = _check_field(checker, out.get('hospital') or {}, 'hospital')
        if hospital is None and hospital_check and hospital_check[0] and not hospital_check[1]['needs_review']:
            hospital = hospital_check[0]

        local_to_global: dict[str, str] = {}
        for raw_event in out.get('events') or []:
            fields = {}
            for name in ('date', 'department', 'exam_name', 'location'):
                checked = _check_field(checker, (raw_event.get('fields') or {}).get(name) or {}, name)
                if checked is not None:
                    value, meta = checked
                    meta['evidence_ids'] = remap(meta['evidence_ids'])
                    for candidate in meta.get('candidates') or []:
                        candidate['evidence_ids'] = remap(candidate['evidence_ids'])
                    fields[name] = {'value': value, **meta}
            times = []
            for raw_time in raw_event.get('times') or []:
                checked_time = _check_time(checker, raw_time)
                if checked_time is not None:
                    checked_time['evidence_ids'] = remap(checked_time['evidence_ids'])
                    for candidate in checked_time.get('candidates') or []:
                        candidate['evidence_ids'] = remap(candidate['evidence_ids'])
                    times.append(checked_time)
            if not fields and not times:
                continue
            global_id = f'a{len(events) + 1}'
            if isinstance(raw_event.get('event_id'), str):
                local_to_global[raw_event['event_id']] = global_id
            kind = raw_event.get('kind') if raw_event.get('kind') in {'clinic', 'exam', 'next_visit'} else 'other'
            events.append({'event_id': global_id, 'kind': kind, 'fields': fields, 'times': times})

        for raw in out.get('instructions') or []:
            text = (raw.get('text') or '').strip()
            if not text:
                continue
            ids = checker.ids(raw.get('evidence_ids'))
            status, reason = raw.get('status'), raw.get('review_reason')
            if status not in {'extracted', 'needs_review'}:
                status = 'needs_review'
            applies_to = raw.get('applies_to')
            if applies_to is not None:
                mapped = [local_to_global[e] for e in applies_to if e in local_to_global]
                if len(mapped) != len(applies_to) or not mapped:
                    status, reason = 'needs_review', 'unclear_event_link'
                applies_to = mapped or None
            if not ids:
                status, reason = 'needs_review', reason or 'insufficient_evidence'
            condition = raw.get('condition') or None
            if not checker.exact_text(ids, text) or (condition and (
                not checker.contains(ids, condition) or _norm(condition) not in _norm(text)
            )):
                status, reason = 'needs_review', 'insufficient_evidence'
            if any(checker.evidence[i].input_needs_review for i in ids):
                status, reason = 'needs_review', reason or 'insufficient_evidence'
            category = raw.get('category') if raw.get('category') in {
                'arrival', 'fasting', 'medication', 'bring', 'caution'} else 'other'
            instructions.append({
                'instruction_id': f'i{len(instructions) + 1}',
                'category': category,
                'text': text,
                'applies_to': applies_to,
                'condition': condition,
                # 상대 시각(검사 N시간 전)은 이번 범위에서 계산하지 않는다.
                'timing': None,
                **_meta(status, remap(ids), reason),
            })

        for raw in out.get('contacts') or []:
            value, label = (raw.get('value') or '').strip(), (raw.get('label') or '').strip()
            if not value:
                continue
            ids = checker.ids(raw.get('evidence_ids'))
            status, reason = raw.get('status'), raw.get('review_reason')
            if status not in {'extracted', 'needs_review'}:
                status = 'needs_review'
            if not ids or not checker.contains(ids, value, digits=True):
                status, reason = 'needs_review', 'insufficient_evidence'
            if any(checker.evidence[i].input_needs_review for i in ids):
                status, reason = 'needs_review', reason or 'insufficient_evidence'
            contacts.append({'label': label or '문의처', 'value': value, **_meta(status, remap(ids), reason)})

        page_offset += page_counts[index]

    events.sort(key=_sort_key)
    in_scope = sorted({t for t in doc_types if t in {'clinic_appointment', 'exam_appointment'}})
    if len(in_scope) == 1:
        doc_type = in_scope[0]
    elif in_scope:
        doc_type = 'mixed'
    else:
        doc_type = 'out_of_scope' if 'out_of_scope' in doc_types else 'unknown'

    pages = []
    for document_file_ids in file_ids:
        for file_id in document_file_ids:
            pages.append({'number': len(pages) + 1, 'masked_image_id': file_id})

    plan = {
        'schema_version': SCHEMA_VERSION,
        'document_id': plan_id,
        'document': {
            'doc_type': doc_type,
            'source_type': 'paper_photo',
            'hospital': hospital,
            'pages': pages,
            'completeness': completeness,
            'group_id': None,
        },
        'events': events,
        'instructions': instructions,
        'contacts': contacts,
        'evidence': registry.items,
    }
    # 계약 모델은 strict라 JSON 경로로 검증한다 (bbox 배열 → tuple).
    return VisitPlan.model_validate_json(json.dumps(plan, ensure_ascii=False))
