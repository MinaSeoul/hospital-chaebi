"""Bind a successful full-image recheck to its exact claim and source locations."""
import hashlib
import json

from .evidence_text import _box


CLAIM_KEYS = ('value', 'raw_text', 'text', 'category', 'condition', 'status', 'review_reason',
              'candidates', 'evidence_ids', 'selection_ids', 'applies_to', 'body_evidence_ids',
              'condition_evidence_ids', 'context_evidence_ids', 'selection_evidence_ids')


def fingerprint(raw, evidence, image_pages, selections=()):
    ids = raw.get('evidence_ids') or []
    if (not ids or any(not isinstance(key, str) or key not in evidence for key in ids)
            or any(evidence[key].page not in image_pages or evidence[key].input_needs_review
                   or _box(evidence[key]) is None for key in ids)):
        return None
    sources = [(key, evidence[key].source_id, evidence[key].page, evidence[key].bbox, evidence[key].text)
               for key in ids]
    content = {'claim': {key: raw[key] for key in CLAIM_KEYS if key in raw}, 'sources': sources,
               'selections': selections or []}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def confirmed(raw, evidence, image_pages, proofs, selections=()):
    key = fingerprint(raw, evidence, image_pages, selections)
    return key is not None and key in proofs
