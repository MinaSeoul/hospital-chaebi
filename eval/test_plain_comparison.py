"""Offline regression checks: fake SDK responses only, never Azure calls."""
import csv
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from contextlib import redirect_stdout

from eval import plain_comparison as exp
from eval import run_plain_comparison as runner
from eval.summarize_plain_comparison import summarize


CASE={'case_id':'C1','split':'dev','contains_personal_data':False,'reviewed':False,
      'items':[{'id':'i1','category':'bring','text':'안내문을 가져오세요.','condition':None,'protected_terms':[]}]}


def fake_response(content, finish='stop', usage=None):
    usage=usage or {'prompt_tokens':1000,'completion_tokens':100,'prompt_tokens_details':{'cached_tokens':200},
                    'completion_tokens_details':{'reasoning_tokens':40}}
    return SimpleNamespace(id='fake-response',model='fake-model',
        choices=[SimpleNamespace(finish_reason=finish,message=SimpleNamespace(content=content,refusal=None))],
        usage=SimpleNamespace(model_dump=lambda **kwargs:usage))


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        git_state = patch.object(exp, 'git_state', return_value={'head': 'offline-test', 'dirty': False})
        git_state.start()
        self.addCleanup(git_state.stop)

    def args(self,*extra):
        return runner.parser().parse_args(['--deployments','plain-sol','--max-cases','1','--min-model-interval','0',*extra])

    def test_default_plan_never_creates_a_client(self):
        with patch.object(runner,'create_client') as create,redirect_stdout(io.StringIO()):
            self.assertEqual(runner.main([]),0)
        create.assert_not_called()

    def test_budget_stops_before_client_creation(self):
        with patch.object(runner,'create_client') as create:
            with self.assertRaisesRegex(ValueError,'exceeds budget'):
                runner.main(['--execute','--max-budget-usd','0.000001'])
        create.assert_not_called()

    def test_final_test_rejects_unreviewed_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'cases.jsonl';p.write_text(json.dumps({**CASE,'split':'test'}),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'reviewer-confirmed'):
                exp.load_cases(p,'test',1,True)

    def test_final_test_rejects_dirty_checkout_even_if_source_reviewed(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'cases.jsonl'
            p.write_text(json.dumps({**CASE,'split':'test','reviewed':True,'reviewer':'reviewer'}),encoding='utf-8')
            args=self.args('--dataset',str(p),'--split','test','--final-test')
            with patch.object(exp,'git_state',return_value={'head':'fake','dirty':True}):
                with self.assertRaisesRegex(ValueError,'clean committed'):
                    runner.prepare(args)

    def test_schedule_pairs_every_case_model_and_repeat(self):
        jobs=exp.make_schedule([CASE,{**CASE,'case_id':'C2'}],[{'deployment':'a'},{'deployment':'b'}],3,7)
        self.assertEqual(len(jobs),12)
        self.assertEqual(jobs,exp.make_schedule([CASE,{**CASE,'case_id':'C2'}],[{'deployment':'a'},{'deployment':'b'}],3,7))
        self.assertEqual(len({(j['case_id'],j['deployment'],j['repetition']) for j in jobs}),12)

    def test_cost_discounts_cached_input_and_does_not_double_count_reasoning(self):
        model=exp.read_json(runner.ROOT/'eval/fixtures/plain_comparison.models.json')['models'][0]
        usage={'prompt_tokens':1000,'completion_tokens':100,'prompt_tokens_details':{'cached_tokens':200},
               'completion_tokens_details':{'reasoning_tokens':40}}
        self.assertAlmostEqual(exp.estimate_usage_cost(usage,model),.00262)
        self.assertIsNone(exp.estimate_usage_cost(None,model))

    def test_changed_number_triggers_original_fallback(self):
        case={**CASE,'items':[{'id':'i1','category':'arrival','text':'30분 전에 오세요.','condition':None}]}
        r=exp.assess_output(case,json.dumps({'items':[{'id':'i1','plain_text':'10분 전에 오세요.'}]}),'stop')
        self.assertEqual(r['status'],'completed')
        self.assertEqual(r['items'][0]['validation_reason'],'numbers_changed')
        self.assertEqual(r['items'][0]['display_text'],'30분 전에 오세요.')

    def test_unknown_missing_and_duplicate_ids_are_invalid(self):
        for rows in [[],[{'id':'other','plain_text':'x'}],[{'id':'i1','plain_text':'x'}]*2]:
            self.assertEqual(exp.assess_output(CASE,json.dumps({'items':rows}),'stop')['status'],'invalid_response')

    def test_truncation_and_refusal_are_not_quality_success(self):
        self.assertEqual(exp.assess_output(CASE,'{}','length')['status'],'incomplete_response')
        self.assertEqual(exp.assess_output(CASE,'{}','stop','refused')['status'],'incomplete_response')

    def test_error_body_is_not_written_and_sdk_is_not_retried(self):
        args=self.args();plan=runner.prepare(args);client=Mock()
        client.chat.completions.create.side_effect=RuntimeError('secret-key-and-provider-body')
        r=runner.call_once(client,plan['selected_models'][0],CASE,plan,'fake-call')
        self.assertEqual(r['status'],'request_error')
        self.assertNotIn('secret-key',json.dumps(r))
        self.assertEqual(client.chat.completions.create.call_count,1)

    def test_fake_execution_produces_blind_review_without_auto_accuracy(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'run';args=self.args('--out',str(dest));plan=runner.prepare(args)
            case=plan['cases'][0]
            answer={'items':[{'id':i['id'],'plain_text':i['text']} for i in case['items']]}
            client=Mock();client.chat.completions.create.return_value=fake_response(json.dumps(answer))
            with redirect_stdout(io.StringIO()):runner.execute(args,plan,client)
            request=client.chat.completions.create.call_args.kwargs
            self.assertEqual(request['model'],'plain-sol')
            self.assertEqual(request['max_completion_tokens'],4096)
            with (dest/'human-review.csv').open(encoding='utf-8-sig',newline='') as f:
                reviews=list(csv.DictReader(f))
            self.assertNotIn('deployment',reviews[0])
            report=summarize(dest)['models'][0]
            self.assertFalse(report['quality_comparison_complete'])
            self.assertIsNone(report['human_critical_errors_observed'])
            for row in reviews:
                row.update(critical_error='no',meaning_preserved='yes',readability_1_to_5='4',reviewer='tester')
            with (dest/'human-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fieldnames=exp.REVIEW_FIELDS);w.writeheader();w.writerows(reviews)
            report=summarize(dest)['models'][0]
            self.assertTrue(report['quality_comparison_complete'])
            self.assertEqual(report['human_mean_readability'],4)
            self.assertEqual(report['human_critical_errors_observed'],0)
            with self.assertRaises(FileExistsError):runner.execute(args,plan,client)
            self.assertEqual(client.chat.completions.create.call_count,1)

    def test_failed_request_remains_unpriced_in_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/'run';args=self.args('--out',str(dest));plan=runner.prepare(args)
            client=Mock();client.chat.completions.create.side_effect=TimeoutError('private')
            with redirect_stdout(io.StringIO()):runner.execute(args,plan,client)
            r=summarize(dest)['models'][0]
            self.assertEqual(r['unpriced_call_count'],1)
            self.assertEqual(r['failed_or_incomplete_calls'],1)
            self.assertFalse(r['quality_comparison_complete'])


if __name__=='__main__':unittest.main()
