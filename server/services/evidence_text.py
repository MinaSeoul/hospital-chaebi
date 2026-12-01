"""Text views for overlapping OCR representations and wrapped names."""
import math
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .text_presentation import comparison_text, quote_in_source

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


def _cell_text(text):
    return _norm(re.sub(r':(?:un)?selected:', '', text))


class EvidenceStructure:
    """Resolve source containment without equating different rows or partial text."""
    def __init__(self, evidence):
        self.evidence = evidence
        self.cells = [item for item in evidence.values() if item.kind == 'table_cell' and _box(item)]
        self.containing = {}
        self.lines = {cell.short_id: [] for cell in self.cells}
        for item in evidence.values():
            if item.kind != 'line' or not _cell_text(item.text):
                continue
            matches = [cell for cell in self.cells if _covered(item, cell)
                       and _cell_text(item.text) in _cell_text(cell.text)]
            if len(matches) == 1:
                self.containing[item.short_id] = matches[0]
                self.lines[matches[0].short_id].append(item)
        for lines in self.lines.values():
            lines.sort(key=lambda item: (item.bbox[1], item.bbox[0]))
        self.units = {key: frozenset([key]) for key in evidence}
        for cell in self.cells:
            lines = self.lines[cell.short_id]
            complete = [line for line in lines if _cell_text(line.text) == _cell_text(cell.text)]
            if complete:
                for source in [cell, *complete]:
                    self.units[source.short_id] = frozenset([cell.short_id])
            elif lines and _cell_text(''.join(line.text for line in lines)) == _cell_text(cell.text):
                self.units[cell.short_id] = frozenset(line.short_id for line in lines)

    def cell(self, key):
        item = self.evidence.get(key)
        if item is None:
            return None
        return item if item.kind == 'table_cell' and _box(item) else self.containing.get(key)

    def equivalent_ids(self, key):
        """Only a complete line/cell match is interchangeable as a citation."""
        item = self.evidence.get(key)
        if item is None:
            return frozenset()
        cell = self.cell(key)
        if not cell or not _cell_text(item.text):
            return frozenset([key])
        return frozenset([key, *(source.short_id for source in [cell, *self.lines[cell.short_id]]
                                if self.units[source.short_id] == self.units[key])])

    def covers(self, ids, key):
        units = set().union(*(self.units.get(ref, frozenset()) for ref in ids))
        return key in self.units and self.units[key] <= units

    def project(self, group, onto):
        """Map a proven source group onto complete equivalent cited sources."""
        if not group or any(key not in self.units for key in group):
            return frozenset()
        units = set().union(*(self.units[key] for key in group))
        projected = frozenset(key for key in onto if key in self.units and self.units[key] <= units)
        covered = set().union(*(self.units[key] for key in projected))
        return projected if covered == units else frozenset()

    def header(self, key):
        cell = self.cell(key)
        if not cell or not cell.table_position:
            return None
        pos = cell.table_position
        headers = [item for item in self.cells if item.table_position
                   and same_image(item, cell) and item.table_position.table_id == pos.table_id
                   and item.table_position.column == pos.column and item.table_position.row < pos.row
                   and item.table_position.kind == 'columnHeader']
        if not headers:
            return None
        nearest = max(item.table_position.row for item in headers)
        headers = [item for item in headers if item.table_position.row == nearest]
        if len(headers) != 1:
            return None
        header = headers[0]
        return header if not (header.input_needs_review or header.low_confidence_words or header.handwritten) else None

    def ordinal_row_ids(self, key):
        """An explicit order column locates its row; it never selects an option."""
        cell = self.cell(key)
        header = self.header(key)
        if (not cell or not header or _norm(header.text) not in {'순서', '번호'}
                or cell.input_needs_review or cell.low_confidence_words
                or not re.fullmatch(r'(?:[0-9]+[.)]?|[①-⑳㉑-㉟])', cell.text.strip())):
            return frozenset()
        pos = cell.table_position
        peers = [other for other in self.cells if other.table_position
                 and other.table_position.table_id == pos.table_id and same_image(other, cell)
                 and other.table_position.row == pos.row and other.table_position.column != pos.column
                 and other.table_position.kind != 'columnHeader']
        return frozenset(key for peer in peers for key in
                         [peer.short_id, *(line.short_id for line in self.lines[peer.short_id])])


def overlapping_text(a, b):
    """A line and its containing cell share OCR uncertainty."""
    return (a.kind == 'table_cell' or b.kind == 'table_cell') and (
        _covered(a, b) or _covered(b, a)) and (
        _norm(a.text) in _norm(b.text) or _norm(b.text) in _norm(a.text))


def instruction_headers(evidence: dict[str, 'EvidenceItem'], ids: list[str], *, structure=None) -> frozenset[str]:
    structure = structure or EvidenceStructure(evidence)
    cells = [item for item in structure.cells if item.table_position]

    def position(item):
        cell = structure.cell(item.short_id)
        return cell.table_position if cell else None

    positions = {key: position(evidence[key]) for key in ids if evidence[key].kind != 'selection_mark'}
    headers = {key for key, header in positions.items()
                     if header and header.kind == 'columnHeader'
                     and _norm(evidence[key].text) in {
                         '금식', '금식시간', '순서', '번호', '진료후절차', '가야할곳(위치)',
                         '가셔야할곳', '위치', '장소', '준비사항', '주의사항', '안내사항',
                     }
                     and any(body and body.table_id == header.table_id and body.kind != 'columnHeader'
                             and body.column == header.column and body.row > header.row
                             and same_image(evidence[key], evidence[other])
                             for other, body in positions.items())}
    for key, body in positions.items():
        if not body or body.kind == 'columnHeader' or not re.fullmatch(r'[0-9①-⑳]+', evidence[key].text.strip()):
            continue
        if any(h.table_position.kind == 'columnHeader' and _norm(h.text) in {'순서', '번호'}
               and h.table_position.table_id == body.table_id and h.table_position.column == body.column
               and h.table_position.row < body.row and same_image(h, evidence[key])
               and not h.input_needs_review and not h.low_confidence_words
               for h in cells):
            headers.add(key)
    return frozenset(headers)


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


def _choice_text(text):
    return _norm(re.sub(r':(?:un)?selected:|[□☐☑☒■✓✔]', '', text))


def _selection_column(mark, cells):
    """Return the cell that confines a data-column checkbox."""
    containing = [cell for cell in cells if _covered(mark, cell)]
    if len(containing) != 1:
        return None
    cell = containing[0]
    pos = cell.table_position
    headers = [header for header in cells if header.table_position.table_id == pos.table_id
               and header.table_position.column == pos.column and header.table_position.row < pos.row
               and header.table_position.kind == 'columnHeader' and same_image(header, mark)]
    if not headers:
        return None
    header = max(headers, key=lambda item: item.table_position.row)
    if header.input_needs_review or header.low_confidence_words or not header.text.strip():
        return None
    if _norm(header.text) in {'선택', '선택여부', '체크', 'check', 'select', 'selection'}:
        return None
    return cell


def selection_links(evidence):
    """Map a selection mark to nearby text; geometry does not establish selection state."""
    marks = [item for item in evidence.values() if item.kind == 'selection_mark' and _box(item)]
    texts = [item for item in evidence.values() if item.kind in {'line', 'table_cell'}
             and _box(item) and _choice_text(item.text)]
    cells = [item for item in evidence.values() if item.kind == 'table_cell' and item.table_position and _box(item)]
    links = {}
    for mark in marks:
        candidates = []
        column = _selection_column(mark, cells)
        mx = (mark.bbox[0] + mark.bbox[2]) / 2
        my = (mark.bbox[1] + mark.bbox[3]) / 2
        for text in texts:
            if not same_image(mark, text):
                continue
            if column is not None and not _covered(text, column):
                continue
            left, top, right, bottom = text.bbox
            height = bottom - top
            gap = left - mark.bbox[2]
            # A circle around a value or a large cell is not a leading checkbox.
            if not (-.75 * height <= gap <= 2 * height
                    and mx <= left + .75 * height
                    and top - .2 * height <= my <= bottom + .2 * height
                    and mark.bbox[2] - mark.bbox[0] <= 3 * height
                    and .25 * height <= mark.bbox[3] - mark.bbox[1] <= 2 * height):
                continue
            # A single OCR line containing several choices cannot identify one option.
            if any(other is not mark and same_image(other, text)
                   and other.bbox[0] > mark.bbox[2]
                   and other.bbox[0] < right
                   and top <= (other.bbox[1] + other.bbox[3]) / 2 <= bottom
                   for other in marks):
                continue
            if len(re.findall(r':(?:un)?selected:|[□☐☑☒]', text.text)) > 1:
                continue
            score = abs(my - (top + bottom) / 2) / height + max(0, gap) / height
            candidates.append((score, text))
        lines = [pair for pair in candidates if pair[1].kind == 'line']
        candidates = sorted(lines or candidates, key=lambda pair: pair[0])
        if not candidates:
            links[mark.short_id] = ()
            continue
        score, closest = candidates[0]
        if any(other_score - score < .25 and _choice_text(other.text) != _choice_text(closest.text)
               for other_score, other in candidates[1:]):
            links[mark.short_id] = ()
            continue
        links[mark.short_id] = tuple(item.short_id for item in texts
                                    if item is closest or (_choice_text(item.text) == _choice_text(closest.text)
                                    and (_covered(item, closest) or _covered(closest, item))))
    return links


def selection_supported(evidence, ids, threshold, *, quote=None, links=None):
    if not ids or any(key not in evidence for key in ids):
        return False
    marks = [evidence[key] for key in ids if evidence[key].kind == 'selection_mark']
    if not marks:
        return False
    links = selection_links(evidence) if links is None else links
    quote = _choice_text(quote) if quote else None
    for mark in marks:
        score = mark.selection_confidence
        if (mark.state != 'selected' or type(score) not in (float, int)
                or not threshold <= score <= 1 or mark.input_needs_review):
            return False
        if not any(key in ids and (quote is None or _choice_text(evidence[key].text) in quote
                                  or quote in _choice_text(evidence[key].text))
                   for key in links.get(mark.short_id, ())):
            return False
    return True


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
                        quote: str | None = None, *, visual=False):
    items = [evidence[key] for key in ids]
    marks = [item for item in items if item.kind == 'selection_mark']
    selected = bool(marks) and all(item.state == 'selected' and item.selection_confidence is not None
                                  and threshold <= item.selection_confidence <= 1 for item in marks)
    def source_text(item):
        return re.sub(r':(?:un)?selected:', '', item.text).strip() if visual else item.text

    texts = {item.short_id: source_text(item) for item in items
             if item.kind != 'selection_mark' and source_text(item)}
    for cell in (item for item in items if item.kind == 'table_cell'):
        text = source_text(cell)
        if visual and not text:
            continue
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
        if lines and (_norm(''.join(source_text(item) for item in lines)) == _norm(text)
                      or any(_norm(source_text(line)) == _norm(text) for line in lines)):
            texts.pop(cell.short_id)
        else:
            # Keep the complete cell when a cited line covers only part of it.
            # Its other conditions and choices must still pass text validation.
            for line in lines:
                if _norm(line.text) in _norm(text):
                    texts.pop(line.short_id, None)
    if selected and quote and not visual:
        _collapse_fasting_choices(items, texts, marks, quote)
    return [(key, texts[key]) for key in ids if key in texts]


def cell_line_ids(evidence, cell, *, structure=None):
    """Textual containment for model citations, without asserting a selection."""
    structure = structure or EvidenceStructure(evidence)
    return [item.short_id for item in structure.lines.get(cell.short_id, ())]


def _follows(a, b):
    left, right = _box(a), _box(b)
    if not left or not right or not same_image(a, b):
        return False
    ah, bh = left[3] - left[1], right[3] - right[1]
    return (0.5 <= ah / bh <= 2 and right[1] > left[1] + 0.5 * min(ah, bh)
            and -0.25 * min(ah, bh) <= right[1] - left[3] <= 1.2 * max(ah, bh)
            and abs(left[0] - right[0]) <= max(0.015, min(ah, bh)))


def _inline_follows(a, b):
    left, right = _box(a), _box(b)
    if not left or not right or not same_image(a, b):
        return False
    ah, bh = left[3] - left[1], right[3] - right[1]
    overlap = min(left[3], right[3]) - max(left[1], right[1])
    return (0.4 <= ah / bh <= 2.5 and overlap >= .65 * min(ah, bh)
            and 0 <= right[0] - left[2] <= 2 * min(ah, bh))


def _between(a, b, other):
    box = _box(other)
    if not box or not same_image(a, other):
        return False
    center = (box[1] + box[3]) / 2
    vertical = ((a.bbox[1] + a.bbox[3]) / 2 < center < (b.bbox[1] + b.bbox[3]) / 2
                and min(a.bbox[2], box[2]) > max(a.bbox[0], box[0]))
    horizontal = (a.bbox[2] <= (box[0] + box[2]) / 2 <= b.bbox[0]
                  and min(a.bbox[3], b.bbox[3], box[3]) > max(a.bbox[1], b.bbox[1], box[1]))
    return vertical or horizontal


def _name_source_groups(evidence: dict[str, 'EvidenceItem'], ids: list[str]):
    items = [evidence[key] for key in ids if evidence[key].kind != 'selection_mark']
    groups = [(frozenset([item.short_id]), item.text) for item in items]
    lines = sorted((item for item in items if item.kind == 'line' and _box(item)),
                   key=lambda item: (item.page, item.bbox[1], item.bbox[0]))
    all_lines = [item for item in evidence.values() if item.kind == 'line']
    cells = [item for item in evidence.values() if item.kind == 'table_cell']
    # Centred wrapping need not share a left edge. Require the complete cell text.
    for cell in cells:
        contained = [line for line in lines if _covered(line, cell)]
        if (len(contained) > 1 and not cell.input_needs_review
                and _norm(''.join(line.text for line in contained)) == _norm(cell.text)):
            groups.append((frozenset(line.short_id for line in contained),
                           '\n'.join(line.text for line in contained)))
    memberships = {line.short_id: frozenset(cell.short_id for cell in cells if _covered(line, cell))
                   for line in lines}
    # A missing line, column change or ambiguous continuation breaks the quote.
    for first in lines:
        chain, current, keys = [first.text], first, {first.short_id}
        while True:
            following = [item for item in lines if item.short_id not in keys
                         and (_follows(current, item) or _inline_follows(current, item))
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
        if cell.input_needs_review:
            continue
        covered = frozenset(line.short_id for line in lines if _covered(line, cell))
        if len(covered) < 2:
            continue
        inside = frozenset(line.short_id for line in all_lines if _box(line) and _covered(line, cell))
        if covered == inside:
            groups.append((covered, cell.text))
    return groups


def name_sources(evidence: dict[str, 'EvidenceItem'], ids: list[str]) -> list[str]:
    return [text for _, text in _name_source_groups(evidence, ids)]


def exam_context_groups(evidence: dict[str, 'EvidenceItem'], ids: list[str], value: str,
                        threshold: float, *, quote: str | None = None) -> list[frozenset[str]]:
    """Use a complete exam label or a plain guide title as target context."""
    sources = instruction_sources(evidence, ids, threshold)
    groups = [(frozenset([key]), text) for key, text in sources]
    groups += [group for group in _name_source_groups(evidence, [key for key, _ in sources])
               if len(group[0]) > 1]
    wanted = _norm(value)
    def matches(keys, text):
        label = re.sub(r'^(?:검사명|검사항목)?[:：]', '', _norm(text))
        if label == wanted:
            return True
        if any(evidence[key].handwritten or evidence[key].input_needs_review
               or evidence[key].low_confidence_words for key in keys):
            return False
        for left, right in [('[', ']'), ('〈', '〉'), ('<', '>'), ('(', ')')]:
            if label.startswith(left) and label.endswith(right):
                label = label[1:-1]
                break
        return label in {wanted + '안내', wanted + '안내문'}
    result = [keys for keys, text in groups if matches(keys, text)]
    parts = [part.strip() for part in (quote or '').splitlines() if part.strip()]
    # A fully verified wrapped name can cite one complete line as context.
    if len(parts) > 1 and _norm(''.join(parts)) == wanted:
        components = {_norm(part) for part in parts}
        result.extend(frozenset([key]) for key, text in sources
                      if _norm(text) in components and not (
                          evidence[key].handwritten or evidence[key].input_needs_review
                          or evidence[key].low_confidence_words))
    return result


def location_context_groups(evidence: dict[str, 'EvidenceItem'], ids: list[str], value: str,
                            threshold: float) -> list[frozenset[str]]:
    """Only a complete, verified location can serve as target context."""
    wanted = _norm(value)
    return [frozenset([key]) for key, text in instruction_sources(evidence, ids, threshold)
            if re.sub(r'^(?:장소|위치|검사장소|진료장소)?[:：]', '', _norm(text)) == wanted]


def appointment_context_groups(evidence, fields, threshold):
    """A line may contain both the confirmed exam name and its location."""
    names = [(name, value, set(ids), quote) for name, value, ids, quote in fields if value]
    result = []
    for key, item in evidence.items():
        if item.kind != 'line' or item.input_needs_review or item.low_confidence_words or item.handwritten:
            continue
        values = []
        for name, value, ids, quote in names:
            if key not in ids:
                continue
            parts = [part.strip() for part in (quote or '').splitlines() if part.strip()]
            components = parts if len(parts) > 1 and _norm(''.join(parts)) == _norm(value) else [value]
            values.extend((name, _norm(part)) for part in components if _norm(part) in _norm(item.text))
        if len(values) < 2:
            continue
        text = _norm(item.text)
        for _, value in sorted(values, key=lambda pair: len(pair[1]), reverse=True):
            text = text.replace(value, '', 1)
        if re.fullmatch(r'(?:예약|검사명|검사항목|검사장소|장소|위치|[\s:：.,，·/()\[\]])*', text):
            result.append(frozenset([key]))
    return result


def _location_sources(evidence, ids):
    """Join complete cells from adjacent location columns in one table row."""
    cells = [e for e in evidence.values() if e.kind == 'table_cell' and e.table_position]
    parts = []
    for cell in cells:
        pos = cell.table_position
        if pos.kind == 'columnHeader' or cell.input_needs_review:
            continue
        lines = sorted((evidence[key] for key in ids if evidence[key].kind == 'line'
                        and _covered(evidence[key], cell)), key=lambda e: (e.bbox[1], e.bbox[0]))
        if not lines or _norm(''.join(e.text for e in lines)) != _norm(cell.text):
            continue
        headers = [h for h in cells if h.table_position.kind == 'columnHeader'
                   and h.table_position.table_id == pos.table_id and h.table_position.column == pos.column
                   and h.table_position.row < pos.row and same_image(h, cell)]
        if (headers and all(not h.input_needs_review and not h.low_confidence_words
                            and not h.handwritten
                            and _norm(h.text) in {'위치', '장소', '가실곳', '가셔야할곳', '가야할곳', '검사장소'}
                            for h in headers)):
            parts.append(cell)
    for left in parts:
        for right in parts:
            a, b = left.table_position, right.table_position
            if (same_image(left, right) and a.table_id == b.table_id and a.row == b.row
                    and b.column == a.column + 1):
                yield left.text + '\n' + right.text


def _labelled_exam_source(evidence, ids):
    """Join complete value blocks under explicit exam labels on one page."""
    lines = [e for e in evidence.values() if e.kind == 'line' and _box(e)]
    cited = [evidence[key] for key in ids if evidence[key].kind != 'selection_mark']
    if not cited or any(e.kind != 'line' or not same_image(cited[0], e) for e in cited):
        return None
    labels = [e for e in lines if same_image(cited[0], e)
              and _norm(e.text).rstrip(':：') in {'검사명', '검사항목', '검사종류', '프로그램', '추가검사'}]
    if len({_norm(e.text).rstrip(':：') for e in labels}) != len(labels):
        return None
    covered, fragments = set(), []
    for label in sorted(labels, key=lambda e: (e.bbox[1], e.bbox[0])):
        if label.input_needs_review or label.handwritten or label.low_confidence_words:
            continue
        first = [e for e in lines if same_image(label, e) and e.bbox[0] > label.bbox[2]
                 and e.bbox[0] - label.bbox[2] < .25
                 and min(e.bbox[3], label.bbox[3]) - max(e.bbox[1], label.bbox[1])
                     >= .6 * min(e.bbox[3]-e.bbox[1],label.bbox[3]-label.bbox[1])
                 and not any(other is not e and other is not label and _between(label,e,other) for other in lines)]
        if len(first) != 1 or first[0].short_id not in ids:
            continue
        chain = first[:]
        while True:
            following = [e for e in lines if e not in chain and _follows(chain[-1], e)
                         and not any(other is not e and other is not chain[-1]
                                     and _between(chain[-1],e,other) for other in lines)]
            if len(following) > 1:
                return None
            if not following:
                break
            # A new label begins a separate block, even when the values align.
            if any(other is not label and other.bbox[0] < following[0].bbox[0]
                   and chain[-1].bbox[3] <= other.bbox[1] <= following[0].bbox[3]
                   and same_image(other,label) for other in lines):
                break
            chain.append(following[0])
        if any(e.short_id not in ids or e.input_needs_review or e.handwritten for e in chain):
            return None
        covered.update(e.short_id for e in chain)
        fragments.extend(e.text.lstrip(' :：') for e in chain)
    return '\n'.join(fragments) if covered == {e.short_id for e in cited} and len(fragments)>1 else None


def _joined_name_supported(source, quote, value, *, labelled=False):
    parts = [re.escape(_norm(part)) for part in source.splitlines() if part.strip()]
    if len(parts) < 2:
        return False
    # Separators are allowed only at proven line/cell boundaries; punctuation
    # inside a name, number or parenthesized condition remains literal.
    value_pattern = r'[,，]?'.join(parts)
    quote_pattern = (r'[:：]?' if labelled else '') + (
        r'[,，]?[:：]?' if labelled else r'[,，]?').join(parts)
    return bool(re.fullmatch(value_pattern, _norm(value)) and re.fullmatch(quote_pattern, _norm(quote)))


def _split_location_supported(evidence, ids, quote, value, anchor_ids):
    parts = [part.strip() for part in quote.splitlines() if part.strip()]
    if len(parts) != 2 or not re.fullmatch(r'\[[^\[\]]*\d+층\]', parts[0]):
        return False
    if _norm(parts[0][1:-1] + parts[1]) != _norm(value):
        return False
    sources = [evidence[key] for key in ids if evidence[key].kind == 'line']
    headers = [item for item in sources if _norm(item.text).startswith(_norm(parts[0]))]
    rooms = [item for item in sources if item.short_id in anchor_ids and _norm(parts[1]) in _norm(item.text)]
    if len(headers) != 1 or len(rooms) != 1:
        return False
    header, room = headers[0], rooms[0]
    if (not same_image(header, room) or not _box(header) or not _box(room)
            or header.bbox[3] > room.bbox[1] or any(
                item.input_needs_review or item.handwritten for item in (header, room))):
        return False
    # A page-wide location header must be unique; another section cannot lend its floor.
    return not any(item is not header and item.kind == 'line' and same_image(item, header)
                   and re.match(r'^\s*\[[^\[\]]*\d+\s*층\]', item.text)
                   for item in evidence.values())


def name_supported(evidence: dict[str, 'EvidenceItem'], ids: list[str], raw_text: str | None,
                   value: str | None, *, target: str | None = None, anchor_ids=()) -> bool:
    quote = comparison_text(raw_text or value or '')
    if not quote or not value:
        return False
    wanted = _norm(value)
    same_name = re.sub(r'[()（）]', '', quote) == re.sub(r'[()（）]', '', wanted)
    sources = name_sources(evidence, ids)
    if target == 'location':
        sources += list(_location_sources(evidence, ids))
    return (any(quote_in_source(source, raw_text or value) and (wanted in _norm(source) or same_name) for source in sources)
            or any(_joined_name_supported(source, raw_text or value, value) for source in sources)
            or target == 'exam_name' and bool(labelled := _labelled_exam_source(evidence, ids))
                and _joined_name_supported(labelled, raw_text or value, value, labelled=True)
            or target == 'location' and _split_location_supported(
                evidence, ids, raw_text or '', value, anchor_ids))
