from copy import deepcopy
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from PIL import Image

from server.services import visual_reading as vr
from server.services.reading_validation import ReadingValidator
from server.services.validation_result import ReviewDecision
from server.services.vision import DocumentInput, PageInput, VisionResult
from server.tests.test_evidence_text import item


def fixture():
    evidence = {'E1': replace(item('E1', '검사 4시간 전부터 물을 마시지 마세요.', [.1, .2, .9, .25]),
                              low_confidence_words=['4시간', '마시지'])}
    output = {'instructions': [{'text': evidence['E1'].text, 'evidence_ids': ['E1'], 'status': 'extracted'}]}
    stream = BytesIO()
    Image.new('RGB', (1000, 1400), 'white').save(stream, format='PNG')
    return VisionResult('doc', output, evidence, image_pages=[1]), DocumentInput('doc', [PageInput('p1', 1, stream.getvalue(), {})])


def transcript(evidence, *, text=None, status='clear'):
    return {'lines': [{'id': 'E1', 'text': evidence['E1'].text if text is None else text, 'status': status}]}


class VisualReadingTests(unittest.TestCase):
    def test_small_location_has_bounded_check_without_rechecking_large_clear_type(self):
        result, document = fixture()
        result.evidence['E1'] = replace(result.evidence['E1'], text='032 촬영실', low_confidence_words=[], bbox=[.1,.2,.5,.22])
        result.output = {'events':[{'fields':{'location':dict(value='032 촬영실',raw_text='032 촬영실',status='extracted',evidence_ids=['E1'])}}]}
        self.assertEqual(len(vr.candidates(result, document)), 1)
        result.evidence['E1'].bbox = [.1,.2,.5,.3]
        self.assertEqual(vr.candidates(result, document), [])

    def test_fasting_quantity_is_prioritized_even_with_high_ocr_score(self):
        result, document = fixture()
        source = replace(result.evidence['E1'], text='3시간 금식', low_confidence_words=[])
        result.evidence['E1'] = source
        result.output['instructions'] = [dict(text=source.text, category='fasting', evidence_ids=['E1'], status='extracted')]
        self.assertEqual(vr.candidates(result, document), [source])
        vr.apply_transcripts(result.evidence, [source], transcript(result.evidence, text='8시간 금식'))
        decision = ReviewDecision('extracted', None)
        ReadingValidator(result.evidence).apply_text(decision, ['E1'], source.text)
        self.assertEqual(decision.reason, 'conflict')
        self.assertEqual(source.text, '3시간 금식')

    def test_uncertain_rereading_does_not_accept_high_score_number(self):
        result, _ = fixture()
        result.evidence['E1'].low_confidence_words = []
        vr.apply_transcripts(result.evidence, list(result.evidence.values()), transcript(result.evidence, status='uncertain'))
        decision = ReviewDecision('extracted', None)
        ReadingValidator(result.evidence).apply_text(decision, ['E1'], result.evidence['E1'].text)
        self.assertEqual(decision.reason, 'illegible')

    def test_rereading_disagreement_in_multiline_cell_only_affects_used_line(self):
        result, _ = fixture()
        source = replace(result.evidence['E1'], text='3시간 금식', low_confidence_words=[])
        other = replace(source, short_id='E2', text='금식 필요 없음', bbox=[.1,.26,.9,.3])
        cell = replace(source, short_id='C1', kind='table_cell', text='3시간 금식\n금식 필요 없음', bbox=[.09,.19,.91,.31])
        result.evidence = {'E1':source,'E2':other,'C1':cell}
        vr.apply_transcripts(result.evidence, [source], transcript(result.evidence, text='8시간 금식'))
        validator = ReadingValidator(result.evidence)
        self.assertTrue(validator.assess(['C1'], '3시간 금식').disagreement)
        self.assertFalse(validator.assess(['C1'], '금식 필요 없음').disagreement)

    def test_one_document_has_a_fixed_line_limit_and_uncited_lines_are_skipped(self):
        result, document = fixture()
        source = result.evidence['E1']
        result.evidence = {f'E{i}': replace(source, short_id=f'E{i}') for i in range(12)}
        result.output['instructions'][0]['evidence_ids'] = list(result.evidence)[:10]
        selected = vr.candidates(result, document)
        self.assertEqual(len(selected), vr.MAX_LINES)
        self.assertFalse({'E10', 'E11'} & {item.short_id for item in selected})

    def test_cache_retains_confirmation_but_rejects_changed_source(self):
        from server.services import vision_cache
        from server.tests.storage_fakes import MemoryContainer
        result, document = fixture()
        vr.apply_transcripts(result.evidence, list(result.evidence.values()), transcript(result.evidence))
        storage = MemoryContainer()
        fresh = deepcopy(result.evidence)
        fresh['E1'].reading_confirmation = None
        with patch.object(vision_cache, '_container', return_value=storage), \
                patch.object(vision_cache, 'deployment_name', return_value='synthetic-offline'), \
                patch.object(vision_cache, 'collect_evidence', side_effect=lambda _: deepcopy(fresh)):
            self.assertTrue(vision_cache.save_cached_result(document, result))
            self.assertTrue(vr.confirmed(vision_cache.load_cached_result(document).evidence['E1']))
            fresh['E1'].source_id = 'other:line:E1'
            self.assertIsNone(vision_cache.load_cached_result(document).evidence['E1'].reading_confirmation)

    def test_duplicate_cell_requires_complete_text_and_same_image(self):
        result, _ = fixture()
        source = result.evidence['E1']
        result.evidence.update({
            'C1': replace(source, short_id='C1', kind='table_cell', bbox=[.09,.19,.91,.26]),
            'C2': replace(source, short_id='C2', kind='table_cell', text=source.text+' 단, 소아 제외'),
            'C3': replace(source, short_id='C3', kind='table_cell', page=2),
        })
        vr.apply_transcripts(result.evidence, [source], transcript(result.evidence))
        self.assertTrue(vr.confirmed(result.evidence['C1']))
        self.assertFalse(vr.confirmed(result.evidence['C2']))
        self.assertFalse(vr.confirmed(result.evidence['C3']))

    def test_exact_independent_transcription_resolves_score_not_source_text(self):
        result, _ = fixture()
        original = deepcopy(result.evidence['E1'])
        self.assertTrue(ReadingValidator(result.evidence).weak_text(['E1'], original.text, require_all=True))
        self.assertEqual(vr.apply_transcripts(result.evidence, list(result.evidence.values()), transcript(result.evidence)), 1)
        self.assertEqual(result.evidence['E1'].text, original.text)
        self.assertEqual(result.evidence['E1'].low_confidence_words, original.low_confidence_words)
        self.assertFalse(ReadingValidator(result.evidence).weak_text(['E1'], original.text, require_all=True))

    def test_changed_numbers_negation_direction_or_uncertain_reading_do_not_pass(self):
        for text in ['검사 3시간 전부터 물을 마시지 마세요.', '검사 4시간 후부터 물을 마시지 마세요.',
                     '검사 4시간 전부터 물을 마셔도 됩니다.', '검사 4시간 전부터 물을 마시지 마세요. 단, 소아 제외']:
            result, _ = fixture()
            self.assertEqual(vr.apply_transcripts(result.evidence, list(result.evidence.values()), transcript(result.evidence, text=text)), 0)
            self.assertFalse(vr.confirmed(result.evidence['E1']))
        result, _ = fixture()
        self.assertEqual(vr.apply_transcripts(result.evidence, list(result.evidence.values()), transcript(result.evidence, status='uncertain')), 0)

    def test_duplicate_unknown_missing_ids_and_changed_proof_fail_closed(self):
        for payload in [{'lines': []}, {'lines': [{'id': 'E2', 'status': 'clear', 'text': 'x'}]},
                        {'lines': [{'id': 'E1'}, {'id': 'E1'}]}, {}]:
            result, _ = fixture()
            self.assertEqual(vr.apply_transcripts(result.evidence, list(result.evidence.values()), payload), 0)
        result, _ = fixture()
        source = result.evidence['E1']
        vr.apply_transcripts(result.evidence, [source], transcript(result.evidence))
        for changes in [dict(text=source.text+' 소아 제외'), dict(page=2), dict(source_id='other'),
                        dict(bbox=[0,0,1,1]), dict(handwritten=True), dict(input_needs_review=True)]:
            self.assertFalse(vr.confirmed(replace(source, **changes)))

    def test_request_never_contains_ocr_answer_and_respects_bounds(self):
        result, document = fixture()
        selected = vr.candidates(result, document)
        request = vr.messages(selected, document)
        text = ' '.join(part.get('text', '') for part in request[1]['content'])
        self.assertEqual(text.strip(), 'E1')
        self.assertNotIn(result.evidence['E1'].text, str(request))
        for changes in [dict(handwritten=True), dict(input_needs_review=True), dict(bbox=[0,0,float('nan'),1]),
                        dict(bbox=[0,0,0,1]), dict(low_confidence_words=[])]:
            changed = replace(result, evidence={'E1': replace(result.evidence['E1'], **changes)})
            self.assertEqual(vr.candidates(changed, document), [])
        document.pages[0].needs_review = True
        self.assertEqual(vr.candidates(result, document), [])

    def test_confirmation_does_not_clear_model_conflict_or_incomplete_page(self):
        result, _ = fixture()
        vr.apply_transcripts(result.evidence, list(result.evidence.values()), transcript(result.evidence))
        decision = ReviewDecision.from_model({'status': 'needs_review', 'review_reason': 'conflict'})
        ReadingValidator(result.evidence).apply_text(decision, ['E1'], result.evidence['E1'].text)
        self.assertEqual(decision.reason, 'conflict')
        result.evidence['E1'].input_needs_review = True
        self.assertTrue(ReadingValidator(result.evidence).assess(['E1'], result.evidence['E1'].text).incomplete)

    def test_timeout_budget_skips_and_provider_error_preserves_evidence(self):
        result, document = fixture()
        self.assertEqual(vr.confirm_reading(result, document, None, 'deployment', timeout=1)['status'], 'time_budget')
        class Client:
            def with_options(self, **kwargs):
                self.options = kwargs
                return self
            chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs: (_ for _ in ()).throw(ValueError('bad JSON'))))
        client = Client()
        summary = vr.confirm_reading(result, document, client, 'deployment', timeout=50)
        self.assertEqual(client.options, {'timeout': vr.MAX_SECONDS, 'max_retries': 0})
        self.assertEqual(summary['status'], 'unavailable')
        self.assertFalse(vr.confirmed(result.evidence['E1']))
