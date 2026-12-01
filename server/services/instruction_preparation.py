"""Prepare instruction text once before independent content and link checks."""
from dataclasses import dataclass

from .instruction_presentation import audience_condition
from .table_instructions import TableInstructions


@dataclass(frozen=True)
class PreparedInstruction:
    raw: dict
    text: str
    content_verified: bool
    content_ids: tuple[str, ...]
    target_mismatch: bool
    content_selection_ids: tuple[str, ...] | None
    link_selection_ids: tuple[str, ...]


def prepare_instructions(checker, instructions, events):
    rows = TableInstructions(checker.evidence, events, structure=checker.selections.structure).prepare_all(instructions)
    rows = checker.coalesce_instructions(rows, events)
    texts = checker.instruction_texts(rows, events)
    prepared = []
    for raw, verified in zip(rows, texts):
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
            text, verified is not None, content_ids, source_valid and not link_valid,
            tuple(content_selections) if isinstance(content_selections, list) else None,
            tuple(link_selections)))
    return prepared
