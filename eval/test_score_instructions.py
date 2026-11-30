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
from evalscore.instructions import (
    evaluate_instructions, number_tokens, score_category, term_tokens,
)
from evalscore.model import PredDoc, PredInstruction, TruthDoc
from evalscore.plans import plan_from_dict
from evalscore.truth import build_truth
from score_testkit import jevent, jfield, jplan


def inst(text, category='fasting', review=False):
    return PredInstruction(category=category, text=text, needs_review=review)


class TokenTests(unittest.TestCase):
    def test_numbers_with_units_are_found_once(self):
        self.assertEqual(number_tokens('당일 11:30시부터 금식'), {('clock', '11:30')})
        self.assertEqual(number_tokens('검사 6시간 전부터, 2일(48시간)'), {('hour', '6'), ('day', '2'), ('hour', '48')})
        self.assertEqual(number_tokens('물 500cc, 물 2컵'), {('volume', '500'), ('cup', '2')})
        self.assertEqual(number_tokens('7시 30분에 도착'), {('clock', '07:30')})

    def test_a_calendar_date_is_not_a_day_count(self):
        self.assertEqual(number_tokens('12월 8일 오전 7시'), {('clock', '07:00')})
        self.assertEqual(number_tokens('5일 복용 중단'), {('day', '5')})

    def test_condition_terms(self):
        self.assertEqual(term_tokens('별도의 금식은 필요하지 않음'), {'금식', '불필요'})
        self.assertIn('중단', term_tokens('당뇨약 5일 복용 중단'))
        self.assertIn('상의', term_tokens('어려우면 담당 주치의와 상의'))


class ScoreCategoryTests(unittest.TestCase):
    def score(self, truth, items, category='fasting'):
        return score_category('B', 'D1', category, truth, items)

    def test_no_instruction_on_either_side_is_correct(self):
        for blank in ('-', '', '  '):
            self.assertEqual(self.score(blank, []).outcome, 'correct_none')

    def test_instruction_where_truth_has_none_is_extra(self):
        self.assertEqual(self.score('-', [inst('8시간 공복 후 채혈')]).outcome, 'extra_confirmed')
        self.assertEqual(self.score('-', [inst('8시간 공복 후 채혈', review=True)]).outcome, 'extra_flagged')
        self.assertTrue(self.score('-', [inst('8시간 공복 후 채혈')]).needs_human_check)

    def test_missing_instruction_is_missed_with_its_token_total(self):
        case = self.score('4시간 전부터 금식', [])
        self.assertEqual((case.outcome, case.number_total, case.number_hit, case.needs_human_check),
                         ('missed', 1, 0, True))

    def test_preserved_numbers_and_terms_are_complete(self):
        case = self.score('4시간 전부터 금식 / 소량의 물은 드셔도 됩니다', [inst('검사 4시간 전부터 금식, 물은 소량 드셔도 됩니다')])
        self.assertEqual((case.outcome, case.number_hit, case.number_total), ('complete_confirmed', 1, 1))

    def test_flagged_answer_keeps_the_state(self):
        case = self.score('4시간 전부터 금식', [inst('4시간 전부터 금식', review=True)])
        self.assertEqual((case.outcome, case.pred_state), ('complete_flagged', 'flagged'))

    def test_a_different_value_of_the_same_unit_is_a_conflict(self):
        case = self.score('4시간 전부터 금식', [inst('6시간 전부터 금식')])
        self.assertEqual((case.outcome, case.conflict, case.needs_human_check), ('conflict_confirmed', 'hour', True))
        flagged = self.score('4시간 전부터 금식', [inst('6시간 전부터 금식', review=True)])
        self.assertEqual(flagged.outcome, 'conflict_flagged')

    def test_extra_detail_is_not_a_penalty_but_a_lost_condition_is_partial(self):
        richer = self.score('금식 4시간', [inst('4시간 금식, 물 500cc는 가능')])
        self.assertEqual(richer.outcome, 'complete_confirmed')
        lost = self.score('당뇨약 5일 복용 중단 / 어려우면 주치의와 상의', [inst('당뇨약 5일 복용 중단', 'medication')], 'medication')
        self.assertEqual((lost.outcome, lost.term_hit, lost.term_total), ('partial_confirmed', 1, 2))

    def test_category_is_found_by_wording_even_if_misclassified(self):
        case = self.score('4시간 전부터 금식', [inst('4시간 전부터 금식', category='caution')])
        self.assertEqual(case.outcome, 'complete_confirmed')
        other = self.score('4시간 전부터 금식', [inst('물을 2컵 드세요', category='caution')])
        self.assertEqual(other.outcome, 'missed')

    def test_truncated_truth_summary_is_marked(self):
        self.assertTrue(self.score('4시간 전부터 금식 / 소량의...', [inst('4시간 금식')]).truth_truncated)


class EvaluateTests(unittest.TestCase):
    def test_column_missing_in_sheet_is_not_scored(self):
        self.assertEqual(evaluate_instructions('B', TruthDoc(doc_id='D1'), PredDoc('D1')), [])

    def test_missing_prediction_counts_as_missed(self):
        truth = TruthDoc(doc_id='D1', fasting_text='4시간 금식', medication_text='-')
        cases = {c.field: c.outcome for c in evaluate_instructions('B', truth, None)}
        self.assertEqual(cases, {'fasting': 'missed', 'medication': 'correct_none'})


class LoaderTests(unittest.TestCase):
    def test_plan_instructions_and_sheet_columns_are_read(self):
        data = jplan([], 'exam_appointment')
        data['instructions'] = [
            {'category': 'fasting', 'text': '4시간 금식', 'needs_review': True},
            {'category': 'other', 'text': ''}]
        pred = plan_from_dict('D1', data)
        self.assertEqual([(i.category, i.needs_review) for i in pred.instructions], [('fasting', True)])
        with tempfile.TemporaryDirectory() as tmp:
            events, docs = Path(tmp) / 'e.csv', Path(tmp) / 'd.csv'
            events.write_text('문서ID,일정ID,일정명,날짜\nD1,1,채혈,2026-12-03\n', encoding='utf-8-sig')
            docs.write_text('문서ID,범위,용도,확인 상태,금식·식사 안내,복약 안내\nD1,검사예약,dev,확인,4시간 금식,-\n',
                            encoding='utf-8-sig')
            built, _ = build_truth(events, docs)
            self.assertEqual((built['D1'].fasting_text, built['D1'].medication_text), ('4시간 금식', '-'))
            docs.write_text('문서ID,범위,용도,확인 상태\nD1,검사예약,dev,확인\n', encoding='utf-8-sig')
            built, _ = build_truth(events, docs)
            self.assertIsNone(built['D1'].fasting_text)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'events.csv').write_text('문서ID,일정ID,일정명,날짜\nD1,1,채혈,2026-12-03\n', encoding='utf-8-sig')
        (self.root / 'docs.csv').write_text(
            '문서ID,범위,용도,확인 상태,금식·식사 안내,복약 안내\n'
            'D1,검사예약,dev,확인,4시간 전부터 금식,당뇨약 5일 복용 중단\n', encoding='utf-8-sig')
        for variant, fasting in (('B0', '6시간 전부터 금식'), ('B', '4시간 전부터 금식')):
            plan = jplan([jevent(fields={'date': jfield('2026-12-03'), 'exam_name': jfield('채혈')})], 'exam_appointment')
            plan['instructions'] = [{'category': 'fasting', 'text': fasting, 'needs_review': variant == 'B'}]
            folder = self.root / 'runs' / variant
            folder.mkdir(parents=True)
            (folder / 'D1.plan.json').write_text(json.dumps(plan), encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *extra):
        argv = ['--events', str(self.root / 'events.csv'), '--docs', str(self.root / 'docs.csv'),
                '--variant', f'B0={self.root / "runs" / "B0"}', '--variant', f'B={self.root / "runs" / "B"}',
                '--out', str(self.root / 'out'), '--usage', 'dev', *extra]
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def rows(self):
        with open(self.root / 'out' / 'instruction_cases.csv', encoding='utf-8-sig', newline='') as handle:
            return {(r['variant'], r['field']): r for r in csv.DictReader(handle)}

    def test_summary_section_and_case_file(self):
        code, output = self.run_cli()
        self.assertEqual(code, 0, output)
        self.assertIn('준비사항 보조 지표: 금식·식사', output)
        self.assertIn('준비사항 보조 지표: 복약', output)
        rows = self.rows()
        self.assertEqual(rows[('B0', 'fasting')]['outcome'], 'conflict_confirmed')
        self.assertEqual(rows[('B', 'fasting')]['outcome'], 'complete_flagged')
        self.assertEqual(rows[('B', 'medication')]['outcome'], 'missed')
        self.assertEqual(rows[('B0', 'fasting')]['needs_human_check'], 'True')

    def test_instruction_case_can_be_excluded_with_a_reason(self):
        path = self.root / 'ex.csv'
        path.write_text('문서ID,일정ID,필드,사유\nD1,,금식,정답 요약이 원문과 달라 확인 중\n', encoding='utf-8-sig')
        code, output = self.run_cli('--exclude-cases', str(path))
        self.assertEqual(code, 0, output)
        self.assertNotIn(('B0', 'fasting'), self.rows())
        self.assertIn(('B0', 'medication'), self.rows())
        with open(self.root / 'out' / 'excluded_cases.csv', encoding='utf-8-sig', newline='') as handle:
            excluded = list(csv.DictReader(handle))
        self.assertEqual(sorted((r['variant'], r['field']) for r in excluded), [('B', 'fasting'), ('B0', 'fasting')])


if __name__ == '__main__':
    unittest.main()
