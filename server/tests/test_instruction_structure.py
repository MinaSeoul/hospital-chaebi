from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.evidence_text import TablePosition, instruction_headers, table_positions
from server.services.plan_builder import _Checker, build_plan
from server.services.vision import VisionResult, collect_evidence
from server.tests.test_evidence_text import checked_instruction, item
from server.tests.test_instruction_headings import instruction
from server.tests.test_plans import document, model_output


DETAIL = '당일 ( 07:15 )시 부터 금식'
WATER = '소량의 물은 섭취하셔도 됩니다.'


def fasting_evidence():
    return {
        'E1': item('E1', DETAIL, [.21, .57, .46, .59]),
        'E2': item('E2', WATER, [.27, .60, .54, .62]),
        'E3': item('E3', '검사 ( 전일 , 당일 ) 07:15 시 부터 금식', [.26, .17, .55, .195]),
        'E4': item('E4', '', [.24, .18, .25, .19], kind='selection_mark',
                   state='selected', selection_confidence=.98),
        'E5': item('E5', '', [.19, .575, .20, .585], kind='selection_mark',
                   state='selected', selection_confidence=.98),
    }


def fasting_result(evidence, text=DETAIL + '\n' + WATER, **kwargs):
    return checked_instruction(evidence, text, **kwargs)['instructions'][0]


def column_evidence(body='8시간', *, header='금식'):
    return {
        'E1': item('E1', header, [.22, .12, .28, .14]),
        'E2': item('E2', body, [.22, .32, .28, .34]),
        'E3': item('E3', header, [.20, .10, .30, .16], kind='table_cell',
                   table_position=TablePosition('table1', 'columnHeader', 0, 2)),
        'E4': item('E4', body, [.20, .30, .30, .36], kind='table_cell',
                   table_position=TablePosition('table1', None, 1, 2)),
    }


class RepeatedFastingTests(unittest.TestCase):
    def test_repeated_form_and_checked_detail_are_compared_once(self):
        evidence = fasting_evidence()
        before = deepcopy(evidence)
        plan = checked_instruction(evidence, DETAIL + '\n' + WATER)
        self.assertFalse(plan['instructions'][0]['needs_review'])
        self.assertEqual(plan['instructions'][0]['text'], DETAIL + '\n' + WATER)
        self.assertEqual(len(plan['instructions'][0]['evidence_ids']), 5)
        self.assertEqual(len(plan['evidence']), 5)
        self.assertEqual(evidence, before)

    def test_other_clocks_and_both_explicit_day_choices_follow_the_same_rule(self):
        for day in ['전일', '당일']:
            for clock in ['00:10', '13:45', '23:59']:
                evidence = fasting_evidence()
                text = DETAIL.replace('당일', day).replace('07:15', clock)
                evidence['E1'] = replace(evidence['E1'], text=text)
                evidence['E3'] = replace(evidence['E3'], text=evidence['E3'].text.replace('07:15', clock))
                self.assertFalse(fasting_result(evidence, text + '\n' + WATER)['needs_review'])

    def test_complete_quote_that_keeps_both_forms_is_not_shortened(self):
        evidence = fasting_evidence()
        text = '\n'.join([DETAIL, WATER, evidence['E3'].text])
        result = fasting_result(evidence, text)
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], text)

    def test_changed_time_or_day_and_omitted_water_are_not_accepted(self):
        for text in [DETAIL, WATER, (DETAIL + WATER).replace('07:15', '08:15'),
                     (DETAIL + WATER).replace('당일', '전일'), (DETAIL + WATER).replace('소량', '다량'),
                     (DETAIL + WATER).replace('됩니다', '안 됩니다')]:
            self.assertTrue(fasting_result(fasting_evidence(), text)['needs_review'], text)

    def test_extra_conditions_negations_and_conflicting_times_cannot_be_dropped(self):
        for text in ['검사 ( 전일 , 당일 ) 08:15 시 부터 금식',
                     '소아만 검사 ( 전일 , 당일 ) 07:15 시 부터 금식',
                     '검사 ( 전일 , 당일 ) 07:15 시 부터 금식. 단, 물도 금지.',
                     '검사 ( 전일 , 당일 ) 07:15 시 부터 금식하지 않음',
                     '검사 ( 전일 , 당일 ) 27:15 시 부터 금식']:
            evidence = fasting_evidence()
            evidence['E3'] = replace(evidence['E3'], text=text)
            self.assertTrue(fasting_result(evidence)['needs_review'], text)
        evidence = fasting_evidence()
        evidence['E6'] = item('E6', '전일 ( 07:15 )시 부터 금식', [.21, .67, .46, .69])
        self.assertTrue(fasting_result(evidence)['needs_review'])

    def test_both_forms_need_selected_reliable_local_marks(self):
        for key in ['E4', 'E5']:
            for change in [dict(state='unselected'), dict(state='unknown'), dict(selection_confidence=.6),
                           dict(selection_confidence=None), dict(selection_confidence=1.1),
                           dict(bbox=[.8, .8, .9, .9]), dict(page=2),
                           dict(source_id='other:page:ocr:mark:1')]:
                evidence = fasting_evidence()
                evidence[key] = replace(evidence[key], **change)
                self.assertTrue(fasting_result(evidence)['needs_review'], (key, change))
            evidence = fasting_evidence()
            del evidence[key]
            self.assertTrue(fasting_result(evidence)['needs_review'])

    def test_other_page_or_image_is_not_a_duplicate(self):
        for change in [dict(page=2), dict(source_id='other:page:ocr:line:1'), dict(bbox=None)]:
            evidence = fasting_evidence()
            evidence['E3'] = replace(evidence['E3'], **change)
            self.assertTrue(fasting_result(evidence)['needs_review'])

    def test_weak_ocr_partial_input_model_reason_and_unknown_ids_stay_reviewable(self):
        for key in ['E1', 'E3']:
            for change in [dict(low_confidence_words=['07:15']), dict(input_needs_review=True)]:
                evidence = fasting_evidence()
                evidence[key] = replace(evidence[key], **change)
                self.assertTrue(fasting_result(evidence)['needs_review'])
        for reason in ['ambiguous', 'conflict', 'illegible']:
            result = fasting_result(fasting_evidence(), status='needs_review', reason=reason)
            self.assertEqual(result['review_reason'], reason)
        self.assertTrue(fasting_result(fasting_evidence(), ids=[*fasting_evidence(), 'unknown'])['needs_review'])
        self.assertTrue(fasting_result(fasting_evidence(), condition='소아만')['needs_review'])


class TableInstructionTests(unittest.TestCase):
    def test_header_is_restored_with_column_relationship_and_all_original_evidence(self):
        for body in ['8시간', '불필요']:
            evidence = column_evidence(body)
            for ids in [['E1', 'E2'], ['E2', 'E1'], ['E3', 'E4'], ['E4', 'E3'], list(evidence)]:
                plan = checked_instruction(evidence, body, ids=ids)
                result = plan['instructions'][0]
                self.assertFalse(result['needs_review'])
                self.assertEqual(result['text'], '금식\n' + body)
                self.assertEqual(len(result['evidence_ids']), len(ids))

    def test_header_text_without_table_structure_does_not_establish_a_column(self):
        self.assertTrue(instruction(['금식', '8시간'], '8시간')['needs_review'])
        evidence = column_evidence()
        evidence['E4'] = replace(evidence['E4'], table_position=None)
        self.assertEqual(instruction_headers(evidence, ['E1', 'E2']), frozenset())

    def test_other_table_column_header_row_or_image_does_not_establish_context(self):
        for position in [TablePosition('other', None, 1, 2), TablePosition('table1', None, 1, 3),
                         TablePosition('table1', None, 0, 2), TablePosition('table1', 'columnHeader', 1, 2)]:
            evidence = column_evidence()
            evidence['E4'] = replace(evidence['E4'], table_position=position)
            self.assertTrue(checked_instruction(evidence, '8시간', ids=['E1', 'E2'])['instructions'][0]['needs_review'])
        for change in [dict(page=2), dict(source_id='other:page:ocr:line:2'), dict(bbox=None)]:
            evidence = column_evidence()
            evidence['E2'] = replace(evidence['E2'], **change)
            self.assertFalse(instruction_headers(evidence, ['E1', 'E2']))

    def test_header_does_not_license_omitting_exceptions_or_changing_values(self):
        evidence = column_evidence()
        evidence['E5'] = item('E5', '단, 의료진 지시에 따라 예외 가능', [.31, .30, .6, .36])
        for text in ['8시간', '금식\n8시간', '4시간\n단, 의료진 지시에 따라 예외 가능']:
            self.assertTrue(checked_instruction(evidence, text)['instructions'][0]['needs_review'])
        text = '8시간\n단, 의료진 지시에 따라 예외 가능'
        result = checked_instruction(evidence, text, condition='의료진 지시에 따라 예외 가능')['instructions'][0]
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], '금식\n' + text)
        for header in ['금식 금지', '소아만', '금식(당일)']:
            self.assertTrue(checked_instruction(column_evidence(header=header), '8시간')['instructions'][0]['needs_review'])

    def test_repeated_rows_cannot_hide_uncertain_ocr(self):
        evidence = column_evidence('불필요')
        evidence['E5'] = item('E5', '불필요', [.22, .42, .28, .44], low_confidence_words=['불'])
        evidence['E6'] = item('E6', '불필요', [.2, .4, .3, .46], kind='table_cell',
                             table_position=TablePosition('table1', None, 2, 2))
        for text in ['불필요', '금식\n불필요']:
            result = checked_instruction(evidence, text)['instructions'][0]
            self.assertTrue(result['needs_review'])
            self.assertEqual(result['review_reason'], 'low_confidence')

    def test_uncertainty_in_any_instruction_source_is_kept_even_if_a_clear_copy_exists(self):
        evidence = {'E1': item('E1', '약은 중단하지 마세요.', [.1, .1, .5, .15]),
                    'E2': item('E2', '약은 중단하지 마세요.', [.1, .3, .5, .35], low_confidence_words=['중단하지'])}
        result = checked_instruction(evidence, '약은 중단하지 마세요.')['instructions'][0]
        self.assertTrue(result['needs_review'])
        self.assertEqual(result['review_reason'], 'low_confidence')
        # Field matching can still use an independent clear repetition.
        self.assertFalse(_Checker(evidence).weak_text(list(evidence), '약은 중단하지 마세요.'))

    def test_collect_evidence_keeps_valid_single_cell_positions_only(self):
        doc = document(lines=['금식', '8시간'])
        ocr = doc.pages[0].ocr_input
        for raw in ocr['evidence']:
            raw['kind'] = 'table_cell'
        cells = [{'evidence_id': raw['id'], 'row_index': i, 'column_index': 2,
                  'kind': 'columnHeader' if i == 0 else None, 'row_span': 1, 'column_span': 1}
                 for i, raw in enumerate(ocr['evidence'])]
        ocr['tables'] = [{'id': 't1', 'cells': cells}]
        evidence = collect_evidence(doc)
        self.assertEqual(evidence['E1'].table_position, TablePosition('t1', 'columnHeader', 0, 2))
        self.assertEqual(evidence['E2'].table_position, TablePosition('t1', None, 1, 2))
        original = cells[0].copy()
        for change in [dict(row_index=-1), dict(column_index=True), dict(row_span=2), dict(column_span=2)]:
            cells[0] = {**original, **change}
            self.assertNotIn(cells[0]['evidence_id'], table_positions(ocr))


class AdministrativeHeadingTests(unittest.TestCase):
    def test_section_title_is_restored_with_body_and_original_evidence(self):
        for heading, body in [('▶ 진료 후 가실 곳', '원무수납창구\n수납 및 검사 접수 안내'),
                              ('▶ 예약된 검사', '검사 전 검사비를 수납하시기 바랍니다.')]:
            result = instruction([heading, body], body)
            self.assertFalse(result['needs_review'])
            self.assertEqual(result['text'], heading + '\n' + body)
            self.assertEqual(len(result['evidence_ids']), 2)

    def test_title_alone_conditions_and_changed_body_cannot_be_accepted(self):
        for lines, text in [(['▶ 예약된 검사'], '예약된 검사'),
                            (['▶ 예약된 검사', '소아인 경우', '수납하세요.'], '수납하세요.'),
                            (['▶ 예약된 검사', '수납하지 마세요.'], '수납하세요.'),
                            (['▶ 예약된 검사', '단, 입원 환자는 제외', '수납하세요.'], '수납하세요.')]:
            self.assertTrue(instruction(lines, text)['needs_review'])

    def test_unclear_exam_link_is_not_cleared_as_administrative_text(self):
        evidence = {'E1': item('E1', '▶ 예약된 검사', [.1, .1, .6, .15]),
                    'E2': item('E2', '검사 전 금식 X', [.1, .2, .6, .25])}
        for category, reason in [('fasting', 'unclear_event_link'), ('other', 'unclear_event_link'),
                                 ('fasting', 'conflict')]:
            output = model_output(events=[], contacts=[], instructions=[{
                'text': '검사 전 금식 X', 'evidence_ids': list(evidence), 'category': category,
                'condition': None, 'status': 'needs_review', 'review_reason': reason, 'applies_to': None,
            }])
            result = build_plan(plan_id='test', results=[VisionResult('doc', output, evidence)],
                                page_counts=[1], file_ids=[['page']]).model_dump()['instructions'][0]
            self.assertEqual(result['text'], '▶ 예약된 검사\n검사 전 금식 X')
            self.assertTrue(result['needs_review'])
            self.assertEqual(result['review_reason'], reason)
