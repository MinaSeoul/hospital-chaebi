import unittest

from server.tests.test_plans import document, model_output, plan_from
from server.tests.test_instruction_headings import instruction


FIRST = '이 검사만 예약된 경우에는 별도 금식이 필요하지 않습니다.'
SECOND = '같은 날 다른 검사가 있으면 해당 검사 안내를 확인해 주세요.'


def split_plan(lines, texts, *, refs=None, conditions=None, scopes=None, weak=None,
               mark=None, score=0.9, partial=False, reasons=None):
    doc = document('context', lines, weak=weak, marks=[mark] if mark else None)
    doc.pages[0].needs_review = partial
    if mark:
        doc.pages[0].ocr_input['selection_marks'][0]['confidence'] = score
    all_ids = [f'E{i}' for i in range(1, len(lines) + 1)]
    items = []
    for index, text in enumerate(texts):
        ids = list(refs[index] if refs else all_ids)
        if mark:
            ids.append(f'E{len(lines) + 1}')
        reason = reasons[index] if reasons else None
        items.append({'category': 'care', 'text': text, 'evidence_ids': ids,
                      'condition': conditions[index] if conditions else None,
                      'applies_to': scopes[index] if scopes else None,
                      'status': 'needs_review' if reason else 'extracted', 'review_reason': reason})
    out = model_output(doc_type='care_guide', events=[], contacts=[], instructions=items)
    return plan_from((doc, out))['instructions']


class InstructionContextTests(unittest.TestCase):
    def test_conditional_heading_is_restored_with_its_body(self):
        body = '-밤 9시부터 금식(물, 껌, 사탕 포함)'
        item = instruction(['■ 위내시경 대상자', body], body, condition='위내시경 대상자')
        self.assertEqual(item['text'], '■ 위내시경 대상자\n' + body)
        self.assertEqual(item['condition'], '위내시경 대상자')
        self.assertFalse(item['needs_review'])

    def test_conditional_heading_does_not_require_a_specific_exam_name(self):
        for label in ['초음파 검사 대상자', '수술 전', '당뇨가 없는 경우']:
            with self.subTest(label=label):
                item = instruction([label, '병원에 문의하세요.'], '병원에 문의하세요.', condition=label)
                self.assertFalse(item['needs_review'])
                self.assertTrue(item['text'].startswith(label + '\n'))

    def test_missing_shortened_or_invented_heading_condition_stays_reviewable(self):
        for condition in [None, '대상자', '위내시경 대상자', '오전 검사 대상자']:
            item = instruction(['위내시경 대상자가 아닌 경우', '병원에 문의하세요.'],
                               '병원에 문의하세요.', condition=condition)
            self.assertTrue(item['needs_review'])

    def test_condition_may_span_ocr_lines(self):
        body = '검진 예약시간보다 늦게 접수하실 경우, 일부 검사 지연 및 검사 불가'
        item = instruction(['검진 예약시간보다 늦게 접수하실', '경우, 일부 검사 지연 및 검사 불가'],
                           body, condition='검진 예약시간보다 늦게 접수하실 경우')
        self.assertFalse(item['needs_review'])

    def test_condition_heading_may_wrap_across_lines(self):
        item = instruction(['■ 위내시경 검사', '대상자', '병원에 문의하세요.'],
                           '병원에 문의하세요.', condition='위내시경 검사 대상자')
        self.assertFalse(item['needs_review'])
        self.assertEqual(item['text'], '■ 위내시경 검사\n대상자\n병원에 문의하세요.')

    def test_inline_condition_cannot_be_stripped_from_a_sentence(self):
        self.assertTrue(instruction(['상처가 아문 경우에만 샤워하세요.'], '샤워하세요.',
                                    condition='상처가 아문 경우에만')['needs_review'])

    def test_header_only_and_trailing_header_do_not_establish_a_body(self):
        self.assertTrue(instruction(['위내시경 대상자'], '위내시경 대상자',
                                    condition='위내시경 대상자')['needs_review'])
        self.assertTrue(instruction(['병원에 문의하세요.', '위내시경 대상자'], '병원에 문의하세요.',
                                    condition='위내시경 대상자')['needs_review'])

    def test_existing_heading_and_model_uncertainty_are_preserved(self):
        text = '위내시경 대상자\n병원에 문의하세요.'
        item = instruction(['위내시경 대상자', '병원에 문의하세요.'], text,
                           condition='위내시경 대상자', reason='ambiguous')
        self.assertEqual(item['text'], text)
        self.assertEqual(item['review_reason'], 'ambiguous')

    def test_condition_ocr_warning_and_partial_input_are_preserved(self):
        for kwargs in [{'weak': {1: '위내시경'}}, {'partial': True}]:
            self.assertTrue(instruction(['위내시경 대상자', '문의하세요.'], '문의하세요.',
                                       condition='위내시경 대상자', **kwargs)['needs_review'])

    def test_complete_sentences_covering_shared_ocr_lines_can_split(self):
        lines = [FIRST + ' 같은 날 다른 검사가 있으면 해당 검사', '안내를 확인해 주세요.']
        items = split_plan(lines, [FIRST, SECOND], refs=[['E1'], ['E1', 'E2']],
                           conditions=['이 검사만 예약된 경우에는', '같은 날 다른 검사가 있으면'])
        self.assertEqual([i['text'] for i in items], [FIRST, SECOND])
        self.assertTrue(all(not i['needs_review'] for i in items))

    def test_split_output_order_does_not_change_source_order(self):
        items = split_plan([FIRST + ' ' + SECOND], [SECOND, FIRST])
        self.assertTrue(all(not i['needs_review'] for i in items))

    def test_numbered_paragraph_is_not_an_unbalanced_parenthesis(self):
        first = '1) ' + FIRST
        second = SECOND.replace('검사 안내', '검사\n안내')
        items = split_plan([first + ' 같은 날 다른 검사가 있으면 해당 검사', '안내를 확인해 주세요.'],
                           [first, second], refs=[['E1'], ['E1', 'E2']],
                           conditions=['이 검사만 예약된 경우에는', '같은 날 다른 검사가 있으면'])
        self.assertTrue(all(not i['needs_review'] for i in items))
        numbered = ['1) ' + FIRST, '2) ' + SECOND]
        self.assertTrue(all(not i['needs_review'] for i in split_plan([' '.join(numbered)], numbered)))
        malformed = FIRST + ')'
        self.assertTrue(all(i['needs_review'] for i in split_plan([malformed + ' ' + SECOND], [malformed, SECOND])))

    def test_missing_sentence_or_changed_negation_blocks_split(self):
        self.assertTrue(split_plan([FIRST + ' ' + SECOND], [FIRST])[0]['needs_review'])
        items = split_plan([FIRST + ' ' + SECOND], [FIRST.replace('필요하지 않습니다', '필요합니다'), SECOND])
        self.assertTrue(all(i['needs_review'] for i in items))

    def test_numbered_items_preserve_the_shared_heading_condition(self):
        parts = ['2)재우지 말기', '3)보호자 동반']
        items = split_plan(['소아 (수면)', ' '.join(parts)], parts, conditions=['소아 (수면)'] * 2)
        self.assertTrue(all(not i['needs_review'] for i in items))
        self.assertEqual([i['text'] for i in items], ['소아 (수면)\n' + p for p in parts])

    def test_incomplete_or_dependent_numbered_items_stay_reviewable(self):
        for parts in [
            ['2)재우지 말기', '4)보호자 동반'],
            ['2)재우지 말기', '2)보호자 동반'],
            ['2)재우지 말기', '3)단, 예외는 병원에 문의'],
            ['2)재우지 말기(소아', '3)보호자 동반)'],
        ]:
            self.assertTrue(all(i['needs_review'] for i in split_plan([' '.join(parts)], parts)), parts)
        self.assertTrue(split_plan(['2)재우지 말기 3)보호자 동반'], ['2)재우지 말기'])[0]['needs_review'])

    def test_condition_from_one_sentence_cannot_be_lost_by_splitting(self):
        first, second = '위내시경 대상자는 금식하세요.', '물도 마시지 마세요.'
        items = split_plan([first + ' ' + second], [first, second], conditions=['위내시경 대상자는', None])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['text'], first + ' ' + second)
        self.assertEqual(items[0]['condition'], '위내시경 대상자는')
        self.assertFalse(items[0]['needs_review'])

    def test_every_split_part_needs_its_own_source(self):
        items = split_plan([FIRST, SECOND], [FIRST, SECOND], refs=[['E1'], ['E1']])
        self.assertFalse(items[0]['needs_review'])
        self.assertTrue(items[1]['needs_review'])

    def test_different_targets_cannot_supply_each_others_missing_text(self):
        items = split_plan([FIRST + ' ' + SECOND], [FIRST, SECOND], scopes=[['a1'], ['a2']])
        self.assertTrue(all(i['needs_review'] for i in items))

    def test_exception_cannot_be_detached_from_its_main_sentence(self):
        for prefix in ['단,', '다만,', '이 경우', '그 외에는', '하지만']:
            main, exception = '물을 마시지 마세요.', prefix + ' 소량의 물은 가능합니다.'
            items = split_plan([main + ' ' + exception], [main, exception])
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]['text'], main + ' ' + exception)
            self.assertFalse(items[0]['needs_review'])
            self.assertTrue(split_plan([main + ' ' + exception], [main])[0]['needs_review'])
            self.assertFalse(split_plan([main + ' ' + exception], [main + ' ' + exception])[0]['needs_review'])

    def test_incomplete_clauses_and_parentheses_do_not_form_sentence_boundaries(self):
        for source, parts in [
            ('오전 검사인 경우 물을 마시지 마세요.', ['오전 검사인 경우', '물을 마시지 마세요.']),
            ('약은 2.5mL 복용하세요.', ['약은 2.', '5mL 복용하세요.']),
            ('물을 마시세요(단, 예외가 있습니다. 병원에 확인하세요).',
             ['물을 마시세요(단, 예외가 있습니다.', '병원에 확인하세요).']),
        ]:
            items = split_plan([source], parts)
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0]['text'], source)
            self.assertFalse(items[0]['needs_review'])

    def test_duplicate_parts_cannot_hide_an_omitted_sentence(self):
        items = split_plan([FIRST + ' ' + SECOND], [FIRST, FIRST])
        self.assertTrue(all(i['needs_review'] for i in items))

    def test_uncertain_peer_is_not_used_to_confirm_another_part(self):
        items = split_plan([FIRST + ' ' + SECOND], [FIRST, SECOND], reasons=[None, 'illegible'])
        self.assertTrue(all(i['needs_review'] for i in items))

    def test_selection_and_page_warnings_still_gate_split_instructions(self):
        for kwargs in [{'mark': 'unselected'}, {'mark': 'unknown'}, {'mark': 'selected', 'score': 0.5},
                       {'partial': True}, {'weak': {1: '검사'}}]:
            items = split_plan([FIRST + ' ' + SECOND], [FIRST, SECOND], **kwargs)
            self.assertTrue(all(i['needs_review'] for i in items), kwargs)

    def test_shared_heading_does_not_make_unrelated_bodies_cover_each_other(self):
        items = split_plan(['위내시경 대상자', FIRST, SECOND], [FIRST, SECOND],
                           refs=[['E1', 'E2'], ['E1', 'E3']], conditions=['위내시경 대상자'] * 2)
        self.assertTrue(all(not i['needs_review'] for i in items))
        self.assertTrue(all(i['text'].startswith('위내시경 대상자\n') for i in items))

    def test_unknown_evidence_reference_does_not_silently_confirm_instruction(self):
        item = split_plan([FIRST], [FIRST], refs=[['E1', 'invented']])[0]
        self.assertTrue(item['needs_review'])
