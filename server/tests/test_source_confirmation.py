from copy import deepcopy
from dataclasses import replace
import unittest

from server.services import extraction_repair
from server.services.interpretation_validation import EvidenceContext, check_field
from server.services.plan_builder import build_plan
from server.services.source_confirmation import fingerprint
from server.services.vision import VisionResult
from server.tests.test_evidence_text import item
from server.tests.test_plans import field, model_output


class ImageConfirmationTests(unittest.TestCase):
    def instruction(self):
        source = item('E1', '당뇨 환자는 예약중을 가져오세요.', [.1,.2,.9,.25])
        raw = dict(category='bring', text='당뇨 환자는 예약증을 가져오세요.', condition='당뇨 환자는',
                   applies_to=None, evidence_ids=['E1'], status='extracted', review_reason=None,
                   body_evidence_ids=['E1'], condition_evidence_ids=['E1'], context_evidence_ids=[],
                   selection_evidence_ids=[], selection_ids=[])
        output = model_output(doc_type='preparation_guide', events=[], instructions=[raw], contacts=[])
        return VisionResult('doc', output, {'E1':source}, image_pages=[1]), raw

    def repair(self, result, original, replacement):
        requested = [dict(path='instructions.0', kind='instruction', original=original)]
        return extraction_repair.apply_repairs(result, requested, {'repairs':[
            dict(path='instructions.0', status='replacement', instruction=replacement, field=None)]})

    def test_rechecked_image_text_resolves_ocr_mismatch_without_resolving_its_schedule(self):
        result, raw = self.instruction()
        before = deepcopy(result)
        repaired, accepted = self.repair(result, raw, raw)
        self.assertEqual(accepted, ['instructions.0'])
        plan = build_plan('p', [repaired], [1], [['f']])
        self.assertIsNone(plan.instructions[0].review_details.content)
        self.assertEqual(plan.instructions[0].review_details.linking, 'unclear_event_link')
        self.assertEqual(plan.instructions[0].condition, '당뇨 환자는')
        self.assertEqual(result, before)
        self.assertIsNotNone(build_plan('before', [result], [1], [['f']]).instructions[0].review_details.content)

    def test_certificate_is_bound_to_text_condition_source_page_and_actual_image(self):
        result, raw = self.instruction()
        repaired, _ = self.repair(result, raw, raw)
        for mode in ['text', 'condition', 'source', 'page', 'no_image']:
            changed = deepcopy(repaired)
            claim = changed.output['instructions'][0]
            if mode == 'text': claim['text'] = '예약증은 가져오지 마세요.'
            if mode == 'condition': claim['condition'] = None
            if mode == 'source': changed.evidence['E1'].source_id = 'different-document'
            if mode == 'page': changed.evidence['E1'].page = 2
            if mode == 'no_image': changed.image_pages = []
            checker = extraction_repair._checker(changed)
            self.assertFalse(checker.image_confirmed(claim), mode)

    def test_model_cannot_supply_its_own_confirmation(self):
        result, raw = self.instruction()
        raw['image_confirmed'] = True
        raw['source_confirmations'] = [fingerprint(raw, result.evidence, result.image_pages)]
        self.assertFalse(extraction_repair._checker(result).image_confirmed(raw))

    def test_repair_cannot_drop_conditions_numbers_or_negation(self):
        for before, after, condition in [
            ('당뇨 환자는 예약증을 가져오세요.', '예약증을 가져오세요.', '당뇨 환자는'),
            ('6시간 금식하세요.', '3시간 금식하세요.', None),
            ('약을 복용하지 마세요.', '약을 복용하세요.', None),
        ]:
            result, raw = self.instruction()
            raw.update(text=before, condition=condition)
            changed = {**raw, 'text':after, 'condition':None}
            self.assertFalse(self.repair(result, raw, changed)[1])

    def test_unselected_and_unclear_choices_cannot_be_confirmed_by_text_recheck(self):
        for state in ['unselected', 'unclear']:
            result, raw = self.instruction()
            raw['selection_ids'] = ['S1']
            result.output['selections'] = [dict(id='S1', role='choice', state=state,
                target_text=raw['text'], evidence_ids=['E1'], group_id='g', cardinality='single')]
            self.assertFalse(self.repair(result, raw, raw)[1])

    def test_image_backed_low_ocr_score_is_only_a_diagnostic_even_for_material_values(self):
        for value, target in [('본관 2층', 'location'), ('2027-03-17', 'date')]:
            source = item('E1', value, [.1,.2,.9,.25], low_confidence_words=[value])
            raw = field(value, value, ['E1'])
            image = check_field(EvidenceContext({'E1':source}, image_pages=[1]), raw, target)
            no_image = check_field(EvidenceContext({'E1':source}), raw, target)
            self.assertFalse(image[1]['needs_review'])
            self.assertTrue(no_image[1]['needs_review'])

    def test_date_format_and_value_must_still_match_the_rechecked_quote(self):
        source = item('E1', '2027년 3월 1일', [.1,.2,.9,.25], handwritten=True)
        raw = field('2027-03-17', '2027년 3월 17일', ['E1'])
        proof = fingerprint(raw, {'E1':source}, [1])
        checker = EvidenceContext({'E1':source}, image_pages=[1], source_confirmations=[proof])
        self.assertFalse(check_field(checker, raw, 'date')[1]['needs_review'])
        changed = {**raw, 'value':'2027-03-18'}
        # Even a new confirmation cannot assert a different date than its own quote.
        checker.source_confirmations = {fingerprint(changed, {'E1':source}, [1])}
        self.assertTrue(check_field(checker, changed, 'date')[1]['needs_review'])

    def test_partial_cell_field_repair_retains_every_other_clause(self):
        from server.tests.test_reading_resolution import fixture
        from server.services.reading_resolution import resolve_readings
        result, raw = fixture('검사명: 홍부 CT', '검사명: 흉부 CT', target='exam_name')
        raw.update(value='흉부 CT', raw_text='흉부 CT')
        result.evidence['C'] = item('C', '검사명: 홍부 CT\n당뇨 환자는 문의하세요.', [.09,.19,.91,.35], kind='table_cell')
        changed = resolve_readings(result)
        self.assertEqual(changed.evidence['C'].text, '검사명: 흉부 CT\n당뇨 환자는 문의하세요.')
        self.assertEqual(changed.output['events'][0]['fields']['exam_name']['raw_text'], '흉부 CT')
