import copy
import unittest
from unittest.mock import patch

from server.services.plan_inputs import load_document_input
from server.services.vision import ocr_requires_page_review
from server.tests.test_plans import ABSENT, LINES, candidate, document, field, model_output, plan_from


def prepared(*, weak=None, marks=None):
    doc = document('12111111-1111-4111-8111-111111111111',
                   lines=[*LINES[:6], '가상병원'], weak=weak, marks=marks)
    ocr = doc.pages[0].ocr_input
    ocr['processing_status'] = 'succeeded'
    ocr['image'] = {'file_id': doc.pages[0].file_id, 'page': 1, 'ref': 'uploads/sample/p01.jpg'}
    ocr['warnings'] = [{'code': 'low_word_confidence', 'item_id': f'word:{i}'}
                       for i, _ in enumerate(ocr['quality']['low_confidence_words'])]
    return doc


def load(doc, status='succeeded'):
    ocr = doc.pages[0].ocr_input
    saved = {'document_id': doc.document_id, 'processing_status': status, 'pages': [{
        'file_id': doc.pages[0].file_id, 'page': 1, 'image_ref': ocr['image']['ref'],
        'processing_status': status, 'ocr_input': ocr,
    }]}
    with patch('server.services.blob.load_document', return_value=saved), \
            patch('server.services.blob.load_upload', return_value=b'jpeg-bytes'):
        return load_document_input(doc.document_id)


class ReviewScopeTests(unittest.TestCase):
    def test_missing_word_score_is_local_and_can_be_visually_checked(self):
        from server.services.vision import collect_evidence
        from server.services.visual_reading import apply_transcripts
        from server.services.reading_validation import ReadingValidator
        from server.services.validation_result import ReviewDecision
        doc = prepared(weak={3: '내과'})
        ocr = doc.pages[0].ocr_input
        ocr['quality']['low_confidence_words'][0]['confidence'] = None
        ocr['warnings'][0]['code'] = 'word_confidence_unavailable'
        doc = load(doc)
        self.assertFalse(doc.pages[0].needs_review)
        plan = plan_from((doc, model_output()))
        self.assertFalse(plan['events'][0]['fields']['date']['needs_review'])
        self.assertEqual(plan['events'][0]['fields']['department']['review_reason'], 'low_confidence')
        evidence = collect_evidence(doc)
        item = evidence['E3']
        apply_transcripts(evidence, [item], {'lines': [{'id': 'E3', 'text': item.text, 'status': 'clear'}]})
        decision = ReviewDecision('extracted', None)
        ReadingValidator(evidence).apply_score(decision, ['E3'], 'department', '내과', '내과')
        self.assertEqual(decision.status, 'extracted')

    def test_missing_unlocalized_scores_remain_page_review(self):
        ocr = prepared().pages[0].ocr_input
        ocr['warnings'] = [{'code': 'word_confidence_unavailable', 'item_id': 'page'}]
        self.assertTrue(ocr_requires_page_review(ocr))

    def test_equivalent_clock_notation_uses_source_without_guessing_period(self):
        for source, quote, expected in [('도착: 오전 11시', '오전 11:00', '11:00'),
                                        ('도착: 오후 11시', '오전 11:00', None),
                                        ('도착: 11시', '오전 11:00', None),
                                        ('도착: 오전 11시, 검사: 오후 2시', '오전 11:00', None),
                                        ('소요 시간: 11:00', '오전 11:00', None)]:
            with self.subTest(source=source):
                doc = prepared()
                doc.pages[0].ocr_input['evidence'][1]['text'] = source
                out = model_output()
                out['events'][0]['times'][0].update(kind='arrive_by', start='11:00', raw_text=quote)
                value = plan_from((load(doc), out))['events'][0]['times'][0]
                self.assertEqual(value['start'], expected)
                self.assertEqual(value['needs_review'], expected is None)

    def test_unrelated_word_warning_does_not_taint_other_fields_or_hospital(self):
        doc = load(prepared(weak={5: '안내문'}))
        self.assertFalse(doc.pages[0].needs_review)
        output = model_output(hospital=field('가상병원', '가상병원', ['E7']))
        plan = plan_from((doc, output))
        self.assertEqual(plan['document']['hospital'], '가상병원')
        self.assertFalse(plan['events'][0]['fields']['date']['needs_review'])
        self.assertEqual(plan['instructions'][0]['review_reason'], 'low_confidence')

    def test_low_word_score_in_date_stays_reviewable_without_tainting_location(self):
        doc = load(prepared(weak={1: '2026년'}))
        plan = plan_from((doc, model_output()))
        self.assertEqual(plan['events'][0]['fields']['date']['review_reason'], 'low_confidence')
        self.assertFalse(plan['events'][0]['fields']['location']['needs_review'])

    def test_same_hospital_merge_survives_unrelated_word_warnings(self):
        a, b = load(prepared(weak={5: '안내문'})), load(prepared(weak={6: '5678'}))
        b.document_id = '23222222-2222-4222-8222-222222222222'
        output = model_output(hospital=field('가상병원', '가상병원', ['E7']))
        plan = plan_from((a, output), (b, output))
        self.assertEqual(plan['document']['hospital'], '가상병원')
        self.assertEqual(len(plan['events']), 1)
        self.assertEqual(len(plan['contacts']), 1)
        self.assertEqual(plan['contacts'][0]['review_reason'], 'low_confidence')

    def test_failed_unlocalized_or_incomplete_warning_metadata_keeps_page_review(self):
        original = prepared(weak={1: '2026년'}).pages[0].ocr_input
        variants = []
        for change in ({'processing_status': 'partial'}, {'processing_status': 'failed'},
                       {'warnings': []}, {'warnings': [{'code': 'future_warning', 'item_id': 'x'}]}):
            variants.append({**copy.deepcopy(original), **change})
        for refs in ([], ['missing'], None):
            changed = copy.deepcopy(original)
            changed['quality']['low_confidence_words'][0]['evidence_ids'] = refs
            variants.append(changed)
        for ocr in variants:
            with self.subTest(ocr=ocr):
                self.assertTrue(ocr_requires_page_review(ocr))

    def test_partial_page_remains_reviewable_even_with_only_local_warnings(self):
        doc = load(prepared(weak={5: '안내문'}), status='partial')
        plan = plan_from((doc, model_output()))
        self.assertTrue(plan['events'][0]['fields']['date']['needs_review'])

    def test_field_label_low_score_does_not_taint_value(self):
        plan = plan_from((load(prepared(weak={1: '진료일'})), model_output()))
        self.assertFalse(plan['events'][0]['fields']['date']['needs_review'])

    def test_independent_clear_hospital_text_can_support_a_blurry_logo(self):
        doc = document(lines=[*LINES[:6], '가상병원', '가상병원'], weak={7: '가상'})
        out = model_output(hospital=field('가상병원', '가상병원', ['E7', 'E8']))
        self.assertEqual(plan_from((doc, out))['document']['hospital'], '가상병원')
        out['hospital'].update(status='needs_review', review_reason='ambiguous')
        self.assertIsNone(plan_from((doc, out))['document']['hospital'])

    def test_clear_partial_date_cannot_override_low_confidence_year(self):
        doc = document(lines=[*LINES[:6], '11월 25일'], weak={1: '2026년'})
        out = model_output()
        out['events'][0]['fields']['date'] = field('2026-11-25', '11월 25일', ['E1', 'E7'])
        self.assertEqual(plan_from((doc, out))['events'][0]['fields']['date']['review_reason'], 'low_confidence')

    def test_clear_partial_hospital_name_cannot_override_low_confidence_branch(self):
        doc = document(lines=[*LINES[:6], '가상병원 강남센터', '가상병원'], weak={7: '강남센터'})
        out = model_output(hospital=field('가상병원 강남센터', '가상병원', ['E7', 'E8']))
        self.assertIsNone(plan_from((doc, out))['document']['hospital'])

    def test_uncited_clear_hospital_text_does_not_override_weak_cited_text(self):
        doc = document(lines=[*LINES[:6], '가상병원', '가상병원'], weak={7: '가상'})
        out = model_output(hospital=field('가상병원', '가상병원', ['E7']))
        self.assertIsNone(plan_from((doc, out))['document']['hospital'])

    def test_low_confidence_negation_and_contact_are_not_confirmed(self):
        doc = load(prepared(weak={5: '안내문', 6: '5678'}))
        doc.pages[0].ocr_input['evidence'][4]['text'] = '물을 마시지 마세요.'
        doc.pages[0].ocr_input['quality']['low_confidence_words'][0]['text'] = '마시지'
        out = model_output()
        out['instructions'][0]['text'] = '물을 마시지 마세요.'
        plan = plan_from((doc, out))
        self.assertEqual(plan['instructions'][0]['review_reason'], 'low_confidence')
        self.assertEqual(plan['contacts'][0]['review_reason'], 'low_confidence')

    def test_weak_selection_is_local_but_cannot_confirm_a_selected_time(self):
        for state, confidence in [('selected', 0.4), ('unselected', 0.95), ('unknown', None)]:
            with self.subTest(state=state):
                doc = prepared(marks=[state])
                ocr = doc.pages[0].ocr_input
                mark = ocr['selection_marks'][0]
                mark['confidence'] = confidence
                ocr['warnings'] = [{'code': 'low_selection_confidence', 'item_id': mark['evidence_id']}]
                ocr['quality']['needs_review'] = True
                doc = load(doc)
                out = model_output()
                out['events'][0]['times'][0].update(evidence_ids=['E2', 'E8'],
                    candidates=[candidate('09:30', '오전 9시 30분', 'checkbox', ['E2', 'E8'])])
                plan = plan_from((doc, out))
                self.assertFalse(plan['events'][0]['fields']['date']['needs_review'])
                self.assertIsNone(plan['events'][0]['times'][0]['start'])
                self.assertTrue(plan['events'][0]['times'][0]['needs_review'])

    def test_printed_time_with_decorative_mark_does_not_need_selection_score(self):
        doc = prepared(weak={2: '9시'}, marks=['selected'])
        ocr = doc.pages[0].ocr_input
        mark = ocr['selection_marks'][0]
        mark['confidence'] = 0.4
        ocr['warnings'].append({'code': 'low_selection_confidence', 'item_id': mark['evidence_id']})
        doc = load(doc)
        out = model_output()
        out['events'][0]['times'][0]['candidates'] = [candidate('09:30', '오전 9시 30분', 'printed', ['E2'])]
        time = plan_from((doc, out))['events'][0]['times'][0]
        self.assertEqual(time['start'], '09:30')
        self.assertEqual(time['review_reason'], 'low_confidence')

    def test_unknown_selection_warning_target_still_taints_page(self):
        ocr = prepared().pages[0].ocr_input
        ocr['warnings'] = [{'code': 'low_selection_confidence', 'item_id': 'missing'}]
        self.assertTrue(ocr_requires_page_review(ocr))

    def test_missing_date_is_explicit_and_preserves_existing_reason(self):
        for missing in ('omitted', 'absent', 'masked', 'cropped', 'illegible'):
            with self.subTest(missing=missing):
                out = model_output()
                if missing == 'omitted':
                    del out['events'][0]['fields']['date']
                elif missing == 'absent':
                    out['events'][0]['fields']['date'] = ABSENT
                else:
                    out['events'][0]['fields']['date'] = field(None, None, [], 'needs_review', missing)
                date = plan_from((document(), out))['events'][0]['fields']['date']
                self.assertIsNone(date['value'])
                self.assertTrue(date['needs_review'])
                self.assertEqual(date['review_reason'], 'incomplete' if missing in {'omitted','absent'} else missing)

    def test_empty_event_is_not_created_just_to_add_a_missing_date(self):
        out = model_output(events=[{'event_id': 'a1', 'kind': 'exam', 'fields': {}, 'times': []}])
        self.assertEqual(plan_from((document(), out))['events'], [])
