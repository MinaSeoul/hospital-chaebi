"""Internal validation findings and the existing VisitPlan review metadata."""
from dataclasses import asdict, dataclass, field
from enum import Enum

from .vision import REVIEW_REASONS


class IssueKind(str, Enum):
    READING = 'reading'
    INTERPRETATION = 'interpretation'
    LINKING = 'linking'


@dataclass(frozen=True)
class ValidationIssue:
    kind: IssueKind
    code: str
    evidence_ids: tuple[str, ...] = ()


def review_metadata(status, ids, reason, confidence=None):
    needs_review = status != 'extracted'
    if needs_review and reason not in REVIEW_REASONS:
        reason = 'ambiguous'
    return dict(confidence=confidence, status='needs_review' if needs_review else 'extracted',
                evidence_ids=ids, needs_review=needs_review, review_reason=reason if needs_review else None)


@dataclass
class ReviewDecision:
    status: str
    reason: str | None
    issues: list[ValidationIssue] = field(default_factory=list)

    @classmethod
    def from_model(cls, item, *, evidence_ids=(), recheck_link=False):
        status, reason = item.get('status'), item.get('review_reason')
        if recheck_link and reason == 'unclear_event_link':
            return cls('extracted', None)
        result = cls(status if status in {'extracted', 'needs_review'} else 'needs_review', reason)
        if result.status != 'extracted':
            kind = (IssueKind.READING if reason in {'illegible', 'masked', 'cropped', 'low_confidence'}
                    else IssueKind.LINKING if reason == 'unclear_event_link' else IssueKind.INTERPRETATION)
            result.observe(kind, 'model_' + (reason if reason in REVIEW_REASONS else 'uncertain'),
                           evidence_ids)
        return result

    def observe(self, kind, code, ids=()):
        issue = ValidationIssue(kind, code, tuple(ids))
        if issue not in self.issues:
            self.issues.append(issue)

    def require(self, kind, code, reason, ids=(), *, preserve_reason=False):
        self.observe(kind, code, ids)
        self.status = 'needs_review'
        self.reason = (self.reason or reason) if preserve_reason else reason

    def metadata(self, ids, confidence=None):
        return review_metadata(self.status, ids, self.reason, confidence)


def instruction_metadata(content, linking, ids, confidence=None):
    content_reason = content.metadata(ids)['review_reason']
    link_reason = linking.metadata(ids)['review_reason']
    reason = content_reason or link_reason
    return {**review_metadata('needs_review' if reason else 'extracted', ids, reason, confidence),
            'review_details': {'content': content_reason, 'linking': link_reason}}


def instruction_review_details(item):
    details = item.get('review_details')
    if details is not None:
        return details
    reason = (item.get('review_reason') or 'ambiguous') if item.get('needs_review') else None
    return {'content': reason if reason != 'unclear_event_link' else None,
            'linking': reason if reason == 'unclear_event_link' else None}


@dataclass
class ValidationReport:
    """Opt-in diagnostics. Source text and images are never included."""
    items: list[dict] = field(default_factory=list)

    def record(self, document_id, path, decision, metadata):
        self.items.append(dict(document_id=document_id, path=path,
                               needs_review=metadata['needs_review'], review_reason=metadata['review_reason'],
                               issues=[{**asdict(issue), 'resolved': False} for issue in decision.issues]))

    def add(self, document_id, path, kind, code, ids, metadata):
        entry = self._entry(document_id, path)
        if entry is None:
            decision = ReviewDecision('extracted', None)
            decision.observe(kind, code, ids)
            self.record(document_id, path, decision, metadata)
            return
        issue = {**asdict(ValidationIssue(kind, code, tuple(ids))), 'resolved': False}
        if issue not in entry['issues']:
            entry['issues'].append(issue)
        entry.update(needs_review=metadata['needs_review'], review_reason=metadata['review_reason'])

    def linked(self, document_id, path, metadata):
        entry = self._entry(document_id, path)
        if entry is not None:
            for issue in entry['issues']:
                if issue['kind'] == IssueKind.LINKING:
                    issue['resolved'] = True
            entry.update(needs_review=metadata['needs_review'], review_reason=metadata['review_reason'])

    def _entry(self, document_id, path):
        return next((item for item in reversed(self.items)
                     if item['document_id'] == document_id and item['path'] == path), None)
