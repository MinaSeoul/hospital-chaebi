from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.plan_builder import build_plan
from server.services.vision import OUTPUT_SCHEMA, VisionResult
from server.tests.test_evidence_text import item, table_evidence, checked_instruction, FIRST, SECOND
from server.tests.test_plans import ABSENT, field, model_output


BODY = '검사 전에 수납하세요.'
LEGACY = object()


def event(key='a1', name='MRI', ids=None):
    return {'event_id': key, 'kind': 'exam', 'fields': {
        'date': deepcopy(ABSENT), 'department': deepcopy(ABSENT), 'location': deepcopy(ABSENT),
        'exam_name': field(name, name, ids or ['E1']),
    }, 'times': []}


def evidence():
    return {'E1': item('E1', 'MRI', [.1, .1, .3, .15]),
            'E2': item('E2', BODY, [.1, .3, .8, .35])}


def plan(*, refs=None, context=LEGACY, sources=None, events=None, scope=None,
         text=BODY, condition=None, reason=None):
    instruction = {'text': text, 'category': 'other', 'evidence_ids': refs or ['E1', 'E2'],
                   'applies_to': ['a1'] if scope is None else scope, 'condition': condition,
                   'status': 'needs_review' if reason else 'extracted', 'review_reason': reason}
    if context is not LEGACY:
        instruction['context_evidence_ids'] = context
    output = model_output(events=[event()] if events is None else events,
                          instructions=[instruction], contacts=[])
    result = VisionResult(document_id='doc', output=output, evidence=sources or evidence(), usage={})
    return build_plan(plan_id='roles', results=[result], page_counts=[1], file_ids=[['page']]).model_dump(
        mode='json', exclude_unset=True)


class InstructionRoleTests(unittest.TestCase):
    def test_target_exam_is_separate_from_body_with_both_formats(self):
        for context in [LEGACY, ['E1']]:
            result = plan(context=context)
            instruction = result['instructions'][0]
            self.assertFalse(instruction['needs_review'])
            self.assertEqual(instruction['text'], BODY)
            self.assertEqual(len(instruction['evidence_ids']), 2)
            self.assertEqual(instruction['applies_to'], [result['events'][0]['event_id']])
            self.assertNotIn('context_evidence_ids', instruction)

    def test_full_quote_is_preserved_when_target_already_in_text(self):
        result = plan(text='MRI\n' + BODY, context=['E1'])['instructions'][0]
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], 'MRI\n' + BODY)

    def test_field_label_is_allowed_but_extra_body_text_is_not(self):
        for label in ['검 사 명 : MRI', '검사항목： MRI']:
            sources = evidence()
            sources['E1'] = replace(sources['E1'], text=label)
            self.assertFalse(plan(sources=sources, context=['E1'])['instructions'][0]['needs_review'])
        for label in ['검사명: MRI (금식 필요 없음)', '검사명: MRI\n단, 물은 금지', '금식: MRI']:
            sources = evidence()
            sources['E1'] = replace(sources['E1'], text=label)
            self.assertTrue(plan(sources=sources, context=['E1'])['instructions'][0]['needs_review'])

    def test_wrapped_exam_requires_every_adjacent_name_line(self):
        sources = evidence()
        sources['E1'] = replace(sources['E1'], text='Brain MR', bbox=[.1, .1, .5, .12])
        sources['E3'] = item('E3', 'I (enhance)', [.1, .122, .5, .142])
        args = dict(sources=sources, refs=['E1', 'E3', 'E2'],
                    events=[event(name='Brain MRI (enhance)', ids=['E1', 'E3'])])
        self.assertFalse(plan(**args, context=['E1', 'E3'])['instructions'][0]['needs_review'])
        self.assertTrue(plan(**args, context=['E1'])['instructions'][0]['needs_review'])
        sources['E3'] = replace(sources['E3'], bbox=[.6, .122, .9, .142])
        self.assertTrue(plan(**args, context=['E1', 'E3'])['instructions'][0]['needs_review'])

    def test_explicit_empty_context_does_not_infer_roles(self):
        self.assertTrue(plan(context=[])['instructions'][0]['needs_review'])

    def test_unknown_duplicate_null_or_non_list_context_is_rejected(self):
        for context in [['unknown'], ['E1', 'E1'], None, 'E1', [1]]:
            with self.subTest(context=context):
                self.assertTrue(plan(context=context)['instructions'][0]['needs_review'])

    def test_context_must_be_in_union_and_cited_by_target(self):
        self.assertTrue(plan(refs=['E2'], context=['E1'])['instructions'][0]['needs_review'])
        sources = evidence()
        sources['E3'] = item('E3', 'MRI', [.1, .5, .3, .55])
        self.assertTrue(plan(sources=sources, refs=['E3', 'E2'], context=['E3'])['instructions'][0]['needs_review'])

    def test_another_exam_cannot_supply_context(self):
        sources = evidence()
        sources['E3'] = item('E3', 'CT', [.1, .5, .3, .55])
        result = plan(sources=sources, events=[event('a1'), event('a2', 'CT', ['E3'])],
                      refs=['E3', 'E2'], context=['E3'])
        self.assertTrue(result['instructions'][0]['needs_review'])

    def test_other_page_image_or_missing_frame_is_not_context(self):
        for change in [dict(page=2), dict(source_id='other:page:ocr:line:E1'), dict(source_id='E1')]:
            sources = evidence()
            sources['E1'] = replace(sources['E1'], **change)
            for context in [LEGACY, ['E1']]:
                self.assertTrue(plan(sources=sources, context=context)['instructions'][0]['needs_review'])

    def test_low_confidence_or_model_uncertain_exam_stays_reviewable(self):
        sources = evidence()
        sources['E1'] = replace(sources['E1'], low_confidence_words=['MRI'])
        self.assertTrue(plan(sources=sources, context=['E1'])['instructions'][0]['needs_review'])
        target = event()
        target['fields']['exam_name'].update(status='needs_review', review_reason='ambiguous')
        self.assertTrue(plan(events=[target], context=['E1'])['instructions'][0]['needs_review'])

    def test_every_target_needs_its_own_verified_context(self):
        sources = evidence()
        sources['E3'] = item('E3', 'CT', [.1, .5, .3, .55])
        events = [event(), event('a2', 'CT', ['E3'])]
        args = dict(sources=sources, events=events, scope=['a1', 'a2'], refs=['E1', 'E3', 'E2'])
        self.assertFalse(plan(**args, context=['E1', 'E3'])['instructions'][0]['needs_review'])
        self.assertTrue(plan(**args, context=['E1'])['instructions'][0]['needs_review'])

    def test_duplicate_event_id_or_context_without_body_is_rejected(self):
        self.assertTrue(plan(events=[event(), event()], context=['E1'])['instructions'][0]['needs_review'])
        self.assertTrue(plan(refs=['E1'], context=['E1'], text='MRI')['instructions'][0]['needs_review'])

    def test_condition_negation_quantity_and_time_cannot_be_hidden_as_context(self):
        for text in ['당뇨 환자만', '금식하지 마세요.', '단, 물은 제외합니다.', '2알 복용', '오전 9시까지']:
            sources = evidence()
            sources['E3'] = item('E3', text, [.1, .2, .8, .25])
            for context in [['E1'], ['E1', 'E3']]:
                self.assertTrue(plan(sources=sources, refs=['E1', 'E3', 'E2'],
                                     context=context)['instructions'][0]['needs_review'])

    def test_condition_heading_is_retained_after_context_separation(self):
        sources = evidence()
        sources['E3'] = item('E3', '당뇨가 없는 경우', [.1, .2, .8, .25])
        result = plan(sources=sources, refs=['E1', 'E3', 'E2'], context=['E1'],
                      condition='당뇨가 없는 경우')['instructions'][0]
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], '당뇨가 없는 경우\n' + BODY)

    def test_uncertain_body_and_model_reason_are_not_cleared(self):
        sources = evidence()
        sources['E2'] = replace(sources['E2'], low_confidence_words=['수납'])
        self.assertTrue(plan(sources=sources, context=['E1'])['instructions'][0]['needs_review'])
        self.assertEqual(plan(context=['E1'], reason='illegible')['instructions'][0]['review_reason'], 'illegible')

    def test_unselected_or_uncertain_marks_cannot_be_hidden(self):
        for state, score in [('unselected', .99), ('unknown', .99), ('selected', .5)]:
            sources = evidence()
            sources['E3'] = item('E3', '', [.05, .3, .09, .35], kind='selection_mark',
                                 state=state, selection_confidence=score)
            for context in [['E1'], ['E1', 'E3']]:
                self.assertTrue(plan(sources=sources, refs=['E1', 'E2', 'E3'],
                                     context=context)['instructions'][0]['needs_review'])

    def test_noise_is_not_deleted_from_a_cited_cell(self):
        sources = table_evidence(':selected: ')
        sources['E3'] = replace(sources['E3'], text=sources['E3'].text + ' dAN', low_confidence_words=['dAN'])
        self.assertTrue(checked_instruction(sources)['instructions'][0]['needs_review'])
        self.assertFalse(checked_instruction(sources, ids=['E1', 'E2', 'E4'])['instructions'][0]['needs_review'])

    def test_line_citations_still_check_full_body_and_selection(self):
        sources = table_evidence(':selected: ')
        for text in [FIRST, FIRST + SECOND.replace('섭취하셔도', '섭취하면 안'), FIRST.replace('11:30', '10:30') + SECOND]:
            self.assertTrue(checked_instruction(sources, ids=['E1', 'E2', 'E4'], text=text)['instructions'][0]['needs_review'])
        sources['E4'] = replace(sources['E4'], state='unselected')
        self.assertTrue(checked_instruction(sources, ids=['E1', 'E2', 'E4'])['instructions'][0]['needs_review'])

    def test_context_role_is_required_only_in_internal_model_schema(self):
        schema = OUTPUT_SCHEMA['properties']['instructions']['items']
        self.assertIn('context_evidence_ids', schema['required'])
        self.assertFalse(schema['additionalProperties'])


if __name__ == '__main__':
    unittest.main()
