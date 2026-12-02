"""Check visual list-marker classifications against the OCR list structure."""
import re

from .evidence_text import same_image


_LIST_PREFIX = re.compile(r'^\s*[√✓✔]\s+\S')
_CHOICE = re.compile(r':(?:un)?selected:|[□☐☑☒]')


def confirmed_list_markers(evidence, roles, links):
    if not isinstance(roles, list):
        return frozenset()
    counts = {}
    for role in roles:
        if isinstance(role, dict) and isinstance(role.get('mark_id'), str):
            counts[role['mark_id']] = counts.get(role['mark_id'], 0) + 1
    confirmed = set()
    for role in roles:
        if not isinstance(role, dict) or role.get('role') != 'list_marker':
            continue
        key, refs = role.get('mark_id'), role.get('supporting_line_ids')
        if not isinstance(key, str) or counts.get(key) != 1 or key not in evidence:
            continue
        mark = evidence[key]
        if (mark.kind != 'selection_mark' or mark.state != 'selected' or mark.handwritten
                or not isinstance(refs, list) or len(refs) < 3
                or any(not isinstance(ref, str) or ref not in evidence for ref in refs)
                or len(set(refs)) != len(refs)):
            continue
        lines = [evidence[ref] for ref in refs]
        if any(line.kind != 'line' or not line.bbox or line.handwritten or line.input_needs_review
               or line.low_confidence_words or not same_image(mark, line)
               or not _LIST_PREFIX.match(line.text) or _CHOICE.search(line.text) for line in lines):
            continue
        linked = [line for line in lines if line.short_id in links.get(key, ())]
        if len(linked) != 1 or not mark.bbox:
            continue
        line = linked[0]
        height = line.bbox[3] - line.bbox[1]
        # The OCR candidate must overlap the line's leading glyph, not an adjacent box.
        if not (height > 0 and line.bbox[0] <= (mark.bbox[0] + mark.bbox[2]) / 2
                <= line.bbox[0] + height and mark.bbox[2] - mark.bbox[0] <= height):
            continue
        ordered = sorted(lines, key=lambda item: item.bbox[1])
        if (max(item.bbox[0] for item in lines) - min(item.bbox[0] for item in lines) > height
                or any(right.bbox[1] - left.bbox[3] > 5 * height
                       for left, right in zip(ordered, ordered[1:]))):
            continue
        top, bottom = ordered[0].bbox[1], ordered[-1].bbox[3]
        if any(item.bbox and same_image(mark, item) and item.kind in {'line', 'table_cell'}
               and top <= (item.bbox[1] + item.bbox[3]) / 2 <= bottom
               and abs(item.bbox[0] - line.bbox[0]) <= height
               and (item.kind == 'table_cell' or _CHOICE.search(item.text)) for item in evidence.values()):
            continue
        confirmed.add(key)
    return frozenset(confirmed)
