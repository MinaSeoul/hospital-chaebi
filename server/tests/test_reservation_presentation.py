from copy import deepcopy
from dataclasses import replace
import unittest

from server.services.instruction_presentation import audience_condition, distinct_instructions
from server.services.event_validation import explicit_schedule_row
from server.services.evidence_text import TablePosition, exam_context_groups
from server.services.interpretation_validation import EvidenceContext, check_time
from server.tests.test_evidence_text import item
from server.tests.test_event_roles import event, make_plan


class ReservationPresentationTests(unittest.TestCase):
    def test_date_only_exam_rows_keep_individual_evidence_and_instructions(self):
        evidence = {
            'E1': item('E1', '2028-03-02', [.1,.2,.3,.25]),
            'E2': item('E2', 'CBC', [.4,.2,.6,.25]),
            'E3': item('E3', 'LDL', [.4,.3,.6,.35]),
            'E4': item('E4', 'MRI', [.4,.4,.6,.45]),
            'E5': item('E5', '12시간 공복 후 채혈', [.7,.3,.95,.35]),
            'E6': item('E6', '채혈실 운영시간 08:00~17:00', [.1,.7,.8,.75]),
        }
        events = [event(name, kind='exam', name=name, name_ref=ref)
                  for name, ref in [('CBC','E2'), ('LDL','E3'), ('MRI','E4')]]
        guide = dict(category='fasting', text='12시간 공복 후 채혈', condition=None,
                     applies_to=['LDL'], evidence_ids=['E5'], status='extracted', review_reason=None)
        result = make_plan(evidence, events, [guide])
        self.assertEqual(len(result['events']), 3)
        for actual in result['events']:
            self.assertEqual(actual['fields']['date']['value'], '2028-03-02')
            self.assertFalse(actual['fields']['date']['needs_review'])
            self.assertEqual(actual['times'], [])
        self.assertEqual(result['instructions'][0]['applies_to'], ['a2'])
        self.assertEqual([e['fields']['exam_name']['value'] for e in result['events']], ['CBC','LDL','MRI'])

    def test_actual_undated_exam_is_not_replaced_by_current_visit_date(self):
        evidence = {'E1': item('E1','진료일: 2028-03-02',[.1,.1,.7,.15]),
                    'E2': item('E2','MRI 검사 예약',[.1,.3,.7,.35]),
                    'E3': item('E3','외래 검사 안내',[.1,.02,.7,.06])}
        result = make_plan(evidence, [event('exam', kind='exam', date=None, name='MRI')])
        self.assertEqual(len(result['events']), 1)
        self.assertIsNone(result['events'][0]['fields']['date']['value'])
        self.assertTrue(result['events'][0]['fields']['date']['needs_review'])
        self.assertEqual(result['events'][0]['times'], [])

    def test_general_preparation_keeps_instruction_without_inventing_booking(self):
        from server.services.plan_builder import build_plan
        from server.services.vision import VisionResult
        from server.tests.test_plans import model_output
        evidence = {'E1': item('E1','MRI 검사 안내',[.1,.1,.7,.15]),
                    'E2': item('E2','예약증을 지참하세요.',[.1,.3,.8,.35]),
                    'E3': item('E3','운영시간 08:00~17:00',[.1,.6,.7,.65])}
        guide = dict(category='bring', text='예약증을 지참하세요.', condition=None,
                     applies_to=None, evidence_ids=['E2'], status='extracted', review_reason=None)
        output = model_output(doc_type='preparation_guide', events=[], instructions=[guide], contacts=[])
        result = build_plan('guide', [VisionResult('doc',output,evidence)], [1], [['page']])
        self.assertEqual(result.events, [])
        self.assertEqual(len(result.instructions), 1)
        self.assertIsNone(result.instructions[0].applies_to)

    def test_wrapped_exam_context_is_a_complete_verified_component(self):
        evidence = {'E1':item('E1','위내시경,',[.1,.1,.5,.15]),
                    'E2':item('E2','복부초음파',[.1,.16,.5,.21])}
        groups = exam_context_groups(evidence,['E1','E2'],'위내시경, 복부초음파',.8,
                                     quote='위내시경,\n복부초음파')
        self.assertIn(frozenset(['E2']),groups)
        for source in ['복부초음파 소아 제외', '복부', '오전 복부초음파']:
            changed={**evidence,'E2':replace(evidence['E2'],text=source)}
            self.assertNotIn(frozenset(['E2']),exam_context_groups(
                changed,['E1','E2'],'위내시경, 복부초음파',.8,quote='위내시경,\n복부초음파'))

    def test_list_marker_on_wrapped_reservation_does_not_taint_date_and_instruction(self):
        from server.tests.test_plans import field
        evidence = {'E1':item('E1','■예약일: 2026년 03월 14일 07시',[.1,.1,.8,.15]),
                    'E2':item('E2','30분',[.1,.16,.3,.20]),
                    'E3':item('E3','예약증을 지참하세요.',[.1,.3,.8,.35])}
        obs=dict(id='S1',role='list_marker',state='not_applicable',
                 target_text='예약일: 2026년 03월 14일 07시\n30분',evidence_ids=['E1','E2'],
                 group_id=None,cardinality='none')
        checker=EvidenceContext(evidence,selections=[obs],image_pages=[1])
        appointment=dict(event_id='a',kind='exam',fields={
            'date':dict(field('2026-03-14','2026년 03월 14일',['E1']),selection_ids=['S1'])},
            times=[dict(kind='appointment',start='07:30',end=None,raw_text='07시 30분',
                        evidence_ids=['E1','E2'],status='extracted',review_reason=None,selection_ids=['S1'])])
        raw=dict(text='예약증을 지참하세요.',applies_to=['a'],evidence_ids=['E1','E2','E3'],
                 context_evidence_ids=['E1','E2'],body_evidence_ids=['E3'],condition=None,
                 condition_evidence_ids=[],selection_evidence_ids=[],selection_ids=[],status='extracted')
        self.assertEqual(checker.instruction_texts([raw],[appointment]),[raw['text']])
        evidence['E2']=replace(evidence['E2'],text='30분 소아 제외')
        checker=EvidenceContext(evidence,selections=[obs],image_pages=[1])
        self.assertEqual(checker.instruction_texts([raw],[appointment]),[None])

    def test_recommendation_stays_in_body_not_audience_chip(self):
        self.assertIsNone(audience_condition('가능하면', '가능하면 보호자를 동반하세요.'))
        self.assertEqual(audience_condition('검사 중 불편하면 / 가능하면',
                                          '검사 중 불편하면 호출하세요. 가능하면 보호자를 동반하세요.'), '검사 중 불편하면')
        self.assertEqual(audience_condition('오전 검사; 소아 제외', '오전 검사; 소아 제외'), '오전 검사; 소아 제외')
        for condition in ['당뇨가 있는 경우', '가능하면 오전 검사 대상자', '복용하지 않는 경우']:
            self.assertEqual(audience_condition(condition, condition + ' 문의하세요.'), condition)

    def test_duplicate_card_keeps_specific_category_and_review(self):
        original = dict(instruction_id='i1', text='2시간 전 도착하세요.', condition=None,
                        applies_to=['a1'], evidence_ids=['E1'], category='caution', timing=None,
                        confidence=.9, status='extracted', needs_review=False, review_reason=None)
        second = dict(original, instruction_id='i2', category='arrival', needs_review=True,
                      status='needs_review', review_reason='low_confidence', confidence=.6)
        rows = distinct_instructions([deepcopy(original), second])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['category'], 'arrival')
        self.assertTrue(rows[0]['needs_review'])
        for change in [dict(applies_to=['a2']), dict(evidence_ids=['E2']), dict(condition='오전 검사')]:
            self.assertEqual(len(distinct_instructions([deepcopy(original), dict(second, **change)])), 2)

    def test_repeated_same_source_event_is_one_and_links_follow_it(self):
        evidence = {'E1':item('E1','2028-03-02',[.1,.2,.4,.25]),
                    'E2':item('E2','MRI',[.5,.2,.8,.25]),
                    'E3':item('E3','예약증 지참',[.1,.4,.7,.45])}
        a = event('first',kind='exam',name='MRI')
        b = deepcopy(a); b['event_id'] = 'second'
        guide = dict(category='bring',text='예약증 지참',condition=None,applies_to=['second'],
                     evidence_ids=['E3'],status='extracted',review_reason=None)
        result = make_plan(evidence,[a,b],[guide])
        self.assertEqual(len(result['events']),1)
        self.assertEqual(result['instructions'][0]['applies_to'],[result['events'][0]['event_id']])
        guide['applies_to'] = ['first', 'second']
        self.assertEqual(make_plan(evidence,[a,b],[guide])['instructions'][0]['applies_to'], ['a1'])
        for change in [dict(date=None), dict(name=None)]:
            unknown = event('first',kind='exam',name='MRI',**change) if 'name' not in change else event('first',kind='exam',**change)
            other = deepcopy(unknown); other['event_id'] = 'second'
            self.assertEqual(len(make_plan(evidence,[unknown,other])['events']),2)
        evidence['E4']=item('E4','MRI',[.5,.6,.8,.65])
        b['fields']['exam_name']['evidence_ids']=['E4']
        self.assertEqual(len(make_plan(evidence,[a,b])['events']),2)

    def test_zero_padded_clock_needs_dated_reservation_context(self):
        clock = dict(kind='appointment',start='07:30',end=None,raw_text='07시 30분',
                     evidence_ids=['E1','E2'],status='extracted',review_reason=None)
        evidence = {'E1':item('E1','예약일: 2026년 03월 14일 07시',[.1,.1,.8,.15]),
                    'E2':item('E2','30분',[.1,.16,.3,.20])}
        self.assertFalse(check_time(EvidenceContext(evidence),clock)['needs_review'])
        for source in ['시간: 07시', '약 07시', '소요시간: 07시', '예약일: 2026년 03월 14일 오후 07시']:
            bad={**evidence,'E1':replace(evidence['E1'],text=source)}
            self.assertTrue(check_time(EvidenceContext(bad),clock)['needs_review'])
        bad={**evidence,'E2':replace(evidence['E2'],page=2)}
        self.assertTrue(check_time(EvidenceContext(bad),clock)['needs_review'])
        for change in [dict(handwritten=True), dict(bbox=[.6,.16,.8,.2])]:
            bad={**evidence,'E2':replace(evidence['E2'],**change)}
            self.assertTrue(check_time(EvidenceContext(bad),clock)['needs_review'])
        low={**evidence,'E2':replace(evidence['E2'],low_confidence_words=['30'])}
        self.assertTrue(check_time(EvidenceContext(low),clock)['needs_review'])

    def test_schedule_row_does_not_need_checkbox_but_cross_row_does(self):
        evidence = {}
        for key,text,column,row in [('E1','날짜',0,0),('E2','항목',1,0),
                                     ('E3','2028-03-02',0,1),('E4','MRI',1,1)]:
            evidence[key]=replace(item(key,text,[.1+column*.4,.1+row*.15,.4+column*.4,.2+row*.15]),
                kind='table_cell',table_position=TablePosition('t','columnHeader' if row==0 else None,row,column))
        raw=event('a',kind='exam',date_ref='E3',name='MRI',name_ref='E4')
        self.assertTrue(explicit_schedule_row(evidence,raw,None))
        low={**evidence,'E1':replace(evidence['E1'],low_confidence_words=['날짜'])}
        self.assertFalse(explicit_schedule_row(low,raw,None))
        from types import SimpleNamespace
        choices=SimpleNamespace(enabled=True,items={'S1': {'role':'choice','evidence_ids':['E4']}})
        self.assertFalse(explicit_schedule_row(evidence,raw,choices))
        evidence['E4']=replace(evidence['E4'],table_position=TablePosition('t',None,2,1))
        self.assertFalse(explicit_schedule_row(evidence,raw,None))
