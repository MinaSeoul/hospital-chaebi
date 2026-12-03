"""Independent content and schedule-link checks for prepared instructions."""
from dataclasses import dataclass, replace

from .instruction_linking import instruction_scope
from .validation_result import IssueKind, ReviewDecision, instruction_metadata


@dataclass(frozen=True)
class CheckedInstruction:
    value: dict
    can_link: bool
    content_review: dict


def check_instruction(checker, prepared, doc_type, local_to_global, *, path=None):
    raw, text = prepared.raw, prepared.text
    if not text:
        return None
    ids = checker.ids(raw.get('evidence_ids'))
    content_ids = list(prepared.content_ids)
    content = ReviewDecision.from_model(raw, evidence_ids=content_ids, recheck_link=True)
    linking = ReviewDecision('extracted', None)
    if not ids or any(key not in checker.evidence for key in raw.get('evidence_ids') or []):
        content.require(IssueKind.INTERPRETATION, 'missing_evidence', 'insufficient_evidence', ids, preserve_reason=True)
    if not prepared.content_verified:
        content.require(IssueKind.INTERPRETATION, 'instruction_source_mismatch', 'insufficient_evidence', content_ids)
    reading_ids = [key for key in content_ids if key not in checker.list_markers]
    content_raw = {**raw, 'evidence_ids': content_ids}
    if prepared.content_selection_ids is not None:
        content_raw['selection_ids'] = list(prepared.content_selection_ids)
    if prepared.image_confirmed:
        content.observe(IssueKind.READING, 'full_image_source_confirmed', content_ids)
    else:
        checker.check_selection(content, content_raw, reading_ids)
        checker.reading.apply_text(content, content_ids, text, require_all=True, review_ids=reading_ids,
                                  decoration_ids=checker.selections.decoration_ids(content_raw),
                                  category=raw.get('category'), condition=raw.get('condition'))
    if raw.get('_table_value_incomplete'):
        content.require(IssueKind.INTERPRETATION, 'table_value_incomplete', 'incomplete', content_ids, preserve_reason=True)

    scope = instruction_scope(raw, text if prepared.content_verified else None, doc_type, local_to_global)
    if prepared.target_mismatch:
        linking.require(IssueKind.LINKING, 'target_context_mismatch', 'unclear_event_link', ids)
    if prepared.link_selection_ids:
        context_ids = [key for key in ids if key not in content_ids]
        link_raw = {**raw, 'evidence_ids': context_ids, 'selection_ids': list(prepared.link_selection_ids)}
        quote = '\n'.join(checker.evidence[key].text for key in context_ids)
        issue = checker.selections.check(link_raw, quote=quote)
        if issue:
            linking.require(IssueKind.LINKING, issue, 'unclear_event_link', context_ids)
    if raw.get('_table_scope_unresolved'):
        linking.require(IssueKind.LINKING, 'table_row_target_uncertain', 'unclear_event_link', ids)
    scope.check_target(linking, ids)
    scope.check_required(linking, ids)
    if linking.status != 'extracted':
        scope = replace(scope, applies_to=None, needs_target=not scope.daily_care)

    category = raw.get('category') if raw.get('category') in {
        'arrival', 'fasting', 'medication', 'bring', 'caution', 'care'} else 'other'
    metadata = instruction_metadata(content, linking, ids)
    result = dict(category='care' if scope.daily_care else category, text=text,
                  applies_to=scope.applies_to, condition=raw.get('condition'), timing=None, **metadata)
    combined = ReviewDecision(metadata['status'], metadata['review_reason'], [*content.issues, *linking.issues])
    checker.record(path, combined, result)
    resolved_link = instruction_metadata(content, ReviewDecision('extracted', None), ids)
    content_review = {key: resolved_link[key] for key in ('status', 'needs_review', 'review_reason', 'review_details')}
    return CheckedInstruction(result, scope.needs_target and not scope.applies_to
                              and not raw.get('_table_scope_unresolved'), content_review)
