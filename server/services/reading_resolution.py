"""Select an image reading corroborated by extraction without changing stored OCR."""
from copy import deepcopy
from dataclasses import replace
import math
import re

from .evidence_text import EvidenceStructure, _covered, name_supported, same_image, selection_links
from .evidence_validation import dates_for_quote, times_in
from .event_validation import grounded_event_references
from .reading_selection import checkbox_candidate_endorses, rebase_selection_anchors, selection_text_views
from .text_presentation import comparison_text, marker_only
from .visual_reading import observation


def _claims(output):
    yield 'hospital', 'hospital', output.get('hospital') or {}
    for index, event in enumerate(output.get('events') or []):
        for target, item in (event.get('fields') or {}).items():
            yield f'events.{index}.fields.{target}', target, item
        for clock_index, item in enumerate(event.get('times') or []):
            yield f'events.{index}.times.{clock_index}', 'time', item
    for index, item in enumerate(output.get('instructions') or []):
        yield f'instructions.{index}', 'instruction', item
    for index, item in enumerate(output.get('contacts') or []):
        yield f'contacts.{index}', 'contact', item


def _endorses(item, target, source, transcript, evidence, structure):
    if (item.get('status') not in {'extracted', 'needs_review'}
            or not checkbox_candidate_endorses(item, target, source, transcript, evidence, structure)
            or item.get('review_reason') not in {None, 'low_confidence', 'insufficient_evidence',
                                               'unclear_event_link'}):
        return False
    quote = item.get('text') if target == 'instruction' else item.get('raw_text') or item.get('value')
    if not isinstance(quote, str) or not comparison_text(quote):
        return False
    if target == 'instruction':
        return comparison_text(transcript) in comparison_text(quote)
    if (comparison_text(quote) not in {comparison_text(source.text), comparison_text(transcript)}
            and comparison_text(quote) not in comparison_text(transcript)):
        return False
    if target == 'date':
        return dates_for_quote(transcript, transcript) == {item.get('value')}
    if target == 'time':
        clocks = {item.get('start'), item.get('end')} - {None, ''}
        return bool(clocks) and times_in(transcript, allow_ambiguous=False) == clocks
    if target == 'contact':
        return comparison_text(transcript) == comparison_text(item.get('value') or '')
    return name_supported({source.short_id: replace(source, text=transcript)}, [source.short_id],
                          transcript, item.get('value'), target=target)


def _context_only(item, target, ids):
    if target != 'instruction':
        return False
    roles = ('body_evidence_ids', 'condition_evidence_ids', 'context_evidence_ids', 'selection_evidence_ids')
    if any(not isinstance(item.get(role), list) or any(not isinstance(key, str) for key in item[role])
           for role in roles):
        return False
    active = set().union(*(set(item[role]) for role in roles if role != 'context_evidence_ids'))
    return bool(ids.intersection(item['context_evidence_ids'])) and not ids.intersection(active)


def _corroborated_claim(item, target, structure, corroborated_units):
    refs = item.get('evidence_ids') or []
    if target == 'instruction' and isinstance(item.get('body_evidence_ids'), list):
        refs = [*item['body_evidence_ids'], *(item.get('condition_evidence_ids') or [])]
    refs = [key for key in refs if not isinstance(key, str) or key not in structure.evidence
            or (structure.evidence[key].kind != 'selection_mark' and not marker_only(structure.evidence[key].text))]
    return bool(refs) and all(isinstance(key, str) and key in structure.units
                             and structure.units[key] <= corroborated_units for key in refs)


def _valid_source(source, image_pages):
    box = source.bbox
    return (source.kind == 'line' and source.page in image_pages and isinstance(box, list) and len(box) == 4
            and all(type(v) in (int, float) and math.isfinite(v) for v in box)
            and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1)


def _aliases_agree(evidence, equivalents, transcript):
    return not any((read := observation(evidence[key])) and
                   (read['status'] != 'clear' or comparison_text(read['transcript']) != comparison_text(transcript))
                   for key in equivalents)


def _complete_cell_source(source, structure):
    """A partial line must not make an uncited table condition disappear."""
    parents = [cell for cell in structure.cells if _covered(source, cell)]
    return not parents or len(parents) == 1 and comparison_text(parents[0].text) == comparison_text(source.text)


def _cell_replacements(source, transcript, structure):
    """Replace one complete OCR line inside a cell, preserving every surrounding clause."""
    pattern = r'\s*'.join(re.escape(char) for char in source.text if not char.isspace())
    if not pattern:
        return None
    replacements = {}
    for cell in structure.cells:
        if not _covered(source, cell):
            continue
        matches = list(re.finditer(pattern, cell.text))
        if len(matches) != 1:
            return None
        match = matches[0]
        replacements[cell.short_id] = cell.text[:match.start()] + transcript + cell.text[match.end():]
    return replacements


def resolve_readings(result):
    """Return a validation copy; retain the original readings for replay and audit."""
    if not result.image_pages:
        return result
    structure = EvidenceStructure(result.evidence)
    evidence = dict(result.evidence)
    output = deepcopy(result.output)
    output['events'] = [grounded_event_references(result.evidence, event, structure=structure)
                        for event in output.get('events') or []]
    claims = list(_claims(output))
    links = selection_links(result.evidence)
    resolved = []
    resolved_paths = set()
    corroborated_units = set()
    for source in result.evidence.values():
        read = observation(source)
        if (_valid_source(source, result.image_pages) and read and read['status'] == 'clear'
                and _complete_cell_source(source, structure)
                and comparison_text(source.text) == comparison_text(read['transcript'])
                and _aliases_agree(result.evidence, structure.equivalent_ids(source.short_id), read['transcript'])):
            corroborated_units.update(structure.units[source.short_id])
    for source in result.evidence.values():
        read = observation(source)
        if (not _valid_source(source, result.image_pages) or not read or read['status'] != 'clear'
                or comparison_text(source.text) == comparison_text(read['transcript'])):
            continue
        transcript = read['transcript']
        cells = _cell_replacements(source, transcript, structure)
        if cells is None:
            continue
        equivalents = structure.equivalent_ids(source.short_id)
        text_views = selection_text_views(source.text, transcript)
        if text_views is None or not _aliases_agree(result.evidence, equivalents, transcript):
            continue
        old_quote, new_quote, _ = text_views
        quote_source = replace(source, text=old_quote)
        cited = [(path, target, item) for path, target, item in claims
                 if equivalents.intersection(item.get('evidence_ids') or [])
                 and not _context_only(item, target, equivalents)]
        if any(target == 'instruction' and any(comparison_text(text) not in comparison_text(item.get('text') or '')
                                               for text in cells.values())
               for _, target, item in cited):
            continue  # A line correction cannot drop another condition in its table cell.
        if not cited or not all(_endorses(item, target, quote_source, new_quote, result.evidence, structure)
                                for _, target, item in cited):
            continue
        proposed = dict(evidence)
        for key in equivalents:
            original = result.evidence[key]
            if (original.input_needs_review or original.handwritten or not same_image(original, source)
                    or comparison_text(original.text) != comparison_text(source.text)):
                continue
            proposed[key] = replace(original, text=transcript, low_confidence_words=[], low_confidence_ranges=[],
                                    reading_confirmation=None, reading_observation=None)
        for key, text in cells.items():
            if key not in equivalents:
                proposed[key] = replace(evidence[key], text=text, reading_confirmation=None, reading_observation=None)
        active = [(path, target, item) for path, target, item in claims if not _context_only(item, target, equivalents)]
        rebased = rebase_selection_anchors(evidence, proposed, output.get('selections'), active, structure,
                                           equivalents, transcript, links, result.image_pages, text_views=text_views)
        if rebased is None:
            continue
        evidence = proposed
        if 'selections' in output:
            output['selections'] = rebased.observations
        for key in equivalents:
            if evidence[key] is not result.evidence[key]:
                corroborated_units.update(structure.units[key])
        for path, target, item in cited:
            if target != 'instruction' and 'raw_text' in item:
                if comparison_text(item.get('raw_text') or '') not in comparison_text(new_quote):
                    item['raw_text'] = new_quote
            if item.get('candidates'):
                if comparison_text(item['candidates'][0].get('raw_text') or '') not in comparison_text(new_quote):
                    item['candidates'][0]['raw_text'] = item.get('raw_text') or new_quote
            resolved_paths.add(path)
        resolved.append({'source_id': source.source_id, 'page': source.page, 'evidence_id': source.short_id,
                         'method': 'extraction_and_image_transcription'})
    if not resolved:
        return result
    for path, target, item in claims:
        if path in resolved_paths and item.get('review_reason') in {'low_confidence', 'insufficient_evidence'}:
            if not _corroborated_claim(item, target, structure, corroborated_units):
                continue
            item.update(status='extracted', review_reason=None)
    return replace(result, output=output, evidence=evidence,
                   reading_check={**result.reading_check, 'resolved_sources': resolved})
