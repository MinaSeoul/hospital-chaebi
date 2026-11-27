import unittest

from server.services.evidence_validation import time_range_supported
from server.tests.test_plans import LINES, document, model_output, plan_from


def checked_time(source, start, end, *, extra=None, quote=None):
    lines = list(LINES)
    lines[1] = source
    if extra:
        lines.append(extra)
    output = model_output()
    output['events'][0]['times'][0].update(
        start=start, end=end, raw_text=quote or source,
        evidence_ids=['E2', 'E8'] if extra else ['E2'])
    return plan_from((document(lines=lines), output))['events'][0]['times'][0]


class TimeRangeTests(unittest.TestCase):
    def test_explicit_period_applies_to_one_ascending_range(self):
        cases = [
            ('오후3시15분 ~ 3시30분', '15:15', '15:30'),
            ('오전 9시부터 10시까지', '09:00', '10:00'),
            ('오후 12시~1시', '12:00', '13:00'),
            ('오전 12시~1시', '00:00', '01:00'),
            ('오전 11시~오후 1시', '11:00', '13:00'),
            ('PM 3:15–4:00', '15:15', '16:00'),
            ('15:15~15:30', '15:15', '15:30'),
        ]
        for source, start, end in cases:
            with self.subTest(source=source):
                actual = checked_time(source, start, end)
                self.assertEqual((actual['start'], actual['end']), (start, end))
                self.assertFalse(actual['needs_review'])

    def test_unstated_period_or_date_boundary_is_not_resolved(self):
        cases = [
            ('3시~4시', '15:00', '16:00'),
            ('오후 11시~1시', '23:00', '01:00'),
            ('오전 11시~12시', '11:00', '12:00'),
            ('오후 11시~오전 1시', '23:00', '01:00'),
            ('오후 3시. 4시', '15:00', '16:00'),
            ('오후 3시 또는 4시', '15:00', '16:00'),
            ('3시~오후 4시', '15:00', '16:00'),
            ('검사 3시간~4시간 전', '03:00', '04:00'),
            ('오전3시~3시', '03:00', '15:00'),
            ('오후3시~3시', '03:00', '15:00'),
            ('3시~오후3시', '03:00', '15:00'),
            ('오전3시~3시 진료', '03:00', '15:00'),
            ('3시', '03:00', '15:00'),
        ]
        for source, start, end in cases:
            with self.subTest(source=source):
                actual = checked_time(source, start, end)
                self.assertIsNone(actual['start'])
                self.assertIsNone(actual['end'])
                self.assertTrue(actual['needs_review'])

    def test_cannot_borrow_period_from_another_evidence(self):
        actual = checked_time('3시~4시', '15:00', '16:00', extra='오후 예약 안내')
        self.assertIsNone(actual['start'])
        self.assertTrue(actual['needs_review'])

    def test_supported_range_requires_literal_evidence_and_matching_endpoints(self):
        for start, end in [('15:00','15:30'),('15:15','16:30')]:
            self.assertIsNone(checked_time('오후3시15분~3시30분',start,end)['start'])
        actual=checked_time('3시15분~3시30분','15:15','15:30',quote='오후3시15분~3시30분')
        self.assertIsNone(actual['start'])

    def test_range_parser_rejects_invalid_or_unrelated_text(self):
        for source in ['오후13시~14시','오후3시60분~4시','오후3시~4시간',
                       '오후3시~4시 또는 5시','오후3시~4시\n다음날','소요시간 오후3시~4시']:
            with self.subTest(source=source):
                self.assertFalse(time_range_supported(source,'15:00','16:00'))

    def test_explicit_range_survives_relative_instruction_and_low_confidence(self):
        actual=checked_time('09:30~10:00 검사, 30분 전 도착','09:30','10:00')
        self.assertEqual((actual['start'],actual['end']),('09:30','10:00'))
        lines=[*LINES]
        lines[1]='오후3시15분~3시30분'
        out=model_output()
        out['events'][0]['times'][0].update(start='15:15',end='15:30',raw_text=lines[1])
        actual=plan_from((document(lines=lines,weak={2:'15분'}),out))['events'][0]['times'][0]
        self.assertTrue(actual['needs_review'])
        self.assertEqual(actual['review_reason'],'low_confidence')
