from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.plan_builder import build_plan
from server.services.vision import VisionResult
from server.tests.test_evidence_text import item
from server.tests.test_plans import ABSENT, field, model_output
from server.tests.test_time_ranges import checked_time


def event(key, *, kind='clinic', date='2028-03-02', date_ref='E1', name=None, name_ref='E2'):
    return {'event_id': key, 'kind': kind, 'fields': {
        'date': field(date, date, [date_ref]) if date else deepcopy(ABSENT),
        'exam_name': field(name, name, [name_ref]) if name else deepcopy(ABSENT),
        'department': deepcopy(ABSENT), 'location': deepcopy(ABSENT),
    }, 'times': []}


def make_plan(sources, events, instructions=None):
    output = model_output(events=events, instructions=instructions or [], contacts=[])
    result = VisionResult(document_id='roles', output=output, evidence=sources)
    return build_plan(plan_id='roles', results=[result], page_counts=[1], file_ids=[['page']]).model_dump(
        mode='json', exclude_unset=True)


def sources():
    return {
        'E1': item('E1', '진료일: 2028-03-02', [.1, .1, .6, .15]),
        'E2': item('E2', '초음파', [.1, .4, .3, .45]),
        'E3': item('E3', '외래 검사 안내', [.1, .02, .7, .06]),
        'E4': item('E4', '다음 진료: 2028-03-19', [.1, .6, .7, .65]),
    }


class EventRoleTests(unittest.TestCase):
    def test_current_header_does_not_create_extra_visit(self):
        for title in ['외래 검사 안내', '외래 진료 · 검사 안내문', '진료 후 안내']:
            data = sources()
            data['E3'] = replace(data['E3'], text=title)
            plan = make_plan(data, [event('current'), event('next', kind='next_visit',
                             date='2028-03-19', date_ref='E4')])
            self.assertEqual(len(plan['events']), 1)
            self.assertEqual(plan['events'][0]['fields']['date']['value'], '2028-03-19')

    def test_plain_appointment_date_is_not_dropped(self):
        data = sources()
        data['E3'] = replace(data['E3'], text='진료예약증')
        self.assertEqual(len(make_plan(data, [event('a1')])['events']), 1)

    def test_unrelated_page_or_image_cannot_establish_visit_context(self):
        for change in [dict(page=2), dict(source_id='other:page:ocr:line:E3')]:
            data = sources()
            data['E3'] = replace(data['E3'], **change)
            self.assertEqual(len(make_plan(data, [event('a1')])['events']), 1)

    def test_explicit_reservation_citation_overrides_context_header(self):
        data = sources()
        data['E5'] = item('E5', '예약일: 2028-03-02', [.1, .7, .7, .75])
        raw = event('a1')
        raw['fields']['date']['evidence_ids'].append('E5')
        self.assertFalse(make_plan(data, [raw])['events'][0]['fields']['date']['needs_review'])

    def test_separate_appointment_clock_preserves_visit(self):
        data = sources()
        data['E5'] = item('E5', '예약 13:20', [.1, .7, .7, .75])
        raw = event('a1')
        raw['times'] = [dict(kind='appointment', start='13:20', end=None, raw_text='13:20',
                             evidence_ids=['E5'], status='extracted', review_reason=None)]
        self.assertEqual(len(make_plan(data, [raw])['events']), 1)

    def test_current_header_is_not_borrowed_for_exam_or_next_visit(self):
        for kind in ['exam', 'next_visit']:
            plan = make_plan(sources(), [event('a1', kind=kind, name='초음파' if kind=='exam' else None)])
            actual = plan['events'][0]['fields']['date']
            self.assertIsNone(actual['value'])
            self.assertTrue(actual['needs_review'])

    def test_missing_exam_dates_and_each_instruction_link_survive(self):
        data = sources()
        data['E5'] = item('E5', '혈액검사', [.1, .5, .4, .55])
        data['E6'] = item('E6', '8시간 금식', [.5, .5, .8, .55])
        exams = [event('us', kind='exam', date=None, name='초음파'),
                 event('blood', kind='exam', date=None, name='혈액검사', name_ref='E5')]
        instruction = dict(category='fasting', text='8시간 금식', condition=None, applies_to=['blood'],
                           evidence_ids=['E6'], status='extracted', review_reason=None)
        plan = make_plan(data, exams, [instruction])
        self.assertEqual(len(plan['events']), 2)
        for actual in plan['events']:
            self.assertIsNone(actual['fields']['date']['value'])
            self.assertTrue(actual['fields']['date']['needs_review'])
        self.assertEqual(plan['instructions'][0]['applies_to'], [plan['events'][1]['event_id']])

    def test_unselected_missing_or_weak_selection_does_not_confirm_exam(self):
        for state, confidence in [('unselected', .99), ('selected', .2), ('selected', None)]:
            data = sources()
            data['E7'] = replace(item('E7', '', [.06, .4, .09, .45]), kind='selection_mark',
                                 state=state, selection_confidence=confidence)
            raw = event('a1', kind='exam', date=None, name='초음파')
            raw.update(basis='selected_exam', basis_evidence_ids=['E2', 'E7'])
            actual = make_plan(data, [raw])['events'][0]['fields']['exam_name']
            self.assertTrue(actual['needs_review'])
        raw['basis_evidence_ids'] = ['missing']
        self.assertTrue(make_plan(data, [raw])['events'][0]['fields']['exam_name']['needs_review'])

    def test_selected_exam_without_date_is_retained(self):
        data = sources()
        data['E7'] = replace(item('E7', '', [.06, .4, .09, .45]), kind='selection_mark',
                             state='selected', selection_confidence=.99)
        raw = event('a1', kind='exam', date=None, name='초음파')
        raw.update(basis='selected_exam', basis_evidence_ids=['E2', 'E7'])
        actual = make_plan(data, [raw])['events'][0]
        self.assertFalse(actual['fields']['exam_name']['needs_review'])
        self.assertTrue(actual['fields']['date']['needs_review'])
        self.assertNotIn('basis', actual)

    def test_selected_mark_on_another_row_cannot_confirm_exam(self):
        data = sources()
        data['E7'] = replace(item('E7', '', [.06, .7, .09, .75]), kind='selection_mark',
                             state='selected', selection_confidence=.99)
        raw = event('a1', kind='exam', date=None, name='초음파')
        raw.update(basis='selected_exam', basis_evidence_ids=['E2', 'E7'])
        self.assertTrue(make_plan(data, [raw])['events'][0]['fields']['exam_name']['needs_review'])

    def test_same_exam_at_two_visits_keeps_separate_instruction_links(self):
        data = sources()
        data['E2'] = replace(data['E2'], text='혈액검사')
        data['E5'] = item('E5', '혈액검사', [.1, .7, .3, .75])
        data['E6'] = item('E6', '진료 1주일 전', [.4, .7, .8, .75])
        events = [event('today', kind='exam', date=None, name='혈액검사'),
                  event('next', kind='exam', date=None, name='혈액검사', name_ref='E5')]
        instruction = dict(category='other', text='진료 1주일 전', condition=None, applies_to=['next'],
                           evidence_ids=['E6'], status='extracted', review_reason=None)
        plan = make_plan(data, events, [instruction])
        self.assertEqual(len(plan['events']), 2)
        self.assertEqual(plan['instructions'][0]['applies_to'], [plan['events'][1]['event_id']])


class EstimatedTimeTests(unittest.TestCase):
    def test_estimated_clock_is_never_confirmed(self):
        for source in ['검사: 약 17:30경', '대략 17:30', '검사 예상 시각: 17:30', '17:30쯤', '17:30 전후']:
            actual = checked_time(source, '17:30', None)
            self.assertEqual(actual['start'], '17:30')
            self.assertTrue(actual['needs_review'])

    def test_quote_cannot_hide_estimate_in_cited_source(self):
        actual = checked_time('검사: 약 17:30경', '17:30', None, quote='17:30')
        self.assertTrue(actual['needs_review'])

    def test_estimate_elsewhere_does_not_contaminate_appointment(self):
        for source in ['예약 14:00, 검사 약 17:30경', '예약 14:00, 약 3시간 대기', '예약 14:00, 약 복용']:
            self.assertFalse(checked_time(source, '14:00', None, quote='14:00')['needs_review'])

    def test_estimated_range_keeps_endpoints_but_requires_review(self):
        actual = checked_time('오후3시15분~3시30분 경', '15:15', '15:30')
        self.assertEqual((actual['start'], actual['end']), ('15:15', '15:30'))
        self.assertTrue(actual['needs_review'])

    def test_ambiguous_period_remains_unknown_even_when_estimated(self):
        actual = checked_time('오후인지 불명확한 약 3시', '15:00', None)
        self.assertIsNone(actual['start'])
        self.assertTrue(actual['needs_review'])
