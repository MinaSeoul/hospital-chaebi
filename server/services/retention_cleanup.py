"""Allowlisted Blob cleanup; dry-run unless explicitly enabled by the caller.

Never deletes journals, ownership, retention fences, unknown paths or records
without a known, timezone-aware expiry. Source fences coordinate with writers.
"""
import re
from collections import Counter
from datetime import datetime, timezone

from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError, ResourceModifiedError, ResourceNotFoundError

from .retention_blob_json import _read, _write
from .retention_constants import POLICY

UUID = r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
OP = r'(ocr|plan)_[0-9a-f]{64}'


def timestamp(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError('Expiry requires a timezone')
    return parsed


def source_ids(payload):
    found = set()
    for page in payload.get('document', {}).get('pages', []):
        match = re.fullmatch(f'({UUID})_p[0-9]+', page.get('masked_image_id', ''))
        if match:
            found.add(match[1])
    return found


def source_expiry(uploads, document_id):
    index, _ = _read(uploads, f'result-index/ocr/{document_id}.json')
    extension, _ = _read(uploads, f'retention/ocr/{document_id}.json')
    if not index:
        return None  # Legacy blobs need an explicit migration decision.
    dates = [timestamp(index['expires_at'])]
    if extension:
        if extension.get('policy') != POLICY:
            raise ValueError('Unknown retention policy')
        dates.append(timestamp(extension['expires_at']))
    return max(dates)


def fence_expired_source(uploads, document_id, cutoff):
    """CAS tombstone blocks a concurrent writer from extending deleted photos."""
    name = f'retention/ocr/{document_id}.json'
    for _ in range(8):
        current, etag = _read(uploads, name)
        expiry = source_expiry(uploads, document_id)
        if expiry is None or expiry > cutoff:
            return False
        if current and current.get('deleting'):
            return True
        try:
            _write(uploads, name, {'policy': POLICY, 'expires_at': expiry.isoformat(), 'deleting': True}, etag)
            return True
        except (ResourceExistsError, ResourceModifiedError):
            continue
    return False


def sweep(uploads, results, *, apply=False, cutoff=None, limit=1000):
    cutoff = cutoff or datetime.now(timezone.utc)
    if cutoff.tzinfo is None or limit < 1:
        raise ValueError('Invalid cleanup arguments')
    names = {'uploads': [blob.name for blob in uploads.list_blobs()],
             'results': [blob.name for blob in results.list_blobs()]}
    # Read all still-live staged plan references BEFORE making any deletion.
    # Malformed records abort the sweep, so they cannot silently lose sources.
    holds = {}
    for name in names['results']:
        if re.fullmatch(r'staged-results/plan_[0-9a-f]{64}\.json', name):
            staged, _ = _read(results, name)
            if staged and timestamp(staged['expires_at']) > cutoff:
                for source in source_ids(staged['payload']):
                    holds[source] = max(holds.get(source, cutoff), timestamp(staged['expires_at']))
    counts = Counter(scanned=0, candidates=0, deleted=0, protected=0, unknown=0, changed=0)

    def expiry_for(container_name, name):
        container = uploads if container_name == 'uploads' else results
        source = None
        if container_name == 'uploads':
            match = re.fullmatch(f'({UUID})/(?:ocr\\.json|p[0-9]+\\.jpg)', name)
            checkpoint = re.fullmatch(f'page-checkpoints/({UUID})\\.json', name)
            if match or checkpoint:
                source = (match or checkpoint)[1]
                expiry = source_expiry(uploads, source)
                return expiry, source
        match = re.fullmatch(f'staged-results/({OP})\\.json', name)
        if match:
            staged, _ = _read(container, name)
            if staged is None:
                return None, None
            kind = match[2]
            if (container_name == 'uploads') != (kind == 'ocr'):
                return None, None
            expiry = timestamp(staged['expires_at'])
            payload = staged['payload']
            if kind == 'ocr':
                source = payload['document_id']
                if not re.fullmatch(UUID, source):
                    raise ValueError('Invalid staged source')
                canonical = source_expiry(uploads, source)
                return (max(expiry, canonical) if canonical else None), source
            index, _ = _read(results, f"result-index/plan/{payload['document_id']}.json")
            return max(expiry, timestamp(index['expires_at'])) if index else expiry, None
        if container_name == 'results' and re.fullmatch(f'plans/{UUID}\\.json', name):
            result_id = name[len('plans/'):-len('.json')]
            index, _ = _read(results, f'result-index/plan/{result_id}.json')
            return timestamp(index['expires_at']) if index else None, None
        if container_name == 'results' and re.fullmatch(r'vision-results/[0-9a-f]{64}\.json', name):
            cache, _ = _read(results, name)
            if not cache:
                return None, None
            expiry = timestamp(cache['expires_at'])
            source = cache['document_id']
            if not re.fullmatch(UUID, source):
                raise ValueError('Invalid cached source')
            canonical = source_expiry(uploads, source)
            return max(expiry, canonical) if canonical else expiry, source
        return None, None

    for container_name, paths in names.items():
        container = uploads if container_name == 'uploads' else results
        for name in paths:
            counts['scanned'] += 1
            expiry, source = expiry_for(container_name, name)
            if expiry is None:
                counts['unknown'] += 1
                continue
            if expiry > cutoff or (source and holds.get(source, cutoff) > cutoff):
                counts['protected'] += 1
                continue
            if counts['candidates'] >= limit:
                counts['limited'] += 1
                continue
            counts['candidates'] += 1
            if not apply:
                continue
            try:
                etag = container.get_blob_client(name).get_blob_properties().etag
            except ResourceNotFoundError:
                counts['changed'] += 1
                continue
            # Reread current policy, then fence source references before delete.
            expiry, source = expiry_for(container_name, name)
            if expiry is None or expiry > cutoff:
                counts['changed'] += 1
                continue
            if source and not fence_expired_source(uploads, source, cutoff):
                counts['changed'] += 1
                continue
            try:
                container.delete_blob(name, etag=etag, match_condition=MatchConditions.IfNotModified)
                counts['deleted'] += 1
            except (ResourceModifiedError, ResourceNotFoundError):
                counts['changed'] += 1
    return dict(counts)
