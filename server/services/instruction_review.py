"""Compose meaning, reading and schedule-link checks for one instruction."""
from dataclasses import dataclass

from .instruction_linking import instruction_scope
from .validation_result import IssueKind, ReviewDecision


@dataclass(frozen=True)
class CheckedInstruction:
    value: dict
    can_link: bool


def check_instruction(checker, raw, verified_text, doc_type, local_to_global, *, path=None):
    text = (raw.get('text') or '').strip()
    if not text:
        return None
    ids = checker.ids(raw.get('evidence_ids'))
    decision = ReviewDecision.from_model(raw, evidence_ids=ids, recheck_link=True)
    scope = instruction_scope(raw, verified_text, doc_type, local_to_global)
    scope.check_target(decision, ids)
    if not ids or any(key not in checker.evidence for key in raw.get('evidence_ids') or []):
        decision.require(IssueKind.INTERPRETATION, 'missing_evidence', 'insufficient_evidence', ids, preserve_reason=True)
    if verified_text is not None:
        text = verified_text
    else:
        decision.require(IssueKind.INTERPRETATION, 'instruction_source_mismatch', 'insufficient_evidence', ids)
    reading_ids = [key for key in ids if key not in checker.list_markers]
    checker.check_selection(decision, raw, reading_ids)
    checker.reading.apply_text(decision, ids, text, require_all=True, review_ids=reading_ids)
    scope.check_required(decision, ids)
    category = raw.get('category') if raw.get('category') in {
        'arrival', 'fasting', 'medication', 'bring', 'caution', 'care'} else 'other'
    result = dict(category='care' if scope.daily_care else category, text=text,
                  applies_to=scope.applies_to, condition=raw.get('condition') or None, timing=None,
                  **decision.metadata(ids))
    checker.record(path, decision, result)
    return CheckedInstruction(result, all(issue.kind == IssueKind.LINKING for issue in decision.issues))
