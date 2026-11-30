"""Presentation normalization after source and safety validation."""
import re
from .validation_result import instruction_review_details


_QUALIFIERS = {'가능하면', '가능하다면', '가급적', '되도록', '되도록이면'}
_GENERAL_CATEGORIES = {'other', 'caution'}


def audience_condition(condition, text):
    if not condition:
        return None
    parts = re.split(r'\s+/\s+|[;\n]+', condition)
    # A recommendation remains in the body; it is not a patient/situation filter.
    kept = [part.strip() for part in parts
            if re.sub(r'\s+', '', part) not in _QUALIFIERS or part.strip() not in text]
    if len(kept) == len(parts):
        return condition
    return ' / '.join(kept) or None


def distinct_instructions(items):
    """Collapse duplicate source/target cards without weakening review metadata."""
    result = []
    for item in items:
        key = (re.sub(r'\s+', '', item['text']), item['condition'],
               tuple(sorted(item['applies_to'] or [])), tuple(sorted(item['evidence_ids'])))
        previous = next((other for other, other_key in result if other_key == key), None)
        if previous is None:
            result.append((item, key))
            continue
        categories = {previous['category'], item['category']}
        specific = categories - _GENERAL_CATEGORIES
        if len(specific) > 1 or previous.get('timing') != item.get('timing'):
            result.append((item, key))
            continue
        previous['category'] = next(iter(specific), previous['category'])
        if item['needs_review'] and not previous['needs_review']:
            for name in ('status', 'needs_review', 'review_reason'):
                previous[name] = item[name]
        if item.get('review_details') is not None or previous.get('review_details') is not None:
            left, right = instruction_review_details(previous), instruction_review_details(item)
            details = {key: left[key] or right[key] for key in ('content', 'linking')}
            previous.update(review_details=details, review_reason=details['content'] or details['linking'],
                            needs_review=any(details.values()), status='needs_review' if any(details.values()) else 'extracted')
        scores = [x for x in [previous.get('confidence'), item.get('confidence')] if x is not None]
        previous['confidence'] = min(scores) if scores else None
    return [item for item, _ in result]
