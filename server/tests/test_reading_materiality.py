from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.reading_materiality import material_reading
from server.services.reading_validation import ReadingValidator
from server.services.validation_result import ReviewDecision
from server.services.visual_reading import apply_transcripts
from server.tests.test_evidence_text import item


class ReadingMaterialityTests(unittest.TestCase):
    def source(self, text='준비물: 예약 안내문을 가져오세요.'):
        return item('E1', text, [.1, .2, .8, .25], low_confidence_words=['안내문'])

    def apply(self, source=None, *, image_pages=(1,), text=None, **kwargs):
        source = source or self.source()
        evidence = {'E1': source}
        decision = ReviewDecision('extracted', None)
        ReadingValidator(evidence, image_pages=image_pages).apply_text(
            decision, ['E1'], text or source.text, require_all=True, **kwargs)
        return decision

    def test_exact_ordinary_image_quote_keeps_score_diagnostic_without_review(self):
        source = self.source()
        before = deepcopy(source)
        reading = ReadingValidator({'E1': source}, image_pages=[1])
        self.assertTrue(reading.weak_text(['E1'], source.text, require_all=True))
        decision = self.apply(source, category='bring')
        self.assertEqual(decision.status, 'extracted')
        self.assertIn('ocr_low_confidence', [issue.code for issue in decision.issues])
        self.assertEqual(source, before)
        self.assertTrue(reading.weak_text(['E1'], source.text, require_all=True))

    def test_primary_image_and_complete_printed_geometry_are_required(self):
        for change in [dict(page=2), dict(handwritten=True), dict(input_needs_review=True),
                       dict(kind='custom_field'), dict(bbox=None), dict(bbox=[0, 0, 0, 1]),
                       dict(bbox=[0, 0, float('nan'), 1])]:
            with self.subTest(change=change):
                self.assertEqual(self.apply(replace(self.source(), **change)).status, 'needs_review')
        self.assertEqual(self.apply(image_pages=()).reason, 'low_confidence')

    def test_partial_or_changed_instruction_is_not_an_exact_proof(self):
        source = self.source()
        for text in ['예약 안내문을 가져오세요.', '준비물: 예약 안내문을 보여 주세요.']:
            with self.subTest(text=text):
                self.assertEqual(self.apply(source, text=text).reason, 'low_confidence')

    def test_multiple_complete_lines_can_supply_the_exact_quote(self):
        sources = {'E1': self.source(), 'E2': item('E2', '신분증을 보여 주세요.', [.1, .3, .8, .35])}
        quote = '\n'.join(source.text for source in sources.values())
        decision = ReviewDecision('extracted', None)
        ReadingValidator(sources, image_pages=[1]).apply_text(decision, list(sources), quote, require_all=True)
        self.assertEqual(decision.status, 'extracted')
        sources['E2'].page = 2
        decision = ReviewDecision('extracted', None)
        ReadingValidator(sources, image_pages=[1]).apply_text(decision, list(sources), quote, require_all=True)
        self.assertEqual(decision.reason, 'low_confidence')

    def test_clear_disagreement_and_uncertain_rereading_remain_reviewable(self):
        for status, text, reason in [('clear', '준비물: 신분증을 가져오세요.', 'conflict'),
                                     ('uncertain', '', 'illegible')]:
            source = self.source()
            apply_transcripts({'E1': source}, [source], {
                'lines': [{'id': 'E1', 'status': status, 'text': text}]})
            self.assertEqual(self.apply(source).reason, reason)

    def test_only_complete_equivalent_views_are_deduplicated(self):
        first = self.source()
        for same_slot in [True, False]:
            duplicate = replace(first, short_id='E2', source_id='doc:page:ocr:table:E2', kind='table_cell',
                                bbox=[.09, .19, .81, .26] if same_slot else [.1, .5, .8, .55])
            evidence = {'E1': first, 'E2': duplicate}
            decision = ReviewDecision('extracted', None)
            ReadingValidator(evidence, image_pages=[1]).apply_text(
                decision, list(evidence), first.text, require_all=True)
            self.assertEqual(decision.status, 'extracted' if same_slot else 'needs_review')

    def test_existing_model_or_interpretation_review_is_preserved(self):
        source = self.source()
        for reason in ['conflict', 'illegible', 'ambiguous', 'insufficient_evidence']:
            decision = ReviewDecision('needs_review', reason)
            ReadingValidator({'E1': source}, image_pages=[1]).apply_text(
                decision, ['E1'], source.text, require_all=True)
            self.assertEqual(decision.reason, reason)
            self.assertEqual(decision.status, 'needs_review')

    def test_material_facts_remain_reviewable_even_with_an_exact_primary_quote(self):
        examples = [
            ('안내문을 2장 가져오세요.', None, None),
            ('안내문을 두 장 가져오세요.', None, None),
            ('안내문을 가져오지 마세요.', None, None),
            ('안내문이 아닌 신분증을 가져오세요.', None, None),
            ('단, 안내문이 있는 경우 가져오세요.', None, None),
            ('당뇨 환자는 안내문을 가져오세요.', None, None),
            ('검사 후 안내문을 보여 주세요.', None, None),
            ('안내문과 아스피린을 가져오세요.', None, None),
            ('물을 마시고 안내문을 가져오세요.', None, None),
            ('약을 복용하고 안내문을 가져오세요.', None, None),
            ('보호자와 동반하여 안내문을 가져오세요.', None, None),
            ('안내문을 가지고 병원에 문의하세요.', None, None),
            ('안내문을 가져오세요.', 'fasting', None),
            ('안내문을 가져오세요.', 'medication', None),
            ('안내문을 가져오세요.', 'bring', '해당자만'),
        ]
        for text, category, condition in examples:
            with self.subTest(text=text, category=category, condition=condition):
                self.assertEqual(self.apply(self.source(text), category=category,
                                            condition=condition).reason, 'low_confidence')

    def test_semantic_field_roles_protect_names_as_well_as_numbers(self):
        for target in ['date', 'time', 'appointment', 'arrive_by', 'check_in', 'hospital', 'exam_name', 'location']:
            source = self.source('안내문')
            decision = ReviewDecision('extracted', None)
            ReadingValidator({'E1': source}, image_pages=[1]).apply_score(
                decision, ['E1'], target, source.text, source.text)
            self.assertEqual(decision.reason, 'low_confidence', target)

    def test_hospital_identity_needs_independent_reading_to_resolve_a_score(self):
        source = replace(self.source('가상병원'), low_confidence_words=['가상'])
        evidence = {'E1': source}
        validator = ReadingValidator(evidence, image_pages=[1])
        decision = ReviewDecision('extracted', None)
        validator.apply_score(decision, ['E1'], 'hospital', source.text, source.text)
        self.assertEqual(decision.reason, 'low_confidence')
        self.assertIn('ocr_low_confidence', [issue.code for issue in decision.issues])
        apply_transcripts(evidence, [source], {
            'lines': [{'id': 'E1', 'status': 'clear', 'text': source.text}]})
        confirmed = ReviewDecision('extracted', None)
        validator.apply_score(confirmed, ['E1'], 'hospital', source.text, source.text)
        self.assertEqual(confirmed.status, 'extracted')
        self.assertEqual(source.low_confidence_words, ['가상'])

    def test_custom_score_keeps_actual_value_and_diagnostic_with_printed_image_support(self):
        source = self.source('가상병원')
        source.low_confidence_words = ['가상병원']
        custom = replace(source, short_id='C1', kind='custom_field', field_name='department',
                         field_value=source.text, confidence=.3, bbox=None)
        evidence = {'E1': source, 'C1': custom}
        decision = ReviewDecision('extracted', None)
        score = ReadingValidator(evidence, image_pages=[1]).apply_score(
            decision, list(evidence), 'department', source.text, source.text)
        self.assertEqual(score, .3)
        self.assertEqual(decision.status, 'extracted')
        self.assertEqual({issue.code for issue in decision.issues},
                         {'custom_low_confidence', 'ocr_low_confidence'})

    def test_preparation_label_does_not_make_an_ordinary_bring_quote_medical(self):
        self.assertFalse(material_reading('준비물: 예약 안내문을 가져오세요.', category='bring'))
        self.assertTrue(material_reading('물을 마시세요.'))

    def test_uncertain_symbols_need_the_existing_decoration_proof(self):
        source = replace(self.source('↓ 안내문을 가져오세요.'), low_confidence_words=['↓', '안내문'])
        self.assertEqual(self.apply(source).reason, 'low_confidence')
        self.assertEqual(self.apply(source, decoration_ids=['E1']).status, 'extracted')
        for text, symbol in [('안내문 ↓ 지참하세요.', '↓'), ('안내문 + 신분증을 가져오세요.', '+')]:
            source = replace(self.source(text), low_confidence_words=[symbol, '안내문'])
            self.assertEqual(self.apply(source, decoration_ids=['E1']).reason, 'low_confidence')

    def test_ordinary_word_punctuation_does_not_become_a_semantic_symbol(self):
        source = replace(self.source(), low_confidence_words=['가져오세요.'])
        self.assertEqual(self.apply(source).status, 'extracted')


if __name__ == '__main__':
    unittest.main()
