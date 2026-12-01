"""Map single-page CU results to the existing offline validation input."""
import math
import re

from server.services.vision import EvidenceItem, VisionResult
from server.services.evidence_validation import dates_in, times_in
from server.services.text_presentation import comparison_text
from server.services.evidence_text import TablePosition


def source_excerpt(markdown, spans):
    ordered = sorted((s['offset'], s['offset'] + s['length']) for s in spans)
    parts = []
    start, end = ordered[0]
    for next_start, next_end in ordered[1:]:
        gap = markdown[end:next_start]
        if next_start <= end or (len(gap) <= 16 and re.fullmatch(r'[\s년월일시분초:.,/()·~\-]*', gap)):
            end = max(end, next_end)
        else:
            parts.append(markdown[start:end])
            start, end = next_start, next_end
    parts.append(markdown[start:end])
    return '\n'.join(parts)


def source_instruction(grounding, item):
    """Render cited text without promoting a generated paraphrase to an original quote."""
    ids = item['context_evidence_ids'] + item['condition_evidence_ids'] + item['body_evidence_ids']
    parts = []
    for eid in dict.fromkeys(ids):
        text = grounding.evidence[eid].text
        normalized = comparison_text(text)
        if not normalized or any(normalized in comparison_text(p) for p in parts):
            continue
        parts = [p for p in parts if comparison_text(p) not in normalized]
        parts.append(text)
    return '\n'.join(parts) if item['body_evidence_ids'] else None


def value(node):
    node = node or {}
    if node.get('type') == 'object':
        return {k: value(v) for k, v in node.get('valueObject', {}).items()}
    if node.get('type') == 'array':
        return [value(v) for v in node.get('valueArray', [])]
    for key in ('valueString', 'valueDate', 'valueNumber', 'valueInteger', 'valueBoolean'):
        if key in node:
            return node[key]
    return None


def reading_status(raw, grounded=True):
    reason = raw.get('issue')
    if reason in ('ambiguous', 'conflict', 'illegible'):
        return 'needs_review', reason
    if not grounded:
        return 'needs_review', 'insufficient_evidence'
    return raw.get('status') or 'extracted', raw.get('review_reason')


def unique_ids(items, key):
    ids = [item.get(key) for item in items]
    if any(not isinstance(i, str) or not i.strip() for i in ids) or len(ids) != len(set(ids)):
        raise ValueError(f'CU {key}가 없거나 중복됩니다.')
    return set(ids)


def appointment_clock(content, date_node, date_value):
    """Recover one explicit clock from the same appointment-date cell or paragraph."""
    spans = (date_node or {}).get('spans') or []
    if not spans or not date_value:
        return None

    def contains(container):
        outer = container.get('span') or {}
        start, length = outer.get('offset'), outer.get('length')
        return (type(start) is int and type(length) is int and length > 0
                and all(type(s.get('offset')) is int and type(s.get('length')) is int
                        and s['length'] > 0 and start <= s['offset']
                        and s['offset'] + s['length'] <= start + length for s in spans))

    cue = re.compile(r'(?:예약|진료|검사|촬영)\s*(?:예정)?\s*(?:일시|일자|일|시간|시각)')
    contexts = []
    for table in content.get('tables') or []:
        for cell in table.get('cells') or []:
            if not contains(cell) or cell.get('rowSpan', 1) != 1 or cell.get('columnSpan', 1) != 1:
                continue
            headers = [c.get('content', '') for c in table['cells'] if c.get('kind') == 'columnHeader'
                       and c.get('columnIndex') == cell.get('columnIndex')
                       and c.get('rowIndex', 0) < cell.get('rowIndex', 0)]
            if any(cue.search(text) for text in headers):
                contexts.append(cell)
    contexts += [p for p in content.get('paragraphs') or []
                 if contains(p) and cue.search(p.get('content', ''))]
    candidates = {}
    for context in contexts:
        span = context['span']
        text = content.get('markdown', '')[span['offset']:span['offset'] + span['length']]
        if (dates_in(text) != {date_value} or re.search(r'예상|소요|운영|전후|무렵|경\b|[~～–—]|이전|이후', text)):
            continue
        clocks = times_in(text, allow_ambiguous=False)
        if len(clocks) == 1 and context.get('source'):
            candidates[next(iter(clocks))] = {'type': 'string', 'valueString': text,
                                             'spans': [span], 'source': context['source']}
    return next(iter(candidates.items())) if len(candidates) == 1 else None


class Grounding:
    def __init__(self, content):
        pages = content.get('pages') or []
        if len(pages) != 1:
            raise ValueError('CU 파일럿 변환은 단일 페이지만 지원합니다.')
        self.page = pages[0]
        self.markdown = content.get('markdown', '')
        self.paragraphs = content.get('paragraphs') or []
        self.tables = content.get('tables') or []
        self.evidence = {}
        self.ranges = {}
        self.cache = {}
        self.metadata = []

    def refs(self, node, *, include_paragraph=False):
        node = node or {}
        if include_paragraph and node.get('spans'):
            paragraphs = []
            for span in node['spans']:
                start, length = span.get('offset'), span.get('length')
                if type(start) is not int or type(length) is not int:
                    return []
                if start < 0 or length < 1 or start + length > len(self.markdown):
                    return []
                matches = [p for p in self.paragraphs if p.get('source') and p.get('span')
                           and p['span']['offset'] <= start
                           and start + length <= p['span']['offset'] + p['span']['length']]
                if len(matches) != 1:
                    paragraphs = []
                    break
                if matches[0] not in paragraphs:
                    paragraphs.append(matches[0])
            if paragraphs:
                node = {**node, 'spans': [p['span'] for p in paragraphs],
                        'source': ';'.join(p['source'] for p in paragraphs)}
        text = []
        for span in node.get('spans', []):
            offset, length = span.get('offset'), span.get('length')
            if (type(offset) is not int or type(length) is not int
                    or offset < 0 or length < 1 or offset + length > len(self.markdown)):
                return []
            text.append(self.markdown[offset:offset + length])
        if not text:
            return []
        coordinates = []
        for source in re.findall(r'D\(([^)]+)\)', node.get('source', '')):
            try:
                numbers = [float(part) for part in source.split(',')]
            except ValueError:
                return []
            if (len(numbers) != 9 or not all(math.isfinite(n) for n in numbers)
                    or numbers[0] != self.page['pageNumber']):
                return []
            coordinates.extend(zip(numbers[1::2], numbers[2::2]))
        if not coordinates:
            return []
        width, height = self.page['width'], self.page['height']
        if any(type(n) not in (int, float) or not math.isfinite(n) or n <= 0 for n in (width, height)):
            return []
        xs, ys = zip(*coordinates)
        box = [min(xs) / width, min(ys) / height, max(xs) / width, max(ys) / height]
        if any(n < 0 or n > 1 for n in box) or box[0] >= box[2] or box[1] >= box[3]:
            return []
        original = source_excerpt(self.markdown, node['spans'])
        key = (original, *box)
        if key not in self.cache:
            eid = f'E{len(self.evidence) + 1}'
            position = None
            for index, table in enumerate(self.tables):
                for cell in table.get('cells', []):
                    if (cell.get('rowSpan', 1) == cell.get('columnSpan', 1) == 1
                            and node['spans'] == [cell.get('span')]):
                        position = TablePosition(f'cu-table-{index}', cell.get('kind'),
                                                 cell['rowIndex'], cell['columnIndex'])
            self.evidence[eid] = EvidenceItem(
                short_id=eid, source_id=f'cu:line:{eid}', kind='table_cell' if position else 'line',
                page=self.page['pageNumber'], text=original, bbox=box, table_position=position)
            self.ranges[eid] = [(s['offset'], s['offset'] + s['length']) for s in node['spans']]
            self.cache[key] = eid
        eid = self.cache[key]
        self.metadata.append({'evidence_id': eid, 'cu_confidence': node.get('confidence'),
                              'spans': node.get('spans'), 'source': node.get('source')})
        return [eid]

    def text(self, ids):
        return '\n'.join(self.evidence[eid].text for eid in ids) or None

    def containing_body(self, eid, body_ids):
        return next((body for body in body_ids if all(
            any(start <= a and b <= end for start, end in self.ranges[body])
            for a, b in self.ranges[eid])), None)

    def field(self, node):
        val = value(node)
        ids = self.refs(node) if val is not None else []
        return {'value': val, 'raw_text': self.text(ids), 'evidence_ids': ids,
                'status': 'absent' if val is None else 'extracted' if ids else 'needs_review',
                'review_reason': 'insufficient_evidence' if val is not None and not ids else None,
                'candidates': [], 'selection_ids': []}


def adapt(response: dict, document_id: str):
    result = response['result']
    if result.get('stringEncoding') != 'codePoint' or len(result['contents']) != 1:
        raise ValueError('단일 내용·codePoint 결과만 지원합니다.')
    content = result['contents'][0]
    grounding = Grounding(content)
    fields = content['fields']
    output = {'doc_type': value(fields.get('doc_type')) or 'unknown',
              'hospital': grounding.field(fields.get('hospital_name')),
              'selections': [], 'events': [], 'instructions': [], 'contacts': []}
    for node in fields.get('selections', {}).get('valueArray', []):
        props = node['valueObject']
        selection = value(node)
        selection['evidence_ids'] = grounding.refs(props.get('source_text') or props.get('target_text'))
        selection.pop('source_text', None)
        output['selections'].append(selection)
    selection_ids = unique_ids(output['selections'], 'id')
    for index, node in enumerate(fields.get('events', {}).get('valueArray', []), 1):
        props, raw = node['valueObject'], value(node)
        event = {'event_id': raw.get('event_id') or f'a{index}', 'kind': raw.get('kind') or 'other',
                 'basis': raw.get('basis') or 'unknown',
                 'basis_evidence_ids': grounding.refs(props.get('basis_text')),
                 'fields': {}, 'times': []}
        for target, source in [('date', 'appointment_date'), ('department', 'department_name'),
                               ('exam_name', 'exam_name'), ('location', 'visit_location')]:
            event['fields'][target] = grounding.field(props.get(source))
        date_field = event['fields']['date']
        explicit_dates = dates_in(date_field['value'] or '')
        if len(explicit_dates) == 1 and explicit_dates <= dates_in(date_field['raw_text'] or ''):
            date_field['value'] = next(iter(explicit_dates))
        for time_node in props.get('times', {}).get('valueArray', []):
            time_props, timing = time_node['valueObject'], value(time_node)
            ids = grounding.refs(time_props.get('raw_text'))
            if not any(timing.get(k) for k in ('start_time', 'end_time', 'raw_text')):
                continue
            status, reason = reading_status(timing, bool(ids))
            event['times'].append({
                'kind': timing.get('kind') or 'unknown', 'start': timing.get('start_time'),
                'end': timing.get('end_time'), 'raw_text': grounding.text(ids),
                'status': status, 'review_reason': reason, 'evidence_ids': ids,
                'candidates': [], 'selection_ids': []})
        selected = raw.get('selection_ids') or []
        if set(selected) - selection_ids:
            raise ValueError('CU 일정이 존재하지 않는 선택표시를 참조합니다.')
        for field in event['fields'].values():
            field['selection_ids'] = [s['id'] for s in output['selections'] if s['id'] in selected
                                     and s.get('target_text') and s['target_text'] in (field['value'] or '')]
        for uncertainty in raw.get('uncertainties') or []:
            reason = uncertainty.get('reason')
            if reason not in ('ambiguous', 'conflict', 'illegible'):
                continue
            targets = event['times'] if uncertainty.get('field') == 'time' else [
                event['fields'].get(uncertainty.get('field'))]
            for target in targets:
                if target is not None:
                    target.update(status='needs_review', review_reason=reason)
        if not event['times'] and not any(u.get('field') == 'time' and u.get('reason') != 'none'
                                         for u in raw.get('uncertainties') or []):
            recovered = appointment_clock(content, props.get('appointment_date'), date_field['value'])
            if recovered:
                clock, source = recovered
                ids = grounding.refs(source)
                if ids:
                    event['times'].append({'kind': 'appointment', 'start': clock, 'end': None,
                        'raw_text': grounding.text(ids), 'status': 'extracted', 'review_reason': None,
                        'evidence_ids': ids, 'candidates': [], 'selection_ids': []})
                    grounding.metadata.append({'event_id': event['event_id'], 'recovered_clock': clock,
                                               'method': 'explicit_appointment_date_context', 'evidence_ids': ids})
        if not any(f['value'] for f in event['fields'].values()) and not event['times']:
            grounding.metadata.append({'excluded_empty_event': event['event_id'], 'basis_text': raw.get('basis_text')})
            continue
        output['events'].append(event)
    event_ids = unique_ids(output['events'], 'event_id')
    for node in fields.get('instructions', {}).get('valueArray', []):
        props, raw = node['valueObject'], value(node)
        item = {k: raw.get(k) for k in ('category', 'text', 'condition', 'applies_to', 'status', 'review_reason')}
        body_source = 'body_text' if 'body_text' in props else 'text'
        for target, source in [('body_evidence_ids', body_source), ('condition_evidence_ids', 'condition'),
                               ('context_evidence_ids', 'context_text')]:
            item[target] = grounding.refs(props.get(source), include_paragraph=target == 'body_evidence_ids')
        for quote in props.get('context_quotes', {}).get('valueArray', []):
            item['context_evidence_ids'].extend(grounding.refs(quote))
        item['context_evidence_ids'] = list(dict.fromkeys(item['context_evidence_ids']))
        bodies = item['body_evidence_ids']
        item['context_evidence_ids'] = [eid for eid in item['context_evidence_ids']
                                        if not grounding.containing_body(eid, bodies)]
        item['condition_evidence_ids'] = list(dict.fromkeys(
            grounding.containing_body(eid, bodies) or eid for eid in item['condition_evidence_ids']))
        item['evidence_ids'] = list(dict.fromkeys(item['context_evidence_ids']
                                     + item['condition_evidence_ids'] + item['body_evidence_ids']))
        if 'body_text' in props:
            original = source_instruction(grounding, item)
            grounding.metadata.append({'instruction_index': len(output['instructions']),
                                       'generated_text': raw.get('text'), 'source_text': original})
            if original:
                item['text'] = original
        item['status'], item['review_reason'] = reading_status(raw, bool(item['body_evidence_ids']))
        selected = raw.get('selection_ids') or []
        if set(selected) - selection_ids:
            raise ValueError('CU 안내가 존재하지 않는 선택표시를 참조합니다.')
        item.update(selection_ids=selected, selection_evidence_ids=list(dict.fromkeys(
            eid for s in output['selections'] if s['id'] in selected for eid in s['evidence_ids'])))
        links = raw.get('applies_to') or []
        if set(links) - event_ids:
            item.update(status='needs_review', review_reason='unclear_event_link')
        item['applies_to'] = list(dict.fromkeys(link for link in links if link in event_ids)) or None
        grounding.metadata.append({'instruction_index': len(output['instructions']),
                                   'scope': raw.get('scope'), 'requested_event_ids': links})
        output['instructions'].append(item)
    for node in fields.get('contacts', {}).get('valueArray', []):
        props, raw = node['valueObject'], value(node)
        output['contacts'].append({
            'label': raw.get('contact_name'), 'value': raw.get('phone_number'),
            'status': 'extracted', 'review_reason': None,
            'evidence_ids': grounding.refs(props.get('phone_number'))})
    return VisionResult(document_id=document_id, output=output, evidence=grounding.evidence,
                        image_pages=[grounding.page['pageNumber']]), grounding.metadata
