import unittest

from server.main import create_app


class UploadSchemaTests(unittest.TestCase):
    def test_swagger_exposes_document_and_audio_file_inputs(self):
        schema = create_app().openapi()
        for path, field, multiple in [
            ('/api/documents', 'files', True), ('/api/speech/stt', 'audio', False),
        ]:
            with self.subTest(path=path):
                body = schema['paths'][path]['post']['requestBody']['content']['multipart/form-data']['schema']
                body = schema['components']['schemas'][body['$ref'].split('/')[-1]]
                value = body['properties'][field]
                if multiple:
                    self.assertEqual(value['type'], 'array')
                    value = value['items']
                self.assertEqual(value['type'], 'string')
                self.assertEqual(value['format'], 'binary')
                self.assertNotIn(field, body.get('required', []))
