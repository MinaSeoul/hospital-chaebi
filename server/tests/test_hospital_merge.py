"""Same-hospital MVP policy, synthetic responses and in-memory Blob only."""
import json
import unittest
from unittest.mock import patch

from azure.core.exceptions import ServiceRequestError

from server.services.plan_builder import HospitalMergeError, HOSPITAL_MERGE_POLICY
from server.tests.test_plans import ABSENT, LINES, document, field, model_output, plan_from
from server.tests import test_offline_integration as integration


def hospital_pair(name, document_id='doc_a', *, status='extracted'):
    doc = document(document_id, lines=[*LINES[:6], name or ''])
    out = model_output(hospital=field(name, name, ['E7'], status=status,
                                      reason='ambiguous' if status == 'needs_review' else None) if name else ABSENT)
    return doc, out


class HospitalMergeBuilderTests(unittest.TestCase):
    def test_explicit_same_hospital_formatting_is_allowed(self):
        for left, right in [('가상 병원', '가상병원'), ('가상(병원)', '가상병원'),
                            ('가상병원（강남）', '가상병원(강남)'),
                            ('SAMPLE Hospital', 'sample hospital')]:
            with self.subTest(left=left, right=right):
                plan = plan_from(hospital_pair(left), hospital_pair(right, 'doc_b'))
                self.assertEqual(plan['document']['hospital'], left)
                self.assertEqual(len(plan['events']), 2)

    def test_other_hospitals_branches_and_unproven_aliases_are_blocked(self):
        for left, right in [('가상A병원', '가상B병원'), ('가상병원(강남)', '가상병원(신촌)'),
                            ('가상병원(본원)', '가상병원'), ('가상의원', '가상병원')]:
            with self.subTest(left=left, right=right), self.assertRaises(HospitalMergeError) as error:
                plan_from(hospital_pair(left), hospital_pair(right, 'doc_b'))
            self.assertEqual(error.exception.code, 'hospital_mismatch')

    def test_missing_uncertain_or_generic_hospital_cannot_establish_identity(self):
        for name, status in [(None, 'extracted'), ('가상병원', 'needs_review'),
                             ('병원', 'extracted'), ('가상병원(', 'extracted')]:
            with self.subTest(name=name, status=status), self.assertRaises(HospitalMergeError) as error:
                plan_from(hospital_pair('가상병원'), hospital_pair(name, 'doc_b', status=status))
            self.assertEqual(error.exception.code, 'hospital_unconfirmed')

    def test_hospital_not_in_cited_source_is_not_trusted(self):
        doc, out = hospital_pair('가상B병원', 'doc_b')
        out['hospital']['value'] = '가상A병원'
        with self.assertRaises(HospitalMergeError) as error:
            plan_from(hospital_pair('가상A병원'), (doc, out))
        self.assertEqual(error.exception.code, 'hospital_unconfirmed')

    def test_single_document_missing_or_uncertain_hospital_keeps_old_behavior(self):
        for name, status in [(None, 'extracted'), ('가상병원', 'needs_review')]:
            with self.subTest(name=name):
                plan = plan_from(hospital_pair(name, status=status))
                self.assertIsNone(plan['document']['hospital'])
                self.assertEqual(len(plan['events']), 1)


class HospitalMergeApiTests(unittest.TestCase):
    def setUp(self):
        integration.OfflineIntegrationTests.setUp(self)
        self.ids = ['12111111-1111-4111-8111-111111111111', '23222222-2222-4222-8222-222222222222']
        self.documents, self.outputs = {}, {}
        self.enterContext(patch('server.routers.plans.load_document_input', side_effect=lambda i: self.documents[i]))
        self.base_response = self.completion.return_value
        self.completion.side_effect = self.answer
        # Existing OCR and original data must not be changed by a plan rejection.
        for identity in self.ids:
            self.uploads.files[identity+'/ocr.json'] = b'{"synthetic_ocr_preserved": true}'
            self.uploads.files[identity+'/p01.jpg'] = b'synthetic-original'
        self.originals = dict(self.uploads.files)
        self.configure('가상A병원', '가상A병원')

    def configure(self, first, second, *, second_status='extracted'):
        for identity, name, status in zip(self.ids, (first, second), ('extracted', second_status)):
            doc, out = hospital_pair(name, identity, status=status)
            doc.pages[0].ocr_input['evidence'].append({
                'id': identity+':test-id', 'kind': 'line', 'page': 1,
                'text': '합성문서 '+identity, 'bbox': None, 'style_hints': [],
            })
            self.documents[identity], self.outputs[identity] = doc, out

    def answer(self, **kwargs):
        prompt = kwargs['messages'][1]['content'][0]['text']
        identity = next(i for i in self.ids if i in prompt)
        response = self.base_response.model_copy(deep=True)
        response.choices[0].message.content = json.dumps(self.outputs[identity])
        return response

    def post(self, ids=None):
        return self.client.post('/api/plans', headers=self.headers, json={'document_ids': ids or self.ids})

    def assert_rejected(self, response, code):
        self.assertEqual(response.status_code, 422)
        self.assertEqual(set(response.json()), {'error_code', 'message', 'detail'})
        self.assertEqual(response.json()['error_code'], code)
        self.assertEqual(response.json()['detail']['state'], 'rejected')
        self.assertFalse(response.json()['detail']['retryable'])
        self.assertEqual(self.uploads.files, self.originals)
        self.assertFalse(any(n.startswith(('plans/', 'staged-results/')) for n in self.results.files))

    def test_same_hospital_reuse_and_checkpoint_recovery_do_not_call_vision_again(self):
        first = self.post()
        self.assertEqual(first.status_code, 200)
        self.assertEqual(self.post().json(), first.json())
        self.assertEqual(self.completion.call_count, 2)
        for name in list(self.results.files):
            if name.startswith(('operations/', 'plans/')):
                del self.results.files[name]
        self.assertEqual(self.post().json(), first.json())
        self.assertEqual(self.completion.call_count, 2)
        operation = next(json.loads(data) for name, data in self.results.files.items() if name.startswith('operations/'))
        self.assertEqual(operation['result_policy'], HOSPITAL_MERGE_POLICY)

    def test_different_hospitals_rejection_is_durable_and_replay_free(self):
        self.configure('가상A병원', '가상B병원')
        first = self.post()
        self.assert_rejected(first, 'hospital_mismatch')
        self.assertEqual(self.post().json(), first.json())
        self.assertEqual(self.completion.call_count, 2)
        status = self.client.get('/api/operations/'+first.json()['detail']['operation_id'], headers=self.headers)
        self.assertEqual(status.json()['state'], 'rejected')
        self.assertFalse(status.json()['retryable'])

    def test_missing_hospital_rejection_is_replay_free(self):
        self.configure('가상A병원', None)
        self.assert_rejected(self.post(), 'hospital_unconfirmed')
        self.assert_rejected(self.post(), 'hospital_unconfirmed')
        self.assertEqual(self.completion.call_count, 2)

    def test_uncertain_hospital_rejection_is_replay_free(self):
        self.configure('가상A병원', '가상A병원', second_status='needs_review')
        self.assert_rejected(self.post(), 'hospital_unconfirmed')
        self.assert_rejected(self.post(), 'hospital_unconfirmed')
        self.assertEqual(self.completion.call_count, 2)

    def test_rejection_write_failure_fails_closed_without_another_paid_call(self):
        self.configure('가상A병원', '가상B병원')
        with patch('server.services.operations.Claim.reject', side_effect=ServiceRequestError('synthetic outage')):
            self.assertEqual(self.post().status_code, 503)
        self.assertEqual(self.post().status_code, 422)
        self.assertEqual(self.completion.call_count, 2)

    def test_old_unverified_completed_merge_is_not_reused_or_reanalyzed(self):
        self.assertEqual(self.post().status_code, 200)
        for name, data in list(self.results.files.items()):
            if name.startswith(('operations/', 'staged-results/')):
                value = json.loads(data)
                value.pop('result_policy', None)
                self.results.files[name] = json.dumps(value).encode()
        response = self.post()
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()['error_code'], 'hospital_unconfirmed')
        self.assertEqual(self.post().status_code, 422)
        self.assertEqual(self.completion.call_count, 2)

    def test_old_unverified_checkpoint_is_not_published_or_reanalyzed(self):
        self.assertEqual(self.post().status_code, 200)
        for name, data in list(self.results.files.items()):
            if name.startswith('plans/'):
                del self.results.files[name]
            elif name.startswith(('operations/', 'staged-results/')):
                value = json.loads(data)
                value.pop('result_policy', None)
                self.results.files[name] = json.dumps(value).encode()
        self.assertEqual(self.post().status_code, 422)
        self.assertFalse(any(n.startswith('plans/') for n in self.results.files))
        self.assertEqual(self.completion.call_count, 2)

    def test_explicit_separate_single_document_requests_remain_available(self):
        self.configure('가상A병원', '가상B병원')
        self.assert_rejected(self.post(), 'hospital_mismatch')
        for identity in self.ids:
            response = self.post([identity])
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['document']['hospital'], self.outputs[identity]['hospital']['value'])
        # Separate requests are explicitly new analyses; never scheduled by error handling.
        self.assertEqual(self.completion.call_count, 4)
