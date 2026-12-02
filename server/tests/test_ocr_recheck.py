import copy
import asyncio
import unittest
from io import BytesIO
from unittest.mock import AsyncMock, patch

from PIL import Image
from azure.core.exceptions import HttpResponseError

from server.services.ocr_recheck import _confirmed, _crop, _regions, _union, confirmed_word, recheck_pages, recheck_words
from server.services.vision import collect_evidence
from server.tests.test_plans import document, model_output, plan_from


TEXT = '장소: 본관 2층 내과 접수'
LINE = {'id': 'line1', 'kind': 'line', 'text': TEXT, 'bbox': [.1, .2, .8, .24], 'style_hints': []}
WORD = {'text': '층', 'confidence': .748, 'bbox': [.4, .2, .43, .24], 'evidence_ids': ['line1']}


def raw_result(rect, *, score=.99, text=TEXT, token='2층', position=None):
    width, height = rect[2] - rect[0], rect[3] - rect[1]
    box = position or WORD['bbox']
    x1, y1, x2, y2 = [box[0]*1000-rect[0], box[1]*1000-rect[1], box[2]*1000-rect[0], box[3]*1000-rect[1]]
    return {'pages': [{'unit': 'pixel', 'width': width, 'height': height,
                       'lines': [{'content': text, 'spans': [{'offset': 0, 'length': 30}]}],
                       'words': [{'content': token, 'confidence': score,
                                  'span': {'offset': 7, 'length': len(token)},
                                  'polygon': [x1,y1,x2,y1,x2,y2,x1,y2]}]}]}


class RecheckVerificationTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new('RGB', (1000,1000), 'white')
        _, self.rect = _crop(self.image, LINE['bbox'])

    def test_same_line_and_location_with_high_score_confirms_only_that_word(self):
        self.assertEqual(_confirmed(raw_result(self.rect), LINE, [WORD], self.rect, self.image.size), [(WORD,.99)])

    def test_label_colon_is_optional_but_time_separator_is_not(self):
        raw = raw_result(self.rect, text=TEXT.replace('장소:', '장소'))
        self.assertEqual(_confirmed(raw, LINE, [WORD], self.rect, self.image.size), [(WORD, .99)])
        line = {**LINE, 'text': '장소: 본관 2층 내과 접수 09:30'}
        raw = raw_result(self.rect, text='장소: 본관 2층 내과 접수 0930')
        self.assertEqual(_confirmed(raw, line, [WORD], self.rect, self.image.size), [])

    def test_recheck_uses_the_shared_presentation_rules_without_dropping_meaning(self):
        line = {**LINE, 'text': '※ ' + TEXT + '에서 대기하세요.'}
        raw = raw_result(self.rect, text=TEXT + '에서 대기하세요')
        self.assertEqual(_confirmed(raw,line,[WORD],self.rect,self.image.size),[(WORD,.99)])
        for changed in [TEXT.replace('2층','3층')+'에서 대기하세요',
                        TEXT+'에서 대기하지 마세요', TEXT+'에서 소아만 대기하세요']:
            raw = raw_result(self.rect,text=changed)
            self.assertEqual(_confirmed(raw,line,[WORD],self.rect,self.image.size),[])
        for symbol in ['×','+','-','→']:
            line = {**LINE,'text':symbol+' '+TEXT}
            self.assertEqual(_confirmed(raw_result(self.rect),line,[WORD],self.rect,self.image.size),[])

    def split_result(self, *, changed=False, neighbour=False):
        raw = raw_result(self.rect)
        parts = [('장소: 본관 ' + ('3층' if changed else '2층'), [.1,.2,.5,.24], 0, 12),
                 ('내과 접수', [.55,.2,.8,.24], 20, 6)]
        if neighbour:
            parts.insert(1, ('복용 금지', [.1,.27,.5,.31], 40, 6))
        def entry(text, box, start, length):
            x1, y1, x2, y2 = [box[0]*1000-self.rect[0], box[1]*1000-self.rect[1],
                              box[2]*1000-self.rect[0], box[3]*1000-self.rect[1]]
            return {'content':text, 'spans':[{'offset':start,'length':length}],
                    'polygon':[x1,y1,x2,y1,x2,y2,x1,y2]}
        raw['pages'][0]['lines'] = [entry(*part) for part in parts]
        return raw

    def test_split_columns_use_geometry_not_response_order(self):
        raw = self.split_result(neighbour=True)
        self.assertEqual(_confirmed(raw, LINE, [WORD], self.rect, self.image.size), [(WORD, .99)])

    def test_split_row_keeps_changed_numbers_and_added_negation_unconfirmed(self):
        raw = self.split_result(changed=True)
        self.assertEqual(_confirmed(raw, LINE, [WORD], self.rect, self.image.size), [])
        raw = self.split_result()
        raw['pages'][0]['lines'][1]['content'] += ' 불가'
        self.assertEqual(_confirmed(raw, LINE, [WORD], self.rect, self.image.size), [])

    def test_split_row_with_handwriting_or_missing_geometry_stays_unconfirmed(self):
        raw = self.split_result()
        raw['styles'] = [{'isHandwritten':True, 'spans':[{'offset':20,'length':6}]}]
        self.assertEqual(_confirmed(raw, LINE, [WORD], self.rect, self.image.size), [])
        raw = self.split_result()
        raw['pages'][0]['lines'][1].pop('polygon')
        self.assertEqual(_confirmed(raw, LINE, [WORD], self.rect, self.image.size), [])

    def test_handwriting_in_another_line_does_not_block_printed_line(self):
        raw = raw_result(self.rect)
        raw['styles'] = [{'isHandwritten': True, 'spans': [{'offset': 40, 'length': 3}]}]
        self.assertEqual(_confirmed(raw, LINE, [WORD], self.rect, self.image.size), [(WORD, .99)])
        for spans in [[{'offset': 8, 'length': 1}], [], [{'offset': '40', 'length': 3}]]:
            raw['styles'][0]['spans'] = spans
            self.assertEqual(_confirmed(raw, LINE, [WORD], self.rect, self.image.size), [])

    def test_changed_text_low_score_elsewhere_and_handwriting_do_not_confirm(self):
        cases = [raw_result(self.rect, text=TEXT.replace('2층','3층')),
                 raw_result(self.rect, score=.79), raw_result(self.rect, token='3층'),
                 raw_result(self.rect, position=[.6,.2,.63,.24]),
                 {**raw_result(self.rect), 'styles':[{'isHandwritten':True}]}]
        # A single-character original token cannot detect a changed floor alone;
        # the full line comparison above must also match.
        cases[2]['pages'][0]['lines'][0]['content'] = TEXT.replace('2층','3층')
        for raw in cases:
            self.assertEqual(_confirmed(raw, LINE, [WORD], self.rect, self.image.size), [])

    def test_recheck_does_not_lower_custom_score_or_clear_other_review_reasons(self):
        doc = document(weak={4:'층'}, custom=[{'name':'location','value':'본관 2층 내과 접수',
                       'raw_text':'본관 2층 내과 접수','confidence':.6}])
        word = doc.pages[0].ocr_input['quality']['low_confidence_words'][0]
        word['bbox'] = WORD['bbox']
        word['recheck'] = {'version':'printed-line-1','status':'confirmed','text':'층','bbox':WORD['bbox'],'confidence':.99}
        self.assertFalse(collect_evidence(doc)['E4'].low_confidence_words)
        location = plan_from((doc,model_output()))['events'][0]['fields']['location']
        self.assertFalse(location['needs_review'])
        self.assertEqual(location['confidence'], .6)
        doc.pages[0].ocr_input['field_extraction']['fields'] = []
        out = model_output()
        out['events'][0]['fields']['location'].update(status='needs_review',review_reason='conflict')
        self.assertEqual(plan_from((doc,out))['events'][0]['fields']['location']['review_reason'], 'conflict')

    def test_record_must_match_word_and_minimum_confidence(self):
        for changes in ({'confidence':.7},{'text':'다른 글자'},{'bbox':[0,0,1,1]},{'version':'unknown'}):
            word = {**WORD,'recheck':{'version':'printed-line-1','status':'confirmed','text':'층',
                                     'bbox':WORD['bbox'],'confidence':.99,**changes}}
            self.assertFalse(confirmed_word(word))


class RecheckExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_original_evidence_scores_and_pixels_are_preserved_and_results_reused(self):
        image = Image.new('RGB',(1000,1000),'white')
        data = BytesIO(); image.save(data, format='JPEG')
        _,rect = _crop(image,LINE['bbox'])
        prepared = {'processing_status':'succeeded','evidence':[copy.deepcopy(LINE)],
                    'quality':{'needs_review':True,'low_confidence_words':[copy.deepcopy(WORD)]},
                    'warnings':[{'code':'low_word_confidence'}]}
        with patch('server.services.ocr_recheck.analyze_read',new_callable=AsyncMock,return_value=raw_result(rect)) as read:
            await recheck_words(data.getvalue(),prepared)
            await recheck_words(data.getvalue(),prepared)
        self.assertEqual(read.await_count,1)
        self.assertEqual(prepared['evidence'],[LINE])
        self.assertEqual(prepared['quality']['low_confidence_words'][0]['confidence'],.748)
        self.assertTrue(confirmed_word(prepared['quality']['low_confidence_words'][0]))
        self.assertFalse(prepared['quality']['needs_review'])
        self.assertEqual(prepared['warnings'],[{'code':'low_word_confidence'}])

    async def test_service_error_keeps_original_warning(self):
        image=Image.new('RGB',(1000,1000),'white');data=BytesIO();image.save(data,format='JPEG')
        prepared={'processing_status':'succeeded','evidence':[LINE], 'quality':{'low_confidence_words':[copy.deepcopy(WORD)]}}
        with patch('server.services.ocr_recheck.analyze_read',new_callable=AsyncMock,side_effect=TimeoutError):
            await recheck_words(data.getvalue(),prepared)
        word=prepared['quality']['low_confidence_words'][0]
        self.assertEqual(word['recheck']['status'],'unavailable')
        self.assertFalse(confirmed_word(word))

    async def test_malformed_recheck_does_not_discard_first_pass(self):
        image=Image.new('RGB',(1000,1000),'white');data=BytesIO();image.save(data,format='JPEG')
        prepared={'processing_status':'succeeded','evidence':[LINE], 'quality':{'low_confidence_words':[copy.deepcopy(WORD)]}}
        with patch('server.services.ocr_recheck.analyze_read',new_callable=AsyncMock,
                   return_value={'pages':[{'unit':'pixel','width':None,'height':100}]}):
            await recheck_words(data.getvalue(),prepared)
        self.assertEqual(prepared['evidence'],[LINE])
        self.assertFalse(confirmed_word(prepared['quality']['low_confidence_words'][0]))

    async def test_partial_or_handwritten_input_does_not_trigger_call(self):
        with patch('server.services.ocr_recheck.analyze_read',new_callable=AsyncMock) as read:
            for status,styles in [('partial',[]),('succeeded',[{'is_handwritten':True}])]:
                await recheck_words(b'unused',{'processing_status':status,'evidence':[{**LINE,'style_hints':styles}],
                                             'quality':{'low_confidence_words':[copy.deepcopy(WORD)]}})
            read.assert_not_awaited()

    async def test_call_limit_and_symbol_only_noise(self):
        image=Image.new('RGB',(1000,1000),'white');data=BytesIO();image.save(data,format='JPEG')
        lines=[{**LINE,'id':f'line{n}','bbox':[.1,.1+n*.3,.8,.14+n*.3]} for n in range(3)]
        words=[{**WORD,'bbox':line['bbox'],'evidence_ids':[line['id']]} for line in lines]
        words.append({**WORD,'text':'※','evidence_ids':['line0']})
        prepared={'processing_status':'succeeded','evidence':lines,'quality':{'low_confidence_words':words}}
        with patch('server.services.ocr_recheck.analyze_read',new_callable=AsyncMock,return_value={'pages':[]}) as read:
            await recheck_words(data.getvalue(),prepared,limit=2)
        self.assertEqual(read.await_count,2)
        self.assertEqual(words[2]['recheck']['status'],'deferred')
        self.assertEqual(words[2]['recheck']['reason'],'call_budget')
        self.assertNotIn('recheck',words[3])

    def test_configured_stricter_threshold_is_not_lowered(self):
        _,rect=_crop(Image.new('RGB',(1000,1000)),LINE['bbox'])
        self.assertEqual(_confirmed(raw_result(rect,score=.85),LINE,[WORD],rect,(1000,1000),.9),[])


def prepared_regions(ys):
    lines = [{**LINE, 'id': f'line{n}', 'text': f'장소: 본관 {n+1}층 내과 접수',
              'bbox': [.1, y, .8, y+.02]} for n, y in enumerate(ys)]
    words = [{**WORD, 'bbox': [.4, y, .43, y+.02], 'evidence_ids': [line['id']]}
             for line, y in zip(lines, ys)]
    return {'processing_status': 'succeeded', 'evidence': lines,
            'quality': {'needs_review': True, 'low_confidence_words': words},
            'warnings': [{'code': 'low_word_confidence'}]}


class GroupedRecheckTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.image = Image.new('RGB', (1000, 1000), 'white')
        data = BytesIO(); self.image.save(data, format='JPEG')
        self.data = data.getvalue()

    async def test_three_nearby_lines_share_one_call_and_keep_source_positions(self):
        prepared = prepared_regions([.2,.235,.27])
        regions = _regions(prepared)
        self.assertEqual(len(regions), 1)
        _, rect = _crop(self.image, _union([line['bbox'] for line, _ in regions[0]]), line_height=.02)
        raw = {'pages': [{'unit': 'pixel', 'width': rect[2]-rect[0], 'height': rect[3]-rect[1],
                          'lines': [], 'words': []}]}
        for n, (line, words) in enumerate(regions[0]):
            part = raw_result(rect, text=line['text'], token=f'{n+1}층', position=words[0]['bbox'])['pages'][0]
            part['lines'][0]['spans'][0]['offset'] += n*100
            part['words'][0]['span']['offset'] += n*100
            raw['pages'][0]['lines'].extend(part['lines'])
            raw['pages'][0]['words'].extend(part['words'])
        with patch('server.services.ocr_recheck.analyze_read', new_callable=AsyncMock, return_value=raw) as read:
            await recheck_words(self.data, prepared)
        self.assertEqual(read.await_count, 1)
        self.assertEqual(sum(confirmed_word(w) for w in prepared['quality']['low_confidence_words']), 3)
        self.assertEqual(prepared['quality']['recheck_summary']['eligible_lines'], 3)

    async def test_three_distant_lines_are_all_read_without_a_large_union_crop(self):
        prepared = prepared_regions([.1,.4,.8])
        self.assertEqual(len(_regions(prepared)), 3)
        with patch('server.services.ocr_recheck.analyze_read', new_callable=AsyncMock, return_value={'pages': []}) as read:
            await recheck_words(self.data, prepared)
        self.assertEqual(read.await_count, 3)
        self.assertEqual(prepared['quality']['recheck_summary']['deferred_regions'], 0)
        for call in read.call_args_list:
            with Image.open(BytesIO(call.args[0])) as crop:
                self.assertLess(crop.height, 500)

    async def test_later_pages_are_considered_and_budget_is_shared(self):
        pages = [prepared_regions([.1,.8]) for _ in range(3)]
        with patch('server.services.ocr_recheck.analyze_read', new_callable=AsyncMock, return_value={'pages': []}) as read:
            await recheck_pages([(self.data, page) for page in pages])
        self.assertEqual(read.await_count, 4)
        self.assertEqual([p['quality']['recheck_summary']['attempted_regions'] for p in pages], [2,1,1])
        self.assertEqual(sum(p['quality']['recheck_summary']['deferred_regions'] for p in pages), 2)
        self.assertTrue(all(p['quality']['needs_review'] for p in pages))

    async def test_deadline_keeps_primary_ocr_and_records_unstarted_regions(self):
        prepared = prepared_regions([.1,.4,.8])
        async def slow(_):
            await asyncio.sleep(30)
        with patch('server.services.ocr_recheck.analyze_read', side_effect=slow) as read, \
                patch('server.services.ocr_recheck.RECHECK_BATCH_TIMEOUT_SECONDS', .03):
            await recheck_words(self.data, prepared)
        self.assertEqual(read.await_count, 2)
        self.assertEqual([w['recheck']['status'] for w in prepared['quality']['low_confidence_words']],
                         ['unavailable','unavailable','deferred'])
        self.assertTrue(prepared['quality']['needs_review'])
        self.assertEqual(prepared['processing_status'], 'succeeded')

    async def test_service_rejection_stops_new_optional_calls(self):
        prepared = prepared_regions([.1,.4,.8])
        with patch('server.services.ocr_recheck.analyze_read', new_callable=AsyncMock,
                   side_effect=HttpResponseError('rate limit')) as read:
            await recheck_words(self.data, prepared)
        self.assertEqual(read.await_count, 1)
        self.assertEqual(prepared['quality']['recheck_summary']['deferred_regions'], 2)
        self.assertEqual(prepared['quality']['recheck_summary']['unavailable_regions'], 1)
        self.assertEqual(prepared['quality']['low_confidence_words'][1]['recheck']['reason'], 'service_unavailable')

    def test_separate_columns_and_long_paragraphs_do_not_become_one_region(self):
        prepared = prepared_regions([.1,.1])
        prepared['evidence'][0]['bbox'] = [.05,.1,.3,.12]
        prepared['evidence'][1]['bbox'] = [.7,.1,.95,.12]
        self.assertEqual(len(_regions(prepared)), 2)
        self.assertGreater(len(_regions(prepared_regions([.1+i*.03 for i in range(20)]))), 1)
