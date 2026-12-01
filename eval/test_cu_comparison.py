import hashlib
import tempfile
import unittest
from pathlib import Path

import httpx

from eval.cu_adapter import Grounding, adapt, value, source_excerpt, appointment_clock
from eval.cu_client import ContentUnderstanding, record_submission, write_json
from eval.cu_schema import analyzer_definition
from eval.run_cu_comparison import select
from eval.summarize_cu_comparison import cu_cost


class ClientTests(unittest.TestCase):
    def client(self, handler):
        client = ContentUnderstanding({'CU_ENDPOINT': 'https://example.test', 'CU_KEY': 'test-key'},
                                      transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)
        return client

    def test_foreign_operation_never_receives_key(self):
        calls = []
        client = self.client(lambda request: calls.append(request))
        with self.assertRaises(ValueError):
            client.poll('https://other.test/operation')
        self.assertEqual(calls, [])

    def test_pending_operation_is_polled_without_another_post(self):
        methods = []
        def handler(request):
            methods.append(request.method)
            return httpx.Response(200, json={'status': 'Succeeded', 'result': {}})
        client = self.client(handler)
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'operation.json'
            write_json(file, {'identity': {'image': 'same'}, 'location': 'https://example.test/op'})
            client.analyze('analyzer', b'image', file, {'image': 'same'})
        self.assertEqual(methods, ['GET'])

    def test_unknown_submission_and_changed_input_block_retry(self):
        calls = []
        client = self.client(lambda request: calls.append(request))
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'operation.json'
            write_json(file, {'identity': {'image': 'same'}, 'state': 'submitting'})
            with self.assertRaises(RuntimeError):
                client.analyze('a', b'img', file, {'image': 'same'})
            with self.assertRaises(ValueError):
                client.analyze('a', b'new', file, {'image': 'changed'})
        self.assertEqual(calls, [])

    def test_error_body_does_not_leak_in_exception(self):
        response = httpx.Response(401, json={'error': {'code': 'Unauthorized', 'message': 'private-key'}})
        with self.assertRaisesRegex(RuntimeError, '^Content Understanding HTTP 401: Unauthorized$'):
            ContentUnderstanding._check(response)

    def test_concurrent_submission_cannot_replace_existing_intent(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'operation.json'
            record_submission(file, {'image': 'first'})
            previous = file.read_bytes()
            with self.assertRaises(FileExistsError):
                record_submission(file, {'image': 'second'})
            self.assertEqual(file.read_bytes(), previous)


class SelectionTests(unittest.TestCase):
    def test_reject_test_and_changed_images(self):
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'image.jpg'
            file.write_bytes(b'test')
            item = {'doc_id': 'DUM', 'image_path': str(file), 'image_sha256': hashlib.sha256(b'test').hexdigest(),
                    'pilot': True, 'usage': 'dev'}
            self.assertEqual(select({'documents': [item]}, [], 5), [item])
            for change in [{'usage': 'test'}, {'image_sha256': 'changed'}]:
                with self.assertRaises(ValueError):
                    select({'documents': [{**item, **change}]}, [], 5)

    def test_explicit_limit_and_unknown_ids(self):
        for limit in (0, 6):
            with self.assertRaises(ValueError):
                select({'documents': []}, [], limit)
        with self.assertRaises(ValueError):
            select({'documents': []}, ['not-selected'], 5)


class GroundingTests(unittest.TestCase):
    def setUp(self):
        self.content = {'markdown': '😀예약일: 2026-12-01', 'pages': [
            {'pageNumber': 1, 'width': 100, 'height': 200}]}
        self.node = {'type': 'string', 'valueString': '2026-12-01', 'confidence': 0.9,
                     'spans': [{'offset': 6, 'length': 10}],
                     'source': 'D(1,10,20,50,20,50,40,10,40)'}

    def test_codepoint_source_and_normalized_box(self):
        grounding = Grounding(self.content)
        field = grounding.field(self.node)
        self.assertEqual(field['raw_text'], '2026-12-01')
        self.assertEqual(grounding.evidence['E1'].bbox, [0.1, 0.1, 0.5, 0.2])
        self.assertIsNone(grounding.evidence['E1'].confidence)
        self.assertEqual(grounding.metadata[0]['cu_confidence'], 0.9)

    def test_never_fabricate_evidence_from_model_value(self):
        grounding = Grounding(self.content)
        for change in [{'spans': []}, {'spans': [{'offset': -1, 'length': 2}]},
                       {'source': 'D(2,10,20,50,20,50,40,10,40)'}, {'source': ''}]:
            result = grounding.field({**self.node, **change})
            self.assertEqual(result['evidence_ids'], [])
            self.assertEqual(result['status'], 'needs_review')
            self.assertIsNone(result['raw_text'])

    def test_missing_value_not_inferred_from_status_or_confidence(self):
        field = Grounding(self.content).field({'type': 'string', 'confidence': 0.99})
        self.assertIsNone(field['value'])
        self.assertEqual(field['status'], 'absent')

    def test_split_date_keeps_actual_separators_without_joining_other_columns(self):
        text = '2026년 05월 12일'
        spans = [{'offset': 0, 'length': 4}, {'offset': 6, 'length': 2}, {'offset': 10, 'length': 2}]
        self.assertEqual(source_excerpt(text, spans), '2026년 05월 12')
        self.assertEqual(source_excerpt('금식 금지 8시간', [{'offset': 0, 'length': 2}, {'offset': 6, 'length': 3}]), '금식\n8시간')

    def test_instruction_source_keeps_omitted_negation_in_same_paragraph(self):
        content = {**self.content, 'markdown': '금식 금지 8시간', 'paragraphs': [{
            'span': {'offset': 0, 'length': 9}, 'source': self.node['source']}]}
        node = {**self.node, 'valueString': '금식 8시간',
                'spans': [{'offset': 0, 'length': 2}, {'offset': 6, 'length': 3}]}
        grounding = Grounding(content)
        ids = grounding.refs(node, include_paragraph=True)
        self.assertEqual(grounding.text(ids), '금식 금지 8시간')

    def test_unsupported_page_or_encoding_is_rejected(self):
        with self.assertRaises(ValueError):
            Grounding({**self.content, 'pages': self.content['pages'] * 2})
        with self.assertRaises(ValueError):
            adapt({'result': {'stringEncoding': 'utf16', 'contents': []}}, 'DUM')

    def test_schema_uses_native_values_not_application_field_wrappers(self):
        schema = analyzer_definition('gpt-5', 'text-embedding-3-large')['fieldSchema']['fields']
        self.assertEqual(schema['hospital_name']['type'], 'string')
        self.assertEqual(schema['events']['items']['properties']['appointment_date']['type'], 'string')

    def test_date_format_conversion_requires_same_explicit_source_date(self):
        node = {**self.node, 'valueString': '2026년 12월 01일'}
        content = {**self.content, 'fields': {'events': {'type': 'array', 'valueArray': [
            {'type': 'object', 'valueObject': {'appointment_date': node}}]}}}
        response = {'result': {'stringEncoding': 'codePoint', 'contents': [content]}}
        result, _ = adapt(response, 'DUM')
        self.assertEqual(result.output['events'][0]['fields']['date']['value'], '2026-12-01')
        node['valueString'] = '12월 1일'
        result, _ = adapt(response, 'DUM')
        self.assertEqual(result.output['events'][0]['fields']['date']['value'], '12월 1일')

    def test_cost_includes_pages_context_and_model_output(self):
        cost = cu_cost({'documentPagesStandard': 1, 'contextualizationTokens': 1000,
                        'tokens': {'gpt-5-input': 1000, 'gpt-5-cached-input': 500, 'gpt-5-output': 100}})
        self.assertAlmostEqual(cost['usd_conservative'], 0.008875)
        self.assertLess(cost['usd_low'], cost['usd_conservative'])


class ContractTests(unittest.TestCase):
    def response(self, fields):
        def native(item):
            if isinstance(item, dict):
                return {'type': 'object', 'valueObject': {k: native(v) for k, v in item.items()}}
            if isinstance(item, list):
                return {'type': 'array', 'valueArray': [native(v) for v in item]}
            node = {'type': 'string', 'valueString': item}
            if item in ('8시간', '금식', '(상의/하의)', '검사 전날부터'):
                node.update(spans=[{'offset': self.markdown.index(item), 'length': len(item)}],
                            source='D(1,10,20,50,20,50,40,10,40)', confidence=0.95)
            return node
        self.markdown = '금식 8시간 (상의/하의) 검사 전날부터'
        return {'result': {'stringEncoding': 'codePoint', 'contents': [{
            'markdown': self.markdown, 'pages': [{'pageNumber': 1, 'width': 100, 'height': 100}],
            'fields': {k: native(v) for k, v in fields.items()}}]}}

    def test_composed_instruction_keeps_separate_literal_sources(self):
        response = self.response({'instructions': [{
            'text': '8시간 금식', 'body_text': '8시간', 'context_text': '금식',
            'condition': '검사 전날부터', 'applies_to': [], 'issue': 'none', 'scope': 'standalone'}]})
        result, metadata = adapt(response, 'DUM')
        item = result.output['instructions'][0]
        self.assertEqual(item['text'], '금식\n검사 전날부터\n8시간')
        for key, literal in [('body_evidence_ids', '8시간'), ('context_evidence_ids', '금식'),
                             ('condition_evidence_ids', '검사 전날부터')]:
            self.assertEqual(result.evidence[item[key][0]].text, literal)
        self.assertNotIn('8시간 금식', [e.text for e in result.evidence.values()])
        self.assertIsNone(item['applies_to'])
        self.assertEqual(metadata[-1]['scope'], 'standalone')

    def test_generated_action_without_body_source_stays_unconfirmed(self):
        result, _ = adapt(self.response({'instructions': [{
            'text': '8시간 금식', 'body_text': '추측한 문장', 'context_text': '금식', 'issue': 'none'}]}), 'DUM')
        self.assertEqual(result.output['instructions'][0]['review_reason'], 'insufficient_evidence')

    def test_blank_time_is_not_an_appointment_time_but_ambiguous_time_is_retained(self):
        result, _ = adapt(self.response({'events': [{'event_id': 'a1', 'times': [
            {'start_time': None, 'raw_text': None},
            {'start_time': None, 'raw_text': '3시', 'issue': 'ambiguous'}]}]}), 'DUM')
        times = result.output['events'][0]['times']
        self.assertEqual(len(times), 1)
        self.assertIsNone(times[0]['start'])
        self.assertEqual(times[0]['review_reason'], 'ambiguous')

    def test_event_conflict_cannot_be_silently_accepted(self):
        result, _ = adapt(self.response({'events': [{'event_id': 'a1', 'visit_location': '장소',
            'uncertainties': [{'field': 'location', 'reason': 'conflict'}]}]}), 'DUM')
        self.assertEqual(result.output['events'][0]['fields']['location']['review_reason'], 'conflict')

    def test_selection_ref_uses_target_and_original_alternatives(self):
        result, _ = adapt(self.response({'selections': [{'id': 's1', 'role': 'choice', 'state': 'selected',
            'target_text': '상의', 'source_text': '(상의/하의)'}], 'instructions': [{
            'text': '상의를 갈아입으세요', 'body_text': '(상의/하의)', 'selection_ids': ['s1']}]}), 'DUM')
        selection = result.output['selections'][0]
        self.assertEqual(selection['target_text'], '상의')
        self.assertEqual(result.evidence[selection['evidence_ids'][0]].text, '(상의/하의)')
        self.assertEqual(result.output['instructions'][0]['selection_ids'], ['s1'])

    def test_unknown_links_do_not_connect_to_an_arbitrary_event(self):
        result, _ = adapt(self.response({'events': [{'event_id': 'a1'}], 'instructions': [{
            'text': '8시간 금식', 'body_text': '8시간', 'applies_to': ['a9'], 'issue': 'none'}]}), 'DUM')
        item = result.output['instructions'][0]
        self.assertIsNone(item['applies_to'])
        self.assertEqual(item['review_reason'], 'unclear_event_link')
        for fields in ({'events': [{'event_id': 'a1', 'exam_name': 'CT'}, {'event_id': 'a1', 'exam_name': 'MRI'}]},
                       {'instructions': [{'selection_ids': ['missing']}]}):
            with self.assertRaises(ValueError):
                adapt(self.response(fields), 'DUM')

    def test_title_only_record_is_excluded_without_losing_date_only_exam(self):
        result, metadata = adapt(self.response({'events': [
            {'event_id': 'a1', 'basis_text': '검사 일정'},
            {'event_id': 'a2', 'exam_name': '혈액 검사', 'appointment_date': '2026-12-01'}]}), 'DUM')
        self.assertEqual([e['event_id'] for e in result.output['events']], ['a2'])
        self.assertTrue(any(m.get('excluded_empty_event') == 'a1' for m in metadata))

    def test_native_date_and_zero_values_are_not_lost(self):
        self.assertEqual(value({'type': 'date', 'valueDate': '2026-12-01'}), '2026-12-01')
        self.assertEqual(value({'type': 'number', 'valueNumber': 0}), 0)


class ClockContextTests(unittest.TestCase):
    def context(self, text, header='검사 예정일'):
        node = {'spans': [{'offset': 0, 'length': 10}]}
        cell = {'content': text, 'span': {'offset': 0, 'length': len(text)},
                'source': 'D(1,1,1,9,1,9,3,1,3)', 'kind': 'content', 'rowIndex': 1, 'columnIndex': 0}
        content = {'markdown': text, 'tables': [{'cells': [
            {'kind': 'columnHeader', 'rowIndex': 0, 'columnIndex': 0, 'content': header}, cell]}]}
        return content, node

    def test_clear_clock_from_same_date_cell_can_be_recovered(self):
        content, node = self.context('2026-12-01 (화) 오후 3:45')
        clock, source = appointment_clock(content, node, '2026-12-01')
        self.assertEqual(clock, '15:45')
        self.assertEqual(source['valueString'], content['markdown'])

    def test_operating_hours_estimates_ranges_and_ambiguous_clocks_are_not_recovered(self):
        cases = [('2026-12-01 13:00', '운영시간'), ('2026-12-01 예상 13:00', '예약일시'),
                 ('2026-12-01 13:00경', '예약일시'), ('2026-12-01 13:00~14:00', '예약일시'),
                 ('2026-12-01 3시 40분', '예약일시'), ('2026-12-01 오후', '예약일시')]
        for text, header in cases:
            with self.subTest(text=text, header=header):
                content, node = self.context(text, header)
                self.assertIsNone(appointment_clock(content, node, '2026-12-01'))

    def test_another_date_and_adjacent_cell_cannot_supply_clock(self):
        content, node = self.context('2026-12-01 13:10')
        self.assertIsNone(appointment_clock(content, node, '2026-12-02'))
        content['tables'][0]['cells'][1]['span'] = {'offset': 12, 'length': 5}
        self.assertIsNone(appointment_clock(content, node, '2026-12-01'))


if __name__ == '__main__':
    unittest.main()
