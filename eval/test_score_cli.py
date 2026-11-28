import csv
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import score_testkit  # noqa: E402,F401  (경로 설정)
from evalscore.cli import main
from score_testkit import jevent, jfield, jplan, jtime

EVENTS = (
    '문서ID,일정ID,구분,일정명,날짜,예약 시각,접수 시각,도착 시각\n'
    'D1,1,이번 예약,내분비내과,2026-12-03,09:30,09:10,-\n')
DOCS = (
    '문서ID,범위,용도,확인 상태\n'
    'D1,진료예약,dev,확정\n'
    'D2,범위밖,dev,확정\n'
    'D3,검사예약,dev,미확인\n'
    'D4,검사예약,test,확정\n')


def plan_b() -> dict:
    return jplan([jevent(
        fields={'date': jfield('2026-12-03'), 'department': jfield('내분비내과')},
        times=[jtime('appointment', '10:30'), jtime('arrive_by', '08:50')])], 'clinic_appointment')


def plan_c() -> dict:
    return jplan([jevent(
        fields={'date': jfield('2026-12-03'), 'department': jfield('내분비내과')},
        times=[jtime('appointment', None, needs_review=True, candidates=['09:30', '10:30']),
               jtime('check_in', '09:10', needs_review=True)])], 'clinic_appointment')


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'events.csv').write_text(EVENTS, encoding='utf-8-sig')
        (self.root / 'docs.csv').write_text(DOCS, encoding='utf-8-sig')
        for variant, plans in {'B': {'D1': plan_b(), 'D2': jplan([], 'clinic_appointment')},
                               'C': {'D1': plan_c(), 'D2': jplan([], 'out_of_scope')}}.items():
            folder = self.root / 'runs' / variant
            folder.mkdir(parents=True)
            for doc_id, plan in plans.items():
                (folder / f'{doc_id}.plan.json').write_text(json.dumps(plan), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *extra, usage='dev'):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(['--events', str(self.root / 'events.csv'), '--docs', str(self.root / 'docs.csv'),
                         '--variant', f'B={self.root / "runs" / "B"}', '--variant', f'C={self.root / "runs" / "C"}',
                         '--out', str(self.root / 'out'), '--usage', usage, *extra])
        return code, out.getvalue()

    def read_cases(self):
        with open(self.root / 'out' / 'cases.csv', encoding='utf-8-sig', newline='') as handle:
            return list(csv.DictReader(handle))

    def test_end_to_end_outcomes_and_filters(self):
        code, output = self.run_cli()
        self.assertEqual(code, 0, output)
        cases = self.read_cases()
        by = {(c['variant'], c['field']): c['outcome'] for c in cases}
        self.assertEqual(by[('B', 'date')], 'correct_confirmed')
        self.assertEqual(by[('B', 'appt')], 'wrong_confirmed')
        self.assertEqual(by[('B', 'check_in')], 'missed')
        self.assertEqual(by[('B', 'arrive_by')], 'hallucination_confirmed')
        self.assertEqual(by[('C', 'appt')], 'held_candidate')
        self.assertEqual(by[('C', 'check_in')], 'correct_flagged')
        self.assertEqual(by[('C', 'arrive_by')], 'correct_none')
        self.assertEqual({c['doc_id'] for c in cases}, {'D1'})  # D3 미확인, D4 test 용도는 제외

        with open(self.root / 'out' / 'docs.csv', encoding='utf-8-sig', newline='') as handle:
            docs = {(r['variant'], r['doc_id']): r['judgement'] for r in csv.DictReader(handle)}
        self.assertEqual(docs[('B', 'D2')], 'wrong_in_scope')
        self.assertEqual(docs[('C', 'D2')], 'ok')

        with open(self.root / 'out' / 'errors.csv', encoding='utf-8-sig', newline='') as handle:
            errors = [(r['variant'], r['field']) for r in csv.DictReader(handle)]
        self.assertEqual(sorted(errors), [('B', 'appt'), ('B', 'arrive_by')])

        summary = (self.root / 'out' / 'summary.md').read_text(encoding='utf-8')
        self.assertIn('| 지표 | B | C |', summary)
        self.assertIn('틀린 확정 건수', summary)

    def test_run_manifest_records_inputs_for_reproducibility(self):
        self.run_cli()
        manifest = json.loads((self.root / 'out' / 'run.json').read_text(encoding='utf-8'))
        self.assertEqual(len(manifest['events_csv']['sha256']), 64)
        self.assertEqual(manifest['documents'], 2)
        self.assertEqual(manifest['variants']['B']['files'], 2)
        self.assertEqual(len(manifest['variants']['C']['sha256']), 64)
        self.assertIn('확인 상태가 확정이 아님', manifest['excluded'])

    def test_unconfirmed_documents_can_be_included_on_request(self):
        self.run_cli('--include-unconfirmed')
        self.assertEqual({c['doc_id'] for c in self.read_cases()}, {'D1'})  # D3은 일정 정답이 없어 사례가 없다
        manifest = json.loads((self.root / 'out' / 'run.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['documents'], 3)

    def test_bad_truth_cells_stop_the_run_unless_allowed(self):
        (self.root / 'events.csv').write_text(
            EVENTS + 'D5,1,이번 예약,채혈,12월 3일,08:30,,-\n', encoding='utf-8-sig')
        code, output = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn('D5', output)
        self.assertIn('YYYY-MM-DD', output)
        code, _ = self.run_cli('--allow-problems', '--include-unconfirmed')
        self.assertEqual(code, 0)
        self.assertNotIn('D5', {c['doc_id'] for c in self.read_cases()})

    def test_evaluation_sheet_confirm_value_counts_as_confirmed_and_can_be_overridden(self):
        (self.root / 'docs.csv').write_text(
            '문서ID,범위,용도,확인 상태\nD1,진료예약,dev,확인\nD3,검사예약,dev,미확인\n', encoding='utf-8-sig')
        self.run_cli()
        self.assertEqual({c['doc_id'] for c in self.read_cases()}, {'D1'})
        manifest = json.loads((self.root / 'out' / 'run.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['confirmed_statuses'], ['확정', '확인'])
        code, _ = self.run_cli('--confirmed-status', '확정')
        self.assertEqual(code, 2)  # 확정만 허용하면 채점할 문서가 없다

    def test_nothing_to_score_is_an_error(self):
        code, output = self.run_cli(usage='nonexistent')
        self.assertEqual(code, 2)
        self.assertIn('채점할 문서가 없습니다', output)


if __name__ == '__main__':
    unittest.main()
