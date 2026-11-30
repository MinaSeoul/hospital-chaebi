"""429 cooldown is durable; polling and premature POSTs never call AI again."""
import json
from datetime import timedelta
from email.utils import formatdate
from unittest import TestCase
from unittest.mock import patch

import httpx2
from openai import RateLimitError

from server.services.vision import rate_limit_delay
from server.services.operations import now
from server.tests import test_offline_integration as integration


class RetryDelayParsingTests(TestCase):
    def test_provider_seconds_milliseconds_and_http_date(self):
        self.assertEqual(rate_limit_delay({'retry-after': '12.1'}), 13)
        self.assertEqual(rate_limit_delay({'retry-after-ms': '1500'}), 2)
        self.assertEqual(rate_limit_delay({'x-ms-retry-after-ms': '2500'}), 3)
        with patch('server.services.vision.time.time', return_value=1000):
            self.assertEqual(rate_limit_delay({'retry-after': formatdate(1030, usegmt=True)}), 30)

    def test_missing_malformed_non_finite_and_negative_values_use_safe_default(self):
        for value in [None, {}, {'retry-after': 'not-a-delay'}, {'retry-after': 'nan'},
                      {'retry-after': 'inf'}, {'retry-after': '-1'}]:
            self.assertEqual(rate_limit_delay(value), 60, value)
        self.assertEqual(rate_limit_delay({'retry-after': '0'}), 1)
        self.assertEqual(rate_limit_delay({'retry-after': '9999999999'}), 86400)


class VisionRetryDelayTests(TestCase):
    setUp = integration.OfflineIntegrationTests.setUp
    upload = integration.OfflineIntegrationTests.upload
    plan = integration.OfflineIntegrationTests.plan
    second_document = integration.OfflineIntegrationTests.second_document
    connection_error = integration.OfflineIntegrationTests.connection_error

    def limited(self, headers=None):
        return RateLimitError('synthetic rate limit', response=httpx2.Response(429,
            headers=headers or {}, request=httpx2.Request('POST', 'https://example.invalid/')), body=None)

    def record(self, operation_id):
        return json.loads(self.results.files[f'operations/{operation_id}.json'])

    def test_rate_limit_wait_blocks_post_and_poll_without_spending_attempts(self):
        document = self.upload()
        answer = self.completion.return_value
        self.completion.side_effect = self.limited({'retry-after': '60'})
        start = now()
        with patch('server.services.operations.now', return_value=start):
            first = self.plan(document['document_id'])
            self.assertEqual(first.status_code, 503)
            detail = first.json()['detail']
            operation = detail['operation_id']
            self.assertEqual((detail['state'], detail['retryable']), ('preparing', False))
            self.assertEqual(detail['failed_documents'][0]['code'], 'vision_unavailable')
            self.assertEqual(first.headers['retry-after'], '60')
            before = dict(self.results.files)
            for _ in range(4):
                again = self.plan(document['document_id'])
                self.assertEqual(again.status_code, 409)
                self.assertEqual(again.json()['error_code'], 'analysis_in_progress')
                self.assertFalse(again.json()['detail']['retryable'])
                self.assertEqual(again.headers['retry-after'], '60')
                status = self.client.get(f'/api/operations/{operation}', headers=self.headers).json()
                self.assertEqual(status['state'], 'preparing')
                self.assertFalse(status['retryable'])
                self.assertEqual(status['retry_after_seconds'], 60)
            self.assertEqual(self.results.files, before)
            self.assertEqual(self.record(operation)['failed_attempts'], 1)
            self.assertEqual(self.completion.call_count, 1)
        # A fresh app/worker sees the same deadline from Blob, not process memory.
        with patch('server.services.operations.now', return_value=start + timedelta(seconds=59.1)):
            self.assertEqual(self.plan(document['document_id']).headers['retry-after'], '1')
        with patch('server.services.operations.now', return_value=start + timedelta(seconds=60)):
            status = self.client.get(f'/api/operations/{operation}', headers=self.headers).json()
            self.assertEqual((status['state'], status['retryable']), ('retryable', True))
            self.assertNotIn('retry_after_seconds', status)
            self.completion.side_effect = None
            self.completion.return_value = answer
            self.assertEqual(self.plan(document['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 2)

    def test_partial_success_is_reused_after_rate_limit_wait(self):
        first, second = self.upload(), self.second_document()
        answer = self.completion.return_value
        from threading import Lock
        lock, calls = Lock(), []
        def respond(*_args, **_kwargs):
            with lock:
                calls.append(1)
                if len(calls) == 2:
                    raise self.limited({'retry-after-ms': '2000'})
            return answer
        self.completion.side_effect = respond
        ids = [first['document_id'], second['document_id']]
        start = now()
        with patch('server.services.plan_builder.validate_hospital_merge'), \
                patch('server.services.operations.now', return_value=start):
            first_response = self.client.post('/api/plans', headers=self.headers, json={'document_ids': ids})
            self.assertEqual(first_response.status_code, 503)
            self.assertEqual(first_response.json()['detail']['retry_after_seconds'], 2)
            self.assertEqual(self.client.post('/api/plans', headers=self.headers,
                json={'document_ids': ids}).status_code, 409)
        self.assertEqual(len(calls), 2)
        with patch('server.services.plan_builder.validate_hospital_merge'), \
                patch('server.services.operations.now', return_value=start + timedelta(seconds=2)):
            resumed = self.client.post('/api/plans', headers=self.headers, json={'document_ids': ids})
            self.assertEqual(resumed.status_code, 200, resumed.text)
        self.assertEqual(len(calls), 3)

    def test_rate_limit_without_hint_waits_sixty_seconds(self):
        document = self.upload()
        self.completion.side_effect = self.limited()
        response = self.plan(document['document_id'])
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers['retry-after'], '60')

    def test_non_rate_limit_failure_keeps_existing_immediate_retry(self):
        document = self.upload()
        self.completion.side_effect = self.connection_error()
        response = self.plan(document['document_id'])
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()['detail']['state'], 'retryable')
        self.assertNotIn('retry-after', response.headers)

    def test_real_failed_attempt_limit_remains_three_after_waits(self):
        document = self.upload()
        self.completion.side_effect = self.limited({'retry-after': '10'})
        start = now()
        for attempt in range(3):
            with patch('server.services.operations.now', return_value=start + timedelta(seconds=10 * attempt)):
                response = self.plan(document['document_id'])
            expected = 'preparing' if attempt < 2 else 'uncertain'
            self.assertEqual(response.json()['detail']['state'], expected)
        self.assertFalse(response.json()['detail']['retryable'])
        self.assertEqual(self.completion.call_count, 3)

    def test_completed_checkpoint_is_republished_without_wait_or_vision(self):
        from azure.core.exceptions import ServiceRequestError
        document = self.upload()
        with patch('server.routers.plans.save_plan', side_effect=ServiceRequestError('synthetic outage')):
            failed = self.plan(document['document_id'])
        operation = failed.json()['detail']['operation_id']
        record = self.record(operation)
        record['state'] = 'retryable'
        record['retry_not_before'] = (now() + timedelta(hours=1)).isoformat()
        self.results.files[f'operations/{operation}.json'] = json.dumps(record).encode()
        self.assertEqual(self.plan(document['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)
