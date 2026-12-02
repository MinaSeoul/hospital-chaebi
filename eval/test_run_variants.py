"""A/B/C 실행기 시험. Azure 호출 없이, 서버의 실제 검증 코드(build_plan)와 가짜 OCR·Vision 응답으로 돌린다."""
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from evalrun import cli as cli_module  # noqa: E402
from evalrun.cli import main  # noqa: E402

REAL_GIT_STATE = cli_module.git_state
from evalrun.convert import raw_to_plan  # noqa: E402
from evalrun.stages import Services, build_document, load_vision, make_outputs, run_vision  # noqa: E402
from server.services import vision  # noqa: E402
from server.services.layout_ocr import prepare_layout_input  # noqa: E402
from server.services.plan_builder import build_plan  # noqa: E402

FIXTURES = ROOT / 'eval' / 'fixtures'
LAYOUT = json.loads((FIXTURES / 'appointment_sample.layout.json').read_text(encoding='utf-8'))


def _field(value, raw, ids, status='extracted'):
    return {'value': value, 'raw_text': raw, 'evidence_ids': ids, 'status': status,
            'review_reason': None, 'candidates': []}


def fake_model_output(document) -> dict:
    """원문 줄에서 근거 ID를 찾아, 일부러 틀린 도착 시각(09:10)을 섞은 출력을 만든다."""
    items = vision.collect_evidence(document)
    by_text = {item.text: key for key, item in items.items()}
    find = lambda part: next(key for text, key in by_text.items() if part in text)  # noqa: E731
    date_id, time_id, arrive_id, dept_id = find('진료일'), find('진료 시각'), find('도착 시각'), find('진료과')
    return {
        'doc_type': 'clinic_appointment',
        'hospital': {'value': None, 'raw_text': None, 'evidence_ids': [], 'status': 'absent',
                     'review_reason': None, 'candidates': []},
        'events': [{
            'event_id': 'e1', 'kind': 'clinic', 'basis': 'reservation', 'basis_evidence_ids': [],
            'fields': {
                'date': _field('2026-11-25', '2026년 11월 25일', [date_id]),
                'department': _field('내과', '내과', [dept_id]),
                'exam_name': _field(None, None, [], 'absent'),
                'location': _field(None, None, [], 'absent'),
            },
            'times': [
                {'kind': 'appointment', 'start': '09:30', 'end': None, 'raw_text': '오전 9시 30분',
                 'evidence_ids': [time_id], 'status': 'extracted', 'review_reason': None, 'candidates': []},
                {'kind': 'arrive_by', 'start': '09:10', 'end': None, 'raw_text': '오전 9시',
                 'evidence_ids': [arrive_id], 'status': 'extracted', 'review_reason': None, 'candidates': []},
            ],
        }],
        'instructions': [], 'contacts': [],
    }


class Counters:
    def __init__(self):
        self.layout = 0
        self.vision = 0
        self.fail_for: set[str] = set()


def make_services(counters: Counters) -> Services:
    def analyze_layout(data: bytes) -> dict:
        counters.layout += 1
        return LAYOUT

    def interpret(document):
        counters.vision += 1
        if document.document_id in counters.fail_for:
            raise vision.VisionFailed('timeout', retryable=True)
        return vision.VisionResult(
            document_id=document.document_id, output=fake_model_output(document),
            evidence=vision.collect_evidence(document),
            usage={'prompt_tokens': 1000, 'completion_tokens': 200, 'total_tokens': 1200}, elapsed_seconds=1.5)

    return Services(
        analyze_layout=analyze_layout, interpret=interpret, build_plan=build_plan,
        collect_evidence=vision.collect_evidence, render_evidence=vision.render_evidence,
        prepare_layout_input=prepare_layout_input, ocr_requires_page_review=vision.ocr_requires_page_review,
        document_input=vision.DocumentInput, page_input=vision.PageInput,
        identity={'deployment': 'test-deployment', 'detail': 'auto', 'prompt': 'p', 'schema': 's'})


class RawConversionTests(unittest.TestCase):
    def test_status_becomes_needs_review_without_changing_values(self):
        raw = {
            'doc_type': 'exam_appointment', 'hospital': None,
            'events': [{'event_id': 'e1', 'kind': 'exam',
                        'fields': {'date': _field('2026-12-03', 'x', ['E1'], 'needs_review'),
                                   'exam_name': _field('채혈', '채혈', ['E2']),
                                   'location': _field(None, None, [], 'absent')},
                        'times': [{'kind': 'appointment', 'start': '08:30', 'end': None, 'raw_text': 'x',
                                   'evidence_ids': ['E3'], 'status': 'extracted', 'review_reason': None,
                                   'candidates': []}]}],
            'instructions': [], 'contacts': []}
        plan = raw_to_plan(raw, 'DUM_0001')
        event = plan['events'][0]
        self.assertEqual(plan['document']['doc_type'], 'exam_appointment')
        self.assertTrue(event['fields']['date']['needs_review'])
        self.assertEqual(event['fields']['date']['value'], '2026-12-03')
        self.assertFalse(event['fields']['exam_name']['needs_review'])
        self.assertFalse(event['times'][0]['needs_review'])
        self.assertNotIn('department', event['fields'])
        self.assertFalse(event['fields']['location']['needs_review'])  # 문서에 없는 필드는 확인 필요가 아니다
        self.assertIsNone(event['fields']['location']['value'])


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.counters = Counters()
        masked = self.root / 'masked' / '병원'
        masked.mkdir(parents=True)
        for doc_id in ('DUM_0001', 'DUM_0002', 'DUM_0003'):
            shutil.copy(FIXTURES / 'appointment_sample.png', masked / f'{doc_id}.png')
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

    def run_cli(self, *extra, services=True):
        argv = ['--id-map', str(self.root / 'id_map.csv'), '--masked-root', str(self.root / 'masked'),
                '--docs', str(self.root / 'docs.csv'), '--out', str(self.root / 'runs'), *extra]
        with redirect_stdout(io.StringIO()):
            return main(argv, make_services(self.counters) if services else None)

    def plan(self, variant, doc_id):
        return json.loads((self.root / 'runs' / variant / f'{doc_id}.plan.json').read_text(encoding='utf-8'))

    def test_dry_run_calls_nothing_and_writes_nothing(self):
        code = self.run_cli(services=False)
        self.assertEqual(code, 0)
        self.assertFalse((self.root / 'runs').exists())

    def test_execute_writes_b0_and_b_and_b0_keeps_the_raw_wrong_value(self):
        code = self.run_cli('--execute')
        self.assertEqual(code, 0)
        self.assertEqual((self.counters.layout, self.counters.vision), (2, 2))  # test 용도 문서는 건너뜀
        b0 = {t['kind']: t for t in self.plan('B0', 'DUM_0001')['events'][0]['times']}
        b = {t['kind']: t for t in self.plan('B', 'DUM_0001')['events'][0]['times']}
        self.assertEqual((b0['arrive_by']['start'], b0['arrive_by']['needs_review']), ('09:10', False))
        self.assertTrue(b['arrive_by']['needs_review'])      # 서버 검증이 근거와 다른 값을 걸러냄
        self.assertIsNone(b['arrive_by']['start'])
        self.assertEqual(b['appointment']['start'], '09:30')
        self.assertFalse((self.root / 'runs' / 'C').exists())  # 레이어가 없으면 C를 만들지 않는다
        self.assertFalse((self.root / 'runs' / 'B' / 'DUM_0003.plan.json').exists())

    def test_second_run_reuses_saved_ocr_and_vision(self):
        self.run_cli('--execute')
        self.run_cli('--execute')
        self.assertEqual((self.counters.layout, self.counters.vision), (2, 2))

    def test_cached_reading_confirmation_and_image_pages_reach_validation(self):
        from server.services.visual_reading import VERSION, confirmed
        services = make_services(self.counters)
        prepared = prepare_layout_input(LAYOUT, document_id='DUM_0001', image_ref='masked.png')
        document = build_document(services, 'DUM_0001', (FIXTURES / 'appointment_sample.png').read_bytes(), prepared)
        interpret = services.interpret
        selected = []

        def with_confirmation(doc):
            result = interpret(doc)
            item = next(item for item in result.evidence.values() if item.kind == 'line')
            selected.append(item.short_id)
            item.reading_confirmation = dict(version=VERSION, source_id=item.source_id, page=item.page,
                bbox=item.bbox, text=item.text, transcript=item.text)
            result.reading_check = {'status': 'complete', 'confirmed_lines': 1}
            return result

        services.interpret = with_confirmation
        record = run_vision(services, document, 'synthetic-image-hash', self.root / 'vision')
        record = load_vision(self.root / 'vision', 'DUM_0001', record['key'])
        build = services.build_plan
        results = []
        def capture(**kwargs):
            results.append(kwargs['results'][0])
            return build(**kwargs)
        services.build_plan = capture
        first = make_outputs(services, document, record)
        self.assertTrue(confirmed(results[-1].evidence[selected[0]]))
        self.assertEqual(results[-1].image_pages, [1])
        self.assertEqual(results[-1].reading_check['confirmed_lines'], 1)
        self.assertEqual(make_outputs(services, document, record), first)
        self.assertEqual(self.counters.vision, 1)
        record['reading_confirmations'][selected[0]]['text'] = 'changed source'
        make_outputs(services, document, record)
        self.assertIsNone(results[-1].evidence[selected[0]].reading_confirmation)

    def test_manifest_records_settings_but_no_secrets(self):
        self.run_cli('--execute')
        manifest_file = next((self.root / 'runs' / 'manifests').glob('run-*.json'))
        manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
        self.assertEqual(manifest['succeeded'], 2)
        self.assertEqual(manifest['identity']['deployment'], 'test-deployment')
        self.assertTrue(manifest['prices_are_assumptions'])
        self.assertEqual(len(manifest['documents'][0]['image_sha256']), 64)
        self.assertNotIn('key', json.dumps(manifest['identity']).lower().replace('deployment', ''))

    def test_final_test_flag_is_required_for_test_usage(self):
        self.run_cli('--execute', '--usage', 'test')
        self.assertEqual(self.counters.vision, 0)
        self.run_cli('--execute', '--usage', 'test', '--final-test')
        self.assertEqual(self.counters.vision, 1)

    def test_cost_limit_blocks_the_run_before_any_call(self):
        code = self.run_cli('--execute', '--max-cost-krw', '10')
        self.assertEqual(code, 2)
        self.assertEqual((self.counters.layout, self.counters.vision), (0, 0))

    def test_one_failed_document_does_not_stop_the_others(self):
        self.counters.fail_for = {'DUM_0001'}
        code = self.run_cli('--execute')
        self.assertEqual(code, 1)
        self.assertTrue((self.root / 'runs' / 'B' / 'DUM_0002.plan.json').exists())
        self.assertFalse((self.root / 'runs' / 'B' / 'DUM_0001.plan.json').exists())
        manifest = json.loads(next((self.root / 'runs' / 'manifests').glob('run-*.json')).read_text(encoding='utf-8'))
        failed = [d for d in manifest['documents'] if d['error']]
        self.assertEqual([d['doc_id'] for d in failed], ['DUM_0001'])

    def test_failed_vision_call_is_not_resent_by_the_same_run(self):
        self.counters.fail_for = {'DUM_0001'}
        self.run_cli('--execute', '--ids', 'DUM_0001')
        self.assertEqual(self.counters.vision, 1)

    def test_layer_output_is_written_as_variant_c(self):
        import types
        module = types.ModuleType('fake_layer')

        def apply(plan, context):
            plan['events'][0]['times'][0]['needs_review'] = True
            return plan
        module.apply = apply
        sys.modules['fake_layer'] = module
        try:
            self.run_cli('--execute', '--layer', 'fake_layer:apply', '--ids', 'DUM_0001')
        finally:
            del sys.modules['fake_layer']
        self.assertTrue(self.plan('C', 'DUM_0001')['events'][0]['times'][0]['needs_review'])
        self.assertFalse(self.plan('B', 'DUM_0001')['events'][0]['times'][0]['needs_review'])


    def git(self, **overrides):
        state = {'head': 'a' * 40, 'branch': 'test', 'uncommitted_changes': False, 'included_commits': {}}
        return {**state, **overrides}

    def test_manifest_records_branch_and_whether_required_commits_are_included(self):
        state = self.git(included_commits={'0d83be6': {'resolved': 'b' * 40, 'included': False}})
        with mock.patch('evalrun.cli.git_state', return_value=state):
            self.assertEqual(self.run_cli('--execute', '--require-commit', '0d83be6'), 0)  # 포함되지 않아도 막지 않는다
        manifest = json.loads(next((self.root / 'runs' / 'manifests').glob('run*-*.json')).read_text(encoding='utf-8'))
        self.assertEqual(manifest['git']['branch'], 'test')
        self.assertEqual(manifest['git']['included_commits']['0d83be6'], {'resolved': 'b' * 40, 'included': False})
        self.assertEqual(manifest['succeeded'], 2)

    def test_head_is_reported_as_included_with_real_git(self):
        head = __import__('subprocess').run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True).stdout
        if not head.strip():
            self.skipTest('git 저장소가 아님')
        with mock.patch('evalrun.cli.git_state', REAL_GIT_STATE):
            self.run_cli('--execute', '--require-commit', 'HEAD')
        manifest = json.loads(next((self.root / 'runs' / 'manifests').glob('run*-*.json')).read_text(encoding='utf-8'))
        self.assertTrue(manifest['git']['included_commits']['HEAD']['included'])
        self.assertEqual(manifest['git']['included_commits']['HEAD']['resolved'], head.strip())

    def test_unknown_required_commit_stops_even_a_dry_run(self):
        state = self.git(included_commits={'zzz': {'resolved': None, 'included': False}})
        with mock.patch('evalrun.cli.git_state', return_value=state):
            self.assertEqual(self.run_cli('--require-commit', 'zzz', services=False), 2)
        self.assertFalse((self.root / 'runs').exists())

    def test_final_test_refuses_uncommitted_changes_only_when_executing(self):
        dirty, clean = self.git(uncommitted_changes=True), self.git()
        with mock.patch('evalrun.cli.git_state', return_value=dirty):
            self.assertEqual(self.run_cli('--execute', '--usage', 'test', '--final-test'), 2)
            self.assertEqual(self.counters.vision, 0)                                   # 호출하기 전에 거절
            self.assertEqual(self.run_cli('--usage', 'test', '--final-test', services=False), 0)  # 점검만은 허용
        with mock.patch('evalrun.cli.git_state', return_value=clean):
            self.assertEqual(self.run_cli('--execute', '--usage', 'test', '--final-test'), 0)
            self.assertEqual(self.counters.vision, 1)
        with mock.patch('evalrun.cli.git_state', return_value=dirty):
            self.assertEqual(self.run_cli('--execute'), 0)                      # DEV 실행은 막지 않는다


if __name__ == '__main__':
    unittest.main()
