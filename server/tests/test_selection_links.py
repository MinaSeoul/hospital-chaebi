from dataclasses import replace
import unittest

from server.services.evidence_text import selection_links, selection_supported
from server.services.plan_builder import build_plan
from server.services.vision import EvidenceItem, VisionResult, render_evidence
from server.tests.test_plans import candidate, field, model_output


def item(key, text, box, *, kind='line', frame='doc:p01', **kwargs):
    segment = 'mark' if kind == 'selection_mark' else 'line'
    return EvidenceItem(key, f'{frame}:{segment}:{key}', kind, 1, text, box, **kwargs)


def choices():
    return {
        'E1': item('E1', '일반식', [.2, .3, .28, .33]),
        'E2': item('E2', '치료식', [.4, .3, .48, .33]),
        'E3': item('E3', '', [.16, .3, .19, .33], kind='selection_mark',
                   state='selected', selection_confidence=.98),
        'E4': item('E4', '', [.36, .3, .39, .33], kind='selection_mark',
                   state='unselected', selection_confidence=.98),
    }


def plan(data, output):
    return build_plan(plan_id='selection-test', results=[VisionResult('doc', output, data)],
                      page_counts=[1], file_ids=[['doc_p01']]).model_dump(mode='json')


class SelectionLinkTests(unittest.TestCase):
    def test_choices_on_same_row_link_independently(self):
        links = selection_links(choices())
        self.assertEqual(links['E3'], ('E1',))
        self.assertEqual(links['E4'], ('E2',))

    def test_selected_mark_and_own_label_are_supported(self):
        self.assertTrue(selection_supported(choices(), ['E1', 'E3'], .8))

    def test_neighboring_choice_cannot_borrow_selected_mark(self):
        self.assertFalse(selection_supported(choices(), ['E2', 'E3'], .8))

    def test_other_row_cannot_borrow_selected_mark(self):
        data = choices()
        data['E1'] = replace(data['E1'], bbox=[.2, .5, .28, .53])
        self.assertFalse(selection_supported(data, ['E1', 'E3'], .8))

    def test_repeated_label_elsewhere_does_not_prove_selected_value(self):
        data = choices()
        data['E5'] = item('E5', '일반식', [.2, .7, .28, .73])
        self.assertFalse(selection_supported(data, ['E5', 'E3'], .8))

    def test_selection_state_and_actual_confidence_remain_required(self):
        for state, score in [('unselected', .99), ('unknown', .99), ('selected', .79),
                             ('selected', None), ('selected', 1.1), ('selected', float('nan'))]:
            data = choices()
            data['E3'] = replace(data['E3'], state=state, selection_confidence=score)
            self.assertFalse(selection_supported(data, ['E1', 'E3'], .8))

    def test_page_and_source_image_must_match(self):
        for changes in [{'page': 2}, {'source_id': 'other:p01:line:E1'}]:
            data = choices()
            data['E1'] = replace(data['E1'], **changes)
            self.assertFalse(selection_supported(data, ['E1', 'E3'], .8))

    def test_missing_invalid_or_reversed_box_stays_unresolved(self):
        for box in [None, [.3, .3, .2, .33], [-.1, .3, .2, .33], [0, 0, float('nan'), 1]]:
            data = choices()
            data['E1'] = replace(data['E1'], bbox=box)
            self.assertFalse(selection_supported(data, ['E1', 'E3'], .8))

    def test_circle_around_printed_value_is_not_a_checkbox_link(self):
        data = choices()
        data['E3'] = replace(data['E3'], bbox=[.19, .29, .3, .34])
        self.assertEqual(selection_links(data)['E3'], ())

    def test_equally_close_different_labels_are_not_guessed(self):
        data = choices()
        data['E2'] = replace(data['E2'], bbox=[.2, .3, .28, .33])
        self.assertEqual(selection_links(data)['E3'], ())

    def test_merged_line_containing_two_choices_stays_unresolved(self):
        data = choices()
        del data['E2']
        data['E1'] = replace(data['E1'], text='일반식 치료식', bbox=[.2, .3, .48, .33])
        self.assertFalse(selection_supported(data, ['E1', 'E3'], .8))

    def test_table_duplicate_is_supported_but_combined_cell_is_not(self):
        data = choices()
        data['E5'] = item('E5', ':selected: 일반식', [.15, .29, .29, .34], kind='table_cell')
        data['E6'] = item('E6', ':selected: 일반식 :unselected: 치료식', [.15, .29, .49, .34], kind='table_cell')
        self.assertEqual(selection_links(data)['E3'], ('E1', 'E5'))
        self.assertTrue(selection_supported(data, ['E5', 'E3'], .8))
        self.assertFalse(selection_supported(data, ['E6', 'E3'], .8))

    def test_two_independent_checked_options_are_not_a_conflict(self):
        data = choices()
        data['E4'] = replace(data['E4'], state='selected')
        self.assertTrue(selection_supported(data, list(data), .8))

    def test_prompt_names_adjacent_evidence_without_changing_ids(self):
        data = choices()
        rendered = render_evidence(data)
        self.assertIn('인접 글자: E1', rendered)
        self.assertIn('인접 글자: E2', rendered)
        self.assertEqual(list(data), ['E1', 'E2', 'E3', 'E4'])

    def test_candidate_cannot_use_another_candidates_mark(self):
        data = choices()
        out = model_output(events=[], instructions=[], contacts=[])
        out['events'] = [{'event_id': 'a1', 'kind': 'exam', 'times': [], 'fields': {
            'location': field('치료식', '치료식', ['E1', 'E2', 'E3'], candidates=[
                candidate('치료식', '치료식', 'checkbox', ['E2']),
                candidate('치료식', '치료식', 'printed', ['E3'])])}}]
        self.assertTrue(plan(data, out)['events'][0]['fields']['location']['needs_review'])

    def test_wrong_option_is_reviewable_even_when_text_exists(self):
        data = choices()
        for target in ['E1', 'E2']:
            label = data[target].text
            out = model_output(events=[], instructions=[], contacts=[])
            out['events'] = [{'event_id': 'a1', 'kind': 'exam', 'times': [], 'fields': {
                'location': field(label, label, [target, 'E3'], candidates=[
                    candidate(label, label, 'checkbox', [target, 'E3'])])}}]
            actual = plan(data, out)['events'][0]['fields']['location']
            self.assertEqual(actual['needs_review'], target == 'E2')
            self.assertEqual(actual['value'], label)

    def test_wrong_option_does_not_become_confirmed_care_instruction(self):
        data = choices()
        for target in ['E1', 'E2']:
            out = model_output(doc_type='care_guide', events=[], contacts=[], instructions=[{
                'category': 'care', 'text': data[target].text, 'condition': None, 'applies_to': None,
                'evidence_ids': [target, 'E3'], 'status': 'extracted', 'review_reason': None}])
            actual = plan(data, out)['instructions'][0]
            self.assertEqual(actual['needs_review'], target == 'E2')
            self.assertEqual(actual['text'], data[target].text)

    def test_field_cannot_skip_selection_check_by_omitting_candidates(self):
        data = choices()
        out = model_output(events=[{'event_id': 'a1', 'kind': 'exam', 'times': [], 'fields': {
            'location': field('치료식', '치료식', ['E2', 'E3'])}}], instructions=[], contacts=[])
        self.assertTrue(plan(data, out)['events'][0]['fields']['location']['needs_review'])

    def test_main_value_cannot_borrow_a_different_valid_candidates_selection(self):
        data = choices()
        out = model_output(events=[{'event_id': 'a1', 'kind': 'exam', 'times': [], 'fields': {
            'location': field('치료식', '치료식', ['E1', 'E2', 'E3'], candidates=[
                candidate('일반식', '일반식', 'checkbox', ['E1', 'E3'])])}}], instructions=[], contacts=[])
        self.assertTrue(plan(data, out)['events'][0]['fields']['location']['needs_review'])

    def test_plain_date_can_cite_checked_exam_as_context(self):
        data = choices()
        data['E5'] = item('E5', '예약일: 2026-12-11', [.2, .5, .5, .53])
        out = model_output(events=[{'event_id': 'a1', 'kind': 'exam', 'times': [], 'fields': {
            'date': field('2026-12-11', '2026-12-11', ['E1', 'E3', 'E5'])}}], instructions=[], contacts=[])
        self.assertFalse(plan(data, out)['events'][0]['fields']['date']['needs_review'])

    def test_wrong_selected_time_is_cleared_and_candidate_remains(self):
        data = choices()
        data['E1'] = replace(data['E1'], text='09:00')
        data['E2'] = replace(data['E2'], text='10:00')
        out = model_output(events=[{'event_id': 'a1', 'kind': 'exam', 'fields': {}, 'times': [{
            'kind': 'appointment', 'start': '10:00', 'end': None, 'raw_text': '10:00',
            'evidence_ids': ['E2', 'E3'], 'status': 'extracted', 'review_reason': None,
            'candidates': [candidate('10:00', '10:00', 'checkbox', ['E2', 'E3'])]}]}],
            instructions=[], contacts=[])
        actual = plan(data, out)['events'][0]['times'][0]
        self.assertIsNone(actual['start'])
        self.assertTrue(actual['needs_review'])
        self.assertEqual(actual['candidates'][0]['value'], '10:00')


if __name__ == '__main__':
    unittest.main()
