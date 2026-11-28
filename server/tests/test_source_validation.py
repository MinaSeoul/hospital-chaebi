import copy
import unittest

from server.tests.test_plans import candidate, document, field, model_output, plan_from
from server.services.vision import collect_evidence
from server.services.evidence_validation import times_in


class SourceValidationTests(unittest.TestCase):
    def test_field_label_in_full_quote_does_not_make_the_value_uncertain(self):
        out = model_output()
        out['events'][0]['fields']['location']['raw_text'] = '장소: 본관 2층 내과 접수'
        location = plan_from((document(weak={4:'장소'}), out))['events'][0]['fields']['location']
        self.assertFalse(location['needs_review'])
        location = plan_from((document(weak={4:'층'}), out))['events'][0]['fields']['location']
        self.assertEqual(location['review_reason'], 'low_confidence')

    def test_only_explicit_labels_can_be_excluded_from_reading_check(self):
        doc, out = document(weak={4:'아닌'}), model_output()
        text = '오전 검사가 아닌 경우 본관 2층 내과 접수'
        doc.pages[0].ocr_input['evidence'][3]['text'] = text
        out['events'][0]['fields']['location']['raw_text'] = text
        self.assertTrue(plan_from((doc, out))['events'][0]['fields']['location']['needs_review'])

    def test_decorative_marker_does_not_hide_real_uncertainty_or_change_instruction(self):
        for symbol, review in [('※',False),('♡',False),('X',True),('○',True),('✓',True),('−',True)]:
            doc, out = document(weak={5:symbol}), model_output()
            text = symbol + ' 준비물: 예약 안내문을 가져오세요.'
            doc.pages[0].ocr_input['evidence'][4]['text'] = text
            out['instructions'][0]['text'] = text
            item = plan_from((doc,out))['instructions'][0]
            self.assertEqual(item['needs_review'], review, symbol)
            self.assertEqual(item['text'], text)

    def test_repeated_character_in_label_and_value_still_requires_review(self):
        doc, out = document(weak={3:'과'}), model_output()
        out['events'][0]['fields']['department']['raw_text'] = '진료과: 내과'
        self.assertTrue(plan_from((doc,out))['events'][0]['fields']['department']['needs_review'])

    def test_unselected_checkbox_cannot_prove_a_location(self):
        out = model_output()
        out['events'][0]['fields']['location'] = field('없는 장소', '없는 장소', ['E7'],
            candidates=[candidate('없는 장소', '없는 장소', 'checkbox', ['E7'])])
        value = plan_from((document(marks=['unselected']), out))['events'][0]['fields']['location']
        self.assertTrue(value['needs_review'])
        self.assertEqual(value['review_reason'], 'insufficient_evidence')
        self.assertEqual(len(value['candidates']), 1)

    def test_selected_mark_alone_is_not_textual_evidence(self):
        out = model_output()
        out['events'][0]['fields']['location'] = field('없는 장소', '없는 장소', ['E7'])
        value = plan_from((document(marks=['selected']), out))['events'][0]['fields']['location']
        self.assertTrue(value['needs_review'])

    def test_valid_but_different_date_is_cleared(self):
        out = model_output()
        out['events'][0]['fields']['date']['value'] = '2039-12-31'
        value = plan_from((document(), out))['events'][0]['fields']['date']
        self.assertIsNone(value['value'])
        self.assertTrue(value['needs_review'])

    def test_invented_year_is_cleared(self):
        doc = document()
        doc.pages[0].ocr_input['evidence'][0]['text'] = '예약일: 11월 25일'
        out = model_output()
        out['events'][0]['fields']['date']['raw_text'] = '11월 25일'
        self.assertIsNone(plan_from((doc, out))['events'][0]['fields']['date']['value'])

    def test_valid_but_different_time_is_cleared(self):
        out = model_output()
        out['events'][0]['times'][0]['start'] = '23:59'
        value = plan_from((document(), out))['events'][0]['times'][0]
        self.assertIsNone(value['start'])
        self.assertTrue(value['needs_review'])

    def test_ambiguous_day_period_and_relative_duration_are_not_inferred(self):
        self.assertEqual(times_in('오후 2시'), {'14:00'})
        self.assertEqual(times_in('2시'), {'02:00', '14:00'})
        self.assertEqual(times_in('검사 2시간 전'), set())

    def test_unrelated_instruction_is_not_confirmed(self):
        out = model_output()
        out['instructions'][0]['text'] = '원문에 없는 지시사항'
        value = plan_from((document(), out))['instructions'][0]
        self.assertTrue(value['needs_review'])
        self.assertEqual(value['review_reason'], 'insufficient_evidence')

    def test_invented_condition_is_not_confirmed(self):
        out = model_output()
        out['instructions'][0]['condition'] = '오전 검사인 경우'
        self.assertTrue(plan_from((document(), out))['instructions'][0]['needs_review'])

    def test_dropping_a_condition_or_negation_is_not_confirmed(self):
        doc = document()
        doc.pages[0].ocr_input['evidence'][4]['text'] = '오전 검사인 경우 물을 마시지 마세요.'
        out = model_output()
        out['instructions'][0]['text'] = '물을 마시지 마세요.'
        self.assertTrue(plan_from((doc, out))['instructions'][0]['needs_review'])

    def test_paragraph_and_content_fallback_keep_evidence(self):
        for kind in ('paragraph', 'content'):
            doc = document()
            for item in doc.pages[0].ocr_input['evidence']:
                item['kind'] = kind
            self.assertEqual(len(collect_evidence(doc)), 6)

    def test_partial_ocr_evidence_is_never_confirmed(self):
        doc = document()
        doc.pages[0].needs_review = True
        value = plan_from((doc, model_output()))['events'][0]['fields']['date']
        self.assertTrue(value['needs_review'])

    def test_appointment_and_arrival_kinds_are_preserved(self):
        out = model_output()
        arrival = copy.deepcopy(out['events'][0]['times'][0])
        arrival['kind'] = 'arrive_by'
        out['events'][0]['times'].append(arrival)
        times = plan_from((document(), out))['events'][0]['times']
        self.assertEqual([t['kind'] for t in times], ['appointment', 'arrive_by'])
