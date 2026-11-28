import copy
import unittest

from server.tests.test_plans import document, field, model_output, plan_from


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

    def test_single_same_exam_links_in_either_order_without_new_dates(self):
        for pairs in [(appointment(),guide()),(guide(),appointment())]:
            plan=plan_from(*pairs)
            item=plan['instructions'][0]
            self.assertEqual(item['applies_to'],['a1'])
            self.assertFalse(item['needs_review'])
            self.assertIsNone(item['timing'])
            refs={e['id']:e for e in plan['evidence']}
            self.assertIn('MRI 검사 준비 안내',[refs[key]['text'] for key in item['evidence_ids']])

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
            self.assertIsNone(item['applies_to'])
            self.assertTrue(item['needs_review'])

    def test_low_confidence_body_and_title_block_linking(self):
        for line in (2,3):
            doc,out=guide()
            source=doc.pages[0].ocr_input['evidence'][line-1]
            doc.pages[0].ocr_input['quality']['low_confidence_words']=[
                {'text':'MRI' if line==2 else '금식','confidence':.4,'evidence_ids':[source['id']]}]
            item=plan_from(appointment(),(doc,out))['instructions'][0]
            self.assertIsNone(item['applies_to'])
            self.assertTrue(item['needs_review'])

    def test_missing_negation_stays_unsafe(self):
        doc,out=guide(body='검사 전 물을 마시지 마세요.')
        out['instructions'][0]['text']='검사 전 물을 마시세요.'
        self.assertEqual(plan_from(appointment(),(doc,out))['instructions'][0]['review_reason'],'insufficient_evidence')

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
