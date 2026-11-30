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
from evalscore.evaluate import FieldCase
from evalscore.exclusions import Exclusion, ExclusionError, load_exclusions
from test_score_cli import DOCS, EVENTS, plan_b, plan_c


def case(doc='D1', event='1', field='appt'):
    return FieldCase('B', doc, event, 'a1', field, '집중', 'value', '09:30', 'confirmed', '10:30',
                     'wrong_confirmed')


class ExclusionLoadTests(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'ex.csv'
            path.write_text(text, encoding='utf-8-sig')
            return load_exclusions(path)

    def test_korean_and_internal_field_names_are_accepted(self):
        items = self.load('문서ID,일정ID,필드,사유\nD1,1,예약 시각,오전·오후 추정\nD2,,name,일정명 기준 미정\nD3,,,문서 전체\n')
        self.assertEqual([(i.doc_id, i.event_id, i.field) for i in items],
                         [('D1', '1', 'appt'), ('D2', '', 'name'), ('D3', '', '')])
        self.assertEqual(self.load('문서ID,일정ID,필드,사유\nD1,1,예약 끝 시각,범위 기준 미정\n')[0].field, 'appt_end')

    def test_reason_is_required(self):
        with self.assertRaises(ExclusionError) as caught:
            self.load('문서ID,일정ID,필드,사유\nD1,1,날짜,\n')
        self.assertIn('사유', str(caught.exception))

    def test_unknown_field_is_rejected(self):
        with self.assertRaises(ExclusionError) as caught:
            self.load('문서ID,일정ID,필드,사유\nD1,1,시간대,x\n')
        self.assertIn('시간대', str(caught.exception))

    def test_matching_scope(self):
        everything = Exclusion('D1', '', '', 'x')
        one_field = Exclusion('D1', '1', 'appt', 'x')
        self.assertTrue(everything.matches(case(field='date')))
        self.assertTrue(one_field.matches(case()))
        self.assertFalse(one_field.matches(case(event='2')))
        self.assertFalse(one_field.matches(case(field='date')))
        self.assertFalse(one_field.matches(case(doc='D2')))


class ExclusionCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'events.csv').write_text(EVENTS, encoding='utf-8-sig')
        (self.root / 'docs.csv').write_text(DOCS, encoding='utf-8-sig')
        for variant, plan in {'B': plan_b(), 'C': plan_c()}.items():
            folder = self.root / 'runs' / variant
            folder.mkdir(parents=True)
            (folder / 'D1.plan.json').write_text(json.dumps(plan), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, exclusions=None):
        argv = ['--events', str(self.root / 'events.csv'), '--docs', str(self.root / 'docs.csv'),
                '--variant', f'B={self.root / "runs" / "B"}', '--variant', f'C={self.root / "runs" / "C"}',
                '--out', str(self.root / 'out'), '--usage', 'dev']
        if exclusions is not None:
            path = self.root / 'exclusions.csv'
            path.write_text(exclusions, encoding='utf-8-sig')
            argv += ['--exclude-cases', str(path)]
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def cases(self):
        with open(self.root / 'out' / 'cases.csv', encoding='utf-8-sig', newline='') as handle:
            return list(csv.DictReader(handle))

    def test_excluded_cell_is_removed_from_every_variant_and_recorded(self):
        _, before = self.run_cli()
        self.assertIn(('B', 'appt'), {(c['variant'], c['field']) for c in self.cases()})
        code, output = self.run_cli('문서ID,일정ID,필드,사유\nD1,1,예약 시각,정답이 시각을 추정한 값\n')
        self.assertEqual(code, 0, output)
        self.assertNotIn('appt', {c['field'] for c in self.cases()})
        with open(self.root / 'out' / 'excluded_cases.csv', encoding='utf-8-sig', newline='') as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(sorted((r['variant'], r['outcome_before']) for r in rows),
                         [('B', 'wrong_confirmed'), ('C', 'held_candidate')])
        self.assertTrue(all(r['reason'] == '정답이 시각을 추정한 값' for r in rows))
        self.assertIn('제외한 칸', output)
        manifest = json.loads((self.root / 'out' / 'run.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['exclude_cases']['entries'], 1)
        self.assertEqual(len(manifest['exclude_cases']['sha256']), 64)

    def test_unused_entry_is_reported(self):
        _, output = self.run_cli('문서ID,일정ID,필드,사유\nD9,,,없는 문서\n')
        self.assertIn('적용되지 않은 제외 항목', output)

    def test_bad_exclusion_file_stops_the_run(self):
        code, output = self.run_cli('문서ID,일정ID,필드,사유\nD1,1,날짜,\n')
        self.assertEqual(code, 2)
        self.assertIn('사유', output)

    def test_without_exclusions_nothing_changes(self):
        self.run_cli()
        self.assertFalse((self.root / 'out' / 'excluded_cases.csv').exists())
        manifest = json.loads((self.root / 'out' / 'run.json').read_text(encoding='utf-8'))
        self.assertIsNone(manifest['exclude_cases'])


if __name__ == '__main__':
    unittest.main()
