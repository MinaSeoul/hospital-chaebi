from dataclasses import replace
import unittest

from server.services.event_validation import guide_document_type
from server.services.evidence_text import name_supported
from server.services.plan_builder import build_plan
from server.services.vision import VisionResult
from server.tests.test_evidence_text import item
from server.tests.test_instruction_context import split_plan
from server.tests.test_instruction_headings import instruction
from server.tests.test_instruction_roles import LEGACY, evidence, event, plan
from server.tests.test_plans import field, model_output


class InstructionRecoveryTests(unittest.TestCase):
    def test_inline_fragments_preserve_written_room_number(self):
        sources = {'E1': item('E1', '핵의학과 안쪽', [.1, .3, .4, .34]),
                   'E2': item('E2', '8', [.42, .29, .46, .35], handwritten=True),
                   'E3': item('E3', '번 검사실', [.48, .3, .7, .34])}
        text = '핵의학과 안쪽 8번 검사실'
        self.assertTrue(name_supported(sources, list(sources), text, text))
        self.assertFalse(name_supported(sources, list(sources), text, text.replace('8', '9')))
        for change in ['gap', 'page', 'intervening', 'cell']:
            changed = dict(sources)
            if change == 'gap': changed['E2'] = replace(changed['E2'], bbox=[.8, .29, .84, .35])
            if change == 'page': changed['E2'] = replace(changed['E2'], page=2)
            if change == 'intervening': changed['E4'] = item('E4', '다른', [.401, .3, .419, .34])
            if change == 'cell': changed['E4'] = item('E4', '8', [.415, .28, .465, .36], kind='table_cell')
            self.assertFalse(name_supported(changed, ['E1', 'E2', 'E3'], text, text), change)

    def test_temporal_heading_is_restored_not_discarded(self):
        for heading in ['진료 전', '진료후', '귀가 후', '▶ 진료 전 해야 할 일']:
            actual = instruction([heading, '접수창구에서 확인하세요.'], '접수창구에서 확인하세요.')
            self.assertFalse(actual['needs_review'])
            self.assertEqual(actual['text'], heading + '\n접수창구에서 확인하세요.')
        actual = instruction(['진료후', '상처가 아문 경우만', '샤워하세요.'], '샤워하세요.')
        self.assertTrue(actual['needs_review'])

    def test_inline_heading_and_repeated_bullets_are_restored_in_full(self):
        for source in ['◆ 주의사항 *** 오전 1시부터 금식하세요.', '•• 오전 1시부터 금식하세요.']:
            actual = instruction([source], '오전 1시부터 금식하세요.')
            self.assertFalse(actual['needs_review'])
            self.assertEqual(actual['text'], source)
            self.assertTrue(instruction([source], '오전 2시부터 금식하세요.')['needs_review'])

    def test_multiple_conditions_must_all_appear_in_source_order(self):
        text = '밤에 아프면 병원에 문의하세요. 주말이면 응급실에 문의하세요.'
        actual = instruction([text], text, condition='밤에 아프면\n주말이면')
        self.assertFalse(actual['needs_review'])
        for condition in ['밤에 아프면\n주말이 아니면', '주말이면\n밤에 아프면']:
            self.assertTrue(instruction([text], text, condition=condition)['needs_review'])

    def test_overlapping_lines_restore_a_paragraph_with_its_exception(self):
        lines = ['물을 마시지 마세요. 단, 소량의 물은', '가능합니다.']
        items = split_plan(lines, ['물을 마시지 마세요.', '단, 소량의 물은 가능합니다.'],
                           refs=[['E1'], ['E1', 'E2']])
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0]['needs_review'])
        self.assertEqual(items[0]['text'], '\n'.join(lines))
        self.assertEqual(len(items[0]['evidence_ids']), 2)
        bad = split_plan(lines, ['물을 마시지 마세요.', '단, 소량의 물도 금지합니다.'],
                         refs=[['E1'], ['E1', 'E2']])
        self.assertTrue(all(row['needs_review'] for row in bad))

    def test_mixed_medical_categories_preserve_full_shared_instruction(self):
        text = '■ 별도 금식은 필요 없으며, 복용 중인 약은 평소대로 드십시오.'
        source = {'E1': item('E1', text, [.1, .2, .8, .3])}
        output = model_output(doc_type='care_guide', events=[], contacts=[], instructions=[
            {'category': category, 'text': part, 'evidence_ids': ['E1'], 'condition': None,
             'applies_to': None, 'status': 'extracted', 'review_reason': None}
            for category, part in [('fasting', '별도 금식은 필요 없으며,'),
                                   ('medication', '복용 중인 약은 평소대로 드십시오.')]])
        actual = build_plan(plan_id='recovery', results=[VisionResult('doc', output, source)],
                            page_counts=[1], file_ids=[['page']]).instructions
        self.assertEqual(len(actual), 1)
        self.assertEqual(actual[0].text, text)
        self.assertEqual(actual[0].category, 'caution')
        self.assertFalse(actual[0].needs_review)

    def test_recovery_keeps_uncertain_reading_and_checkbox_review(self):
        for args in [dict(weak={2: '접수'}), dict(reason='conflict'), dict(mark='unselected')]:
            actual = instruction(['진료후', '접수하세요.'], '접수하세요.', **args)
            self.assertTrue(actual['needs_review'])


class DateContextTests(unittest.TestCase):
    def arguments(self):
        sources = evidence()
        sources['E3'] = item('E3', '2026-12-01 (화)', [.1, .16, .5, .19])
        target = event()
        target['fields']['date'] = field('2026-12-01', '2026-12-01', ['E3'])
        return dict(sources=sources, events=[target], refs=['E3', 'E1', 'E2'])

    def test_verified_target_date_can_be_context_without_losing_evidence(self):
        for context in [LEGACY, ['E1', 'E3']]:
            actual = plan(**self.arguments(), context=context)['instructions'][0]
            self.assertFalse(actual['needs_review'])
            self.assertEqual(len(actual['evidence_ids']), 3)

    def test_wrong_uncertain_or_conditional_date_is_not_removed(self):
        for label in ['2026-12-02 (수)', '2026-12-01부터 금식', '12월 1일', '출력일: 2026-12-01']:
            args = self.arguments()
            args['sources']['E3'] = replace(args['sources']['E3'], text=label)
            self.assertTrue(plan(**args, context=['E1', 'E3'])['instructions'][0]['needs_review'])
        args = self.arguments()
        args['events'][0]['fields']['date'].update(status='needs_review', review_reason='conflict')
        self.assertTrue(plan(**args, context=['E1', 'E3'])['instructions'][0]['needs_review'])

    def test_date_context_cannot_come_from_another_image_or_target(self):
        args = self.arguments()
        args['sources']['E3'] = replace(args['sources']['E3'], page=2)
        self.assertTrue(plan(**args, context=['E1', 'E3'])['instructions'][0]['needs_review'])
        args = self.arguments()
        args['events'][0]['fields']['date']['evidence_ids'] = ['E4']
        args['sources']['E4'] = replace(args['sources']['E3'], short_id='E4')
        self.assertTrue(plan(**args, context=['E1', 'E3'])['instructions'][0]['needs_review'])


class CareClassificationTests(unittest.TestCase):
    def arguments(self):
        sources = {'E1': item('E1', '조직검사 후 유의사항', [.2, .08, .8, .13]),
                   'E2': item('E2', '검사 후 휴식하세요.', [.1, .3, .8, .34])}
        output = model_output(doc_type='preparation_guide', events=[], contacts=[], instructions=[{
            'text': '검사 후 휴식하세요.', 'evidence_ids': ['E2'], 'category': 'caution',
            'applies_to': None, 'condition': None, 'status': 'needs_review', 'review_reason': 'unclear_event_link'}])
        return output, sources

    def test_standalone_aftercare_title_corrects_document_role(self):
        output, sources = self.arguments()
        actual = build_plan(plan_id='care', results=[VisionResult('doc', output, sources)],
                            page_counts=[1], file_ids=[['page']])
        self.assertEqual(actual.document.doc_type, 'care_guide')
        self.assertFalse(actual.instructions[0].needs_review)
        self.assertIsNone(actual.instructions[0].applies_to)

    def test_mixed_preparation_events_and_other_pages_prevent_reclassification(self):
        for change in ['events', 'before', 'page', 'below', 'short']:
            output, sources = self.arguments()
            if change == 'events': output['events'] = [event()]
            if change == 'before': sources['E3'] = item('E3', '검사 전 준비 안내', [.1, .4, .8, .45])
            if change == 'page': sources['E2'] = replace(sources['E2'], page=2)
            if change == 'below': sources['E1'] = replace(sources['E1'], bbox=[.2, .5, .8, .55])
            if change == 'short': sources['E1'] = replace(sources['E1'], text='검사 후')
            self.assertEqual(guide_document_type(output, sources), 'preparation_guide', change)

    def test_uncertain_title_or_instruction_keeps_review(self):
        for changes in [dict(handwritten=True), dict(low_confidence_words=['후']), dict(input_needs_review=True)]:
            output, sources = self.arguments()
            sources['E1'] = replace(sources['E1'], **changes)
            self.assertEqual(guide_document_type(output, sources), 'preparation_guide')
        output, sources = self.arguments()
        output['instructions'][0]['review_reason'] = 'conflict'
        actual = build_plan(plan_id='care', results=[VisionResult('doc', output, sources)],
                            page_counts=[1], file_ids=[['page']])
        self.assertEqual(actual.instructions[0].review_reason, 'conflict')
