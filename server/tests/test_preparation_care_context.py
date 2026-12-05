"""Source-bound aftercare grouping; model outputs are simulated, no image/API calls."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from server.services import preparation_matching as matching
from server.tests.test_aftercare_matching import postop_plan, postop_output, postop_request, past_surgery


ROUNDS = ('오전 7-8시, 오후 4-5시에는 회진이 있을 수 있습니다. 자리에 계셔주시길 바랍니다. '
          '(회진시간은 상황에 따라 변동 가능성 있습니다.)')


def fixture():
    plan = postop_plan()
    plan.evidence[0].text = '갑상선 수술 후 꼭 읽어주세요'
    evidence = plan.evidence[1].model_copy(deep=True)
    evidence.id, evidence.text = 'rounds', ROUNDS
    plan.evidence.append(evidence)
    instruction = plan.instructions[0].model_copy(deep=True)
    instruction.instruction_id, instruction.text, instruction.category = 'rounds', ROUNDS, 'other'
    instruction.evidence_ids = ['rounds']
    plan.instructions.append(instruction)
    req = postop_request(past_surgery(title='갑상선 절제술', exam_name='갑상선 절제술', date='2026-12-04', time='11:00'))
    return plan, req


def demo_fixture():
    """Transcribed guide text with synthetic identities; never patient data or images."""
    plan, req = fixture()
    plan.document_id = 'synthetic-thyroid-demo'
    rows = [
        ('sleep', '수술 후 병실 도착 4시간 후에는 수면을 취하셔도 됩니다. 그 전까지는 수면 금지.'),
        ('water', '병실 도착 2시간 후 차가운 물 소량 삼킨 후 잘 넘어가면 물 먹어도 됩니다.'),
        ('food', '찬물, 얼음, 아이스크림 등 차가운 것 위주로 섭취하면 통증 경감에 도움이 됩니다.'),
        ('meal', '금일 수술시 기도 삽관으로 목통증이 있을 수 있어 저녁은 죽이 나올 예정입니다. 다음날부터는 밥도 가능하니 원하실 경우 담당간호사에게 미리 알려주시면 됩니다.'),
        ('breathing', '기침은 할 수 없기 때문에 마취가스를 빼기 위해 심호흡 연습을 해주셔야 합니다. 목 통증 완화를 위해 제공한 뮤코라신 스프레이 뿌려주세요.'),
        ('massage', '두통이 올 수 있으니 보호자분은 목 뒷부분 마사지 지속적으로 해주세요.'),
        ('rest', '수술 당일은 어지러움, 메스꺼움, 수술 부위 출혈 등의 증상이 있을 수 있으니 걷지 말고 되도록 자리에서 침상안정 하도록 합니다.'),
        ('wipe', '수술부위 주위로 얼굴, 목, 가슴에 베타딘 소독액이 묻어 있으니 보호자분은 물티슈로 닦아주시면 됩니다.'),
        ('ice', '통증 경감을 위해 목 부위에 아이스 팩 적용해주시면 됩니다. 아이스팩이 녹은 경우 간호사 스테이션에서 교체 가능합니다.'),
        ('contact', '목이 붓거나 숨을 쉬지 못하겠는 경우 꼭 담당간호사에게 바로 알려주세요.'),
        ('urine', '수술 후 4시간 이내에 소변 보셔야 합니다. 첫 소변 보시면 시원하게 잘 봤는지 담당간호사에게 바로 얘기해주세요.'),
        ('exercise', '수술 다음날부터는 제공된 목운동 설명서대로 운동하시면 됩니다.'),
        ('rounds', ROUNDS),
    ]
    item_template, evidence_template, event_template = plan.instructions[0], plan.evidence[0], plan.events[0]
    plan.evidence = [evidence_template.model_copy(update={'id': 'operation', 'page': 1,
                     'text': '갑상선 수술 후 꼭 읽어주세요. 수술 날짜 12월 4일 오전 11:00'})]
    plan.instructions = []
    for key, text in rows:
        plan.evidence.append(evidence_template.model_copy(update={'id': key, 'page': 1, 'text': text}))
        plan.instructions.append(item_template.model_copy(deep=True, update={'instruction_id': key, 'text': text,
            'category': 'other' if key == 'rounds' else 'care', 'evidence_ids': [key, 'operation']}))
    plan.events = []
    for key, name, day, kind, at in [
        ('function', '갑상선 기능검사', '2026-12-21', 'exam', '11:15'),
        ('tg', '갑상선글로불린 검사', '2026-12-23', 'exam', '12:30'),
        ('calcium', '혈청 칼슘 및 부갑상선호르몬 검사', '2026-12-28', 'exam', None),
        ('followup', '갑상선내분비외과 진료', '2027-01-07', 'next_visit', '14:50'),
    ]:
        event = deepcopy(event_template)
        event.event_id, event.kind = key, kind
        event.fields.exam_name.value, event.fields.date.value, event.fields.department.value = name, day, '갑상선내분비외과'
        for field in [event.fields.exam_name, event.fields.date, event.fields.department]:
            field.evidence_ids = [key]
        if at:
            event.times[0].start, event.times[0].evidence_ids = at, [key]
        else:
            event.times = []
        plan.evidence.append(evidence_template.model_copy(update={'id': key, 'page': 2, 'text': f'{day} {at or ""} {name}'}))
        plan.events.append(event)
    text = '다음 갑상선내분비외과 진료 시 예약 안내지를 가져오세요.'
    plan.evidence.append(evidence_template.model_copy(update={'id': 'bring', 'page': 2, 'text': text}))
    plan.instructions.append(item_template.model_copy(deep=True, update={'instruction_id': 'bring', 'text': text,
        'category': 'bring', 'evidence_ids': ['bring', 'followup']}))
    return plan, req


def model_output(context):
    output = postop_output(context)
    for row in output['instructions']:
        after = row['instruction_id'] != 'bring'
        row.update(target_basis='document_care' if after else 'instruction',
                   event_category='surgery' if after else 'clinic',
                   category_quote=row['phase_quote'] if after else row['target_quote'],
                   category_evidence_id='operation' if after else 'followup')
        if row['instruction_id'] == 'rounds':
            # The row has no procedure name, but belongs to the source's aftercare section.
            row.update(target_quote=ROUNDS, evidence_id='rounds')
            for match in row['matches']:
                match['relation'] = 'unrelated'
    return output


def run_service(plan, request, change=lambda output, context: None):
    def model(context, client=None):
        output = model_output(context)
        change(output, context)
        return output, {}
    with patch.object(matching, 'call_model', side_effect=model):
        return {d.instruction_id: d for d in matching.match_preparations(plan, request).decisions}


class CareContextTests(unittest.TestCase):
    def test_full_demo_guide_keeps_thirteen_care_items_and_four_new_visits(self):
        plan, req = demo_fixture()
        before = plan.model_dump()
        with patch.object(matching, 'create_client', return_value=object()):
            results = run_service(plan, req)
        care = [d for key, d in results.items() if key != 'bring']
        self.assertEqual(len(care), 13)
        self.assertTrue(all(d.status == 'confirm' and d.ranked_keys == ['past'] for d in care))
        self.assertEqual(results['bring'].target_key, f'd:{plan.document_id}:followup')
        self.assertEqual(len(plan.events), 4)
        self.assertEqual(plan.model_dump(), before)

    def test_rounds_share_the_operation_question_but_followup_keeps_its_own_schedule(self):
        plan, req = fixture()
        before = plan.model_dump()
        results = run_service(plan, req)
        for key in ['care', 'care2', 'rounds']:
            decision = results[key]
            self.assertEqual((decision.status, decision.ranked_keys, decision.care_phase), ('confirm', ['past'], 'after'))
            self.assertEqual(decision.targets, [], 'existing surgery still requires user confirmation')
            self.assertEqual(decision.source_ids, results['care'].source_ids)
        self.assertEqual(results['bring'].target_key, f'd:{plan.document_id}:followup')
        self.assertNotEqual(results['bring'].source_ids, results['care'].source_ids)
        self.assertEqual(plan.model_dump(), before, 'keep text, times, conditions and visits unchanged')

    def test_source_context_and_target_survive_separate_model_batches(self):
        plan, req = fixture()
        with patch.object(matching, 'BATCH_MATCHES', 1), patch.object(matching, 'create_client', return_value=object()):
            results = run_service(plan, req, lambda output, context: self.assertTrue(context['source_documents']))
        self.assertEqual(results['rounds'].ranked_keys, ['past'])

    def test_explicit_target_or_conflict_is_not_overridden(self):
        def explicit(out, ctx):
            out['instructions'][-1]['target_basis'] = 'instruction'
        def conflict(out, ctx):
            next(m for m in out['instructions'][-1]['matches'] if m['key'] == 'past')['relation'] = 'conflict'
        def competing(out, ctx):
            next(m for m in out['instructions'][-1]['matches'] if m['key'] != 'past')['relation'] = 'possible'
        for change in [explicit, conflict, competing]:
            with self.subTest(change=change.__name__):
                plan, req = fixture()
                self.assertNotIn('past', run_service(plan, req, change)['rounds'].ranked_keys)

    def test_separate_document_cannot_borrow_the_operation_heading(self):
        plan, req = fixture()
        plan.evidence[-1].page = 2
        result = run_service(plan, req)['rounds']
        self.assertEqual(result.status, 'unresolved')
        self.assertEqual(result.ranked_keys, [])
        self.assertEqual(result.care_phase, 'unspecified')

    def test_explicit_followup_on_same_sheet_is_not_inherited(self):
        plan, req = fixture()
        for e in plan.evidence:
            e.page = 1
        results = run_service(plan, req)
        self.assertEqual(results['bring'].target_key, f'd:{plan.document_id}:followup')
        self.assertEqual(results['rounds'].ranked_keys, ['past'])

    def test_different_date_is_still_rejected_by_normal_validation(self):
        plan, req = fixture()
        plan.instructions[-1].text = '2026년 12월 9일 수술 후 ' + ROUNDS
        result = run_service(plan, req)['rounds']
        self.assertEqual(result.reason, 'date_conflict')
        self.assertEqual(result.ranked_keys, [])
        self.assertEqual(result.targets, [])

    def test_incomplete_comparison_is_not_filled_in(self):
        plan, req = fixture()
        def incomplete(out, ctx):
            out['instructions'][-1]['matches'].pop()
        self.assertEqual(run_service(plan, req, incomplete)['rounds'].reason, 'incomplete_comparison')

    def test_conflicting_section_anchors_are_not_resolved_by_majority(self):
        plan, req = fixture()
        context = matching.build_context(plan, req)
        output = model_output(context)
        decisions = matching.validate_matches(plan, context, output)
        # Two validated targets in one claimed section must not supply a default to the third item.
        decisions[1].targets[0].key = 'different-operation'
        before = deepcopy(output)
        result = matching.inherit_care_targets(context, output, decisions, matching._quoted, matching.instruction_category)
        self.assertEqual(result, before)
        self.assertEqual(output, before)


if __name__ == '__main__':
    unittest.main()
