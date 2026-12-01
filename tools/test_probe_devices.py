import contextlib
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from tools import probe_recovery as probe
from tools.probe_device_access import check_access


class ProbeTests(unittest.TestCase):
    def setUp(self):
        probe.LOG.clear()
        self.saved = probe.SAVE.copy()

    def tearDown(self):
        probe.SAVE.clear()
        probe.SAVE.update(self.saved)

    def test_identity_survives_restart_and_separates_devices(self):
        with tempfile.TemporaryDirectory() as folder:
            a = Path(folder) / 'a.json'
            b = Path(folder) / 'b.json'
            first = probe.device_identity(a)
            self.assertEqual(first, probe.device_identity(a))
            self.assertNotEqual(first['token'], probe.device_identity(b)['token'])

    def test_corrupt_identity_does_not_rotate_or_expose_content(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'a.json'
            path.write_text('secret-corrupted-content', encoding='utf-8')
            with self.assertRaises(ValueError) as error:
                probe.device_identity(path)
            self.assertNotIn('secret-corrupted-content', str(error.exception))
            self.assertEqual(path.read_text(), 'secret-corrupted-content')

    def test_same_token_is_sent_on_followup_and_binary_is_not_logged(self):
        token = 'a' * 64
        api = probe.Api('https://example.invalid', 'test-key', token)
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.status = 200
        response.read.return_value = b'\xff\xd8private-image-bytes'
        api.opener.open = Mock(return_value=response)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            api.call('GET', '/api/documents/test/pages/1/image')
            api.operation('ocr_' + 'b' * 64)
        for call in api.opener.open.call_args_list:
            headers = {k.lower(): v for k, v in call.args[0].header_items()}
            self.assertEqual(headers['x-device-token'], token)
        self.assertNotIn(token, output.getvalue())
        self.assertNotIn('test-key', output.getvalue())
        self.assertNotIn('private-image-bytes', output.getvalue())

    def test_network_exception_does_not_echo_secret(self):
        token = 'a' * 64
        api = probe.Api('https://example.invalid', 'test-key', token)
        api.opener.open = Mock(side_effect=probe.urllib.error.URLError(token))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = api.operation('ocr_' + 'b' * 64)
        self.assertEqual(result[0], 0)
        self.assertNotIn(token, output.getvalue())

    def test_credentials_not_forwarded_to_redirect_or_unsafe_url(self):
        self.assertIsNone(probe.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://other.invalid'))
        for url in ('http://remote.invalid', 'https://user:secret@example.invalid',
                    'https://example.invalid?token=secret', 'https://example.invalid/api'):
            with self.assertRaises(ValueError):
                probe.Api(url, 'key')

    def test_resume_refuses_different_device_or_server_before_post(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'run.json'
            args = SimpleNamespace(source=path, log_dir=Path(folder))
            for scope, base in (('other', 'https://example.invalid'), ('same', 'https://other.invalid')):
                path.write_text(json.dumps({'device_scope': scope, 'base_url': base}), encoding='utf-8')
                probe.SAVE['device_scope'] = 'same'
                api = Mock(base='https://example.invalid')
                with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
                    probe.cmd_resume(api, args)
                api.plan.assert_not_called()

    def test_read_only_matrix_includes_optional_and_required_token_policy(self):
        owner, foreign, legacy = Mock(), Mock(), Mock()
        owner.call.return_value = (200, {'jpeg': True}, 0)
        foreign.call.return_value = (404, {}, 0)
        legacy.call.return_value = (404, {}, 0)
        resources = [('image', '/api/documents/test/pages/1/image', 200)]
        self.assertTrue(all(r['passed'] for r in check_access(owner, foreign, legacy, resources)))
        legacy.call.return_value = (401, {}, 0)
        self.assertTrue(all(r['passed'] for r in check_access(owner, foreign, legacy, resources, required=True)))
        for client in (owner, foreign, legacy):
            self.assertTrue(all(c.args[0] == 'GET' for c in client.call.call_args_list))

    def test_foreign_success_and_network_failure_fail_matrix(self):
        owner, foreign, legacy = Mock(), Mock(), Mock()
        owner.call.return_value = (0, {}, 0)
        foreign.call.return_value = (200, {}, 0)
        legacy.call.return_value = (404, {}, 0)
        rows = check_access(owner, foreign, legacy, [('document', '/api/documents/test', 200)])
        self.assertFalse(rows[0]['passed'])
        self.assertFalse(rows[1]['passed'])

    def test_expired_image_is_hidden_from_other_device(self):
        owner, foreign, legacy = Mock(), Mock(), Mock()
        owner.call.return_value = (410, {}, 0)
        foreign.call.return_value = (404, {}, 0)
        legacy.call.return_value = (404, {}, 0)
        rows = check_access(owner, foreign, legacy, [('expired-image', '/api/documents/test/pages/1/image', 410)])
        self.assertTrue(all(r['passed'] for r in rows))


if __name__ == '__main__':
    unittest.main()

