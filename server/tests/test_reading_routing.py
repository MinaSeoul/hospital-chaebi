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
