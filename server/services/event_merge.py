import unicodedata
from typing import Literal

from .validation_result import instruction_review_details

Match = Literal['same', 'conflict', 'different']

_KIND_GROUP = {'clinic': 'clinic', 'next_visit': 'clinic', 'exam': 'exam', 'surgery': 'surgery', 'admission': 'admission'}
_COMPARED_TIME_KINDS = ('appointment', 'check_in', 'arrive_by')


def _key(text: str | None) -> str:
    return ''.join(unicodedata.normalize('NFKC', text or '').split()).casefold()


def _text_key(text: str | None) -> str:
    return _key(text).lstrip('▶▷►•·*-※○●■□◆◇>')


def _value(event: dict, name: str) -> str | None:
    value = ((event.get('fields') or {}).get(name) or {}).get('value')
    return _key(value) or None


def _starts(event: dict, kind: str) -> set[str]:
    return {t['start'] for t in event['times'] if t['kind'] == kind and t['start']}


def _conflicting_kinds(a: dict, b: dict) -> list[str]:
    kinds = []
    for kind in _COMPARED_TIME_KINDS:
        left, right = _starts(a, kind), _starts(b, kind)
        if left and right and left != right:
            kinds.append(kind)
    return kinds


def same_event(a: dict, b: dict) -> Match:
    date_a, date_b = _value(a, 'date'), _value(b, 'date')
    if date_a is None or date_a != date_b:
        return 'different'
    kind_a, kind_b = _KIND_GROUP.get(a.get('kind')), _KIND_GROUP.get(b.get('kind'))
    if kind_a and kind_b and kind_a != kind_b:
        return 'different'

    exam_a, exam_b = _value(a, 'exam_name'), _value(b, 'exam_name')
    if exam_a or exam_b:
        if exam_a != exam_b:
            return 'different'
    else:
        dept_a, dept_b = _value(a, 'department'), _value(b, 'department')
        if dept_a is None or dept_a != dept_b:
            return 'different'

    return 'conflict' if _conflicting_kinds(a, b) else 'same'


def _union(*lists: list[str] | None) -> list[str]:
    merged: list[str] = []
    for items in lists:
        for item in items or []:
            if item not in merged:
                merged.append(item)
    return merged


def _merge_meta(target: dict, a: dict, b: dict) -> None:
    details = None
    if a.get('review_details') is not None or b.get('review_details') is not None:
        left, right = instruction_review_details(a), instruction_review_details(b)
        details = {key: left[key] or right[key] for key in ('content', 'linking')}
    review = [m for m in (a, b) if m['needs_review']]
    target['needs_review'] = bool(review)
    target['status'] = 'needs_review' if review else 'extracted'
    target['review_reason'] = review[0]['review_reason'] if review else None
    scores = [m['confidence'] for m in (a, b) if m['confidence'] is not None]
    target['confidence'] = min(scores) if scores else None
    target['evidence_ids'] = _union(a['evidence_ids'], b['evidence_ids'])
    if details is not None:
        target.update(review_details=details, review_reason=details['content'] or details['linking'],
                      needs_review=any(details.values()),
                      status='needs_review' if any(details.values()) else 'extracted')


def _as_candidate(value: str, evidence_ids: list[str]) -> dict:
    return {'value': value, 'raw_text': None, 'mark': 'unknown', 'evidence_ids': list(evidence_ids)}


def _same_candidate(a: dict, b: dict) -> bool:
    if a['value'] is None or b['value'] is None:
        return a['value'] is None and b['value'] is None and _key(a['raw_text']) == _key(b['raw_text'])
    return _key(a['value']) == _key(b['value']) and (a['mark'] == b['mark'] or 'unknown' in (a['mark'], b['mark']))


def _merge_candidates(*items: dict) -> list[dict]:
    merged: list[dict] = []
    for item in items:
        for candidate in item.get('candidates') or [_as_candidate(item['value'], item['evidence_ids'])]:
            if candidate['value'] is None and not candidate['raw_text']:
                continue
            same = next((c for c in merged if _same_candidate(c, candidate)), None)
            if same:
                same['evidence_ids'] = _union(same['evidence_ids'], candidate['evidence_ids'])
                if same['mark'] == 'unknown' and candidate['mark'] != 'unknown':
                    same.update(mark=candidate['mark'], raw_text=candidate['raw_text'])
            else:
                merged.append({**candidate, 'evidence_ids': list(candidate['evidence_ids'])})
    return merged


def _time_item(time: dict) -> dict:
    return {'value': time['start'], 'evidence_ids': time['evidence_ids'], 'candidates': time.get('candidates')}


def _set_conflict(target: dict, candidates: list[dict], value_key: str) -> None:
    target.update(status='needs_review', needs_review=True, review_reason='conflict', candidates=candidates)
    target[value_key] = None


def _fill_from(read: dict, unread: dict, value_key: str, as_item) -> dict:
    merged = dict(read)
    merged['evidence_ids'] = _union(read['evidence_ids'], unread['evidence_ids'])
    if not unread.get('candidates'):
        return merged
    candidates = _merge_candidates(as_item(read), as_item(unread))
    if any(c['value'] is not None and _key(c['value']) != _key(read[value_key]) for c in candidates):
        _set_conflict(merged, candidates, value_key)
    else:
        merged['candidates'] = candidates
    return merged


def _merge_field(a: dict | None, b: dict | None) -> dict | None:
    if a is None or b is None:
        return a or b
    if a['value'] is None and b['value'] is None:
        merged = dict(a)
        _merge_meta(merged, a, b)
        if a.get('candidates') or b.get('candidates'):
            merged['candidates'] = _merge_candidates(a, b)
        return merged
    if a['value'] is None or b['value'] is None:
        read, unread = (a, b) if a['value'] is not None else (b, a)
        return _fill_from(read, unread, 'value', lambda item: item)
    merged = dict(a)
    _merge_meta(merged, a, b)
    if _key(a['value']) == _key(b['value']):
        if a.get('candidates') or b.get('candidates'):
            merged['candidates'] = _merge_candidates(a, b)
        return merged
    _set_conflict(merged, _merge_candidates(a, b), 'value')
    return merged


def _merge_times(a: list[dict], b: list[dict]) -> list[dict]:
    times = [dict(t) for t in a]
    for incoming in b:
        same = next((t for t in times if t['kind'] == incoming['kind'] and t['start']
                     and t['start'] == incoming['start']), None)
        if same:
            ends = {e for e in (same['end'], incoming['end']) if e}
            if same.get('candidates') or incoming.get('candidates'):
                same['candidates'] = _merge_candidates(_time_item(same), _time_item(incoming))
            _merge_meta(same, same, incoming)
            if len(ends) > 1:
                same.update(end=None, status='needs_review', needs_review=True, review_reason='conflict')
            else:
                same['end'] = next(iter(ends), None)
            continue
        unread = next((i for i, t in enumerate(times) if t['kind'] == incoming['kind'] and not t['start']), None)
        if unread is not None and incoming['start']:
            times[unread] = _fill_from(incoming, times[unread], 'start', _time_item)
            if times[unread]['start'] is None:
                times[unread]['end'] = None
        elif not incoming['start']:
            read = next((i for i, t in enumerate(times) if t['kind'] == incoming['kind'] and t['start']), None)
            if read is not None:
                times[read] = _fill_from(times[read], incoming, 'start', _time_item)
                if times[read]['start'] is None:
                    times[read]['end'] = None
            elif unread is not None:
                current = times[unread]
                if current.get('candidates') or incoming.get('candidates'):
                    current['candidates'] = _merge_candidates(_time_item(current), _time_item(incoming))
                _merge_meta(current, current, incoming)
            else:
                times.append(dict(incoming))
        elif incoming['start'] or not any(t['kind'] == incoming['kind'] for t in times):
            times.append(dict(incoming))
    return times


def _merge_event(a: dict, b: dict) -> dict:
    fields = {}
    for name in ('date', 'department', 'exam_name', 'location'):
        merged = _merge_field(a['fields'].get(name), b['fields'].get(name))
        if merged is not None:
            fields[name] = merged
    kind = a['kind'] if a['kind'] != 'other' else b['kind']
    return {'event_id': a['event_id'], 'kind': kind, 'fields': fields, 'times': _merge_times(a['times'], b['times'])}


def _mark_conflict(a: dict, b: dict) -> None:
    for kind in _conflicting_kinds(a, b):
        sources = [t for t in a['times'] + b['times'] if t['kind'] == kind and t['start']]
        candidates = _merge_candidates(*[{'value': t['start'], 'evidence_ids': t['evidence_ids'],
                                          'candidates': t.get('candidates')} for t in sources])
        for time in sources:
            time.update(status='needs_review', needs_review=True, review_reason='conflict',
                        candidates=[dict(c, evidence_ids=list(c['evidence_ids'])) for c in candidates])


def _similar(a: dict, b: dict) -> bool:
    if _value(a, 'date') is None or _value(a, 'date') != _value(b, 'date'):
        return False
    kind_a, kind_b = _KIND_GROUP.get(a.get('kind')), _KIND_GROUP.get(b.get('kind'))
    if kind_a and kind_b and kind_a != kind_b:
        return False
    exam_a, exam_b = _value(a, 'exam_name'), _value(b, 'exam_name')
    if not exam_a or not exam_b or exam_a == exam_b:
        return False
    location = _value(a, 'location')
    if location is None or location != _value(b, 'location') or _value(a, 'department') != _value(b, 'department'):
        return False
    starts = _starts(a, 'appointment')
    return bool(starts) and starts == _starts(b, 'appointment')


def _mark_similar(a: dict, b: dict) -> None:
    fields = [a['fields']['exam_name'], b['fields']['exam_name']]
    candidates = _merge_candidates(*fields)
    for item in fields:
        item.update(status='needs_review', needs_review=True, review_reason='conflict',
                    candidates=[dict(c, evidence_ids=list(c['evidence_ids'])) for c in candidates])


def _merge_instructions(instructions: list[dict], renamed: dict[str, str]) -> list[dict]:
    merged: list[dict] = []
    for item in instructions:
        item = dict(item)
        if item['applies_to'] is not None:
            item['applies_to'] = _union([renamed.get(e, e) for e in item['applies_to']])
        same = next((m for m in merged if m['category'] == item['category']
                     and _text_key(m['text']) == _text_key(item['text'])
                     and _key(m['condition']) == _key(item['condition'])
                     and m['applies_to'] == item['applies_to']
                     and m.get('timing') == item.get('timing')), None)
        if same:
            _merge_meta(same, same, item)
        else:
            merged.append(item)
    for index, item in enumerate(merged, start=1):
        item['instruction_id'] = f'i{index}'
    return merged


def merge_events(events: list[dict], instructions: list[dict],
                 event_docs: dict[str, int]) -> tuple[list[dict], list[dict]]:
    kept: list[dict] = []
    docs: dict[str, set[int]] = {}
    renamed: dict[str, str] = {}
    for event in events:
        doc = event_docs.get(event['event_id'], -1)
        match = None
        for existing in kept:
            if doc in docs[existing['event_id']]:
                continue
            result = same_event(existing, event)
            if result == 'same':
                match = existing
                break
            if result == 'conflict':
                _mark_conflict(existing, event)
        if match is None:
            kept.append(event)
            docs[event['event_id']] = {doc}
            continue
        index = kept.index(match)
        kept[index] = _merge_event(match, event)
        docs[match['event_id']].add(doc)
        renamed[event['event_id']] = match['event_id']
    for i, a in enumerate(kept):
        for b in kept[i + 1:]:
            docs_a, docs_b = docs[a['event_id']], docs[b['event_id']]
            if docs_a.isdisjoint(docs_b) and _similar(a, b):
                _mark_similar(a, b)
    return kept, _merge_instructions(instructions, renamed)


def _contact_key(value: str) -> str:
    digits = ''.join(ch for ch in value if ch.isdigit())
    return digits or _key(value)


def merge_contacts(contacts: list[dict]) -> list[dict]:
    merged: list[dict] = []
    for item in contacts:
        same = next((m for m in merged if _key(m['label']) == _key(item['label'])
                     and _contact_key(m['value']) == _contact_key(item['value'])), None)
        if same:
            _merge_meta(same, same, item)
        else:
            merged.append(dict(item))
    return merged
