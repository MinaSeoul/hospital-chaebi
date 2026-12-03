from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.plan_builder import build_plan
from server.services.vision import VisionResult, render_evidence
from server.tests.test_plans import field, candidate, model_output
from server.tests.test_selection_links import choices, item


def observation(key='S1', target='E1', text='일반식', **changes):
    return dict(id=key, role='choice', state='selected', target_text=text,
                evidence_ids=[target], group_id='food', cardinality='single', **changes)


def location_output(selections=None, target='E1', text='일반식'):
    output = model_output(events=[dict(event_id='a1', kind='exam', times=[], fields={
        'location': {**field(text, text, [target, 'E3']), 'selection_ids':['S1']}})],
        instructions=[], contacts=[])
    output['hospital']['selection_ids'] = []
    output['selections'] = [observation()] if selections is None else selections
    return output


def plan(evidence, output, pages=(1,)):
    return build_plan('visual', [VisionResult('doc', output, evidence, image_pages=list(pages))],
                      [max(pages, default=1)], [['page']]).model_dump(mode='json')


class VisualSelectionTests(unittest.TestCase):
    def test_standalone_glyph_is_visual_evidence_not_missing_instruction_prose(self):
        from server.services.selection_validation import SelectionValidator
        text = '소아는 검사 3시간 전에 물을 마시지 마세요.'
        data = {'M': item('M', '☆', [.1,.2,.13,.24]),
                'E1': item('E1', text, [.15,.2,.8,.24])}
        raw = dict(text='☆\n'+text, category='care', applies_to=None, condition=None,
                   body_evidence_ids=['E1'], condition_evidence_ids=[], context_evidence_ids=[],
                   selection_evidence_ids=['M'], selection_ids=['S1'], evidence_ids=['M','E1'],
                   status='extracted', review_reason=None)
        obs = dict(id='S1', role='emphasis', state='not_applicable', target_text=text,
                   evidence_ids=['M','E1'], group_id=None, cardinality='none')
        def make(value=raw, observations=None, pages=(1,)):
            output = model_output(doc_type='care_guide', events=[], instructions=[value], contacts=[],
                                  selections=[obs] if observations is None else observations)
            return plan(data,output,pages)['instructions'][0]
        result = make()
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], text)
        self.assertEqual(len(result['evidence_ids']), 2)
        self.assertEqual(data['M'].text, '☆')
        for changed in ['검사 3시간 전에 물을 마시지 마세요.',
                        '소아는 검사 3시간 전에 물을 마셔도 됩니다.',
                        '소아는 검사 2시간 전에 물을 마시지 마세요.']:
            self.assertTrue(make({**raw,'text':changed})['needs_review'], changed)
        self.assertTrue(make(observations=[])['needs_review'])
        self.assertTrue(make(pages=())['needs_review'])
        for changes in [dict(target_text='다른 검사'), dict(evidence_ids=['M'],target_text='☆'),
                        dict(role='choice',state='unselected',group_id='g',cardinality='single'),
                        dict(role='unclear',state='unclear')]:
            self.assertTrue(make(observations=[{**obs,**changes}])['needs_review'], changes)
        conflicted = make({**raw,'status':'needs_review','review_reason':'conflict'})
        self.assertTrue(conflicted['needs_review'])
        self.assertEqual(conflicted['review_reason'], 'conflict')
        # A glyph alone never identifies the selected text.
        self.assertIn('S1', SelectionValidator(data,[{**obs,'evidence_ids':['M'],'target_text':'☆'}],[1]).invalid)

    def test_visual_marker_shape_does_not_discard_meaningful_symbols(self):
        from server.services.text_presentation import marker_only
        for text in ['O', 'X', '+', '-', '≥', '→', '1', '①', '2mg', '☆ 소아 제외', '☑ 복용 금지']:
            self.assertFalse(marker_only(text), text)
        for text in ['☆', '■', '✓', '□', ':selected:']:
            self.assertTrue(marker_only(text), text)

    def test_label_view_reuses_only_anchored_list_marker(self):
        from server.services.selection_validation import SelectionValidator
        data = {'E1': item('E1', '■예약일 : 2028-03-02', [.1,.2,.8,.24]),
                'E2': item('E2', '■예약일 : 2028-03-03', [.1,.3,.8,.34])}
        obs = dict(id='S1', role='list_marker', state='not_applicable', target_text='예약일',
                   evidence_ids=['E1'], group_id=None, cardinality='none')
        validator = SelectionValidator(data, [obs], [1])
        self.assertEqual(validator.label_text('E1'), '예약일 : 2028-03-02')
        self.assertEqual(validator.label_text('E2'), data['E2'].text)
        self.assertEqual(data['E1'].text, '■예약일 : 2028-03-02')
        variants = [[], [{**obs, 'target_text': '위치'}], [{**obs, 'evidence_ids': ['missing']}],
                    [{**obs, 'evidence_ids': 7}], [{**obs, 'evidence_ids': 'E1'}],
                    [{**obs, 'role':'choice','state':'unselected','group_id':'g1','cardinality':'single'}],
                    [obs, {**obs, 'id':'S2','role':'unclear','state':'unclear'}]]
        for observations in variants:
            self.assertEqual(SelectionValidator(data, observations, [1]).label_text('E1'), data['E1'].text)
        self.assertEqual(SelectionValidator(data, [obs], []).label_text('E1'), data['E1'].text)

    def test_validated_list_glyph_is_not_a_low_reading_score_for_body(self):
        text='□ 다음 진료일 예약시간을 준수하여 주시기 바랍니다.'
        data={'E1':item('E1',text,[.1,.2,.8,.24],low_confidence_words=['□'])}
        raw=dict(text=text,category='care',applies_to=None,condition=None,
                 body_evidence_ids=['E1'],condition_evidence_ids=[],context_evidence_ids=[],
                 selection_evidence_ids=['E1'],selection_ids=['S1'],evidence_ids=['E1'],
                 status='extracted',review_reason=None)
        obs=observation(text=text)
        obs.update(role='list_marker',state='not_applicable',group_id=None,cardinality='none')
        output=model_output(doc_type='care_guide',events=[],instructions=[raw],contacts=[],selections=[obs])
        self.assertFalse(plan(data,output)['instructions'][0]['needs_review'])
        for state in ['unselected','unclear']:
            output['selections']=[{**obs,'role':'choice','state':state,'group_id':'g1','cardinality':'single'}]
            self.assertTrue(plan(data,output)['instructions'][0]['needs_review'])
        output['selections']=[obs]
        data['E1']=replace(data['E1'],low_confidence_words=['예약'])
        before=deepcopy((data,output))
        ordinary=plan(data,output)['instructions'][0]
        self.assertFalse(ordinary['needs_review'])
        self.assertIsNone(ordinary['review_reason'])
        self.assertEqual((data,output),before)
        self.assertTrue(plan(data,output,pages=())['instructions'][0]['needs_review'])
        # List decoration never resolves uncertain numbers or a prohibited action.
        for protected,word in [('□ 예약시간 2시간 전에 도착하세요.','2시간'),
                               ('□ 예약을 변경하지 마세요.','마세요')]:
            data['E1']=replace(data['E1'],text=protected,low_confidence_words=[word])
            output['instructions']=[{**raw,'text':protected}]
            output['selections']=[{**obs,'target_text':protected}]
            checked=plan(data,output)['instructions'][0]
            self.assertTrue(checked['needs_review'])
            self.assertEqual(checked['review_reason'],'low_confidence')

    def test_multiline_highlight_can_support_each_complete_cited_line(self):
        from server.services.selection_validation import SelectionValidator
        data = {'E1': item('E1', '심장초음파', [.1,.2,.5,.23]),
                'E2': item('E2', '상의 탈의 쉬운 옷', [.1,.24,.5,.27]),
                'E3': item('E3', 'MRI', [.1,.5,.5,.53])}
        obs = dict(id='S1', role='emphasis', state='not_applicable',
                   target_text='심장초음파 상의 탈의 쉬운 옷', evidence_ids=['E1','E2'],
                   group_id=None, cardinality='none')
        validator = SelectionValidator(data, [obs], [1])
        for key in ['E1','E2']:
            raw = dict(selection_ids=['S1'], evidence_ids=[key])
            self.assertIsNone(validator.check(raw, quote=data[key].text))
            self.assertEqual(validator.text_citation_ids(raw), {key})
            self.assertIsNotNone(validator.check(raw, quote=data[key].text, required=True))
        self.assertIsNotNone(validator.check(dict(selection_ids=['S1'], evidence_ids=['E3']), quote='MRI'))
        # A partial label must not establish a different selected option.
        choice = {**obs, 'role':'choice', 'state':'selected', 'group_id':'g1', 'cardinality':'single'}
        self.assertIsNotNone(SelectionValidator(data,[choice],[1]).check(
            dict(selection_ids=['S1'],evidence_ids=['E1']), quote='심장초음파'))
        changed = dict(data, E2=replace(data['E2'], page=2))
        self.assertIsNotNone(SelectionValidator(changed,[obs],[1,2]).check(
            dict(selection_ids=['S1'],evidence_ids=['E1']), quote='심장초음파'))
        self.assertIsNotNone(SelectionValidator(data,[obs],[]).check(
            dict(selection_ids=['S1'],evidence_ids=['E1']), quote='심장초음파'))

    def test_ocr_score_and_state_cannot_override_a_visual_selection(self):
        for state, score in [('selected', .1), ('unselected', .99), ('unknown', None)]:
            data = choices()
            data['E3'] = replace(data['E3'], state=state, selection_confidence=score, input_needs_review=True)
            actual = plan(data, location_output())['events'][0]['fields']['location']
            self.assertFalse(actual['needs_review'])
            self.assertEqual(actual['value'], '일반식')

    def test_circle_does_not_require_an_ocr_selection_mark(self):
        data = choices()
        output = location_output()
        output['events'][0]['fields']['location']['evidence_ids'] = ['E1']
        del data['E3']
        self.assertFalse(plan(data, output)['events'][0]['fields']['location']['needs_review'])

    def test_optional_marker_id_is_not_required_again_in_candidate(self):
        output = location_output()
        output['selections'][0]['evidence_ids'].append('E3')
        raw = output['events'][0]['fields']['location']
        raw['evidence_ids'] = ['E1']
        raw['candidates'] = [candidate('일반식', '일반식', 'checkbox', ['E1'])]
        self.assertFalse(plan(choices(), output)['events'][0]['fields']['location']['needs_review'])

    def test_missing_image_cannot_confirm_visual_state(self):
        self.assertTrue(plan(choices(), location_output(), pages=())['events'][0]['fields']['location']['needs_review'])

    def test_selection_cache_is_bound_to_the_actual_image(self):
        from unittest.mock import patch
        from server.services.vision import DocumentInput, PageInput
        from server.services.vision_cache import _key
        with patch('server.services.vision_cache.deployment_name', return_value='test'):
            keys = [_key(DocumentInput('doc', [PageInput('page', 1, image, None)]))
                    for image in [None, b'first-image', b'different-image']]
        self.assertEqual(len(set(keys)), 3)

    def test_selection_cannot_be_borrowed_from_a_different_target(self):
        actual = plan(choices(), location_output(target='E2', text='치료식'))['events'][0]['fields']['location']
        self.assertTrue(actual['needs_review'])

    def test_unknown_missing_duplicate_and_cross_page_observations_are_rejected(self):
        for kind in ['unknown_id', 'missing', 'duplicate', 'cross_page']:
            data, output = choices(), location_output()
            if kind == 'unknown_id': output['selections'][0]['evidence_ids'] = ['absent']
            if kind == 'missing': output['selections'] = []
            if kind == 'duplicate': output['selections'] *= 2
            if kind == 'cross_page':
                data['E2'] = replace(data['E2'], page=2)
                output['selections'][0]['evidence_ids'].append('E2')
            self.assertTrue(plan(data, output)['events'][0]['fields']['location']['needs_review'], kind)

    def test_unclear_and_unselected_stay_reviewable(self):
        for state in ['unclear', 'unselected']:
            output = location_output()
            output['selections'][0]['state'] = state
            self.assertTrue(plan(choices(), output)['events'][0]['fields']['location']['needs_review'])

    def test_single_choice_conflicts_but_independent_multiple_choices_do_not(self):
        output = location_output([observation(), observation('S2', 'E2', '치료식')])
        self.assertEqual(plan(choices(), output)['events'][0]['fields']['location']['review_reason'], 'conflict')
        for row in output['selections']: row['cardinality'] = 'multiple'
        self.assertFalse(plan(choices(), output)['events'][0]['fields']['location']['needs_review'])

    def test_list_marker_and_emphasis_do_not_require_selected_ocr(self):
        for role in ['list_marker', 'emphasis']:
            output = location_output()
            output['selections'][0].update(role=role, state='not_applicable', group_id=None, cardinality='none')
            data = choices()
            data['E3'] = replace(data['E3'], state='unselected', selection_confidence=.1, input_needs_review=True)
            self.assertFalse(plan(data, output)['events'][0]['fields']['location']['needs_review'])

    def test_printed_step_number_is_a_marker_not_a_required_word(self):
        from server.services.selection_validation import SelectionValidator
        data = {'E1': item('E1', '수납', [.2,.2,.4,.3]),
                'E2': item('E2', '①', [.1,.2,.2,.3])}
        obs = observation(text='수납')
        obs.update(role='list_marker', state='not_applicable', group_id=None, cardinality='none',
                   evidence_ids=['E2','E1'])
        validator = SelectionValidator(data, [obs], [1])
        raw = dict(text='수납', evidence_ids=['E1'], selection_ids=['S1'])
        self.assertIsNone(validator.check(raw, quote=raw['text']))
        data['E1'] = replace(data['E1'], text='검사')
        self.assertIsNotNone(SelectionValidator(data, [obs], [1]).check(raw, quote=raw['text']))

    def test_one_emphasis_can_cover_a_date_and_time_without_creating_a_choice(self):
        from server.services.selection_validation import SelectionValidator
        text = '2027-04-13 (화) 14:20'
        data = {'E1':item('E1', text, [.1,.2,.8,.3])}
        obs = observation(text=text)
        obs.update(role='emphasis', state='not_applicable', group_id=None, cardinality='none')
        validator = SelectionValidator(data, [obs], [1])
        raw = dict(selection_ids=['S1'], evidence_ids=['E1'])
        self.assertIsNone(validator.check(raw, quote='2027-04-13'))
        self.assertIsNone(validator.check(raw, quote='14:20'))
        self.assertIsNotNone(validator.check(raw, quote='14:20', required=True))

    def test_selected_exam_requires_its_own_observation(self):
        output = location_output()
        event = output['events'][0]
        event.update(basis='selected_exam', basis_evidence_ids=['E1'])
        event['fields'] = {'exam_name': {**field('일반식', '일반식', ['E1']), 'selection_ids':['S1']}}
        self.assertFalse(plan(choices(), output)['events'][0]['fields']['exam_name']['needs_review'])
        event['fields']['exam_name']['selection_ids'] = []
        self.assertTrue(plan(choices(), output)['events'][0]['fields']['exam_name']['needs_review'])

    def test_true_word_uncertainty_survives_selection_change(self):
        data = choices()
        data['E1'] = replace(data['E1'], low_confidence_words=['일반식'])
        self.assertEqual(plan(data, location_output())['events'][0]['fields']['location']['review_reason'], 'low_confidence')

    def test_multiline_target_uses_only_its_cited_text(self):
        data = choices()
        data['E1'] = replace(data['E1'], text='일반')
        data['E2'] = replace(data['E2'], text='식')
        output = location_output()
        output['selections'][0]['evidence_ids'] = ['E1', 'E2']
        output['events'][0]['fields']['location']['evidence_ids'] = ['E1', 'E2']
        from server.services.selection_validation import SelectionValidator
        validator = SelectionValidator(data, output['selections'], [1])
        raw = output['events'][0]['fields']['location']
        self.assertIsNone(validator.check(raw, quote='일반식'))
        data['E2'] = replace(data['E2'], text='치료식')
        self.assertIsNotNone(SelectionValidator(data, output['selections'], [1]).check(raw, quote='일반식'))

    def test_omitting_selection_reference_cannot_confirm_an_unselected_value(self):
        output = location_output()
        output['selections'][0]['state'] = 'unselected'
        output['selections'][0]['evidence_ids'].append('E3')
        output['events'][0]['fields']['location']['evidence_ids'] = ['E1']
        output['events'][0]['fields']['location']['selection_ids'] = []
        self.assertTrue(plan(choices(), output)['events'][0]['fields']['location']['needs_review'])

    def test_option_projection_cannot_drop_an_extra_condition_or_negation(self):
        from server.services.selection_validation import SelectionValidator
        data = {'E1': item('E1', '(일반식), 치료식', [.1,.2,.9,.3])}
        second = observation('S2', 'E1', '치료식')
        second['state'] = 'unselected'
        raw = dict(text='일반식', evidence_ids=['E1'], selection_ids=['S1'])
        for suffix in ['', ' 단, 오전에는 금식하세요.', ' 물을 마시지 마세요.', ' 8시간 금식']:
            text = '(일반식), 치료식' + suffix
            data['E1'] = replace(data['E1'], text=text)
            validator = SelectionValidator(data, [observation(), second], [1])
            self.assertEqual(validator.instruction_source(raw, 'E1', text), text if suffix else '일반식')

    def test_list_prefix_normalization_preserves_conditions_and_negations(self):
        from server.services.selection_validation import SelectionValidator
        text = '오전 검사인 경우 물을 마시지 마세요.'
        sources = {'E1': item('E1', text, [.1,.2,.9,.3])}
        obs = observation(text=text)
        obs.update(role='list_marker', state='not_applicable', group_id=None, cardinality='none')
        validator = SelectionValidator(sources, [obs], [1])
        raw = dict(text='□'+text, selection_ids=['S1'], evidence_ids=['E1'])
        self.assertEqual(validator.comparison_text(raw, raw['text']), text)
        raw['text'] = '▣ '+text
        self.assertEqual(validator.comparison_text(raw, raw['text']), text)
        raw['text'] = '□오전 검사인 경우 물을 마시세요.'
        self.assertEqual(validator.comparison_text(raw, raw['text']), raw['text'])
        obs['role'], obs['state'], obs['group_id'], obs['cardinality'] = 'choice', 'unselected', 'g1', 'single'
        validator = SelectionValidator(sources, [obs], [1])
        raw['text'] = '□'+text
        self.assertEqual(validator.comparison_text(raw, raw['text']), raw['text'])

    def test_ocr_mark_state_and_score_are_not_in_model_prompt(self):
        rendered = render_evidence(choices())
        self.assertNotIn('0.98', rendered)
        self.assertNotIn('unselected', rendered)
        self.assertIn('인접 글자: E1', rendered)

    def test_flowchart_steps_keep_order_numbers_and_conditions(self):
        from server.services.instruction_validation import InstructionQuote, validate_instruction_quotes
        source = ('접수', '검사 15분 전 도착', '해당자는 금식', '물을 마시지 마세요.')
        def checked(text):
            return validate_instruction_quotes([InstructionQuote(text, tuple(enumerate(source)), None, None)])[0]
        self.assertIsNotNone(checked(' → '.join(source)))
        self.assertIsNone(checked(' → '.join(reversed(source))))
        for old, new in [('15분', '5분'), ('해당자는 ', ''), ('마시지 마세요', '마시세요')]:
            self.assertIsNone(checked(' → '.join(source).replace(old, new)))

    def instruction(self, source, text, condition=None):
        data = {'E1':item('E1', source, [.1,.2,.9,.3]),
                'E3':item('E3', '', [.1,.2,.13,.23], kind='selection_mark', state='unselected',
                          selection_confidence=.1, input_needs_review=True)}
        output = model_output(events=[], contacts=[], doc_type='care_guide', instructions=[dict(
            category='care', applies_to=None, text=text, condition=condition, evidence_ids=['E1', 'E3'],
            body_evidence_ids=['E1'], condition_evidence_ids=['E1'] if condition else [],
            context_evidence_ids=[], selection_evidence_ids=['E3'], selection_ids=['S1'],
            status='extracted', review_reason=None)])
        output['hospital']['selection_ids'] = []
        output['selections'] = [observation(text=source)]
        output['selections'][0].update(role='list_marker', state='not_applicable', group_id=None, cardinality='none')
        return plan(data, output)['instructions'][0]

    def test_clear_instruction_survives_false_ocr_mark(self):
        text = '□ 예약증을 가져오세요.'
        self.assertFalse(self.instruction(text, text)['needs_review'])

    def test_conditions_and_negations_cannot_be_removed(self):
        source = '오전 검사인 경우 물을 마시지 마세요.'
        self.assertFalse(self.instruction(source, source, '오전 검사인 경우')['needs_review'])
        for text in ['물을 마시지 마세요.', '오전 검사인 경우 물을 마시세요.']:
            self.assertTrue(self.instruction(source, text)['needs_review'])

    def test_changed_dates_and_missing_years_stay_unconfirmed(self):
        for source, raw, value in [('예약일: 2026-12-01', '2026-12-01', '2026-12-02'),
                                   ('예약일: 12월 1일', '12월 1일', '2026-12-01')]:
            data = {'E1':item('E1', source, [.1,.2,.8,.3])}
            output = location_output([])
            output['events'][0]['fields'] = {'date':{**field(value, raw, ['E1']), 'selection_ids':[]}}
            actual = plan(data, output)['events'][0]['fields']['date']
            self.assertIsNone(actual['value'])
            self.assertTrue(actual['needs_review'])

    def test_low_custom_score_is_advisory_when_clear_text_agrees(self):
        data = choices()
        data['C'] = item('C', '일반식', [.1,.2,.8,.3], kind='custom_field',
                         field_name='location', field_value='일반식', confidence=.4)
        actual = plan(data, location_output())['events'][0]['fields']['location']
        self.assertFalse(actual['needs_review'])
        self.assertEqual(actual['confidence'], .4)
        data['E1'] = replace(data['E1'], low_confidence_words=['일반식'])
        self.assertTrue(plan(data, location_output())['events'][0]['fields']['location']['needs_review'])
