"""Validate extracted values and instruction meaning against their evidence."""
import re
from dataclasses import replace
from datetime import date

from .event_kinds import EVENT_KINDS
from .vision import CANDIDATE_MARKS, EvidenceItem
from .validation_result import IssueKind, ReviewDecision, review_metadata
from .reading_validation import ReadingValidator, REVIEW_THRESHOLD, _norm, _digits, _hhmm
from .evidence_validation import (appointment_temporal_context, dates_for_quote, is_clock_range,
                                  times_in, time_range_supported, temporal_label_context, equivalent_clock_quote)
from .instruction_validation import (
    InstructionQuote, coalesced_instruction_quotes, neutral_instruction_heading, validate_instruction_quotes,
)
from .event_validation import (admission_date_unlabeled, context_date_sources, context_only_event, same_visit_date,
                               estimated_clock, selected_exam_supported, explicit_schedule_row,
                               reservation_clock_supported, reservation_clock_context)
from .instruction_citations import ROLE_KEYS, valid_instruction_roles
from .instruction_marks import confirmed_list_markers
from .instruction_linking import common_preparation_heading_ids, preparation_heading_ids
from .selection_validation import SelectionValidator
from .text_presentation import quote_in_source
from .visual_reading import observation
from .evidence_text import (
    appointment_context_groups, exam_context_groups, location_context_groups, instruction_headers, instruction_sources,
    _box, name_supported, same_image, selection_links, selection_supported,
)

# A date-only visit heading: optional list mark, a visit-date label, then date characters only.
# Digits may be misread ('/2월'), so the value itself stays under review on the event.
_DATE_HEADING = re.compile(
    r'[^\w\s]?\s*(?:(?:수술|시술|검사|진료|예약|입원|내원|방문)\s*(?:일시|일자|일|날짜)|일시|날짜)?\s*[:：]?\s*'
    r'(?=[^가-힣]*\d)[\d/.\-\s]*(?:년[\d/.\-\s]*)?월?[\d/.\-\s]*일?\s*(?:\(\s*[월화수목금토일](?:요일)?\s*\))?')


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
                 selections=None, image_pages=(), source_confirmations=()):
        self.evidence = evidence
        self.reading = ReadingValidator(evidence, image_pages=image_pages)
        self.document_id = document_id
        self.diagnostics = diagnostics
        self.image_pages = frozenset(image_pages or ())
        self.selection_links = selection_links(evidence)
        self.list_markers = confirmed_list_markers(evidence, mark_roles, self.selection_links)
        self.selections = SelectionValidator(evidence, selections, image_pages or ())
        self.source_confirmations = frozenset(source_confirmations)
        self.selection_observations = selections or []

    def image_confirmed(self, raw):
        from .source_confirmation import confirmed
        return confirmed(raw, self.evidence, self.image_pages, self.source_confirmations, self.selection_observations)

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
            if needle in haystack or not digits and quote_in_source(item.text, text):
                return True
        return False

    def _observed_exam_anchor(self, event, field):
        """Identify the cited reservation row without confirming its OCR spelling."""
        if (not self.selections.enabled or event.get('basis')!='reservation' or field.get('status')!='needs_review'
                or field.get('review_reason') not in {'insufficient_evidence','low_confidence'}
                or field.get('candidates') or self.selections.check(field,quote=field.get('value'))):
            return []
        ids=self.ids(field.get('evidence_ids'))
        structure=self.selections.structure
        if (not ids or len({structure.units[key] for key in ids})!=1
                or not structure.covers(self.ids(event.get('basis_evidence_ids')),ids[0])):
            return []
        for key in structure.equivalent_ids(ids[0]):
            source=self.evidence[key]
            read=observation(source)
            if (read and read['status']=='clear' and source.kind=='line' and source.page in self.image_pages
                    and _norm(source.text)==_norm(field.get('raw_text'))
                    and _norm(read['transcript'])==_norm(field.get('value'))):
                return [frozenset(ids)]
        return []

    def _event_context_groups(self, event, explicit_body):
        field = (event.get('fields') or {}).get('exam_name') or {}
        checked = check_field(self, field, 'exam_name')
        groups = []
        confirmed_fields = []
        # An exact exam anchor still identifies the same event when only
        # its OCR score is low. Keep that warning on the event's exam field.
        same_exam = (checked and checked[0] and explicit_body
                     and field.get('status') == 'extracted'
                     and checked[1]['review_reason'] == 'low_confidence')
        if checked and checked[0] and (not checked[1]['needs_review'] or same_exam):
            confirmed_fields.append(('exam_name', checked[0], self.ids(field.get('evidence_ids')), field.get('raw_text')))
            name_ids = self.ids(field.get('evidence_ids'))
            context_sources = {**self.evidence, **{
                ref: replace(self.evidence[ref], text=self.selections.comparison_text(field, self.evidence[ref].text))
                for ref in name_ids}}
            groups = exam_context_groups(context_sources, name_ids, checked[0], REVIEW_THRESHOLD,
                                               quote=field.get('raw_text'))
        elif explicit_body:
            groups = self._observed_exam_anchor(event,field)
        if explicit_body:
            location = (event.get('fields') or {}).get('location') or {}
            checked_location = check_field(self, location, 'location')
            if checked_location and checked_location[0] and not checked_location[1]['needs_review']:
                confirmed_fields.append(('location', checked_location[0], self.ids(location.get('evidence_ids')), location.get('raw_text')))
                groups += location_context_groups(self.evidence, self.ids(location.get('evidence_ids')),
                                                       checked_location[0], REVIEW_THRESHOLD)
            groups += appointment_context_groups(self.evidence, confirmed_fields, REVIEW_THRESHOLD)
        date_field = (event.get('fields') or {}).get('date') or {}
        checked_date = check_field(self, date_field, 'date')
        date_value = (checked_date[0] if checked_date and not checked_date[1]['needs_review']
                      and not context_date_sources(self.evidence, date_field) else None)
        clocks = []
        for clock in event.get('times') or []:
            checked_clock = check_time(self, clock)
            if checked_clock and not checked_clock['needs_review'] and checked_clock['start']:
                clocks.append(checked_clock)
                if group := reservation_clock_context(self, clock, checked_clock, date_value):
                    groups.append(group)
        date_ids = set(self.ids(date_field.get('evidence_ids'))) if date_value else set()
        temporal_ids = date_ids | {ref for clock in clocks for ref in clock['evidence_ids']}
        for ref in temporal_ids:
            source = self.evidence[ref]
            if source.kind not in {'line', 'table_cell'} or source.input_needs_review:
                continue
            if appointment_temporal_context(self.selections.label_text(ref), date_value if ref in date_ids else None,
                                            [clock for clock in clocks if ref in clock['evidence_ids']]):
                groups.append({ref})
        if explicit_body:
            groups += self._reservation_source_groups(event)
        return groups

    def _reservation_source_groups(self, event):
        """A reservation's source slot can anchor a guide while its value needs review."""
        if event.get('basis') != 'reservation':
            return []
        basis = self.ids(event.get('basis_evidence_ids'))
        structure = self.selections.structure
        fields = [(event.get('fields') or {}).get('date') or {}]
        clocks = event.get('times') or []
        sources = {}
        for field, kind in [(f, 'date') for f in fields] + [(c, 'time') for c in clocks]:
            quote = field.get('raw_text')
            alternatives = {_norm(c.get('raw_text')) for c in field.get('candidates') or []
                            if c.get('raw_text')}
            if (not quote or len(alternatives) > 1 or field.get('review_reason') == 'conflict'
                    or self.selections.check(field, quote=quote)):
                continue
            for key in self.ids(field.get('evidence_ids')):
                item = self.evidence[key]
                if (item.kind not in {'line', 'table_cell'} or item.input_needs_review
                        or not structure.covers(basis, key) or any(
                            observation.get('role') in {'choice', 'unclear'} and any(
                                structure.covers([key], ref) for ref in observation.get('evidence_ids') or [])
                            for observation in self.selections.items.values())):
                    continue
                sources.setdefault(key, {'date': [], 'time': []})[kind].append(quote)
        return [frozenset([key]) for key, quotes in sources.items()
                if temporal_label_context(self.evidence[key].text, quotes['date'], quotes['time'])]

    def _neutral_instruction_heading_ids(self, raw, context_ids):
        """Accept only clear labels; these IDs never establish an event target."""
        body = [self.evidence[key] for key in self.ids(raw.get('body_evidence_ids'))]
        if not body or any(item.kind not in {'line', 'table_cell'} or _box(item) is None for item in body):
            return set()
        result = set()
        for key in context_ids:
            source = self.evidence[key]
            if (source.kind not in {'line', 'table_cell'} or source.handwritten or source.input_needs_review
                    or source.page not in self.image_pages or _box(source) is None
                    or not neutral_instruction_heading(source.text)
                    or not all(same_image(source, item) for item in body)):
                continue
            cell = self.selections.structure.cell(key)
            if cell and not neutral_instruction_heading(cell.text):
                continue  # A short line cannot hide a condition in its complete cell.
            read = self.reading.assess([key], source.text, require_all=True)
            if read.incomplete or read.weak_text or read.disagreement or read.uncertain:
                continue
            related = self.selections.structure.equivalent_ids(key)
            if any(related.intersection(targets) for targets in self.selection_links.values()):
                continue
            observations = [(ref, item) for ref, item in self.selections.items.items()
                            if isinstance(item.get('evidence_ids'), list)
                            and any(isinstance(ref, str) and ref in related for ref in item['evidence_ids'])]
            if any(ref in self.selections.invalid or ref in self.selections.conflicts
                   or item.get('role') in {'choice', 'unclear'} for ref, item in observations):
                continue
            result.add(key)
        return result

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
        neutral = self._neutral_instruction_heading_ids(raw, set(declared or ())) if explicit else set()
        if explicit and not scope:
            context = set(declared)
            body_ids = [key for key in ids if key not in context]
            if (preparation_heading_ids(self.evidence, context, body_ids) | neutral) == context:
                return context, True
            return set(), False
        common = set(common_preparation_heading_ids(
            self.evidence, [key for key in ids if key not in (declared or [])], self.selections)) & set(declared or [])
        common_targets = set()
        targets = {}
        seen = set()
        for event in events:
            key = event.get('event_id')
            if key not in scope:
                continue
            if key in seen:
                return set(), not explicit
            seen.add(key)
            refs = self.ids([ref for value in (event.get('fields') or {}).values() if value
                             for ref in value.get('evidence_ids') or []])
            common_scope = [re.fullmatch(
                r'(?:이\s*문서(?:의|에\s*기재된)?\s*)?(?:모든|전체|각)\s*(검사|예약|진료)\s*'
                r'(?:의\s*)?공통\s*(?:준비\s*)?안내(?:문|사항)?', self.evidence[c].text.strip()) for c in common]
            if (common_scope and all(match and (match[1] == '예약' or
                    event.get('kind') == ('exam' if match[1] == '검사' else 'clinic')) for match in common_scope)
                    and refs and all(any(same_image(self.evidence[ref], self.evidence[c])
                                         for c in common) for ref in refs)):
                common_targets.add(key)
            proven = self._event_context_groups(event, 'body_evidence_ids' in raw)
            if explicit:
                proven = proven + [{ref} for ref in self._event_date_heading_ids(event) if ref in declared]
            targets[key] = ([projected for group in proven
                             if (projected := self.selections.structure.project(group, declared))
                             and not projected <= neutral]
                            if explicit else proven)
        groups = [group for target in targets.values() for group in target]
        context = set(declared) if explicit else set().union(*(group for group in groups if group <= set(ids)))
        if not context:
            return set(), True
        body = [self.evidence[key] for key in ids if key not in context
                and self.evidence[key].kind != 'selection_mark']
        covered = common | neutral | set().union(*(group for group in groups if group <= context))
        valid = (context == covered and set(targets) == set(scope)
                 and all(key in common_targets or any(group <= context for group in targets[key]) for key in scope)
                 and bool(body) and all(any(same_image(self.evidence[key], item) for item in body) for key in context))
        # Older responses have no role field; uncertain context stays in the full quote.
        return (context, True) if valid else (set(), not explicit)

    def instruction_source_context(self, raw, events):
        """Recognize source labels without requiring the proposed schedule link."""
        context, valid = self.instruction_context(raw, events)
        if valid or 'context_evidence_ids' not in raw:
            return context, valid
        declared = raw.get('context_evidence_ids')
        ids = self.ids(raw.get('evidence_ids'))
        if (not isinstance(declared, list) or any(not isinstance(key, str) or key not in ids for key in declared)
                or len(set(declared)) != len(declared)):
            return set(), False
        context = set(declared)
        body = [self.evidence[key] for key in ids if key not in context
                and self.evidence[key].kind != 'selection_mark']
        groups = [group for event in events for group in self._event_context_groups(event, True)]
        groups = [projected for group in groups
                  if (projected := self.selections.structure.project(group, context))]
        headings = preparation_heading_ids(self.evidence, context, [key for key in ids if key not in context])
        headings |= self._neutral_instruction_heading_ids(raw, context)
        covered = (headings | set().union(*(group for group in groups if group <= context))
                   | (context & self._linked_date_heading_ids(raw, events)))
        valid = (bool(body) and covered == context
                 and all(any(same_image(self.evidence[key], item) for item in body) for key in context))
        return (context, True) if valid else (set(), False)

    def _event_date_heading_ids(self, event):
        """Printed lines that hold only this event's date, such as '☆ 수술일 12월 8일'.

        Such a line tells which visit a guide belongs to even when the date itself still needs
        review (no year, a misread digit). The date warning stays on the event; it must not
        become a content or link warning on every guide printed under that line.
        Lines that mix the date with prose are left to the regular checks.
        """
        field = (event.get('fields') or {}).get('date') or {}
        # Only when no date value was settled: a line that disagrees with a read date, or a date
        # under conflict or with several candidates, is not a proven heading.
        if (field.get('value') or field.get('review_reason') in {'conflict', 'ambiguous'}
                or len(field.get('candidates') or []) > 1):
            return set()
        result = set()
        for key in self.ids(field.get('evidence_ids')):
            item = self.evidence[key]
            if (item.kind in {'line', 'table_cell'} and not item.input_needs_review and not item.handwritten
                    and _DATE_HEADING.fullmatch(item.text.strip())):
                result.add(key)
        return result

    def _linked_date_heading_ids(self, raw, events):
        scope = raw.get('applies_to') or []
        return set().union(*(self._event_date_heading_ids(event) for event in events
                             if event.get('event_id') in scope))

    def _instruction_quotes(self, instructions: list[dict], events: list[dict]):
        order = {key: index for index, key in enumerate(self.evidence)}
        quotes, body_quotes, valid_roles = [], [], []
        for raw in instructions:
            ids = self.ids(raw.get('evidence_ids'))
            if 'body_evidence_ids' in raw:
                ids.sort(key=order.__getitem__)
            headers = instruction_headers(self.evidence, ids, structure=self.selections.structure)
            symbols = self.selections.marker_citation_ids(raw)
            context, valid = self.instruction_source_context(raw, events)
            valid = valid and valid_instruction_roles(raw, self.evidence, self.selection_links,
                                                      require_marks=not self.selections.enabled,
                                                      visual_text_ids=self.selections.text_citation_ids(raw),
                                                      visual_marker_ids=symbols,
                                                      structural_ids=headers)
            sources = [(order[key], self.selections.comparison_text(
                raw, self.selections.instruction_source(raw, key, text))) for key, text in instruction_sources(
                self.evidence, ids, REVIEW_THRESHOLD, raw.get('text'), visual=self.selections.enabled)
                       if key not in symbols]
            scope = raw.get('applies_to')
            complete_ids = all(key in self.evidence for key in raw.get('evidence_ids') or [])
            quote = InstructionQuote(
                text=self.selections.instruction_quote(raw), sources=tuple(sources),
                condition=raw.get('condition') or None,
                scope=tuple(sorted(set(scope))) if scope is not None else None,
                allow_split=(raw.get('status') == 'extracted' and not raw.get('review_reason')
                             or raw.get('status') == 'needs_review' and raw.get('review_reason') == 'unclear_event_link')
                            and complete_ids and valid,
                headers=frozenset(order[key] for key in headers
                                  | (context if not scope and valid else set())),
                decorations=frozenset(order[key] for key in self.selections.decoration_ids(raw)),
                literal_sources=frozenset(order[key] for key in ids
                                         if self.evidence[key].handwritten or self.evidence[key].input_needs_review),
                body_sources=frozenset(order[key] for key in self.ids(raw.get('body_evidence_ids'))),
            )
            quotes.append(quote)
            context_order = {order[key] for key in context} if scope else set()
            body_quotes.append(InstructionQuote(
                text=quote.text, sources=tuple(pair for pair in quote.sources if pair[0] not in context_order),
                condition=quote.condition, scope=quote.scope, allow_split=quote.allow_split, headers=quote.headers,
                decorations=quote.decorations, literal_sources=quote.literal_sources,
                body_sources=quote.body_sources,
            ))
            valid_roles.append(valid)
        return quotes, body_quotes, valid_roles

    def coalesce_instructions(self, instructions: list[dict], events: list[dict]) -> list[dict]:
        quotes, _, _ = self._instruction_quotes(instructions, events)
        replacements, removed = {}, set()
        for indices, text in coalesced_instruction_quotes(quotes):
            items = [instructions[i] for i in indices]
            if any(item.get('_table_value_incomplete') or item.get('_table_scope_unresolved') for item in items):
                continue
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


def check_field(checker: EvidenceContext, item: dict, target: str, *, path=None, anchor_ids=()):
    if not item:
        return None
    value, raw_text = item.get('value'), item.get('raw_text')
    if item.get('status') == 'absent' and value is None and not raw_text:
        return None
    ids = checker.ids(item.get('evidence_ids'))
    decision = ReviewDecision.from_model(item, evidence_ids=ids)
    image_confirmed = checker.image_confirmed(item)
    if target == 'date' and value is not None and not _valid_date(value):
        value = None
        decision.require(IssueKind.INTERPRETATION, 'invalid_date', 'invalid_format', ids)
    elif not ids or any(key not in checker.evidence for key in item.get('evidence_ids') or []):
        decision.require(IssueKind.INTERPRETATION, 'missing_evidence', 'insufficient_evidence', ids, preserve_reason=True)
    elif target == 'date' and not image_confirmed and not checker.contains(ids, raw_text):
        decision.require(IssueKind.INTERPRETATION, 'quote_mismatch', 'insufficient_evidence', ids)
    elif target != 'date' and not image_confirmed and not name_supported(checker.evidence, ids, raw_text, value,
                                               target=target, anchor_ids=anchor_ids):
        decision.require(IssueKind.INTERPRETATION, 'value_mismatch', 'insufficient_evidence', ids, preserve_reason=True)
    if target == 'date' and value is not None and not (
            dates_for_quote(raw_text, raw_text) == {value} if image_confirmed
            else checker.date_supported(ids, raw_text, value)):
        value = None
        decision.require(IssueKind.INTERPRETATION, 'date_not_supported', 'insufficient_evidence', ids)
    if value is None and decision.status == 'extracted':
        decision.require(IssueKind.INTERPRETATION, 'missing_value', 'incomplete', ids)
    candidates = _candidates(checker, item.get('candidates'), 'date' if target == 'date' else 'text')
    checker.check_selection(decision, item, ids, candidates, target=target)
    value, keep = resolve_candidates(value, decision, candidates, ids)
    confidence = (checker.reading.confidence(target, value) if image_confirmed
                  else checker.reading.apply_score(decision, ids, target, value, raw_text))
    if image_confirmed:
        decision.observe(IssueKind.READING, 'full_image_source_confirmed', ids)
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
    if not checker.contains(ids, raw_text):
        recovered = equivalent_clock_quote([checker.evidence[key].text for key in ids
                                             if checker.evidence[key].kind in {'line', 'table_cell'}], raw_text)
        if recovered:
            raw_text = recovered
            item = {**item, 'raw_text': recovered}
    decision = ReviewDecision.from_model(item, evidence_ids=ids)
    reservation_clock = (bool(start) and start != '__invalid__' and not end
                         and reservation_clock_supported(checker, ids, raw_text, {start}))
    if '__invalid__' in (start, end):
        start = None if start == '__invalid__' else start
        end = None if end == '__invalid__' else end
        decision.require(IssueKind.INTERPRETATION, 'invalid_time', 'invalid_format', ids)
    elif start and end and end < start:
        decision.require(IssueKind.INTERPRETATION, 'reversed_time_range', 'invalid_format', ids)
    elif not ids or any(key not in checker.evidence for key in item.get('evidence_ids') or []):
        decision.require(IssueKind.INTERPRETATION, 'missing_evidence', 'insufficient_evidence', ids, preserve_reason=True)
    elif not checker.contains(ids, raw_text) and not reservation_clock:
        decision.require(IssueKind.INTERPRETATION, 'quote_mismatch', 'insufficient_evidence', ids)
    if start is None and decision.status == 'extracted':
        decision.require(IssueKind.INTERPRETATION, 'missing_time', 'incomplete', ids)
    if start and end and raw_text and is_clock_range(raw_text):
        supported = checker.contains(ids, raw_text) and time_range_supported(raw_text, start, end)
    else:
        supported = checker.temporal(ids, raw_text, {v for v in (start, end) if v},
                                     lambda text: times_in(text, allow_ambiguous=False))
        if not supported and start and not end:
            supported = reservation_clock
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
    from .reservation_date import recover_event_date
    raw = recover_event_date(checker.evidence, raw, structure=checker.selections.structure)
    if context_only_event(checker.evidence, raw):
        return None
    current_day = same_visit_date(checker.evidence, raw)
    if current_day:
        raw = {**raw, 'fields': {**raw.get('fields', {}), 'date': current_day}}
    fields, times, paths = {}, [], []
    anchors = set()
    for item in [*(raw.get('fields') or {}).values(), *(raw.get('times') or [])]:
        if item and item is not (raw.get('fields') or {}).get('location') and item.get('status') == 'extracted':
            anchors.update(checker.ids(item.get('evidence_ids')))
    for name in ('date', 'department', 'exam_name', 'location'):
        field_path = f'{path}.fields.{name}'
        checked = check_field(checker, (raw.get('fields') or {}).get(name) or {}, name,
                              path=field_path, anchor_ids=anchors)
        if checked is not None:
            value, metadata = checked
            fields[name] = dict(value=value, **metadata)
            paths.append((field_path, fields[name]))
    if (raw.get('kind') != 'clinic' and not current_day
            and context_date_sources(checker.evidence, (raw.get('fields') or {}).get('date') or {})
            and 'date' in fields):
        fields['date'].update(value=None, status='needs_review', needs_review=True, review_reason='insufficient_evidence')
        if checker.diagnostics is not None:
            checker.diagnostics.add(checker.document_id, f'{path}.fields.date', IssueKind.INTERPRETATION,
                                    'context_date', fields['date']['evidence_ids'], fields['date'])
    date_field = fields.get('date')
    if (date_field and date_field['value'] and not date_field['needs_review']
            and admission_date_unlabeled(checker.evidence, raw)):
        # 라벨 없는 날짜나 '신청일자'는 입원일일 가능성이 높아도 사용자가 확인한다.
        date_field.update(status='needs_review', needs_review=True, review_reason='ambiguous')
        if checker.diagnostics is not None:
            checker.diagnostics.add(checker.document_id, f'{path}.fields.date', IssueKind.INTERPRETATION,
                                    'admission_date_unlabeled', date_field['evidence_ids'], date_field)
    for index, raw_time in enumerate(raw.get('times') or []):
        time_path = f'{path}.times.{index}'
        checked = check_time(checker, raw_time, path=time_path)
        if checked is not None:
            times.append(checked)
            paths.append((time_path, checked))
    if raw.get('basis') == 'selected_exam' and not selected_exam_supported(
            checker.evidence, raw, REVIEW_THRESHOLD, selections=checker.selections) and not explicit_schedule_row(
            checker.evidence, raw, checker.selections):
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
    kind = raw.get('kind') if raw.get('kind') in set(EVENT_KINDS) else 'other'
    return dict(kind=kind, fields=fields, times=times)
