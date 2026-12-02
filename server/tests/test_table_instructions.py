from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.evidence_text import TablePosition
from server.services.table_instructions import TableInstructions
from server.tests.test_evidence_text import item
from server.tests.test_event_roles import event, make_plan


def table(value='불필요'):
    evidence = {'D': item('D', '2028-03-02', [.1, .05, .7, .08])}
    for key, text, row, col, kind in [
        ('H1', '검사명', 0, 0, 'columnHeader'), ('H2', '금식', 0, 1, 'columnHeader'),
        ('N1', 'CBC', 1, 0, 'content'), ('V1', value, 1, 1, 'content'),
        ('N2', 'MRI', 2, 0, 'content'), ('V2', '8시간', 2, 1, 'content'),
    ]:
        x, y = .1 + col*.4, .2 + row*.15
        evidence[key] = item(key, text, [x, y, x+.3, y+.1], kind='table_cell',
                             table_position=TablePosition('T1', kind, row, col))
    events = [event('cbc', kind='exam', name='CBC', name_ref='N1', date_ref='D'),
              event('mri', kind='exam', name='MRI', name_ref='N2', date_ref='D')]
    raw = dict(category='fasting', text=value, condition=None, applies_to=['cbc'],
               evidence_ids=['V1'], body_evidence_ids=['V1'], context_evidence_ids=[],
               condition_evidence_ids=[], selection_evidence_ids=[], status='extracted', review_reason=None)
    return evidence, events, raw


class TableInstructionTests(unittest.TestCase):
    def test_header_and_correct_row_are_restored_without_mutation(self):
        evidence, events, raw = table()
        raw['applies_to'] = ['mri']
        original = deepcopy(raw)
        plan = make_plan(evidence, events, [raw])
        guide = plan['instructions'][0]
        self.assertEqual(guide['text'], '금식\n불필요')
        self.assertEqual(guide['applies_to'], ['a1'])
        self.assertFalse(guide['needs_review'])
        self.assertEqual(raw, original)
        self.assertEqual({x['text'] for x in plan['evidence'] if x['id'] in guide['evidence_ids']},
                         {'금식', '불필요', 'CBC'})

    def test_equal_values_can_cover_several_explicit_rows(self):
        evidence, events, raw = table()
        evidence['V2'] = replace(evidence['V2'], text='불필요')
        raw.update(body_evidence_ids=['V1','V2'], evidence_ids=['V1','V2'])
        guide = make_plan(evidence, events, [raw])['instructions'][0]
        self.assertEqual(guide['applies_to'], ['a1','a2'])
        self.assertEqual(guide['text'], '금식\n불필요')
        self.assertFalse(guide['needs_review'])

    def test_ocr_line_is_resolved_to_containing_cell(self):
        evidence, events, raw = table('8시간')
        evidence['L'] = item('L', '8시간', [.52,.37,.76,.42])
        raw.update(body_evidence_ids=['L'], evidence_ids=['L'])
        guide = make_plan(evidence, events, [raw])['instructions'][0]
        self.assertEqual(guide['text'], '금식\n8시간')
        self.assertFalse(guide['needs_review'])

    def test_fragment_and_numeric_noise_are_not_completed(self):
        for value in ['금', '8시참', '약간', '결과']:
            with self.subTest(value=value):
                evidence, events, raw = table(value)
                guide = make_plan(evidence, events, [raw])['instructions'][0]
                self.assertEqual(guide['text'], '금식\n'+value)
                self.assertTrue(guide['needs_review'])

    def test_fragment_in_notes_column_keeps_header_and_requires_review(self):
        for value in ['금', '약간', '결과']:
            evidence, events, raw = table(value)
            evidence['H2'] = replace(evidence['H2'], text='주의사항')
            raw['category'] = 'caution'
            guide = make_plan(evidence, events, [raw])['instructions'][0]
            self.assertEqual(guide['text'], '주의사항\n'+value)
            self.assertTrue(guide['needs_review'])

    def test_note_with_selection_is_not_inferred_from_ocr_alone(self):
        evidence, events, raw = table('8시간')
        evidence['HN'] = item('HN','주의사항',[.82,.2,.98,.3],kind='table_cell',
                              table_position=TablePosition('T1','columnHeader',0,2))
        evidence['C'] = item('C',':unselected: 소아 제외',[.82,.35,.98,.45],kind='table_cell',
                             table_position=TablePosition('T1','content',1,2))
        guide = make_plan(evidence,events,[raw])['instructions'][0]
        self.assertTrue(guide['needs_review'])
        self.assertNotIn('소아 제외', guide['text'])

    def test_grouped_equal_values_do_not_hide_row_specific_exceptions(self):
        evidence, events, raw = table('8시간')
        evidence['HN'] = item('HN','주의사항',[.82,.2,.98,.3],kind='table_cell',
                              table_position=TablePosition('T1','columnHeader',0,2))
        evidence['C'] = item('C','소아 제외',[.82,.35,.98,.45],kind='table_cell',
                             table_position=TablePosition('T1','content',1,2))
        raw.update(evidence_ids=['V1','V2'], body_evidence_ids=['V1','V2'], applies_to=['cbc','mri'])
        guide = make_plan(evidence,events,[raw])['instructions'][0]
        self.assertTrue(guide['needs_review'])
        self.assertNotIn('소아 제외', guide['text'])

    def test_unresolved_row_never_falls_back_to_other_exam(self):
        for mode in ['missing','duplicate','other_page','other_table']:
            evidence, events, raw = table()
            if mode == 'missing': events = events[1:]
            if mode == 'duplicate': events.append({**events[0], 'event_id':'duplicate'})
            if mode == 'other_page': evidence['N1'] = replace(evidence['N1'], page=2)
            if mode == 'other_table':
                evidence['N1'] = replace(evidence['N1'], table_position=TablePosition('T2','content',1,0))
            guide = make_plan(evidence, events, [raw])['instructions'][0]
            self.assertIsNone(guide['applies_to'], mode)
            self.assertTrue(guide['needs_review'], mode)

    def test_uncertain_header_or_merged_cell_is_not_inferred(self):
        for mode in ['low_header','merged','invalid_id']:
            evidence, events, raw = table()
            if mode == 'low_header': evidence['H2'] = replace(evidence['H2'], input_needs_review=True)
            if mode == 'merged': evidence['V1'] = replace(evidence['V1'], table_position=None)
            if mode == 'invalid_id': raw['evidence_ids'].append('missing')
            self.assertEqual(TableInstructions(evidence, events).prepare(raw), raw)

    def test_conditions_and_other_cell_values_are_not_dropped(self):
        evidence, events, raw = table('8시간')
        evidence['C'] = item('C','소아 제외',[.1,.8,.7,.85])
        raw.update(text='8시간\n소아 제외', condition='소아 제외',
                   body_evidence_ids=['V1','C'], condition_evidence_ids=['C'], evidence_ids=['V1','C'])
        self.assertEqual(TableInstructions(evidence, events).prepare(raw), raw)
        self.assertIn('소아 제외', make_plan(evidence, events, [raw])['instructions'][0]['text'])

    def test_input_uncertainty_and_selection_warning_are_preserved(self):
        evidence, events, raw = table('8시간')
        evidence['V1'] = replace(evidence['V1'], low_confidence_words=['8'])
        guide = make_plan(evidence, events, [raw])['instructions'][0]
        self.assertTrue(guide['needs_review'])
        raw.update(status='needs_review', review_reason='ambiguous')
        self.assertTrue(make_plan(evidence, events, [raw])['instructions'][0]['needs_review'])

    def test_same_row_note_preserves_exceptions_and_other_rows_are_excluded(self):
        evidence, events, raw = table('8시간')
        evidence['HN'] = item('HN','주의사항',[.82,.2,.98,.3],kind='table_cell',
                              table_position=TablePosition('T1','columnHeader',0,2))
        evidence['C1'] = item('C1','단, 의료진 지시에 따라 예외 가능',[.82,.35,.98,.45],kind='table_cell',
                              table_position=TablePosition('T1','content',1,2))
        evidence['C2'] = item('C2','물 섭취 금지',[.82,.5,.98,.6],kind='table_cell',
                              table_position=TablePosition('T1','content',2,2))
        guide = make_plan(evidence, events, [raw])['instructions'][0]
        self.assertEqual(guide['text'],'금식\n8시간\n단, 의료진 지시에 따라 예외 가능')
        self.assertFalse(guide['needs_review'])
        self.assertEqual(guide['applies_to'],['a1'])
        evidence['C1'] = replace(evidence['C1'],low_confidence_words=['예외'])
        self.assertTrue(make_plan(evidence,events,[raw])['instructions'][0]['needs_review'])

    def test_payment_status_is_not_a_patient_action(self):
        evidence, events, raw = table('미수납')
        evidence['H2'] = replace(evidence['H2'], text='수납여부')
        self.assertEqual(make_plan(evidence, events, [raw])['instructions'], [])
        evidence['V1'] = replace(evidence['V1'], text='검사 전 수납하세요')
        raw['text'] = '검사 전 수납하세요'
        self.assertEqual(len(make_plan(evidence, events, [raw])['instructions']), 1)

    def test_different_values_and_unrelated_prose_are_unchanged(self):
        evidence, events, raw = table()
        raw.update(body_evidence_ids=['V1','V2'], evidence_ids=['V1','V2'])
        self.assertEqual(TableInstructions(evidence, events).prepare(raw), raw)
        evidence['P'] = item('P','안내문을 지참하세요.',[.1,.8,.7,.9])
        raw.update(text='안내문을 지참하세요.', body_evidence_ids=['P'], evidence_ids=['P'])
        self.assertEqual(TableInstructions(evidence, events).prepare(raw), raw)
