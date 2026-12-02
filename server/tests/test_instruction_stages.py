from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.instruction_preparation import prepare_instructions
from server.services.interpretation_validation import EvidenceContext
from server.services.instruction_presentation import distinct_instructions
from server.tests.test_evidence_text import item
from server.tests.test_event_roles import event, make_plan


def fixture():
    sources = {'D': item('D','2028-03-02',[.1,.05,.5,.09]),
               'N': item('N','MRI',[.1,.1,.4,.15]),
               'C': item('C','CT',[.1,.2,.4,.25]),
               'B': item('B','예약증을 지참하세요.',[.1,.3,.8,.35])}
    events = [event('mri', kind='exam', name='MRI', name_ref='N', date_ref='D'),
              event('ct', kind='exam', name='CT', name_ref='C', date_ref='D')]
    raw = dict(text=sources['B'].text, condition=None, category='bring', applies_to=['mri'],
               body_evidence_ids=['B'], condition_evidence_ids=[], context_evidence_ids=['N'],
               selection_evidence_ids=[], evidence_ids=['B','N'], status='extracted', review_reason=None)
    return sources, events, raw


class InstructionStageTests(unittest.TestCase):
    def test_body_and_target_role_swap_is_repaired_without_changing_text_or_link(self):
        sources, events, raw = fixture()
        raw.update(body_evidence_ids=['N'], context_evidence_ids=['B'])
        before = deepcopy(raw)
        prepared = prepare_instructions(EvidenceContext(sources), [raw], events)[0]
        self.assertTrue(prepared.content_verified)
        self.assertEqual(prepared.raw['body_evidence_ids'], ['B'])
        self.assertEqual(prepared.raw['context_evidence_ids'], ['N'])
        self.assertEqual(raw, before)
        guide = make_plan(sources, events, [raw])['instructions'][0]
        self.assertFalse(guide['needs_review'])
        self.assertEqual(guide['applies_to'], ['a1'])

    def test_citation_repair_does_not_borrow_uncited_text_or_remove_conditions(self):
        for change in ['uncited', 'other_page', 'negation', 'condition']:
            sources, events, raw = fixture()
            raw.update(body_evidence_ids=['N'], context_evidence_ids=['B'])
            if change == 'uncited':
                sources['U'] = replace(sources['B'], short_id='U')
                sources['B'] = replace(sources['B'], text='다른 안내')
            elif change == 'other_page':
                sources['B'] = replace(sources['B'], page=2)
            elif change == 'negation':
                raw['text'] = '예약증을 지참하지 마세요.'
            else:
                sources['B'] = replace(sources['B'], text='MRI 대상자는 예약증을 지참하세요.')
            with self.subTest(change=change):
                guide = make_plan(sources, events, [raw])['instructions'][0]
                self.assertIsNotNone(guide['review_details']['content'])

    def test_verified_content_with_unresolved_target_only_requires_link(self):
        sources, events, raw = fixture()
        for target in ['missing', 'ct']:
            raw['applies_to'] = [target]
            guide = make_plan(sources,events,[raw])['instructions'][0]
            self.assertEqual(guide['text'],sources['B'].text)
            self.assertEqual(guide['review_details'],{'content':None,'linking':'unclear_event_link'})
            self.assertIsNone(guide['applies_to'])
            self.assertEqual(guide['review_reason'],'unclear_event_link')

    def test_all_four_content_and_link_states(self):
        for weak in [False,True]:
            for unknown in [False,True]:
                with self.subTest(weak=weak, unknown=unknown):
                    sources, events, raw = fixture()
                    if weak: sources['B'] = replace(sources['B'], low_confidence_words=['예약증'])
                    if unknown: raw['applies_to'] = ['missing']
                    guide = make_plan(sources,events,[raw])['instructions'][0]
                    self.assertEqual(guide['review_details'],{
                        'content':'low_confidence' if weak else None,
                        'linking':'unclear_event_link' if unknown else None})
                    self.assertEqual(guide['needs_review'],weak or unknown)
                    self.assertEqual(guide['applies_to'],None if unknown else ['a1'])

    def test_context_word_score_does_not_taint_correct_body(self):
        sources, events, raw = fixture()
        sources['N'] = replace(sources['N'], low_confidence_words=['MRI'])
        plan = make_plan(sources,events,[raw])
        self.assertTrue(plan['events'][0]['fields']['exam_name']['needs_review'])
        self.assertIsNone(plan['instructions'][0]['review_details']['content'])

    def test_conditions_cannot_be_hidden_as_target_context(self):
        sources, events, raw = fixture()
        sources['X'] = item('X','소아 제외',[.1,.4,.6,.45])
        raw.update(context_evidence_ids=['N','X'],evidence_ids=['B','N','X'],applies_to=['missing'])
        guide = make_plan(sources,events,[raw])['instructions'][0]
        self.assertIsNotNone(guide['review_details']['content'])

    def test_unverified_source_role_does_not_invent_a_target_conflict(self):
        sources, events, raw = fixture()
        sources['X'] = item('X','소아 제외',[.1,.4,.6,.45])
        raw.update(context_evidence_ids=['N','X'],evidence_ids=['B','N','X'])
        guide = make_plan(sources,events,[raw])['instructions'][0]
        self.assertIsNotNone(guide['review_details']['content'])
        self.assertIsNone(guide['review_details']['linking'])
        self.assertEqual(guide['applies_to'],['a1'])

    def test_changed_numbers_and_negation_remain_content_errors(self):
        for original, changed in [('8시간 금식하세요.','4시간 금식하세요.'),
                                  ('물을 마시지 마세요.','물을 마셔도 됩니다.')]:
            sources, events, raw = fixture()
            sources['B'] = replace(sources['B'],text=original)
            raw.update(text=changed,applies_to=['missing'])
            guide = make_plan(sources,events,[raw])['instructions'][0]
            self.assertIsNotNone(guide['review_details']['content'])
            self.assertEqual(guide['review_details']['linking'],'unclear_event_link')

    def test_other_image_target_label_is_not_valid_content_context(self):
        sources, events, raw = fixture()
        sources['N'] = replace(sources['N'],source_id='another:page:ocr:line:N')
        raw['applies_to'] = ['missing']
        self.assertIsNotNone(make_plan(sources,events,[raw])['instructions'][0]['review_details']['content'])

    def test_preparation_does_not_mutate_original_response(self):
        sources, events, raw = fixture()
        before = deepcopy(raw)
        prepared = prepare_instructions(EvidenceContext(sources),[raw],events)
        self.assertEqual(raw,before)
        repeated = prepare_instructions(EvidenceContext(sources),[prepared[0].raw],events)
        self.assertEqual(prepared,repeated)

    def test_duplicate_instructions_preserve_both_review_dimensions(self):
        sources, events, raw = fixture()
        base = make_plan(sources,events,[raw])['instructions'][0]
        reading = {**base, 'needs_review':True,'status':'needs_review','review_reason':'low_confidence',
                   'review_details':{'content':'low_confidence','linking':None}}
        linking = {**base, 'needs_review':True,'status':'needs_review','review_reason':'unclear_event_link',
                   'review_details':{'content':None,'linking':'unclear_event_link'}}
        for pair in [(reading,linking),(linking,reading)]:
            result = distinct_instructions(deepcopy(list(pair)))
            self.assertEqual(len(result),1)
            self.assertEqual(result[0]['review_details'],{'content':'low_confidence','linking':'unclear_event_link'})

    def test_general_guide_does_not_create_an_event_for_linking(self):
        sources, _, raw = fixture()
        raw.update(applies_to=None,context_evidence_ids=[],evidence_ids=['B'],review_reason='unclear_event_link')
        plan = make_plan(sources,[],[raw])
        self.assertEqual(plan['events'],[])
        self.assertEqual(plan['instructions'][0]['review_details'],{'content':None,'linking':'unclear_event_link'})
