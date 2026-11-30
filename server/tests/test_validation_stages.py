import copy
import json
import unittest
from dataclasses import replace

from server.services.plan_builder import build_plan
from server.services.interpretation_validation import EvidenceContext, check_field
from server.services.validation_result import IssueKind, ValidationReport
from server.services.vision import VisionResult
from server.tests.test_plans import document, field, model_output, result
from server.tests.test_instruction_linking import appointment, guide
from server.tests.test_instruction_marks import fixture


def run(*pairs, diagnostics=None):
    return build_plan('stages', [result(doc, out) for doc, out in pairs],
                      [len(doc.pages) for doc, _ in pairs],
                      [[page.file_id for page in doc.pages] for doc, _ in pairs],
                      diagnostics=diagnostics).model_dump(mode='json', exclude_unset=True)


def instruction_report(report, document_id='guide'):
    return next(item for item in report.items
                if item['document_id'] == document_id and item['path'] == 'instructions.0')


class ValidationStagesTests(unittest.TestCase):
    def test_diagnostics_preserve_public_result_and_source_input(self):
        pairs = [appointment(), guide()]
        original = copy.deepcopy(pairs)
        expected = run(*pairs)
        report = ValidationReport()
        self.assertEqual(run(*pairs, diagnostics=report), expected)
        self.assertEqual(pairs, original)
        self.assertNotIn('issues', json.dumps(expected))
        serialized = json.dumps(report.items, ensure_ascii=False)
        self.assertNotIn(pairs[1][1]['instructions'][0]['text'], serialized)
        self.assertNotIn('image', serialized)

    def test_same_public_reason_can_have_different_causes(self):
        findings = []
        for reading in (False, True):
            doc, out = guide(reason=None)
            out.update(doc_type='care_guide')
            out['instructions'][0].update(category='care', status='extracted')
            if reading:
                doc.pages[0].needs_review = True
            else:
                out['instructions'][0]['text'] = '원문과 다른 안내'
            report = ValidationReport()
            plan = run((doc, out), diagnostics=report)
            findings.append({issue['kind'] for issue in instruction_report(report)['issues']})
            self.assertEqual(plan['instructions'][0]['review_reason'], 'insufficient_evidence')
        self.assertEqual(findings, [{IssueKind.INTERPRETATION}, {IssueKind.READING}])

    def test_instruction_keeps_reading_meaning_and_linking_issues_together(self):
        doc, out = guide()
        doc.pages[0].needs_review = True
        out['instructions'][0]['text'] = '검사 전 물을 마셔도 됩니다.'
        report = ValidationReport()
        plan = run((doc, out), diagnostics=report)
        entry = instruction_report(report)
        self.assertEqual({issue['kind'] for issue in entry['issues']}, set(IssueKind))
        self.assertEqual(plan['instructions'][0]['review_reason'], 'insufficient_evidence')
        self.assertTrue(all(not issue['resolved'] for issue in entry['issues']))

    def test_link_resolution_is_recorded_without_erasing_its_cause(self):
        report = ValidationReport()
        plan = run(appointment(), guide(), diagnostics=report)
        entry = instruction_report(report)
        self.assertFalse(plan['instructions'][0]['needs_review'])
        self.assertFalse(entry['needs_review'])
        self.assertEqual({issue['kind'] for issue in entry['issues']}, {IssueKind.LINKING})
        self.assertTrue(all(issue['resolved'] for issue in entry['issues']))

    def test_reading_or_meaning_error_cannot_be_cleared_by_linking(self):
        for reading in (False, True):
            doc, out = guide()
            if reading:
                doc.pages[0].ocr_input['quality']['low_confidence_words'] = [
                    dict(text='금식', confidence=.3, evidence_ids=[doc.pages[0].ocr_input['evidence'][2]['id']])]
            else:
                out['instructions'][0]['text'] = '추가된 지침'
            report = ValidationReport()
            plan = run(appointment(), (doc, out), diagnostics=report)
            self.assertEqual(plan['instructions'][0]['applies_to'], ['a1'])
            self.assertTrue(plan['instructions'][0]['needs_review'])
            self.assertTrue(all(issue['resolved'] == (issue['kind'] == IssueKind.LINKING)
                                for issue in instruction_report(report)['issues']))

    def test_meaning_failure_does_not_hide_low_word_score_in_diagnostics(self):
        doc = document(weak={4: '본관'})
        out = model_output()
        out['events'][0]['fields']['location']['value'] = '다른 건물'
        report = ValidationReport()
        plan = run((doc, out), diagnostics=report)
        entry = next(item for item in report.items if item['path'] == 'events.0.fields.location')
        self.assertEqual({issue['kind'] for issue in entry['issues']}, {IssueKind.READING, IssueKind.INTERPRETATION})
        self.assertEqual(plan['events'][0]['fields']['location']['review_reason'], 'insufficient_evidence')
        self.assertIsNone(plan['events'][0]['fields']['location']['confidence'])

    def test_selection_state_and_readability_are_separate(self):
        for state, score, expected in [
            ('unselected', .99, {IssueKind.INTERPRETATION}),
            ('unknown', .3, {IssueKind.READING}),
            ('unselected', .3, {IssueKind.READING, IssueKind.INTERPRETATION}),
        ]:
            evidence, _, out = fixture()
            evidence['M'] = replace(evidence['M'], state=state, selection_confidence=score, input_needs_review=False)
            report = ValidationReport()
            build_plan('selection', [VisionResult('doc', out, evidence)], [1], [['page']], diagnostics=report)
            entry = instruction_report(report, 'doc')
            self.assertEqual({issue['kind'] for issue in entry['issues']}, expected)

    def test_different_documents_keep_separate_paths(self):
        first = guide()
        second = guide('CT')
        second[0].document_id = 'second'
        report = ValidationReport()
        run(first, second, diagnostics=report)
        instructions = [item for item in report.items if item['path'] == 'instructions.0']
        self.assertEqual({item['document_id'] for item in instructions}, {'guide', 'second'})

    def test_multiple_reading_failures_keep_existing_public_precedence(self):
        evidence, _, _ = fixture()
        evidence['E1'] = replace(evidence['E1'], kind='custom_field', field_name='location',
                                  field_value='본관', confidence=.4, text='본관', input_needs_review=True)
        report = ValidationReport()
        _, metadata = check_field(EvidenceContext(evidence, document_id='doc', diagnostics=report),
                                  field('본관', '본관', ['E1']), 'location', path='location')
        self.assertEqual(metadata['confidence'], .4)
        self.assertEqual(metadata['review_reason'], 'insufficient_evidence')
        self.assertEqual({issue['code'] for issue in report.items[0]['issues']},
                         {'source_incomplete', 'custom_low_confidence'})

    def test_unknown_event_mapping_cannot_hide_reading_failure(self):
        doc, out = appointment()
        source = doc.pages[0].ocr_input['evidence'][-1]
        source = {**source, 'id': source['id'] + '-instruction', 'text': 'MRI 검사 전 금식하세요.'}
        doc.pages[0].ocr_input['evidence'].append(source)
        doc.pages[0].ocr_input['quality']['low_confidence_words'] = [
            dict(text='금식', confidence=.3, evidence_ids=[source['id']])]
        out['instructions'] = [dict(category='fasting', text=source['text'], applies_to=['missing'],
                                    condition=None, evidence_ids=['E5'], status='extracted', review_reason=None)]
        report = ValidationReport()
        plan = run((doc, out), diagnostics=report)
        self.assertTrue(plan['instructions'][0]['needs_review'])
        self.assertEqual(plan['instructions'][0]['applies_to'], ['a1'])
        self.assertEqual(plan['instructions'][0]['review_details'],
                         {'content': 'low_confidence', 'linking': None})

    def test_report_does_not_copy_unknown_model_evidence_ids(self):
        doc, out = guide(reason='illegible')
        out['instructions'][0]['evidence_ids'].append('unknown-id-with-source-text')
        report = ValidationReport()
        run((doc, out), diagnostics=report)
        self.assertNotIn('unknown-id-with-source-text', json.dumps(report.items))


if __name__ == '__main__':
    unittest.main()
