import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import score_testkit  # noqa: E402,F401  (경로 설정)
from evalscore.classify import Outcome, classify_field
from score_testkit import pv, tv


def judge(truth_cell, pred, kind='time', text_field=False):
    return classify_field(tv(truth_cell, kind), pred, text_field=text_field)


class TruthIsValueTests(unittest.TestCase):
    """정답이 값인 경우의 판정표 7칸."""

    def test_confirmed_and_same_is_correct(self):
        self.assertEqual(judge('09:30', pv('confirmed', '09:30', kind='time')).outcome, Outcome.CORRECT_CONFIRMED)

    def test_confirmed_and_different_is_wrong_confirmed(self):
        self.assertEqual(judge('09:30', pv('confirmed', '10:30', kind='time')).outcome, Outcome.WRONG_CONFIRMED)

    def test_flagged_value_same_or_different(self):
        self.assertEqual(judge('09:30', pv('flagged', '09:30', kind='time')).outcome, Outcome.CORRECT_FLAGGED)
        self.assertEqual(judge('09:30', pv('flagged', '10:30', kind='time')).outcome, Outcome.WRONG_FLAGGED)

    def test_held_with_and_without_correct_candidate(self):
        with_hit = pv('held', None, ['09:30', '10:30'], kind='time')
        without = pv('held', None, ['10:30'], kind='time')
        no_candidates = pv('held', None, kind='time')
        self.assertEqual(judge('09:30', with_hit).outcome, Outcome.HELD_CANDIDATE)
        self.assertEqual(judge('09:30', without).outcome, Outcome.HELD)
        self.assertEqual(judge('09:30', no_candidates).outcome, Outcome.HELD)

    def test_missing_is_missed(self):
        self.assertEqual(judge('09:30', pv('missing', kind='time')).outcome, Outcome.MISSED)

    def test_confirmed_without_value_is_treated_as_no_claim(self):
        self.assertEqual(judge('09:30', pv('confirmed', None, kind='time')).outcome, Outcome.MISSED)

    def test_partial_match_is_wrong_but_marked_for_text_fields_only(self):
        pred = pv('confirmed', '내과')
        text = judge('내분비내과', pred, kind='text', text_field=True)
        self.assertEqual(text.outcome, Outcome.WRONG_CONFIRMED)
        self.assertTrue(text.partial)
        self.assertFalse(judge('내분비내과', pred, kind='text', text_field=False).partial)

    def test_text_values_match_ignoring_spaces(self):
        self.assertEqual(judge('내분비 내과', pv('confirmed', '내분비내과'), kind='text').outcome, Outcome.CORRECT_CONFIRMED)


class TruthIsNoneTests(unittest.TestCase):
    """정답이 `-` 또는 빈칸(원래 없음)인 경우."""

    def test_confirmed_value_is_hallucination(self):
        for cell in ('-', ''):
            self.assertEqual(
                judge(cell, pv('confirmed', '08:50', kind='time')).outcome, Outcome.HALLUCINATION_CONFIRMED, cell)

    def test_flagged_value_is_flagged_hallucination(self):
        self.assertEqual(judge('-', pv('flagged', '08:50', kind='time')).outcome, Outcome.HALLUCINATION_FLAGGED)

    def test_held_or_missing_is_correct(self):
        self.assertEqual(judge('-', pv('held', None, kind='time')).outcome, Outcome.CORRECT_NONE)
        self.assertEqual(judge('-', pv('missing', kind='time')).outcome, Outcome.CORRECT_NONE)


class TruthIsUnknowableTests(unittest.TestCase):
    """정답이 가림·잘림·판독불가인 경우: 값을 지어내지 않고 확인 필요로 두는 것이 정답."""

    def test_confirmed_value_is_hallucination(self):
        for cell in ('가림', '잘림', '판독불가'):
            self.assertEqual(
                judge(cell, pv('confirmed', '08:50', kind='time')).outcome, Outcome.HALLUCINATION_CONFIRMED, cell)

    def test_flagged_value_is_reported_separately_not_as_hallucination(self):
        self.assertEqual(judge('가림', pv('flagged', '08:50', kind='time')).outcome, Outcome.FLAGGED_ESTIMATE)

    def test_held_or_missing_is_correct(self):
        self.assertEqual(judge('가림', pv('held', None, kind='time')).outcome, Outcome.CORRECT_UNKNOWABLE)
        self.assertEqual(judge('잘림', pv('missing', kind='time')).outcome, Outcome.CORRECT_UNKNOWABLE)


if __name__ == '__main__':
    unittest.main()
