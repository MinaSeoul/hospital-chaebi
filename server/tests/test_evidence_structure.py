from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.evidence_text import EvidenceStructure, TablePosition
from server.services.selection_validation import SelectionValidator
from server.services.vision import render_evidence
from server.tests.test_evidence_text import item


def sources():
    return {
        'H': item('H', '순서', [.1,.1,.2,.2], kind='table_cell',
                  table_position=TablePosition('table', 'columnHeader', 0, 0)),
        'N': item('N', '1', [.1,.2,.2,.3], kind='table_cell',
                  table_position=TablePosition('table', None, 1, 0)),
        'NL': item('NL', '1', [.12,.22,.17,.25]),
        'C': item('C', '물을 마시지 마세요.', [.2,.2,.8,.3], kind='table_cell',
                  table_position=TablePosition('table', None, 1, 1)),
        'L': item('L', '물을 마시지 마세요.', [.22,.22,.7,.25]),
        'OTHER': item('OTHER', '물을 마시지 마세요.', [.22,.42,.7,.45]),
    }


def observation(ref, text, role='list_marker'):
    return dict(id='S1', evidence_ids=[ref], target_text=text, role=role,
                state='selected' if role == 'choice' else 'not_applicable',
                group_id='g' if role == 'choice' else None,
                cardinality='single' if role == 'choice' else 'none')


class EvidenceStructureTests(unittest.TestCase):
    def test_exact_aliases_preserve_original_ids_and_text(self):
        data = sources()
        original = deepcopy(data)
        index = EvidenceStructure(data)
        self.assertEqual(index.equivalent_ids('L'), {'L', 'C'})
        self.assertEqual(index.equivalent_ids('C'), {'L', 'C'})
        self.assertEqual(index.equivalent_ids('OTHER'), {'OTHER'})
        self.assertEqual(data, original)

    def test_partial_cell_with_condition_is_not_an_alias(self):
        data = sources()
        data['C'] = replace(data['C'], text='소아인 경우 물을 마시지 마세요.')
        index = EvidenceStructure(data)
        self.assertEqual(index.cell('L').short_id, 'C')
        self.assertEqual(index.equivalent_ids('L'), {'L'})
        self.assertEqual(index.equivalent_ids('C'), {'C'})

    def test_equal_partial_lines_in_one_cell_do_not_share_an_anchor(self):
        data = sources()
        data['C'] = replace(data['C'], text='소아: 물을 마시지 마세요. 성인: 물을 마시지 마세요.')
        data['L2'] = item('L2', data['L'].text, [.22,.26,.7,.28])
        index = EvidenceStructure(data)
        self.assertEqual(index.equivalent_ids('L'), {'L'})
        self.assertEqual(index.equivalent_ids('L2'), {'L2'})
        validator = SelectionValidator(data, [observation('L',data['L'].text,'choice')], [1])
        self.assertIsNotNone(validator.check(dict(selection_ids=['S1'],evidence_ids=['L2']),
                                              quote=data['L2'].text,required=True))

    def test_complete_wrapped_lines_and_cell_have_the_same_coverage(self):
        data = sources()
        data['C'] = replace(data['C'], text='소아인 경우 물을 마시지 마세요.')
        data['L0'] = item('L0', '소아인 경우', [.22,.201,.6,.215])
        index = EvidenceStructure(data)
        self.assertEqual(index.project({'L0','L'}, ['C']), {'C'})
        self.assertEqual(index.project({'C'}, ['L0','L']), {'L0','L'})
        self.assertFalse(index.project({'C'}, ['L']))
        self.assertFalse(index.project({'L'}, ['C']))
        self.assertFalse(index.project({'C'}, ['L','OTHER']))
        validator = SelectionValidator(data, [observation('C',data['C'].text,'choice')], [1])
        raw = dict(selection_ids=['S1'], evidence_ids=['L0','L'])
        self.assertIsNone(validator.check(raw, quote=data['C'].text, required=True))
        self.assertEqual(validator.text_citation_ids(raw), {'L0','L'})
        raw['evidence_ids'] = ['L']
        self.assertIsNotNone(validator.check(raw, quote=data['L'].text, required=True))

    def test_ambiguous_geometry_other_pages_and_images_do_not_alias(self):
        for mode in ['overlap', 'page', 'image', 'invalid_box']:
            data = sources()
            if mode == 'overlap': data['C2'] = replace(data['C'], short_id='C2')
            if mode == 'page': data['C'] = replace(data['C'], page=2)
            if mode == 'image': data['C'] = replace(data['C'], source_id='other:p:ocr:table:C')
            if mode == 'invalid_box': data['C'] = replace(data['C'], bbox=[0,0,float('nan'),1])
            self.assertEqual(EvidenceStructure(data).equivalent_ids('L'), {'L'}, mode)

    def test_selection_uses_same_physical_text_across_line_and_cell_ids(self):
        data = sources()
        for ref, cited in [('C','L'), ('L','C')]:
            validator = SelectionValidator(data, [observation(ref, data[ref].text, 'choice')], [1])
            self.assertIsNone(validator.check(dict(selection_ids=['S1'], evidence_ids=[cited]),
                                               quote=data[cited].text, required=True))
            self.assertIsNotNone(validator.check(dict(selection_ids=['S1'], evidence_ids=['OTHER']),
                                                  quote=data['OTHER'].text, required=True))
        data['C'] = replace(data['C'], text='소아인 경우 물을 마시지 마세요.')
        validator = SelectionValidator(data, [observation('C', data['C'].text, 'choice')], [1])
        self.assertIsNotNone(validator.check(dict(selection_ids=['S1'], evidence_ids=['L']),
                                              quote=data['L'].text, required=True))

    def test_aliases_do_not_override_unselected_unclear_or_conflicting_choices(self):
        data = sources()
        for state in ['unselected', 'unclear']:
            obs = {**observation('C', data['C'].text, 'choice'), 'state':state}
            validator = SelectionValidator(data, [obs], [1])
            raw = dict(selection_ids=['S1'], evidence_ids=['L'])
            self.assertIsNotNone(validator.check(raw, quote=data['L'].text))
            raw['selection_ids'] = []
            self.assertIsNotNone(validator.check(raw, quote=data['L'].text))

    def test_order_marker_can_anchor_its_row_but_cannot_select_it(self):
        data = sources()
        data['N'] = replace(data['N'], handwritten=True)
        validator = SelectionValidator(data, [observation('NL', '1')], [1])
        raw = dict(selection_ids=['S1'], evidence_ids=['L'])
        self.assertIsNone(validator.check(raw, quote=data['L'].text))
        self.assertIsNotNone(validator.check(raw, quote=data['L'].text, required=True))
        self.assertIsNotNone(validator.check(dict(selection_ids=['S1'], evidence_ids=['OTHER']),
                                              quote=data['OTHER'].text))

    def test_ordinal_requires_clear_header_row_and_number(self):
        for mode in ['uncertain_header', 'dose', 'low_number', 'missing_position', 'other_table', 'condition']:
            data = sources()
            if mode == 'uncertain_header': data['H'] = replace(data['H'], low_confidence_words=['순서'])
            if mode == 'dose': data['H'] = replace(data['H'], text='복용량')
            if mode == 'low_number': data['N'] = replace(data['N'], low_confidence_words=['1'])
            if mode == 'missing_position': data['N'] = replace(data['N'], table_position=None)
            if mode == 'other_table': data['C'] = replace(data['C'], table_position=TablePosition('other', None, 1, 1))
            if mode == 'condition': data['N'] = replace(data['N'], text='1. 소아 제외')
            validator = SelectionValidator(data, [observation('NL','1')], [1])
            self.assertIsNotNone(validator.check(dict(selection_ids=['S1'], evidence_ids=['L']),
                                                  quote=data['L'].text), mode)

    def test_model_and_validator_use_the_same_unambiguous_cell_relation(self):
        data = sources()
        rendered = render_evidence(data)
        self.assertIn('NL [p1 줄, 포함 표 칸 N, 열 제목 H]', rendered)
        self.assertIn('L [p1 줄, 포함 표 칸 C]', rendered)
        data['C2'] = replace(data['C'], short_id='C2')
        rendered = render_evidence(data)
        self.assertIn('L [p1 줄]', rendered)
        self.assertNotIn('포함 줄 L]', rendered)


if __name__ == '__main__':
    unittest.main()
