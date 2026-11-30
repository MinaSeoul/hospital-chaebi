"""Restore the column meaning and row target of standalone table values."""
import re

from .evidence_text import _covered, same_image


def _compact(text):
    return re.sub(r'\s+', '', text or '').casefold()


_PAYMENT_COLUMNS = {'수납여부', '수납상태'}
_FASTING_VALUE = re.compile(r'(?:\d+(?:\.\d+)?시간|불필요|필요없음|필요하지않음)')


class TableInstructions:
    def __init__(self, evidence, events):
        self.evidence = evidence
        self.events = events
        self.cells = [item for item in evidence.values()
                      if item.kind == 'table_cell' and item.table_position]

    def cell(self, item):
        if item.kind == 'table_cell':
            return item if item.table_position else None
        if item.kind != 'line' or not _compact(item.text):
            return None
        containing = [cell for cell in self.cells if _covered(item, cell)
                      and _compact(item.text) in _compact(cell.text)]
        return containing[0] if len(containing) == 1 else None

    def header(self, cell):
        pos = cell.table_position
        headers = [item for item in self.cells
                   if same_image(item, cell) and item.table_position.table_id == pos.table_id
                   and item.table_position.kind == 'columnHeader'
                   and item.table_position.column == pos.column and item.table_position.row < pos.row]
        if not headers:
            return None
        nearest = max(item.table_position.row for item in headers)
        headers = [item for item in headers if item.table_position.row == nearest]
        if len(headers) != 1:
            return None
        header = headers[0]
        if header.input_needs_review or header.low_confidence_words or header.handwritten:
            return None
        return header

    def target(self, cell):
        pos = cell.table_position
        targets = []
        for event in self.events:
            field = (event.get('fields') or {}).get('exam_name') or {}
            if event.get('kind') != 'exam' or field.get('status') != 'extracted' or not field.get('value'):
                continue
            refs = [self.evidence[key] for key in field.get('evidence_ids', []) if key in self.evidence]
            for item in refs:
                name = self.cell(item)
                if not name or name.table_position.row != pos.row or not same_image(name, cell):
                    continue
                if name.table_position.table_id != pos.table_id:
                    continue
                heading = self.header(name)
                if (heading and _compact(heading.text) in {'검사명', '검사항목'}
                        and _compact(field['value']) == _compact(name.text)
                        and not name.input_needs_review and not name.handwritten):
                    targets.append((event['event_id'], name.short_id))
                    break
        return targets[0] if len(targets) == 1 else None

    def prepare(self, raw):
        ids = raw.get('evidence_ids') or []
        if not ids or any(key not in self.evidence for key in ids):
            return raw
        body_ids = raw.get('body_evidence_ids', ids)
        if not isinstance(body_ids, list) or any(key not in ids for key in body_ids):
            return raw
        cells = {cell.short_id: cell for key in body_ids
                 if (cell := self.cell(self.evidence[key])) and cell.table_position.kind != 'columnHeader'}
        if not cells:
            return raw
        cell = next(iter(cells.values()))
        header = self.header(cell)
        if not header:
            return raw
        value, label = _compact(cell.text), _compact(header.text)
        if any(self.header(other) != header or _compact(other.text) != value for other in cells.values()):
            return raw
        if not value or _compact(raw.get('text')) not in {value, label + value}:
            return raw
        # Do not replace mixed prose, conditions or selection evidence with a cell.
        if any(self.cell(self.evidence[key]) not in (*cells.values(), header) for key in body_ids):
            return raw
        if raw.get('condition') and _compact(raw['condition']) not in value:
            return raw
        if (label in _PAYMENT_COLUMNS and value in {'수납', '미수납', '수납완료', '완료'}
                and not raw.get('condition') and not raw.get('selection_ids')):
            return None
        fasting = label in {'금식', '금식시간'}
        fragment = (label in {'주의사항', '준비사항'} and len(value) <= 2
                    and value != '없음' and re.fullmatch(r'[가-힣A-Za-z]+', value))
        if not fasting and not fragment:
            return raw
        result = {**raw}
        if fragment or '금식' not in value:
            if _compact(raw['text']) == value:
                result['text'] = header.text.strip() + '\n' + raw['text'].strip()
            if fasting:
                result['category'] = 'fasting'
            if fragment or not _FASTING_VALUE.fullmatch(value):
                result['_table_value_incomplete'] = True
            has_header = any(self.cell(self.evidence[key]) == header for key in ids)
            if 'body_evidence_ids' in raw and not has_header:
                result['body_evidence_ids'] = list(dict.fromkeys([header.short_id, *body_ids]))
                result['context_evidence_ids'] = [key for key in raw.get('context_evidence_ids', []) if key != header.short_id]
            if not has_header:
                result['evidence_ids'] = list(dict.fromkeys([header.short_id, *ids]))
        # A fasting cell and its row's notes form one instruction. Retain the
        # complete notes so exceptions are not lost when the value is isolated.
        if fasting and not result.get('_table_value_incomplete'):
            for note in self.cells:
                pos = note.table_position
                if (pos.table_id != cell.table_position.table_id
                        or pos.row not in {other.table_position.row for other in cells.values()}
                        or not same_image(note, cell) or not note.text.strip()):
                    continue
                note_header = self.header(note)
                if not note_header or _compact(note_header.text) not in {'주의사항', '준비사항'}:
                    continue
                if len(cells) != 1 or note.handwritten or re.search(r':(?:un)?selected:|[□☐☑☒]', note.text):
                    result['_table_value_incomplete'] = True
                    continue
                result['text'] += '\n' + note.text.strip()
                result['evidence_ids'] = list(dict.fromkeys([*result.get('evidence_ids', ids), note.short_id]))
                if 'body_evidence_ids' in raw:
                    result['body_evidence_ids'] = list(dict.fromkeys([
                        *result.get('body_evidence_ids', body_ids), note.short_id]))
        exam_grid = any(item.table_position.table_id == cell.table_position.table_id
                        and same_image(item, cell) and item.table_position.kind == 'columnHeader'
                        and _compact(item.text) in {'검사명', '검사항목'} for item in self.cells)
        if not exam_grid:
            return result
        targets = [self.target(other) for other in cells.values()]
        if all(targets):
            result['applies_to'] = list(dict.fromkeys(target[0] for target in targets))
            if 'body_evidence_ids' in raw and set(result['applies_to']) != set(raw.get('applies_to') or []):
                result['context_evidence_ids'] = list(dict.fromkeys([
                    *result.get('context_evidence_ids', []), *(target[1] for target in targets)]))
                result['evidence_ids'] = list(dict.fromkeys([
                    *result.get('evidence_ids', ids), *(target[1] for target in targets)]))
        else:
            result['applies_to'] = None
            result['_table_scope_unresolved'] = True
        return result

    def prepare_all(self, instructions):
        return [prepared for raw in instructions if (prepared := self.prepare(raw)) is not None]
