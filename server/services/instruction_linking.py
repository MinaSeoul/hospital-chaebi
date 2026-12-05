"""Attach verified preparation items to an unambiguous exam in the same analysis."""
import re
from dataclasses import dataclass

from .event_kinds import PROCEDURE_KINDS
from .evidence_text import selection_links, same_image
from .evidence_validation import dates_for_quote
from .instruction_validation import standalone_aftercare
from .reading_validation import ReadingValidator
from .validation_result import IssueKind


@dataclass(frozen=True)
class InstructionScope:
    applies_to: list[str] | None
    daily_care: bool
    invalid_target: bool
    needs_target: bool

    def check_target(self, decision, ids):
        if self.invalid_target:
            decision.require(IssueKind.LINKING, 'unknown_event', 'unclear_event_link', ids)

    def check_required(self, decision, ids):
        if self.needs_target:
            decision.require(IssueKind.LINKING, 'event_link_required', 'unclear_event_link', ids, preserve_reason=True)


def instruction_scope(raw, verified_text, doc_type, local_to_global):
    guide_only = doc_type in {'preparation_guide', 'care_guide'}
    daily_care = raw.get('category') == 'care' or (
        raw.get('applies_to') is None and verified_text is not None and standalone_aftercare(verified_text))
    standalone_care = daily_care or doc_type == 'care_guide'
    applies_to = None if guide_only or daily_care else raw.get('applies_to')
    invalid = False
    if applies_to is not None:
        mapped = [local_to_global[e] for e in applies_to if e in local_to_global]
        invalid = len(mapped) != len(applies_to) or not mapped
        applies_to = list(dict.fromkeys(mapped)) or None
    return InstructionScope(applies_to, daily_care, bool(invalid),
                            (guide_only or raw.get('review_reason') == 'unclear_event_link') and not standalone_care)


def _compact(text):
    return re.sub(r'\s+', '', text or '').casefold()


def _heading_name(text):
    text = re.sub(r'^[\s•●※#\d.)\]-]+', '', text).strip()
    match = re.fullmatch(r'(.{2,50}?)\s*(?:검사\s*)?(?:전\s*)?(?:준비\s*)?안내(?:문|사항)?', text)
    return _compact(match[1]) if match else None


def _explicit_target(text, name):
    # Exact exam names only. Do not equate contrast/plain or sedation/non-sedation.
    token = re.escape(name)
    return bool(re.search(r'(?<![가-힣A-Za-z])' + token + r'(?:\s*(?:검사)?\s*(?:대상자|준비|전|시|예약)|\s*[:：])', text))


def _section_headings(headings, body):
    chosen = []
    for item in body:
        if item.kind == 'selection_mark':
            continue
        if not item.bbox:
            return []
        candidates = []
        for heading in headings:
            _, title, _ = heading
            if not title.bbox or not same_image(title, item):
                return []
            overlap = min(title.bbox[2], item.bbox[2]) - max(title.bbox[0], item.bbox[0])
            if overlap >= .5 * min(title.bbox[2]-title.bbox[0], item.bbox[2]-item.bbox[0]):
                if item.bbox[1] < title.bbox[1] < item.bbox[3]:
                    return []
                if title.bbox[3] <= item.bbox[1]:
                    candidates.append(heading)
        if not candidates:
            return []
        nearest = max(candidates, key=lambda h: h[1].bbox[3])
        if any(h[1].bbox[3] == nearest[1].bbox[3] and h[2] != nearest[2] for h in candidates):
            return []
        chosen.append(nearest)
    return chosen if chosen and len({h[0] for h in chosen}) == 1 else []


def preparation_heading_ids(evidence, context_ids, body_ids):
    headings = [(key, item, _heading_name(item.text)) for key, item in evidence.items()
                if item.kind == 'line' and _heading_name(item.text)]
    body = [evidence[key] for key in body_ids if key in evidence]
    local = _section_headings(headings, body)
    return {key for key, _, _ in local if key in context_ids}


def common_preparation_heading_ids(evidence, body_ids, selections):
    """Retain a legible local common heading for later schedule comparison."""
    candidates = preparation_heading_ids(evidence, set(evidence) - set(body_ids), body_ids)
    result = []
    for key in sorted(candidates):
        heading = evidence[key]
        text = heading.text.strip()
        if (heading.handwritten or heading.input_needs_review or heading.low_confidence_words
                or len(text) > 80 or not re.search(r'공통', text)
                or re.search(r'[0-9]|경우|대상자|환자|제외|아닌|또는|금식|복용|중단|금지|하세요|하십시오', text)
                or not _selection_allows_target(evidence, [key], selections)):
            continue
        result.append(key)
    return result


def _condition_matches(text, target):
    for line in text.splitlines():
        if (re.search(r'\d{1,2}\s*월\s*\d{1,2}\s*일|\d{1,4}\s*[-./]\s*\d{1,2}', line)
                and not re.search(r'예약\s*일|검사\s*일', line)):
            return False  # An unlabeled date may be a preparation day, not the exam date.
    text = _compact(text)
    periods = re.findall(r'(오전|오후)검사(?:인)?경우', text)
    if periods:
        hours = {int(t['start'][:2]) for t in target['times'] if t['kind'] == 'appointment'
                 and t.get('start') and not t['needs_review']}
        if len(hours) != 1 or len(set(periods)) != 1:
            return False
        if (next(iter(hours)) < 12) != (periods[0] == '오전'):
            return False
        text = re.sub(r'(오전|오후)검사(?:인)?경우', '', text)
    # Patient conditions remain conditional text; they do not change the exam target.
    return not re.search(r'(?:오전|오후)검사|(?:검사|예약)(?:일|일자)?(?:가|이|는)?[^.。]{0,20}(?:아닌|제외|또는|중선택)', text)


def _selection_allows_target(evidence, ids, selections):
    if selections is None or not selections.enabled:
        marked = {key for links in selection_links(evidence).values() for key in links}
        return not marked.intersection(ids)
    for key, item in selections.items.items():
        if not set(item.get('evidence_ids') or []).intersection(ids):
            continue
        if key in selections.invalid or key in selections.conflicts or item['state'] in {'unselected', 'unclear'}:
            return False
    return True


def _section_dates(evidence, body, headings, local_headings):
    dates = [item for item in evidence.values() if item.kind == 'line'
             and any(item.page == part.page for part in body)
             and re.search(r'예약\s*일|검사\s*일', item.text) and re.search(r'\d', item.text)]
    if not local_headings:
        return dates
    section = local_headings[0][0]
    result = []
    for item in dates:
        scope = _section_headings(headings, [item])
        if not scope or scope[0][0] == section:
            result.append(item)
    return result


def _matches_dates(target, dates):
    value = target['fields'].get('date') or {}
    return not dates or (value.get('value') and not value.get('needs_review') and all(
        not item.input_needs_review and not item.low_confidence_words
        and dates_for_quote(item.text, item.text) == {value['value']} for item in dates))


def link_preparations(events, pending, *, selections=None, content_review=None):
    candidates = {}
    for event in events:
        name = event['fields'].get('exam_name') or {}
        if event['kind'] not in PROCEDURE_KINDS or not name.get('value') or name.get('needs_review'):
            continue
        candidates.setdefault(_compact(name['value']), []).append(event)

    for instruction, evidence, body_ids in pending:
        if (instruction['applies_to']
                or instruction['category'] not in {'fasting', 'medication', 'bring', 'arrival', 'caution'}):
            continue
        body = [evidence[key] for key in body_ids if key in evidence]
        if not body:
            continue
        target_names = set()
        label_ids = []
        pages = {item.page for item in body}
        headings = [(key, item, _heading_name(item.text)) for key, item in evidence.items()
                    if item.kind == 'line' and item.page in pages and _heading_name(item.text)]
        local_headings = _section_headings(headings, body)
        scope_headings = local_headings or headings
        target_ids = list(dict.fromkeys([*body_ids, *(key for key, _, _ in scope_headings)]))
        if not _selection_allows_target(evidence, target_ids, selections):
            continue
        source_text = '\n'.join(item.text for item in body if item.kind != 'selection_mark')
        periods = re.findall(r'(?:오전|오후)\s*검사(?:인)?\s*경우', source_text)
        if periods and (any(item.input_needs_review for item in body) or any(
                ReadingValidator(evidence).weak_text(body_ids, period, require_all=True) for period in periods)):
            continue
        dates = _section_dates(evidence, body, headings, local_headings)
        matching = {name: [event for event in choices if _matches_dates(event, dates)
                          and _condition_matches(source_text, event)] for name, choices in candidates.items()}
        for name, choices in matching.items():
            if not choices:
                continue
            exam = choices[0]['fields']['exam_name']['value']
            if (_explicit_target(source_text, exam) and not any(
                    item.input_needs_review or any(_compact(word) in name for word in item.low_confidence_words)
                    for item in body)):
                target_names.add(name)
        if target_names and any(name in candidates and name not in target_names for _, _, name in scope_headings):
            continue
        if not target_names and local_headings:
            key, heading, name = local_headings[0]
            if (matching.get(name) and heading.bbox
                    and not heading.handwritten and not heading.input_needs_review
                    and not heading.low_confidence_words
                    and all(item.page == heading.page and item.bbox
                            and item.bbox[1] >= heading.bbox[3] for item in body if item.kind != 'selection_mark')):
                target_names.add(name)
                label_ids.append(key)
        if len(target_names) != 1:
            continue
        choices = matching[next(iter(target_names))]
        if len(choices) != 1:
            continue
        target = choices[0]
        if re.search(r'검사\s*후|퇴원\s*후|수술\s*후', source_text):
            continue
        name = _compact(target['fields']['exam_name']['value'])
        if re.search(re.escape(name) + r'(?:검사)?(?:가|이|은|는|을|를)?(?:아닌|아니라|아니면|제외|외의|이외|외에는|말고|또는|중선택)',
                     _compact(source_text)):
            continue
        review = content_review or dict(status='extracted', needs_review=False, review_reason=None)
        instruction.update(applies_to=[target['event_id']], **review)
        yield instruction, label_ids
