import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import score_testkit  # noqa: E402,F401  (경로 설정)
from evalscore.normalize import (
    TruthKind, classify_truth_cell, is_partial, norm_date, norm_text, norm_time, split_time_range, truth_category,
)


class TruthCellTests(unittest.TestCase):
    def test_five_blank_markers_and_values(self):
        self.assertEqual(classify_truth_cell(None), (TruthKind.BLANK, None))
        self.assertEqual(classify_truth_cell('  '), (TruthKind.BLANK, None))
        self.assertEqual(classify_truth_cell('-'), (TruthKind.ABSENT, None))
        self.assertEqual(classify_truth_cell('가림'), (TruthKind.HIDDEN, None))
        self.assertEqual(classify_truth_cell('잘림'), (TruthKind.CROPPED, None))
        self.assertEqual(classify_truth_cell('판독불가'), (TruthKind.UNREADABLE, None))
        self.assertEqual(classify_truth_cell(' 2026-12-03 '), (TruthKind.VALUE, '2026-12-03'))

    def test_categories(self):
        self.assertEqual(truth_category(TruthKind.VALUE), 'value')
        self.assertEqual(truth_category(TruthKind.ABSENT), 'none')
        self.assertEqual(truth_category(TruthKind.BLANK), 'none')
        for kind in (TruthKind.HIDDEN, TruthKind.CROPPED, TruthKind.UNREADABLE):
            self.assertEqual(truth_category(kind), 'unknowable')


class ValueNormalizationTests(unittest.TestCase):
    def test_date_accepts_only_real_iso_dates(self):
        self.assertEqual(norm_date('2026-12-03'), '2026-12-03')
        self.assertEqual(norm_date('2026-12-3'), '2026-12-03')
        for bad in ('2026-02-30', '2026-13-01', '2026/12/03', '12월 3일', '', None):
            self.assertIsNone(norm_date(bad), bad)

    def test_time_accepts_hhmm_only(self):
        self.assertEqual(norm_time('9:30'), '09:30')
        self.assertEqual(norm_time('09:30:00'), '09:30')
        for bad in ('24:00', '09:60', '09:30:15', '오전 9시', '', None):
            self.assertIsNone(norm_time(bad), bad)

    def test_time_range_split(self):
        self.assertEqual(split_time_range('09:00~09:30'), ('09:00', '09:30'))
        self.assertEqual(split_time_range('09:00 ~ 09:30'), ('09:00', '09:30'))
        self.assertEqual(split_time_range('09:00'), ('09:00', None))

    def test_text_ignores_spaces_punctuation_and_width(self):
        self.assertEqual(norm_text('내분비 내과'), norm_text('내분비내과'))
        self.assertEqual(norm_text('본관 2층, 영상의학과'), norm_text('본관2층 영상의학과'))
        self.assertEqual(norm_text('ＭＲＩ'), norm_text('mri'))
        self.assertEqual(norm_text(None), '')

    def test_partial_match_needs_containment_and_difference(self):
        self.assertTrue(is_partial(norm_text('내과'), norm_text('내분비내과')))
        self.assertFalse(is_partial(norm_text('내과'), norm_text('내과')))
        self.assertFalse(is_partial(norm_text('내과'), norm_text('외과')))
        self.assertFalse(is_partial('', norm_text('내과')))


if __name__ == '__main__':
    unittest.main()
