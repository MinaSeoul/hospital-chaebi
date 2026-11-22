import json
import os
import secrets
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from server.main import create_app
from server.schemas.visit_plan import VisitPlan
from server.services.plan_repository import DEFAULT_EXAMPLE_PATH


class PlanApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.key = secrets.token_urlsafe(24)
        environment = patch.dict(os.environ, {
            'API_KEY': cls.key,
            'CORS_ORIGINS': 'http://localhost:8081',
            'PLAN_EXAMPLE_PATH': str(DEFAULT_EXAMPLE_PATH),
        })
        environment.start()
        cls.addClassCleanup(environment.stop)
        cls.client = cls.enterClassContext(TestClient(create_app(), raise_server_exceptions=False))

    def setUp(self) -> None:
        self.headers = {'X-API-Key': self.key}
        self.original = json.loads(DEFAULT_EXAMPLE_PATH.read_text(encoding='utf-8'))
        self.url = f"/api/plans/{self.original['document_id']}"

    def assert_error(self, response, status: int, code: str) -> None:
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.json()['error_code'], code)
        self.assertIsInstance(response.json()['message'], str)
        self.assertEqual(set(response.json()), {'error_code', 'message', 'detail'})

    def test_health_without_authentication(self) -> None:
        response = self.client.get('/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})

    def test_example_response_matches_original_and_contract(self) -> None:
        response = self.client.get(self.url, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), self.original)
        plan = VisitPlan.model_validate_json(response.content)
        self.assertEqual(plan.document_id, self.original['document_id'])
        self.assertNotIn('department', response.json()['events'][1]['fields'])
        self.assertIsNone(response.json()['events'][0]['times'][0]['end'])

    def test_wrong_api_key(self) -> None:
        self.assert_error(self.client.get(self.url, headers={'X-API-Key': 'wrong'}), 401, 'unauthorized')

    def test_missing_api_key(self) -> None:
        self.assert_error(self.client.get(self.url), 401, 'unauthorized')

    def test_unknown_plan(self) -> None:
        self.assert_error(self.client.get('/api/plans/unknown', headers=self.headers), 404, 'not_found')

    def test_missing_server_key_fails_closed_but_health_works(self) -> None:
        with patch.dict(os.environ, {'API_KEY': ''}):
            with TestClient(create_app()) as client:
                self.assertEqual(client.get('/health').status_code, 200)
                self.assert_error(client.get(self.url, headers=self.headers), 500, 'internal_error')

    def test_missing_example_returns_500(self) -> None:
        with patch.dict(os.environ, {'PLAN_EXAMPLE_PATH': str(DEFAULT_EXAMPLE_PATH.parent / 'missing.json')}):
            self.assert_error(self.client.get(self.url, headers=self.headers), 500, 'internal_error')

    def test_invalid_stored_document_returns_500(self) -> None:
        invalid = dict(self.original)
        invalid.pop('events')
        with patch('server.services.plan_repository.Path.read_bytes', return_value=json.dumps(invalid).encode()):
            self.assert_error(self.client.get(self.url, headers=self.headers), 500, 'internal_error')

    def test_unexpected_error_is_sanitized(self) -> None:
        with patch('server.routers.plans.get_plan', side_effect=RuntimeError('private-value')):
            response = self.client.get(self.url, headers=self.headers)
        self.assert_error(response, 500, 'internal_error')
        self.assertNotIn('private-value', response.text)

    def test_cors_preflight_does_not_require_key(self) -> None:
        response = self.client.options(self.url, headers={
            'Origin': 'http://localhost:8081',
            'Access-Control-Request-Method': 'GET',
            'Access-Control-Request-Headers': 'X-API-Key',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['access-control-allow-origin'], 'http://localhost:8081')

    def test_cors_rejects_unlisted_origin(self) -> None:
        response = self.client.options(self.url, headers={
            'Origin': 'https://unlisted.example',
            'Access-Control-Request-Method': 'GET',
        })
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('access-control-allow-origin', response.headers)

    def test_required_nullable_field_cannot_be_omitted(self) -> None:
        invalid = dict(self.original)
        invalid['document'] = dict(invalid['document'])
        invalid['document'].pop('hospital')
        with self.assertRaises(ValidationError):
            VisitPlan.model_validate_json(json.dumps(invalid))

    def test_optional_field_cannot_be_explicit_null(self) -> None:
        self.original['events'][1]['fields']['department'] = None
        with self.assertRaises(ValidationError):
            VisitPlan.model_validate_json(json.dumps(self.original))


if __name__ == '__main__':
    unittest.main()
