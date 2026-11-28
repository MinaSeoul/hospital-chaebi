"""Attach verified preparation items to an unambiguous exam in the same analysis."""
import re
from dataclasses import dataclass

from .evidence_text import selection_links, same_image
from .evidence_validation import dates_for_quote
from .instruction_validation import standalone_aftercare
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
        applies_to = mapped or None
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


def _condition_matches(instruction, target):
    text = _compact(instruction['text'] + ' ' + (instruction['condition'] or ''))
    periods = re.findall(r'(오전|오후)검사(?:인)?경우', text)
    if periods:
        hours = {int(t['start'][:2]) for t in target['times'] if t['kind'] == 'appointment'
                 and t.get('start') and not t['needs_review']}
        if len(hours) != 1 or len(set(periods)) != 1:
            return False
        if (next(iter(hours)) < 12) != (periods[0] == '오전'):
            return False
        text = re.sub(r'(오전|오후)검사(?:인)?경우', '', text)
    text = re.sub(r'\d+일전', '', text)
    return not re.search(r'\d(?:년|월|일)|경우|아닌|제외|또는|중선택|오전|오후', text)


def link_preparations(events, pending):
    candidates = {}
    for event in events:
        name = event['fields'].get('exam_name') or {}
        if event['kind'] != 'exam' or not name.get('value') or name.get('needs_review'):
            continue
        candidates.setdefault(_compact(name['value']), []).append(event)

    for instruction, evidence, body_ids in pending:
        if (instruction['applies_to'] or instruction['review_reason'] != 'unclear_event_link'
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
        marked_ids = {key for links in selection_links(evidence).values() for key in links}
        if marked_ids.intersection(body_ids) or any(key in marked_ids for key, _, _ in scope_headings):
            continue
        for name, choices in candidates.items():
            if len(choices) != 1:
                continue
            exam = choices[0]['fields']['exam_name']['value']
            if _explicit_target(instruction['text'], exam):
                target_names.add(name)
        if target_names and any(name in candidates and name not in target_names for _, _, name in scope_headings):
            continue
        if not target_names and local_headings:
            key, heading, name = local_headings[0]
            if (name in candidates and len(candidates[name]) == 1 and heading.bbox
                    and not heading.handwritten and not heading.input_needs_review
                    and not heading.low_confidence_words
                    and all(item.page == heading.page and item.bbox
                            and item.bbox[1] >= heading.bbox[3] for item in body if item.kind != 'selection_mark')):
                target_names.add(name)
                label_ids.append(key)
        if len(target_names) != 1:
            continue
        target = candidates[next(iter(target_names))][0]
        dated = [item.text for item in evidence.values() if item.kind == 'line'
                 and re.search(r'예약일|검사일', item.text) and re.search(r'\d', item.text)]
        target_date = target['fields'].get('date') or {}
        if dated and (target_date.get('needs_review') or any(
                dates_for_quote(text, text) != {target_date.get('value')} for text in dated)):
            continue
        if re.search(r'검사\s*후|퇴원\s*후|수술\s*후', instruction['text']):
            continue
        if not _condition_matches(instruction, target):
            continue
        instruction.update(applies_to=[target['event_id']], status='extracted',
                           needs_review=False, review_reason=None)
        yield instruction, label_ids
