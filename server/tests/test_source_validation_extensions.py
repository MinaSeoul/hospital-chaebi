"""Synthetic regressions for partial quotes without semantic weakening."""
import unittest

from server.tests.test_plans import LINES, candidate, document, field, model_output, plan_from
from server.services.evidence_validation import times_in


class SourceValidationExtensionTests(unittest.TestCase):
    def date(self, source, quote, value='2026-11-25', extra=None):
        lines = list(LINES)
        lines[0] = source
        if extra:
            lines.append(extra)
        out = model_output()
        out['events'][0]['fields']['date'] = field(value, quote, ['E1', 'E7'] if extra else ['E1'])
        return plan_from((document(lines=lines), out))['events'][0]['fields']['date']

    def instruction(self, source, text, condition=None, extra=None):
        lines = list(LINES)
        lines[4] = source
        if extra:
            lines.append(extra)
        out = model_output()
        out['instructions'][0].update(text=text, condition=condition,
                                      evidence_ids=['E5', 'E7'] if extra else ['E5'])
        return plan_from((document(lines=lines), out))['instructions'][0]

    def time(self, source, start='09:30', end=None):
        lines = list(LINES)
        lines[1] = source
        out = model_output()
        out['events'][0]['times'][0].update(start=start, end=end, raw_text=source)
        return plan_from((document(lines=lines), out))['events'][0]['times'][0]

    def test_partial_korean_date_uses_explicit_year(self):
        value = self.date('예약일: 2026년 11월 25일', '11월 25일')
        self.assertEqual(value['value'], '2026-11-25')
        self.assertFalse(value['needs_review'])

    def test_partial_numeric_date_uses_explicit_year(self):
        for source, quote in [('2026-11-25', '11-25'), ('2026.11.25', '11.25'), ('2026/11/25', '11/25')]:
            with self.subTest(source=source):
                self.assertFalse(self.date(source, quote)['needs_review'])

    def test_partial_date_cannot_change_explicit_year_or_day(self):
        for value in ('2039-11-25', '2026-11-26'):
            with self.subTest(value=value):
                checked = self.date('2026년 11월 25일', '11월 25일', value)
                self.assertIsNone(checked['value'])
                self.assertEqual(checked['review_reason'], 'insufficient_evidence')

    def test_unrelated_year_is_not_joined_to_month_day(self):
        checked = self.date('예약일: 11월 25일', '11월 25일', extra='출력 연도: 2026년')
        self.assertIsNone(checked['value'])

    def test_date_elsewhere_in_evidence_does_not_prove_quote(self):
        checked = self.date('출력일: 2026년 11월 25일, 예약일: 11월 26일', '11월 26일')
        self.assertIsNone(checked['value'])

    def test_partial_date_with_two_explicit_years_is_ambiguous(self):
        checked = self.date('2026년 11월 25일 / 2027년 11월 25일', '11월 25일')
        self.assertIsNone(checked['value'])

    def test_partial_date_must_be_literal_and_include_month_day(self):
        for quote in ('25일', '11월 26일', '예약일', '1월 25일', '11월 2'):
            with self.subTest(quote=quote):
                self.assertIsNone(self.date('예약일: 2026년 11월 25일', quote)['value'])

    def test_mixed_absolute_and_relative_time_keeps_absolute(self):
        checked = self.time('오전 9시 30분, 30분 전 도착')
        self.assertEqual(checked['start'], '09:30')
        self.assertFalse(checked['needs_review'])

    def test_relative_duration_before_or_after_clock_is_not_a_clock(self):
        for source in ('검사 2시간 전 금식, 오전 9시 30분 예약', '오전 9시 30분 예약, 소요 2시간 30분'):
            with self.subTest(source=source):
                self.assertEqual(times_in(source), {'09:30'})
                self.assertFalse(self.time(source)['needs_review'])

    def test_relative_durations_alone_never_become_absolute_times(self):
        for source in ('검사 2시간 전', '소요시간 12시간 30분', '검사 30분 전 도착', '검사 2시 간 전'):
            with self.subTest(source=source):
                self.assertEqual(times_in(source), set())

    def test_colon_duration_label_does_not_become_an_appointment(self):
        for label in ('소요시간', '대기 시간:', '금식시간：'):
            with self.subTest(label=label):
                source = f'{label} 02:00, 오전 9시 30분 예약'
                self.assertEqual(times_in(source), {'09:30'})
                self.assertFalse(self.time(source)['needs_review'])

    def test_colon_duration_unit_does_not_become_an_appointment(self):
        source = '02:00시간 전 금식, 오전 9시 30분 예약'
        self.assertEqual(times_in(source), {'09:30'})
        self.assertFalse(self.time(source)['needs_review'])

    def test_relative_arrival_is_not_calculated_from_absolute(self):
        checked = self.time('오전 9시 30분 예약, 30분 전 도착', start='09:00')
        self.assertIsNone(checked['start'])
        self.assertTrue(checked['needs_review'])

    def test_ambiguous_day_period_still_requires_review(self):
        checked = self.time('9시 30분 예약, 30분 전 도착')
        self.assertIsNone(checked['start'])

    def test_explicit_range_with_relative_instruction_is_preserved(self):
        checked = self.time('09:30~10:00 검사, 30분 전 도착', end='10:00')
        self.assertEqual((checked['start'], checked['end']), ('09:30', '10:00'))
        self.assertFalse(checked['needs_review'])

    def test_known_instruction_heading_can_be_omitted(self):
        for heading in ('준비물:', '준비 사항 :', '주의사항：', '안내사항:'):
            with self.subTest(heading=heading):
                checked = self.instruction(heading+' 예약 안내문을 가져오세요.', '예약 안내문을 가져오세요.')
                self.assertFalse(checked['needs_review'])

    def test_heading_removal_keeps_condition_and_negation(self):
        text = '오전 검사인 경우 물을 마시지 마세요.'
        checked = self.instruction('주의사항: '+text, text, '오전 검사인 경우')
        self.assertFalse(checked['needs_review'])

    def test_instruction_omissions_and_changes_stay_unconfirmed(self):
        cases = [
            ('주의사항: 물을 마시지 마세요.', '물을 마시세요.'),
            ('주의사항: 오전 검사인 경우 물을 마시지 마세요.', '물을 마시지 마세요.'),
            ('준비사항: 검사 8시간 전부터 금식하세요.', '검사 전부터 금식하세요.'),
            ('준비물: 약 2개를 가져오세요.', '약을 가져오세요.'),
            ('준비물: 보호자는 신분증을 가져오세요.', '신분증을 가져오세요.'),
            ('준비사항: 오전 9시까지 도착하세요.', '도착하세요.'),
            ('준비사항: 물은 200mL 이하로 드세요.', '물은 200mL 드세요.'),
            ('주의사항: 약을 중단하지 마세요.', '약을 중단하세요.'),
        ]
        for source, quote in cases:
            with self.subTest(source=source):
                checked = self.instruction(source, quote)
                self.assertTrue(checked['needs_review'])
                self.assertEqual(checked['review_reason'], 'insufficient_evidence')

    def test_conditional_heading_cannot_be_discarded(self):
        checked = self.instruction('당뇨 환자 준비물: 복용약을 가져오세요.', '복용약을 가져오세요.')
        self.assertTrue(checked['needs_review'])

    def test_action_bearing_heading_cannot_be_discarded(self):
        checked = self.instruction('금식: 8시간', '8시간')
        self.assertTrue(checked['needs_review'])

    def test_multiline_instruction_can_omit_heading_only(self):
        checked = self.instruction('준비물:', '예약 안내문을 가져오세요.', extra='예약 안내문을 가져오세요.')
        self.assertFalse(checked['needs_review'])

    def test_cited_multiline_condition_cannot_be_dropped(self):
        checked = self.instruction('오전 검사인 경우', '물을 마시지 마세요.', extra='물을 마시지 마세요.')
        self.assertTrue(checked['needs_review'])

    def test_unselected_checkbox_with_real_choice_text_stays_reviewable(self):
        doc = document(lines=[*LINES[:6], '검사 장소: 본관 □ 별관'], marks=['unselected'])
        out = model_output()
        out['events'][0]['fields']['location'] = field('별관', '별관', ['E7', 'E8'],
            candidates=[candidate('별관', '별관', 'checkbox', ['E7', 'E8'])])
        checked = plan_from((doc, out))['events'][0]['fields']['location']
        self.assertTrue(checked['needs_review'])
        self.assertEqual(checked['candidates'][0]['mark'], 'checkbox')

    def test_corrected_time_conflict_and_candidates_survive(self):
        doc = document(lines=[*LINES[:6], '09:30 → 10:30'])
        out = model_output()
        out['events'][0]['times'][0].update(start='10:30', raw_text='10:30', evidence_ids=['E7'],
            status='needs_review', review_reason='conflict', candidates=[
                candidate('09:30', '09:30', 'crossed_out', ['E7']),
                candidate('10:30', '10:30', 'handwritten', ['E7'])])
        checked = plan_from((doc, out))['events'][0]['times'][0]
        self.assertIsNone(checked['start'])
        self.assertEqual(checked['review_reason'], 'conflict')
        self.assertEqual([c['mark'] for c in checked['candidates']], ['crossed_out', 'handwritten'])

    def test_unsupported_instruction_is_not_invented(self):
        checked = self.instruction('준비물: 예약 안내문을 가져오세요.', '신분증을 가져오세요.')
        self.assertTrue(checked['needs_review'])

    def test_partial_date_does_not_clear_existing_review_or_candidates(self):
        out = model_output()
        out['events'][0]['fields']['date'] = field('2026-11-25', '11월 25일', ['E1'],
            status='needs_review', reason='low_confidence', candidates=[
                candidate('2026-11-25', '11월 25일', 'handwritten', ['E1'])])
        checked = plan_from((document(), out))['events'][0]['fields']['date']
        self.assertEqual(checked['value'], '2026-11-25')
        self.assertTrue(checked['needs_review'])
        self.assertEqual(checked['review_reason'], 'low_confidence')
        self.assertEqual(checked['candidates'][0]['mark'], 'handwritten')
