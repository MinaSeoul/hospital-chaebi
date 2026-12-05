"""Recover an omitted appointment date from the same labeled table row."""
import re

from .evidence_text import EvidenceStructure, same_image
from .evidence_validation import dates_in


DATE_HEADER = re.compile(r'^(?:다음)?(?:진료|검사|예약)?(?:일시|일자|날짜|일)$')


def recover_event_date(evidence, event, *, structure=None):
    fields = event.get('fields') or {}
    original = fields.get('date') or {}
    if (original.get('value') or original.get('candidates') or original.get('selection_ids')
            or original.get('review_reason') not in {None, 'incomplete', 'insufficient_evidence'}):
        return event
    structure = structure or EvidenceStructure(evidence)
    rows = set()
    for name in ('exam_name', 'department'):
        field = fields.get(name) or {}
        if field.get('status') != 'extracted' or not field.get('value'):
            continue
        for key in field.get('evidence_ids') or []:
            cell = structure.cell(key) if key in evidence else None
            if cell and cell.table_position and cell.table_position.kind != 'columnHeader':
                pos = cell.table_position
                rows.add((pos.table_id, pos.row, cell.page, cell.source_id.split(':table:')[0]))
    if len(rows) != 1:
        return event
    table, row, page, frame = next(iter(rows))
    matches = []
    for cell in structure.cells:
        pos = cell.table_position
        if (not pos or (pos.table_id, pos.row, cell.page, cell.source_id.split(':table:')[0]) != (table, row, page, frame)
                or cell.input_needs_review or cell.handwritten):
            continue
        dates = dates_in(cell.text)
        if len(dates) != 1:
            continue
        headers = [h for h in structure.cells if h.table_position and same_image(cell, h)
                   and h.table_position.table_id == table and h.table_position.column == pos.column
                   and h.table_position.row < row and h.table_position.kind == 'columnHeader']
        nearest = max(headers, key=lambda h: h.table_position.row, default=None)
        if (nearest and not nearest.input_needs_review and not nearest.handwritten
                and DATE_HEADER.fullmatch(re.sub(r'\s+', '', nearest.text))):
            matches.append((cell, next(iter(dates))))
    if len(matches) != 1:
        return event
    source, value = matches[0]
    return {**event, 'fields': {**fields, 'date': {
        'value': value, 'raw_text': source.text, 'status': 'extracted', 'review_reason': None,
        'evidence_ids': [source.short_id], 'selection_ids': [], 'candidates': [],
    }}}
