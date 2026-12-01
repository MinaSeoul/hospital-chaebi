"""Hospital rejection causes with synthetic inputs; no Azure access or relaxed checks."""
import copy
import json
import unittest

import httpx2
from openai import APIConnectionError

from server.services.plan_builder import HospitalMergeError
from server.tests import test_hospital_merge as hospital
from server.tests import test_offline_integration as integration
from server.tests.test_plans import plan_from


class HospitalDiagnosticsBuilderTests(unittest.TestCase):
    def rejected(self, second, *, first=None):
        with self.assertRaises(HospitalMergeError) as error:
            plan_from(first or hospital.hospital_pair('가상병원'), second)
        self.assertEqual(error.exception.code, 'hospital_unconfirmed')
        return error.exception.checks[1]

    def test_missing_model_uncertainty_and_generic_name_have_distinct_reasons(self):
        cases = [
            (hospital.hospital_pair(None, 'doc_b'), 'missing'),
            (hospital.hospital_pair('가상병원', 'doc_b', status='needs_review'), 'ambiguous'),
            (hospital.hospital_pair('병원', 'doc_b'), 'invalid_hospital_name'),
            (hospital.hospital_pair('가상병원(', 'doc_b'), 'invalid_hospital_name'),
        ]
        for second, reason in cases:
            with self.subTest(reason=reason):
                self.assertEqual(self.rejected(second)['reason'], reason)

    def test_unverified_text_and_invalid_reference_are_distinguished(self):
        doc, out = hospital.hospital_pair('다른원문병원', 'doc_b')
        out['hospital']['value'] = '가상병원'
        check = self.rejected((doc, out))
        self.assertEqual(check['reason'], 'insufficient_evidence')
        self.assertFalse(check['invalid_evidence_refs'])
        out['hospital']['evidence_ids'] = ['missing-reference']
        check = self.rejected((doc, out))
        self.assertEqual(check['reason'], 'insufficient_evidence')
        self.assertTrue(check['invalid_evidence_refs'])
        self.assertEqual(check['evidence_count'], 0)

    def test_low_confidence_and_page_review_keep_existing_rejection(self):
        doc, out = hospital.hospital_pair('가상병원', 'doc_b')
        from server.services.vision import collect_evidence
        from server.services.plan_builder import validate_hospital_merge
        from server.services.vision import VisionResult
        first_doc, first_out = hospital.hospital_pair('가상병원')
        first = VisionResult(first_doc.document_id, first_out, collect_evidence(first_doc))
        for mode in ['weak_word', 'page_review']:
            evidence = collect_evidence(doc)
            if mode == 'weak_word':
                evidence['E7'].low_confidence_words = ['가상']
            else:
                evidence['E7'].input_needs_review = True
            with self.subTest(mode=mode), self.assertRaises(HospitalMergeError) as error:
                validate_hospital_merge([first, VisionResult(doc.document_id, out, evidence)])
            check = error.exception.checks[1]
            self.assertEqual(check['model_status'], 'extracted')
            self.assertEqual(check['reason'], 'low_confidence' if mode == 'weak_word' else 'insufficient_evidence')
            self.assertEqual(check['input_review'], mode == 'page_review')

    def test_model_free_text_and_hospital_names_never_enter_diagnostics(self):
        private = 'synthetic-private-hospital-text-never-log'
        doc, out = hospital.hospital_pair(private, 'doc_b', status='needs_review')
        out['hospital']['review_reason'] = private
        check = self.rejected((doc, out))
        self.assertEqual(check['reason'], 'ambiguous')
        text = json.dumps(check)
        for forbidden in [private, 'doc_b', 'E7']:
            self.assertNotIn(forbidden, text)

    def test_explicit_different_branches_are_still_rejected(self):
        with self.assertRaises(HospitalMergeError) as error:
            plan_from(hospital.hospital_pair('가상병원(본원)'),
                      hospital.hospital_pair('가상병원(분원)', 'doc_b'))
        self.assertEqual(error.exception.code, 'hospital_mismatch')
        self.assertEqual([check['reason'] for check in error.exception.checks], ['confirmed', 'confirmed'])

    def test_explicit_hospital_label_accepts_same_name_without_service_aliases(self):
        from server.tests.test_plans import document, model_output, field, LINES
        pairs = []
        for identity in ['doc_a', 'doc_b']:
            doc = document(identity, lines=[*LINES[:6], '병원명: 가상병원'])
            out = model_output(hospital=field('가상병원', '가상병원', ['E7']))
            pairs.append((doc, out))
        self.assertEqual(plan_from(*pairs)['document']['hospital'], '가상병원')
        # Explicit input is not permission to invent a hospital the model omitted.
        pairs[1][1]['hospital'] = {'value': None, 'raw_text': None, 'evidence_ids': [],
            'status': 'absent', 'review_reason': None, 'candidates': []}
        with self.assertRaises(HospitalMergeError) as error:
            plan_from(*pairs)
        self.assertEqual(error.exception.code, 'hospital_unconfirmed')

    def test_reported_service_name_and_absent_output_reproduce_unconfirmed(self):
        from server.services.vision import VisionResult, collect_evidence
        from server.services.plan_builder import validate_hospital_merge
        from server.tests.test_plans import document, field, ABSENT
        results = []
        for identity, output in [('doc_a', field('병원채비', '병원채비', ['E1'])),
                                 ('doc_b', copy.deepcopy(ABSENT))]:
            doc = document(identity, lines=['병원채비 · 가상 병원 안내문'])
            results.append(VisionResult(identity, {'hospital': output}, collect_evidence(doc)))
        with self.assertRaises(HospitalMergeError) as error:
            validate_hospital_merge(results)
        self.assertEqual(error.exception.code, 'hospital_unconfirmed')
        self.assertEqual([c['reason'] for c in error.exception.checks], ['confirmed', 'missing'])


class HospitalDiagnosticsApiTests(unittest.TestCase):
    setUp = hospital.HospitalMergeApiTests.setUp
    configure = hospital.HospitalMergeApiTests.configure
    answer = hospital.HospitalMergeApiTests.answer
    post = hospital.HospitalMergeApiTests.post
    assert_rejected = hospital.HospitalMergeApiTests.assert_rejected

    def test_partial_retry_reuses_first_document_then_rejects_ambiguous_second(self):
        self.configure('가상병원', '가상병원', second_status='needs_review')
        first_failure = True
        def answer(**kwargs):
            nonlocal first_failure
            prompt = kwargs['messages'][1]['content'][0]['text']
            if self.ids[1] in prompt and first_failure:
                first_failure = False
                raise APIConnectionError(request=httpx2.Request('POST', 'https://example.invalid/'))
            return self.answer(**kwargs)
        self.completion.side_effect = answer
        initial = self.post()
        self.assertEqual(initial.status_code, 502)
        self.assertTrue(initial.json()['detail']['retryable'])
        self.assertEqual(self.completion.call_count, 2)
        cached = {k: v for k, v in self.results.files.items() if k.startswith('vision-results/')}
        self.assertEqual(len(cached), 1)
        with self.assertLogs('server.routers.plans', level='WARNING') as logs:
            rejected = self.post()
        self.assert_rejected(rejected, 'hospital_unconfirmed')
        self.assertEqual(self.completion.call_count, 3)
        for name, value in cached.items():
            self.assertEqual(self.results.files[name], value)
        self.assertTrue(any('Hospital merge rejected' in line and 'ambiguous' in line for line in logs.output))
        self.assertTrue(any('"position": 2' in line and '"model_status": "needs_review"' in line for line in logs.output))
        self.assertIn('cached_positions=[1]', '\n'.join(logs.output))
        for forbidden in ['가상병원', *self.ids, '합성문서']:
            self.assertNotIn(forbidden, '\n'.join(logs.output))
        before = copy.deepcopy(self.results.files)
        with self.assertLogs('server.services.operations', level='WARNING') as reused:
            again = self.post()
        self.assertEqual(again.json(), rejected.json())
        self.assertEqual(self.completion.call_count, 3)
        self.assertEqual(before, self.results.files)
        self.assertIn('source=hospital_validation', '\n'.join(reused.output))
        # Separate single-document results still use saved interpretations.
        self.assertEqual(self.post([self.ids[0]]).status_code, 200)
        self.assertEqual(self.post([self.ids[1]]).status_code, 200)
        self.assertEqual(self.completion.call_count, 3)

    def test_old_unverified_result_is_identified_without_new_vision(self):
        self.assertEqual(self.post().status_code, 200)
        for name, data in list(self.results.files.items()):
            if name.startswith(('operations/', 'staged-results/')):
                record = json.loads(data)
                record.pop('result_policy', None)
                self.results.files[name] = json.dumps(record).encode()
        with self.assertLogs('server.services.operations', level='WARNING') as logs:
            rejected = self.post()
        self.assertEqual(rejected.status_code, 422)
        self.assertIn('Hospital merge blocked unverified stored result', '\n'.join(logs.output))
        self.assertEqual(self.completion.call_count, 2)
        with self.assertLogs('server.services.operations', level='WARNING') as logs:
            self.assertEqual(self.post().json(), rejected.json())
        self.assertIn('source=unverified_stored_result', '\n'.join(logs.output))
        self.assertEqual(self.completion.call_count, 2)

    def test_legacy_rejection_source_cannot_inject_log_values(self):
        self.configure('가상병원', None)
        rejected = self.post()
        op = rejected.json()['detail']['operation_id']
        name = f'operations/{op}.json'
        record = json.loads(self.results.files[name])
        private = 'synthetic-private-record-content'
        record['rejection_source'] = private
        self.results.files[name] = json.dumps(record).encode()
        with self.assertLogs('server.services.operations', level='WARNING') as logs:
            self.assertEqual(self.post().json(), rejected.json())
        self.assertIn('source=legacy_unknown', '\n'.join(logs.output))
        self.assertNotIn(private, '\n'.join(logs.output))
        self.assertEqual(self.completion.call_count, 2)

class RecoveryFixtureHospitalTests(unittest.TestCase):
    setUp = integration.OfflineIntegrationTests.setUp
    upload = integration.OfflineIntegrationTests.upload
    second_document = integration.OfflineIntegrationTests.second_document
    wait_for_state = integration.OfflineIntegrationTests.wait_for_state

    def test_default_fixture_two_documents_finish_after_background_recovery(self):
        from threading import Event
        from unittest.mock import patch
        first, second = self.upload(), self.second_document()
        answer = self.completion.return_value
        release = Event()
        def slow(*_args, **_kwargs):
            release.wait(5)
            return answer
        self.completion.side_effect = slow
        ids = [first['document_id'], second['document_id']]
        try:
            with patch('server.routers.plans.REQUEST_BUDGET_SECONDS', 0.2):
                timed_out = self.client.post('/api/plans', headers=self.headers, json={'document_ids': ids})
            self.assertEqual(timed_out.status_code, 504)
            self.assertEqual(timed_out.json()['detail']['state'], 'calling')
            release.set()
            self.wait_for_state(timed_out.json()['detail']['operation_id'], 'retryable')
            resumed = self.client.post('/api/plans', headers=self.headers, json={'document_ids': ids})
            self.assertEqual(resumed.status_code, 200, resumed.text)
            self.assertEqual(resumed.json()['document']['hospital'], '가상병원')
            self.assertEqual(self.completion.call_count, 2)
        finally:
            release.set()

    def test_old_missing_hospital_fixture_still_rejects_two_documents(self):
        first, second = self.upload(), self.second_document()
        response = self.completion.return_value.model_copy(deep=True)
        output = json.loads(response.choices[0].message.content)
        output['hospital'] = {'value': None, 'raw_text': None, 'evidence_ids': [],
            'status': 'absent', 'review_reason': None, 'candidates': []}
        response.choices[0].message.content = json.dumps(output)
        self.completion.return_value = response
        with self.assertLogs('server.routers.plans', level='WARNING') as logs:
            rejected = self.client.post('/api/plans', headers=self.headers,
                json={'document_ids': [first['document_id'], second['document_id']]})
        self.assertEqual(rejected.status_code, 422)
        self.assertEqual(rejected.json()['error_code'], 'hospital_unconfirmed')
        self.assertIn('"reason": "missing"', '\n'.join(logs.output))
        self.assertEqual(self.completion.call_count, 2)

