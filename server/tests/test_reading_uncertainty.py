import copy
import unittest

from server.services.reading_uncertainty import word_range
from server.services.vision import collect_evidence
from server.tests.test_plans import document, model_output, plan_from


class ReadingUncertaintyTests(unittest.TestCase):
    def make_doc(self, at):
        doc = document(weak={3:'과'})
        ocr = doc.pages[0].ocr_input
        line = ocr['evidence'][2]
        line['spans'] = [{'offset':100,'length':len(line['text'])}]
        ocr['quality']['low_confidence_words'][0]['spans'] = [{'offset':100+at,'length':1}]
        return doc

    def test_repeated_character_in_label_does_not_taint_the_value(self):
        doc = self.make_doc(2)  # 진료과: 내과
        out = model_output()
        out['events'][0]['fields']['department']['raw_text'] = '진료과: 내과'
        self.assertEqual(collect_evidence(doc)['E3'].low_confidence_ranges, [[2,3]])
        self.assertFalse(plan_from((doc,out))['events'][0]['fields']['department']['needs_review'])

    def test_same_character_inside_the_value_keeps_warning(self):
        doc = self.make_doc(6)
        self.assertTrue(plan_from((doc,model_output()))['events'][0]['fields']['department']['needs_review'])

    def test_missing_or_misaligned_positions_keep_warning(self):
        for span in ([], [{'offset':101,'length':1}], [{'offset':102,'length':99}]):
            doc = self.make_doc(2)
            doc.pages[0].ocr_input['quality']['low_confidence_words'][0]['spans'] = span
            self.assertTrue(plan_from((doc,model_output()))['events'][0]['fields']['department']['needs_review'])

    def test_unknown_unicode_offset_units_do_not_exclude_a_word(self):
        for text in ('🙂 진료과: 내과', '내과: 내과', '내과\ufe0f: 내과'):
            source = {'text':text,'spans':[{'offset':0,'length':len(text)}]}
            word = {'text':'과','spans':[{'offset':text.index('과'),'length':1}]}
            self.assertIsNone(word_range(source,word))

    def test_repeated_quote_in_same_line_is_not_assigned_to_an_arbitrary_occurrence(self):
        doc = self.make_doc(2)
        ocr = doc.pages[0].ocr_input
        ocr['evidence'][2].update(text='내과 내과',spans=[{'offset':100,'length':5}])
        ocr['quality']['low_confidence_words'][0]['spans'] = [{'offset':104,'length':1}]
        self.assertTrue(plan_from((doc,model_output()))['events'][0]['fields']['department']['needs_review'])

    def test_negation_and_numeric_tokens_are_not_excluded_from_instruction(self):
        for text,word in [('검사 전 8시간 금식하세요.','8'),('물을 마시지 마세요.','마시지')]:
            doc,out = document(),model_output()
            line=doc.pages[0].ocr_input['evidence'][4]
            line.update(text=text,spans=[{'offset':200,'length':len(text)}])
            doc.pages[0].ocr_input['quality']['low_confidence_words']=[
                {'text':word,'confidence':.3,'evidence_ids':[line['id']],
                 'spans':[{'offset':200+text.index(word),'length':len(word)}]}]
            out['instructions'][0].update(text=text,category='fasting')
            self.assertTrue(plan_from((doc,out))['instructions'][0]['needs_review'])

    def test_collecting_ranges_does_not_mutate_the_ocr_record(self):
        doc=self.make_doc(2);before=copy.deepcopy(doc.pages[0].ocr_input)
        collect_evidence(doc)
        self.assertEqual(doc.pages[0].ocr_input,before)
