from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.plan_builder import build_plan
from server.services.vision import VisionResult
from server.tests.test_evidence_text import item
from server.tests.test_instruction_citations import fixture, build, BODY
from server.tests.test_plans import field, model_output


class PreparationSourceTests(unittest.TestCase):
    def test_exam_and_location_can_share_a_context_line(self):
        sources, raw, events = fixture()
        sources['E1'] = replace(sources['E1'], text='MRI 예약. 본관 2층')
        events[0]['fields']['location'] = field('본관 2층', '본관 2층', ['E1'])
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)
        for tail in ['단, 소아만', '물은 금지', '오전 검사', '조영제 미사용']:
            sources['E1'] = replace(sources['E1'], text='MRI 예약. 본관 2층 ' + tail)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, tail)

    def test_wrapped_location_component_keeps_full_context_checks(self):
        sources, raw, events = fixture()
        sources['E1'] = replace(sources['E1'], text='MRI 예약. 본관 2층')
        sources['E3'] = item('E3', '영상의학과', [.1, .145, .8, .18])
        events[0]['fields']['location'] = field('본관 2층 영상의학과', '본관 2층\n영상의학과', ['E1','E3'])
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)
        sources['E1'] = replace(sources['E1'], text='MRI 예약. 별관 2층')
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_sender_intro_is_restored_without_dropping_instruction_or_condition(self):
        sources, raw, events = fixture()
        intro = '가상병원내시경실입니다. '
        sources['E2'] = replace(sources['E2'], text=intro + BODY)
        result = build(sources, raw, events).instructions[0]
        self.assertFalse(result.needs_review)
        self.assertEqual(result.text, intro + BODY)
        for source in ['소아인 경우 ' + BODY, '단, 물은 마시지 마세요. ' + BODY,
                       intro + BODY + ' 단, 소아는 제외합니다.']:
            sources['E2'] = replace(sources['E2'], text=source)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, source)

    @staticmethod
    def location_input():
        sources = {
            'E1': item('E1', '[본관3층] 검사실', [.6,.1,.8,.14]),
            'E2': item('E2', '방광경검사', [.1,.3,.6,.34]),
            'E3': item('E3', '[예약일시] 2026-12-10 11:00 처치대기실', [.1,.35,.8,.39]),
        }
        output = model_output(events=[dict(event_id='a1', kind='exam', fields={
            'date': field('2026-12-10', '2026-12-10', ['E3']),
            'exam_name': field('방광경검사', '방광경검사', ['E2']),
            'location': field('본관3층 처치대기실', '[본관3층]\n처치대기실', ['E1','E3']),
        }, times=[])], instructions=[], contacts=[])
        return sources, output

    @staticmethod
    def location_result(sources, output):
        return build_plan('location', [VisionResult('doc', output, sources)], [1], [['page']]).events[0].fields.location

    def test_unique_floor_header_and_reservation_line_support_location(self):
        sources, output = self.location_input()
        before = deepcopy((sources, output))
        result = self.location_result(sources, output)
        self.assertFalse(result.needs_review)
        self.assertEqual(result.value, '본관3층 처치대기실')
        self.assertEqual((sources, output), before)

    def test_other_page_alternative_floor_or_unanchored_room_cannot_supply_location(self):
        for change in [dict(page=2), dict(source_id='other:page:line:E1'), dict(bbox=None), dict(input_needs_review=True)]:
            sources, output = self.location_input()
            sources['E1'] = replace(sources['E1'], **change)
            self.assertTrue(self.location_result(sources, output).needs_review, change)
        sources, output = self.location_input()
        sources['E4'] = item('E4', '[별관2층] 다른 검사', [.1,.2,.8,.24])
        self.assertTrue(self.location_result(sources, output).needs_review)
        sources, output = self.location_input()
        output['events'][0]['fields'].pop('date')
        self.assertTrue(self.location_result(sources, output).needs_review)

    def test_real_location_uncertainty_is_preserved(self):
        for key, word in [('E1','3층'), ('E3','처치')]:
            sources, output = self.location_input()
            sources[key] = replace(sources[key], low_confidence_words=[word])
            self.assertTrue(self.location_result(sources, output).needs_review)

    def test_image_backed_scores_are_advisory_but_unclear_selection_is_not(self):
        text = '↓ 안내문을 지참하세요.'
        for text, role, weak, handwritten, expected in [
            (text, 'list_marker', ['↓'], False, False),
            # A verified exact image quote keeps an ordinary word's score diagnostic.
            (text, 'list_marker', ['↓', '지참'], False, False),
            (text, 'list_marker', ['↓'], True, False),
            (text, 'unclear', ['↓'], False, True),
            (text, 'emphasis', ['↓'], False, False),
            ('↓ 안내문을 2장 지참하세요.', 'list_marker', ['2장'], False, False),
            ('↓ 안내문을 지참하지 마세요.', 'list_marker', ['마세요'], False, False),
            ('수치 ↓ 감소하면 문의하세요.', 'emphasis', ['↓'], False, False),
        ]:
            sources = {'E1': replace(item('E1', text, [.1,.2,.7,.25]),
                                     low_confidence_words=weak, handwritten=handwritten)}
            raw = dict(category='bring', text=text, condition=None, applies_to=None,
                       evidence_ids=['E1'], selection_ids=['S1'], status='extracted', review_reason=None)
            observation = dict(id='S1', role=role, state='unclear' if role == 'unclear' else 'not_applicable',
                               target_text=text, evidence_ids=['E1'], group_id=None, cardinality='none')
            output = model_output(events=[], instructions=[raw], contacts=[], selections=[observation])
            for images in ([1], []):
                value = VisionResult('doc', output, sources, image_pages=images)
                plan = build_plan('decorations', [value], [1], [['page']])
                with self.subTest(text=text, role=role, weak=weak, images=images):
                    self.assertEqual(plan.instructions[0].needs_review, expected or not images)
                    self.assertEqual(sources['E1'].low_confidence_words, weak)

    def test_numbers_and_body_arrows_are_not_decoration(self):
        from server.services.reading_uncertainty import presentation_token
        for text, token in [('1 회 복용하세요.', '1'), ('수치 ↓ 감소하면 문의하세요.', '↓'), ('↓50mg', '↓')]:
            self.assertFalse(presentation_token(item('E1', text, [.1,.2,.7,.25]), token, visual=True))


if __name__ == '__main__':
    unittest.main()
