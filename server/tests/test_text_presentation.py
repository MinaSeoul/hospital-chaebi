from dataclasses import replace
import unittest

from server.services.instruction_validation import InstructionQuote, validate_instruction_quotes
from server.services.reading_validation import ReadingValidator
from server.services.text_presentation import comparison_text, decoration_word
from server.tests.test_evidence_text import item
from server.tests.test_instruction_headings import instruction
from server.tests.test_plans import document, model_output, plan_from


class TextPresentationTests(unittest.TestCase):
    def test_inline_heading_uncertainty_does_not_taint_unchanged_body(self):
        source = '◆ 주의사항 *** 당일 오전 1시20분부터 금식하십시오.'
        for word in ['항','***']:
            for text in [source, '당일 오전 1시20분부터 금식하십시오.']:
                result = instruction([source], text, weak={1:word})
                self.assertFalse(result['needs_review'])
                self.assertEqual(result['text'], source)
        for word in ['오전','1','20','금식']:
            self.assertTrue(instruction([source],source,weak={1:word})['needs_review'])
        for text in [source.replace('오전','오후'), source.replace('1시','2시'),
                     source.replace('금식하십시오','금식하지 마십시오')]:
            self.assertTrue(instruction([source],text)['needs_review'])

    def test_heading_token_in_body_still_needs_review_without_a_unique_position(self):
        source = '주의사항: 항응고제는 의사에게 문의하세요.'
        record = replace(item('E1',source,[.1,.2,.8,.3]),low_confidence_words=['항'])
        self.assertTrue(ReadingValidator({'E1':record}).assess(['E1'],source,require_all=True).weak_text)
        record = replace(record,low_confidence_ranges=[[3,4]])
        self.assertFalse(ReadingValidator({'E1':record}).assess(['E1'],source,require_all=True).weak_text)
        record = replace(record,low_confidence_ranges=[[6,7]])
        self.assertTrue(ReadingValidator({'E1':record}).assess(['E1'],source,require_all=True).weak_text)
        for change in [dict(handwritten=True),dict(input_needs_review=True)]:
            record = replace(record,low_confidence_ranges=[[3,4]],**change)
            self.assertTrue(ReadingValidator({'E1':record}).assess(['E1'],source,require_all=True).weak_text)

    def test_same_decoration_policy_for_low_scores_and_source_comparison(self):
        body = '당뇨가 있으면 검사 전 물을 마시지 마세요.'
        for symbol in ['◆', '•', '‣', '★', '☆', '※', '*', '♡', '♥']:
            for space in ['', ' ']:
                with self.subTest(symbol=symbol, space=space):
                    source = symbol + space + body
                    result = instruction([source], body, weak={1: symbol})
                    self.assertFalse(result['needs_review'])
                    self.assertEqual(result['text'], source)
                    self.assertFalse(instruction([source], source, weak={1: symbol})['needs_review'])
                    self.assertTrue(instruction([source], body, weak={1: '마시지'})['needs_review'])

    def test_marker_change_restores_source_without_changing_body(self):
        source = '※검사 전 안내문을 지참하세요.'
        result = instruction([source], '★ 검사 전 안내문을 지참하세요')
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], source)

    def test_decorated_floor_and_clock_preserve_numeric_value(self):
        for body in ['1층 응급실로 오세요.', '09:30까지 도착하세요.']:
            result = instruction(['★ ' + body], body, weak={1: '★'})
            self.assertFalse(result['needs_review'])
            self.assertEqual(result['text'], '★ ' + body)
            self.assertTrue(instruction(['★ ' + body], body.replace('1', '2').replace('09', '19'))['needs_review'])
        self.assertFalse(decoration_word('*** 1234', '***'))

    def test_field_and_instruction_reading_share_symbol_policy(self):
        evidence = replace(item('E1', '★ 본관 외래', [.1,.2,.7,.3]), low_confidence_words=['★'])
        checker = ReadingValidator({'E1': evidence})
        for require_all in [True, False]:
            self.assertFalse(checker.weak_text(['E1'], evidence.text, require_all=require_all))

    def test_fields_accept_decorated_quotes_but_reject_changed_numbers(self):
        doc, raw = document(), model_output()
        for field in raw['events'][0]['fields'].values():
            if field and field.get('raw_text'):
                field['raw_text'] = '★ ' + field['raw_text']
        raw['events'][0]['times'][0]['raw_text'] = '★ ' + raw['events'][0]['times'][0]['raw_text']
        event = plan_from((doc, raw))['events'][0]
        self.assertFalse(any(f['needs_review'] for f in event['fields'].values() if f))
        self.assertFalse(event['times'][0]['needs_review'])
        raw['events'][0]['fields']['date']['value'] = '2039-12-31'
        raw['events'][0]['times'][0]['start'] = '23:59'
        event = plan_from((doc, raw))['events'][0]
        self.assertIsNone(event['fields']['date']['value'])
        self.assertTrue(event['fields']['date']['needs_review'])
        self.assertIsNone(event['times'][0]['start'])
        self.assertTrue(event['times'][0]['needs_review'])

    def test_sentence_period_is_safe_but_decimal_is_not(self):
        text = '약은 2.5mL 이상 복용하지 마세요.'
        self.assertFalse(decoration_word(text, '.'))
        self.assertTrue(decoration_word(text, '.', span=[len(text)-1, len(text)]))
        self.assertFalse(decoration_word(text, '.', span=[4,5]))
        self.assertNotEqual(comparison_text(text), comparison_text(text.replace('2.5', '25')))
        result = instruction(['안내문을 지참하세요.'], '안내문을 지참하세요', weak={1: '.'})
        self.assertFalse(result['needs_review'])

    def test_repeated_symbol_requires_known_decorative_position(self):
        text = '* 안내문 * 표시를 확인하세요.'
        self.assertFalse(decoration_word(text, '*'))
        self.assertTrue(decoration_word(text, '*', span=[0,1]))
        self.assertFalse(decoration_word(text, '*', span=[6,7]))
        self.assertFalse(decoration_word(text, '*', span=[999,1000]))
        self.assertNotEqual(comparison_text(text), comparison_text(text.replace(' * 표시', ' 표시')))

    def test_mixed_word_and_handwritten_source_keep_reading_uncertainty(self):
        for kwargs in [dict(low_confidence_words=['※검사']),
                       dict(low_confidence_words=['※'], handwritten=True),
                       dict(low_confidence_words=['※'], input_needs_review=True)]:
            evidence = replace(item('E1', '※검사 안내문을 지참하세요.', [.1,.2,.7,.3]), **kwargs)
            self.assertTrue(ReadingValidator({'E1': evidence}).assess(
                ['E1'], evidence.text, require_all=True).weak_text)

    def test_only_proven_visual_list_arrows_are_equivalent(self):
        body = '안내문을 지참하세요.'
        for symbol in ['↓','□','■','✓','☑','○','●']:
            for visual in [False, True]:
                quote = InstructionQuote(body, ((0, symbol + ' ' + body),), None, None,
                                         decorations=frozenset({0}) if visual else frozenset())
                self.assertEqual(validate_instruction_quotes([quote])[0] is not None, visual)
                self.assertEqual(decoration_word(symbol + ' ' + body, symbol, visual=visual), visual)
        quote = replace(quote, literal_sources=frozenset({0}))
        self.assertIsNone(validate_instruction_quotes([quote])[0])

    def test_body_arrows_and_numeric_order_are_preserved(self):
        for source, text in [('초음파 먼저 → 위내시경', '위내시경 먼저 → 초음파'),
                             ('수치 ↓ 감소하면 문의하세요.', '수치 감소하면 문의하세요.'),
                             ('1. 접수 → 2. 검사', '2. 접수 → 1. 검사'),
                             ('↓50mg', '50mg')]:
            self.assertTrue(instruction([source], text)['needs_review'])
            self.assertNotEqual(comparison_text(source, visual=True), comparison_text(text, visual=True))

    def test_choices_and_numeric_punctuation_are_not_decoration(self):
        for symbol in ['□','■','✓','☑','○','●','-','+','×','1.','①']:
            source = symbol + ' 금식하십시오.'
            self.assertFalse(decoration_word(source, symbol))
            if symbol in ['-','+','×','1.','①']:
                self.assertFalse(decoration_word(source, symbol, visual=True))
            self.assertTrue(instruction([source], '금식하십시오.')['needs_review'])
        for source, wrong in [('09:30', '0930'), ('3~4시간 전', '34시간 전'),
                              ('2.5mL', '25mL'), ('물/껌 제외', '물껌 제외')]:
            self.assertTrue(instruction(['※ ' + source], wrong)['needs_review'])

    def test_omitted_condition_negation_number_or_order_still_fails(self):
        source = '※당뇨가 있으면 검사 3시간 전 물을 마시지 말고 접수부터 하세요.'
        for removed in ['당뇨가 있으면 ', '3시간 전 ', '지 말고', '부터']:
            self.assertTrue(instruction([source], source[1:].replace(removed, ''))['needs_review'])


if __name__ == '__main__':
    unittest.main()
