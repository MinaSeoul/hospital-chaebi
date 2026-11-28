from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.evidence_text import instruction_sources, name_supported
from server.services.plan_builder import _Checker, _check_field, _check_time, build_plan
from server.services.vision import EvidenceItem, VisionResult
from server.tests.test_plans import field, document, model_output, plan_from


FIRST = '당일 ( 11:30 )시 부터 금식'
SECOND = '소량의 물은 섭취하셔도 됩니다.'


def item(key, text, box, *, kind='line', frame='doc:page:ocr', **kwargs):
    part = {'table_cell': 'table', 'selection_mark': 'mark'}.get(kind, 'line')
    return EvidenceItem(short_id=key, source_id=f'{frame}:{part}:{key}', kind=kind,
                        page=1, text=text, bbox=box, **kwargs)


def table_evidence(token=''):
    return {
        'E1': item('E1', FIRST, [.16, .58, .37, .60]),
        'E2': item('E2', SECOND, [.21, .61, .42, .63]),
        'E3': item('E3', token + FIRST + ' ' + SECOND, [.13, .57, .46, .64], kind='table_cell'),
        'E4': item('E4', '', [.14, .58, .15, .60], kind='selection_mark',
                   state='selected', selection_confidence=.98),
    }


def checked_instruction(evidence, text=FIRST + '\n' + SECOND, *, ids=None, condition=None,
                        status='extracted', reason=None):
    output = model_output(doc_type='care_guide', events=[], contacts=[], instructions=[{
        'text': text, 'category': 'care', 'evidence_ids': ids or list(evidence),
        'applies_to': None, 'condition': condition, 'status': status, 'review_reason': reason,
    }])
    result = VisionResult(document_id='doc', output=output, evidence=evidence, usage={})
    plan = build_plan(plan_id='test', results=[result], page_counts=[1], file_ids=[['page']])
    return plan.model_dump(mode='json', exclude_unset=True)


def wrapped_name():
    return {
        'E1': item('E1', '검사항목: 종합검진(남)-B,', [.19, .22, .68, .23]),
        'E2': item('E2', '위수면내시경, 복부CT', [.19, .232, .79, .242]),
    }


NAME = '종합검진(남)-B, 위수면내시경, 복부CT'


class OverlappingEvidenceTests(unittest.TestCase):
    def test_cell_and_its_lines_are_compared_once_without_losing_evidence(self):
        for token in ['', ':selected: ']:
            with self.subTest(token=token):
                evidence = table_evidence(token)
                before = deepcopy(evidence)
                plan = checked_instruction(evidence)
                instruction = plan['instructions'][0]
                self.assertFalse(instruction['needs_review'])
                self.assertEqual(instruction['text'], FIRST + '\n' + SECOND)
                self.assertEqual(len(instruction['evidence_ids']), 4)
                self.assertEqual(len(plan['evidence']), 4)
                self.assertEqual(evidence, before)

    def test_same_text_on_a_different_row_page_or_image_is_not_removed(self):
        for change in [dict(bbox=[.13, .1, .46, .17]), dict(page=2),
                       dict(source_id='other:page:ocr:table:E3'), dict(bbox=None)]:
            evidence = table_evidence()
            evidence['E3'] = replace(evidence['E3'], **change)
            self.assertIn('E3', dict(instruction_sources(evidence, list(evidence), .8)))
            self.assertTrue(checked_instruction(evidence)['instructions'][0]['needs_review'])

    def test_partial_or_changed_cell_text_is_not_discarded(self):
        for text in [FIRST + ' 물은 마시지 마세요.', FIRST + ' ' + SECOND + ' 단, 소아 제외.',
                     FIRST.replace('11:30', '10:30') + ' ' + SECOND]:
            evidence = table_evidence()
            evidence['E3'] = replace(evidence['E3'], text=text)
            self.assertTrue(checked_instruction(evidence)['instructions'][0]['needs_review'])

    def test_cell_repeating_one_whole_line_keeps_the_other_line(self):
        evidence = table_evidence()
        evidence['E3'] = replace(evidence['E3'], text=FIRST)
        result = checked_instruction(evidence)['instructions'][0]
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], FIRST + '\n' + SECOND)

    def test_selection_requires_reliable_cited_mark_inside_the_cell(self):
        cases = [dict(state='unselected'), dict(state='unknown'), dict(selection_confidence=.5),
                 dict(selection_confidence=None), dict(bbox=[.8, .8, .9, .9]), dict(page=2),
                 dict(source_id='other:page:ocr:mark:E4')]
        for change in cases:
            evidence = table_evidence(':selected: ')
            evidence['E4'] = replace(evidence['E4'], **change)
            self.assertTrue(checked_instruction(evidence)['instructions'][0]['needs_review'], change)
        evidence = table_evidence(':selected: ')
        self.assertTrue(checked_instruction(evidence, ids=['E1', 'E2', 'E3'])['instructions'][0]['needs_review'])

    def test_mixed_selection_tokens_cannot_be_replaced_by_one_selected_mark(self):
        for token in [':unselected: ', ':unselected: :selected: ', ':selected: :selected: ']:
            self.assertTrue(checked_instruction(table_evidence(token))['instructions'][0]['needs_review'])

    def test_condition_negation_and_quantity_changes_still_fail(self):
        evidence = table_evidence(':selected: ')
        for text in [FIRST, SECOND, (FIRST + SECOND).replace('11:30', '10:30'),
                     (FIRST + SECOND).replace('소량의', '다량의'),
                     (FIRST + SECOND).replace('됩니다', '안 됩니다')]:
            self.assertTrue(checked_instruction(evidence, text)['instructions'][0]['needs_review'])
        self.assertTrue(checked_instruction(evidence, condition='소아인 경우')['instructions'][0]['needs_review'])

    def test_uncertainty_in_a_line_is_not_hidden_by_its_duplicate_cell(self):
        evidence = table_evidence(':selected: ')
        evidence['E1'] = replace(evidence['E1'], low_confidence_words=['11:30'])
        result = checked_instruction(evidence)['instructions'][0]
        self.assertTrue(result['needs_review'])
        self.assertEqual(result['review_reason'], 'low_confidence')

    def test_page_or_model_uncertainty_is_preserved(self):
        evidence = table_evidence(':selected: ')
        evidence['E3'] = replace(evidence['E3'], input_needs_review=True)
        self.assertTrue(checked_instruction(evidence)['instructions'][0]['needs_review'])
        for reason in ['ambiguous', 'conflict', 'illegible']:
            result = checked_instruction(table_evidence(), status='needs_review', reason=reason)['instructions'][0]
            self.assertTrue(result['needs_review'])
            self.assertEqual(result['review_reason'], reason)


class WrappedNameTests(unittest.TestCase):
    def test_adjacent_lines_can_establish_one_name_regardless_of_citation_order(self):
        evidence = wrapped_name()
        for ids in [['E1', 'E2'], ['E2', 'E1']]:
            value, meta = _check_field(_Checker(evidence), field(NAME, NAME, ids), 'exam_name')
            self.assertEqual(value, NAME)
            self.assertFalse(meta['needs_review'])
            self.assertEqual(meta['evidence_ids'], ids)

    def test_column_page_and_image_changes_do_not_join_names(self):
        for change in [dict(bbox=[.6, .232, .95, .242]), dict(page=2),
                       dict(source_id='other:page:ocr:line:E2'), dict(bbox=None),
                       dict(bbox=[.19, .28, .79, .29]), dict(bbox=[.19, .22, .79, .23]),
                       dict(bbox=[.19, .232, .79, float('nan')])]:
            evidence = wrapped_name()
            evidence['E2'] = replace(evidence['E2'], **change)
            self.assertFalse(name_supported(evidence, ['E1', 'E2'], NAME, NAME), change)

    def test_uncited_intervening_text_and_ambiguous_continuations_block_join(self):
        for other in [item('E3', '소아만', [.19, .23, .4, .232]),
                      item('E3', '별도 검사', [.19, .232, .5, .242])]:
            evidence = wrapped_name()
            evidence['E3'] = other
            ids = ['E1', 'E2'] if other.text == '소아만' else list(evidence)
            self.assertFalse(name_supported(evidence, ids, NAME, NAME))

    def test_wrapping_does_not_allow_renaming_or_omitting_parts(self):
        for value in [NAME.replace('남', '여'), NAME.replace('-B,', ','),
                      NAME.replace('위수면내시경, ', ''), NAME.replace('복부CT', '흉부CT')]:
            self.assertFalse(name_supported(wrapped_name(), ['E1', 'E2'], NAME, value))

    def test_adjacent_table_rows_are_not_one_wrapped_name(self):
        evidence = wrapped_name()
        evidence['E3'] = item('E3', evidence['E1'].text, [.18, .219, .8, .231], kind='table_cell')
        evidence['E4'] = item('E4', evidence['E2'].text, [.18, .231, .8, .243], kind='table_cell')
        self.assertFalse(name_supported(evidence, ['E1', 'E2'], NAME, NAME))
        del evidence['E4']
        self.assertFalse(name_supported(evidence, ['E1', 'E2'], NAME, NAME))
        evidence['E3'] = replace(evidence['E3'], text=NAME, bbox=[.18, .219, .8, .243])
        self.assertTrue(name_supported(evidence, ['E1', 'E2'], NAME, NAME))

    def test_center_aligned_wrap_inside_one_table_cell_is_one_name(self):
        evidence = {
            'E1': item('E1', '유방센터외', [.728, .409, .789, .421]),
            'E2': item('E2', '과', [.753, .422, .766, .432]),
            'E3': item('E3', '유방센터외 과', [.72, .405, .80, .436], kind='table_cell'),
        }
        self.assertTrue(name_supported(evidence, ['E1', 'E2'], '유방센터외\n과', '유방센터외과'))
        evidence['E3'] = replace(evidence['E3'], text='유방센터외 2 과')
        self.assertFalse(name_supported(evidence, ['E1', 'E2'], '유방센터외\n과', '유방센터외과'))
        evidence['E3'] = replace(evidence['E3'], text='유방센터외 과', bbox=[.72, .405, .80, .421])
        self.assertFalse(name_supported(evidence, ['E1', 'E2'], '유방센터외\n과', '유방센터외과'))

    def test_table_cell_does_not_fill_in_an_uncited_line(self):
        evidence = {
            'E1': item('E1', '유방센터외', [.728, .409, .789, .421]),
            'E2': item('E2', '과', [.753, .422, .766, .432]),
            'E3': item('E3', '소화기내', [.735, .434, .785, .446]),
            'E4': item('E4', '유방센터외 과 소화기내', [.72, .405, .80, .450], kind='table_cell'),
        }
        self.assertFalse(name_supported(evidence, ['E1', 'E3'], '유방센터외\n과', '유방센터외과'))
        self.assertTrue(name_supported(evidence, ['E1', 'E2', 'E3'], '유방센터외\n과', '유방센터외과'))

    def test_existing_name_uncertainty_reason_is_preserved(self):
        for reason in ['ambiguous', 'illegible', 'conflict']:
            _, meta = _check_field(_Checker(wrapped_name()),
                                  field(None, NAME, ['E1', 'E2'], 'needs_review', reason), 'exam_name')
            self.assertEqual(meta['review_reason'], reason)

    def test_parentheses_only_formatting_keeps_all_name_characters(self):
        raw, value = '(암병원 3층) 두경부암센터)', '암병원 3층 두경부암센터'
        evidence = {'E1': item('E1', '진료장소: ' + raw, [.1, .1, .8, .15])}
        checked, meta = _check_field(_Checker(evidence), field(value, raw, ['E1']), 'location')
        self.assertEqual(checked, value)
        self.assertFalse(meta['needs_review'])
        for changed in ['암병원 2층 두경부암센터', '암병원 두경부암센터', '암병원 3층 암센터']:
            self.assertFalse(name_supported(evidence, ['E1'], raw, changed))

    def test_raw_text_and_value_must_be_supported_together(self):
        evidence = wrapped_name()
        evidence['E2'] = replace(evidence['E2'], bbox=[.6, .6, .9, .62])
        self.assertFalse(name_supported(evidence, ['E1', 'E2'], '종합검진(남)-B', '복부CT'))

    def test_name_join_keeps_weak_ocr_and_input_warnings(self):
        for change in [dict(low_confidence_words=['복부CT']), dict(input_needs_review=True)]:
            evidence = wrapped_name()
            evidence['E2'] = replace(evidence['E2'], **change)
            _, meta = _check_field(_Checker(evidence), field(NAME, NAME, list(evidence)), 'exam_name')
            self.assertTrue(meta['needs_review'])

    def test_clear_independent_repetition_can_still_support_a_name(self):
        evidence = {
            'E1': item('E1', '시험병원', [.1, .1, .5, .15], low_confidence_words=['시험병원']),
            'E2': item('E2', '시험병원', [.1, .7, .5, .75]),
        }
        _, meta = _check_field(_Checker(evidence), field('시험병원', '시험병원', list(evidence)), 'hospital')
        self.assertFalse(meta['needs_review'])

    def test_same_physical_cell_cannot_hide_a_weak_name(self):
        evidence = {
            'E1': item('E1', '시험병원', [.1, .1, .5, .15], low_confidence_words=['시험병원']),
            'E2': item('E2', '시험병원', [.09, .09, .51, .16], kind='table_cell'),
        }
        _, meta = _check_field(_Checker(evidence), field('시험병원', '시험병원', list(evidence)), 'hospital')
        self.assertTrue(meta['needs_review'])

    def test_dates_and_times_are_not_assembled_by_the_name_rule(self):
        evidence = wrapped_name()
        evidence['E1'] = replace(evidence['E1'], text='2026년')
        evidence['E2'] = replace(evidence['E2'], text='11월 25일')
        value, meta = _check_field(_Checker(evidence), field('2026-11-25', '2026년 11월 25일', list(evidence)), 'date')
        self.assertIsNone(value)
        self.assertTrue(meta['needs_review'])
        evidence['E1'] = replace(evidence['E1'], text='오후')
        evidence['E2'] = replace(evidence['E2'], text='9시')
        result = _check_time(_Checker(evidence), {'kind': 'appointment', 'start': '21:00', 'end': None,
                            'raw_text': '오후 9시', 'evidence_ids': list(evidence), 'status': 'extracted'})
        self.assertIsNone(result['start'])
        self.assertTrue(result['needs_review'])

    def test_unknown_citation_is_not_silently_ignored_for_fields_time_or_contact(self):
        output = model_output()
        output['events'][0]['fields']['department']['evidence_ids'].append('invented')
        output['events'][0]['times'][0]['evidence_ids'].append('invented')
        output['contacts'][0]['evidence_ids'].append('invented')
        plan = plan_from((document(), output))
        self.assertTrue(plan['events'][0]['fields']['department']['needs_review'])
        self.assertTrue(plan['events'][0]['times'][0]['needs_review'])
        self.assertTrue(plan['contacts'][0]['needs_review'])
