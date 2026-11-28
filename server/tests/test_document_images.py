import copy
from datetime import timedelta
from io import BytesIO
import json
import unittest
from unittest.mock import patch

from azure.core.exceptions import ServiceRequestError
from PIL import Image

from server.services.blob import load_document
from server.services.operations import now, stamp
from server.services.plan_inputs import load_document_input
from server.services.vision import collect_evidence
from server.tests import test_offline_integration as integration
from server.tests.test_plans import field, model_output, ocr_input


class DocumentImageApiTests(unittest.TestCase):
    def setUp(self):
        integration.OfflineIntegrationTests.setUp(self)

    def upload_pages(self, colors=('white', 'silver', 'gray')):
        files = []
        for color in colors:
            output = BytesIO()
            Image.new('RGB', (1200, 1600), color).save(output, format='PNG')
            files.append(('files', ('page.png', output.getvalue(), 'image/png')))
        response = self.client.post('/api/documents', headers=self.headers, files=files)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def image(self, document_id, page):
        return self.client.get(f'/api/documents/{document_id}/pages/{page}/image', headers=self.headers)

    def update_document(self, document):
        self.uploads.files[f"{document['document_id']}/ocr.json"] = json.dumps(document).encode()

    def test_multiple_pages_return_exact_stored_images_without_ai_or_writes(self):
        document = self.upload_pages()
        before = dict(self.uploads.files)
        ocr_calls = self.ocr.await_count
        for page in (3, 1, 2):
            response = self.image(document['document_id'], page)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, before[f"{document['document_id']}/p{page:02d}.jpg"])
            self.assertEqual(response.headers['content-type'], 'image/jpeg')
            self.assertEqual(response.headers['cache-control'], 'private, no-store')
            self.assertEqual(response.headers['x-content-type-options'], 'nosniff')
            with Image.open(BytesIO(response.content)) as image:
                self.assertEqual(image.size, (1200, 1600))
        self.assertEqual(self.uploads.files, before)
        self.assertEqual(self.ocr.await_count, ocr_calls)
        self.completion.assert_not_called()

    def test_authentication_runs_before_storage_access(self):
        path = '/api/documents/11111111-1111-4111-8111-111111111111/pages/1/image'
        with patch('server.services.document_images.load_document') as load:
            for headers in ({}, {'X-API-Key': 'wrong-key'}):
                response = self.client.get(path, headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.json()['error_code'], 'unauthorized')
            load.assert_not_called()

    def test_missing_document_page_and_image_are_not_found(self):
        document = self.upload_pages(('white',))
        for document_id, page in (
            ('11111111-1111-4111-8111-111111111111', 1),
            (document['document_id'], 2), (document['document_id'], 0),
            (document['document_id'], 11), ('not-a-document', 1),
        ):
            with self.subTest(document_id=document_id, page=page):
                response = self.image(document_id, page)
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json()['error_code'], 'not_found')
        del self.uploads.files[f"{document['document_id']}/p01.jpg"]
        self.assertEqual(self.image(document['document_id'], 1).status_code, 404)

    def test_invalid_identifiers_do_not_read_storage(self):
        with patch('server.services.document_images.load_document') as load:
            for document_id in ('not-a-document', 'https:evil', '00000000000000000000000000000000'):
                self.assertEqual(self.image(document_id, 1).status_code, 404)
            self.assertEqual(self.image('11111111-1111-4111-8111-111111111111', -1).status_code, 404)
            load.assert_not_called()

    def test_cannot_read_another_document_or_page_through_stored_reference(self):
        document = self.upload_pages()
        other = self.upload_pages(('red',))
        bad_values = (
            f"uploads/{other['document_id']}/p01.jpg",
            f"uploads/{document['document_id']}/p02.jpg",
            f"uploads/{document['document_id']}/ocr.json",
            'https://example.invalid/image.jpg',
            f"uploads/{document['document_id']}/../p01.jpg",
        )
        for image_ref in bad_values:
            with self.subTest(image_ref=image_ref), patch('server.services.document_images.load_upload') as load:
                changed = copy.deepcopy(document)
                changed['pages'][0]['image_ref'] = image_ref
                self.update_document(changed)
                response = self.image(document['document_id'], 1)
                self.assertEqual(response.status_code, 503)
                self.assertNotIn(image_ref, response.text)
                load.assert_not_called()

    def test_invalid_page_metadata_is_not_used(self):
        document = self.upload_pages()
        variants = []
        for key, value in (('page', 2), ('page', True), ('file_id', 'other_p01')):
            changed = copy.deepcopy(document)
            changed['pages'][0][key] = value
            variants.append(changed)
        variants.extend(({'document_id': 'other', 'pages': document['pages']},
                         {'document_id': document['document_id'], 'pages': None}))
        for changed in variants:
            with self.subTest(changed=changed), patch('server.services.document_images.load_upload') as load:
                self.update_document(changed)
                self.assertEqual(self.image(document['document_id'], 1).status_code, 503)
                load.assert_not_called()

    def test_expired_document_keeps_existing_error_and_never_downloads_image(self):
        document = self.upload_pages(('white',))
        name = f"result-index/ocr/{document['document_id']}.json"
        index = json.loads(self.uploads.files[name])
        index['expires_at'] = stamp(now() - timedelta(seconds=1))
        self.uploads.files[name] = json.dumps(index).encode()
        with patch('server.services.document_images.load_upload') as load:
            response = self.image(document['document_id'], 1)
            self.assertEqual(response.status_code, 410)
            body = response.json()
            self.assertEqual(body['error_code'], 'analysis_expired')
            self.assertEqual(body['detail']['operation_id'], index['operation_id'])
            self.assertEqual(body['detail']['state'], 'expired')
            self.assertFalse(body['detail']['retryable'])
            load.assert_not_called()

    def test_expiry_is_checked_again_when_loading_image(self):
        document = self.upload_pages(('white',))
        def expire_after_document_read(document_id):
            result = load_document(document_id)
            name = f'result-index/ocr/{document_id}.json'
            index = json.loads(self.uploads.files[name])
            index['expires_at'] = stamp(now() - timedelta(seconds=1))
            self.uploads.files[name] = json.dumps(index).encode()
            return result
        with patch('server.services.document_images.load_document', side_effect=expire_after_document_read):
            self.assertEqual(self.image(document['document_id'], 1).status_code, 410)

    def test_storage_failure_does_not_expose_provider_message(self):
        with patch('server.services.document_images.load_document', side_effect=ServiceRequestError('private-storage-details')):
            response = self.image('11111111-1111-4111-8111-111111111111', 1)
            self.assertEqual(response.status_code, 503)
            self.assertNotIn('private-storage-details', response.text)

    def test_corrupt_document_and_non_image_payload_are_unavailable(self):
        document = self.upload_pages(('white',))
        name = f"{document['document_id']}/ocr.json"
        self.uploads.files[name] = b'not-json'
        self.assertEqual(self.image(document['document_id'], 1).status_code, 503)
        self.update_document(document)
        self.uploads.files[f"{document['document_id']}/p01.jpg"] = b'<script>not an image</script>'
        self.assertEqual(self.image(document['document_id'], 1).status_code, 503)

    def test_old_document_without_retention_index_keeps_existing_policy(self):
        document = self.upload_pages(('white',))
        del self.uploads.files[f"result-index/ocr/{document['document_id']}.json"]
        self.assertEqual(self.image(document['document_id'], 1).status_code, 200)


    def configure_evidence(self, document, missing_pages=()):
        for raw in document['pages']:
            page = raw['page']
            if page in missing_pages:
                raw.update(processing_status='failed', ocr_input=None,
                           error={'code': 'invalid_ocr_result', 'message': '인식 실패'})
                continue
            ocr = ocr_input(document['document_id'], [
                '가상병원', f'{page}번 안내: 접수증을 가져오세요.', '합성문서 ' + document['document_id'],
            ])
            ocr['image'] = {'file_id': raw['file_id'], 'page': page, 'ref': raw['image_ref']}
            for index, evidence in enumerate(ocr['evidence'], 1):
                evidence['id'] = f"{raw['file_id']}:line:{index}"
                evidence['page'] = page
            raw.update(ocr_input=ocr, error=None, processing_status='succeeded')
        if missing_pages:
            document['processing_status'] = 'partial'
        self.update_document(document)

    def create_example(self, *, missing_pages=()):
        first = self.upload_pages()
        second = self.upload_pages(('red',))
        self.configure_evidence(first, missing_pages)
        self.configure_evidence(second)
        outputs = {}
        expected = {}
        for document in (first, second):
            items = collect_evidence(load_document_input(document['document_id']))
            hospital_id = next(key for key, item in items.items() if item.text == '가상병원')
            instructions = []
            for key, item in items.items():
                if item.text == '가상병원' or item.text.startswith('합성문서 '):
                    continue
                original = int(item.source_id.split('_p')[-1].split(':')[0])
                text = item.text
                instructions.append({'category': 'bring', 'text': text, 'applies_to': None,
                                     'condition': None, 'evidence_ids': [key],
                                     'status': 'extracted', 'review_reason': None})
                expected[(document['document_id'], original)] = item.bbox
            outputs[document['document_id']] = model_output(
                doc_type='preparation_guide', events=[], contacts=[], instructions=instructions,
                hospital=field('가상병원', '가상병원', [hospital_id]))
        base = self.completion.return_value
        def answer(**kwargs):
            prompt = kwargs['messages'][1]['content'][0]['text']
            identity = next(identity for identity in outputs if identity in prompt)
            response = base.model_copy(deep=True)
            response.choices[0].message.content = json.dumps(outputs[identity])
            return response
        self.completion.side_effect = answer
        response = self.client.post('/api/plans', headers=self.headers,
                                    json={'document_ids': [first['document_id'], second['document_id']]})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json(), first, second, expected

    def check_images(self, plan, expected):
        pages = {page['number']: page for page in plan['document']['pages']}
        actual = {}
        for evidence in plan['evidence']:
            file_id = pages[evidence['page']]['masked_image_id']
            document_id, page = file_id.rsplit('_p', 1)
            response = self.image(document_id, int(page))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, self.uploads.files[f'{document_id}/p{int(page):02d}.jpg'])
            if evidence['text'] != '가상병원':
                actual[(document_id, int(page))] = evidence['bbox']
        self.assertEqual(actual, expected)

    def test_multi_document_evidence_keeps_original_page_and_coordinates(self):
        plan, first, second, expected = self.create_example()
        self.assertEqual([p['masked_image_id'] for p in plan['document']['pages']],
                         [p['file_id'] for p in first['pages']] + [second['pages'][0]['file_id']])
        self.check_images(plan, expected)

    def test_failed_middle_page_does_not_shift_image_lookup(self):
        plan, first, second, expected = self.create_example(missing_pages=(2,))
        self.assertEqual(plan['document']['completeness'], 'missing_pages')
        self.assertEqual(plan['document']['pages'], [
            {'number': 1, 'masked_image_id': first['pages'][0]['file_id']},
            {'number': 2, 'masked_image_id': first['pages'][2]['file_id']},
            {'number': 3, 'masked_image_id': second['pages'][0]['file_id']},
        ])
        self.check_images(plan, expected)
        self.assertEqual(self.image(first['document_id'], 2).status_code, 200)

    def test_saved_plan_round_trip_keeps_evidence_mapping(self):
        plan, _, _, expected = self.create_example(missing_pages=(1, 2))
        loaded = self.client.get('/api/plans/' + plan['document_id'], headers=self.headers)
        self.assertEqual(loaded.status_code, 200)
        self.assertEqual(loaded.json(), plan)
        self.check_images(loaded.json(), expected)
