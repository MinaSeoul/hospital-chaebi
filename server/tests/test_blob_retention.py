import unittest
from unittest.mock import patch
from uuid import uuid4

from azure.core.exceptions import ServiceRequestError

import server.tests.test_offline_integration as integration
from server.services.blob import RETENTION_TAGS, save_document, save_upload
from server.tests.storage_fakes import MemoryContainer
from tools.backfill_upload_retention_tags import backfill, is_upload_payload_name, merged_retention_tags


class PayloadRetentionTagTests(unittest.TestCase):
    def test_backfill_accepts_only_uuid_payload_paths(self):
        document_id = str(uuid4())
        self.assertTrue(is_upload_payload_name(f'{document_id}/p01.jpg'))
        self.assertTrue(is_upload_payload_name(f'{document_id}/p10.jpg'))
        self.assertTrue(is_upload_payload_name(f'{document_id}/ocr.json'))
        for name in ('operations/x.json', 'analysis-history/x.json', 'result-index/ocr/x.json',
                     'requests/x.json', 'staged-results/x.json', f'{document_id}/p11.jpg',
                     f'{document_id}/other.json', 'not-a-uuid/ocr.json'):
            self.assertFalse(is_upload_payload_name(name), name)

    def test_backfill_tag_merge_preserves_existing_tags(self):
        self.assertEqual(merged_retention_tags({'owner': 'team4'}), {
            'owner': 'team4', **RETENTION_TAGS,
        })

    def test_backfill_is_dry_run_by_default_and_apply_preserves_tags(self):
        container = MemoryContainer()
        document_id = str(uuid4())
        payload = f'{document_id}/ocr.json'
        container.files[payload] = b'{}'
        container.tags[payload] = {'owner': 'team4'}
        container.files['operations/ocr_test.json'] = b'{}'

        dry_run = backfill(container, apply=False, emit=lambda _line: None)
        self.assertEqual(dry_run, {'candidates': 1, 'change': 1, 'unchanged': 0, 'failed': 0})
        self.assertEqual(container.tags[payload], {'owner': 'team4'})

        applied = backfill(container, apply=True, emit=lambda _line: None)
        self.assertEqual(applied, {'candidates': 1, 'change': 1, 'unchanged': 0, 'failed': 0})
        self.assertEqual(container.tags[payload], {'owner': 'team4', **RETENTION_TAGS})
        self.assertNotIn('operations/ocr_test.json', container.tags)

    def test_existing_image_repairs_retention_tag_and_preserves_other_tags(self):
        container = MemoryContainer()
        container.files['document/p01.jpg'] = b'image'
        container.tags['document/p01.jpg'] = {'owner': 'team4'}

        with patch('server.services.blob._uploads_container', return_value=container):
            save_upload('document', 1, b'image', 'image/jpeg')

        self.assertEqual(container.tags['document/p01.jpg'], {
            'owner': 'team4', **RETENTION_TAGS,
        })

    def test_existing_ocr_repairs_retention_tag_and_preserves_other_tags(self):
        container = MemoryContainer()
        document_id = str(uuid4())
        result = {'document_id': document_id, 'pages': []}
        with patch('server.services.blob._uploads_container', return_value=container):
            save_document(result)
            container.tags[f'{document_id}/ocr.json'] = {'owner': 'team4'}
            save_document(result)

        self.assertEqual(container.tags[f'{document_id}/ocr.json'], {
            'owner': 'team4', **RETENTION_TAGS,
        })

    def test_tag_repair_failure_is_not_ignored(self):
        container = MemoryContainer()
        container.files['document/p01.jpg'] = b'image'
        blob = container.get_blob_client('document/p01.jpg')
        with patch.object(container, 'get_blob_client', return_value=blob), \
                patch.object(blob, 'set_blob_tags', side_effect=ServiceRequestError('synthetic tag outage')), \
                patch('server.services.blob._uploads_container', return_value=container):
            with self.assertRaises(ServiceRequestError):
                save_upload('document', 1, b'image', 'image/jpeg')


class RetentionIntegrationTests(unittest.TestCase):
    setUp = integration.OfflineIntegrationTests.setUp
    upload = integration.OfflineIntegrationTests.upload
    plan = integration.OfflineIntegrationTests.plan

    def test_only_upload_payloads_receive_seven_day_tag(self):
        document = self.upload()
        plan = self.plan(document['document_id'])
        self.assertEqual(plan.status_code, 200)

        payload_names = {
            document['pages'][0]['image_ref'].removeprefix('uploads/'),
            f"{document['document_id']}/ocr.json",
        }
        self.assertTrue(payload_names.issubset(self.uploads.files))
        for name in payload_names:
            self.assertEqual(self.uploads.tags.get(name), RETENTION_TAGS)

        preserved_prefixes = ('operations/', 'analysis-history/', 'result-index/',
                              'staged-results/', 'requests/')
        for name in self.uploads.files:
            if name.startswith(preserved_prefixes):
                self.assertNotIn(name, self.uploads.tags)
        for name in self.results.files:
            self.assertNotIn(name, self.results.tags)

    def test_persisting_recovery_still_reuses_checkpoint(self):
        document = self.upload()
        with patch('server.routers.plans.save_plan', side_effect=ServiceRequestError('synthetic outage')):
            failed = self.plan(document['document_id'])
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(failed.json()['detail']['state'], 'persisting')
        self.assertEqual(self.plan(document['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)

    def test_retryable_pre_call_failure_still_retries_once(self):
        document = self.upload()
        with patch('server.routers.plans._vision_slots.acquire', return_value=False):
            self.assertEqual(self.plan(document['document_id']).status_code, 503)
        self.completion.assert_not_called()
        self.assertEqual(self.plan(document['document_id']).status_code, 200)
        self.assertEqual(self.completion.call_count, 1)


if __name__ == '__main__':
    unittest.main()
