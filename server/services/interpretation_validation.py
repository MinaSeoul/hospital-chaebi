"""Validate extracted values and instruction meaning against their evidence."""
import re
from datetime import date

from .vision import CANDIDATE_MARKS, EvidenceItem
from .validation_result import IssueKind, ReviewDecision, review_metadata
from .reading_validation import ReadingValidator, REVIEW_THRESHOLD, _norm, _digits, _hhmm
from .evidence_validation import dates_for_quote, is_clock_range, times_in, time_range_supported
from .instruction_validation import InstructionQuote, coalesced_instruction_quotes, validate_instruction_quotes
from .event_validation import context_date_sources, context_only_event, estimated_clock, selected_exam_supported
from .instruction_citations import ROLE_KEYS, valid_instruction_roles
from .instruction_marks import confirmed_list_markers
from .selection_validation import SelectionValidator
from .evidence_text import (
    exam_context_groups, location_context_groups, instruction_headers, instruction_sources,
    name_supported, same_image, selection_links, selection_supported,
)

_DATE_CONTEXT = re.compile(
    r'^(?:(?:예약|검사|진료)\s*(?:일자|일)\s*[:：]?\s*)?'
    r'\d{4}\s*(?:년|[-./])\s*\d{1,2}\s*(?:월|[-./])\s*\d{1,2}\s*일?'
    r'\s*(?:\([월화수목금토일](?:요일)?\))?\s*$'
)

def _valid_date(value: str) -> bool:
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


class EvidenceContext:
    def __init__(self, evidence: dict[str, EvidenceItem], mark_roles=None, *, document_id=None, diagnostics=None,
                 selections=None, image_pages=()):
        self.evidence = evidence
        self.reading = ReadingValidator(evidence)
        self.document_id = document_id
        self.diagnostics = diagnostics
        self.selection_links = selection_links(evidence)
        self.list_markers = confirmed_list_markers(evidence, mark_roles, self.selection_links)
        self.selections = SelectionValidator(evidence, selections, image_pages or ())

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

    def instruction_context(self, raw: dict, events: list[dict]) -> tuple[set[str], bool]:
        """Separate verified target labels from the instruction body."""
        ids = self.ids(raw.get('evidence_ids'))
        scope = raw.get('applies_to') or []
        explicit = 'context_evidence_ids' in raw
        declared = raw.get('context_evidence_ids')
        if explicit and (not isinstance(declared, list)
                or any(not isinstance(key, str) or key not in ids for key in declared)
                or len(set(declared)) != len(declared)):
            return set(), False
        if declared == []:
            return set(), True
        targets = {}
        seen = set()
        for event in events:
            key = event.get('event_id')
            if key not in scope:
                continue
            if key in seen:
                return set(), not explicit
            seen.add(key)
            field = (event.get('fields') or {}).get('exam_name') or {}
            checked = check_field(self, field, 'exam_name')
            targets[key] = []
            if checked and checked[0] and not checked[1]['needs_review']:
                targets[key] = exam_context_groups(self.evidence, self.ids(field.get('evidence_ids')),
                                                   checked[0], REVIEW_THRESHOLD)
            if 'body_evidence_ids' in raw:
                location = (event.get('fields') or {}).get('location') or {}
                checked_location = check_field(self, location, 'location')
                if checked_location and checked_location[0] and not checked_location[1]['needs_review']:
                    targets[key] += location_context_groups(self.evidence, self.ids(location.get('evidence_ids')),
                                                           checked_location[0], REVIEW_THRESHOLD)
            date_field = (event.get('fields') or {}).get('date') or {}
            checked_date = check_field(self, date_field, 'date')
            if (checked_date and checked_date[0] and not checked_date[1]['needs_review']
                    and not context_date_sources(self.evidence, date_field)):
                targets[key] += [{date_id} for date_id in self.ids(date_field.get('evidence_ids'))
                                 if _DATE_CONTEXT.fullmatch(self.evidence[date_id].text.strip())
                                 and self.date_supported([date_id], date_field.get('raw_text'), checked_date[0])]
        groups = [group for target in targets.values() for group in target]
        context = set(declared) if explicit else set().union(*(group for group in groups if group <= set(ids)))
        if not context:
            return set(), True
        body = [self.evidence[key] for key in ids if key not in context
                and self.evidence[key].kind != 'selection_mark']
        covered = set().union(*(group for group in groups if group <= context))
        valid = (context == covered and set(targets) == set(scope)
                 and all(any(group <= context for group in targets[key]) for key in scope)
                 and bool(body) and all(any(same_image(self.evidence[key], item) for item in body) for key in context))
        # Older responses have no role field; uncertain context stays in the full quote.
        return (context, True) if valid else (set(), not explicit)

    def _instruction_quotes(self, instructions: list[dict], events: list[dict]):
        order = {key: index for index, key in enumerate(self.evidence)}
        quotes, body_quotes, valid_roles = [], [], []
        for raw in instructions:
            ids = self.ids(raw.get('evidence_ids'))
            if 'body_evidence_ids' in raw:
                ids.sort(key=order.__getitem__)
            context, valid = self.instruction_context(raw, events)
            valid = valid and valid_instruction_roles(raw, self.evidence, self.selection_links,
                                                      require_marks=not self.selections.enabled)
            sources = [(order[key], self.selections.comparison_text(
                raw, self.selections.instruction_source(raw, key, text))) for key, text in instruction_sources(
                self.evidence, ids, REVIEW_THRESHOLD, raw.get('text'), visual=self.selections.enabled)]
            scope = raw.get('applies_to')
            complete_ids = all(key in self.evidence for key in raw.get('evidence_ids') or [])
            quote = InstructionQuote(
                text=self.selections.comparison_text(raw, (raw.get('text') or '').strip()), sources=tuple(sources),
                condition=raw.get('condition') or None,
                scope=tuple(sorted(set(scope))) if scope is not None else None,
                allow_split=(raw.get('status') == 'extracted' and not raw.get('review_reason')
                             or raw.get('status') == 'needs_review' and raw.get('review_reason') == 'unclear_event_link')
                            and complete_ids and valid,
                headers=frozenset(order[key] for key in instruction_headers(self.evidence, ids)),
            )
            quotes.append(quote)
            context_order = {order[key] for key in context}
            body_quotes.append(InstructionQuote(
                text=quote.text, sources=tuple(pair for pair in quote.sources if pair[0] not in context_order),
                condition=quote.condition, scope=quote.scope, allow_split=quote.allow_split, headers=quote.headers,
            ))
            valid_roles.append(valid)
        return quotes, body_quotes, valid_roles

    def coalesce_instructions(self, instructions: list[dict], events: list[dict]) -> list[dict]:
        quotes, _, _ = self._instruction_quotes(instructions, events)
        replacements, removed = {}, set()
        for indices, text in coalesced_instruction_quotes(quotes):
            items = [instructions[i] for i in indices]
            role_items = [any(key in item for key in ROLE_KEYS) for item in items]
            if any(role_items) and not all(role_items):
                continue
            categories = {item.get('category') or 'other' for item in items} - {'other'}
            if len(categories) > 1 and not categories <= {'fasting', 'medication', 'caution'}:
                continue
            conditions = list(dict.fromkeys(item['condition'] for item in items if item.get('condition')))
            merged = {**items[0], 'text': text, 'condition': ' / '.join(conditions) or None,
                      'evidence_ids': list(dict.fromkeys(key for item in items for key in item.get('evidence_ids') or [])),
                      'category': 'caution' if len(categories) > 1 else next(iter(categories), 'other')}
            if all(role_items):
                for key in (*ROLE_KEYS, 'context_evidence_ids'):
                    merged[key] = list(dict.fromkeys(ref for item in items for ref in item.get(key, [])))
            if self.selections.enabled:
                merged['selection_ids'] = list(dict.fromkeys(ref for item in items
                                                            for ref in item.get('selection_ids', [])))
            replacements[min(indices)] = merged
            removed.update(set(indices) - {min(indices)})
        return [replacements.get(i, raw) for i, raw in enumerate(instructions) if i not in removed]

    def instruction_texts(self, instructions: list[dict], events: list[dict] | None = None) -> list[str | None]:
        quotes, body_quotes, valid_roles = self._instruction_quotes(instructions, events or [])
        full = validate_instruction_quotes(quotes)
        body = validate_instruction_quotes(body_quotes)
        return [(original if original is not None else narrowed) if valid else None
                for original, narrowed, valid in zip(full, body, valid_roles)]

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

    def checkbox_supported(self, ids: list[str], candidates: list[dict], raw_text=None) -> bool:
        links = self.selection_links
        choices = [c for c in candidates if c['mark'] == 'checkbox']
        has_marks = any(self.evidence[key].kind == 'selection_mark' for key in ids)
        if has_marks:
            if not selection_supported(self.evidence, ids, REVIEW_THRESHOLD,
                                       quote=raw_text if choices else None, links=links):
                return False
        if choices:
            return all(selection_supported(self.evidence, c['evidence_ids'], REVIEW_THRESHOLD,
                                           quote=c['raw_text'], links=links) for c in choices)
        return has_marks

    def check_selection(self, decision, raw, ids, candidates=(), *, target=None):
        required = any(c['mark'] == 'checkbox' for c in candidates)
        if self.selections.enabled:
            quote = raw.get('raw_text') or raw.get('text') or raw.get('value')
            if target in {'department', 'exam_name', 'location', 'hospital'} and raw.get('value'):
                quote = raw['value']
            return self.selections.apply(decision, raw, required=required, quote=quote)
        if ((required or any(self.evidence[key].kind == 'selection_mark' for key in ids))
                and not self.checkbox_supported(ids, candidates, raw.get('raw_text'))):
            require_selection(self, decision, ids)
            return 'selection_not_supported'
        return None

    def weak_text(self, *args, **kwargs):
        return self.reading.weak_text(*args, **kwargs)

    def record(self, path, decision, metadata):
        if self.diagnostics is not None and path is not None:
            self.diagnostics.record(self.document_id, path, decision, metadata)

def _candidates(checker: EvidenceContext, raw: list, target: str) -> list[dict]:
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
    """Keep conflicting alternatives without confirming a single value."""
    distinct = {_norm(c['value']) for c in candidates if c['value'] is not None}
    if len(distinct) >= 2:
        keep_reason = reason if status == 'needs_review' and reason in {'ambiguous', 'conflict'} else 'conflict'
        return None, 'needs_review', keep_reason, True
    # 손글씨·체크·지운 값처럼 인쇄 값이 아닌 표시가 있으면 앱이 알 수 있게 남긴다.
    return value, status, reason, (bool(candidates) and status != 'extracted') or any(c['mark'] != 'printed' for c in candidates)


def require_selection(checker, decision, ids):
    marks = [checker.evidence[key] for key in ids if checker.evidence[key].kind == 'selection_mark']
    uncertain = any(mark.state not in {'selected', 'unselected'}
                    or mark.selection_confidence is None or mark.selection_confidence < REVIEW_THRESHOLD
                    for mark in marks)
    if any(mark.state == 'unselected' for mark in marks):
        decision.observe(IssueKind.INTERPRETATION, 'unselected_evidence', ids)
    decision.require(IssueKind.READING if uncertain else IssueKind.INTERPRETATION,
                     'selection_uncertain' if uncertain else 'selection_not_supported', 'insufficient_evidence', ids)


def resolve_candidates(value, decision, candidates, ids):
    value, status, reason, keep = _resolve_candidates(value, decision.status, decision.reason, candidates)
    if len({_norm(c['value']) for c in candidates if c['value'] is not None}) >= 2:
        decision.observe(IssueKind.INTERPRETATION, 'candidate_conflict', ids)
    decision.status, decision.reason = status, reason
    return value, keep


def check_field(checker: EvidenceContext, item: dict, target: str, *, path=None):
    if not item:
        return None
    value, raw_text = item.get('value'), item.get('raw_text')
    if item.get('status') == 'absent' and value is None and not raw_text:
        return None
    ids = checker.ids(item.get('evidence_ids'))
    decision = ReviewDecision.from_model(item, evidence_ids=ids)
    if target == 'date' and value is not None and not _valid_date(value):
        value = None
        decision.require(IssueKind.INTERPRETATION, 'invalid_date', 'invalid_format', ids)
    elif not ids or any(key not in checker.evidence for key in item.get('evidence_ids') or []):
        decision.require(IssueKind.INTERPRETATION, 'missing_evidence', 'insufficient_evidence', ids, preserve_reason=True)
    elif target == 'date' and not checker.contains(ids, raw_text):
        decision.require(IssueKind.INTERPRETATION, 'quote_mismatch', 'insufficient_evidence', ids)
    elif target != 'date' and not name_supported(checker.evidence, ids, raw_text, value, target=target):
        decision.require(IssueKind.INTERPRETATION, 'value_mismatch', 'insufficient_evidence', ids, preserve_reason=True)
    if target == 'date' and value is not None and not checker.date_supported(ids, raw_text, value):
        value = None
        decision.require(IssueKind.INTERPRETATION, 'date_not_supported', 'insufficient_evidence', ids)
    if value is None and decision.status == 'extracted':
        decision.require(IssueKind.INTERPRETATION, 'missing_value', 'incomplete', ids)
    candidates = _candidates(checker, item.get('candidates'), 'date' if target == 'date' else 'text')
    checker.check_selection(decision, item, ids, candidates, target=target)
    value, keep = resolve_candidates(value, decision, candidates, ids)
    confidence = checker.reading.apply_score(decision, ids, target, value, raw_text)
    meta = decision.metadata(ids, confidence)
    if keep:
        meta['candidates'] = candidates
    checker.record(path, decision, meta)
    return value, meta


def check_time(checker: EvidenceContext, item: dict, *, path=None):
    raw_text = item.get('raw_text')
    start, end = _hhmm(item.get('start')), _hhmm(item.get('end'))
    if item.get('status') == 'absent' and start is None and end is None and not raw_text:
        return None
    ids = checker.ids(item.get('evidence_ids'))
    decision = ReviewDecision.from_model(item, evidence_ids=ids)
    if '__invalid__' in (start, end):
        start = None if start == '__invalid__' else start
        end = None if end == '__invalid__' else end
        decision.require(IssueKind.INTERPRETATION, 'invalid_time', 'invalid_format', ids)
    elif start and end and end < start:
        decision.require(IssueKind.INTERPRETATION, 'reversed_time_range', 'invalid_format', ids)
    elif not ids or any(key not in checker.evidence for key in item.get('evidence_ids') or []):
        decision.require(IssueKind.INTERPRETATION, 'missing_evidence', 'insufficient_evidence', ids, preserve_reason=True)
    elif not checker.contains(ids, raw_text):
        decision.require(IssueKind.INTERPRETATION, 'quote_mismatch', 'insufficient_evidence', ids)
    if start is None and decision.status == 'extracted':
        decision.require(IssueKind.INTERPRETATION, 'missing_time', 'incomplete', ids)
    if start and end and raw_text and is_clock_range(raw_text):
        supported = checker.contains(ids, raw_text) and time_range_supported(raw_text, start, end)
    else:
        supported = checker.temporal(ids, raw_text, {v for v in (start, end) if v},
                                     lambda text: times_in(text, allow_ambiguous=False))
    if start and end and end < start:
        supported = False
    if (start or end) and not supported:
        start, end = None, None
        decision.require(IssueKind.INTERPRETATION, 'time_not_supported', 'insufficient_evidence', ids)
    kind = item.get('kind') if item.get('kind') in {'appointment', 'check_in', 'arrive_by', 'unknown'} else 'unknown'
    candidates = _candidates(checker, item.get('candidates'), 'time')
    if checker.check_selection(decision, item, ids, candidates):
        start, end = None, None
    start, keep = resolve_candidates(start, decision, candidates, ids)
    clocks = {v for v in (start, end) if v}
    if clocks and any(estimated_clock(checker.evidence[key].text, clocks) for key in ids):
        decision.require(IssueKind.INTERPRETATION, 'estimated_time', 'ambiguous', ids, preserve_reason=True)
    if start is None:
        end = None
    confidence = checker.reading.apply_score(decision, ids, kind, start, raw_text)
    checked = dict(kind=kind, start=start, end=end, **decision.metadata(ids, confidence))
    if keep:
        checked['candidates'] = candidates
    checker.record(path, decision, checked)
    return checked


def check_contact(checker, raw, *, path=None):
    value, label = (raw.get('value') or '').strip(), (raw.get('label') or '').strip()
    if not value:
        return None
    ids = checker.ids(raw.get('evidence_ids'))
    decision = ReviewDecision.from_model(raw, evidence_ids=ids)
    if (not ids or any(key not in checker.evidence for key in raw.get('evidence_ids') or [])
            or not checker.contains(ids, value, digits=True)):
        decision.require(IssueKind.INTERPRETATION, 'contact_not_supported', 'insufficient_evidence', ids)
    checker.reading.apply_text(decision, ids, value)
    result = dict(label=label or '문의처', value=value, **decision.metadata(ids))
    checker.record(path, decision, result)
    return result


def check_event(checker, raw, *, path):
    if context_only_event(checker.evidence, raw):
        return None
    fields, times, paths = {}, [], []
    for name in ('date', 'department', 'exam_name', 'location'):
        field_path = f'{path}.fields.{name}'
        checked = check_field(checker, (raw.get('fields') or {}).get(name) or {}, name, path=field_path)
        if checked is not None:
            value, metadata = checked
            fields[name] = dict(value=value, **metadata)
            paths.append((field_path, fields[name]))
    if (raw.get('kind') != 'clinic'
            and context_date_sources(checker.evidence, (raw.get('fields') or {}).get('date') or {})
            and 'date' in fields):
        fields['date'].update(value=None, status='needs_review', needs_review=True, review_reason='insufficient_evidence')
        if checker.diagnostics is not None:
            checker.diagnostics.add(checker.document_id, f'{path}.fields.date', IssueKind.INTERPRETATION,
                                    'context_date', fields['date']['evidence_ids'], fields['date'])
    for index, raw_time in enumerate(raw.get('times') or []):
        time_path = f'{path}.times.{index}'
        checked = check_time(checker, raw_time, path=time_path)
        if checked is not None:
            times.append(checked)
            paths.append((time_path, checked))
    if raw.get('basis') == 'selected_exam' and not selected_exam_supported(
            checker.evidence, raw, REVIEW_THRESHOLD, selections=checker.selections):
        for checked_path, checked in paths:
            if not checked['needs_review']:
                checked.update(status='needs_review', needs_review=True, review_reason='insufficient_evidence')
            if checker.diagnostics is not None:
                checker.diagnostics.add(checker.document_id, checked_path, IssueKind.INTERPRETATION,
                                        'selected_exam_not_supported', checked['evidence_ids'], checked)
    if not fields and not times:
        return None
    if 'date' not in fields:
        fields['date'] = dict(value=None, **review_metadata('needs_review', [], 'incomplete'))
        if checker.diagnostics is not None:
            checker.diagnostics.add(checker.document_id, f'{path}.fields.date', IssueKind.INTERPRETATION,
                                    'missing_date', [], fields['date'])
    kind = raw.get('kind') if raw.get('kind') in {'clinic', 'exam', 'next_visit'} else 'other'
    return dict(kind=kind, fields=fields, times=times)
