import json
import os
import secrets
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient
from server.tests.storage_fakes import UnitClaim

from server.main import create_app
from server.schemas.visit_plan import VisitPlan
from server.services.plan_builder import build_plan
from server.services.vision import (
    OUTPUT_SCHEMA, DocumentInput, PageInput, VisionFailed, VisionNotConfigured, VisionResult,
    collect_evidence, interpret_document,
)


def ocr_input(document_id: str, lines: list[str], *, custom: list[dict] | None = None,
              marks: list[str] | None = None, weak: dict[int, str] | None = None) -> dict:
    prefix = f'{document_id}:{document_id}_p01:abc'
    evidence = [
        {'id': f'{prefix}:line:{i}', 'kind': 'line', 'page': 1, 'text': text,
         'bbox': [0.1, 0.1 * i, 0.5, 0.1 * i + 0.05], 'source': 'unknown', 'style_hints': []}
        for i, text in enumerate(lines, 1)
    ]
    fields = []
    for i, field in enumerate(custom or [], 1):
        evidence_id = f'{prefix}:custom:d0:field:{i}'
        evidence.append({'id': evidence_id, 'kind': 'custom_field', 'page': 1, 'text': field['raw_text'],
                         'bbox': None, 'source': 'unknown', 'style_hints': []})
        fields.append({**field, 'evidence_ids': [evidence_id]})
    selection_marks = []
    for i, state in enumerate(marks or [], 1):
        evidence_id = f'{prefix}:mark:{i}'
        evidence.append({'id': evidence_id, 'kind': 'selection_mark', 'page': 1, 'text': '',
                         'bbox': [0.0, 0.0, 0.1, 0.1], 'source': 'unknown', 'style_hints': []})
        selection_marks.append({'state': state, 'confidence': 0.9, 'evidence_id': evidence_id})
    return {
        'document_id': document_id,
        'evidence': evidence,
        'selection_marks': selection_marks,
        'field_extraction': {'status': 'succeeded' if fields else 'not_run', 'fields': fields},
        'quality': {'needs_review': bool(weak), 'review_threshold': 0.8, 'low_confidence_words': [
            {'text': word, 'confidence': 0.3, 'evidence_ids': [f'{prefix}:line:{line}']}
            for line, word in (weak or {}).items()
        ]},
    }


LINES = [
    '진료일: 2026년 11월 25일',
    '진료 시각: 오전 9시 30분',
    '진료과: 내과',
    '장소: 본관 2층 내과 접수',
    '준비물: 예약 안내문을 가져오세요.',
    '문의: 02-1234-5678',
    '',
]


def document(document_id: str = 'doc_a', lines: list[str] = LINES, **kwargs) -> DocumentInput:
    return DocumentInput(document_id=document_id, pages=[
        PageInput(file_id=f'{document_id}_p01', page=1, image=b'jpeg-bytes',
                  ocr_input=ocr_input(document_id, lines, **kwargs)),
    ])


def field(value, raw_text, ids, status='extracted', reason=None, candidates=None) -> dict:
    return {'value': value, 'raw_text': raw_text, 'evidence_ids': ids, 'status': status, 'review_reason': reason,
            'candidates': candidates or []}


def candidate(value, raw_text, mark, ids) -> dict:
    return {'value': value, 'raw_text': raw_text, 'mark': mark, 'evidence_ids': ids}


ABSENT = field(None, None, [], 'absent')


def model_output(**overrides) -> dict:
    output = {
        'doc_type': 'clinic_appointment',
        'hospital': ABSENT,
        'events': [{
            'event_id': 'a1',
            'kind': 'clinic',
            'fields': {
                'date': field('2026-11-25', '2026년 11월 25일', ['E1']),
                'department': field('내과', '내과', ['E3']),
                'exam_name': ABSENT,
                'location': field('본관 2층 내과 접수', '본관 2층 내과 접수', ['E4']),
            },
            'times': [{'kind': 'appointment', 'start': '09:30', 'end': None, 'raw_text': '오전 9시 30분',
                       'evidence_ids': ['E2'], 'status': 'extracted', 'review_reason': None}],
        }],
        'instructions': [{'category': 'bring', 'text': '준비물: 예약 안내문을 가져오세요.', 'applies_to': ['a1'],
                          'condition': None, 'evidence_ids': ['E5'], 'status': 'extracted', 'review_reason': None}],
        'contacts': [{'label': '문의', 'value': '02-1234-5678', 'evidence_ids': ['E6'],
                      'status': 'extracted', 'review_reason': None}],
    }
    output.update(overrides)
    return output


def result(doc: DocumentInput, output: dict) -> VisionResult:
    return VisionResult(document_id=doc.document_id, output=output, evidence=collect_evidence(doc),
                        usage={'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15})


def plan_from(*pairs: tuple[DocumentInput, dict]) -> dict:
    plan = build_plan(
        plan_id='0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d',
        results=[result(doc, output) for doc, output in pairs],
        page_counts=[len(doc.pages) for doc, _ in pairs],
        file_ids=[[p.file_id for p in doc.pages] for doc, _ in pairs],
    )
    return plan.model_dump(mode='json', exclude_unset=True)


class EvidenceTests(unittest.TestCase):
    def test_short_ids_skip_blank_lines_and_keep_marks_and_custom_fields(self) -> None:
        doc = document(custom=[{'name': 'department', 'value': '내과', 'raw_text': '진료과: 내과', 'confidence': 0.95}],
                       marks=['selected'])
        items = collect_evidence(doc)
        self.assertEqual(list(items), ['E1', 'E2', 'E3', 'E4', 'E5', 'E6', 'E7', 'E8'])
        self.assertEqual(items['E7'].kind, 'custom_field')
        self.assertEqual(items['E7'].confidence, 0.95)
        self.assertEqual(items['E8'].state, 'selected')

    def test_output_schema_is_strict_everywhere(self) -> None:
        def walk(node: dict) -> None:
            if node.get('type') == 'object':
                self.assertIs(node['additionalProperties'], False)
                self.assertEqual(set(node['required']), set(node['properties']))
                for child in node['properties'].values():
                    walk(child)
            if 'items' in node:
                walk(node['items'])
        walk(OUTPUT_SCHEMA)


class BuildPlanTests(unittest.TestCase):
    def test_valid_output_becomes_v1_plan(self) -> None:
        plan = plan_from((document(), model_output()))
        VisitPlan.model_validate_json(json.dumps(plan))
        self.assertEqual(plan['schema_version'], '1.0')
        self.assertEqual(plan['document']['pages'], [{'number': 1, 'masked_image_id': 'doc_a_p01'}])
        event = plan['events'][0]
        self.assertNotIn('exam_name', event['fields'])
        self.assertEqual(event['fields']['date']['value'], '2026-11-25')
        self.assertFalse(event['fields']['date']['needs_review'])
        self.assertIsNone(event['fields']['date']['confidence'])
        self.assertEqual(event['times'][0]['start'], '09:30')
        self.assertEqual(plan['instructions'][0]['applies_to'], ['a1'])
        self.assertIsNone(plan['instructions'][0]['timing'])
        self.assertFalse(plan['contacts'][0]['needs_review'])
        # 인용된 근거만 e1부터 다시 번호를 붙이고 원문·좌표는 OCR에서 가져온다.
        self.assertEqual([e['id'] for e in plan['evidence']], ['e1', 'e2', 'e3', 'e4', 'e5', 'e6'])
        self.assertEqual(plan['evidence'][0]['text'], LINES[0])
        self.assertEqual(event['fields']['date']['evidence_ids'], ['e1'])

    def test_confidence_comes_only_from_custom_model(self) -> None:
        doc = document(custom=[{'name': 'department', 'value': '내과', 'raw_text': '진료과: 내과', 'confidence': 0.95}])
        output = model_output()
        output['events'][0]['fields']['department'] = field('내과', '내과', ['E3', 'E7'])
        plan = plan_from((doc, output))
        self.assertEqual(plan['events'][0]['fields']['department']['confidence'], 0.95)
        self.assertIsNone(plan['events'][0]['fields']['location']['confidence'])

    def test_custom_confidence_is_used_even_when_not_cited(self) -> None:
        doc = document(custom=[
            {'name': 'location', 'value': '본관 2층 내과 접수', 'raw_text': '장소: 본관 2층 내과 접수', 'confidence': 0.96},
            {'name': 'appointment_time', 'value': '09:30:00', 'raw_text': '진료 시각: 오전 9시 30분', 'confidence': 0.94},
        ])
        event = plan_from((doc, model_output()))['events'][0]
        self.assertEqual(event['fields']['location']['confidence'], 0.96)
        self.assertEqual(event['times'][0]['confidence'], 0.94)
        self.assertFalse(event['times'][0]['needs_review'])

    def test_low_custom_confidence_does_not_override_clear_ocr(self) -> None:
        doc = document(custom=[{'name': 'department', 'value': '내과', 'raw_text': '진료과: 내과', 'confidence': 0.62}])
        department = plan_from((doc, model_output()))['events'][0]['fields']['department']
        self.assertFalse(department['needs_review'])
        self.assertIsNone(department['review_reason'])
        self.assertEqual(department['confidence'], 0.62)
        doc.pages[0].ocr_input['quality']['low_confidence_words'] = [
            {'text':'내과', 'confidence':.3, 'evidence_ids':[doc.pages[0].ocr_input['evidence'][2]['id']]}]
        self.assertTrue(plan_from((doc, model_output()))['events'][0]['fields']['department']['needs_review'])

    def test_low_confidence_ocr_word_inside_value_needs_review(self) -> None:
        date = plan_from((document(weak={1: '25일'}), model_output()))['events'][0]['fields']['date']
        self.assertEqual(date['review_reason'], 'low_confidence')

    def test_low_confidence_ocr_word_in_label_is_ignored(self) -> None:
        # "진료일:"의 "진"처럼 값이 아닌 항목 이름의 글자는 영향을 주지 않는다.
        date = plan_from((document(weak={1: '진'}), model_output()))['events'][0]['fields']['date']
        self.assertFalse(date['needs_review'])

    def test_invalid_date_is_cleared_and_flagged(self) -> None:
        output = model_output()
        output['events'][0]['fields']['date'] = field('2026-02-30', '2026년 11월 25일', ['E1'])
        date = plan_from((document(), output))['events'][0]['fields']['date']
        self.assertIsNone(date['value'])
        self.assertTrue(date['needs_review'])
        self.assertEqual(date['review_reason'], 'invalid_format')

    def test_invalid_time_is_cleared_and_flagged(self) -> None:
        output = model_output()
        output['events'][0]['times'][0]['start'] = '9시 30분'
        time = plan_from((document(), output))['events'][0]['times'][0]
        self.assertIsNone(time['start'])
        self.assertEqual(time['review_reason'], 'invalid_format')

    def test_unknown_evidence_ids_are_dropped(self) -> None:
        output = model_output()
        output['events'][0]['fields']['location'] = field('본관 2층 내과 접수', '본관 2층 내과 접수', ['E99'])
        location = plan_from((document(), output))['events'][0]['fields']['location']
        self.assertEqual(location['evidence_ids'], [])
        self.assertEqual(location['review_reason'], 'insufficient_evidence')

    def test_value_not_in_cited_evidence_needs_review(self) -> None:
        output = model_output()
        # 근거 줄에는 "내과"만 있는데 다른 과를 지어낸 경우
        output['events'][0]['fields']['department'] = field('신경과', '내과', ['E3'])
        department = plan_from((document(), output))['events'][0]['fields']['department']
        self.assertEqual(department['value'], '신경과')
        self.assertTrue(department['needs_review'])
        self.assertEqual(department['review_reason'], 'insufficient_evidence')

    def test_raw_text_not_in_cited_evidence_needs_review(self) -> None:
        output = model_output()
        output['events'][0]['times'][0]['raw_text'] = '오후 2시'
        self.assertTrue(plan_from((document(), output))['events'][0]['times'][0]['needs_review'])

    def test_missing_year_stays_null(self) -> None:
        output = model_output()
        output['events'][0]['fields']['date'] = field(None, '11월 25일', ['E1'], 'needs_review', 'incomplete')
        date = plan_from((document(), output))['events'][0]['fields']['date']
        self.assertIsNone(date['value'])
        self.assertEqual(date['review_reason'], 'incomplete')

    def test_unknown_event_link_needs_review(self) -> None:
        output = model_output()
        output['instructions'][0]['applies_to'] = ['a7']
        instruction = plan_from((document(), output))['instructions'][0]
        self.assertIsNone(instruction['applies_to'])
        self.assertEqual(instruction['review_reason'], 'unclear_event_link')

    def test_hallucinated_phone_number_needs_review(self) -> None:
        output = model_output()
        output['contacts'][0]['value'] = '1588-0000'
        self.assertTrue(plan_from((document(), output))['contacts'][0]['needs_review'])

    def test_two_documents_are_merged_and_sorted(self) -> None:
        later = model_output(hospital=field('가상병원', '가상병원', ['E7']))
        earlier_doc = document('doc_b', ['검사일: 2026년 11월 20일', '검사명: 복부 초음파', '금식: 검사 8시간 전부터 금식', '가상병원'])
        earlier = model_output(
            hospital=field('가상병원', '가상병원', ['E4']),
            doc_type='exam_appointment',
            events=[{'event_id': 'a1', 'kind': 'exam', 'fields': {
                'date': field('2026-11-20', '2026년 11월 20일', ['E1']),
                'department': ABSENT, 'location': ABSENT,
                'exam_name': field('복부 초음파', '복부 초음파', ['E2']),
            }, 'times': []}],
            instructions=[{'category': 'fasting', 'text': '금식: 검사 8시간 전부터 금식', 'applies_to': ['a1'],
                           'condition': None, 'evidence_ids': ['E3'], 'status': 'extracted', 'review_reason': None}],
            contacts=[],
        )
        plan = plan_from((document(lines=[*LINES[:6], '가상병원']), later), (earlier_doc, earlier))
        self.assertEqual(plan['document']['doc_type'], 'mixed')
        self.assertEqual([p['number'] for p in plan['document']['pages']], [1, 2])
        self.assertEqual([e['fields']['date']['value'] for e in plan['events']], ['2026-11-20', '2026-11-25'])
        fasting = next(i for i in plan['instructions'] if i['category'] == 'fasting')
        exam = next(e for e in plan['events'] if e['kind'] == 'exam')
        self.assertEqual(fasting['applies_to'], [exam['event_id']])
        exam_evidence = {e['id']: e for e in plan['evidence']}[exam['fields']['date']['evidence_ids'][0]]
        self.assertEqual(exam_evidence['page'], 2)

    def test_printed_only_candidates_are_not_returned(self) -> None:
        output = model_output()
        output['events'][0]['fields']['department']['candidates'] = [candidate('내과', '내과', 'printed', ['E3'])]
        self.assertNotIn('candidates', plan_from((document(), output))['events'][0]['fields']['department'])

    def test_checkbox_choice_keeps_value_and_candidate(self) -> None:
        doc = document(lines=[*LINES[:6], '별관'], marks=['selected'])
        doc.pages[0].ocr_input['evidence'][-1]['bbox'] = [.05, .7, .09, .74]
        output = model_output()
        output['events'][0]['fields']['location'] = field(
            '별관', '별관', ['E7', 'E8'], candidates=[candidate('별관', '별관', 'checkbox', ['E7', 'E8'])])
        location = plan_from((doc, output))['events'][0]['fields']['location']
        self.assertEqual(location['value'], '별관')
        self.assertFalse(location['needs_review'])
        self.assertEqual(location['candidates'][0]['mark'], 'checkbox')
        self.assertEqual(len(location['candidates'][0]['evidence_ids']), 2)

    def test_corrected_time_is_not_confirmed_and_keeps_both_candidates(self) -> None:
        doc = document(lines=[*LINES[:6], '진료 시각: 오전 9시 30분 → 10:30'])
        output = model_output()
        output['events'][0]['times'][0] = {
            'kind': 'appointment', 'start': '10:30', 'end': None, 'raw_text': '10:30', 'evidence_ids': ['E7'],
            'status': 'needs_review', 'review_reason': 'conflict',
            'candidates': [candidate('09:30', '오전 9시 30분', 'crossed_out', ['E7']),
                           candidate('10:30', '10:30', 'handwritten', ['E7'])],
        }
        plan = plan_from((doc, output))
        time = plan['events'][0]['times'][0]
        self.assertIsNone(time['start'])
        self.assertTrue(time['needs_review'])
        self.assertEqual(time['review_reason'], 'conflict')
        self.assertEqual([c['mark'] for c in time['candidates']], ['crossed_out', 'handwritten'])
        evidence_ids = {e['id'] for e in plan['evidence']}
        self.assertTrue(set(time['candidates'][1]['evidence_ids']) <= evidence_ids)

    def test_conflicting_dates_are_not_confirmed_even_if_model_marked_extracted(self) -> None:
        output = model_output()
        output['events'][0]['fields']['date'] = field('2026-11-25', '2026년 11월 25일', ['E1'], candidates=[
            candidate('2026-11-25', '2026년 11월 25일', 'printed', ['E1']),
            candidate('2026-11-26', '26일', 'handwritten', ['E1']),
        ])
        date = plan_from((document(), output))['events'][0]['fields']['date']
        self.assertIsNone(date['value'])
        self.assertEqual(date['review_reason'], 'conflict')
        self.assertEqual(len(date['candidates']), 2)

    def test_invalid_candidate_values_are_cleared(self) -> None:
        output = model_output()
        output['events'][0]['fields']['date']['candidates'] = [
            candidate('2026-13-01', '13월 1일', 'handwritten', ['E1', 'E99'])]
        date = plan_from((document(), output))['events'][0]['fields']['date']
        self.assertIsNone(date['candidates'][0]['value'])
        self.assertEqual(date['candidates'][0]['evidence_ids'], ['e1'])
        self.assertEqual(date['value'], '2026-11-25')

    def test_out_of_scope_document(self) -> None:
        plan = plan_from((document(), model_output(doc_type='out_of_scope', events=[], instructions=[], contacts=[])))
        self.assertEqual(plan['document']['doc_type'], 'out_of_scope')
        self.assertEqual(plan['events'], [])


class FakeClient:
    def with_options(self, **_options):
        return self

    def __init__(self, content: str, finish_reason: str = 'stop') -> None:
        self.calls: list[dict] = []
        message = SimpleNamespace(content=content, refusal=None)
        response = SimpleNamespace(
            choices=[SimpleNamespace(message=message, finish_reason=finish_reason)],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50, total_tokens=150),
        )

        def create(**kwargs):
            self.calls.append(kwargs)
            return response

        self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))


class InterpretTests(unittest.TestCase):
    def setUp(self) -> None:
        environment = patch.dict(os.environ, {'AZURE_OPENAI_DEPLOYMENT': 'vision-sol'})
        environment.start()
        self.addCleanup(environment.stop)

    def test_request_uses_strict_schema_image_and_short_evidence_ids(self) -> None:
        client = FakeClient(json.dumps(model_output()))
        vision_result = interpret_document(document(), client)
        call = client.calls[0]
        self.assertEqual(call['model'], 'vision-sol')
        self.assertTrue(call['response_format']['json_schema']['strict'])
        user_parts = call['messages'][1]['content']
        self.assertIn('E1 [p1 줄] 진료일: 2026년 11월 25일', user_parts[0]['text'])
        self.assertTrue(user_parts[-1]['image_url']['url'].startswith('data:image/jpeg;base64,'))
        self.assertNotIn('temperature', call)
        self.assertEqual(vision_result.usage['total_tokens'], 150)

    def test_truncated_response_fails(self) -> None:
        with self.assertRaises(VisionFailed):
            interpret_document(document(), FakeClient('{"doc_type": ', finish_reason='length'))

    def test_missing_configuration(self) -> None:
        with patch.dict(os.environ, {'AZURE_OPENAI_DEPLOYMENT': ''}):
            with self.assertRaises(VisionNotConfigured):
                interpret_document(document(), FakeClient('{}'))


class CreatePlanApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.key = secrets.token_urlsafe(24)
        environment = patch.dict(os.environ, {'API_KEY': cls.key, 'AZURE_OPENAI_DEPLOYMENT': 'vision-sol',
                                              'BLOB_CONNECTION_STRING': ''})
        environment.start()
        cls.addClassCleanup(environment.stop)
        cls.client = cls.enterClassContext(TestClient(create_app(), raise_server_exceptions=False))

    def setUp(self) -> None:
        self.headers = {'X-API-Key': self.key}
        # Router-only tests stub storage boundaries; device authorization is
        # exercised with real in-memory storage in test_device_access.py.
        self.enterContext(patch('server.routers.plans.check_document_access'))
        self.enterContext(patch('server.routers.plans.check_plan_access'))
        self.enterContext(patch('server.routers.plans.claim_plan_request', return_value=UnitClaim(
            '0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d')))

    def post(self, body: dict):
        return self.client.post('/api/plans', json=body, headers=self.headers)

    def test_creates_and_saves_plan(self) -> None:
        saved = []
        with patch('server.routers.plans.load_document_input', side_effect=lambda i: document(i, lines=[*LINES[:6], '가상병원'])), \
                patch('server.routers.plans.create_client', return_value=FakeClient(json.dumps(model_output(hospital=field('가상병원', '가상병원', ['E7']))))), \
                patch('server.routers.plans.save_plan', side_effect=saved.append):
            response = self.post({'document_ids': ['doc_a', 'doc_b', 'doc_a']})
        self.assertEqual(response.status_code, 200)
        plan = VisitPlan.model_validate_json(response.content)
        self.assertEqual(len(plan.document.pages), 2)  # 중복 ID는 한 번만
        self.assertEqual(saved[0].document_id, plan.document_id)
        self.assertNotIn('exam_name', response.json()['events'][0]['fields'])

    def test_requires_api_key(self) -> None:
        response = self.client.post('/api/plans', json={'document_ids': ['doc_a']})
        self.assertEqual(response.status_code, 401)

    def test_rejects_empty_list(self) -> None:
        self.assertEqual(self.post({'document_ids': []}).status_code, 422)

    def test_document_store_unavailable_is_service_unavailable(self) -> None:
        # UUID 검증을 통과한 요청에서 저장소 미설정 오류를 확인한다.
        response = self.post({'document_ids': ['3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b']})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['error_code'], 'service_unavailable')

    def test_unknown_document(self) -> None:
        from server.services.plan_inputs import DocumentNotFound
        with patch('server.routers.plans.load_document_input', side_effect=DocumentNotFound('x')):
            response = self.post({'document_ids': ['doc_x']})
        self.assertEqual(response.status_code, 404)

    def test_vision_failure_is_bad_gateway(self) -> None:
        with patch('server.routers.plans.load_document_input', side_effect=lambda i: document(i)), \
                patch('server.routers.plans.create_client', return_value=FakeClient('', finish_reason='length')):
            response = self.post({'document_ids': ['doc_a']})
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json()['error_code'], 'upstream_failed')

    def test_vision_not_configured(self) -> None:
        with patch('server.routers.plans.load_document_input', side_effect=lambda i: document(i)), \
                patch('server.routers.plans.create_client', side_effect=VisionNotConfigured):
            response = self.post({'document_ids': ['doc_a']})
        self.assertEqual(response.status_code, 503)

    def test_saved_plan_can_be_read_back(self) -> None:
        plan = build_plan('0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d', [result(document(), model_output())], [1],
                          [['doc_a_p01']])
        with patch('server.routers.plans.get_plan', return_value=plan):
            response = self.client.get(f'/api/plans/{plan.document_id}', headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['document_id'], plan.document_id)


class PlanInputsTests(unittest.TestCase):
    def test_without_blob_module_inputs_are_not_configured(self) -> None:
        from server.services import plan_inputs
        with patch.object(plan_inputs, '_blob', side_effect=plan_inputs.InputsNotConfigured):
            with self.assertRaises(plan_inputs.InputsNotConfigured):
                plan_inputs.load_document_input('3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b')

    def test_invalid_document_id(self) -> None:
        from server.services import plan_inputs
        with self.assertRaises(plan_inputs.DocumentNotFound):
            plan_inputs.load_document_input('../secret')


if __name__ == '__main__':
    unittest.main()
