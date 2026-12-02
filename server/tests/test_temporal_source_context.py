from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.evidence_validation import temporal_label_context
from server.services.plan_builder import build_plan
from server.services.vision import VisionResult
from server.tests.test_instruction_stages import fixture
from server.tests.test_plans import model_output


def reservation():
    sources, events, raw = fixture()
    event = events[0]
    event.update(basis='reservation', basis_evidence_ids=['D', 'N'])
    sources['D'] = replace(sources['D'], text='1월14일 8시 40분', handwritten=True)
    event['fields']['date'] = dict(value=None, raw_text='1월14일', evidence_ids=['D'],
                                  status='needs_review', review_reason='incomplete', candidates=[], selection_ids=[])
    event['times'] = [dict(kind='appointment', start=None, end=None, raw_text='8시 40분',
                          evidence_ids=['D'], status='needs_review', review_reason='ambiguous',
                          candidates=[], selection_ids=[])]
    raw.update(context_evidence_ids=['D'], evidence_ids=['B','D'], selection_ids=[])
    return sources, event, raw


def make(sources, event, raw, *, selections=()):
    result = VisionResult('doc', model_output(events=[event], instructions=[raw], contacts=[],
                                            selections=list(selections)), sources, image_pages=[1])
    return build_plan('plan', [result], [1], [['page']]).model_dump(mode='json', exclude_unset=True)


class TemporalSourceContextTests(unittest.TestCase):
    def test_missing_year_and_period_do_not_invalidate_a_guide_for_that_reservation(self):
        sources, event, raw = reservation()
        snapshot = deepcopy((sources, event, raw))
        plan = make(sources, event, raw)
        self.assertEqual((sources, event, raw), snapshot)
        self.assertIsNone(plan['events'][0]['fields']['date']['value'])
        self.assertEqual(plan['events'][0]['fields']['date']['review_reason'], 'incomplete')
        self.assertIsNone(plan['events'][0]['times'][0]['start'])
        self.assertTrue(plan['events'][0]['times'][0]['needs_review'])
        self.assertEqual(plan['instructions'][0]['applies_to'], ['a1'])
        self.assertFalse(plan['instructions'][0]['needs_review'])

    def test_conditions_durations_operating_hours_and_choices_cannot_be_hidden(self):
        for source in ['1월14일 8시 40분 소아 제외', '1월14일 8시간 금식', '운영시간 8시 40분',
                       '1월14일 8시 40분 또는 9시 40분', '1월14일 8시 40분 복용하지 마세요']:
            sources, event, raw = reservation()
            sources['D'] = replace(sources['D'], text=source)
            self.assertIsNotNone(make(sources, event, raw)['instructions'][0]['review_details']['content'], source)

    def test_source_must_belong_to_the_same_reservation_and_image(self):
        for mode in ['not_reservation', 'missing_basis', 'other_image', 'wrong_quote', 'partial_page', 'conflict']:
            sources, event, raw = reservation()
            if mode == 'not_reservation': event['basis'] = 'selected_exam'
            if mode == 'missing_basis': event['basis_evidence_ids'] = ['N']
            if mode == 'other_image': sources['D'] = replace(sources['D'], source_id='other:line:D')
            if mode == 'wrong_quote': event['times'][0]['raw_text'] = '9시 40분'
            if mode == 'partial_page': sources['D'].input_needs_review = True
            if mode == 'conflict': event['times'][0]['review_reason'] = 'conflict'
            self.assertTrue(make(sources, event, raw)['instructions'][0]['needs_review'], mode)

    def test_selection_and_body_negation_are_still_checked(self):
        sources, event, raw = reservation()
        selection = dict(id='S1', role='choice', state='unselected', group_id='G1', cardinality='single',
                         evidence_ids=['D'], target_text='1월14일 8시 40분')
        self.assertTrue(make(sources, event, raw, selections=[selection])['instructions'][0]['needs_review'])
        sources['B'] = replace(sources['B'], text='검사 전에 물을 마시지 마세요.')
        raw.update(text='검사 전에 물을 마셔도 됩니다.', category='fasting')
        self.assertIsNotNone(make(sources, event, raw)['instructions'][0]['review_details']['content'])

    def test_label_classification_never_normalizes_values(self):
        for text, dates, clocks in [('1월14일 8시40분', ['1월14일'], ['8시40분']),
                                    ('예약일: 2028-03-02', ['2028-03-02'], []),
                                    ('1월 14일 (화) 08:40', ['1월14일'], ['08:40']),
                                    ('8시 40분', [], ['8시 40분'])]:
            self.assertTrue(temporal_label_context(text, dates, clocks), text)
        for text, dates, clocks in [('2월 30일', ['2월 30일'], []), ('2028-02-30', ['2028-02-30'], []),
                                    ('29:00', [], ['29:00']), ('8시간', [], ['8시간']),
                                    ('4시간 전', [], ['4시간 전']), ('1월14일 금식', ['1월14일'], []),
                                    ('2028-01-14', ['01-14'], []), ('1월14일 9시', ['1월14일'], ['8시'])]:
            self.assertFalse(temporal_label_context(text, dates, clocks), text)


if __name__ == '__main__':
    unittest.main()
