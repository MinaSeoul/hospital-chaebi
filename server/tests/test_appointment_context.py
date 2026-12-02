import unittest

from server.services.evidence_validation import appointment_temporal_context


class AppointmentContextTests(unittest.TestCase):
    def test_only_confirmed_values_and_their_labels_are_context(self):
        clock = dict(start='10:20',end=None)
        for text in ['예약일시: 2026-12-29 (화) 오전 10시 20분',
                     '2026년 12월 29일 10:20', '검사일: 2026/12/29', '예약시간: 10:20']:
            self.assertTrue(appointment_temporal_context(text,'2026-12-29',[clock]),text)
        for text in ['오늘 진료일: 2026-12-29', '발행일: 2026-12-29', '2026-12-29 이전',
                     '2026-12-29 검사 후', '2026-12-29 10:20까지 금식',
                     '2026-12-29 10:20경', '2026-12-29 소아 제외',
                     '2026-12-29 2026-12-30', '2026-12-29 10:20 / 15:20',
                     '2026-12-29 10시 20분', '2026-12-29 (수)', '2026-12-29 3시간',
                     '12월 29일 10:20', '2026-12-29 (금식 불필요)']:
            self.assertFalse(appointment_temporal_context(text,'2026-12-29',[clock]),text)

    def test_range_keeps_day_period_order_and_every_endpoint(self):
        clocks=[dict(start='09:00',end='10:00')]
        for text in ['검사일시: 2026-12-29 오전 9시~10시', '2026-12-29 09:00~10:00']:
            self.assertTrue(appointment_temporal_context(text,'2026-12-29',clocks),text)
        for text in ['2026-12-29 9시~10시', '2026-12-29 09:00~11:00',
                     '2026-12-29 10:00~09:00', '2026-12-29 09:00 이후 10:00',
                     '2026-12-29 09:00~10:00~11:00']:
            self.assertFalse(appointment_temporal_context(text,'2026-12-29',clocks),text)
        self.assertFalse(appointment_temporal_context('2026-12-29 09:00~10:00','2026-12-29',
                         [dict(start='09:00',end=None),dict(start='10:00',end=None)]))

    def test_missing_or_conflicting_values_cannot_be_silently_removed(self):
        for value,clocks in [(None,[dict(start='10:20',end=None)]),
                             ('2026-12-30',[dict(start='10:20',end=None)]),
                             ('2026-12-29',[]),('2026-12-29',[dict(start='11:20',end=None)])]:
            self.assertFalse(appointment_temporal_context('2026-12-29 10:20',value,clocks))

