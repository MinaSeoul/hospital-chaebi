from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.instruction_preparation import prepare_instructions
from server.services.instruction_validation import neutral_instruction_heading
from server.services.interpretation_validation import EvidenceContext
from server.services.plan_builder import build_plan
from server.services.vision import VisionResult
from server.services.visual_reading import apply_transcripts
from server.tests.test_evidence_text import item
from server.tests.test_instruction_roles import event
from server.tests.test_plans import model_output


BODY = '검사 전에 검사비를 수납하세요.'


def fixture():
    sources = {
        'H': item('H', '▶ 예약된 검사', [.1, .2, .35, .24]),
        'B': item('B', BODY, [.6, .2, .9, .24]),
        'N': item('N', '초음파', [.4, .3, .7, .34]),
    }
    events = [event(name='초음파', ids=['N'])]
    events[0]['fields']['exam_name']['selection_ids'] = []
    raw = dict(text=BODY, category='other', applies_to=['a1'], condition=None,
               body_evidence_ids=['B'], condition_evidence_ids=[], context_evidence_ids=['H', 'N'],
               selection_evidence_ids=[], selection_ids=[], evidence_ids=['B', 'H', 'N'],
               status='extracted', review_reason=None)
    return sources, events, raw


def make(sources, events, raw, *, selections=(), pages=(1,)):
    output = model_output(events=events, instructions=[raw], contacts=[], selections=list(selections))
    return build_plan('neutral', [VisionResult('doc', output, sources, image_pages=list(pages))],
                      [1], [['page']]).instructions[0]


class NeutralInstructionContextTests(unittest.TestCase):
    def test_complete_body_and_exam_can_include_a_neutral_section_label(self):
        sources, events, raw = fixture()
        before = deepcopy((sources, events, raw))
        for label in ['▶ 예약된 검사', '준비사항', '[주의사항]']:
            sources['H'] = replace(sources['H'], text=label)
            guide = make(sources, events, raw)
            self.assertFalse(guide.needs_review, label)
            self.assertEqual(guide.text, BODY)
            self.assertEqual(guide.applies_to, ['a1'])
            self.assertEqual(len(guide.evidence_ids), 3)
        sources['H'] = before[0]['H']
        self.assertEqual((sources, events, raw), before)

    def test_global_verified_list_marker_does_not_have_to_be_an_instruction_choice(self):
        sources, events, raw = fixture()
        marker = dict(id='S1', role='list_marker', state='not_applicable', target_text='예약된 검사',
                      evidence_ids=['H'], group_id=None, cardinality='none')
        self.assertFalse(make(sources, events, raw, selections=[marker]).needs_review)

    def test_neutral_label_cannot_supply_a_missing_or_different_target(self):
        sources, events, raw = fixture()
        for target in ['missing', 'other']:
            changed = {**raw, 'applies_to': [target]}
            guide = make(sources, events, changed)
            self.assertEqual(guide.review_details.content, None)
            self.assertEqual(guide.review_details.linking, 'unclear_event_link')
            self.assertIsNone(guide.applies_to)
        raw.update(context_evidence_ids=['H'], evidence_ids=['B', 'H'])
        guide = make(sources, events, raw)
        self.assertIsNone(guide.review_details.content)
        self.assertEqual(guide.review_details.linking, 'unclear_event_link')
        self.assertIsNone(guide.applies_to)

    def test_neutral_label_is_not_an_exam_name_anchor_even_if_model_calls_it_one(self):
        sources, events, raw = fixture()
        events[0] = event(name='예약된 검사', ids=['H'])
        events[0]['fields']['exam_name']['selection_ids'] = []
        raw.update(context_evidence_ids=['H'], evidence_ids=['B', 'H'])
        checker = EvidenceContext(sources, selections=[], image_pages=[1])
        self.assertFalse(checker.instruction_context(raw, events)[1])
        self.assertTrue(checker.instruction_source_context(raw, events)[1])
        self.assertEqual(make(sources, events, raw).review_details.linking, 'unclear_event_link')

    def test_phase_condition_negation_and_ambiguous_labels_are_not_neutral(self):
        for label in ['진료 전', '귀가 후', '오늘 진료 후 가실 곳', '식이', '목욕',
                      '검사 후 주의사항', '예약된 검사 (소아만)', '예약된 검사가 아닌 경우',
                      '예약된 검사 금지', '예약된 검사 또는 진료', '[예약된 검사)']:
            with self.subTest(label=label):
                sources, events, raw = fixture()
                sources['H'] = replace(sources['H'], text=label)
                self.assertFalse(neutral_instruction_heading(label))
                self.assertIsNotNone(make(sources, events, raw).review_details.content)

    def test_unclear_handwritten_unlocated_and_other_image_headers_are_not_context(self):
        for changes in [dict(low_confidence_words=['예약된']), dict(handwritten=True),
                        dict(input_needs_review=True), dict(bbox=None), dict(page=2),
                        dict(source_id='other:page:ocr:line:H')]:
            with self.subTest(changes=changes):
                sources, events, raw = fixture()
                sources['H'] = replace(sources['H'], **changes)
                self.assertIsNotNone(make(sources, events, raw).review_details.content)
        sources, events, raw = fixture()
        self.assertIsNotNone(make(sources, events, raw, pages=()).review_details.content)

    def test_uncertain_or_disagreeing_header_rereading_is_not_discarded(self):
        for status, transcript in [('uncertain', ''), ('clear', '검사 후 주의사항')]:
            sources, events, raw = fixture()
            apply_transcripts(sources, [sources['H']], {'lines': [dict(id='H', status=status, text=transcript)]})
            self.assertIsNotNone(make(sources, events, raw).review_details.content)

    def test_choices_and_unclear_mark_roles_cannot_be_treated_as_neutral(self):
        for state in ['selected', 'unselected', 'unclear']:
            sources, events, raw = fixture()
            choice = dict(id='S1', role='choice', state=state, target_text='예약된 검사',
                          evidence_ids=['H'], group_id='g', cardinality='single')
            self.assertIsNotNone(make(sources, events, raw, selections=[choice]).review_details.content)
        for label in ['□ 예약된 검사', '■ 예약된 검사', ':selected: 예약된 검사']:
            sources, events, raw = fixture()
            sources['H'] = replace(sources['H'], text=label)
            self.assertIsNotNone(make(sources, events, raw).review_details.content)

    def test_short_label_cannot_hide_a_condition_in_its_containing_cell(self):
        sources, events, raw = fixture()
        sources['C'] = item('C', '▶ 예약된 검사 소아 제외', [.09, .19, .36, .25], kind='table_cell')
        self.assertIsNotNone(make(sources, events, raw).review_details.content)

    def test_body_differences_remain_content_errors_after_neutral_context_validation(self):
        for changed in ['검사 후에 검사비를 수납하세요.', '검사 전에 검사비를 수납하지 마세요.',
                        '검사 2시간 전에 검사비를 수납하세요.']:
            sources, events, raw = fixture()
            raw['text'] = changed
            self.assertIsNotNone(make(sources, events, raw).review_details.content)
        sources, events, raw = fixture()
        checker = EvidenceContext(sources, selections=[], image_pages=[1])
        prepared = prepare_instructions(checker, [raw], events)
        self.assertTrue(prepared[0].content_verified)
        self.assertEqual(prepared, prepare_instructions(checker, [prepared[0].raw], events))


if __name__ == '__main__':
    unittest.main()
