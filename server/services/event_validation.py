"""Evidence roles for visit context, selected examinations and estimated clocks."""
import re

from .evidence_text import EvidenceStructure, same_image, selection_supported
from .evidence_validation import appointment_temporal_context, dates_in, times_in


_CURRENT_DATE = re.compile(r'^(?:(?:현재|이번|오늘)\s*)?진료\s*(?:일자|일시|일)\s*[:：]?\s*')
_AFTER_VISIT = re.compile(r'(?:오늘\s*진료\s*후|진료\s*후\s*안내|외래\s*(?:진료\s*[·ㆍ/]?\s*)?검사\s*안내)')
_CLOCK = r'(?:(?:오전|오후|AM|PM)\s*)?\d{1,2}\s*(?::\s*\d{2}|시(?!\s*간)(?:\s*\d{1,2}\s*분|\s*반)?)'
_CLOCKS = re.compile(rf'{_CLOCK}(?:\s*(?:~|～|–|—|-|부터)\s*{_CLOCK}\s*(?:까지)?)?', re.I)
_ESTIMATE_BEFORE = re.compile(r'(?<![가-힣])(?:약|대략|대강|예상(?:\s*(?:시각|시간))?)\s*[:：]?\s*$', re.I)
_ESTIMATE_AFTER = re.compile(r'^\s*(?:(?:경|쯤)(?:에)?|정도|전후|예상)(?![가-힣])')
_CARE_TITLE = re.compile(r'^[가-힣A-Za-z/·ㆍ()\s]*(?:검사|시술|수술|퇴원)\s*후\s*(?:생활\s*)?(?:유의\s*사항|주의\s*사항|안내)\s*$')
_ADMISSION_DATE_LABEL = re.compile(r'입원\s*(?:예정\s*)?(?:일자|일시|날짜|일)(?!\s*수)')
_PREPARATION_TITLE = re.compile(r'(?:검사|시술|수술)\s*(?:전|준비)\s*(?:안내|주의|준비)|예약\s*(?:안내|확인)')


def grounded_event_references(evidence, raw, *, structure=None):
    """Recover an omitted label ID only from the event's own exact source quote."""
    basis = raw.get('basis_evidence_ids')
    if (not isinstance(basis,list) or not basis
            or any(not isinstance(key,str) or key not in evidence for key in basis)):
        return raw
    structure = structure or EvidenceStructure(evidence)
    fields = dict(raw.get('fields') or {})
    changed = False
    for name in ('exam_name','department','location'):
        value = fields.get(name) or {}
        quote = value.get('raw_text')
        if value.get('evidence_ids') != [] or not isinstance(quote,str) or not quote.strip():
            continue
        matches = [key for key in basis if evidence[key].kind in {'line','table_cell'}
                   and not evidence[key].input_needs_review
                   and re.sub(r'\s+','',evidence[key].text) == re.sub(r'\s+','',quote)]
        if not matches or len({structure.units[key] for key in matches}) != 1:
            continue
        fields[name] = {**value,'evidence_ids':[matches[0]]}
        changed = True
    return {**raw,'fields':fields} if changed else raw


def guide_document_type(output, evidence):
    """Correct a standalone aftercare heading; never discard a model's events."""
    kind = output.get('doc_type') or 'unknown'
    if kind != 'preparation_guide' or output.get('events'):
        return kind
    items = list(evidence.values())
    for title in items:
        box = title.bbox
        if (title.kind != 'line' or title.handwritten or title.input_needs_review
                or not box or len(box) != 4 or not (0 <= box[1] < box[3] <= .2)
                or box[2] - box[0] < .25 or not _CARE_TITLE.fullmatch(title.text.strip())
                or title.low_confidence_words):
            continue
        if not all(same_image(title, item) for item in items):
            continue
        if any(_PREPARATION_TITLE.search(item.text) for item in items):
            continue
        body = [evidence[key] for row in output.get('instructions') or []
                for key in row.get('evidence_ids') or [] if key in evidence]
        if body and all(item.bbox and item.bbox[1] >= box[3] for item in body):
            return 'care_guide'
    return kind


def estimated_clock(text: str, values: set[str]) -> bool:
    for match in _CLOCKS.finditer(text):
        if not (times_in(match.group()) & values):
            continue
        if (_ESTIMATE_BEFORE.search(text[:match.start()])
                or _ESTIMATE_AFTER.match(text[match.end():])):
            return True
    return False


def context_date_sources(evidence, field):
    """A current-visit header in an after-visit document is not a reservation."""
    value = field.get('value')
    sources = [evidence[key] for key in field.get('evidence_ids') or [] if key in evidence]
    if not value or not sources:
        return []
    anchors = [item for item in sources if item.kind != 'selection_mark'
               and _CURRENT_DATE.match(item.text.strip()) and dates_in(item.text) == {value}]
    if not anchors:
        return []
    # A separate explicit reservation date prevents treating the value as context only.
    if any(value in dates_in(item.text) and re.search(r'예약|다음\s*진료|검사\s*일', item.text)
           for item in sources):
        return []
    return [anchor for anchor in anchors if any(
        same_image(anchor, item) and _AFTER_VISIT.search(item.text) for item in evidence.values())]


def same_visit_date(evidence, event):
    """Resolve a current-day table row only through its own spanning row label."""
    if event.get('kind') != 'exam':
        return None
    field = (event.get('fields') or {}).get('date') or {}
    if field.get('review_reason') not in {None, 'incomplete'}:
        return None
    names = [evidence[key] for key in ((event.get('fields') or {}).get('exam_name') or {}).get('evidence_ids') or []
             if key in evidence and evidence[key].bbox and evidence[key].kind in {'line', 'table_cell'}]
    structure = EvidenceStructure(evidence)
    def table_id(item):
        cell = structure.cell(item.short_id)
        return cell.source_id.rsplit(':cell:', 1)[0] if cell and ':cell:' in cell.source_id else None
    labels = [item for item in evidence.values() if item.kind == 'table_cell' and item.bbox and not item.input_needs_review
              and not item.low_confidence_words and not item.handwritten
              and re.fullmatch(r'(?:진료\s*)?당일\s*검사', item.text.strip())
              and names and all(same_image(item, name) and table_id(item) is not None and table_id(item) == table_id(name)
                      and item.bbox[2] <= name.bbox[0]
                      and item.bbox[1] <= name.bbox[1] < name.bbox[3] <= item.bbox[3] for name in names)]
    if not labels:
        return None
    anchors = [item for item in evidence.values() if not item.input_needs_review and not item.handwritten
               and not item.low_confidence_words and _CURRENT_DATE.match(item.text.strip())
               and len(dates_in(item.text)) == 1 and all(same_image(item, label) for label in labels)]
    dates = set().union(*(dates_in(item.text) for item in anchors))
    if len(dates) != 1 or (field.get('value') and field['value'] not in dates):
        return None
    value = next(iter(dates))
    anchor = anchors[0]
    return dict(value=value, raw_text=anchor.text, status='extracted', review_reason=None,
                evidence_ids=[anchor.short_id, *[label.short_id for label in labels]], selection_ids=[], candidates=[])


def admission_date_unlabeled(evidence, event) -> bool:
    """An admission date is confirmed only by an admission-date label in its own cited lines."""
    if event.get('kind') != 'admission':
        return False
    field = (event.get('fields') or {}).get('date') or {}
    sources = [evidence[key] for key in field.get('evidence_ids') or []
               if key in evidence and evidence[key].kind != 'selection_mark']
    return not any(_ADMISSION_DATE_LABEL.search(item.text) for item in sources)


def context_only_event(evidence, event) -> bool:
    fields = event.get('fields') or {}
    if event.get('kind') != 'clinic' or (fields.get('exam_name') or {}).get('value'):
        return False
    anchors = context_date_sources(evidence, fields.get('date') or {})
    if not anchors:
        return False
    # A distinct appointment clock may establish a real visit even in an after-visit form.
    return all(all(key in {item.short_id for item in anchors} for key in clock.get('evidence_ids') or [])
               for clock in event.get('times') or [])


def selected_exam_supported(evidence, event, threshold, *, selections=None):
    ids = event.get('basis_evidence_ids') or []
    field = (event.get('fields') or {}).get('exam_name') or {}
    name_ids = field.get('evidence_ids') or []
    if not ids or any(key not in evidence for key in ids) or not name_ids:
        return False
    if selections is not None and selections.enabled:
        text_ids = {key for key in name_ids if key in evidence and evidence[key].kind != 'selection_mark'}
        return (selections.selected(field) and bool(text_ids) and text_ids <= set(ids)
                and all(same_image(evidence[name_ids[0]], evidence[key]) for key in ids))
    return selection_supported(evidence, list(dict.fromkeys(ids + name_ids)), threshold,
                               quote=field.get('raw_text') or field.get('value'))


def explicit_schedule_row(evidence, event, selections):
    """A dated schedule row establishes a booking without a checkbox."""
    fields = event.get('fields') or {}
    name = next((fields[key] for key in ('exam_name', 'department')
                 if (fields.get(key) or {}).get('value')), {})
    date = fields.get('date') or {}
    groups = [name.get('evidence_ids') or [], date.get('evidence_ids') or []]
    if not name.get('value') or not date.get('value') or not all(groups):
        return False
    cited = {key for group in groups for key in group}
    if any(key not in evidence for key in cited):
        return False
    if selections is not None and selections.enabled:
        for observation in selections.items.values():
            if (observation.get('role') in {'choice', 'unclear'}
                    and cited.intersection(observation.get('evidence_ids') or [])):
                return False
    elif any(evidence[key].kind == 'selection_mark' for key in event.get('basis_evidence_ids') or []
             if key in evidence):
        return False
    cells = [item for item in evidence.values() if item.kind == 'table_cell'
             and item.table_position and item.table_position.kind != 'columnHeader' and item.bbox]
    matched = []
    for group in groups:
        rows = None
        for key in group:
            source = evidence[key]
            if not source.bbox:
                return False
            covering = {(cell.table_position.table_id, cell.table_position.row, cell.page)
                        for cell in cells if same_image(cell, source)
                        and cell.bbox[0] - .003 <= source.bbox[0] and cell.bbox[1] - .003 <= source.bbox[1]
                        and cell.bbox[2] + .003 >= source.bbox[2] and cell.bbox[3] + .003 >= source.bbox[3]}
            rows = covering if rows is None else rows & covering
        matched.append(rows or set())
    common = matched[0] & matched[1]
    if len(common) != 1:
        return False
    table_id, row, page = next(iter(common))
    headers = {re.sub(r'\s+', '', item.text) for item in evidence.values()
               if item.table_position and item.table_position.table_id == table_id and item.page == page
               and item.table_position.row < row and item.table_position.kind == 'columnHeader'
               and not (item.handwritten or item.input_needs_review or item.low_confidence_words)
               and same_image(item, evidence[next(iter(cited))])}
    return bool(headers & {'날짜', '검사예약일', '예약일자', '진료일시', '검사일자'}
                and headers & {'항목', '검사명', '진료과'})


_PADDED_CLOCK = re.compile(r'(?<![\d가-힣])0([1-9])\s*시\s*([0-5]?\d)\s*분(?!\s*(?:전|후|동안))')


def _clock_text(text):
    return _PADDED_CLOCK.sub(lambda m: f'0{m[1]}:{int(m[2]):02d}', text)


def reservation_clock_supported(checker, ids, quote, values):
    """Accept zero-padded clocks only in an explicitly dated reservation block."""
    sources = [checker.evidence[key] for key in ids]
    if not sources or len(sources) > 3 or any(
            item.kind not in {'line', 'table_cell'} or item.handwritten or not item.bbox for item in sources):
        return False
    if not all(same_image(sources[0], item) for item in sources):
        return False
    ordered = sorted(sources, key=lambda item: (item.bbox[1], item.bbox[0]))
    if any(right.bbox[1] - left.bbox[3] > .06 or abs(right.bbox[0] - left.bbox[0]) > .1
           for left, right in zip(ordered, ordered[1:])):
        return False
    source = ' '.join(item.text for item in ordered)
    if not re.search(r'(?:예약|검진|검사|진료)\s*(?:일시|일자|일)\s*[:：]', source) or not dates_in(source):
        return False
    if not _PADDED_CLOCK.search(source) or re.search(r'오전|오후|\b(?:AM|PM)\b', source, re.I):
        return False
    def parse(text):
        return times_in(_clock_text(text), allow_ambiguous=False)
    compact = lambda text: re.sub(r'\s+', '', text or '').casefold()
    return bool(quote and compact(quote) in compact(source) and parse(quote) == values
                and parse(source) == values)


def reservation_clock_context(checker, raw, checked, date_value):
    ids = checker.ids(raw.get('evidence_ids'))
    if checked['needs_review'] or not checked['start'] or checked.get('end') or not date_value:
        return set()
    if not reservation_clock_supported(checker, ids, raw.get('raw_text'), {checked['start']}):
        return set()
    ordered = sorted((checker.evidence[key] for key in ids), key=lambda item: (item.bbox[1], item.bbox[0]))
    source = '\n'.join(checker.selections.label_text(item.short_id) for item in ordered)
    return set(ids) if appointment_temporal_context(_clock_text(source), date_value, [checked]) else set()
