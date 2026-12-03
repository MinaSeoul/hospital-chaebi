"""Recover a nearby exact instruction citation without choosing different prose."""
import re

from .evidence_text import _box, same_image
from .text_presentation import comparison_text
from .visual_reading import observation


# Only a nonsemantic label may be discarded. Exam/phase/condition headings must
# remain cited and pass the normal source-context check instead.
_LABELS = {'준비물', '준비사항', '주의사항', '안내사항', '안내'}
_MARK = re.compile(r':(?:un)?selected:|[□☐☑☒■▣✓✔√●○]')
_BOUNDARY = re.compile(r'경우|대상|환자|소아|성인|제외|아닌|하지|금지|중단|않|없|'
                       r'(?:검사|진료|수술|귀가|퇴원)\s*(?:전|후)')


def _has_selection(checker, keys):
    structure = checker.selections.structure
    related = set().union(*(structure.equivalent_ids(key) for key in keys))
    return (any(_MARK.search(checker.evidence[key].text) for key in related)
            or any(related.intersection(targets) or mark in related
                   for mark, targets in checker.selection_links.items())
            or any(related.intersection(item.get('evidence_ids') or [])
                   for item in checker.selections.items.values()))


def _local(checker, old, new):
    """A single adjacent prose slot or one explicit table row; no section scan."""
    a, b = _box(old), _box(new)
    if not a or not b or not same_image(old, new):
        return False
    structure = checker.selections.structure
    left, right = structure.cell(old.short_id), structure.cell(new.short_id)
    if left or right:
        if not left or not right or not left.table_position or not right.table_position:
            return False
        lp, rp = left.table_position, right.table_position
        if (lp.kind == 'columnHeader' or rp.kind == 'columnHeader'
                or (lp.table_id, lp.row) != (rp.table_id, rp.row)):
            return False
        # An uncited third cell can contain a patient condition or row choice.
        peers = [cell for cell in structure.cells if cell.table_position
                 and same_image(old, cell) and cell.table_position.table_id == lp.table_id
                 and cell.table_position.row == lp.row]
        if any(cell.input_needs_review or cell.handwritten or cell.low_confidence_words
               for cell in peers if cell.short_id not in {left.short_id, right.short_id}):
            return False
        if any(source.kind == 'selection_mark' and _box(source) and same_image(old, source)
               and min(a[1], b[1]) <= (source.bbox[1] + source.bbox[3]) / 2 <= max(a[3], b[3])
               for source in checker.evidence.values()):
            return False
        return all(cell.short_id in {left.short_id, right.short_id} or not cell.text.strip() for cell in peers)
    if old.kind != 'line' or new.kind != 'line':
        return False
    overlap = min(a[2], b[2]) - max(a[0], b[0])
    # Move forward only. A preceding section can never lend its instruction.
    if (overlap < .5 * min(a[2] - a[0], b[2] - b[0])
            or abs(a[0] - b[0]) > max(.03, min(a[3] - a[1], b[3] - b[1]))
            or not 0 <= b[1] - a[3] <= min(.08, 2 * max(a[3] - a[1], b[3] - b[1]))):
        return False
    equivalents = structure.equivalent_ids(old.short_id) | structure.equivalent_ids(new.short_id)
    for source in checker.evidence.values():
        box = _box(source)
        if (source.short_id in equivalents or not box or not same_image(old, source)
                or source.kind not in {'line', 'table_cell', 'selection_mark'}):
            continue
        horizontal = min(a[2], b[2], box[2]) - max(a[0], b[0], box[0])
        if horizontal > 0 and a[3] <= (box[1] + box[3]) / 2 <= b[1]:
            if source.text.strip() or source.kind == 'selection_mark':
                return False
    return True


def relocate_instruction_body(checker, raw, events):
    """Try a single full-text replacement; retain every semantic context source.

    Call only after citation roles are structurally valid. This does not alter
    model prose/status, borrow another page, resolve a choice, or score reading.
    The normal content, context, and reading validators still decide the result.
    """
    if (len(raw['body_evidence_ids']) != 1 or raw.get('condition')
            or raw['condition_evidence_ids'] or raw['selection_evidence_ids']
            or raw.get('selection_ids')):
        return raw
    old_id = raw['body_evidence_ids'][0]
    old = checker.evidence[old_id]
    if (old.input_needs_review or old.handwritten or old.low_confidence_words
            or _BOUNDARY.search(old.text) or _has_selection(checker, raw['evidence_ids'])):
        return raw
    text = comparison_text(raw.get('text') or '')
    if not text:
        return raw
    structure = checker.selections.structure
    old_cell = structure.cell(old_id)
    if old_cell and comparison_text(old_cell.text) != comparison_text(old.text):
        return raw
    for key in structure.equivalent_ids(old_id):
        read = observation(checker.evidence[key])
        if read and (read['status'] != 'clear' or comparison_text(read['transcript']) != comparison_text(old.text)):
            return raw
    matches = []
    for key, source in checker.evidence.items():
        if (key in raw['evidence_ids'] or source.kind not in {'line', 'table_cell'}
                or comparison_text(source.text) != text or not _local(checker, old, source)
                or _has_selection(checker, [key])):
            continue
        cell = structure.cell(key)
        # An exact line inside a longer cell can hide a condition or negation.
        if cell and comparison_text(cell.text) != text:
            continue
        matches.append(source)
    if not matches or len({structure.units[item.short_id] for item in matches}) != 1:
        return raw
    # Equivalent OCR line/cell views are one location; prefer the complete cell.
    source = next((item for item in matches if item.kind == 'table_cell'), matches[0])
    keep_old = comparison_text(old.text).rstrip(':：') not in _LABELS
    candidate = {**raw, 'body_evidence_ids': [source.short_id],
                 'context_evidence_ids': [*raw['context_evidence_ids'], *([old_id] if keep_old else [])],
                 'evidence_ids': [key for key in raw['evidence_ids'] if keep_old or key != old_id] + [source.short_id]}
    return candidate if checker.instruction_texts([candidate], events)[0] is not None else raw
