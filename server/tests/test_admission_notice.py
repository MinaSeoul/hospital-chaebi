import unittest

from server.services.vision import DOC_TYPES, EVENT_KINDS, SYSTEM_PROMPT
from server.tests.test_plans import ABSENT, document, field, model_output, plan_from


# 입원 병실 안내: 진료카드 오른쪽 위의 날짜에는 이름표가 없다.
UNLABELED_LINES = [
    '입원 병실 안내',
    '본관 13층 132병동',
    '2026-09-22',
    '산부인과',
    '회진시간 08:00~10:00',
    '보호자 1인만 상주 가능',
]

# 상급병실 신청서: 같은 날 수속하지만 날짜의 이름표는 '신청일자'다.
APPLICATION_LINES = [
    '1동 7층 071병동 간호사실 오후 3:00 입실 가능',
    '이비인후과',
    '신청일자 2025-01-31',
    '보호자 1인만 상주 가능',
]

LABELED_LINES = [
    '입원 안내',
    '입원일: 2026-09-22',
    '본관 13층 132병동',
]


def admission_output(date, location, department=ABSENT, times=None, instructions=None):
    return model_output(
        doc_type='admission_notice',
        events=[{
            'event_id': 'a1', 'kind': 'admission', 'basis': 'reservation',
            'basis_evidence_ids': list(location['evidence_ids']),
            'fields': {'date': date, 'department': department, 'exam_name': ABSENT, 'location': location},
            'times': times or [],
        }],
        instructions=instructions or [],
        contacts=[],
    )


def care_rule(text, line):
    return {'category': 'caution', 'text': text, 'applies_to': ['a1'], 'condition': None,
            'evidence_ids': [f'E{line}'], 'body_evidence_ids': [f'E{line}'], 'condition_evidence_ids': [],
            'context_evidence_ids': [], 'selection_evidence_ids': [], 'selection_ids': [],
            'status': 'extracted', 'review_reason': None}


class AdmissionNoticeTests(unittest.TestCase):
    def test_admission_is_a_schema_kind_and_prompt_covers_it(self):
        self.assertIn('admission', EVENT_KINDS)
        self.assertIn('admission_notice', DOC_TYPES)
        self.assertIn('admission_notice', SYSTEM_PROMPT)
        self.assertIn('신청일자', SYSTEM_PROMPT)

    def test_unlabeled_date_becomes_an_admission_to_confirm(self):
        output = admission_output(
            field('2026-09-22', '2026-09-22', ['E3'], 'needs_review', 'ambiguous'),
            field('본관 13층 132병동', '본관 13층 132병동', ['E2']),
            department=field('산부인과', '산부인과', ['E4']),
            instructions=[care_rule('보호자 1인만 상주 가능', 6)],
        )
        plan = plan_from((document('admit', UNLABELED_LINES), output))
        self.assertEqual(plan['document']['doc_type'], 'admission_notice')
        self.assertEqual(len(plan['events']), 1)
        event = plan['events'][0]
        self.assertEqual(event['kind'], 'admission')
        self.assertEqual(event['fields']['date']['value'], '2026-09-22')
        self.assertTrue(event['fields']['date']['needs_review'])
        self.assertEqual(event['fields']['date']['review_reason'], 'ambiguous')
        self.assertEqual(event['fields']['location']['value'], '본관 13층 132병동')
        self.assertEqual(event['times'], [])
        self.assertEqual(plan['instructions'][0]['applies_to'], [event['event_id']])

    def test_server_keeps_unlabeled_date_under_review_even_if_model_confirms_it(self):
        output = admission_output(
            field('2026-09-22', '2026-09-22', ['E3']),
            field('본관 13층 132병동', '본관 13층 132병동', ['E2']),
        )
        date = plan_from((document('admit', UNLABELED_LINES), output))['events'][0]['fields']['date']
        self.assertEqual(date['value'], '2026-09-22')
        self.assertTrue(date['needs_review'])
        self.assertEqual(date['review_reason'], 'ambiguous')

    def test_application_date_is_not_confirmed_as_admission_date(self):
        output = admission_output(
            field('2025-01-31', '2025-01-31', ['E3']),
            field('1동 7층 071병동 간호사실', '1동 7층 071병동 간호사실', ['E1']),
            department=field('이비인후과', '이비인후과', ['E2']),
            times=[{'kind': 'check_in', 'start': '15:00', 'end': None, 'raw_text': '오후 3:00',
                    'evidence_ids': ['E1'], 'status': 'extracted', 'review_reason': None,
                    'candidates': [], 'selection_ids': []}],
        )
        event = plan_from((document('apply', APPLICATION_LINES), output))['events'][0]
        self.assertEqual(event['kind'], 'admission')
        self.assertEqual(event['fields']['date']['value'], '2025-01-31')
        self.assertTrue(event['fields']['date']['needs_review'])
        self.assertEqual(event['fields']['date']['review_reason'], 'ambiguous')
        self.assertEqual([(t['kind'], t['start']) for t in event['times']], [('check_in', '15:00')])

    def test_labeled_admission_date_is_confirmed(self):
        output = admission_output(
            field('2026-09-22', '2026-09-22', ['E2']),
            field('본관 13층 132병동', '본관 13층 132병동', ['E3']),
        )
        date = plan_from((document('labeled', LABELED_LINES), output))['events'][0]['fields']['date']
        self.assertEqual(date['value'], '2026-09-22')
        self.assertFalse(date['needs_review'])

    def test_other_event_kinds_are_not_affected(self):
        plan = plan_from((document(), model_output()))
        self.assertEqual(plan['events'][0]['kind'], 'clinic')
        self.assertFalse(plan['events'][0]['fields']['date']['needs_review'])


if __name__ == '__main__':
    unittest.main()
