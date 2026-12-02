import json
import secrets
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from server.main import create_app
from server.schemas.visit_plan import VisitPlan
from server.tests.storage_fakes import UnitClaim
from server.tests.test_plans import (
    FakeClient, LINES, document, field, model_output, plan_from,
)


GUIDE_LINES = [
    '가상병원',
    '검사 준비 안내',
    '예약 안내문을 가져오세요.',
    '보호자 동행이 안내된 경우 보호자와 함께 오세요.',
    '검사 30분 전까지 접수해 주세요.',
    '문의: 02-0000-0000',
    '안내문 발행일: 2026년 11월 27일',
]


def guide_output():
    return model_output(
        doc_type='preparation_guide',
        hospital=field('가상병원', '가상병원', ['E1']),
        events=[],
        instructions=[
            {'category': category, 'text': GUIDE_LINES[line - 1], 'applies_to': None,
             'condition': condition, 'evidence_ids': [f'E{line}'],
             'status': 'extracted', 'review_reason': None}
            for line, category, condition in (
                (3, 'bring', None),
                (4, 'caution', '보호자 동행이 안내된 경우'),
                (5, 'arrival', None),
            )
        ],
        contacts=[{'label': '문의', 'value': '02-0000-0000', 'evidence_ids': ['E6'],
                   'status': 'extracted', 'review_reason': None}],
    )


class PreparationGuideTests(unittest.TestCase):
    def test_guide_keeps_instructions_conditions_contacts_and_evidence_without_events(self):
        plan = plan_from((document('guide', GUIDE_LINES), guide_output()))
        self.assertEqual(plan['document']['doc_type'], 'preparation_guide')
        self.assertEqual(plan['events'], [])
        self.assertEqual(plan['document']['hospital'], '가상병원')
        self.assertEqual([i['text'] for i in plan['instructions']], GUIDE_LINES[2:5])
        self.assertEqual(plan['instructions'][1]['condition'], '보호자 동행이 안내된 경우')
        self.assertEqual(plan['contacts'][0]['value'], '02-0000-0000')
        by_id = {e['id']: e for e in plan['evidence']}
        for item in plan['instructions']:
            self.assertIsNone(item['applies_to'])
            self.assertIsNone(item['timing'])
            self.assertTrue(item['needs_review'])
            self.assertEqual(item['review_reason'], 'unclear_event_link')
            evidence = by_id[item['evidence_ids'][0]]
            self.assertEqual(evidence['text'], item['text'])
            self.assertEqual(evidence['page'], 1)
            self.assertIsNotNone(evidence['bbox'])

    def test_guide_does_not_create_an_event_from_publication_date_or_attach_to_it(self):
        output = guide_output()
        output['events'] = [{
            'event_id': 'a1', 'kind': 'exam',
            'fields': {'date': field('2026-11-27', '2026년 11월 27일', ['E7'])},
            'times': [],
        }]
        output['instructions'][0]['applies_to'] = ['a1']
        plan = plan_from((document('guide', GUIDE_LINES), output))
        self.assertEqual(plan['events'], [])
        self.assertIsNone(plan['instructions'][0]['applies_to'])

    def test_unreadable_appointment_date_keeps_the_appointment(self):
        lines = ['진료일: [읽을 수 없음]', *LINES[1:]]
        output = model_output()
        output['events'][0]['fields']['date'] = field(
            None, '[읽을 수 없음]', ['E1'], 'needs_review', 'illegible')
        plan = plan_from((document(lines=lines), output))
        self.assertEqual(plan['document']['doc_type'], 'clinic_appointment')
        self.assertEqual(len(plan['events']), 1)
        self.assertEqual(plan['events'][0]['times'][0]['start'], '09:30')
        date = plan['events'][0]['fields']['date']
        self.assertIsNone(date['value'])
        self.assertEqual(date['review_reason'], 'illegible')

    def test_missing_appointment_date_keeps_the_appointment(self):
        output = model_output()
        output['events'][0]['fields']['date'] = field(None, None, [], 'needs_review', 'incomplete')
        plan = plan_from((document(lines=['진료일:', *LINES[1:]]), output))
        self.assertEqual(plan['document']['doc_type'], 'clinic_appointment')
        self.assertEqual(len(plan['events']), 1)
        self.assertEqual(plan['events'][0]['fields']['date']['review_reason'], 'incomplete')

    def test_guide_stays_unlinked_in_either_document_order(self):
        appointment = (document('appointment', [*LINES[:6], '가상병원']),
                       model_output(hospital=field('가상병원', '가상병원', ['E7'])))
        guide = (document('guide', GUIDE_LINES), guide_output())
        for pairs in ((appointment, guide), (guide, appointment)):
            with self.subTest(first=pairs[0][0].document_id):
                plan = plan_from(*pairs)
                self.assertEqual(plan['document']['doc_type'], 'mixed')
                self.assertEqual(len(plan['events']), 1)
                unlinked = [i for i in plan['instructions'] if i['applies_to'] is None]
                self.assertEqual(len(unlinked), 3)
                guide_page = 1 if pairs[0][0].document_id == 'guide' else 2
                by_id = {e['id']: e for e in plan['evidence']}
                for item in unlinked:
                    self.assertEqual(by_id[item['evidence_ids'][0]]['page'], guide_page)

    def test_multiple_guides_still_have_no_appointments(self):
        plan = plan_from((document('guide_a', GUIDE_LINES), guide_output()),
                         (document('guide_b', GUIDE_LINES), guide_output()))
        self.assertEqual(plan['document']['doc_type'], 'preparation_guide')
        self.assertEqual(plan['events'], [])
        self.assertEqual(len(plan['instructions']), 3)
        self.assertTrue(all(len(i['evidence_ids']) == 2 for i in plan['instructions']))

    def test_source_errors_take_precedence_over_missing_event_link(self):
        for reason in ('illegible', 'insufficient_evidence'):
            with self.subTest(reason=reason):
                output = guide_output()
                output['instructions'][0].update(status='needs_review', review_reason=reason)
                if reason == 'insufficient_evidence':
                    output['instructions'][0]['evidence_ids'] = ['E99']
                item = plan_from((document('guide', GUIDE_LINES), output))['instructions'][0]
                self.assertTrue(item['needs_review'])
                self.assertEqual(item['review_reason'], reason)

    def test_contract_example_matches_builder_output(self):
        path = Path(__file__).resolve().parents[2] / 'schema/examples/EX_PREPARATION_GUIDE_001_v1.json'
        example = json.loads(path.read_text(encoding='utf-8'))
        VisitPlan.model_validate_json(json.dumps(example))
        plan = plan_from((document('guide', GUIDE_LINES), guide_output()))
        for item in plan['instructions']:
            self.assertEqual(set(item.pop('review_details')), {'content', 'linking'})
        self.assertEqual(example, plan)

    def test_api_returns_and_saves_guide_without_events(self):
        key = secrets.token_urlsafe(24)
        plan_id = '0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d'
        client = FakeClient(json.dumps(guide_output(), ensure_ascii=False))
        with patch.dict('os.environ', {'API_KEY': key, 'AZURE_OPENAI_DEPLOYMENT': 'synthetic'}), \
                patch('server.routers.plans.claim_plan_request', return_value=UnitClaim(plan_id)), \
                patch('server.routers.plans.check_document_access'), \
                patch('server.routers.plans.load_document_input', return_value=document('guide', GUIDE_LINES)), \
                patch('server.routers.plans.create_client', return_value=client), \
                patch('server.routers.plans.save_plan') as save, \
                TestClient(create_app()) as api:
            response = api.post('/api/plans', headers={'X-API-Key': key}, json={'document_ids': ['guide']})
        self.assertEqual(response.status_code, 200)
        plan = response.json()
        self.assertEqual(plan['document']['doc_type'], 'preparation_guide')
        self.assertEqual(plan['events'], [])
        self.assertEqual(save.call_args.args[0].model_dump(mode='json', exclude_unset=True), plan)
        allowed_types = client.calls[0]['response_format']['json_schema']['schema']['properties']['doc_type']['enum']
        self.assertIn('preparation_guide', allowed_types)
