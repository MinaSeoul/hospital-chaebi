"""Failure diagnostics use synthetic secrets and replace every external boundary."""
import os
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import Mock, patch

from azure.core.exceptions import AzureError
from fastapi import HTTPException

from server.routers import plans
from server.services.operations import OperationError
from server.services.vision import VisionNotConfigured
from server.tests.storage_fakes import UnitClaim


class PlanDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(plans, 'check_document_access'))
        self.secret = 'synthetic-private-value-never-log'
        self.enterContext(patch.dict(os.environ, {
            name: self.secret for name in (
                'BLOB_CONNECTION_STRING', 'AZURE_OPENAI_ENDPOINT',
                'AZURE_OPENAI_KEY', 'AZURE_OPENAI_DEPLOYMENT',
            )
        }))

    def check_safe(self, captured):
        self.assertNotIn(self.secret, '\n'.join(captured.output))
        self.assertNotIn('synthetic-document-id', '\n'.join(captured.output))
        for record in captured.records:
            self.assertIsNone(record.exc_info)
            self.assertIsNone(record.stack_info)

    def boundaries(self, stack, claim):
        values = {
            'claim_plan_request': claim,
            'load_document_input': SimpleNamespace(pages=[SimpleNamespace(file_id='synthetic-file')]),
            'create_client': Mock(),
            '_interpret_with_budget': SimpleNamespace(usage={}),
            'build_plan': Mock(document_id='synthetic-result'),
            'save_plan': None,
        }
        return {name: stack.enter_context(patch.object(plans, name, return_value=value))
                for name, value in values.items()}

    def test_failure_stages_keep_existing_responses_without_sensitive_logs(self):
        cases = [
            ('claim_plan_request', 'claim_request', HTTPException),
            ('load_document_input', 'load_document_input', HTTPException),
            ('create_client', 'create_vision_client', HTTPException),
            ('_interpret_with_budget', 'interpret_documents', HTTPException),
            ('build_plan', 'build_plan', HTTPException),
            ('stage', 'stage_result', OperationError),
            ('save_plan', 'save_plan', OperationError),
            ('complete', 'complete_claim', OperationError),
        ]
        for boundary, stage, expected in cases:
            with self.subTest(stage=stage), ExitStack() as stack:
                claim = UnitClaim('synthetic-result')
                mocks = self.boundaries(stack, claim)
                if boundary in ('stage', 'complete'):
                    stack.enter_context(patch.object(claim, boundary, side_effect=AzureError(self.secret)))
                else:
                    mocks[boundary].side_effect = AzureError(self.secret)
                with self.assertLogs(plans.logger, level='ERROR') as logs:
                    with self.assertRaises(expected) as raised:
                        plans.create_plan(plans.CreatePlanRequest(document_ids=['synthetic-document-id']))
                self.assertEqual(raised.exception.status_code, 503)
                if expected is HTTPException:
                    self.assertEqual(raised.exception.detail, '분석 서비스 또는 저장소 설정을 확인해 주세요.')
                else:
                    self.assertEqual(raised.exception.code, 'result_persistence_pending')
                self.assertIn('stage=' + stage + ' error=AzureError', logs.output[0])
                self.check_safe(logs)
                self.assertEqual(mocks['claim_plan_request'].call_count, 1)
                self.assertLessEqual(mocks['_interpret_with_budget'].call_count, 1)

    def test_missing_settings_logs_names_only(self):
        with patch.dict(os.environ, {'AZURE_OPENAI_DEPLOYMENT': ''}), \
                patch.object(plans, 'claim_plan_request', side_effect=VisionNotConfigured(self.secret)), \
                patch.object(plans, 'create_client') as client:
            with self.assertLogs(plans.logger, level='ERROR') as logs:
                with self.assertRaises(HTTPException):
                    plans.create_plan(plans.CreatePlanRequest(document_ids=['synthetic-document-id']))
        self.assertIn('missing_settings=AZURE_OPENAI_DEPLOYMENT', logs.output[0])
        self.check_safe(logs)
        client.assert_not_called()

    def test_wrapped_error_logs_cause_type_not_message(self):
        error = AzureError(self.secret)
        error.__cause__ = ValueError(self.secret)
        with self.assertLogs(plans.logger, level='ERROR') as logs:
            plans._log_failure('load_document_input', error)
        self.assertIn('cause=ValueError', logs.output[0])
        self.check_safe(logs)

    def test_recovery_failure_is_also_sanitized(self):
        with ExitStack() as stack:
            claim = UnitClaim('synthetic-result')
            mocks = self.boundaries(stack, claim)
            mocks['create_client'].side_effect = VisionNotConfigured(self.secret)
            stack.enter_context(patch.object(claim, 'failed', side_effect=AzureError(self.secret)))
            with self.assertLogs(plans.logger, level='ERROR') as logs:
                with self.assertRaises(HTTPException) as raised:
                    plans.create_plan(plans.CreatePlanRequest(document_ids=['synthetic-document-id']))
        self.assertEqual(raised.exception.status_code, 503)
        self.assertTrue(any('stage=record_failure' in line for line in logs.output))
        self.check_safe(logs)

    def test_cached_result_still_skips_external_calls_and_error_logging(self):
        cached = Mock()
        with patch.object(plans, 'claim_plan_request', return_value=('result-id', cached)), \
                patch.object(plans, 'load_document_input') as load, \
                patch.object(plans, 'create_client') as client, \
                patch.object(plans.logger, 'error') as error:
            self.assertIs(plans.create_plan(plans.CreatePlanRequest(document_ids=['synthetic-document-id'])), cached)
        load.assert_not_called()
        client.assert_not_called()
        error.assert_not_called()
