import copy
from dataclasses import replace
import unittest

from server.tests.test_plans import document, field, model_output, plan_from


def plan_with_images(*pairs):
    from server.services.plan_builder import build_plan
    from server.tests.test_plans import result
    results = [result(doc, output) for doc, output in pairs]
    for value in results:
        value.image_pages = [1]
    return build_plan('visual-links', results, [1] * len(results), [['page']] * len(results)).model_dump(mode='json')


def appointment(name='MRI', doc_id='appointment'):
    lines=['가상병원','예약일: 2026년 12월 10일',name,'장소: 본관 2층']
    out=model_output(doc_type='exam_appointment',hospital=field('가상병원','가상병원',['E1']),
                     instructions=[],contacts=[])
    out['events']=[{'event_id':'a1','kind':'exam','fields':{
        'date':field('2026-12-10','2026년 12월 10일',['E2']),
        'exam_name':field(name,name,['E3'])},'times':[]}]
    return document(doc_id,lines),out


def guide(name='MRI', body='검사 4시간 전부터 금식하세요.', reason='unclear_event_link'):
    lines=['가상병원',f'{name} 검사 준비 안내',body]
    out=model_output(doc_type='preparation_guide',hospital=field('가상병원','가상병원',['E1']),events=[],contacts=[],
        instructions=[{'category':'fasting','text':body,'condition':None,'applies_to':None,
                       'evidence_ids':['E3'],'status':'needs_review','review_reason':reason}])
    return document('guide',lines),out


class InstructionLinkingTests(unittest.TestCase):
    def test_distinct_sections_link_to_their_own_exam(self):
        doc,out=guide()
        ev=doc.pages[0].ocr_input['evidence'];prefix=ev[0]['id'].rsplit(':line:',1)[0]
        ev.extend([{**ev[1],'id':prefix+':line:4','text':'CT 검사 준비 안내','bbox':[.1,.6,.5,.65]},
                   {**ev[2],'id':prefix+':line:5','text':'검사 6시간 전부터 금식하세요.','bbox':[.1,.7,.8,.75]}])
        out['instructions'].append({**out['instructions'][0],'text':'검사 6시간 전부터 금식하세요.','evidence_ids':['E5']})
        items=plan_from(appointment(),appointment('CT','ct'),(doc,out))['instructions']
        self.assertEqual([i['applies_to'] for i in items],[['a1'],['a2']])

    def test_crossing_section_boundary_does_not_assign_one_exam(self):
        doc,out=guide()
        ev=doc.pages[0].ocr_input['evidence'];prefix=ev[0]['id'].rsplit(':line:',1)[0]
        ev[2]['bbox']=[.1,.3,.8,.8]
        ev.append({**ev[1],'id':prefix+':line:4','text':'CT 검사 준비 안내','bbox':[.1,.6,.5,.65]})
        self.assertIsNone(plan_from(appointment(),appointment('CT','ct'),(doc,out))['instructions'][0]['applies_to'])

    def test_day_period_condition_links_only_to_a_confirmed_matching_time(self):
        for start,review,expected in [('14:00',False,['a1']),('09:00',False,None),('14:00',True,None)]:
            doc,out=appointment()
            ev=doc.pages[0].ocr_input['evidence']
            ev.append({**ev[2],'id':ev[2]['id']+'-time','text':start,'bbox':[.1,.45,.5,.49]})
            out['events'][0]['times']=[{'kind':'appointment','start':start,'end':None,'raw_text':start,
                'evidence_ids':['E5'],'status':'needs_review' if review else 'extracted',
                'review_reason':'ambiguous' if review else None}]
            body='오후 검사인 경우 금식하세요.'
            item=plan_from((doc,out),guide(body=body))['instructions'][0]
            self.assertEqual(item['applies_to'],expected)
            self.assertEqual(item['text'],body)

    def test_relative_days_are_preserved_without_computing_a_date(self):
        body='검사 3일 전부터 씨 있는 과일을 드시지 마십시오.'
        item=plan_from(appointment(),guide(body=body))['instructions'][0]
        self.assertEqual(item['applies_to'],['a1'])
        self.assertEqual(item['text'],body)
        self.assertIsNone(item['timing'])

    def test_unlabeled_calendar_day_cannot_be_assumed_to_be_exam_day(self):
        for body in ['12월 9일부터 금식하세요.', '2026-12-09부터 금식하세요.', '12/09부터 금식하세요.']:
            item = plan_from(appointment(), guide(body=body))['instructions'][0]
            self.assertIsNone(item['applies_to'], body)
            self.assertEqual(item['text'], body)

    def test_uncertain_day_period_cannot_choose_an_appointment(self):
        doc, out = appointment()
        ev = doc.pages[0].ocr_input['evidence']
        ev.append({**ev[2], 'id': 'time', 'text': '14:00'})
        out['events'][0]['times'] = [dict(kind='appointment', start='14:00', end=None,
                                        raw_text='14:00', evidence_ids=['E5'], status='extracted', review_reason=None)]
        prep, raw = guide(body='오후 검사인 경우 금식하세요.')
        source = prep.pages[0].ocr_input['evidence'][2]
        prep.pages[0].ocr_input['quality']['low_confidence_words'] = [
            dict(text='오후', confidence=.3, evidence_ids=[source['id']])]
        item = plan_from((doc, out), (prep, raw))['instructions'][0]
        self.assertIsNone(item['applies_to'])
        self.assertTrue(item['needs_review'])

    def test_single_same_exam_links_in_either_order_without_new_dates(self):
        for pairs in [(appointment(),guide()),(guide(),appointment())]:
            plan=plan_from(*pairs)
            item=plan['instructions'][0]
            self.assertEqual(item['applies_to'],['a1'])
            self.assertFalse(item['needs_review'])
            self.assertIsNone(item['timing'])
            refs={e['id']:e for e in plan['evidence']}
            self.assertIn('MRI 검사 준비 안내',[refs[key]['text'] for key in item['evidence_ids']])

    def test_unlinked_guide_preserves_its_declared_heading_before_linking(self):
        doc, out = guide(body='당뇨가 있는 경우 병원에 문의하세요.')
        raw = out['instructions'][0]
        raw.update(body_evidence_ids=['E3'], condition_evidence_ids=['E3'],
                   context_evidence_ids=['E2'], selection_evidence_ids=[],
                   evidence_ids=['E2','E3'], condition='당뇨가 있는 경우')
        for pairs in [((doc,out),), (appointment(),(doc,out))]:
            item = plan_from(*pairs)['instructions'][0]
            self.assertEqual(item['text'], 'MRI 검사 준비 안내\n당뇨가 있는 경우 병원에 문의하세요.')
            self.assertEqual(item['condition'], '당뇨가 있는 경우')
            self.assertEqual(item['applies_to'], ['a1'] if len(pairs) == 2 else None)
            self.assertEqual(item['needs_review'], len(pairs) == 1)
            self.assertEqual(item['review_reason'], None if len(pairs) == 2 else 'unclear_event_link')

    def test_unlinked_context_cannot_hide_an_instruction_or_other_section(self):
        for heading, box, page in [
            ('금식이 필요하지 않습니다.', [.1,.2,.5,.24], 1),
            ('MRI 검사 준비 안내', [.6,.2,.9,.24], 1),
            ('MRI 검사 준비 안내', [.1,.2,.5,.24], 2),
            ('MRI 검사 준비 안내 (당뇨 환자만)', [.1,.2,.5,.24], 1),
        ]:
            doc, out = guide()
            doc.pages[0].ocr_input['evidence'][1].update(text=heading, bbox=box, page=page)
            out['instructions'][0].update(body_evidence_ids=['E3'], condition_evidence_ids=[],
                context_evidence_ids=['E2'], selection_evidence_ids=[], evidence_ids=['E2','E3'])
            if page == 2:
                from server.services.plan_builder import build_plan
                from server.tests.test_plans import result
                value = result(doc, out)
                value.evidence['E2'] = replace(value.evidence['E2'], page=2)
                plan = build_plan('page-boundary', [result(*appointment()), value], [1,2], [['a'],['g1','g2']])
                item = plan.model_dump(mode='json')['instructions'][0]
            else:
                item = plan_from(appointment(),(doc,out))['instructions'][0]
            self.assertTrue(item['needs_review'], (heading,box,page))

    def test_two_different_guides_link_per_item(self):
        second_doc,second_out=guide('CT')
        second_doc.document_id='ct_guide'
        plan=plan_from(appointment(),appointment('CT','ct'),guide(),(second_doc,second_out))
        self.assertEqual([i['applies_to'] for i in plan['instructions']],[['a1'],['a2']])

    def test_repeated_exam_generic_guide_and_different_exam_stay_unlinked(self):
        cases=[(appointment(),appointment(doc_id='another'),guide()),
               (appointment(),guide('검사')),(appointment('조영 MRI'),guide()),(appointment(),guide('CT'))]
        for pairs in cases:
            item=plan_from(*pairs)['instructions'][0]
            self.assertIsNone(item['applies_to'])

    def test_content_errors_cannot_be_cleared_by_linking(self):
        for reason in ('ambiguous','illegible','conflict','insufficient_evidence'):
            item=plan_from(appointment(),guide(reason=reason))['instructions'][0]
            self.assertEqual(item['applies_to'], ['a1'])
            self.assertTrue(item['needs_review'])
            self.assertEqual(item['review_reason'], reason)

    def test_low_confidence_body_keeps_review_but_uncertain_title_blocks_linking(self):
        for line in (2,3):
            doc,out=guide()
            source=doc.pages[0].ocr_input['evidence'][line-1]
            doc.pages[0].ocr_input['quality']['low_confidence_words']=[
                {'text':'MRI' if line==2 else '금식','confidence':.4,'evidence_ids':[source['id']]}]
            item=plan_from(appointment(),(doc,out))['instructions'][0]
            self.assertEqual(item['applies_to'], None if line == 2 else ['a1'])
            self.assertTrue(item['needs_review'])

    def test_missing_negation_stays_unsafe(self):
        doc,out=guide(body='검사 전 물을 마시지 마세요.')
        out['instructions'][0]['text']='검사 전 물을 마시세요.'
        item = plan_from(appointment(),(doc,out))['instructions'][0]
        self.assertEqual(item['review_reason'], 'insufficient_evidence')
        self.assertEqual(item['applies_to'], ['a1'])

    def test_patient_conditions_do_not_prevent_a_known_exam_target(self):
        for body in ['당뇨가 있는 경우 병원에 문의하세요.',
                     '약을 복용하지 않는 경우에도 안내문을 가져오세요.',
                     '진료의뢰서 또는 검사 결과지를 가져오세요.',
                     '검사 3일 전부터 씨 있는 과일을 드시지 마십시오.']:
            item = plan_from(appointment(), guide(body=body))['instructions'][0]
            self.assertEqual(item['applies_to'], ['a1'], body)
            self.assertFalse(item['needs_review'], body)
            self.assertEqual(item['text'], body)

    def test_condition_and_negation_cannot_be_removed_during_linking(self):
        for original, altered in [('당뇨가 있는 경우 병원에 문의하세요.', '병원에 문의하세요.'),
                                  ('금식이 필요하지 않습니다.', '금식이 필요합니다.')]:
            doc, out = guide(body=original)
            out['instructions'][0]['text'] = altered
            item = plan_from(appointment(), (doc, out))['instructions'][0]
            self.assertEqual(item['applies_to'], ['a1'])
            self.assertTrue(item['needs_review'])

    def test_explicit_exclusion_cannot_be_attached_to_excluded_exam(self):
        for body in ['MRI가 아닌 경우 금식하세요.', 'MRI 검사 제외 대상자는 안내문을 가져오세요.',
                     'MRI를 제외한 검사는 안내문을 가져오세요.', 'MRI가 아니라 CT 검사 전 금식하세요.',
                     'MRI 말고 CT 검사 전 안내문을 가져오세요.']:
            self.assertIsNone(plan_from(appointment(), guide(body=body))['instructions'][0]['applies_to'])

    def test_date_disambiguates_repeated_exam_without_changing_either_reservation(self):
        first = appointment()
        doc, out = appointment(doc_id='later')
        doc.pages[0].ocr_input['evidence'][1]['text'] = '예약일: 2026년 12월 11일'
        out['events'][0]['fields']['date'] = field('2026-12-11', '2026년 12월 11일', ['E2'])
        prep, raw = guide()
        ev = prep.pages[0].ocr_input['evidence']
        ev.append({**ev[1], 'id': 'date', 'text': '검사일: 2026년 12월 11일', 'bbox': [.1,.26,.8,.29]})
        plan = plan_from(first, (doc, out), (prep, raw))
        self.assertEqual(plan['instructions'][0]['applies_to'], ['a2'])
        self.assertEqual([e['fields']['date']['value'] for e in plan['events']], ['2026-12-10', '2026-12-11'])

    def test_vision_selection_drives_linking_and_keeps_ambiguity(self):
        for state, expected in [('selected', ['a1']), ('unselected', None), ('unclear', None)]:
            doc, out = guide()
            ev = doc.pages[0].ocr_input['evidence']
            mark = {'id': 'mark', 'kind': 'selection_mark', 'page': 1, 'text': '',
                    'bbox': [.05,.2,.09,.24], 'style_hints': []}
            ev.append(mark)
            doc.pages[0].ocr_input['selection_marks'] = [{'evidence_id': 'mark', 'state': 'unselected', 'confidence': .4}]
            out['selections'] = [dict(id='S1', role='choice', state=state, target_text='MRI 검사 준비 안내',
                                     evidence_ids=['E2'], group_id='exam', cardinality='single')]
            out['instructions'][0]['selection_ids'] = []
            out['hospital']['selection_ids'] = []
            item = plan_with_images(appointment(), (doc, out))['instructions'][0]
            self.assertEqual(item['applies_to'], expected, state)

    def test_vision_emphasis_does_not_block_linking(self):
        doc, out = guide()
        out['selections'] = [dict(id='S1', role='emphasis', state='not_applicable', target_text='MRI 검사 준비 안내',
                                 evidence_ids=['E2'], group_id=None, cardinality='none')]
        out['instructions'][0]['selection_ids'] = []
        out['hospital']['selection_ids'] = []
        self.assertEqual(plan_with_images(appointment(), (doc, out))['instructions'][0]['applies_to'], ['a1'])

    def test_multiple_titles_and_conditional_choices_are_not_guessed(self):
        doc,out=guide()
        other=copy.deepcopy(doc.pages[0].ocr_input['evidence'][1])
        other.update(id='other',text='CT 검사 준비 안내',bbox=[.1,.25,.5,.29])
        doc.pages[0].ocr_input['evidence'].append(other)
        self.assertIsNone(plan_from(appointment(),(doc,out))['instructions'][0]['applies_to'])
        self.assertIsNone(plan_from(appointment(),guide(body='오전 검사인 경우 금식하세요.'))['instructions'][0]['applies_to'])

    def test_existing_explicit_link_is_preserved(self):
        doc,out=appointment()
        doc.pages[0].ocr_input['evidence'].append({'id':'prep','kind':'line','page':1,
            'text':'신분증을 가져오세요.','bbox':[.1,.5,.8,.55],'style_hints':[]})
        out['instructions']=[{'category':'bring','text':'신분증을 가져오세요.','condition':None,'applies_to':['a1'],
                             'evidence_ids':['E5'],'status':'extracted','review_reason':None}]
        self.assertEqual(plan_from((doc,out))['instructions'][0]['applies_to'],['a1'])

    def test_title_with_selection_or_conflicting_date_cannot_assign_a_target(self):
        doc,out=guide()
        ev=doc.pages[0].ocr_input['evidence']
        mark={'id':ev[1]['id'].rsplit(':line:',1)[0]+':mark:1','kind':'selection_mark',
              'page':1,'text':'','bbox':[.05,.2,.09,.24],'style_hints':[]}
        ev.append(mark)
        doc.pages[0].ocr_input['selection_marks']=[{'evidence_id':mark['id'],'state':'unselected','confidence':.99}]
        self.assertIsNone(plan_from(appointment(),(doc,out))['instructions'][0]['applies_to'])
        doc,out=guide()
        ev=doc.pages[0].ocr_input['evidence']
        ev.append({**ev[1],'id':'date','text':'검사일: 2026년 12월 11일'})
        self.assertIsNone(plan_from(appointment(),(doc,out))['instructions'][0]['applies_to'])

    def test_body_and_title_disagree_without_silently_picking_one(self):
        item=plan_from(appointment(),appointment('CT','ct'),
                       guide(body='CT 검사 전 금식하세요.'))['instructions'][0]
        self.assertIsNone(item['applies_to'])

    def test_guide_link_state_does_not_prevent_safe_paragraph_splitting(self):
        doc,out=guide(body='금식하세요. 물은 마시지 마세요.')
        first=out['instructions'][0]
        first.update(text='금식하세요.')
        out['instructions'].append({**first,'text':'물은 마시지 마세요.'})
        items=plan_from(appointment(),(doc,out))['instructions']
        self.assertTrue(all(i['applies_to']==['a1'] for i in items))
        self.assertIn('물은 마시지 마세요.', ' '.join(i['text'] for i in items))
