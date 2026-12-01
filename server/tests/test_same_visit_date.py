from dataclasses import replace
import unittest

from server.services.event_validation import same_visit_date
from server.services.interpretation_validation import EvidenceContext, check_event
from server.tests.test_evidence_text import item


class SameVisitDateTests(unittest.TestCase):
    def setUp(self):
        self.evidence = {
            'H': item('H', '진료일자: 2026/12/03 08:55', [.5,.1,.9,.15]),
            'S': item('S', '진료 당일 검사', [.1,.3,.2,.5]),
            'N': item('N', '공복혈액검사', [.25,.35,.4,.4]),
            'F': item('F', '공복혈액검사', [.6,.35,.8,.4]),
        }
        self.evidence['S'] = replace(self.evidence['S'], kind='table_cell', source_id='doc:p:table:1:cell:0')
        self.evidence['N'] = replace(self.evidence['N'], kind='table_cell', source_id='doc:p:table:1:cell:1')
        self.evidence['F'] = replace(self.evidence['F'], kind='table_cell', source_id='doc:p:table:2:cell:1')
        self.evidence['H'] = replace(self.evidence['H'], source_id='doc:p:line:1')
        self.event = dict(kind='exam', basis='reservation', basis_evidence_ids=['S','N'], fields={
            'date':dict(value=None,status='needs_review',review_reason='incomplete',evidence_ids=[]),
            'exam_name':dict(value='공복혈액검사', raw_text='공복혈액검사', status='extracted', evidence_ids=['N']),
        }, times=[])

    def test_current_day_row_uses_only_full_current_visit_date(self):
        self.evidence.pop('F')
        proof = same_visit_date(self.evidence, self.event)
        self.assertEqual(proof['value'], '2026-12-03')
        result = check_event(EvidenceContext(self.evidence), self.event, path='events.0')
        self.assertEqual(result['fields']['date']['value'], '2026-12-03')
        self.assertFalse(result['fields']['date']['needs_review'])
        self.assertEqual(result['times'], [])

    def test_date_is_not_inferred_from_partial_header_or_conflicting_date(self):
        self.evidence['H'].text = '진료일자: 12월3일'
        self.assertIsNone(same_visit_date(self.evidence, self.event))
        self.evidence['H'].text = '진료일자: 2026/12/03'
        self.event['fields']['date']['value'] = '2027-01-14'
        self.assertIsNone(same_visit_date(self.evidence, self.event))

    def test_next_visit_or_other_row_does_not_inherit_date(self):
        self.event['fields']['exam_name']['evidence_ids'] = ['F']
        self.assertIsNone(same_visit_date(self.evidence, self.event))
        self.event['fields']['exam_name']['evidence_ids'] = ['N']
        self.evidence['S'].text = '다음 검사'
        self.assertIsNone(same_visit_date(self.evidence, self.event))
        self.evidence['S'].text = '진료 당일 검사'
        self.evidence['N'].bbox = [.25,.6,.4,.65]
        self.assertIsNone(same_visit_date(self.evidence, self.event))

    def test_source_uncertainty_and_other_page_are_not_resolved(self):
        for changes in [dict(low_confidence_words=['03']),dict(input_needs_review=True),dict(handwritten=True),dict(page=2)]:
            evidence = {**self.evidence, 'H': replace(self.evidence['H'], **changes)}
            self.assertIsNone(same_visit_date(evidence, self.event))
