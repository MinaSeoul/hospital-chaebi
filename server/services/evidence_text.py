"""Text views for overlapping OCR representations and wrapped names."""
import math
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .vision import EvidenceItem


@dataclass(frozen=True)
class TablePosition:
    table_id: str
    kind: str | None
    row: int
    column: int


def table_positions(ocr: dict) -> dict[str, TablePosition]:
    positions = {}
    for table in ocr.get('tables') or []:
        if not isinstance(table, dict) or not isinstance(table.get('id'), str):
            continue
        for cell in table.get('cells') or []:
            if not isinstance(cell, dict) or not isinstance(cell.get('evidence_id'), str):
                continue
            row, column = cell.get('row_index'), cell.get('column_index')
            if (type(row) is int and row >= 0 and type(column) is int and column >= 0
                    and cell.get('row_span', 1) == 1 and cell.get('column_span', 1) == 1):
                positions[cell['evidence_id']] = TablePosition(table['id'], cell.get('kind'), row, column)
    return positions


def _norm(text: str) -> str:
    return re.sub(r'\s+', '', text).casefold()


def _box(item):
    box = item.bbox
    if not isinstance(box, list) or len(box) != 4:
        return None
    if not all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1 for v in box):
        return None
    return box if box[0] < box[2] and box[1] < box[3] else None


def _frame(item):
    parts = re.split(r':(?:line|table|mark|paragraph|content|custom):', item.source_id, maxsplit=1)
    return parts[0] if len(parts) == 2 else None


def same_image(a, b):
    frame = _frame(a)
    return frame is not None and a.page == b.page and frame == _frame(b)


def _covered(inner, outer):
    a, b = _box(inner), _box(outer)
    if not a or not b or not same_image(inner, outer):
        return False
    overlap = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return overlap >= 0.8 * (a[2] - a[0]) * (a[3] - a[1])


def overlapping_text(a, b):
    """A line and its containing cell share OCR uncertainty."""
    return (a.kind == 'table_cell' or b.kind == 'table_cell') and (
        _covered(a, b) or _covered(b, a)) and (
        _norm(a.text) in _norm(b.text) or _norm(b.text) in _norm(a.text))


def instruction_headers(evidence: dict[str, 'EvidenceItem'], ids: list[str]) -> frozenset[str]:
    cells = [item for item in evidence.values() if item.kind == 'table_cell' and item.table_position]

    def position(item):
        if item.table_position:
            return item.table_position
        containing = [cell for cell in cells if _covered(item, cell) and _norm(item.text) in _norm(cell.text)]
        return containing[0].table_position if len(containing) == 1 else None

    positions = {key: position(evidence[key]) for key in ids if evidence[key].kind != 'selection_mark'}
    return frozenset(key for key, header in positions.items()
                     if header and header.kind == 'columnHeader'
                     and _norm(evidence[key].text) in {'금식', '금식시간'}
                     and any(body and body.table_id == header.table_id and body.kind != 'columnHeader'
                             and body.column == header.column and body.row > header.row
                             and same_image(evidence[key], evidence[other])
                             for other, body in positions.items()))


_CLOCK = r'(?:[01]?\d|2[0-3]):[0-5]\d'
_FASTING_CHOICE = re.compile(rf'(?:검사)?\((전일[,/·]당일|당일[,/·]전일)\)({_CLOCK})시부터금식')
_FASTING_DETAIL = re.compile(rf'(?:검사)?(전일|당일)(?:\(({_CLOCK})\)|({_CLOCK}))시부터금식')


def _selected_line(line, marks):
    box = _box(line)
    if not box:
        return False
    height = box[3] - box[1]
    return any(_box(mark) and same_image(line, mark)
               and 0 <= box[0] - mark.bbox[2] <= 2 * height
               and box[1] - .25 * height <= (mark.bbox[1] + mark.bbox[3]) / 2 <= box[3] + .25 * height
               for mark in marks)


def _collapse_fasting_choices(items, texts, marks, quote):
    details = [(item, _FASTING_DETAIL.fullmatch(_norm(item.text))) for item in items if item.short_id in texts]
    details = [(item, match) for item, match in details if match]
    values = {(match[1], match[2] or match[3]) for _, match in details}
    if len(values) != 1:
        return
    day, clock = next(iter(values))
    for item in items:
        choice = _FASTING_CHOICE.fullmatch(_norm(item.text)) if item.short_id in texts else None
        if (not choice or choice[2] != clock or day not in re.split(r'[,/·]', choice[1])
                or _norm(item.text) in _norm(quote)):
            continue
        # The repeated form is redundant only when a checked, explicit day/time agrees.
        if (not item.low_confidence_words and _selected_line(item, marks)
                and any(same_image(item, detail) and not detail.low_confidence_words
                        and _selected_line(detail, marks) for detail, _ in details)):
            texts.pop(item.short_id)


def instruction_sources(evidence: dict[str, 'EvidenceItem'], ids: list[str], threshold: float,
                        quote: str | None = None):
    items = [evidence[key] for key in ids]
    marks = [item for item in items if item.kind == 'selection_mark']
    selected = bool(marks) and all(item.state == 'selected' and item.selection_confidence is not None
                                  and threshold <= item.selection_confidence <= 1 for item in marks)
    texts = {item.short_id: item.text for item in items if item.kind != 'selection_mark'}
    for cell in (item for item in items if item.kind == 'table_cell'):
        text = cell.text
        if text.strip() == ':selected:' and selected:
            texts.pop(cell.short_id)
            continue
        tokens = re.findall(r':(?:un)?selected:', text)
        if tokens:
            if tokens != [':selected:'] or not selected or not any(_covered(mark, cell) for mark in marks):
                continue
            text = text.replace(':selected:', '', 1).strip()
            texts[cell.short_id] = text
        lines = [item for item in items if item.kind == 'line' and _covered(item, cell)]
        lines.sort(key=lambda item: (item.bbox[1], item.bbox[0]))
        if lines and _norm(''.join(item.text for item in lines)) == _norm(text):
            texts.pop(cell.short_id)
    if selected and quote:
        _collapse_fasting_choices(items, texts, marks, quote)
    return [(key, texts[key]) for key in ids if key in texts]


def _follows(a, b):
    left, right = _box(a), _box(b)
    if not left or not right or not same_image(a, b):
        return False
    ah, bh = left[3] - left[1], right[3] - right[1]
    return (0.5 <= ah / bh <= 2 and right[1] > left[1] + 0.5 * min(ah, bh)
            and -0.25 * min(ah, bh) <= right[1] - left[3] <= 1.2 * max(ah, bh)
            and abs(left[0] - right[0]) <= max(0.015, min(ah, bh)))


def _between(a, b, other):
    box = _box(other)
    if not box or not same_image(a, other):
        return False
    center = (box[1] + box[3]) / 2
    return ((a.bbox[1] + a.bbox[3]) / 2 < center < (b.bbox[1] + b.bbox[3]) / 2
            and min(a.bbox[2], box[2]) > max(a.bbox[0], box[0]))


def _name_source_groups(evidence: dict[str, 'EvidenceItem'], ids: list[str]):
    items = [evidence[key] for key in ids if evidence[key].kind != 'selection_mark']
    groups = [(frozenset([item.short_id]), item.text) for item in items]
    lines = sorted((item for item in items if item.kind == 'line' and _box(item)),
                   key=lambda item: (item.page, item.bbox[1], item.bbox[0]))
    all_lines = [item for item in evidence.values() if item.kind == 'line']
    cells = [item for item in evidence.values() if item.kind == 'table_cell']
    memberships = {line.short_id: frozenset(cell.short_id for cell in cells if _covered(line, cell))
                   for line in lines}
    # A missing line, column change or ambiguous continuation breaks the quote.
    for first in lines:
        chain, current, keys = [first.text], first, {first.short_id}
        while True:
            following = [item for item in lines if _follows(current, item)
                         and memberships[current.short_id] == memberships[item.short_id] and not any(
                other.short_id not in {current.short_id, item.short_id} and _between(current, item, other)
                for other in all_lines)]
            if len(following) != 1:
                break
            current = following[0]
            chain.append(current.text)
            keys.add(current.short_id)
            groups.append((frozenset(keys), '\n'.join(chain)))
    for cell in cells:
        covered = frozenset(line.short_id for line in lines if _covered(line, cell))
        inside = frozenset(line.short_id for line in all_lines if _box(line) and _covered(line, cell))
        if len(covered) >= 2 and covered == inside:
            groups.append((covered, cell.text))
    return groups


def name_sources(evidence: dict[str, 'EvidenceItem'], ids: list[str]) -> list[str]:
    return [text for _, text in _name_source_groups(evidence, ids)]


def exam_context_groups(evidence: dict[str, 'EvidenceItem'], ids: list[str], value: str,
                        threshold: float) -> list[frozenset[str]]:
    """Require the complete exam name, allowing only an explicit field label."""
    sources = instruction_sources(evidence, ids, threshold)
    groups = [(frozenset([key]), text) for key, text in sources]
    groups += [group for group in _name_source_groups(evidence, [key for key, _ in sources])
               if len(group[0]) > 1]
    wanted = _norm(value)
    return [keys for keys, text in groups
            if re.sub(r'^(?:검사명|검사항목)[:：]', '', _norm(text)) == wanted]


def name_supported(evidence: dict[str, 'EvidenceItem'], ids: list[str], raw_text: str | None,
                   value: str | None) -> bool:
    quote = _norm(raw_text or value or '')
    if not quote or not value:
        return False
    wanted = _norm(value)
    same_name = re.sub(r'[()（）]', '', quote) == re.sub(r'[()（）]', '', wanted)
    return any(quote in _norm(source) and (wanted in _norm(source) or same_name)
               for source in name_sources(evidence, ids))
