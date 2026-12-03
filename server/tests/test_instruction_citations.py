from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.plan_builder import _Checker, build_plan
from server.services.vision import OUTPUT_SCHEMA, VisionResult, render_evidence
from server.tests.test_evidence_text import item
from server.tests.test_instruction_roles import event
from server.tests.test_plans import field, model_output


BODY = '검사 전에 수납하세요.'


def fixture():
    sources = {'E1': item('E1', 'MRI', [.1, .1, .4, .14]),
               'E2': item('E2', BODY, [.1, .3, .8, .34])}
    raw = dict(text=BODY, category='arrival', applies_to=['a1'], condition=None,
               body_evidence_ids=['E2'], condition_evidence_ids=[], context_evidence_ids=['E1'],
               selection_evidence_ids=[], evidence_ids=['E1', 'E2'], status='extracted', review_reason=None)
    return sources, raw, [event()]


def build(sources, raw, events):
    output = model_output(events=events, instructions=[raw], contacts=[])
    return build_plan(plan_id='citations', results=[VisionResult('doc', output, sources)],
                      page_counts=[1], file_ids=[['page']])


class InstructionCitationTests(unittest.TestCase):
    def test_context_uses_complete_cell_or_wrapped_lines_interchangeably(self):
        sources, raw, events = fixture()
        sources['E1'] = replace(sources['E1'], text='MRI', bbox=[.12,.11,.35,.13])
        sources['E3'] = item('E3', '(조영제)', [.12,.14,.35,.16])
        sources['C'] = item('C', 'MRI (조영제)', [.1,.1,.4,.18], kind='table_cell')
        events[0]['fields']['exam_name'] = field('MRI (조영제)', 'MRI\n(조영제)', ['E1','E3'])
        raw.update(context_evidence_ids=['C'], evidence_ids=['C','E2'])
        plan = build(sources, raw, events)
        self.assertFalse(plan.instructions[0].needs_review)
        self.assertEqual(plan.instructions[0].text, BODY)
        self.assertEqual(plan.instructions[0].applies_to, [plan.events[0].event_id])
        self.assertEqual(len(plan.instructions[0].evidence_ids), 2)
        events[0]['fields']['exam_name'] = field('MRI (조영제)', 'MRI (조영제)', ['C'])
        raw.update(context_evidence_ids=['E1','E3'], evidence_ids=['E1','E3','E2'])
        self.assertFalse(build(sources,raw,events).instructions[0].needs_review)
        raw.update(context_evidence_ids=['E1'], evidence_ids=['E1','E2'])
        self.assertTrue(build(sources,raw,events).instructions[0].needs_review)

    def test_context_alias_does_not_hide_uncited_conditions_or_cross_images(self):
        sources, raw, events = fixture()
        sources['C'] = item('C','MRI: 소아 제외',[.08,.09,.45,.17],kind='table_cell')
        raw.update(context_evidence_ids=['C'], evidence_ids=['C','E2'])
        self.assertTrue(build(sources,raw,events).instructions[0].needs_review)
        sources['C'] = replace(sources['C'],text='MRI',source_id='other:page:ocr:table:C')
        self.assertTrue(build(sources,raw,events).instructions[0].needs_review)

    def test_exam_reading_warning_does_not_cascade_into_correct_linked_body(self):
        sources,raw,events=fixture()
        sources['E1']=replace(sources['E1'],low_confidence_words=['MRI'])
        for text in [BODY,'진료 전']:
            sources['E2']=replace(sources['E2'],text=text)
            raw['text']=text
            plan=build(sources,raw,events)
            self.assertTrue(plan.events[0].fields.exam_name.needs_review)
            self.assertFalse(plan.instructions[0].needs_review)
            self.assertEqual(plan.instructions[0].applies_to,[plan.events[0].event_id])
            self.assertEqual(plan.instructions[0].text,text)
        for changes in [dict(value='CT'),dict(status='needs_review',review_reason='conflict')]:
            changed=deepcopy(events)
            changed[0]['fields']['exam_name'].update(changes)
            self.assertTrue(build(sources,raw,changed).instructions[0].needs_review)
        sources['E1']=replace(sources['E1'],text='MRI: 소아 제외')
        self.assertTrue(build(sources,raw,events).instructions[0].needs_review)

    def test_explicit_temporal_body_cannot_omit_or_reorder_phases(self):
        sources,raw,events=fixture()
        sources['E2']=replace(sources['E2'],text='진료 전')
        raw['text']='진료 후'
        self.assertTrue(build(sources,raw,events).instructions[0].needs_review)
        sources['E2']=replace(sources['E2'],text='진료 전\n소아 제외')
        raw['text']='진료 전'
        self.assertTrue(build(sources,raw,events).instructions[0].needs_review)

    def test_confirmed_date_and_time_are_context_not_missing_instruction_body(self):
        sources, raw, events = fixture()
        sources['E1'] = replace(sources['E1'], text='2026년 12월 29일 (화) 오전 10시 20분')
        events[0]['fields'] = {'date':field('2026-12-29','2026년 12월 29일',['E1'])}
        events[0]['times'] = [dict(kind='appointment', start='10:20', end=None,
                                   raw_text='오전 10시 20분', evidence_ids=['E1'],
                                   status='extracted', review_reason=None, candidates=[])]
        self.assertFalse(build(sources,raw,events).instructions[0].needs_review)
        for text in ['2026년 12월 29일 (화) 오전 10시 20분 소아만',
                     '2026년 12월 29일 (화) 오전 10시 20분까지 금식',
                     '2026년 12월 29일 (화) 오전 10시 20분 또는 오후 3시',
                     '2026년 12월 29일 (화) 오전 10시 20분 예상',
                     '2026년 12월 29일 (수) 오전 10시 20분',
                     '2026년 12월 30일 (수) 오전 10시 20분']:
            with self.subTest(text=text):
                changed = {**sources,'E1':replace(sources['E1'],text=text)}
                self.assertTrue(build(changed,raw,events).instructions[0].needs_review)
        for changes in [dict(page=2),dict(input_needs_review=True),dict(low_confidence_words=['10시'])]:
            self.assertTrue(build({**sources,'E1':replace(sources['E1'],**changes)},raw,events).instructions[0].needs_review)
        changed = deepcopy(events)
        changed[0]['times'][0]['start'] = '11:20'
        self.assertTrue(build(sources,raw,changed).instructions[0].needs_review)
        changed[0]['times'] = []
        self.assertTrue(build(sources,raw,changed).instructions[0].needs_review)

    def test_appointment_context_does_not_borrow_a_clock_from_another_event(self):
        sources, raw, events = fixture()
        sources['E1'] = replace(sources['E1'],text='2026-12-29 10:20')
        events[0]['fields'] = {'date':field('2026-12-29','2026-12-29',['E1'])}
        other = deepcopy(events[0])
        other.update(event_id='a2', times=[dict(kind='appointment', start='10:20', end=None,
                     raw_text='10:20',evidence_ids=['E1'],status='extracted',review_reason=None,candidates=[])])
        self.assertTrue(build(sources,raw,events+[other]).instructions[0].needs_review)

    def test_bare_weekday_is_checked_as_date_context_not_instruction_text(self):
        sources, raw, events = fixture()
        sources['E1'] = replace(sources['E1'], text=': 2026년 12월 29일 화요일 오전 10시 20분')
        events[0]['fields'] = {'date': field('2026-12-29', '2026년 12월 29일', ['E1'])}
        events[0]['times'] = [dict(kind='appointment', start='10:20', end=None,
                                  raw_text='오전 10시 20분', evidence_ids=['E1'],
                                  status='extracted', review_reason=None, candidates=[])]
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)
        for suffix in [' 수요일', ' 화요일', ' 소아 제외', '까지 금식', ' 예상']:
            changed = {**sources, 'E1': replace(sources['E1'], text=sources['E1'].text + suffix)}
            self.assertTrue(build(changed, raw, events).instructions[0].needs_review, suffix)
        changed = {**sources, 'E1': replace(sources['E1'], text=sources['E1'].text.replace('화요일', '수요일'))}
        self.assertTrue(build(changed, raw, events).instructions[0].needs_review)

    def test_verified_marker_on_wrapped_reservation_is_shared_with_context_check(self):
        sources, raw, events = fixture()
        sources['E1'] = replace(sources['E1'], text='■예약일 : 2026년 12월 29일 07시')
        sources['E3'] = item('E3', '30분', [.1,.145,.4,.18])
        events[0]['fields'] = {'date': {**field('2026-12-29', '2026년 12월 29일', ['E1']), 'selection_ids': []}}
        events[0]['times'] = [dict(kind='appointment', start='07:30', end=None,
                                  raw_text='07시\n30분', evidence_ids=['E1','E3'],
                                  status='extracted', review_reason=None, candidates=[], selection_ids=[])]
        raw.update(context_evidence_ids=['E1','E3'], evidence_ids=['E1','E3','E2'], selection_ids=[])
        obs = dict(id='S1', role='list_marker', state='not_applicable', target_text='예약일',
                   evidence_ids=['E1'], group_id=None, cardinality='none')
        def make(observations):
            output = model_output(events=events, instructions=[raw], contacts=[], selections=observations)
            return build_plan('context', [VisionResult('doc',output,sources,image_pages=[1])], [1], [['page']])
        good = make([obs])
        self.assertEqual(good.events[0].times[0].start, '07:30')
        self.assertFalse(good.instructions[0].needs_review)
        self.assertTrue(make([]).instructions[0].needs_review)
        self.assertTrue(make([{**obs,'role':'choice','state':'unselected','group_id':'g1',
                               'cardinality':'single'}]).instructions[0].needs_review)

    def test_selected_option_punctuation_uses_the_same_source_and_quote_projection(self):
        sources, raw, events = fixture()
        for value in events[0]['fields'].values():
            value['selection_ids'] = []
        sources['E3'] = item('E3','검사예약) 재진예약 / 타과 예약',[.1,.4,.8,.44])
        raw.update(text=BODY+'\n검사예약) 재진예약',body_evidence_ids=['E2','E3'],
                   evidence_ids=['E1','E2','E3'], selection_ids=['S1','S2'])
        observations = [dict(id=f'S{i}',role='choice',state='selected' if i<3 else 'unselected',
                             target_text=text,evidence_ids=['E3'],group_id='g1',cardinality='multiple')
                        for i,text in enumerate(['검사예약','재진예약','타과 예약'],1)]
        def make(value=raw, obs=observations):
            output = model_output(events=events,instructions=[value],contacts=[],selections=obs)
            return build_plan('options',[VisionResult('doc',output,sources,image_pages=[1])],[1],[['page']]).instructions[0]
        result=make()
        self.assertFalse(result.needs_review)
        self.assertEqual(result.text,BODY+'\n검사예약\n재진예약')
        for option in ['재진예약) 검사예약','검사예약) 재진예약 (소아 제외)',
                       '검사예약) 재진예약 / 타과 예약','검사예약) 재진예약 3일 전',
                       '검사예약) 재진예약하지 마세요']:
            self.assertTrue(make({**raw,'text':BODY+'\n'+option}).needs_review,option)
        for state in ['unclear','unselected']:
            changed=deepcopy(observations)
            changed[1]['state']=state
            self.assertTrue(make(obs=changed).needs_review)

    def test_whole_conditional_sentence_is_body_even_when_also_cited_as_condition(self):
        sources, raw, events = fixture()
        text = '소아는 검사 3시간 전에 채혈하십시오. 검사마다 금식시간이 다를 수 있습니다.'
        sources['E2'] = replace(sources['E2'],text='• '+text)
        raw.update(text='• '+text, condition=text, condition_evidence_ids=['E2'])
        result = build(sources,raw,events).instructions[0]
        self.assertFalse(result.needs_review)
        self.assertEqual(result.text,'• '+text)
        for changed in [dict(text=text.replace('소아는 ','')),
                        dict(text=text.replace('3시간','2시간')),
                        dict(condition=text.replace('다를 수','같을 수'))]:
            self.assertTrue(build(sources,{**raw,**changed},events).instructions[0].needs_review)
        sources['E2'] = replace(sources['E2'],low_confidence_words=['3시간'])
        self.assertTrue(build(sources,raw,events).instructions[0].needs_review)

    def test_selected_table_step_preserves_ordinal_without_a_missing_body_warning(self):
        from server.services.evidence_text import TablePosition
        sources, raw, events = fixture()
        sources['E3'] = item('E3', '2', [.05,.3,.09,.34], kind='table_cell',
                             table_position=TablePosition('t1',None,1,0))
        sources['E4'] = item('E4', '순서', [.05,.2,.09,.24], kind='table_cell',
                             table_position=TablePosition('t1','columnHeader',0,0))
        raw.update(applies_to=None, context_evidence_ids=[], evidence_ids=['E2','E3'],
                   selection_evidence_ids=['E3'], selection_ids=['S1'])
        obs = dict(id='S1', role='choice', state='selected', target_text=BODY,
                   evidence_ids=['E3','E2'], group_id='g1', cardinality='multiple')
        def make(value=raw, observation=obs, evidence=sources):
            output = model_output(doc_type='care_guide',events=[],instructions=[value],contacts=[],
                                  selections=[observation])
            return build_plan('ordinal',[VisionResult('doc',output,evidence,image_pages=[1])],
                              [1],[['page']]).instructions[0]
        result = make()
        self.assertFalse(result.needs_review)
        self.assertEqual(result.text, '2\n' + BODY)
        self.assertTrue(make({**raw,'text':BODY.replace('수납하세요','수납하지 마세요')}).needs_review)
        self.assertTrue(make(observation={**obs,'state':'unselected'}).needs_review)
        self.assertTrue(make(observation={**obs,'state':'unclear'}).needs_review)
        self.assertTrue(make(evidence={**sources,'E4':replace(sources['E4'],text='금식시간')}).needs_review)
        self.assertTrue(make(evidence={**sources,'E3':replace(sources['E3'],text='2시간')}).needs_review)
        self.assertTrue(make(evidence={**sources,'E3':replace(sources['E3'],text='단, 소아 제외')}).needs_review)

    def test_explicit_common_context_is_not_a_missing_body_sentence(self):
        sources, raw, events = fixture()
        sources['E3'] = item('E3', '이 문서의 모든 검사 공통 안내', [.1, .2, .8, .24])
        raw.update(context_evidence_ids=['E3'], evidence_ids=['E2', 'E3'])
        plan = build(sources, raw, events)
        self.assertFalse(plan.instructions[0].needs_review)
        self.assertEqual(plan.instructions[0].text, BODY)
        for text in ['CT 검사 공통 안내', 'CT 제외 모든 검사 공통 안내', '소아인 경우 모든 검사 공통 안내',
                     '모든 검사 공통 안내: 물을 마시지 마세요.']:
            changed = dict(sources, E3=replace(sources['E3'], text=text))
            self.assertTrue(build(changed, raw, events).instructions[0].needs_review)
        clinic = deepcopy(events)
        clinic[0]['kind'] = 'clinic'
        self.assertTrue(build(sources, raw, clinic).instructions[0].needs_review)
        changed = dict(sources, E3=replace(sources['E3'], page=2))
        self.assertTrue(build(changed, raw, events).instructions[0].needs_review)

    def test_uncited_common_heading_is_retained_without_rewriting_instruction(self):
        sources, raw, events = fixture()
        raw.update(context_evidence_ids=[], evidence_ids=['E2'])
        sources['E3'] = item('E3', '이 문서의 모든 검사 공통 안내', [.1, .2, .8, .24])
        plan = build(sources, raw, events)
        instruction = plan.instructions[0]
        self.assertFalse(instruction.needs_review)
        self.assertEqual(instruction.text, BODY)
        cited = [e.text for e in plan.evidence if e.id in instruction.evidence_ids]
        self.assertIn(sources['E3'].text, cited)
        for changes in [dict(low_confidence_words=['모든']), dict(input_needs_review=True), dict(page=2),
                        dict(text='CT 제외 모든 검사 공통 안내')]:
            changed = dict(sources, E3=replace(sources['E3'], **changes))
            result = build(changed, raw, events)
            cited = [e.text for e in result.evidence if e.id in result.instructions[0].evidence_ids]
            self.assertNotIn(changed['E3'].text, cited)

    def test_common_heading_does_not_cross_a_later_procedure_section(self):
        sources, raw, events = fixture()
        sources['E3'] = item('E3', '모든 검사 공통 안내', [.1, .16, .8, .18])
        sources['E4'] = item('E4', 'CT 검사 준비 안내', [.1, .2, .8, .24])
        result = build(sources, raw, events)
        self.assertNotIn(sources['E3'].text, [e.text for e in result.evidence])

    def test_model_contract_separates_roles_before_generating_text(self):
        schema = OUTPUT_SCHEMA['properties']['instructions']['items']
        keys = list(schema['properties'])
        for key in ['body_evidence_ids', 'condition_evidence_ids', 'context_evidence_ids', 'selection_evidence_ids']:
            self.assertIn(key, schema['required'])
            self.assertLess(keys.index(key), keys.index('text'))

    def test_verified_body_and_target_keep_public_contract(self):
        sources, raw, events = fixture()
        original = deepcopy((sources, raw, events))
        plan = build(sources, raw, events)
        result = plan.instructions[0].model_dump()
        self.assertFalse(result['needs_review'])
        self.assertEqual(result['text'], BODY)
        self.assertEqual(len(result['evidence_ids']), 2)
        self.assertNotIn('body_evidence_ids', result)
        self.assertEqual((sources, raw, events), original)

    def test_inline_condition_can_share_body_reference(self):
        sources, raw, events = fixture()
        text = '예약이 있는 경우 검사 전에 수납하세요.'
        sources['E2'] = replace(sources['E2'], text=text)
        raw.update(text=text, condition='예약이 있는 경우', condition_evidence_ids=['E2'])
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)

    def test_visual_marker_and_body_can_share_a_line_without_losing_conditions(self):
        for role, state in [('list_marker', 'not_applicable'), ('choice', 'selected')]:
            sources, raw, events = fixture()
            text = '※ 소아인 경우 검사 전에 수납하지 마세요.'
            for value in events[0]['fields'].values():
                value['selection_ids'] = []
            sources['E2'] = replace(sources['E2'], text=text)
            raw.update(text=text, condition='소아인 경우', condition_evidence_ids=['E2'],
                       selection_evidence_ids=['E2'], selection_ids=['S1'])
            observation = dict(id='S1', role=role, state=state, target_text=text,
                               evidence_ids=['E2'], group_id='g1' if role == 'choice' else None,
                               cardinality='single' if role == 'choice' else 'none')
            def make(value, obs=observation, images=(1,)):
                output = model_output(events=events, instructions=[value], contacts=[], selections=[obs])
                return build_plan('inline', [VisionResult('doc',output,sources,image_pages=list(images))],
                                  [1],[['page']]).instructions[0]
            result = make(raw)
            self.assertFalse(result.needs_review)
            self.assertEqual(result.text, text)
            self.assertEqual(result.condition, '소아인 경우')
            for changed in [dict(text='검사 전에 수납하세요.'),
                            dict(text='※ 검사 전에 수납하지 마세요.', condition=None, condition_evidence_ids=[]),
                            dict(body_evidence_ids=[], condition_evidence_ids=[]), dict(selection_ids=[])]:
                self.assertTrue(make({**raw, **changed}).needs_review, changed)
            self.assertTrue(make(raw, images=()).needs_review)
            if role == 'choice':
                self.assertTrue(make(raw, {**observation,'state':'unselected'}).needs_review)
                self.assertTrue(make(raw, {**observation,'state':'unclear'}).needs_review)

    def test_plain_exam_guide_title_is_context_but_conditions_are_not(self):
        for title in ['[MRI 안내문]', 'MRI 안내', '〈MRI 안내문〉']:
            sources, raw, events = fixture()
            sources['E1'] = replace(sources['E1'], text=title)
            actual = build(sources, raw, events).instructions[0]
            self.assertFalse(actual.needs_review, title)
            self.assertEqual(actual.text, BODY)
        for title in ['[MRI 대상자인 경우 안내문]', '[MRI 검사 후 안내문]',
                      '[MRI 안내문] 금식하지 마세요.', '[MRI 안내문)']:
            sources, raw, events = fixture()
            sources['E1'] = replace(sources['E1'], text=title)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, title)

    def test_condition_heading_remains_in_displayed_text(self):
        sources, raw, events = fixture()
        sources = {'E1': sources['E1'], 'E3': item('E3', '당뇨 환자인 경우', [.1, .2, .8, .24]),
                   'E2': sources['E2']}
        raw.update(text='당뇨 환자인 경우\n' + BODY, condition='당뇨 환자인 경우',
                   condition_evidence_ids=['E3'], evidence_ids=['E1', 'E3', 'E2'])
        result = build(sources, raw, events).instructions[0]
        self.assertFalse(result.needs_review)
        self.assertIn('당뇨 환자인 경우', result.text)

    def test_missing_extra_unknown_or_duplicate_roles_are_rejected(self):
        for change in [dict(body_evidence_ids=[]), dict(condition_evidence_ids=None),
                       dict(body_evidence_ids=['E2', 'E2']), dict(evidence_ids=['E1']),
                       dict(body_evidence_ids=['unknown']), dict(evidence_ids=['E1', 'E2', 'E2'])]:
            sources, raw, events = fixture()
            raw.update(change)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, change)
        sources, raw, events = fixture()
        del raw['selection_evidence_ids']
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_table_heading_can_follow_lines_in_ocr_response(self):
        from server.services.instruction_citations import valid_instruction_roles

        sources, raw, events = fixture()
        sources['E2'] = replace(sources['E2'], text='소아인 경우 ' + BODY)
        sources['E3'] = item('E3', '검사 후 주의사항', [.1, .2, .8, .24], kind='table_cell')
        raw.update(condition='검사 후 주의사항 / 소아인 경우',
                   condition_evidence_ids=['E3', 'E2'], evidence_ids=['E1', 'E2', 'E3'])
        self.assertTrue(valid_instruction_roles(raw, sources, {}))
        raw['condition'] = '검사 후 주의사항 / 소아가 아닌 경우'
        self.assertFalse(valid_instruction_roles(raw, sources, {}))

    def test_body_cannot_be_discarded_as_target(self):
        sources, raw, events = fixture()
        for change in [dict(context_evidence_ids=['E1', 'E2']),
                       dict(selection_evidence_ids=['E1'], context_evidence_ids=[])]:
            value = {**raw, **change}
            self.assertTrue(build(sources, value, events).instructions[0].needs_review)

        swapped = {**raw, 'body_evidence_ids': ['E1'], 'context_evidence_ids': ['E2']}
        repaired = build(sources, swapped, events).instructions[0]
        self.assertFalse(repaired.needs_review)
        self.assertEqual(repaired.text, BODY)
        self.assertEqual(len(repaired.evidence_ids), 2)

    def test_condition_requires_its_own_complete_source(self):
        sources, raw, events = fixture()
        sources['E2'] = replace(sources['E2'], text='소아인 경우 ' + BODY)
        raw.update(text=sources['E2'].text, condition='소아인 경우')
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)
        raw['condition_evidence_ids'] = ['E1']
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)
        raw['condition_evidence_ids'] = ['E2']
        raw['condition'] = '소아가 아닌 경우'
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_null_condition_does_not_hide_conditional_source(self):
        sources, raw, events = fixture()
        raw['condition_evidence_ids'] = ['E2']
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_roles_do_not_license_shortening_cell_or_removing_negation(self):
        sources, raw, events = fixture()
        for text in [BODY + ' 단, 미수납 환자는 접수부터 하세요.', '검사 전에 수납하지 마세요.',
                     ':unselected: ' + BODY, '검사 4시간 전에 수납하세요.']:
            sources['E2'] = replace(sources['E2'], text=text, kind='table_cell')
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, text)

    def test_custom_prediction_is_not_original_instruction_text(self):
        sources, raw, events = fixture()
        sources['E2'] = replace(sources['E2'], kind='custom_field', field_name='instruction',
                                field_value=BODY, confidence=.99)
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_role_union_order_does_not_change_source_reading_order(self):
        sources, raw, events = fixture()
        # OCR order places the condition heading before the body.
        sources = {'E1': sources['E1'], 'E3': item('E3', '소아인 경우', [.1, .2, .8, .24]),
                   'E2': sources['E2']}
        raw.update(condition='소아인 경우', condition_evidence_ids=['E3'],
                   evidence_ids=['E2', 'E1', 'E3'], text='소아인 경우\n' + BODY)
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)

    def test_coalescing_preserves_all_role_references(self):
        first, second = '불편하면 호출벨을 누르시고,', '가능하면 보호자와 오세요.'
        sources = {'E1': item('E1', first + ' ' + second, [.1, .1, .8, .14])}
        raw = [dict(text=text, category='care', applies_to=None, condition=condition,
                    body_evidence_ids=['E1'], condition_evidence_ids=['E1'], context_evidence_ids=[],
                    selection_evidence_ids=[], evidence_ids=['E1'], status='extracted', review_reason=None)
               for text, condition in [(first, '불편하면'), (second, '가능하면')]]
        checker = _Checker(sources)
        merged = checker.coalesce_instructions(raw, [])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]['condition_evidence_ids'], ['E1'])
        self.assertEqual(checker.instruction_texts(merged), [first + ' ' + second])
        self.assertEqual(checker.coalesce_instructions(merged, []), merged)

    def test_linked_selection_must_be_cited_even_when_model_omits_it(self):
        sources, raw, events = fixture()
        sources['E3'] = item('E3', '', [.06, .3, .09, .34], kind='selection_mark',
                            state='selected', selection_confidence=.98)
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)
        raw['selection_evidence_ids'] = ['E3']
        raw['evidence_ids'].append('E3')
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)
        for state, score in [('unselected', .99), ('unknown', .99), ('selected', .75)]:
            sources['E3'] = replace(sources['E3'], state=state, selection_confidence=score)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_other_page_mark_cannot_supply_selection(self):
        sources, raw, events = fixture()
        sources['E3'] = replace(item('E3', '', [.06, .3, .09, .34], kind='selection_mark',
                                    state='selected', selection_confidence=.98), page=2)
        raw.update(selection_evidence_ids=['E3'], evidence_ids=['E1', 'E2', 'E3'])
        self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_verified_location_can_be_context_without_changing_body(self):
        sources, raw, events = fixture()
        sources['E1'] = replace(sources['E1'], text='장소: 본관 2층')
        events[0]['fields'] = {'location': field('본관 2층', '본관 2층', ['E1'])}
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)
        for text in ['장소: 본관 3층', '장소: 본관 2층\n소아만', '본관 2층: 물 금지']:
            sources['E1'] = replace(sources['E1'], text=text)
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review, text)

    def test_uncertain_location_and_other_document_context_stay_unresolved(self):
        for change in [dict(low_confidence_words=['2층']), dict(input_needs_review=True),
                       dict(source_id='another:page:line:E1'), dict(page=2)]:
            sources, raw, events = fixture()
            sources['E1'] = replace(sources['E1'], text='본관 2층', **change)
            events[0]['fields'] = {'location': field('본관 2층', '본관 2층', ['E1'])}
            self.assertTrue(build(sources, raw, events).instructions[0].needs_review)

    def test_legacy_response_keeps_previous_path(self):
        sources, raw, events = fixture()
        for key in ['body_evidence_ids', 'condition_evidence_ids', 'selection_evidence_ids']:
            del raw[key]
        self.assertFalse(build(sources, raw, events).instructions[0].needs_review)

    def test_long_source_is_not_truncated_before_model_reads_exception(self):
        sources, _, _ = fixture()
        text = ('안내 문장입니다. ' * 70) + '단, 소아는 제외합니다.'
        sources['E2'] = replace(sources['E2'], text=text, kind='table_cell')
        self.assertIn(text, render_evidence(sources))

    def test_input_exposes_selection_candidates_on_their_text_line(self):
        sources, _, _ = fixture()
        sources['E3'] = item('E3', '', [.06, .3, .09, .34], kind='selection_mark',
                            state='unselected', selection_confidence=.98)
        text = render_evidence(sources)
        self.assertIn('관련 선택표시 후보 E3', text)
        self.assertNotIn('unselected', text)
        self.assertNotIn('0.98', text)


if __name__ == '__main__':
    unittest.main()
