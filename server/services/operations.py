"""Durable, ETag-fenced operation journal. No provider request is retried here.

operations/ contains metadata/tombstones and must outlive result payloads.
staged-results/ contains validated results, subject to the result retention
policy. Losing *all* journal and result data destroys deduplication evidence.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import math
import logging
import re
from uuid import uuid4

from azure.core import MatchConditions
from azure.core.exceptions import AzureError, ResourceExistsError, ResourceModifiedError, ResourceNotFoundError
from azure.storage.blob import ContentSettings

LEASE_SECONDS = 180
logger = logging.getLogger(__name__)
# 구형 결과·체크포인트와 날짜 미확정 결과의 기본 기간. 신규 일정일 정책은 retention.py에서 계산한다.
RESULT_RETENTION_SECONDS = 30 * 24 * 60 * 60
_ID = re.compile(r'^(ocr|plan)_[0-9a-f]{64}$')


def now():
    return datetime.now(timezone.utc)


def stamp(value=None):
    return (value or now()).isoformat()


class OperationError(RuntimeError):
    def __init__(self, status_code, code, operation_id, state, retryable=False, retry_after_seconds=0):
        super().__init__(code)
        self.status_code, self.code = status_code, code
        self.operation_id, self.state, self.retryable = operation_id, state, retryable
        self.retry_after_seconds = retry_after_seconds


def retry_delay_seconds(record) -> int:
    if not record or record.get('state') != 'retryable' or not record.get('retry_not_before'):
        return 0
    return max(0, math.ceil((datetime.fromisoformat(record['retry_not_before']) - now()).total_seconds()))


def _read(container, name):
    try:
        download = container.download_blob(name)
        return json.loads(download.readall()), download.properties.etag
    except ResourceNotFoundError:
        return None, None


def _write(container, name, value, etag=None):
    options = {'overwrite': etag is not None}
    if etag is not None:
        options.update(etag=etag, match_condition=MatchConditions.IfNotModified)
    container.upload_blob(name=name, data=json.dumps(value, ensure_ascii=False, allow_nan=False).encode(),
                          content_settings=ContentSettings(content_type='application/json'), **options)


def _index(container, operation_id, result_id, expires_at):
    kind = operation_id.split('_', 1)[0]
    name = f'result-index/{kind}/{result_id}.json'
    value = {'operation_id': operation_id, 'expires_at': expires_at}
    try:
        _write(container, name, value)
    except ResourceExistsError:
        current, _ = _read(container, name)
        if current['operation_id'] != operation_id:
            raise OperationError(422, 'operation_identity_conflict', operation_id, 'uncertain')


def check_result_retention(container, kind, result_id):
    index, _ = _read(container, f'result-index/{kind}/{result_id}.json')
    from .retention import effective_expiry
    expires = effective_expiry(container, kind, result_id, index['expires_at'] if index else None)
    if expires and datetime.fromisoformat(expires) <= now():
        raise OperationError(410, 'analysis_expired', index['operation_id'] if index else '', 'expired')


@dataclass
class Claim:
    container: object
    operation_id: str
    result_id: str
    owner: str | None
    cached: object = None

    def __iter__(self):  # retain the existing internal pair-unpacking interface
        yield self.result_id
        yield self.cached

    @property
    def name(self):
        return f'operations/{self.operation_id}.json'

    @property
    def payload_name(self):
        return f'staged-results/{self.operation_id}.json'

    def transition(self, state, *, before_call=False, **extra):
        for _ in range(5):
            record, etag = _read(self.container, self.name)
            if record is None or record.get('owner') != self.owner:
                raise OperationError(422, 'operation_ownership_lost', self.operation_id, 'uncertain')
            if before_call and (record['state'] != 'preparing' or datetime.fromisoformat(record['lease_until']) <= now()):
                raise OperationError(409, 'operation_lease_expired', self.operation_id, record['state'], True)
            record.update(state=state, updated_at=stamp(), **extra)
            try:
                _write(self.container, self.name, record, etag)
                return
            except ResourceModifiedError:
                continue
        raise OperationError(409, 'operation_contended', self.operation_id, state, True)

    def start(self):
        # Durable CAS happens BEFORE any possibly billable provider call.
        try:
            self.transition('calling', before_call=True, lease_until=stamp(now() + timedelta(seconds=LEASE_SECONDS)))
            # Independent intent history survives claim/result cleanup.
            try:
                _write(self.container, f'analysis-history/{self.operation_id}.json', {
                    'operation_id': self.operation_id, 'result_id': self.result_id,
                    'owner': self.owner, 'created_at': stamp(),
                })
            except ResourceExistsError:
                history, _ = _read(self.container, f'analysis-history/{self.operation_id}.json')
                record, _ = _read(self.container, self.name)
                if not history or not record or (history.get('owner') != self.owner and not record.get('safe_retry_after_intent')):
                    raise OperationError(422, 'analysis_outcome_unknown', self.operation_id, 'uncertain')
            # Fence a worker if a claim was removed/replaced during intent write.
            self.transition('calling')
        except AzureError:
            # start() did not return, so this worker cannot have called AI.
            try:
                self.transition('retryable', lease_until=stamp(), safe_retry_after_intent=True)
            except AzureError:
                pass  # storage unavailable: fail closed, reconcile later
            raise

    def stage(self, payload, *, result_policy=None):
        existing, _ = _read(self.container, self.payload_name)
        expires = stamp(now() + timedelta(seconds=RESULT_RETENTION_SECONDS))
        if self.operation_id.startswith('plan_') and payload.get('retention'):
            expires = payload['retention']['expires_at']
        if existing is None:
            try:
                _write(self.container, self.payload_name, {'payload': payload, 'expires_at': expires,
                    **({'result_policy': result_policy} if result_policy else {})})
            except ResourceExistsError:
                existing, _ = _read(self.container, self.payload_name)
        if existing is not None and existing['payload'] != payload:
            raise OperationError(422, 'operation_payload_conflict', self.operation_id, 'uncertain')
        expires = existing['expires_at'] if existing else expires
        _index(self.container, self.operation_id, self.result_id, expires)
        self.transition('persisting', expires_at=expires,
                        **({'result_policy': result_policy} if result_policy else {}))

    def reject(self, code):
        self.transition('rejected', error_code=code, lease_until=stamp(),
                        rejection_source='hospital_validation')

    def complete(self):
        self.transition('completed')

    def failed_attempts(self):
        record, _ = _read(self.container, self.name)
        return int((record or {}).get('failed_attempts', 0))

    def release_for_retry(self, error_code, *, retry_after_seconds=0):
        """The provider answered with a known transient failure (no result to keep).

        Only failed pages are retried later; successful pages are kept in a
        checkpoint by the caller, so a retry never pays for them again.
        """
        self.transition('retryable', lease_until=stamp(), safe_retry_after_intent=True,
                        failed_attempts=self.failed_attempts() + 1, error_code=error_code,
                        retry_not_before=stamp(now() + timedelta(seconds=retry_after_seconds))
                            if retry_after_seconds else None)

    def failed(self):
        # Storage failure while writing this transition is safe: a stale calling
        # journal becomes uncertain, never eligible for a new provider call.
        record, _ = _read(self.container, self.name)
        if record and record.get('owner') == self.owner and record['state'] == 'preparing':
            self.transition('retryable', lease_until=stamp())
        elif record and record.get('owner') == self.owner and record['state'] == 'calling':
            self.transition('uncertain', lease_until=stamp())


def acquire(container, kind, digest, result_id, read_result, publish_result, legacy_name,
            *, required_result_policy=None):
    operation_id = f'{kind}_{digest}'
    name = f'operations/{operation_id}.json'
    payload_name = f'staged-results/{operation_id}.json'
    for _ in range(8):
        record, etag = _read(container, name)
        if record is not None and (not isinstance(record, dict)
                or record.get('version') != 1 or record.get('operation_id') != operation_id
                or record.get('result_id') != result_id
                or record.get('state') not in {'preparing', 'calling', 'retryable', 'persisting', 'completed', 'uncertain', 'expired', 'rejected'}):
            raise OperationError(422, 'operation_record_invalid', operation_id, 'uncertain')
        if record and record['state'] == 'rejected':
            code = record.get('error_code')
            if code not in {'hospital_mismatch', 'hospital_unconfirmed'}:
                raise OperationError(422, 'operation_record_invalid', operation_id, 'uncertain')
            source = record.get('rejection_source')
            source = source if isinstance(source, str) and source in {'hospital_validation', 'unverified_stored_result'} else 'legacy_unknown'
            logger.warning('Hospital merge rejection reused operation=%s code=%s source=%s',
                           operation_id, code, source)
            raise OperationError(422, code, operation_id, 'rejected')
        from .retention import effective_expiry
        record_expiry = effective_expiry(container, kind, result_id, (record or {}).get('expires_at'))
        if record_expiry and datetime.fromisoformat(record_expiry) <= now():
            raise OperationError(410, 'analysis_expired', operation_id, 'expired')
        staged = _read(container, payload_name)[0] if required_result_policy else None
        # A completed result must also satisfy any newly required merge policy.
        result = read_result()
        if required_result_policy:
            checkpoint_verified = bool(staged and staged.get('result_policy') == required_result_policy)
            result_verified = bool(record and record.get('result_policy') == required_result_policy) or checkpoint_verified
            if ((result is not None and not result_verified)
                    or (staged is not None and not checkpoint_verified)):
                rejected = dict(record) if record else {
                    'version': 1, 'operation_id': operation_id, 'result_id': result_id,
                    'owner': None, 'created_at': stamp(),
                }
                rejected.update(state='rejected', error_code='hospital_unconfirmed', updated_at=stamp(),
                                rejection_source='unverified_stored_result')
                try:
                    _write(container, name, rejected, etag)
                except (ResourceExistsError, ResourceModifiedError):
                    continue
                logger.warning('Hospital merge blocked unverified stored result operation=%s '
                               'stored_result=%s staged_result=%s',
                               operation_id, result is not None, staged is not None)
                raise OperationError(422, 'hospital_unconfirmed', operation_id, 'rejected')
        if result is not None:
            if record is None:
                completed = {'version': 1, 'operation_id': operation_id, 'result_id': result_id,
                             'state': 'completed', 'owner': None, 'created_at': stamp(), 'updated_at': stamp(),
                             'expires_at': stamp(now() + timedelta(seconds=RESULT_RETENTION_SECONDS))}
                if required_result_policy:
                    completed['result_policy'] = required_result_policy
                try:
                    _write(container, name, completed)
                except ResourceExistsError:
                    continue
                record = completed
            elif (record['state'] != 'completed' or not record.get('expires_at')
                  or (required_result_policy and record.get('result_policy') != required_result_policy)):
                index, _ = _read(container, f'result-index/{kind}/{result_id}.json')
                record.update(state='completed', updated_at=stamp(),
                              expires_at=record.get('expires_at') or (index or {}).get('expires_at')
                              or stamp(now() + timedelta(seconds=RESULT_RETENTION_SECONDS)))
                if required_result_policy:
                    record['result_policy'] = required_result_policy
                try:
                    _write(container, name, record, etag)
                except ResourceModifiedError:
                    continue
            _index(container, operation_id, result_id, record['expires_at'])
            return Claim(container, operation_id, result_id, None, result)
        if not required_result_policy:
            staged, _ = _read(container, payload_name)
        if staged is not None:
            if datetime.fromisoformat(effective_expiry(container, kind, result_id, staged['expires_at'])) <= now():
                raise OperationError(410, 'analysis_expired', operation_id, 'expired')
            if record is None:  # journal loss is not permission to pay again
                record = {'version': 1, 'operation_id': operation_id, 'result_id': result_id,
                          'state': 'persisting', 'owner': None, 'created_at': stamp(), 'updated_at': stamp(),
                          'expires_at': staged['expires_at'],
                          **({'result_policy': staged['result_policy']} if staged.get('result_policy') else {})}
                try:
                    _write(container, name, record)
                except ResourceExistsError:
                    continue
                record, etag = _read(container, name)
            # Re-publishing validated data is a storage operation, not AI replay.
            _index(container, operation_id, result_id, staged['expires_at'])
            try:
                result = publish_result(staged['payload'])
            except AzureError:
                raise OperationError(503, 'result_persistence_pending', operation_id, 'persisting', True) from None
            record.update(state='completed', updated_at=stamp(), expires_at=staged['expires_at'])
            if staged.get('result_policy'):
                record['result_policy'] = staged['result_policy']
            try:
                _write(container, name, record, etag)
            except ResourceModifiedError:
                pass  # publication is create-if-absent, so reconciliation is safe
            return Claim(container, operation_id, result_id, None, result)
        if record:
            state = record['state']
            delay = retry_delay_seconds(record)
            if delay:
                raise OperationError(409, 'analysis_in_progress', operation_id, 'preparing',
                                     retry_after_seconds=delay)
            if state in {'completed', 'persisting', 'expired'}:
                raise OperationError(410, 'analysis_result_missing', operation_id, 'expired')
            if state == 'uncertain':
                raise OperationError(422, 'analysis_outcome_unknown', operation_id, state)
            active = datetime.fromisoformat(record['lease_until']) > now()
            if state in {'preparing', 'calling'} and active:
                raise OperationError(409, 'analysis_in_progress', operation_id, state, True)
            if state == 'calling':
                record.update(state='uncertain', updated_at=stamp())
                try:
                    _write(container, name, record, etag)
                except ResourceModifiedError:
                    continue
                raise OperationError(422, 'analysis_outcome_unknown', operation_id, 'uncertain')
            # Only never-called attempts can be safely taken over.
            owner = str(uuid4())
            record.update(owner=owner, state='preparing', updated_at=stamp(),
                          lease_until=stamp(now() + timedelta(seconds=LEASE_SECONDS)))
            try:
                _write(container, name, record, etag)
                return Claim(container, operation_id, result_id, owner)
            except ResourceModifiedError:
                continue
        legacy, _ = _read(container, legacy_name)
        history, _ = _read(container, f'analysis-history/{operation_id}.json')
        index, _ = _read(container, f'result-index/{kind}/{result_id}.json')
        owner = str(uuid4())
        record = {'version': 1, 'operation_id': operation_id, 'result_id': result_id,
                  'state': 'uncertain' if legacy or history or index else 'preparing', 'owner': owner,
                  'created_at': stamp(), 'updated_at': stamp(),
                  'lease_until': stamp(now() + timedelta(seconds=LEASE_SECONDS))}
        try:
            _write(container, name, record)
        except ResourceExistsError:
            continue
        if legacy or history or index:
            raise OperationError(422, 'legacy_analysis_outcome_unknown', operation_id, 'uncertain')
        return Claim(container, operation_id, result_id, owner)
    raise OperationError(409, 'operation_contended', operation_id, 'preparing', True)


def get_status(operation_id):
    if not _ID.fullmatch(operation_id):
        raise OperationError(404, 'operation_not_found', operation_id, 'unknown')
    if operation_id.startswith('ocr_'):
        from .blob import _uploads_container
        container = _uploads_container()
    else:
        from .plan_repository import _results_container
        container = _results_container()
    record, _ = _read(container, f'operations/{operation_id}.json')
    if record is None:
        history, _ = _read(container, f'analysis-history/{operation_id}.json')
        if history is None:
            raise OperationError(404, 'operation_not_found', operation_id, 'unknown')
        record = history | {'state': 'uncertain', 'updated_at': history['created_at']}
    index, _ = _read(container, f"result-index/{operation_id.split('_', 1)[0]}/{record['result_id']}.json")
    if index and (not record.get('expires_at') or datetime.fromisoformat(index['expires_at']) < datetime.fromisoformat(record['expires_at'])):
        record['expires_at'] = index['expires_at']
    from .retention import effective_expiry
    record['expires_at'] = effective_expiry(container, operation_id.split('_', 1)[0], record['result_id'], record.get('expires_at'))
    # Query is read-only; stale calls are reported terminal without triggering AI.
    state = record['state']
    if record.get('expires_at') and datetime.fromisoformat(record['expires_at']) <= now():
        state = 'expired'
    elif retry_delay_seconds(record):
        # Existing apps poll preparing/calling and do not consume user retries.
        state = 'preparing'
    elif state in {'preparing', 'calling'} and datetime.fromisoformat(record['lease_until']) <= now():
        state = 'retryable' if state == 'preparing' else 'uncertain'
    delay = retry_delay_seconds(record) if state == 'preparing' else 0
    return {key: record.get(key) for key in ('operation_id', 'result_id', 'created_at', 'updated_at', 'expires_at')} | {
        'state': state, 'retryable': state in {'retryable', 'persisting'}, 'requires_reconciliation': state == 'uncertain',
    } | ({'retry_after_seconds': delay, 'retry_not_before': record['retry_not_before']} if delay else {})
