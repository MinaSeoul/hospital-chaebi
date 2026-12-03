from copy import deepcopy
from dataclasses import replace
import unittest

from server.services import visual_reading as reading
from server.services.interpretation_validation import EvidenceContext, check_field
from server.tests.test_evidence_text import item
from server.tests.test_visual_reading import fixture, transcript


class ReadingRoutingTests(unittest.TestCase):
    def test_missing_literal_quote_does_not_bypass_a_weak_extracted_value(self):
        result, document = fixture()
        source = result.evidence['E1']
        source.text = '본관 2층'
        source.low_confidence_words = ['2층']
        field = dict(value=source.text, raw_text=None, status='extracted', evidence_ids=['E1'],
                     candidates=[], selection_ids=[])
        result.output = {'events': [{'fields': {'location': field}}]}
        self.assertEqual([x.short_id for x in reading.candidates(result, document)], ['E1'])
        _, metadata = check_field(EvidenceContext(result.evidence), field, 'location')
        self.assertTrue(metadata['needs_review'])
        self.assertEqual(metadata['review_reason'], 'low_confidence')

    def test_unrelated_low_score_word_and_field_label_do_not_spend_reading_budget(self):
        result, document = fixture()
        result.evidence['E1'] = replace(result.evidence['E1'], text='진료과: 내과',
                                         low_confidence_words=['진료과'])
        result.output = {'events': [{'fields': {'department': dict(value='내과', raw_text='진료과: 내과',
                          status='extracted', evidence_ids=['E1'])}}]}
        self.assertEqual(reading.candidates(result, document), [])
        result.evidence['E1'] = replace(result.evidence['E1'], text='병원 안내. 장소는 본관 2층.',
                                         low_confidence_words=['병원'])
        result.output['events'][0]['fields'] = {'location': dict(value='본관 2층', raw_text='본관 2층',
                          status='extracted', evidence_ids=['E1'])}
        self.assertEqual(reading.candidates(result, document), [])
        result.evidence['E1'].low_confidence_words = ['2층']
        self.assertEqual([x.short_id for x in reading.candidates(result, document)], ['E1'])

    def test_low_score_condition_number_or_negation_remains_a_reading_target(self):
        for token in ['4시간', '마시지']:
            result, document = fixture()
            result.evidence['E1'].low_confidence_words = [token]
            self.assertEqual([x.short_id for x in reading.candidates(result, document)], ['E1'])
        result, document = fixture()
        result.evidence['E1'] = replace(result.evidence['E1'], text='당뇨 환자는 검사실에 문의하세요.',
                                         low_confidence_words=['당뇨'])
        result.output['instructions'][0].update(text=result.evidence['E1'].text, condition='당뇨 환자는')
        self.assertEqual([x.short_id for x in reading.candidates(result, document)], ['E1'])

    def test_decoration_only_and_unreferenced_selection_text_are_not_read(self):
        result, document = fixture()
        result.evidence['E1'] = replace(result.evidence['E1'], text='※ 신분증을 지참하세요.',
                                         low_confidence_words=['※'])
        result.output['instructions'][0]['text'] = result.evidence['E1'].text
        result.evidence['E2'] = item('E2', 'MRI', [.1,.3,.8,.35])
        result.evidence['E2'].low_confidence_words = ['MRI']
        result.output['selections'] = [dict(evidence_ids=['E2'])]
        self.assertEqual(reading.candidates(result, document), [])

    def test_a_clear_duplicate_source_does_not_trigger_redundant_reading(self):
        result, document = fixture()
        result.evidence['E2'] = replace(result.evidence['E1'], short_id='E2', source_id='page:line:E2',
                                        bbox=[.1,.5,.9,.55], low_confidence_words=[])
        result.output = {'events': [{'fields': {'location': dict(value=result.evidence['E1'].text,
                       raw_text=result.evidence['E1'].text, evidence_ids=['E1','E2'], status='extracted')}}]}
        self.assertEqual(reading.candidates(result, document), [])

    def test_table_citation_routes_to_its_complete_lines_without_borrowing_another_row(self):
        result, document = fixture()
        source = result.evidence['E1']
        result.evidence['C1'] = replace(source, short_id='C1', kind='table_cell', bbox=[.09,.19,.91,.26])
        result.evidence['E2'] = replace(source, short_id='E2', source_id='page:line:E2', bbox=[.1,.4,.9,.45])
        result.output['instructions'][0]['evidence_ids'] = ['C1']
        self.assertEqual([x.short_id for x in reading.candidates(result, document)], ['E1'])

    def multiline(self):
        result, document = fixture()
        result.evidence = {
            'E1': item('E1', '예약 안내문을 가져오세요.', [.1, .2, .9, .25]),
            'E2': item('E2', '신분증을 보여 주세요.', [.1, .26, .9, .31]),
        }
        result.output = {'instructions': [dict(
            text='\n'.join(source.text for source in result.evidence.values()),
            status='extracted', evidence_ids=['E1', 'E2'], category='bring')]}
        return result, document

    def test_complete_multiline_quote_does_not_create_a_mismatch_candidate(self):
        for ids in [['E1', 'E2'], ['E2', 'E1']]:
            for separator in ['\n', ' ']:
                result, document = self.multiline()
                instruction = result.output['instructions'][0]
                instruction.update(evidence_ids=ids, text=separator.join(
                    result.evidence[key].text for key in ['E1', 'E2']))
                before = deepcopy(result)
                self.assertEqual(reading.candidates(result, document), [])
                self.assertEqual(result, before)

    def test_condition_and_body_coverage_does_not_require_a_single_full_line(self):
        result, document = self.multiline()
        result.evidence['E1'].text = '해당 서류가 있는 경우'
        result.evidence['C'] = item('C', '검사 준비 안내', [.1, .1, .9, .15])
        result.output['instructions'][0].update(
            text='해당 서류가 있는 경우\n신분증을 보여 주세요.', condition=result.evidence['E1'].text,
            evidence_ids=['C', 'E2', 'E1'], body_evidence_ids=['E2'],
            condition_evidence_ids=['E1'], context_evidence_ids=['C'], selection_evidence_ids=[])
        self.assertEqual(reading.candidates(result, document), [])

    def test_complete_overlapping_line_and_cell_views_do_not_repeat_the_quote(self):
        result, document = self.multiline()
        result.evidence['C'] = item('C', result.output['instructions'][0]['text'],
                                   [.09, .19, .91, .32], kind='table_cell')
        result.output['instructions'][0]['evidence_ids'] = ['E1', 'C', 'E2']
        self.assertEqual(reading.candidates(result, document), [])

    def test_wrapped_name_is_covered_by_its_complete_ocr_fragments(self):
        result, document = self.multiline()
        result.evidence['E1'].text = '복부'
        result.evidence['E2'].text = '초음파'
        result.output = {'events': [{'fields': {'exam_name': dict(
            value='복부 초음파', raw_text='복부\n초음파', status='extracted', evidence_ids=['E2', 'E1'])}}]}
        self.assertEqual(reading.candidates(result, document), [])

    def test_wrapped_quote_can_start_after_a_source_label(self):
        result, document = self.multiline()
        result.evidence['E1'].text = '준비물: 예약 안내문을'
        result.evidence['E2'].text = '가져오세요.'
        result.output['instructions'][0].update(text='예약 안내문을 가져오세요.', evidence_ids=['E2', 'E1'])
        self.assertEqual(reading.candidates(result, document), [])

    def test_multiline_coverage_does_not_remove_a_real_weak_word_target(self):
        result, document = self.multiline()
        result.evidence['E2'].low_confidence_words = ['신분증']
        self.assertEqual([source.short_id for source in reading.candidates(result, document)], ['E2'])

    def test_numeric_negation_and_added_condition_mismatches_still_trigger_reading(self):
        for source, quote in [('검사 8시간 전 금식하세요.', '검사 6시간 전 금식하세요.'),
                              ('약을 복용하세요.', '약을 복용하지 마세요.'),
                              ('서류를 가져오세요.', '서류를 가져오세요. 단, 소아 제외.')]:
            result, document = self.multiline()
            result.evidence['E1'].text = source
            result.output['instructions'][0]['text'] = quote + '\n' + result.evidence['E2'].text
            self.assertEqual({row.short_id for row in reading.candidates(result, document)}, {'E1', 'E2'})

    def test_one_source_cannot_cover_two_repeated_quote_fragments(self):
        result, document = self.multiline()
        result.evidence = {'E1': result.evidence['E1']}
        result.output['instructions'][0].update(evidence_ids=['E1'],
            text=result.evidence['E1'].text + '\n' + result.evidence['E1'].text)
        self.assertEqual([source.short_id for source in reading.candidates(result, document)], ['E1'])

    def test_previous_reading_record_is_reused_but_changed_source_is_not(self):
        result, _ = fixture()
        source = result.evidence['E1']
        reading.apply_transcripts(result.evidence, [source], transcript(result.evidence))
        saved = deepcopy(reading.export_readings(result.evidence))
        for group in ['reading_observations', 'reading_confirmations']:
            saved[group]['E1']['version'] = 'visual-line-2'
        reading.restore_readings(result.evidence, saved)
        self.assertTrue(reading.confirmed(source))
        source.text += ' 단, 소아 제외'
        reading.restore_readings(result.evidence, saved)
        self.assertFalse(reading.confirmed(source))
        self.assertIsNone(reading.observation(source))

    def test_malformed_cache_versions_are_discarded_without_interrupting_validation(self):
        for version in [None, [], {}, 3, 'unknown']:
            with self.subTest(version=version):
                result, _ = fixture()
                source = result.evidence['E1']
                reading.apply_transcripts(result.evidence, [source], transcript(result.evidence))
                saved = deepcopy(reading.export_readings(result.evidence))
                for group in ['reading_observations', 'reading_confirmations']:
                    saved[group]['E1']['version'] = version
                reading.restore_readings(result.evidence, saved)
                self.assertIsNone(source.reading_confirmation)
                self.assertIsNone(source.reading_observation)


if __name__ == '__main__':
    unittest.main()
