"""결과표(summary.md)가 코멘트에서 요청한 세 가지를 보여 주는지 본다:
한눈에 보기(틀린 확정 vs 맞는 값을 다시 확인하게 한 건), 정답 검수 구분별 결과, 뺀 칸과 사유."""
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
from evalscore.exclusions import ExclusionError, load_exclusions
from score_testkit import jevent, jfield, jplan, jtime

EVENTS = (
    '문서ID,일정ID,구분,일정명,날짜,예약 시각,접수 시각,도착 시각\n'
    'D1,1,이번 예약,내분비내과,2026-12-03,09:30,-,-\n'
    'D5,1,이번 예약,내분비내과,2026-12-03,09:30,-,-\n')
DOCS = (
    '문서ID,범위,용도,확인 상태\n'
    'D1,진료예약,dev,확인\n'
    'D5,진료예약,dev,미확인\n')
EXCLUDED_REASON = '손글씨라 오전·오후가 없어 정답이 추정값'


def plan(appt: str | None, *, review: bool = False, candidates=None) -> dict:
    return jplan([jevent(
        fields={'date': jfield('2026-12-03'), 'department': jfield('내분비내과')},
        times=[jtime('appointment', appt, needs_review=review, candidates=candidates or [])])], 'clinic_appointment')


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'events.csv').write_text(EVENTS, encoding='utf-8-sig')
        (self.root / 'docs.csv').write_text(DOCS, encoding='utf-8-sig')
        # B0: 두 문서 모두 정답 확정. B: D1은 맞는 값을 확인 필요로 돌리고, D5는 틀린 값을 확정
        runs = {'B0': {'D1': plan('09:30'), 'D5': plan('09:30')},
                'B': {'D1': plan('09:30', review=True), 'D5': plan('10:30')}}
        for variant, plans in runs.items():
            folder = self.root / 'runs' / variant
            folder.mkdir(parents=True)
            for doc_id, value in plans.items():
                (folder / f'{doc_id}.plan.json').write_text(json.dumps(value), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(['--events', str(self.root / 'events.csv'), '--docs', str(self.root / 'docs.csv'),
                         '--variant', f'B0={self.root / "runs" / "B0"}', '--variant', f'B={self.root / "runs" / "B"}',
                         '--out', str(self.root / 'out'), '--include-unconfirmed', *extra])
        self.assertEqual(code, 0, out.getvalue())
        return (self.root / 'out' / 'summary.md').read_text(encoding='utf-8')

    def test_headline_shows_wrong_confirmed_next_to_needless_review(self):
        summary = self.run_cli()
        head = summary.split('## 정답 검수 구분별 결과')[0]
        self.assertIn('## 한눈에 보기', head)
        self.assertIn('| 틀린 확정 건수 (날짜·예약 시각) | 0 | 1 |', head)
        self.assertIn('| 맞는 값을 다시 확인하게 한 건 (날짜·예약 시각: 정답인데 확인 필요로 표시 + 보류) | 0/4 (0.0%)† | 1/4 (25.0%)† |', head)
        self.assertIn('맞는 값을 다시 확인하게 한 건은 B0 0건 → B 1건', head)

    def test_results_are_split_by_confirm_status(self):
        summary = self.run_cli()
        section = summary.split('## 정답 검수 구분별 결과')[1].split('## 집중 필드')[0]
        self.assertIn('### 사람이 확인한 정답 — 시트 값 `확인`, 문서 1건', section)
        self.assertIn('### 사람 확인 전 정답 (AI 판독·AI 검수) — 시트 값 `미확인`, 문서 1건', section)
        confirmed, unconfirmed = section.split('### 사람 확인 전 정답')
        self.assertIn('| 틀린 확정 건수 | 0 | 0 |', confirmed)        # D1(확인): 틀린 확정 없음
        self.assertIn('| 틀린 확정 건수 | 0 | 1 |', unconfirmed)      # D5(미확인): B가 틀린 값을 확정
        self.assertLess(summary.index('### 사람이 확인한 정답'), summary.index('### 사람 확인 전 정답'))

    def test_documents_with_blank_confirm_status_get_their_own_group_so_counts_add_up(self):
        (self.root / 'events.csv').write_text(
            EVENTS + 'D6,1,이번 예약,내분비내과,2026-12-03,09:30,-,-\n', encoding='utf-8-sig')
        (self.root / 'docs.csv').write_text(DOCS + 'D6,진료예약,dev,\n', encoding='utf-8-sig')
        for variant in ('B0', 'B'):
            (self.root / 'runs' / variant / 'D6.plan.json').write_text(json.dumps(plan('09:30')), encoding='utf-8')
        summary = self.run_cli()
        section = summary.split('## 정답 검수 구분별 결과')[1].split('## 집중 필드')[0]
        self.assertIn('### 확인 상태가 비어 있는 정답 (사람 확인 여부를 알 수 없음) — 시트 값 (빈칸), 문서 1건', section)
        self.assertIn('묶음별 문서 수를 합하면 채점 문서 3건이다', section)
        counts = [int(line.split('|')[2]) for line in section.splitlines() if line.startswith('| 문서 수 |')]
        self.assertEqual((len(counts), sum(counts)), (3, 3))  # 묶음 3개, 비교군 B0 열의 문서 수 합 = 채점 문서 수
        self.assertLess(section.index('사람 확인 전 정답 (AI'), section.index('확인 상태가 비어 있는 정답 (사람'))

    def test_without_docs_sheet_there_is_no_status_split(self):
        out = io.StringIO()
        with redirect_stdout(out):
            main(['--events', str(self.root / 'events.csv'), '--variant', f'B={self.root / "runs" / "B"}',
                  '--out', str(self.root / 'out2')])
        summary = (self.root / 'out2' / 'summary.md').read_text(encoding='utf-8')
        self.assertNotIn('정답 검수 구분별 결과', summary)

    def test_excluded_cells_are_listed_with_reason_and_original_outcome(self):
        (self.root / 'exclude.csv').write_text(
            f'문서ID,일정ID,필드,사유\nD5,1,예약 시각,"{EXCLUDED_REASON}, 원본 확인 필요"\n', encoding='utf-8-sig')
        summary = self.run_cli('--exclude-cases', str(self.root / 'exclude.csv'))
        section = summary.split('## 채점에서 뺀 칸과 사유')[1].split('## 집중 필드')[0]
        self.assertIn('1칸', section)
        self.assertIn(f'| D5 | 1 | 예약 시각 | {EXCLUDED_REASON}, 원본 확인 필요 | 정답 확정 / 틀린 확정 |', section)
        # 뺀 칸은 집계에서 빠진다: B의 틀린 확정이 0이 된다
        self.assertIn('| 틀린 확정 건수 (날짜·예약 시각) | 0 | 0 |', summary)

    def test_variants_that_were_not_run_are_named_at_the_top(self):
        summary = self.run_cli('--planned-variants', 'A', 'B0', 'B', 'C')
        head = summary.split('## 한눈에 보기')[0]
        self.assertIn('- 실행하지 않은 비교군: A, C', head)
        manifest = json.loads((self.root / 'out' / 'run.json').read_text(encoding='utf-8'))
        self.assertEqual(manifest['not_run_variants'], ['A', 'C'])

    def test_no_not_run_line_when_everything_planned_was_scored(self):
        self.assertNotIn('실행하지 않은 비교군', self.run_cli('--planned-variants', 'B0', 'B'))
        self.assertNotIn('실행하지 않은 비교군', self.run_cli())

    def test_no_exclusion_section_without_exclusions(self):
        self.assertNotIn('채점에서 뺀 칸과 사유', self.run_cli())

    def test_reason_with_unquoted_comma_is_an_error_not_a_silent_cut(self):
        path = self.root / 'bad.csv'
        path.write_text('문서ID,일정ID,필드,사유\nD5,1,예약 시각,앞부분, 뒷부분\n', encoding='utf-8-sig')
        with self.assertRaises(ExclusionError) as caught:
            load_exclusions(path)
        self.assertIn('큰따옴표', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
