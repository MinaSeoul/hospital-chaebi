import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import score_testkit  # noqa: E402,F401  (경로 설정)
from evalscore.match import match_events
from score_testkit import pevent, pv, tevent


def p_name(text):
    return pv('confirmed', text)


def p_date(text):
    return pv('confirmed', text, kind='date')


def p_time(text):
    return pv('confirmed', text, kind='time')


class MatchTests(unittest.TestCase):
    def test_same_name_matches(self):
        result = match_events([tevent(name='채혈', date='2026-12-03')],
                              [pevent(name=p_name('채혈'), date=p_date('2026-12-03'))])
        self.assertEqual(result.pairs, [(0, 0)])
        self.assertEqual((result.unmatched_truth, result.unmatched_pred), ([], []))

    def test_order_does_not_matter(self):
        truths = [tevent(eid='1', name='채혈', date='2026-12-03', appt='08:30'),
                  tevent(eid='2', name='MRI', date='2026-12-03', appt='10:00')]
        preds = [pevent(eid='a1', name=p_name('MRI'), date=p_date('2026-12-03'), appt=p_time('10:00')),
                 pevent(eid='a2', name=p_name('채혈'), date=p_date('2026-12-03'), appt=p_time('08:30'))]
        self.assertEqual(match_events(truths, preds).pairs, [(0, 1), (1, 0)])

    def test_hidden_name_falls_back_to_date_and_time(self):
        truths = [tevent(eid='1', name='가림', date='2026-12-03', appt='10:00')]
        preds = [pevent(eid='a1', name=p_name('MRI'), date=p_date('2026-12-03'), appt=p_time('10:00')),
                 pevent(eid='a2', name=p_name('채혈'), date=p_date('2026-12-03'), appt=p_time('08:30'))]
        result = match_events(truths, preds)
        self.assertEqual(result.pairs, [(0, 0)])
        self.assertEqual(result.unmatched_pred, [1])

    def test_hidden_name_with_tied_candidates_is_not_matched(self):
        truths = [tevent(eid='1', name='가림', date='2026-12-03')]
        preds = [pevent(eid='a1', name=p_name('MRI'), date=p_date('2026-12-03')),
                 pevent(eid='a2', name=p_name('채혈'), date=p_date('2026-12-03'))]
        result = match_events(truths, preds)
        self.assertEqual(result.pairs, [])
        self.assertEqual(result.unmatched_truth, [0])
        self.assertEqual(result.ambiguous_truth, [0])
        self.assertEqual(result.unmatched_pred, [0, 1])

    def test_no_shared_evidence_means_no_match(self):
        result = match_events([tevent(name='채혈', date='2026-12-03')],
                              [pevent(name=p_name('MRI'), date=p_date('2026-12-10'))])
        self.assertEqual(result.pairs, [])
        self.assertEqual((result.unmatched_truth, result.unmatched_pred), ([0], [0]))

    def test_missed_and_spurious_events(self):
        two_truths = [tevent(eid='1', name='채혈', date='2026-12-03'), tevent(eid='2', name='MRI', date='2026-12-03')]
        one_pred = [pevent(name=p_name('채혈'), date=p_date('2026-12-03'))]
        missed = match_events(two_truths, one_pred)
        self.assertEqual((missed.pairs, missed.unmatched_truth), ([(0, 0)], [1]))
        one_truth = [tevent(eid='1', name='채혈', date='2026-12-03')]
        two_preds = [pevent(eid='a1', name=p_name('채혈'), date=p_date('2026-12-03')),
                     pevent(eid='a2', name=p_name('MRI'), date=p_date('2026-12-03'))]
        spurious = match_events(one_truth, two_preds)
        self.assertEqual((spurious.pairs, spurious.unmatched_pred), ([(0, 0)], [1]))

    def test_optimal_assignment_beats_taking_first_good_pair(self):
        truths = [tevent(eid='1', name='채혈', date='2026-12-03'),
                  tevent(eid='2', name='가림', date='2026-12-03', appt='10:00')]
        preds = [pevent(eid='a1', name=p_name('채혈'), date=p_date('2026-12-03')),
                 pevent(eid='a2', name=p_name('MRI'), date=p_date('2026-12-03'), appt=p_time('10:00'))]
        self.assertEqual(match_events(truths, preds).pairs, [(0, 0), (1, 1)])

    def test_next_visit_division_breaks_ties_toward_matching_kind(self):
        truths = [tevent(eid='1', name='내분비내과', date='2027-01-07', division='다음 예약')]
        preds = [pevent(eid='a1', kind='clinic', name=p_name('내분비내과'), date=p_date('2027-01-07')),
                 pevent(eid='a2', kind='next_visit', name=p_name('내분비내과'), date=p_date('2027-01-07'))]
        self.assertEqual(match_events(truths, preds).pairs, [(0, 1)])

    def test_many_predictions_use_greedy_without_failing(self):
        truths = [tevent(eid=str(i), name=f'검사{i}', date='2026-12-03') for i in range(3)]
        preds = [pevent(eid=f'a{i}', name=p_name(f'검사{i}'), date=p_date('2026-12-03')) for i in range(14)]
        result = match_events(truths, preds)
        self.assertEqual(len(result.pairs), 3)
        self.assertEqual(len(result.unmatched_pred), 11)

    def test_empty_inputs(self):
        self.assertEqual(match_events([], []).pairs, [])
        self.assertEqual(match_events([tevent()], []).unmatched_truth, [0])


if __name__ == '__main__':
    unittest.main()
