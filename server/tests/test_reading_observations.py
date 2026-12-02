from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import httpx
from openai import APIConnectionError, APIError, APITimeoutError

from server.services import visual_reading as reading
from server.services.event_validation import grounded_event_references
from server.services.evidence_text import exam_context_groups, location_context_groups
from server.services.interpretation_validation import EvidenceContext
from server.services.plan_builder import build_plan
from server.services.reading_validation import ReadingValidator
from server.services.validation_result import ReviewDecision
from server.services.vision import VisionResult
from server.tests.test_evidence_text import item
from server.tests.test_instruction_stages import fixture as instructions
from server.tests.test_plans import model_output
from server.tests.test_visual_reading import fixture, transcript


class ReadingObservationTests(unittest.TestCase):
    def test_clear_quote_can_be_confirmed_when_another_part_of_the_line_disagrees(self):
        source = item('E1', '장소: 본관 영상의학과, 전화 02-1234-5678', [.1,.2,.9,.25],
                      low_confidence_words=['영상의학과'])
        evidence = {'E1': source}
        reading.apply_transcripts(evidence, [source], transcript(evidence, text=source.text.replace('5678', '5679')))
        self.assertTrue(reading.confirms_quote(source, '본관 영상의학과'))
        self.assertFalse(reading.confirms_quote(source, source.text, require_all=True))
        decision = ReviewDecision('extracted', None)
        ReadingValidator(evidence).apply_score(decision, ['E1'], 'location', '본관 영상의학과', '본관 영상의학과')
        self.assertEqual(decision.status, 'extracted')
        contact = ReviewDecision('extracted', None)
        ReadingValidator(evidence).apply_text(contact, ['E1'], '02-1234-5678')
        self.assertEqual(contact.reason, 'conflict')
        self.assertEqual(source.low_confidence_words, ['영상의학과'])

    def test_partial_confirmation_cannot_remove_added_condition_or_negation(self):
        for before, after, quote in [('MRI 예약', '뇌 MRI 예약', 'MRI'),
                                      ('약을 복용하세요.', '약을 복용하지 마세요.', '약을 복용하세요.'),
                                      ('8시간 전 금식', '6시간 전 금식', '8시간 전'),
                                      ('장소 본관, 장소 본관', '장소 본관, 장소 별관', '장소 본관')]:
            source = item('E1', before, [.1,.2,.9,.25])
            evidence = {'E1':source}
            reading.apply_transcripts(evidence, [source], transcript(evidence, text=after))
            self.assertFalse(reading.confirms_quote(source, quote))

    def test_invalid_transcripts_do_not_mutate_evidence(self):
        for status,text in [('clear',''),('clear',' '*3),('clear','x'*513),
                            ('uncertain',None),({},'MRI'),(None,'MRI')]:
            result,_=fixture();before=deepcopy(result.evidence)
            self.assertEqual(reading.apply_transcripts(result.evidence,list(result.evidence.values()),
                             {'lines':[dict(id='E1',text=text,status=status)]}),0)
            self.assertEqual(result.evidence,before)

    def test_disagreement_is_preserved_without_overwriting_ocr(self):
        result,_=fixture()
        source=result.evidence['E1']
        original=source.text
        changed=original.replace('4시간','3시간')
        self.assertEqual(reading.apply_transcripts(result.evidence,[source],transcript(result.evidence,text=changed)),0)
        self.assertEqual(source.text,original)
        self.assertEqual(reading.observation(source)['transcript'],changed)
        self.assertFalse(reading.confirmed(source))
        self.assertTrue(reading.disagreement_affects(source,original))
        source.bbox[0]=.09
        self.assertIsNone(reading.observation(source))

    def test_only_the_quoted_region_gets_a_disagreement(self):
        source=item('E1','검사 4시간 전 금식. 장소는 본관 2층.',[.1,.2,.9,.25])
        evidence={'E1':source}
        reading.apply_transcripts(evidence,[source],transcript(evidence,text=source.text.replace('2층','3층')))
        self.assertFalse(reading.disagreement_affects(source,'검사 4시간 전 금식.'))
        self.assertTrue(reading.disagreement_affects(source,'본관 2층'))
        for before,after in [('MRI','뇌 MRI'),('복용하세요','복용하지 마세요'),('4시간 전','4시간 후')]:
            source=item('E1',before,[.1,.2,.9,.25]); evidence={'E1':source}
            reading.apply_transcripts(evidence,[source],transcript(evidence,text=after))
            self.assertTrue(reading.disagreement_affects(source,before))

    def test_high_ocr_score_does_not_override_a_new_disagreement(self):
        result,_=fixture()
        source=result.evidence['E1'];source.low_confidence_words=[]
        reading.apply_transcripts(result.evidence,[source],transcript(result.evidence,text=source.text.replace('4','3')))
        decision=ReviewDecision('extracted',None)
        ReadingValidator(result.evidence).apply_text(decision,['E1'],source.text)
        self.assertEqual(decision.reason,'conflict')
        self.assertIn('reading_disagreement',[issue.code for issue in decision.issues])
        for reason in ['conflict','incomplete','ambiguous']:
            decision=ReviewDecision('needs_review',reason)
            ReadingValidator(result.evidence).apply_text(decision,['E1'],source.text)
            self.assertEqual(decision.reason,reason)

    def test_uncertain_blank_reading_is_not_disagreement_or_confirmation(self):
        result,_=fixture();source=result.evidence['E1']
        reading.apply_transcripts(result.evidence,[source],transcript(result.evidence,status='uncertain',text=''))
        self.assertEqual(reading.observation(source)['status'],'uncertain')
        self.assertFalse(reading.confirmed(source))
        self.assertFalse(reading.disagreement_affects(source,source.text))

    def test_cache_roundtrip_preserves_disagreement_and_rejects_changed_source(self):
        from server.services import vision_cache
        from server.tests.storage_fakes import MemoryContainer
        result,document=fixture();source=result.evidence['E1']
        fresh=deepcopy(result.evidence)
        reading.apply_transcripts(result.evidence,[source],transcript(result.evidence,text=source.text.replace('4','3')))
        with patch.object(vision_cache,'_container',return_value=MemoryContainer()), \
             patch.object(vision_cache,'deployment_name',return_value='offline'), \
             patch.object(vision_cache,'collect_evidence',side_effect=lambda _:deepcopy(fresh)):
            self.assertTrue(vision_cache.save_cached_result(document,result))
            cached=vision_cache.load_cached_result(document)
            self.assertTrue(reading.disagreement_affects(cached.evidence['E1'],source.text))
            for change in [dict(text='changed'),dict(page=2),dict(source_id='other'),
                           dict(bbox=[0,0,1,1]),dict(handwritten=True),dict(input_needs_review=True)]:
                fresh['E1']=replace(source,**change)
                cached=vision_cache.load_cached_result(document)
                if cached is not None:
                    self.assertIsNone(cached.evidence['E1'].reading_observation,change)

    def test_stale_confirmation_cannot_override_disagreement(self):
        result,_=fixture();source=result.evidence['E1']
        reading.apply_transcripts(result.evidence,[source],transcript(result.evidence))
        record=reading.export_readings(result.evidence)
        record['reading_observations']['E1']['transcript']=source.text.replace('4','3')
        reading.restore_readings(result.evidence,record)
        self.assertFalse(reading.confirmed(source))
        self.assertTrue(reading.disagreement_affects(source,source.text))

    def test_disputed_high_score_body_is_selected_without_unrelated_context(self):
        result,document=fixture();source=result.evidence['E1'];source.low_confidence_words=[]
        result.evidence['E2']=replace(source,short_id='E2',text='MRI')
        result.output={'instructions':[dict(text=source.text,status='needs_review',review_reason='conflict',
                       evidence_ids=['E1','E2'],body_evidence_ids=['E1'],context_evidence_ids=['E2'])]}
        self.assertEqual([x.short_id for x in reading.candidates(result,document)],['E1'])

    def test_crop_padding_stops_before_neighbor_columns(self):
        source=item('E1','MRI',[.2,.2,.6,.25])
        left=item('L','검사명',[.1,.2,.19,.25]);right=item('R','준비사항',[.61,.2,.9,.25])
        box=reading.crop_box(source,[left,right])
        self.assertAlmostEqual(box[0],.195)
        self.assertAlmostEqual(box[2],.605)
        self.assertLess(reading.crop_box(source)[0],box[0])
        self.assertEqual(reading.crop_box(source,[replace(left,page=2)]),reading.crop_box(source))
        self.assertEqual(source.bbox,[.2,.2,.6,.25])

    def test_malformed_response_does_not_report_success(self):
        result,document=fixture()
        response=SimpleNamespace(usage=None,choices=[SimpleNamespace(finish_reason='stop',message=SimpleNamespace(
                refusal=None,content='{"lines":[]}'))])
        client=SimpleNamespace()
        client.with_options=lambda **_:client
        client.chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_:response))
        report=reading.confirm_reading(result,document,client,'offline',timeout=10)
        self.assertEqual(report['status'],'unavailable')
        self.assertEqual(report['failure_reason'],'invalid_response')

    def test_provider_failures_do_not_change_values_or_retry(self):
        request=httpx.Request('POST','https://example.invalid/read')
        for error,reason in [(APITimeoutError(request),'timeout'),
                             (APIConnectionError(request=request),'connection'),
                             (APIError('upstream',request,body=None),'provider_error')]:
            result,document=fixture()
            before=deepcopy(result)
            calls=[]
            def fail(**kwargs):
                calls.append(kwargs)
                raise error
            client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fail)))
            options=[]
            client.with_options=lambda **kwargs:options.append(kwargs) or client
            report=reading.confirm_reading(result,document,client,'offline',timeout=50)
            self.assertEqual(report['failure_reason'],reason)
            self.assertEqual(report['status'],'unavailable')
            self.assertEqual(result,before)
            self.assertEqual(len(calls),1)
            self.assertEqual(options,[dict(timeout=reading.MAX_SECONDS,max_retries=0)])

    def test_refused_or_truncated_response_is_not_confirmation(self):
        for finish,refusal,reason in [('length',None,'response_incomplete'),('stop','declined','refused')]:
            result,document=fixture()
            response=SimpleNamespace(usage=None,choices=[SimpleNamespace(finish_reason=finish,
                message=SimpleNamespace(refusal=refusal,content='{}'))])
            client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_:response)))
            client.with_options=lambda **_:client
            report=reading.confirm_reading(result,document,client,'offline',timeout=10)
            self.assertEqual(report['failure_reason'],reason)
            self.assertFalse(reading.confirmed(result.evidence['E1']))


class GroundedReferenceTests(unittest.TestCase):
    def test_reading_anchor_uses_full_line_cell_equivalence(self):
        for field_ids in [['N'],['C1'],['N','C1']]:
            for basis_ids in [['N'],['C1']]:
                sources,events,_=instructions();event=events[0]
                sources['C1']=replace(sources['N'],short_id='C1',kind='table_cell',bbox=[.09,.09,.41,.16])
                event.update(basis='reservation',basis_evidence_ids=basis_ids)
                field=event['fields']['exam_name']
                field.update(value='뇌 MRI',raw_text='MRI',evidence_ids=field_ids,status='needs_review',
                             review_reason='insufficient_evidence',selection_ids=[],candidates=[])
                reading.apply_transcripts(sources,[sources['N']],{'lines':[dict(id='N',text='뇌 MRI',status='clear')]})
                checker=EvidenceContext(sources,selections=[],image_pages=[1])
                self.assertEqual(checker._observed_exam_anchor(event,field),[frozenset(field_ids)])
                for change in [dict(text='MRI 소아 제외'),dict(page=2),dict(source_id='other:p:ocr:table:C1')]:
                    changed={**sources,'C1':replace(sources['C1'],**change)}
                    if field_ids==['N'] and basis_ids==['N']:continue
                    checker=EvidenceContext(changed,selections=[],image_pages=[1])
                    self.assertEqual(checker._observed_exam_anchor(event,field),[])

    def test_leading_label_separator_is_context_without_dropping_conditions(self):
        for function,value in [(exam_context_groups,'MRI'),(location_context_groups,'본관 2층')]:
            for prefix in [': ', '：']:
                sources={'E1':item('E1',prefix+value,[.1,.1,.5,.15])}
                self.assertEqual(function(sources,['E1'],value,.8),[frozenset(['E1'])])
                for extra in [' 소아 제외',' 4시간 금식',' 또는 CT']:
                    sources['E1']=replace(sources['E1'],text=prefix+value+extra)
                    self.assertEqual(function(sources,['E1'],value,.8),[])

    def test_missing_label_reference_is_recovered_without_confirming_value(self):
        sources,events,raw=instructions();event=events[0]
        event.update(basis='reservation',basis_evidence_ids=['D','N'])
        event['fields']['exam_name'].update(evidence_ids=[],value='뇌 MRI',status='needs_review',
                                            review_reason='insufficient_evidence')
        before=deepcopy(event)
        repaired=grounded_event_references(sources,event)
        self.assertEqual(repaired['fields']['exam_name']['evidence_ids'],['N'])
        self.assertEqual(repaired['fields']['exam_name']['status'],'needs_review')
        self.assertEqual(event,before)
        result=VisionResult('doc',model_output(events=[event],instructions=[raw],contacts=[]),sources)
        plan=build_plan('plan',[result],[1],[['page']])
        self.assertTrue(plan.events[0].fields.exam_name.needs_review)
        self.assertTrue(plan.events[0].fields.exam_name.evidence_ids)

    def test_partial_unknown_ambiguous_or_unrelated_references_are_not_repaired(self):
        for mode in ['partial','unrelated','ambiguous','unknown','invalid','existing']:
            sources,events,_=instructions();event=events[0]
            event.update(basis='reservation',basis_evidence_ids=['D','N'])
            field=event['fields']['exam_name'];field['evidence_ids']=[]
            if mode=='partial': sources['N']=replace(sources['N'],text='MRI 소아 제외')
            if mode=='unrelated': event['basis_evidence_ids']=['D']
            if mode=='ambiguous':
                sources['N2']=replace(sources['N'],short_id='N2',page=2)
                event['basis_evidence_ids'].append('N2')
            if mode=='unknown': event['basis_evidence_ids'].append('missing')
            if mode=='invalid': event['basis_evidence_ids'].append({})
            if mode=='existing': field['evidence_ids']=['missing']
            self.assertEqual(grounded_event_references(sources,event),event,mode)

    def test_image_reading_resolves_name_and_preserves_instruction_scope(self):
        sources,events,raw=instructions();events=events[:1];event=events[0]
        raw['selection_ids']=[]
        for value in event['fields'].values():
            if value: value['selection_ids']=[]
        event.update(basis='reservation',basis_evidence_ids=['D','N'])
        field=event['fields']['exam_name']
        field.update(value='뇌 MRI',raw_text='MRI',evidence_ids=[],status='needs_review',
                     review_reason='insufficient_evidence',selection_ids=[],candidates=[])
        reading.apply_transcripts(sources,[sources['N']],{'lines':[dict(id='N',text='뇌 MRI',status='clear')]})
        def make(source=sources,record=event,images=(1,),selections=[]):
            result=VisionResult('doc',model_output(events=[record],instructions=[raw],contacts=[],selections=selections),
                                source,image_pages=list(images))
            return build_plan('plan',[result],[1],[['page']])
        plan=make()
        self.assertFalse(plan.events[0].fields.exam_name.needs_review)
        self.assertEqual(plan.events[0].fields.exam_name.value, '뇌 MRI')
        self.assertEqual(sources['N'].text, 'MRI')
        self.assertFalse(plan.instructions[0].needs_review)
        self.assertEqual(plan.instructions[0].applies_to,['a1'])
        self.assertEqual(plan.instructions[0].text,raw['text'])
        self.assertTrue(make(images=()).instructions[0].needs_review)
        self.assertFalse(make(selections=None).instructions[0].needs_review)
        selection=dict(id='s1',role='choice',state='unselected',group_id='g1',cardinality='single',
                       evidence_ids=['N'],target_text='MRI')
        for state in ['unselected','unclear','selected']:
            # A referenced image choice cannot be omitted from the field contract.
            self.assertTrue(make(selections=[{**selection,'state':state}]).instructions[0].needs_review)
        for changes in [dict(status='uncertain'),dict(transcript='CT'),dict(page=2),dict(text='changed')]:
            changed=deepcopy(sources);changed['N'].reading_observation.update(changes)
            self.assertTrue(make(source=changed).instructions[0].needs_review,changes)
        for changes in [dict(review_reason='conflict'),dict(candidates=[{'value':'CT','raw_text':'CT',
                           'mark':'handwritten','evidence_ids':['N']}])]:
            changed=deepcopy(event);changed['fields']['exam_name'].update(changes)
            self.assertTrue(make(record=changed).instructions[0].needs_review,changes)
        changed=deepcopy(sources);changed['N']=replace(changed['N'],text='MRI 소아 제외')
        self.assertTrue(make(source=changed).instructions[0].needs_review)


if __name__=='__main__':
    unittest.main()
