"""Assemble validated document results into VisitPlan v1.0."""
import json
import re
import unicodedata

from ..schemas.visit_plan import VisitPlan
from .vision import REVIEW_REASONS, EvidenceItem, VisionResult
from .event_validation import grounded_event_references, guide_document_type
from .interpretation_validation import (
    EvidenceContext as _Checker, check_field as _check_field, check_time as _check_time,
    check_event, check_contact,
)
from .instruction_review import check_instruction
from .instruction_presentation import distinct_instructions
from .instruction_preparation import prepare_instructions
from .instruction_linking import common_preparation_heading_ids, link_preparations
from .validation_result import IssueKind, ReviewDecision, ValidationReport
from .event_merge import merge_contacts, merge_events
from .reading_resolution import resolve_readings

SCHEMA_VERSION = '1.0'
HOSPITAL_MERGE_POLICY = 'same-hospital-1'

class HospitalMergeError(ValueError):
    MESSAGES = {
        'hospital_mismatch': '병원명이 서로 달라 함께 정리할 수 없어요. 병원별로 나누어 보내 주세요.',
        'hospital_unconfirmed': '병원이 같은지 확인할 수 없어요. 안내문을 한 장씩 보내 주세요.',
    }

    def __init__(self, code, checks=None):
        self.code = code
        self.checks = checks or []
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
                text = '[표시 위치]'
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


TITLE_LIMIT = 20


def document_title(value) -> str | None:
    """AI가 정한 안내문 제목. 화면 제목으로만 쓰므로 짧고 숫자·개인정보가 없는 글만 받는다."""
    if not isinstance(value, str):
        return None
    text = ' '.join(value.split()).strip(' ·-:')
    if not text or len(text) > TITLE_LIMIT or re.search(r'\d', text):
        return None
    return text


def plan_title(titles, doc_type) -> str | None:
    """한 종류의 안내문이면 첫 제목, 여러 종류가 섞이면 제목을 정하지 않는다."""
    if doc_type in {'mixed', 'out_of_scope', 'unknown'}:
        return None
    return next((title for _, title in titles if title), None)


def validate_hospital_merge(results: list[VisionResult]) -> None:
    if len(results) <= 1:
        return  # single-document behavior, including unknown hospital, is unchanged
    keys, checks = [], []
    for position, result in enumerate(results, 1):
        result = resolve_readings(result)
        raw = result.output.get('hospital') or {}
        checker = _Checker(result.evidence, result.output.get('mark_roles'),
                           selections=result.output.get('selections'), image_pages=result.image_pages,
                           source_confirmations=result.reading_check.get('source_confirmations', []))
        checked = _check_field(checker, raw, 'hospital')
        key = None
        if checked and checked[0] and not checked[1]['needs_review']:
            key = _hospital_key(checked[0])
        keys.append(key)
        reason = 'missing' if checked is None else 'invalid_hospital_name'
        if key is not None:
            reason = 'confirmed'
        elif checked and checked[1]['needs_review']:
            review_reason = checked[1].get('review_reason')
            reason = review_reason if review_reason in REVIEW_REASONS else 'review_required'
        ids = checker.ids(raw.get('evidence_ids'))
        status = raw.get('status')
        # Only fixed codes, booleans and counts: never names, values, quotes,
        # evidence IDs, candidate contents or model-provided free text.
        checks.append({'position': position, 'reason': reason,
            'model_status': status if status in {'extracted', 'needs_review', 'absent'} else 'unknown',
            'evidence_count': len(ids),
            'invalid_evidence_refs': not ids or any(i not in result.evidence for i in raw.get('evidence_ids') or []),
            'input_review': any(result.evidence[i].input_needs_review for i in ids)})
    if len({key for key in keys if key is not None}) > 1:
        raise HospitalMergeError('hospital_mismatch', checks)
    if any(key is None for key in keys):
        raise HospitalMergeError('hospital_unconfirmed', checks)


def build_plan(plan_id: str, results: list[VisionResult], page_counts: list[int],
               file_ids: list[list[str]], completeness: str = 'unknown', *,
               diagnostics: ValidationReport | None = None) -> VisitPlan:
    """Validate each document, link preparations and assemble the public response."""
    results = [resolve_readings(result) for result in results]
    validate_hospital_merge(results)
    registry = _EvidenceRegistry()
    events, instructions, contacts, doc_types = [], [], [], []
    hospital = None
    titles = []
    event_docs: dict[str, int] = {}
    page_offset = 0
    pending_links = []

    for index, result in enumerate(results):
        checker = _Checker(result.evidence, result.output.get('mark_roles'),
                           selections=result.output.get('selections'), image_pages=result.image_pages,
                           document_id=result.document_id, diagnostics=diagnostics,
                           source_confirmations=result.reading_check.get('source_confirmations', []))
        out = result.output
        titles.append((out.get('doc_type'), document_title(out.get('title'))))
        if diagnostics is not None:
            for resolution in result.reading_check.get('resolved_sources', []):
                decision = ReviewDecision('extracted', None)
                decision.observe(IssueKind.READING, 'image_reading_resolved', [resolution['evidence_id']])
                checker.record('readings.' + resolution['evidence_id'], decision,
                               decision.metadata([resolution['evidence_id']]))

        def remap(ids):
            return [registry.map(index, page_offset, result.evidence[key]) for key in ids]

        def remap_metadata(item):
            item['evidence_ids'] = remap(item['evidence_ids'])
            for candidate in item.get('candidates') or []:
                candidate['evidence_ids'] = remap(candidate['evidence_ids'])

        doc_type = guide_document_type(out, result.evidence)
        doc_types.append(doc_type)
        hospital_check = _check_field(checker, out.get('hospital') or {}, 'hospital', path='hospital')
        if hospital is None and hospital_check and hospital_check[0] and not hospital_check[1]['needs_review']:
            hospital = hospital_check[0]

        local_to_global = {}
        seen_events = {}
        raw_events = ([] if doc_type in {'preparation_guide', 'care_guide'} else
                      [grounded_event_references(result.evidence,event,structure=checker.selections.structure)
                       for event in out.get('events') or []])
        for event_index, raw_event in enumerate(raw_events):
            event = check_event(checker, raw_event, path=f'events.{event_index}')
            if event is None:
                continue
            for field in event['fields'].values():
                remap_metadata(field)
            for time in event['times']:
                remap_metadata(time)
            date = event['fields'].get('date') or {}
            named = any((event['fields'].get(key) or {}).get('value') for key in ('exam_name', 'department'))
            confirmed = all(not value['needs_review'] for value in [*event['fields'].values(), *event['times']])
            signature = (json.dumps(event, sort_keys=True, ensure_ascii=False)
                         if date.get('value') and named and confirmed else None)
            if signature is not None and signature in seen_events:
                if isinstance(raw_event.get('event_id'), str):
                    local_to_global[raw_event['event_id']] = seen_events[signature]
                continue
            global_id = f'a{len(events) + 1}'
            if signature is not None:
                seen_events[signature] = global_id
            if isinstance(raw_event.get('event_id'), str):
                local_to_global[raw_event['event_id']] = global_id
            event_docs[global_id] = index
            events.append(dict(event_id=global_id, **event))

        prepared = prepare_instructions(checker, out.get('instructions') or [], raw_events)
        for item_index, item in enumerate(prepared):
            path = f'instructions.{item_index}'
            checked = check_instruction(checker, item, doc_type, local_to_global, path=path)
            if checked is None:
                continue
            instruction = checked.value
            ids = instruction['evidence_ids']
            context_ids = common_preparation_heading_ids(result.evidence, ids, checker.selections)
            instruction['evidence_ids'] = list(dict.fromkeys([*ids, *context_ids]))
            remap_metadata(instruction)
            instructions.append(dict(instruction_id=f'i{len(instructions) + 1}', **instruction))
            if checked.can_link:
                pending_links.append((instructions[-1], checker, ids, index, page_offset, path,
                                      checked.content_review))

        for contact_index, raw in enumerate(out.get('contacts') or []):
            contact = check_contact(checker, raw, path=f'contacts.{contact_index}')
            if contact is not None:
                remap_metadata(contact)
                contacts.append(contact)
        page_offset += page_counts[index]

    for instruction, checker, ids, index, offset, path, content_review in pending_links:
        evidence = checker.evidence
        for linked, labels in link_preparations(events, [(instruction, evidence, ids)],
                                                selections=checker.selections, content_review=content_review):
            linked['evidence_ids'] = list(dict.fromkeys(linked['evidence_ids'] + [
                registry.map(index, offset, evidence[key]) for key in labels]))
            if diagnostics is not None:
                diagnostics.linked(results[index].document_id, path, linked)

    events, instructions = merge_events(events, instructions, event_docs)
    contacts = merge_contacts(contacts)
    instructions = distinct_instructions(instructions)
    events.sort(key=_sort_key)
    in_scope = sorted({t for t in doc_types if t in {
        'clinic_appointment', 'exam_appointment', 'admission_notice', 'preparation_guide', 'care_guide'}})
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
            'title': plan_title(titles, doc_type),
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
