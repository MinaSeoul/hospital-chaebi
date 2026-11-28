from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.plan_builder import _Checker, build_plan
from server.services.vision import OUTPUT_SCHEMA, VisionResult, render_evidence
from server.tests.test_evidence_text import item
from server.tests.test_instruction_roles import event
from server.tests.test_plans import field, model_output


BODY = '검사 전에 수납하세요.'


def fixture():
    sources = {'E1': item('E1', 'MRI', [.1, .1, .4, .14]),
               'E2': item('E2', BODY, [.1, .3, .8, .34])}
    raw = dict(text=BODY, category='arrival', applies_to=['a1'], condition=None,
               body_evidence_ids=['E2'], condition_evidence_ids=[], context_evidence_ids=['E1'],
               selection_evidence_ids=[], evidence_ids=['E1', 'E2'], status='extracted', review_reason=None)
    return sources, raw, [event()]


def build(sources, raw, events):
    output = model_output(events=events, instructions=[raw], contacts=[])
    return build_plan(plan_id='citations', results=[VisionResult('doc', output, sources)],
                      page_counts=[1], file_ids=[['page']])


class InstructionCitationTests(unittest.TestCase):
    def test_model_contract_separates_roles_before_generating_text(self):
        schema = OUTPUT_SCHEMA['properties']['instructions']['items']
        keys = list(schema['properties'])
        for key in ['body_evidence_ids', 'condition_evidence_ids', 'context_evidence_ids', 'selection_evidence_ids']:
            self.assertIn(key, schema['required'])
            self.assertLess(keys.index(key), keys.index('text'))

    def test_verified_body_and_target_keep_public_contract(self):
        sources, raw, events = fixture()
        original = deepcopy((sources, raw, events))
        plan = build(sources, raw, events)
        result = plan.instructions[0].model_dump()
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], BODY)
        self.assertEqual(len(result['evidence_ids']), 2)
        self.assertNotIn('body_evidence_ids', result)
        self.assertEqual((sources, raw, events), original)

    def test_inline_condition_can_share_body_reference(self):
        sources, raw, events = fixture()
        text = '예약이 있는 경우 검사 전에 수납하세요.'
        sources['E2'] = replace(sources['E2'], text=text)
        raw.update(text=text, condition='예약이 있는 경우', condition_evidence_ids=['E2'])
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)

    def test_plain_exam_guide_title_is_context_but_conditions_are_not(self):
        for title in ['[MRI 안내문]', 'MRI 안내', '〈MRI 안내문〉']:
            sources, raw, events = fixture()
            sources['E1'] = replace(sources['E1'], text=title)
            actual = build(sources, raw, events).instructions[0]
            self.assertFalse(actual.needs_review, title)
            self.assertEqual(actual.text, BODY)
        for title in ['[MRI 대상자인 경우 안내문]', '[MRI 검사 후 안내문]',
                      '[MRI 안내문] 금식하지 마세요.', '[MRI 안내문)']:
            sources, raw, events = fixture()
            sources['E1'] = replace(sources['E1'], text=title)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, title)

    def test_condition_heading_remains_in_displayed_text(self):
        sources, raw, events = fixture()
        sources = {'E1': sources['E1'], 'E3': item('E3', '당뇨 환자인 경우', [.1, .2, .8, .24]),
                   'E2': sources['E2']}
        raw.update(text='당뇨 환자인 경우\n' + BODY, condition='당뇨 환자인 경우',
                   condition_evidence_ids=['E3'], evidence_ids=['E1', 'E3', 'E2'])
        result = build(sources, raw, events).instructions[0]
        self.assertFalse(result.needs_review)
        self.assertIn('당뇨 환자인 경우', result.text)

    def test_missing_extra_unknown_or_duplicate_roles_are_rejected(self):
        for change in [dict(body_evidence_ids=[]), dict(condition_evidence_ids=None),
                       dict(body_evidence_ids=['E2', 'E2']), dict(evidence_ids=['E1']),
                       dict(body_evidence_ids=['unknown']), dict(evidence_ids=['E1', 'E2', 'E2'])]:
            sources, raw, events = fixture()
            raw.update(change)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, change)
        sources, raw, events = fixture()
        del raw['selection_evidence_ids']
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_table_heading_can_follow_lines_in_ocr_response(self):
        from server.services.instruction_citations import valid_instruction_roles

        sources, raw, events = fixture()
        sources['E2'] = replace(sources['E2'], text='소아인 경우 ' + BODY)
        sources['E3'] = item('E3', '검사 후 주의사항', [.1, .2, .8, .24], kind='table_cell')
        raw.update(condition='검사 후 주의사항 / 소아인 경우',
                   condition_evidence_ids=['E3', 'E2'], evidence_ids=['E1', 'E2', 'E3'])
        self.assertTrue(valid_instruction_roles(raw, sources, {}))
        raw['condition'] = '검사 후 주의사항 / 소아가 아닌 경우'
        self.assertFalse(valid_instruction_roles(raw, sources, {}))

    def test_body_cannot_be_discarded_as_target(self):
        sources, raw, events = fixture()
        for change in [dict(context_evidence_ids=['E1', 'E2']),
                       dict(body_evidence_ids=['E1'], context_evidence_ids=['E2']),
                       dict(selection_evidence_ids=['E1'], context_evidence_ids=[])]:
            value = {**raw, **change}
            self.assertTrue(build(sources, value, events).instructions[0].needs_review)

    def test_condition_requires_its_own_complete_source(self):
        sources, raw, events = fixture()
        sources['E2'] = replace(sources['E2'], text='소아인 경우 ' + BODY)
        raw.update(text=sources['E2'].text, condition='소아인 경우')
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)
        raw['condition_evidence_ids'] = ['E1']
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)
        raw['condition_evidence_ids'] = ['E2']
        raw['condition'] = '소아가 아닌 경우'
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_null_condition_does_not_hide_conditional_source(self):
        sources, raw, events = fixture()
        raw['condition_evidence_ids'] = ['E2']
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_roles_do_not_license_shortening_cell_or_removing_negation(self):
        sources, raw, events = fixture()
        for text in [BODY + ' 단, 미수납 환자는 접수부터 하세요.', '검사 전에 수납하지 마세요.',
                     ':unselected: ' + BODY, '검사 4시간 전에 수납하세요.']:
            sources['E2'] = replace(sources['E2'], text=text, kind='table_cell')
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, text)

    def test_custom_prediction_is_not_original_instruction_text(self):
        sources, raw, events = fixture()
        sources['E2'] = replace(sources['E2'], kind='custom_field', field_name='instruction',
                                field_value=BODY, confidence=.99)
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_role_union_order_does_not_change_source_reading_order(self):
        sources, raw, events = fixture()
        # OCR order places the condition heading before the body.
        sources = {'E1': sources['E1'], 'E3': item('E3', '소아인 경우', [.1, .2, .8, .24]),
                   'E2': sources['E2']}
        raw.update(condition='소아인 경우', condition_evidence_ids=['E3'],
                   evidence_ids=['E2', 'E1', 'E3'], text='소아인 경우\n' + BODY)
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)

    def test_coalescing_preserves_all_role_references(self):
        first, second = '불편하면 호출벨을 누르시고,', '가능하면 보호자와 오세요.'
        sources = {'E1': item('E1', first + ' ' + second, [.1, .1, .8, .14])}
        raw = [dict(text=text, category='care', applies_to=None, condition=condition,
                    body_evidence_ids=['E1'], condition_evidence_ids=['E1'], context_evidence_ids=[],
                    selection_evidence_ids=[], evidence_ids=['E1'], status='extracted', review_reason=None)
               for text, condition in [(first, '불편하면'), (second, '가능하면')]]
        checker = _Checker(sources)
        merged = checker.coalesce_instructions(raw, [])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]['condition_evidence_ids'], ['E1'])
        self.assertEqual(checker.instruction_texts(merged), [first + ' ' + second])
        self.assertEqual(checker.coalesce_instructions(merged, []), merged)

    def test_linked_selection_must_be_cited_even_when_model_omits_it(self):
        sources, raw, events = fixture()
        sources['E3'] = item('E3', '', [.06, .3, .09, .34], kind='selection_mark',
                            state='selected', selection_confidence=.98)
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)
        raw['selection_evidence_ids'] = ['E3']
        raw['evidence_ids'].append('E3')
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)
        for state, score in [('unselected', .99), ('unknown', .99), ('selected', .75)]:
            sources['E3'] = replace(sources['E3'], state=state, selection_confidence=score)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_other_page_mark_cannot_supply_selection(self):
        sources, raw, events = fixture()
        sources['E3'] = replace(item('E3', '', [.06, .3, .09, .34], kind='selection_mark',
                                    state='selected', selection_confidence=.98), page=2)
        raw.update(selection_evidence_ids=['E3'], evidence_ids=['E1', 'E2', 'E3'])
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_verified_location_can_be_context_without_changing_body(self):
        sources, raw, events = fixture()
        sources['E1'] = replace(sources['E1'], text='장소: 본관 2층')
        events[0]['fields'] = {'location': field('본관 2층', '본관 2층', ['E1'])}
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)
        for text in ['장소: 본관 3층', '장소: 본관 2층\n소아만', '본관 2층: 물 금지']:
            sources['E1'] = replace(sources['E1'], text=text)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, text)

    def test_uncertain_location_and_other_document_context_stay_unresolved(self):
        for change in [dict(low_confidence_words=['2층']), dict(input_needs_review=True),
                       dict(source_id='another:page:line:E1'), dict(page=2)]:
            sources, raw, events = fixture()
            sources['E1'] = replace(sources['E1'], text='본관 2층', **change)
            events[0]['fields'] = {'location': field('본관 2층', '본관 2층', ['E1'])}
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_legacy_response_keeps_previous_path(self):
        sources, raw, events = fixture()
        for key in ['body_evidence_ids', 'condition_evidence_ids', 'selection_evidence_ids']:
            del raw[key]
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)

    def test_long_source_is_not_truncated_before_model_reads_exception(self):
        sources, _, _ = fixture()
        text = ('안내 문장입니다. ' * 70) + '단, 소아는 제외합니다.'
        sources['E2'] = replace(sources['E2'], text=text, kind='table_cell')
        self.assertIn(text, render_evidence(sources))

    def test_input_exposes_selection_candidates_on_their_text_line(self):
        sources, _, _ = fixture()
        sources['E3'] = item('E3', '', [.06, .3, .09, .34], kind='selection_mark',
                            state='unselected', selection_confidence=.98)
        text = render_evidence(sources)
        self.assertIn('관련 선택표시 후보 E3', text)
        self.assertNotIn('unselected', text)
        self.assertNotIn('0.98', text)


if __name__ == '__main__':
    unittest.main()
