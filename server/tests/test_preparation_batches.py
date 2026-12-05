"""Long guides are compared in small parallel batches so the model answer fits its limits."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from server.schemas.visit_plan import VisitPlan
from server.services import preparation_matching as matching
from server.tests.test_preparation_matching import candidate, proposal, request, sample_plan


def long_plan(count):
    data = sample_plan().model_dump(mode='json')
    template = data['instructions'][0]
    data['instructions'] = [dict(template, instruction_id=f'i{n}', text=f'검사 전 준비 {n}번을 지켜 주세요.')
                            for n in range(count)]
    return VisitPlan.model_validate_json(json.dumps(data))


class BatchTests(unittest.TestCase):
    def test_batch_size_follows_candidate_count(self):
        def sizes(instructions, candidates):
            context = {'instructions': list(range(instructions)), 'candidates': list(range(candidates))}
            return [len(part) for part in matching.batches(context)]
        self.assertEqual(sizes(5, 1), [5])
        self.assertEqual(sizes(20, 1), [8, 8, 4])
        self.assertEqual(sizes(20, 6), [6, 6, 6, 2])
        self.assertEqual(sizes(6, 40), [1] * 6)
        self.assertEqual(sizes(0, 3), [0])

    def test_long_guide_is_split_and_every_instruction_is_decided(self):
        plan = long_plan(20)
        req = request(*[candidate(f'c{n}') for n in range(6)])
        seen = []
        def model(context, client=None):
            seen.append(([i['instruction_id'] for i in context['instructions']], [c['key'] for c in context['candidates']]))
            return proposal(context), {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}
        with patch.object(matching, 'create_client', return_value=object()), \
                patch.object(matching, 'call_model', side_effect=model):
            result = matching.match_preparations(plan, req)
        self.assertEqual(len(seen), 4)
        self.assertTrue(all(len(ids) <= 6 and len(keys) == 6 for ids, keys in seen))
        self.assertEqual(sorted(i for ids, _ in seen for i in ids), sorted(f'i{n}' for n in range(20)))
        self.assertEqual({d.instruction_id for d in result.decisions}, {f'i{n}' for n in range(20)})
        self.assertEqual(result.usage['total_tokens'], 60)

    def test_one_failed_batch_fails_the_comparison(self):
        calls = []
        def model(context, client=None):
            calls.append(1)
            if len(calls) == 2:
                raise ValueError('Incomplete linking response')
            return proposal(context), {}
        with patch.object(matching, 'create_client', return_value=object()), \
                patch.object(matching, 'call_model', side_effect=model), self.assertRaises(ValueError):
            matching.match_preparations(long_plan(20), request(*[candidate(f'c{n}') for n in range(6)]))

    def test_model_call_asks_for_short_reasoning(self):
        captured = {}
        message = SimpleNamespace(content='{"instructions": []}', refusal=None)
        response = SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop', message=message)], usage=None)
        def create(**kwargs):
            captured.update(kwargs)
            return response
        client = SimpleNamespace(with_options=lambda **_: SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
        with patch.object(matching, 'deployment_name', return_value='model'):
            matching.call_model({'instructions': []}, client)
        self.assertEqual(captured['reasoning_effort'], 'low')


if __name__ == '__main__':
    unittest.main()
