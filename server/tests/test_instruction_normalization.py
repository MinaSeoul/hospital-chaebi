from copy import deepcopy
import re
import unittest

from server.services.plan_builder import _Checker
from server.services.vision import collect_evidence
from server.tests.test_instruction_context import split_plan
from server.tests.test_instruction_headings import instruction
from server.tests.test_plans import document


FIRST = '검사 중 불편하면 호출벨을 누르시고,'
SECOND = '가능하면 보호자를 동반해 주십시오.'
SOURCE = FIRST + ' ' + SECOND


class InstructionNormalizationTests(unittest.TestCase):
    def test_coordinated_clauses_restore_one_source_with_both_conditions(self):
        for texts, conditions in [([FIRST, SECOND], ['검사 중 불편하면', '가능하면']),
                                  ([SECOND, FIRST], ['가능하면', '검사 중 불편하면'])]:
            with self.subTest(texts=texts):
                items = split_plan([SOURCE], texts, conditions=conditions)
                self.assertEqual(len(items), 1)
                self.assertEqual(items[0]['text'], SOURCE)
                self.assertEqual(items[0]['condition'], '검사 중 불편하면 / 가능하면')
                self.assertFalse(items[0]['needs_review'])
                self.assertEqual(len(items[0]['evidence_ids']), 1)

    def test_arbitrary_fragment_boundaries_preserve_negation_quantity_and_parentheses(self):
        sources = ['약은 2.5mL 이상 복용하지 마세요.',
                   '물을 마시세요(단, 예외가 있습니다. 병원에 확인하세요).']
        for source in sources:
            for cut in range(1, len(source)):
                if source[cut - 1:cut + 1].strip() != source[cut - 1:cut + 1]:
                    continue
                if not all(re.search(r'[가-힣\dA-Za-z]', part) for part in [source[:cut], source[cut:]]):
                    continue
                with self.subTest(source=source, cut=cut):
                    items = split_plan([source], [source[:cut], source[cut:]])
                    self.assertEqual(len(items), 1)
                    self.assertEqual(items[0]['text'], source)
                    self.assertFalse(items[0]['needs_review'])

    def test_omitted_or_changed_body_never_recovers(self):
        variants = [[FIRST, SECOND.replace('가능하면 ', '')],
                    [FIRST.replace('불편하면', '불편하지 않으면'), SECOND],
                    [FIRST, SECOND.replace('동반해', '동반하지')],
                    [FIRST], [FIRST, FIRST], [FIRST, SECOND, SECOND]]
        for parts in variants:
            with self.subTest(parts=parts):
                self.assertTrue(all(i['needs_review'] for i in split_plan([SOURCE], parts)))
        source = '약은 2.5mL 이상 복용하지 마세요.'
        self.assertTrue(all(i['needs_review'] for i in split_plan([source], ['약은 2.', '6mL 이상 복용하지 마세요.'])))

    def test_unknown_conditions_or_separate_targets_are_not_recovered(self):
        for kwargs in [dict(conditions=['검사 중 불편하지 않으면', '가능하면']),
                       dict(scopes=[['a1'], ['a2']]),
                       dict(refs=[['E1', 'unknown'], ['E1']]),
                       dict(reasons=['conflict', None]), dict(reasons=[None, 'illegible'])]:
            with self.subTest(kwargs=kwargs):
                self.assertTrue(all(i['needs_review'] for i in split_plan([SOURCE], [FIRST, SECOND], **kwargs)))

    def test_actual_uncertainty_and_selection_checks_survive_recombination(self):
        for kwargs in [dict(weak={1: '불편하면'}), dict(partial=True),
                       dict(mark='unselected'), dict(mark='unknown'),
                       dict(mark='selected', score=.5)]:
            with self.subTest(kwargs=kwargs):
                items = split_plan([SOURCE], [FIRST, SECOND], **kwargs)
                self.assertEqual(len(items), 1)
                self.assertEqual(items[0]['text'], SOURCE)
                self.assertTrue(items[0]['needs_review'])

    def test_standalone_sentences_are_not_unnecessarily_combined(self):
        parts = ['예약증을 준비하세요.', '접수창구로 오세요.']
        items = split_plan([' '.join(parts)], parts)
        self.assertEqual([item['text'] for item in items], parts)
        self.assertTrue(all(not item['needs_review'] for item in items))

    def test_mixed_categories_keep_specific_category_and_original_input(self):
        doc = document('normalization', [SOURCE])
        raw = [{'text': text, 'category': category, 'condition': condition,
                'applies_to': None, 'evidence_ids': ['E1'], 'context_evidence_ids': [],
                'status': 'extracted', 'review_reason': None}
               for text, category, condition in [(FIRST, 'caution', '검사 중 불편하면'),
                                                  (SECOND, 'other', '가능하면')]]
        before = deepcopy(raw)
        checker = _Checker(collect_evidence(doc))
        combined = checker.coalesce_instructions(raw, [])
        self.assertEqual(raw, before)
        self.assertEqual(len(combined), 1)
        self.assertEqual(combined[0]['category'], 'caution')
        self.assertEqual(checker.instruction_texts(combined), [SOURCE])
        self.assertEqual(checker.coalesce_instructions(combined, []), combined)
        raw[1]['category'] = 'medication'
        combined = checker.coalesce_instructions(raw, [])
        self.assertEqual(len(combined), 1)
        self.assertEqual(combined[0]['category'], 'caution')
        self.assertEqual(combined[0]['condition'], '검사 중 불편하면 / 가능하면')
        self.assertEqual(checker.instruction_texts(combined), [SOURCE])
        raw[1]['category'] = 'bring'
        self.assertEqual(checker.coalesce_instructions(raw, []), raw)

    def test_different_source_sets_are_not_merged_as_one_paragraph(self):
        parts = ['검사 전 금식하시고,', '당뇨가 있으면 병원에 문의하세요.']
        items = split_plan(parts, parts, refs=[['E1'], ['E1', 'E2']])
        self.assertEqual(len(items), 2)
        self.assertTrue(items[1]['needs_review'])

    def test_decorative_bullets_and_terminal_period_restore_source_spelling(self):
        body = '예약증을 준비해 주십시오.'
        for bullet in ['◆', '•', '‣']:
            for text in [body, body[:-1], body.replace(' ', '\n')]:
                with self.subTest(bullet=bullet, text=text):
                    source = bullet + ' ' + body
                    result = instruction([source], text)
                    self.assertFalse(result['needs_review'])
                    self.assertEqual(result['text'], source)
        result = instruction([body], body[:-1])
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], body)

    def test_checkbox_choice_and_semantic_punctuation_cannot_be_stripped(self):
        for marker in ['□', '■', '☑', '✓', '○', '●', 'X', ':selected:', ':unselected:', '-']:
            with self.subTest(marker=marker):
                self.assertTrue(instruction([marker + ' 금식하십시오.'], '금식하십시오.')['needs_review'])
        for source, text in [('약 2.5mL', '약 25mL'), ('검사 3~4시간 전', '검사 34시간 전'),
                             ('금식하지 마세요?', '금식하지 마세요'),
                             ('물, 껌 제외', '물 껌 제외'), ('A/B 검사', 'AB 검사')]:
            self.assertTrue(instruction([source], text)['needs_review'])

    def test_bullet_normalization_does_not_hide_conditions_or_uncertainty(self):
        source = '◆ 물을 2mL 이상 마시지 마세요.'
        for text in ['물을 마시지 마세요.', '물을 2mL 이상 마시세요.', '물을 20mL 이상 마시지 마세요.']:
            self.assertTrue(instruction([source], text)['needs_review'])
        for kwargs in [dict(weak={1: '마시지'}), dict(partial=True), dict(reason='conflict'),
                       dict(mark='unselected'), dict(mark='selected', score=.4)]:
            self.assertTrue(instruction([source], source[2:], **kwargs)['needs_review'])

    def test_known_heading_is_not_lost_during_presentation_recovery(self):
        for text in ['물을 마시지 마세요.', '주의사항\n물을 마시지 마세요.']:
            result = instruction(['주의사항', '◆ 물을 마시지 마세요.'], text)
            self.assertFalse(result['needs_review'])
            self.assertEqual(result['text'], '주의사항\n◆ 물을 마시지 마세요.')
