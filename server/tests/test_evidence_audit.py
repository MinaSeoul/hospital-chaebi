from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.evidence_text import TablePosition, name_supported
from server.services.plan_builder import _Checker, _check_field
from server.tests.test_evidence_text import item
from server.tests.test_instruction_context import split_plan
from server.tests.test_instruction_headings import instruction
from server.tests.test_plans import field


def centred_name():
    return {
        'E1': item('E1', '유방센터외', [.1, .2, .3, .23]),
        'E2': item('E2', '과', [.18, .235, .21, .265]),
        'E3': item('E3', '유방센터외 과', [.09, .19, .31, .28], kind='table_cell'),
    }


def location_row():
    def cell(key, text, box, row, column, kind=None):
        return item(key, text, box, kind='table_cell',
                    table_position=TablePosition('table-1', kind, row, column))
    return {
        'E1': item('E1', '본관2층', [.11, .31, .24, .34]),
        'E2': item('E2', '채혈실', [.41, .31, .52, .34]),
        'E3': cell('E3', '본관2층', [.1, .3, .3, .36], 1, 0),
        'E4': cell('E4', '채혈실', [.4, .3, .6, .36], 1, 1),
        'E5': cell('E5', '위치', [.1, .2, .3, .25], 0, 0, 'columnHeader'),
        'E6': cell('E6', '가셔야 할 곳', [.4, .2, .6, .25], 0, 1, 'columnHeader'),
    }


class EvidenceAuditTests(unittest.TestCase):
    def test_centred_wrap_uses_complete_cell_without_changing_evidence(self):
        sources = centred_name()
        before = deepcopy(sources)
        self.assertTrue(name_supported(sources, ['E1', 'E2'], '유방센터외 과', '유방센터외과'))
        self.assertEqual(sources, before)

    def test_centred_wrap_does_not_omit_or_invent_words(self):
        for change in ['missing_line', 'extra_text', 'wrong_name', 'other_page', 'other_image', 'partial_input']:
            sources = centred_name()
            ids, value = ['E1', 'E2'], '유방센터외과'
            if change == 'missing_line': ids = ['E1']
            if change == 'extra_text': sources['E3'] = replace(sources['E3'], text='유방센터외 소아 과')
            if change == 'wrong_name': value = '유방센터내과'
            if change == 'other_page': sources['E3'] = replace(sources['E3'], page=2)
            if change == 'other_image': sources['E3'] = replace(sources['E3'], source_id='other:p:table:E3')
            if change == 'partial_input': sources['E3'] = replace(sources['E3'], input_needs_review=True)
            self.assertFalse(name_supported(sources, ids, value, value), change)

    def test_centred_wrap_retains_reading_uncertainty(self):
        sources = centred_name()
        sources['E2'] = replace(sources['E2'], low_confidence_words=['과'])
        _, meta = _check_field(_Checker(sources), field('유방센터외과', '유방센터외 과', ['E1', 'E2']), 'department')
        self.assertTrue(meta['needs_review'])
        self.assertEqual(meta['review_reason'], 'low_confidence')

    def test_location_joins_only_adjacent_location_columns(self):
        sources = location_row()
        value = '본관2층 채혈실'
        self.assertTrue(name_supported(sources, ['E1', 'E2'], value, value, target='location'))
        for target in [None, 'exam_name', 'department']:
            self.assertFalse(name_supported(sources, ['E1', 'E2'], value, value, target=target))
        self.assertFalse(name_supported(sources, ['E1', 'E2'], value, '본관3층 채혈실', target='location'))

    def test_location_does_not_cross_rows_tables_or_semantic_columns(self):
        for change in ['row', 'table', 'column', 'header', 'no_header', 'missing_part', 'partial_cell',
                       'page', 'input', 'header_input', 'header_reading', 'header_handwriting']:
            sources = location_row()
            pos = sources['E4'].table_position
            ids = ['E1', 'E2']
            if change == 'row': sources['E4'] = replace(sources['E4'], table_position=replace(pos, row=2))
            if change == 'table': sources['E4'] = replace(sources['E4'], table_position=replace(pos, table_id='other'))
            if change == 'column': sources['E4'] = replace(sources['E4'], table_position=replace(pos, column=2))
            if change == 'header': sources['E6'] = replace(sources['E6'], text='검사명')
            if change == 'no_header': sources.pop('E6')
            if change == 'missing_part': ids = ['E2']
            if change == 'partial_cell': sources['E4'] = replace(sources['E4'], text='채혈실 또는 주사실')
            if change == 'page': sources['E4'] = replace(sources['E4'], page=2)
            if change == 'input': sources['E4'] = replace(sources['E4'], input_needs_review=True)
            if change == 'header_input': sources['E6'] = replace(sources['E6'], input_needs_review=True)
            if change == 'header_reading': sources['E6'] = replace(sources['E6'], low_confidence_words=['곳'])
            if change == 'header_handwriting': sources['E6'] = replace(sources['E6'], handwritten=True)
            self.assertFalse(name_supported(sources, ids, '본관2층 채혈실', '본관2층 채혈실', target='location'), change)

    def test_location_keeps_low_confidence_and_model_conflict(self):
        for mode in ['reading', 'conflict']:
            sources = location_row()
            raw = field('본관2층 채혈실', '본관2층 채혈실', ['E1', 'E2'])
            if mode == 'reading': sources['E1'] = replace(sources['E1'], low_confidence_words=['2층'])
            else: raw.update(status='needs_review', review_reason='conflict')
            _, meta = _check_field(_Checker(sources), raw, 'location')
            self.assertTrue(meta['needs_review'])

    def test_one_resolved_clause_can_rejoin_its_unresolved_companion(self):
        lines = ['수속 장소: [평일] 본관 창구', '[주말] 별관 창구']
        result = split_plan(lines, lines, refs=[['E1'], ['E1', 'E2']], conditions=['[평일]', '[주말]'])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['text'], '\n'.join(lines))
        self.assertFalse(result[0]['needs_review'])
        self.assertEqual(result[0]['condition'], '[평일] / [주말]')
        bad = split_plan(lines, [lines[0], '[주말] 본관 창구'], refs=[['E1'], ['E1', 'E2']],
                         conditions=['[평일]', '[주말]'])
        self.assertTrue(any(row['needs_review'] for row in bad))

    def test_heading_decoration_is_restored_with_all_conditions(self):
        for heading in ['◆ 진료예약', '다음 검사 일정 안내']:
            actual = instruction([heading, '본인 대면진료가 원칙입니다.'], '본인 대면진료가 원칙입니다.')
            self.assertFalse(actual['needs_review'])
            self.assertEqual(actual['text'], heading + '\n본인 대면진료가 원칙입니다.')
        for text in ['주말이면 약을 드시지 마세요.', '물은 마시지 마세요.']:
            actual = instruction(['◆ 진료예약', text], text.replace('않', '').replace('마시지 마세요', '마시세요').replace('드시지 마세요', '드세요'))
            self.assertTrue(actual['needs_review'])


if __name__ == '__main__':
    unittest.main()
