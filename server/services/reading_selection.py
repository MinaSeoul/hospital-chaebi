"""Rebase complete selection text anchors without changing a selection decision."""
from dataclasses import dataclass
import re

from .selection_validation import SelectionValidator
from .text_presentation import comparison_text, marker_only


_GLYPHS = r'□☐☑☒■▣✓✔√●○'
_LEADING = re.compile(r'^([ \t]*[' + _GLYPHS + r'][ \t]*)')
_MARK = re.compile(r':(?:un)?selected:|[' + _GLYPHS + r']')
_ORDINAL = re.compile(r'^\s*(\d{1,2}[.)])\s+')


def selection_text_views(before, after):
    """Strip one identical leading glyph for comparison, never from evidence."""
    left, right = _LEADING.match(before), _LEADING.match(after)
    if left or right:
        if not left or not right or left[0] != right[0]:
            return None
        before, after = before[left.end():], after[right.end():]
    if not before.strip() or not after.strip() or _MARK.search(before) or _MARK.search(after):
        return None
    return before, after, bool(left)


@dataclass(frozen=True)
class RebasedSelections:
    observations: list | None


def checkbox_candidate_endorses(item, target, source, transcript, evidence, structure):
    candidates = item.get('candidates')
    if not candidates:
        return True
    if not isinstance(candidates, list) or len(candidates) != 1 or not isinstance(candidates[0], dict):
        return False
    candidate = candidates[0]
    value = item.get('start') if target == 'time' and not item.get('end') else item.get('value')
    refs, selected = candidate.get('evidence_ids'), item.get('selection_ids')
    if (not isinstance(value, str) or candidate.get('mark') != 'checkbox'
            or not isinstance(candidate.get('value'), str)
            or comparison_text(candidate['value']) != comparison_text(value)
            or not isinstance(candidate.get('raw_text'), str)
            or comparison_text(candidate['raw_text']) not in {comparison_text(source.text), comparison_text(transcript)}
            or not isinstance(selected, list) or len(selected) != 1 or not isinstance(selected[0], str)
            or not isinstance(refs, list) or not refs
            or any(not isinstance(key, str) or key not in evidence for key in refs)
            or len(set(refs)) != len(refs) or not set(refs) <= set(item.get('evidence_ids') or [])):
        return False
    textual = [key for key in refs if evidence[key].kind != 'selection_mark' and not marker_only(evidence[key].text)]
    return bool(textual) and all(structure.units[key] == structure.units[source.short_id] for key in textual)


def rebase_selection_anchors(evidence, proposed, observations, claims, structure, equivalents,
                             transcript, links, image_pages, *, text_views):
    """Return an atomic validation copy, or reject an unsafe anchor change."""
    if observations is not None and not isinstance(observations, list):
        return None
    units = set().union(*(structure.units[key] for key in equivalents))
    cells = {cell.short_id for key in equivalents if (cell := structure.cell(key))}

    def related(refs):
        return any(isinstance(key, str) and key in structure.units
                   and (bool(units.intersection(structure.units[key])) or key in cells) for key in refs or [])

    old_text, new_text, has_glyph = text_views
    old_texts = {comparison_text(old_text)}
    before, after, affected, supported_marks = [], [], set(), set()
    for item in observations or []:
        if not isinstance(item, dict):
            return None
        if not related(item.get('evidence_ids')):
            before.append(item)
            after.append(item)
            continue
        refs = item.get('evidence_ids')
        anchor_before, anchor_after = old_text, new_text
        if item.get('role') == 'list_marker':
            left, right = _ORDINAL.match(old_text), _ORDINAL.match(new_text)
            if left and right and left[1] == right[1] and comparison_text(item.get('target_text') or '') in {
                    comparison_text(old_text[left.end():]), comparison_text(new_text[right.end():])}:
                anchor_before, anchor_after = old_text[left.end():], new_text[right.end():]
        if (not isinstance(refs, list) or any(not isinstance(key, str) or key not in evidence for key in refs)
                or not isinstance(item.get('id'), str) or not isinstance(item.get('role'), str)
                or item['role'] not in {'choice', 'list_marker', 'emphasis'}
                or not isinstance(item.get('state'), str) or not isinstance(item.get('cardinality'), str)
                or item['role'] == 'choice' and (not isinstance(item.get('group_id'), str) or not item['group_id'].strip())
                or not isinstance(item.get('target_text'), str)
                or comparison_text(item['target_text']) not in old_texts | {
                    comparison_text(new_text), comparison_text(anchor_before), comparison_text(anchor_after)}):
            return None
        textual = [key for key in refs if evidence[key].kind != 'selection_mark' and not marker_only(evidence[key].text)]
        if not textual or any(structure.units[key] != units for key in textual):
            return None
        affected.add(item['id'])
        supported_marks.update(refs)
        before.append({**item, 'target_text': anchor_before})
        after.append({**item, 'target_text': anchor_after})
    if has_glyph and not affected:
        return None
    # Even a second option with a mismatched text anchor still explicitly
    # reports a selected state; never erase that group-level conflict.
    groups = {item.get('group_id') for item in after if item.get('id') in affected and item.get('role') == 'choice'}
    for group in groups:
        members = [item for item in after if item.get('role') == 'choice' and item.get('group_id') == group]
        if (any(not isinstance(item.get('cardinality'), str) or not isinstance(item.get('state'), str) for item in members)
                or len({item.get('cardinality') for item in members}) != 1
                or any(item.get('state') not in {'selected', 'unselected', 'unclear'} for item in members)
                or any(item.get('cardinality') == 'single' for item in members)
                    and sum(item.get('state') == 'selected' for item in members) > 1):
            return None
    # An OCR mark with no independent role/state observation remains unresolved.
    if any(related(targets) and mark not in supported_marks for mark, targets in links.items()):
        return None
    old = SelectionValidator(evidence, before if observations is not None else None, image_pages)
    new = SelectionValidator(proposed, after if observations is not None else None, image_pages)
    if affected.intersection(old.invalid | new.invalid | old.conflicts | new.conflicts):
        return None
    if not new.invalid <= old.invalid or not new.conflicts <= old.conflicts:
        return None
    for _, target, item in claims:
        if not related(item.get('evidence_ids')):
            continue
        refs = item.get('selection_ids') or []
        if (not isinstance(refs, list) or any(not isinstance(key, str) for key in refs)
                or len(set(refs)) != len(refs)
                or any(key not in new.items or key in new.invalid or key in new.conflicts for key in refs)):
            return None
        marks = item.get('selection_evidence_ids') or []
        if (not isinstance(marks, list) or any(not isinstance(key, str) or key not in evidence for key in marks)
                or any(related([key]) and key not in supported_marks for key in marks)):
            return None
        if item.get('candidates'):
            # Endorsement already proved one identical checkbox candidate; its
            # observed choice must still be selected at this exact text unit.
            if len(refs) != 1:
                return None
            selected = new.items[refs[0]]
            if (selected.get('role') != 'choice' or selected.get('state') != 'selected'
                    or selected.get('cardinality') != 'single' or refs[0] not in affected
                    or not set(item['candidates'][0]['evidence_ids']) <= set(selected['evidence_ids']) | set(equivalents)):
                return None
    return RebasedSelections(after if observations is not None else None)
