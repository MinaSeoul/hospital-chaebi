import unittest

from server.tests.test_plans import document, model_output, plan_from


def instruction(lines, text, *, condition=None, mark=None, score=0.9, weak=None,
                reason=None, partial=False, table_cells=()):
    doc = document('headings', lines, marks=[mark] if mark else None, weak=weak)
    for index in table_cells:
        doc.pages[0].ocr_input['evidence'][index]['kind'] = 'table_cell'
    doc.pages[0].needs_review = partial
    ids = [f'E{i}' for i in range(1, len(lines) + 1)]
    if mark:
        ids.append(f'E{len(lines) + 1}')
        doc.pages[0].ocr_input['selection_marks'][0]['confidence'] = score
        evidence = doc.pages[0].ocr_input['evidence']
        y = evidence[len(lines) - 1]['bbox'][1]
        evidence[-1]['bbox'] = [.05, y, .09, y + .04]
    out = model_output(doc_type='care_guide', events=[], contacts=[], instructions=[{
        'category': 'care', 'text': text, 'applies_to': None, 'condition': condition,
        'evidence_ids': ids, 'status': 'needs_review' if reason else 'extracted',
        'review_reason': reason,
    }])
    return plan_from((doc, out))['instructions'][0]


class InstructionHeadingTests(unittest.TestCase):
    def test_care_headings_and_selected_body_are_preserved_without_false_warning(self):
        for heading, body in [('식 이', '일반식'), ('목 욕', '샤워'), ('활동 범위', '일상생활')]:
            with self.subTest(heading=heading):
                item = instruction([heading, body], body, mark='selected')
                self.assertFalse(item['needs_review'])
                self.assertEqual(item['text'], heading + '\n' + body)
                self.assertEqual(len(item['evidence_ids']), 3)

    def test_heading_keeps_the_subject_of_a_short_body(self):
        item = instruction(['목욕', '금지'], '금지')
        self.assertFalse(item['needs_review'])
        self.assertEqual(item['text'], '목욕\n금지')

    def test_complete_text_is_not_rewritten(self):
        text = '활동 범위\n일상생활'
        item = instruction(['활동 범위', '일상생활'], text, mark='selected')
        self.assertEqual(item['text'], text)
        self.assertFalse(item['needs_review'])

    def test_structural_heading_decoration_does_not_change_body(self):
        for heading in ['* 〈외래예약〉', '* <외래예약>', '□ 퇴원수속 절차', '준비사항:']:
            with self.subTest(heading=heading):
                body = '예약된 날짜에 외래 방문하십시오.'
                item = instruction([heading, body], body)
                self.assertFalse(item['needs_review'])
                self.assertEqual(item['text'], heading + '\n' + body)

    def test_condition_or_exception_cannot_be_omitted(self):
        cases = [
            (['식이', '당뇨가 있는 경우', '치료식'], '치료식'),
            (['목욕', '상처가 젖지 않는 경우에만 샤워하세요.'], '샤워하세요.'),
            (['주의사항', '물을 마시지 마세요.', '단, 소량의 물은 가능합니다.'], '물을 마시지 마세요.'),
            (['활동 범위', '수술 후 2일간', '안정'], '안정'),
        ]
        for lines, text in cases:
            with self.subTest(lines=lines):
                item = instruction(lines, text)
                self.assertTrue(item['needs_review'])
                self.assertEqual(item['text'], text)

    def test_negation_quantity_and_units_cannot_change(self):
        for body in ['물을 마시세요.', '물을 20mL 이상 마시지 마세요.', '물을 2L 이상 마시지 마세요.']:
            with self.subTest(body=body):
                item = instruction(['주의사항', '물을 2mL 이상 마시지 마세요.'], body)
                self.assertTrue(item['needs_review'])

    def test_heading_like_medical_content_is_not_treated_as_a_label(self):
        for heading in ['목욕 금지', '식이(금식)', '주의사항: 오전 검사인 경우', '복약', '수술 전', '2일 후']:
            with self.subTest(heading=heading):
                self.assertTrue(instruction([heading, '병원에 문의하세요.'], '병원에 문의하세요.')['needs_review'])

    def test_heading_alone_does_not_establish_an_instruction(self):
        self.assertTrue(instruction(['식이'], '식이')['needs_review'])

    def test_unknown_heading_and_middle_body_fragment_are_not_removed(self):
        self.assertTrue(instruction(['새로운 제목', '일반식'], '일반식')['needs_review'])
        self.assertTrue(instruction(['일반식', '목욕', '금지'], '일반식 금지')['needs_review'])

    def test_selection_state_and_score_still_gate_confirmation(self):
        for state, score in [('unselected', 0.9), ('unknown', None), ('selected', 0.5)]:
            with self.subTest(state=state, score=score):
                item = instruction(['식이', '일반식'], '일반식', mark=state, score=score)
                self.assertTrue(item['needs_review'])
                self.assertEqual(item['review_reason'], 'insufficient_evidence')

    def test_ocr_uncertainty_in_heading_or_body_is_preserved(self):
        for weak in [{1: '식'}, {2: '일반식'}]:
            with self.subTest(weak=weak):
                item = instruction(['식 이', '일반식'], '일반식', weak=weak)
                self.assertTrue(item['needs_review'])
                self.assertEqual(item['review_reason'], 'low_confidence')
        self.assertTrue(instruction(['식이', '일반식'], '일반식', partial=True)['needs_review'])

    def test_model_uncertainty_is_not_overridden(self):
        for reason in ['ambiguous', 'illegible', 'low_confidence']:
            item = instruction(['식이', '일반식'], '일반식', reason=reason)
            self.assertTrue(item['needs_review'])
            self.assertEqual(item['review_reason'], reason)

    def test_condition_stays_in_text_and_metadata(self):
        body = '상처가 젖은 경우 병원에 문의하세요.'
        item = instruction(['주의사항', body], body, condition='상처가 젖은 경우')
        self.assertFalse(item['needs_review'])
        self.assertIn(item['condition'], item['text'])
        self.assertTrue(instruction(['주의사항', body], body, condition='통증이 심한 경우')['needs_review'])

    def test_deduplicated_sources_keep_existing_heading_prefix_behavior(self):
        self.assertFalse(instruction(['식이', '일반식', '일반식'], '일반식')['needs_review'])
        self.assertFalse(instruction(['준비물: 예약 안내문을 가져오세요.'], '예약 안내문을 가져오세요.')['needs_review'])

    def test_selected_table_marker_uses_separate_selection_evidence(self):
        item = instruction(['목욕', ':selected:', '샤워'], '샤워',
                           table_cells=(1,), mark='selected')
        self.assertFalse(item['needs_review'])
        self.assertEqual(item['text'], '목욕\n샤워')
        self.assertEqual(len(item['evidence_ids']), 4)

    def test_table_marker_alone_cannot_establish_selection(self):
        for state, score in [(None, 0.9), ('unselected', 0.9), ('unknown', 0.9), ('selected', 0.5)]:
            with self.subTest(state=state, score=score):
                self.assertTrue(instruction([':selected:', '샤워'], '샤워',
                                           table_cells=(0,), mark=state, score=score)['needs_review'])
        self.assertTrue(instruction([':unselected:', '샤워'], '샤워',
                                    table_cells=(0,), mark='selected')['needs_review'])

    def test_selection_token_handling_does_not_remove_other_content(self):
        self.assertTrue(instruction([':selected:', '샤워'], '샤워', mark='selected')['needs_review'])
        self.assertTrue(instruction([':selected: 상처가 아문 경우', '샤워'], '샤워',
                                    table_cells=(0,), mark='selected')['needs_review'])
        self.assertTrue(instruction([':selected:', '상처가 아문 경우', '샤워'], '샤워',
                                    table_cells=(0,), mark='selected')['needs_review'])
