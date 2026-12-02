from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.evidence_text import TablePosition, selection_links
from server.services.plan_builder import build_plan
from server.services.vision import VisionResult
from server.tests.test_selection_links import item
from server.tests.test_plans import field, model_output


def fixture():
    evidence = {f'E{i}': item(f'E{i}', text, [.1, y, .8, y + .04])
                for i, text, y in [(1, '√ 물은 드시면 안 됩니다.', .2),
                                   (2, '√ 신분증을 지참하세요.', .3),
                                   (3, '√ 복용 중인 약이 있으면 알려 주세요.', .4)]}
    evidence['M'] = item('M', '', [.102, .21, .12, .235], kind='selection_mark',
                         state='selected', selection_confidence=.36, input_needs_review=True)
    roles = [dict(mark_id='M', role='list_marker', supporting_line_ids=['E1', 'E2', 'E3'])]
    instruction = dict(category='care', text=evidence['E1'].text, condition=None, applies_to=None,
                       body_evidence_ids=['E1'], condition_evidence_ids=[], context_evidence_ids=[],
                       selection_evidence_ids=['M'], evidence_ids=['E1', 'M'],
                       status='extracted', review_reason=None)
    output = model_output(doc_type='care_guide', events=[], instructions=[instruction], contacts=[])
    output['mark_roles'] = roles
    return evidence, roles, output


def plan(evidence, output):
    return build_plan(plan_id='mark-role', results=[VisionResult('doc', output, evidence)],
                      page_counts=[1], file_ids=[['page']])


class InstructionMarkTests(unittest.TestCase):
    def test_visual_role_and_repeated_printed_list_are_both_required(self):
        evidence, roles, out = fixture()
        self.assertFalse(plan(evidence, out).instructions[0].needs_review)
        result = plan(evidence, out).instructions[0]
        self.assertEqual(result.text, evidence['E1'].text)
        self.assertEqual(len(result.evidence_ids), 2)
        for invalid in [None, [], [{**roles[0], 'role': 'unknown'}], roles * 2,
                        [{**roles[0], 'supporting_line_ids': ['E1', 'E2']}]]:
            self.assertTrue(plan(evidence, {**out, 'mark_roles': invalid}).instructions[0].needs_review)

    def test_unselected_or_unknown_marks_are_never_list_markers(self):
        evidence, roles, out = fixture()
        for state in ['unselected', 'unknown', None]:
            evidence['M'] = replace(evidence['M'], state=state)
            self.assertTrue(plan(evidence, out).instructions[0].needs_review)

    def test_missing_role_keeps_low_score_choice_validation(self):
        evidence, roles, out = fixture()
        out.pop('mark_roles')
        self.assertTrue(plan(evidence, out).instructions[0].needs_review)

    def test_handwriting_uncertain_text_and_other_page_are_not_printed_lists(self):
        evidence, roles, out = fixture()
        for change in [dict(handwritten=True), dict(low_confidence_words=['물']),
                       dict(input_needs_review=True), dict(page=2), dict(source_id='other:p01:line:E1'),
                       dict(text='☑ 물은 드시면 안 됩니다.'), dict(text='물은 드시면 안 됩니다.')]:
            mutated = {**evidence, 'E1': replace(evidence['E1'], **change)}
            self.assertTrue(plan(mutated, out).instructions[0].needs_review, change)

    def test_mark_must_overlap_its_own_leading_glyph(self):
        evidence, roles, out = fixture()
        for change in [dict(bbox=[.06, .21, .09, .235]), dict(bbox=[.5, .21, .52, .235]),
                       dict(handwritten=True)]:
            mutated = {**evidence, 'M': replace(evidence['M'], **change)}
            self.assertTrue(plan(mutated, out).instructions[0].needs_review)

    def test_other_column_or_separate_section_cannot_supply_repetition(self):
        evidence, roles, out = fixture()
        for box in [[.5, .4, .9, .44], [.1, .9, .8, .94]]:
            mutated = {**evidence, 'E3': replace(evidence['E3'], bbox=box)}
            self.assertTrue(plan(mutated, out).instructions[0].needs_review)

    def test_checkbox_options_in_same_list_prevent_decoration_override(self):
        evidence, roles, out = fixture()
        evidence['X'] = item('X', '□ 다른 선택지', [.1, .35, .8, .39])
        self.assertTrue(plan(evidence, out).instructions[0].needs_review)

    def test_model_uncertainty_is_not_cleared(self):
        evidence, roles, out = fixture()
        for reason in ['ambiguous', 'conflict', 'illegible', 'insufficient_evidence']:
            value = deepcopy(out)
            value['instructions'][0].update(status='needs_review', review_reason=reason)
            self.assertTrue(plan(evidence, value).instructions[0].needs_review)

    def test_decoration_does_not_relax_body_negation_or_condition(self):
        evidence, roles, out = fixture()
        for text in ['√ 물은 드시면 됩니다.', '√ 물은 2컵 드시면 안 됩니다.']:
            value = deepcopy(out); value['instructions'][0]['text'] = text
            self.assertTrue(plan(evidence, value).instructions[0].needs_review)
        value = deepcopy(out); value['instructions'][0]['condition'] = '성인만'
        self.assertTrue(plan(evidence, value).instructions[0].needs_review)

    def test_decoration_cannot_confirm_event_checkbox(self):
        evidence, roles, out = fixture()
        out['doc_type'] = 'exam_appointment'
        out['events'] = [dict(event_id='a1', kind='exam', fields={
            'exam_name': field(evidence['E1'].text, evidence['E1'].text, ['E1', 'M'])}, times=[])]
        self.assertTrue(plan(evidence, out).events[0].fields.exam_name.needs_review)

    def test_table_column_boundary_blocks_wrong_neighbor(self):
        evidence = {
            'H': item('H', '금식', [.1, .1, .3, .15], kind='table_cell',
                      table_position=TablePosition('t', 'columnHeader', 0, 0)),
            'C': item('C', ':unselected:', [.1, .2, .3, .25], kind='table_cell',
                      table_position=TablePosition('t', None, 1, 0)),
            'E': item('E', '주의사항 없음', [.32, .2, .6, .25]),
            'M': item('M', '', [.26, .21, .29, .24], kind='selection_mark',
                      state='unselected', selection_confidence=.1),
        }
        self.assertEqual(selection_links(evidence)['M'], ())
        for change in [dict(input_needs_review=True), dict(low_confidence_words=['금식']), dict(text='')]:
            uncertain = {**evidence, 'H': replace(evidence['H'], **change)}
            self.assertEqual(selection_links(uncertain)['M'], ('E',))
        evidence['H'] = replace(evidence['H'], text='선택')
        self.assertEqual(selection_links(evidence)['M'], ('E',))

    def test_same_cell_selection_link_is_preserved(self):
        evidence = {
            'H': item('H', '금식', [.1, .1, .5, .15], kind='table_cell',
                      table_position=TablePosition('t', 'columnHeader', 0, 0)),
            'C': item('C', ':selected: 8시간 금식', [.1, .2, .5, .25], kind='table_cell',
                      table_position=TablePosition('t', None, 1, 0)),
            'E': item('E', '8시간 금식', [.16, .2, .45, .25]),
            'M': item('M', '', [.11, .21, .14, .24], kind='selection_mark',
                      state='selected', selection_confidence=.99),
        }
        self.assertIn('E', selection_links(evidence)['M'])


if __name__ == '__main__':
    unittest.main()
