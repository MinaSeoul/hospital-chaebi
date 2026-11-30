import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import score_testkit  # noqa: E402,F401  (경로 설정)
from evalscore.aggregate import field_metrics, summarize
from evalscore.classify import Outcome
from evalscore.evaluate import evaluate_doc, judge_doc
from evalscore.model import PredDoc, TruthDoc
from score_testkit import pevent, pv, tevent


def truth_doc(events, scope='검사예약'):
    return TruthDoc(doc_id='D1', scope=scope, usage='dev', confirm_status='확정', events=events)


def cases_by_field(result, event_id=None):
    return {c.field: c for c in result.cases if event_id in (None, c.truth_event_id)}


class EvaluateDocTests(unittest.TestCase):
    def test_all_five_fields_are_judged_for_a_matched_event(self):
        truth = truth_doc([tevent(name='채혈', date='2026-12-03', appt='08:30', check_in='08:10', arrive_by='-')])
        pred = PredDoc('D1', 'exam_appointment', [pevent(
            name=pv('confirmed', '채혈'), date=pv('confirmed', '2026-12-03', kind='date'),
            appt=pv('confirmed', '08:30', kind='time'), check_in=pv('flagged', '08:10', kind='time'))])
        got = cases_by_field(evaluate_doc('C', truth, pred))
        self.assertEqual(
            {f: c.outcome for f, c in got.items()},
            {'date': 'correct_confirmed', 'appt': 'correct_confirmed', 'check_in': 'correct_flagged',
             'arrive_by': 'correct_none', 'name': 'correct_confirmed'})
        self.assertEqual({f: c.importance for f, c in got.items()}['date'], '집중')
        self.assertEqual({f: c.importance for f, c in got.items()}['check_in'], '기본')

    def test_time_range_adds_an_end_time_case(self):
        truth = truth_doc([tevent(name='채혈', date='2026-12-03', appt='09:00', appt_end='09:30')])
        pred = PredDoc('D1', 'exam_appointment', [pevent(
            name=pv('confirmed', '채혈'), appt=pv('confirmed', '09:00', kind='time'),
            appt_end=pv('confirmed', '09:30', kind='time'))])
        self.assertEqual(cases_by_field(evaluate_doc('C', truth, pred))['appt_end'].outcome, 'correct_confirmed')

    def test_swapping_check_in_for_appointment_is_flagged_as_kind_confusion(self):
        truth = truth_doc([tevent(name='MRI', date='2026-12-03', appt='09:30', check_in='09:00')])
        pred = PredDoc('D1', 'exam_appointment', [pevent(
            name=pv('confirmed', 'MRI'), date=pv('confirmed', '2026-12-03', kind='date'),
            appt=pv('confirmed', '09:00', kind='time'))])
        case = cases_by_field(evaluate_doc('B', truth, pred))['appt']
        self.assertEqual(case.outcome, 'wrong_confirmed')
        self.assertTrue(case.kind_confusion)
        self.assertFalse(case.mixed)

    def test_value_taken_from_another_event_is_flagged_as_mixing(self):
        truth = truth_doc([tevent(eid='1', name='채혈', date='2026-12-03', appt='08:30'),
                           tevent(eid='2', name='MRI', date='2026-12-10', appt='10:00')])
        pred = PredDoc('D1', 'exam_appointment', [
            pevent(eid='a1', name=pv('confirmed', '채혈'), date=pv('confirmed', '2026-12-10', kind='date'),
                   appt=pv('confirmed', '08:30', kind='time')),
            pevent(eid='a2', name=pv('confirmed', 'MRI'), date=pv('confirmed', '2026-12-10', kind='date'),
                   appt=pv('confirmed', '10:00', kind='time'))])
        case = cases_by_field(evaluate_doc('B', truth, pred), '1')['date']
        self.assertEqual(case.outcome, 'wrong_confirmed')
        self.assertTrue(case.mixed)

    def test_missed_event_counts_value_fields_as_missed_and_others_as_correct(self):
        truth = truth_doc([tevent(name='채혈', date='2026-12-03', appt='08:30', arrive_by='가림')])
        result = evaluate_doc('B', truth, PredDoc('D1', 'exam_appointment', []))
        self.assertEqual(result.missed_events, ['1'])
        got = cases_by_field(result)
        self.assertEqual(got['date'].outcome, 'missed')
        self.assertEqual(got['arrive_by'].outcome, 'correct_unknowable')
        self.assertEqual(got['check_in'].outcome, 'correct_none')

    def test_spurious_event_is_counted(self):
        truth = truth_doc([tevent(name='채혈', date='2026-12-03')])
        pred = PredDoc('D1', 'exam_appointment', [
            pevent(eid='a1', name=pv('confirmed', '채혈'), date=pv('confirmed', '2026-12-03', kind='date')),
            pevent(eid='a2', name=pv('confirmed', 'MRI'), date=pv('confirmed', '2026-12-03', kind='date'))])
        self.assertEqual(evaluate_doc('B', truth, pred).spurious_events, ['a2'])

    def test_no_prediction_file_scores_every_value_as_missed(self):
        result = evaluate_doc('B', truth_doc([tevent(name='채혈', date='2026-12-03')]), None)
        self.assertEqual(result.judgement, 'no_prediction')
        self.assertEqual(cases_by_field(result)['date'].outcome, 'missed')


class JudgeDocTests(unittest.TestCase):
    def test_scope_versus_prediction(self):
        out = PredDoc('D', 'out_of_scope')
        inside = PredDoc('D', 'clinic_appointment')
        self.assertEqual(judge_doc('범위밖', out), 'ok')
        self.assertEqual(judge_doc('범위밖', inside), 'wrong_in_scope')
        self.assertEqual(judge_doc('진료예약', inside), 'ok')
        self.assertEqual(judge_doc('진료예약', out), 'false_rejection')
        self.assertEqual(judge_doc('', out), '')
        self.assertEqual(judge_doc('진료예약', None), 'no_prediction')


class MetricTests(unittest.TestCase):
    def metrics(self, **counts):
        counter = Counter({Outcome[k.upper()].value: v for k, v in counts.items()})
        return {m.key: (m.num, m.den) for m in field_metrics(counter)}

    def test_rates_and_denominators(self):
        m = self.metrics(correct_confirmed=6, wrong_confirmed=2, correct_flagged=1, held=1,
                         held_candidate=1, missed=1, hallucination_confirmed=2)
        self.assertEqual(m['value_total'], (12, None))
        self.assertEqual(m['wrong_confirmed_rate'], (2, 10))      # 확정 값: 6 + 2 + 환각 확정 2
        self.assertEqual(m['confirmed_precision'], (6, 8))
        self.assertEqual(m['completion_rate'], (6, 12))
        self.assertEqual(m['missed_rate'], (1, 12))
        self.assertEqual(m['needless_review_rate'], (3, 12))      # 정답인데 표시됨 1 + 보류 2
        self.assertEqual(m['candidate_hit_rate'], (1, 2))
        self.assertEqual(m['hallucination_confirmed'], (2, None))

    def test_empty_counter_has_zero_denominators_without_errors(self):
        m = self.metrics()
        self.assertEqual(m['completion_rate'], (0, 0))

    def test_summarize_groups_focus_and_basic_fields(self):
        truth = truth_doc([tevent(name='채혈', date='2026-12-03', appt='08:30')])
        pred = PredDoc('D1', 'exam_appointment', [pevent(
            name=pv('confirmed', '채혈'), date=pv('confirmed', '2026-12-03', kind='date'),
            appt=pv('confirmed', '09:30', kind='time'))])
        summary = summarize('B', [evaluate_doc('B', truth, pred)])
        focus = {m.key: (m.num, m.den) for m in field_metrics(summary.by_group['집중'])}
        basic = {m.key: (m.num, m.den) for m in field_metrics(summary.by_group['기본'])}
        self.assertEqual(focus['wrong_confirmed'], (1, None))   # 예약 시각이 집중 필드
        self.assertEqual(basic['wrong_confirmed'], (0, None))


if __name__ == '__main__':
    unittest.main()
