"""Validate instruction citation roles before comparing source text."""
import re


ROLE_KEYS = ('body_evidence_ids', 'condition_evidence_ids', 'selection_evidence_ids')


def _compact(text):
    return re.sub(r'\s+', '', text or '').casefold()


def valid_instruction_roles(raw, evidence, selection_links, *, require_marks=True, visual_text_ids=(),
                            structural_ids=(), visual_marker_ids=()):
    if not any(key in raw for key in ROLE_KEYS):
        return True
    groups = {}
    for key in (*ROLE_KEYS, 'context_evidence_ids', 'evidence_ids'):
        refs = raw.get(key)
        if (not isinstance(refs, list) or any(not isinstance(ref, str) or ref not in evidence for ref in refs)
                or len(set(refs)) != len(refs)):
            return False
        groups[key] = set(refs)
    body, condition, marks = (groups[key] for key in ROLE_KEYS)
    context = groups['context_evidence_ids']
    if not body or body | condition | marks | context != groups['evidence_ids']:
        return False
    text_marks = {key for key in marks if evidence[key].kind != 'selection_mark' and key not in visual_marker_ids}
    # Prose stays in the body. Verified table headers and ordinals are restored
    # by the quote renderer rather than counted as missing instruction text.
    if not text_marks <= set(visual_text_ids) & (body | condition | set(structural_ids)):
        return False
    if (marks - text_marks) & (body | condition | context) or context & (body | condition | marks):
        return False
    if any(evidence[key].kind == 'selection_mark' for key in body | condition | context):
        return False
    if any(evidence[key].kind == 'custom_field' for key in body | condition):
        return False
    # Legacy responses require linked OCR mark IDs; image-based selections do not.
    required_marks = {key for key, targets in selection_links.items()
                      if set(targets) & (body | condition | context)}
    if require_marks and not required_marks <= marks:
        return False
    text = raw.get('condition')
    if not text:
        return not condition
    if not isinstance(text, str) or not condition:
        return False
    quoted = _compact(''.join(evidence[key].text for key in raw['condition_evidence_ids']))
    parts = re.split(r'\s+/\s+|[;\r\n]+', text)
    cursor = 0
    for part in parts:
        part = _compact(part)
        found = quoted.find(part, cursor)
        if not part or found < 0:
            return False
        cursor = found + len(part)
    return True
