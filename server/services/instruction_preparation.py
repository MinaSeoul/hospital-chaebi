"""Prepare instruction text once before independent content and link checks."""
from dataclasses import dataclass

from .instruction_presentation import audience_condition
from .table_instructions import TableInstructions
from .evidence_text import same_image, instruction_headers
from .instruction_citations import ROLE_KEYS, valid_instruction_roles
from .text_presentation import comparison_text
from .citation_relocation import relocate_instruction_body


@dataclass(frozen=True)
class PreparedInstruction:
    raw: dict
    text: str
    content_verified: bool
    content_ids: tuple[str, ...]
    target_mismatch: bool
    content_selection_ids: tuple[str, ...] | None
    link_selection_ids: tuple[str, ...]
    image_confirmed: bool = False


def repair_citation_roles(checker, raw, events):
    if checker.image_confirmed(raw):
        return raw
    groups = (*ROLE_KEYS, 'context_evidence_ids', 'evidence_ids')
    if any(not isinstance(raw.get(key), list) or any(not isinstance(ref, str) or ref not in checker.evidence for ref in raw[key])
           for key in groups):
        return raw
    if not valid_instruction_roles(raw, checker.evidence, checker.selection_links,
            require_marks=not checker.selections.enabled,
            visual_text_ids=checker.selections.text_citation_ids(raw),
            visual_marker_ids=checker.selections.marker_citation_ids(raw),
            structural_ids=instruction_headers(checker.evidence, raw['evidence_ids'], structure=checker.selections.structure)):
        return raw
    if checker.instruction_texts([raw], events)[0] is not None:
        return raw
    sources = [checker.evidence[key] for key in raw['evidence_ids']]
    if not sources or any(not same_image(sources[0], item) for item in sources):
        return raw
    text, condition = comparison_text(raw.get('text') or ''), comparison_text(raw.get('condition') or '')
    prose = [item for item in sources if item.kind in {'line', 'table_cell'}]
    body = [item.short_id for item in prose if (quote := comparison_text(item.text)) and quote in text]
    conditions = [item.short_id for item in prose if condition and condition in comparison_text(item.text)]
    if not body or condition and len(conditions) != 1:
        return relocate_instruction_body(checker, raw, events)
    # Reassign only already-cited text. The full quote and target-context checks still apply.
    candidate = {**raw, 'body_evidence_ids': body, 'condition_evidence_ids': conditions,
                 'context_evidence_ids': [key for key in raw['evidence_ids']
                                         if key not in {*body, *conditions, *raw['selection_evidence_ids']}]}
    return (candidate if checker.instruction_texts([candidate], events)[0] is not None
            else relocate_instruction_body(checker, raw, events))


def prepare_instructions(checker, instructions, events):
    rows = [repair_citation_roles(checker, raw, events) for raw in instructions]
    rows = TableInstructions(checker.evidence, events, structure=checker.selections.structure).prepare_all(rows)
    rows = checker.coalesce_instructions(rows, events)
    texts = checker.instruction_texts(rows, events)
    prepared = []
    for raw, verified in zip(rows, texts):
        image_confirmed = checker.image_confirmed(raw)
        text = verified if verified is not None else (raw.get('text') or '').strip()
        source_context, source_valid = checker.instruction_source_context(raw, events)
        _, link_valid = checker.instruction_context(raw, events)
        content_ids = tuple(key for key in checker.ids(raw.get('evidence_ids'))
                            if not source_valid or key not in source_context)
        content_selections = raw.get('selection_ids')
        link_selections = []
        if isinstance(content_selections, list):
            content_selections = []
            for key in raw['selection_ids']:
                observation = checker.selections.items.get(key)
                if (source_valid and observation and key not in checker.selections.invalid
                        and set(observation['evidence_ids']) <= source_context
                        and checker.selections.target_supported(observation, list(source_context))):
                    link_selections.append(key)
                else:
                    content_selections.append(key)
        prepared.append(PreparedInstruction(
            {**raw, 'condition': audience_condition(raw.get('condition'), text)},
            text, verified is not None or image_confirmed, content_ids,
            source_valid and not link_valid and not image_confirmed,
            tuple(content_selections) if isinstance(content_selections, list) else None,
            tuple(link_selections), image_confirmed))
    return prepared
