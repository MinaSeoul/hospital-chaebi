from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.plan_builder import build_plan
from server.services.reading_resolution import resolve_readings
from server.services.vision import VisionResult
from server.services.visual_reading import apply_transcripts
from server.tests.test_evidence_text import item
from server.tests.test_plans import field, model_output


def fixture(before, after, *, target='instruction', condition=None):
    source = item('E1', before, [.1, .2, .9, .25], low_confidence_words=[before])
    evidence = {'E1': source}
    if target == 'instruction':
        raw = dict(category='caution', text=after, condition=condition, applies_to=None,
                   evidence_ids=['E1'], status='needs_review', review_reason='insufficient_evidence',
                   body_evidence_ids=['E1'], condition_evidence_ids=['E1'] if condition else [],
                   context_evidence_ids=[], selection_evidence_ids=[])
        output = model_output(doc_type='care_guide', events=[], instructions=[raw], contacts=[])
    else:
        raw = field(after, before, ['E1'], status='needs_review', reason='insufficient_evidence')
        output = model_output(events=[dict(event_id='a1', kind='exam', fields={target: raw}, times=[])],
                              instructions=[], contacts=[])
    apply_transcripts(evidence, [source], {'lines': [dict(id='E1', text=after, status='clear')]})
    return VisionResult('doc', output, evidence, image_pages=[1]), raw


class ReadingResolutionTests(unittest.TestCase):
    def test_numbered_instruction_rebases_body_anchor_without_dropping_order_or_condition(self):
        before = '2. 금속 삽입몰이 있으면 미리 알려 주세요.'
        after = '2. 금속 삽입물이 있으면 미리 알려 주세요.'
        result, raw = fixture(before, after, condition='금속 삽입물이 있으면')
        raw['selection_ids'] = ['S1']
        result.output['selections'] = [dict(id='S1', role='list_marker', state='not_applicable',
            target_text=after[3:], evidence_ids=['E1'], group_id=None, cardinality='none')]
        resolved = resolve_readings(result)
        self.assertEqual(resolved.evidence['E1'].text, after)
        self.assertEqual(resolved.output['selections'][0]['target_text'], after[3:])
        self.assertEqual(resolved.output['instructions'][0]['condition'], raw['condition'])
        self.assertFalse(build_plan('plan', [result], [1], [['page']]).instructions[0].needs_review)
        for text in ['3. 금속 삽입물이 있으면 미리 알려 주세요.', '2. 미리 알려 주세요.']:
            changed = deepcopy(result)
            changed.evidence['E1'].reading_observation['transcript'] = text
            self.assertIs(resolve_readings(changed), changed)

    def test_two_image_readings_can_replace_an_ocr_typo_at_the_same_location(self):
        result, _ = fixture('032 활영실', '032 촬영실', target='location')
        original = deepcopy(result)
        resolved = resolve_readings(result)
        self.assertEqual(resolved.evidence['E1'].text, '032 촬영실')
        self.assertEqual(resolved.output['events'][0]['fields']['location']['raw_text'], '032 촬영실')
        self.assertEqual(result, original)
        plan = build_plan('plan', [result], [1], [['page']])
        self.assertFalse(plan.events[0].fields.location.needs_review)
        self.assertEqual(list(plan.evidence[0].bbox), [.1, .2, .9, .25])

    def test_instruction_consensus_preserves_condition_and_publishes_image_transcript(self):
        result, _ = fixture('당뇨 환자는 예약중을 가져오세요.', '당뇨 환자는 예약증을 가져오세요.', condition='당뇨 환자는')
        plan = build_plan('plan', [result], [1], [['page']])
        self.assertFalse(plan.instructions[0].needs_review)
        self.assertEqual(plan.instructions[0].condition, '당뇨 환자는')
        self.assertEqual(plan.evidence[0].text, '당뇨 환자는 예약증을 가져오세요.')
        self.assertEqual(result.evidence['E1'].text, '당뇨 환자는 예약중을 가져오세요.')

    def test_a_number_requires_extraction_and_clear_independent_reading_to_agree(self):
        result, raw = fixture('3시간 금식하세요.', '8시간 금식하세요.')
        self.assertFalse(build_plan('plan', [result], [1], [['page']]).instructions[0].needs_review)
        raw['text'] = '3시간 금식하세요.'
        self.assertIs(resolve_readings(result), result)
        self.assertTrue(build_plan('plan', [result], [1], [['page']]).instructions[0].needs_review)

    def test_missing_negation_condition_or_unit_is_not_repaired(self):
        for source, reading, extraction in [
            ('약을 복용하세요.', '약을 복용하지 마세요.', '약을 복용하세요.'),
            ('금식하세요.', '당뇨 환자만 금식하세요.', '금식하세요.'),
            ('물 500mL', '물 500mL', '물 500'),
        ]:
            result, raw = fixture(source, reading)
            raw['text'] = extraction
            self.assertIs(resolve_readings(result), result)

    def test_no_image_uncertain_or_stale_observation_cannot_resolve_conflict(self):
        for mode in ['no_image', 'uncertain', 'stale', 'handwritten', 'partial', 'invalid_box']:
            result, _ = fixture('예약중을 가져오세요.', '예약증을 가져오세요.')
            if mode == 'no_image': result.image_pages = []
            if mode == 'uncertain': result.evidence['E1'].reading_observation['status'] = 'uncertain'
            if mode == 'stale': result.evidence['E1'].source_id = 'other'
            if mode == 'handwritten': result.evidence['E1'].handwritten = True
            if mode == 'partial': result.evidence['E1'].input_needs_review = True
            if mode == 'invalid_box':
                result.evidence['E1'].bbox = [0, 0, 9, 9]
                result.evidence['E1'].reading_observation['bbox'] = [0, 0, 9, 9]
            self.assertIs(resolve_readings(result), result, mode)

    def test_alternative_values_and_actual_model_ambiguity_are_retained(self):
        for change in [dict(review_reason='ambiguous'), dict(review_reason='illegible'),
                       dict(candidates=[dict(value='3층', raw_text='3층', mark='handwritten')])]:
            result, raw = fixture('2등', '2동', target='location')
            raw.update(change)
            self.assertIs(resolve_readings(result), result)

    def test_explicit_model_conflict_is_not_an_independent_endorsement(self):
        for target in ['instruction', 'location']:
            result, raw = fixture('3시간 금식하세요.', '8시간 금식하세요.') if target == 'instruction' else fixture(
                '본관 2등', '본관 2층', target='location')
            raw.update(status='needs_review', review_reason='conflict', candidates=[])
            self.assertIs(resolve_readings(result), result, target)
            plan = build_plan('model-conflict', [result], [1], [['page']])
            checked = plan.instructions[0] if target == 'instruction' else plan.events[0].fields.location
            self.assertTrue(checked.needs_review, target)

    def test_conflicting_primary_claims_and_other_pages_are_not_overwritten(self):
        result, raw = fixture('예약중을 가져오세요.', '예약증을 가져오세요.')
        result.output['instructions'].append({**raw, 'text': '예약중을 가져오세요.'})
        self.assertIs(resolve_readings(result), result)
        result.output['instructions'].pop()
        result.evidence['E2'] = replace(result.evidence['E1'], short_id='E2', page=2)
        resolved = resolve_readings(result)
        self.assertEqual(resolved.evidence['E2'].text, '예약중을 가져오세요.')

    def test_full_duplicate_cell_is_updated_but_partial_cell_context_is_not(self):
        result, _ = fixture('예약중을 가져오세요.', '예약증을 가져오세요.')
        source = result.evidence['E1']
        result.evidence['C1'] = replace(source, short_id='C1', kind='table_cell', bbox=[.09,.19,.91,.26])
        resolved = resolve_readings(result)
        self.assertEqual(resolved.evidence['C1'].text, '예약증을 가져오세요.')
        del result.evidence['C1']
        result.evidence['C2'] = replace(source, short_id='C2', kind='table_cell', text=source.text+' 단, 소아 제외', bbox=[.09,.19,.91,.3])
        resolved = resolve_readings(result)
        self.assertEqual(resolved.evidence['C2'].text, source.text+' 단, 소아 제외')
        self.assertIs(resolved, result)
        self.assertTrue(build_plan('partial-cell', [result], [1], [['page']]).instructions[0].needs_review)

    def test_rebased_choice_preserves_unselected_unclear_and_missing_reference_warnings(self):
        for state in ['selected', 'unselected', 'unclear']:
            result, raw = fixture('검사약 3정', '검사약 8정')
            raw['selection_ids'] = []
            result.output['selections'] = [dict(id='S1', role='choice', state=state,
                target_text='검사약 3정', evidence_ids=['E1'], group_id='g1', cardinality='single')]
            resolved = resolve_readings(result)
            self.assertEqual(resolved.output['selections'][0]['target_text'], '검사약 8정')
            self.assertEqual(resolved.output['selections'][0]['state'], state)
            self.assertTrue(build_plan('choice', [result], [1], [['page']]).instructions[0].needs_review, state)
            raw['selection_ids'] = ['S1']
            self.assertEqual(build_plan('choice', [result], [1], [['page']]).instructions[0].needs_review,
                             state != 'selected', state)
        for changes in [dict(selection_ids=['missing']), dict(selection_evidence_ids=['E1'])]:
            result, raw = fixture('검사약 3정', '검사약 8정')
            raw.update(changes)
            self.assertIs(resolve_readings(result), result, changes)

    def test_legacy_selection_marks_and_inline_choice_glyphs_are_preserved(self):
        result, _ = fixture('검사약 3정', '검사약 8정')
        result.evidence['M'] = item('M', '', [.06,.2,.09,.25], kind='selection_mark',
                                    state='unselected', selection_confidence=.99)
        self.assertIs(resolve_readings(result), result)
        for prefix in [':unselected: ', '☐ ', '☑ ']:
            result, _ = fixture(prefix + '검사약 3정', '검사약 8정')
            self.assertIs(resolve_readings(result), result, prefix)

    def test_0103_unrelated_valid_emphasis_does_not_block_a_location_line(self):
        result, raw = fixture('1총 2구역 채혈실', '1층 2구역 채혈실')
        result.evidence['E2'] = item('E2', '혈액검사 접수', [.1,.27,.5,.32])
        raw.update(status='extracted', review_reason=None, text=raw['text']+'\n혈액검사 접수',
                   body_evidence_ids=['E1','E2'], evidence_ids=['E1','E2'],
                   selection_ids=['S4'], selection_evidence_ids=['E2'])
        result.output['selections'] = [dict(id='S4', role='emphasis', state='not_applicable',
            target_text='혈액검사 접수', evidence_ids=['E2'], group_id=None, cardinality='none')]
        original = deepcopy(result)
        resolved = resolve_readings(result)
        self.assertEqual(resolved.evidence['E1'].text, '1층 2구역 채혈실')
        self.assertEqual(resolved.output['selections'], original.output['selections'])
        self.assertEqual(resolved.evidence['E2'], original.evidence['E2'])
        self.assertEqual(result, original)
        self.assertFalse(build_plan('0103', [result], [1], [['page']]).instructions[0].needs_review)
        for mode in ['missing', 'invalid', 'duplicate', 'partial_target', 'invalid_mark']:
            changed = deepcopy(result)
            if mode == 'missing': changed.output['instructions'][0]['selection_ids'] = ['absent']
            if mode == 'invalid': changed.output['selections'][0]['target_text'] = '다른 위치'
            if mode == 'duplicate': changed.output['instructions'][0]['selection_ids'] = ['S4','S4']
            if mode == 'partial_target':
                changed.output['selections'][0].update(target_text='2구역 채혈실', evidence_ids=['E1'])
            if mode == 'invalid_mark': changed.output['instructions'][0]['selection_evidence_ids'] = ['missing']
            self.assertIs(resolve_readings(changed), changed, mode)

    def test_one_selected_checkbox_candidate_rebases_only_its_quote_and_anchor(self):
        before, after = '2등 지하 1층 MRI 21 · 22', '2동 지하 1층 MRI 21 · 22'
        result, raw = fixture(before, after, target='location')
        result.evidence['M'] = item('M', '', [.06,.2,.09,.25], kind='selection_mark',
                                    state='selected', selection_confidence=.99)
        raw.update(selection_ids=['S1'], evidence_ids=['E1','M'],
                   candidates=[dict(value=after, raw_text=before, mark='checkbox', evidence_ids=['E1','M'])])
        result.output['selections'] = [dict(id='S1', role='choice', state='selected',
            target_text=before, evidence_ids=['E1','M'], group_id='g1', cardinality='single')]
        original = deepcopy(result)
        for target_text in [before, after]:
            result.output['selections'][0]['target_text'] = target_text
            resolved = resolve_readings(result)
            field = resolved.output['events'][0]['fields']['location']
            self.assertEqual(field['raw_text'], after)
            self.assertEqual(field['candidates'], [{**raw['candidates'][0], 'raw_text':after}])
            self.assertEqual(resolved.output['selections'], [{**result.output['selections'][0], 'target_text':after}])
            self.assertEqual(resolved.evidence['M'], original.evidence['M'])
            self.assertFalse(build_plan('selected', [result], [1], [['page']]).events[0].fields.location.needs_review)
        result.output['selections'][0]['target_text'] = before
        self.assertEqual(result, original)
        for mode in ['multiple', 'different_value', 'handwritten', 'partial_quote', 'wrong_unit',
                     'unselected', 'unclear', 'missing_selection', 'invalid_observation', 'model_conflict',
                     'group_conflict', 'group_conflict_bad_anchor']:
            changed = deepcopy(result)
            claim = changed.output['events'][0]['fields']['location']
            candidate = claim['candidates'][0]
            if mode == 'multiple': claim['candidates'].append(deepcopy(candidate))
            if mode == 'different_value': candidate['value'] = '3동'
            if mode == 'handwritten': candidate['mark'] = 'handwritten'
            if mode == 'partial_quote': candidate['raw_text'] = 'MRI 21'
            if mode == 'wrong_unit':
                changed.evidence['E2'] = item('E2', before, [.1,.5,.9,.55])
                claim['evidence_ids'].append('E2')
                candidate['evidence_ids'] = ['E2']
            if mode in ['unselected', 'unclear']: changed.output['selections'][0]['state'] = mode
            if mode == 'missing_selection': claim['selection_ids'] = []
            if mode == 'invalid_observation': changed.output['selections'][0]['cardinality'] = 'unknown'
            if mode == 'model_conflict': claim.update(status='needs_review', review_reason='conflict')
            if mode in ['group_conflict', 'group_conflict_bad_anchor']:
                changed.evidence['E2'] = item('E2', '다른 검사실', [.1,.5,.9,.55])
                changed.output['selections'].append(dict(id='S2', role='choice', state='selected',
                    target_text='다른 검사실', evidence_ids=['E2'], group_id='g1', cardinality='single'))
                if mode == 'group_conflict_bad_anchor': changed.output['selections'][-1]['target_text'] = '잘못 인용한 검사실'
            self.assertIs(resolve_readings(changed), changed, mode)
            self.assertTrue(build_plan('blocked', [changed], [1], [['page']]).events[0].fields.location.needs_review, mode)

    def test_0117_identical_leading_glyph_is_preserved_with_a_complete_observed_anchor(self):
        before, after = '2등 지하 1층 MRI 21 · 22', '2동 지하 1층 MRI 21 · 22'
        result, raw = fixture('■ '+before, '■ '+after, target='location')
        raw.update(value=after, raw_text=after, selection_ids=['S2'],
            candidates=[dict(value=after, raw_text=after, mark='checkbox', evidence_ids=['E1'])])
        result.output['selections'] = [dict(id='S2', role='choice', state='selected', target_text=after,
            evidence_ids=['E1'], group_id='g1', cardinality='single')]
        original = deepcopy(result)
        resolved = resolve_readings(result)
        self.assertEqual(resolved.evidence['E1'].text, '■ '+after)
        self.assertEqual(resolved.output['selections'], original.output['selections'])
        self.assertEqual(result, original)
        self.assertFalse(build_plan('0117', [result], [1], [['page']]).events[0].fields.location.needs_review)
        for mode in ['added', 'removed', 'changed', 'internal', 'missing_observation', 'partial_anchor', 'glyph_anchor']:
            changed = deepcopy(result)
            source = changed.evidence['E1']
            if mode == 'added': source.text = before
            if mode == 'removed': source.reading_observation['transcript'] = after
            if mode == 'changed': source.reading_observation['transcript'] = '☐ '+after
            if mode == 'internal': source.reading_observation['transcript'] = '■ '+after+' ■'
            if mode == 'missing_observation': changed.output['selections'] = []
            if mode == 'partial_anchor': changed.output['selections'][0]['target_text'] = 'MRI 21'
            if mode == 'glyph_anchor': changed.output['selections'][0]['target_text'] = '■ '+after
            source.reading_observation['text'] = source.text
            self.assertIs(resolve_readings(changed), changed, mode)

    def test_selection_rebase_rejects_partial_multiunit_or_unknown_observations(self):
        result, raw = fixture('인술린 펌프 등이 있으면 알려 주세요.', '인슐린 펌프 등이 있으면 알려 주세요.')
        raw['selection_ids'] = ['S1']
        result.output['selections'] = [dict(id='S1', role='list_marker', state='not_applicable',
            target_text=result.evidence['E1'].text, evidence_ids=['E1'], group_id=None, cardinality='none')]
        resolved = resolve_readings(result)
        self.assertEqual(resolved.output['selections'][0]['target_text'], raw['text'])
        self.assertFalse(build_plan('marker', [result], [1], [['page']]).instructions[0].needs_review)
        for mode in ['partial', 'unknown', 'duplicate', 'multiunit', 'foreign_page']:
            changed = deepcopy(result)
            selection = changed.output['selections'][0]
            if mode == 'partial': selection['target_text'] = '펌프'
            if mode == 'unknown': selection.update(role='unclear', state='unclear')
            if mode == 'duplicate': changed.output['selections'].append(deepcopy(selection))
            if mode in ['multiunit', 'foreign_page']:
                changed.evidence['E2'] = item('E2', '별도 안내', [.1,.5,.9,.55])
                if mode == 'foreign_page': changed.evidence['E2'].page = 2
                selection['evidence_ids'].append('E2')
            self.assertIs(resolve_readings(changed), changed, mode)

    def test_partial_table_line_cannot_corroborate_another_lines_model_warning(self):
        result, raw = fixture('예약중을 가져오세요.', '예약증을 가져오세요.')
        result.evidence['E2'] = item('E2', '물은 드셔도 됩니다.', [.1,.3,.9,.35])
        result.evidence['C'] = item('C', '물은 드셔도 됩니다. 단, 소아는 제외',
                                    [.09,.29,.91,.39], kind='table_cell')
        raw.update(review_reason='low_confidence', text=raw['text']+'\n물은 드셔도 됩니다.',
                   body_evidence_ids=['E1','E2'], evidence_ids=['E1','E2'])
        apply_transcripts(result.evidence, [result.evidence['E2']],
            {'lines':[dict(id='E2', text=result.evidence['E2'].text, status='clear')]})
        resolved = resolve_readings(result)
        self.assertEqual(resolved.evidence['E1'].text, '예약증을 가져오세요.')
        self.assertEqual(resolved.output['instructions'][0]['status'], 'needs_review')

    def test_an_equivalent_line_with_a_different_or_uncertain_rereading_vetoes_projection(self):
        for transcript, status in [('신관 2층', 'clear'), ('본관 2등', 'clear'), ('', 'uncertain')]:
            result, raw = fixture('본관 2등', '본관 2층', target='location')
            raw['value'] = '2층'
            source = result.evidence['E1']
            result.evidence['E2'] = replace(source, short_id='E2', source_id='doc:page:ocr:line:E2',
                                             reading_observation=None, reading_confirmation=None)
            result.evidence['C'] = replace(source, short_id='C', source_id='doc:page:ocr:table:C',
                kind='table_cell', bbox=[.09,.19,.91,.26], reading_observation=None, reading_confirmation=None)
            apply_transcripts(result.evidence, [result.evidence['E2']],
                              {'lines':[dict(id='E2', text=transcript, status=status)]})
            self.assertIs(resolve_readings(result), result, (transcript, status))
            self.assertTrue(build_plan('alias', [result], [1], [['page']]).events[0].fields.location.needs_review)

    def test_a_partial_repair_does_not_clear_the_other_lines_model_uncertainty(self):
        for reason in ['low_confidence', 'insufficient_evidence']:
            result, raw = fixture('예약중을 가져오세요.', '예약증을 가져오세요.')
            result.evidence['E2'] = item('E2', '검사약 3정을 복용하세요.', [.1,.27,.9,.32])
            raw.update(review_reason=reason, text=raw['text']+'\n'+result.evidence['E2'].text,
                       body_evidence_ids=['E1','E2'], evidence_ids=['E1','E2'])
            resolved = resolve_readings(result)
            self.assertEqual(resolved.evidence['E1'].text, '예약증을 가져오세요.')
            self.assertEqual(resolved.output['instructions'][0]['status'], 'needs_review')
            self.assertTrue(build_plan('partial', [result], [1], [['page']]).instructions[0].needs_review)
            apply_transcripts(result.evidence, [result.evidence['E2']],
                {'lines':[dict(id='E2', text=result.evidence['E2'].text, status='clear')]})
            resolved = resolve_readings(result)
            self.assertEqual(resolved.output['instructions'][0]['status'], 'extracted')
            self.assertFalse(build_plan('complete', [result], [1], [['page']]).instructions[0].needs_review)

    def test_0062_omitted_exam_citation_can_recover_while_context_only_instructions_do_not_veto(self):
        before = 'MRI&MRA (MR, Brain+Angiography with Enhance)'
        after = '뇌 ' + before
        result, exam = fixture(before, after, target='exam_name')
        exam.update(evidence_ids=[], selection_ids=[])
        result.output['events'][0].update(basis='reservation', basis_evidence_ids=['E1'])
        body = '※ 조영제를 맞고 촬영하는 MR검사는 검사 전 신장기능을 확인해야 합니다.'
        result.evidence['B'] = item('B', body, [.1,.3,.9,.35])
        instruction = dict(text=body, category='caution', applies_to=['a1'], condition='조영제를 맞고 촬영하는 MR검사는',
            body_evidence_ids=['B'], condition_evidence_ids=['B'], context_evidence_ids=['E1'],
            selection_evidence_ids=[], selection_ids=['S1'], evidence_ids=['E1','B'],
            status='extracted', review_reason=None)
        result.output['instructions'] = [instruction]
        result.output['selections'] = [dict(id='S1', role='list_marker', state='not_applicable',
            target_text=body, evidence_ids=['B'], group_id=None, cardinality='none')]
        original = deepcopy(result)
        resolved = resolve_readings(result)
        self.assertEqual(resolved.output['events'][0]['fields']['exam_name']['evidence_ids'], ['E1'])
        self.assertEqual(resolved.output['events'][0]['fields']['exam_name']['status'], 'extracted')
        self.assertEqual(resolved.output['instructions'][0], instruction)
        self.assertEqual(result, original)
        plan = build_plan('0062', [result], [1], [['page']])
        self.assertFalse(plan.events[0].fields.exam_name.needs_review)
        self.assertEqual(plan.events[0].fields.exam_name.value, after)
        self.assertFalse(plan.instructions[0].needs_review)
        instruction.update(status='needs_review', review_reason='low_confidence')
        self.assertEqual(resolve_readings(result).output['instructions'][0]['status'], 'needs_review')
        for role in ['body_evidence_ids', 'condition_evidence_ids', 'selection_evidence_ids']:
            changed = deepcopy(result)
            changed.output['instructions'][0][role].append('E1')
            self.assertIs(resolve_readings(changed), changed, role)


if __name__ == '__main__':
    unittest.main()
