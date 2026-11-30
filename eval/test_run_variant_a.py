"""비교군 A 실행기 시험. 모델 호출은 가짜로 바꿔 Azure에 연결하지 않는다."""
import csv
import io
import json
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evalrun import variant_a  # noqa: E402
from evalrun import cli as cli_module  # noqa: E402
from evalrun.cli_a import main  # noqa: E402

REAL_GIT_STATE = cli_module.git_state

FIXTURES = ROOT / 'eval' / 'fixtures'

RAW = {
    'doc_type': 'exam_appointment',
    'hospital': '가상병원',
    'events': [{
        'kind': 'exam', 'date': '2026-12-03', 'department': None, 'exam_name': '채혈', 'location': '본관 2층',
        'times': [{'kind': 'appointment', 'start': '08:30', 'end': None},
                  {'kind': 'check_in', 'start': None, 'end': None}],
    }],
    'instructions': [{'category': 'fasting', 'text': '검사 8시간 전부터 금식'}],
    'contacts': [{'label': '문의', 'value': '02-000-0000'}],
}


def walk_objects(schema):
    if isinstance(schema, dict):
        if schema.get('type') == 'object':
            yield schema
        for value in schema.values():
            yield from walk_objects(value)
    elif isinstance(schema, list):
        for value in schema:
            yield from walk_objects(value)


class ConversionTests(unittest.TestCase):
    def test_plan_has_values_without_any_review_flag(self):
        plan = variant_a.a_to_plan(RAW, 'DUM_0001')
        event = plan['events'][0]
        self.assertEqual(plan['document']['doc_type'], 'exam_appointment')
        self.assertEqual({k: v['value'] for k, v in event['fields'].items()},
                         {'date': '2026-12-03', 'exam_name': '채혈', 'location': '본관 2층'})
        self.assertEqual(event['times'][0], {'kind': 'appointment', 'start': '08:30', 'end': None})
        self.assertEqual(plan['instructions'], [{'category': 'fasting', 'text': '검사 8시간 전부터 금식'}])
        self.assertNotIn('needs_review', json.dumps(plan))
        self.assertNotIn('status', json.dumps(plan))

    def test_missing_pieces_do_not_break_the_conversion(self):
        plan = variant_a.a_to_plan({}, 'D')
        self.assertEqual((plan['document']['doc_type'], plan['events'], plan['instructions']), ('unknown', [], []))

    def test_schema_is_strict_everywhere(self):
        for obj in walk_objects(variant_a.A_SCHEMA):
            self.assertEqual(sorted(obj['required']), sorted(obj['properties']))
            self.assertFalse(obj['additionalProperties'])


class MessageTests(unittest.TestCase):
    def test_only_the_image_is_sent_without_ocr_or_evidence(self):
        messages = variant_a.build_messages(b'\x89PNG....', 'low')
        parts = messages[1]['content']
        images = [p for p in parts if p['type'] == 'image_url']
        self.assertEqual(len(images), 1)
        self.assertTrue(images[0]['image_url']['url'].startswith('data:image/png;base64,'))
        self.assertEqual(images[0]['image_url']['detail'], 'low')
        sent = json.dumps(messages, ensure_ascii=False)
        for forbidden in ('OCR', '근거 ID', 'E1'):
            self.assertNotIn(forbidden, sent)

    def test_jpeg_is_detected(self):
        url = variant_a.build_messages(b'\xff\xd8\xff')[1]['content'][1]['image_url']['url']
        self.assertTrue(url.startswith('data:image/jpeg;base64,'))


def fake_client(content=None, finish='stop', refusal=None, error=None):
    def create(**kwargs):
        if error:
            raise error
        message = SimpleNamespace(content=content, refusal=refusal)
        return SimpleNamespace(
            choices=[SimpleNamespace(finish_reason=finish, message=message)],
            usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=200))
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


class CallModelTests(unittest.TestCase):
    def test_success_returns_output_and_usage(self):
        output, usage, seconds = variant_a.call_model(fake_client(json.dumps(RAW)), 'model', b'x')
        self.assertEqual(output['doc_type'], 'exam_appointment')
        self.assertEqual(usage, {'prompt_tokens': 1000, 'completion_tokens': 200})
        self.assertGreaterEqual(seconds, 0)

    def test_failures_become_one_error_type_without_request_content(self):
        for client in (fake_client(json.dumps(RAW), finish='length'), fake_client('not json'),
                       fake_client(json.dumps(RAW), refusal='no'), fake_client(error=TimeoutError('secret detail'))):
            with self.assertRaises(variant_a.AFailed) as caught:
                variant_a.call_model(client, 'model', b'x')
            self.assertNotIn('secret detail', str(caught.exception))


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.calls = []
        self.fail_for = set()
        masked = self.root / 'masked' / '병원'
        masked.mkdir(parents=True)
        for index, doc_id in enumerate(('DUM_0001', 'DUM_0002', 'DUM_0003')):
            (masked / f'{doc_id}.png').write_bytes((FIXTURES / 'appointment_sample.png').read_bytes() + bytes([index]))
        with open(self.root / 'id_map.csv', 'w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['문서ID', '가림본경로', '경고'])
            for doc_id in ('DUM_0001', 'DUM_0002', 'DUM_0003'):
                writer.writerow([doc_id, f'병원/{doc_id}.png', ''])
        with open(self.root / 'docs.csv', 'w', encoding='utf-8-sig', newline='') as handle:
            writer = csv.writer(handle)
            writer.writerow(['문서ID', '용도'])
            writer.writerows([['DUM_0001', 'dev'], ['DUM_0002', 'dev'], ['DUM_0003', 'test']])

        patcher = mock.patch('evalrun.cli.git_state', return_value={
            'head': 'a' * 40, 'branch': 'test', 'uncommitted_changes': False, 'included_commits': {}})
        patcher.start()  # 작업 폴더의 실제 git 상태(커밋 전 변경 등)에 시험이 흔들리지 않게 고정한다
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def fake_call(self, image):
        self.calls.append(len(image))
        if len(self.calls) in self.fail_for:
            raise variant_a.AFailed('timeout')
        return RAW, {'prompt_tokens': 3000, 'completion_tokens': 800}, 4.2

    def run_cli(self, *extra, call=True):
        argv = ['--id-map', str(self.root / 'id_map.csv'), '--masked-root', str(self.root / 'masked'),
                '--docs', str(self.root / 'docs.csv'), '--out', str(self.root / 'runs'), *extra]
        with redirect_stdout(io.StringIO()):
            return main(argv, self.fake_call if call else None)

    def test_dry_run_calls_nothing_and_writes_nothing(self):
        self.assertEqual(self.run_cli(call=False), 0)
        self.assertEqual(self.calls, [])
        self.assertFalse((self.root / 'runs').exists())

    def test_execute_without_a_model_is_refused_before_any_call(self):
        self.assertEqual(self.run_cli('--execute'), 2)
        self.assertEqual(self.calls, [])
        self.assertFalse((self.root / 'runs' / 'A').exists())

    def test_execute_writes_plan_raw_and_manifest(self):
        self.assertEqual(self.run_cli('--execute', '--deployment', 'model-x'), 0)
        self.assertEqual(len(self.calls), 2)  # test 용도 문서는 건너뜀
        plan = json.loads((self.root / 'runs' / 'A' / 'DUM_0001.plan.json').read_text(encoding='utf-8'))
        self.assertEqual(plan['events'][0]['fields']['exam_name']['value'], '채혈')
        self.assertTrue((self.root / 'runs' / 'A_raw' / 'DUM_0001.a.json').exists())
        self.assertFalse((self.root / 'runs' / 'A' / 'DUM_0003.plan.json').exists())
        manifest = json.loads(next((self.root / 'runs' / 'manifests').glob('runA-*.json')).read_text(encoding='utf-8'))
        self.assertEqual((manifest['variant'], manifest['deployment'], manifest['succeeded']), ('A', 'model-x', 2))
        self.assertFalse(manifest['ocr_used'])
        self.assertFalse(manifest['server_validation_used'])
        self.assertEqual(len(manifest['prompt_sha256']), 64)
        self.assertEqual(len(manifest['documents'][0]['image_sha256']), 64)

    def test_second_run_and_other_runs_reuse_saved_results(self):
        self.run_cli('--execute', '--deployment', 'model-x')
        self.run_cli('--execute', '--deployment', 'model-x')
        self.assertEqual(len(self.calls), 2)
        self.run_cli('--execute', '--deployment', 'model-y')  # 모델이 다르면 새로 호출
        self.assertEqual(len(self.calls), 4)

    def test_final_test_flag_is_required_for_test_usage(self):
        self.run_cli('--execute', '--deployment', 'm', '--usage', 'test')
        self.assertEqual(self.calls, [])
        self.run_cli('--execute', '--deployment', 'm', '--usage', 'test', '--final-test')
        self.assertEqual(len(self.calls), 1)

    def test_cost_limit_blocks_the_run_before_any_call(self):
        self.assertEqual(self.run_cli('--execute', '--deployment', 'm', '--max-cost-krw', '10'), 2)
        self.assertEqual(self.calls, [])

    def test_one_failure_does_not_stop_the_rest_and_is_not_resent(self):
        self.fail_for = {1}
        self.assertEqual(self.run_cli('--execute', '--deployment', 'm'), 1)
        self.assertEqual(len(self.calls), 2)
        self.assertFalse((self.root / 'runs' / 'A' / 'DUM_0001.plan.json').exists())
        self.assertTrue((self.root / 'runs' / 'A' / 'DUM_0002.plan.json').exists())


    def git(self, **overrides):
        state = {'head': 'a' * 40, 'branch': 'test', 'uncommitted_changes': False, 'included_commits': {}}
        return {**state, **overrides}

    def test_manifest_records_branch_and_whether_required_commits_are_included(self):
        state = self.git(included_commits={'0d83be6': {'resolved': 'b' * 40, 'included': False}})
        with mock.patch('evalrun.cli.git_state', return_value=state):
            self.assertEqual(self.run_cli('--execute', '--deployment', 'm', '--require-commit', '0d83be6'), 0)  # 포함되지 않아도 막지 않는다
        manifest = json.loads(next((self.root / 'runs' / 'manifests').glob('run*-*.json')).read_text(encoding='utf-8'))
        self.assertEqual(manifest['git']['branch'], 'test')
        self.assertEqual(manifest['git']['included_commits']['0d83be6'], {'resolved': 'b' * 40, 'included': False})
        self.assertEqual(manifest['succeeded'], 2)

    def test_head_is_reported_as_included_with_real_git(self):
        head = __import__('subprocess').run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout
        if not head.strip():
            self.skipTest('git 저장소가 아님')
        with mock.patch('evalrun.cli.git_state', REAL_GIT_STATE):
            self.run_cli('--execute', '--deployment', 'm', '--require-commit', 'HEAD')
        manifest = json.loads(next((self.root / 'runs' / 'manifests').glob('run*-*.json')).read_text(encoding='utf-8'))
        self.assertTrue(manifest['git']['included_commits']['HEAD']['included'])
        self.assertEqual(manifest['git']['included_commits']['HEAD']['resolved'], head.strip())

    def test_unknown_required_commit_stops_even_a_dry_run(self):
        state = self.git(included_commits={'zzz': {'resolved': None, 'included': False}})
        with mock.patch('evalrun.cli.git_state', return_value=state):
            self.assertEqual(self.run_cli('--require-commit', 'zzz', call=False), 2)
        self.assertFalse((self.root / 'runs').exists())

    def test_final_test_refuses_uncommitted_changes_only_when_executing(self):
        dirty, clean = self.git(uncommitted_changes=True), self.git()
        with mock.patch('evalrun.cli.git_state', return_value=dirty):
            self.assertEqual(self.run_cli('--execute', '--deployment', 'm', '--usage', 'test', '--final-test'), 2)
            self.assertEqual(len(self.calls), 0)                                   # 호출하기 전에 거절
            self.assertEqual(self.run_cli('--usage', 'test', '--final-test', call=False), 0)  # 점검만은 허용
        with mock.patch('evalrun.cli.git_state', return_value=clean):
            self.assertEqual(self.run_cli('--execute', '--deployment', 'm', '--usage', 'test', '--final-test'), 0)
            self.assertEqual(len(self.calls), 1)
        with mock.patch('evalrun.cli.git_state', return_value=dirty):
            self.assertEqual(self.run_cli('--execute', '--deployment', 'm'), 0)                      # DEV 실행은 막지 않는다


if __name__ == '__main__':
    unittest.main()
