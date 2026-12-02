"""Compare plain-language deployments; default is offline planning, --execute calls Azure."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from eval import plain_comparison as exp
from server.services import plain_guide as plain


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--dataset', type=Path, default=ROOT/'eval/fixtures/plain_comparison.dev.jsonl')
    p.add_argument('--config', type=Path, default=ROOT/'eval/fixtures/plain_comparison.models.json')
    p.add_argument('--deployments', nargs='+', help='Explicit subset of config deployments')
    p.add_argument('--split', choices=['dev', 'test'], default='dev')
    p.add_argument('--max-cases', type=int, default=2)
    p.add_argument('--repetitions', type=int, default=1)
    p.add_argument('--seed', type=int, default=20261202)
    p.add_argument('--timeout', type=float, default=35)
    p.add_argument('--max-completion-tokens', type=int, default=4096)
    p.add_argument('--input-token-allowance', type=int, default=16000)
    p.add_argument('--min-model-interval', type=float, default=63)
    p.add_argument('--max-budget-usd', type=float, default=5)
    p.add_argument('--prompt-file', type=Path, help='Exact historical prompt for a separate prompt-effect run')
    p.add_argument('--prompt-label', default='current')
    p.add_argument('--out', type=Path)
    p.add_argument('--final-test', action='store_true')
    p.add_argument('--execute', action='store_true')
    return p


def prepare(args):
    import math
    if not 1 <= args.max_cases <= 100 or not 1 <= args.repetitions <= 10:
        raise ValueError('max-cases 1..100 and repetitions 1..10 required.')
    if any(not math.isfinite(x) or x <= 0 for x in [args.timeout, args.max_budget_usd]) or args.min_model_interval < 0 or not math.isfinite(args.min_model_interval):
        raise ValueError('Invalid timeout, budget or interval.')
    if not 1 <= args.max_completion_tokens <= 16000 or not 1 <= args.input_token_allowance <= 100000:
        raise ValueError('Invalid token limits.')
    config = exp.read_json(args.config)
    exp.validate_config(config)
    models = config['models']
    if args.deployments:
        if len(set(args.deployments)) != len(args.deployments) or set(args.deployments)-{m['deployment'] for m in models}:
            raise ValueError('Unknown or duplicate deployment selection.')
        models = [m for m in models if m['deployment'] in args.deployments]
    cases = exp.load_cases(args.dataset, args.split, args.max_cases, args.final_test)
    prompt = args.prompt_file.read_text(encoding='utf-8-sig') if args.prompt_file else plain.SYSTEM_PROMPT
    if not prompt.strip():
        raise ValueError('Empty prompt.')
    state = exp.git_state(ROOT)
    if args.split == 'test' and state['dirty']:
        raise ValueError('Final TEST requires a clean committed checkout.')
    # Conservative local input screening, not a provider tokenizer or a hard billing cap.
    for case in cases:
        wire = json.dumps({'prompt':prompt, 'schema':plain.OUTPUT_SCHEMA, 'payload':exp.payload(case)}, ensure_ascii=False)
        if len(wire.encode('utf-8'))+512 > args.input_token_allowance:
            raise ValueError('Input byte envelope exceeds token allowance; review limits before execution.')
    jobs = exp.make_schedule(cases, models, args.repetitions, args.seed)
    rates = {m['deployment']:m for m in models}
    reservation = sum(exp.upper_allowance(rates[j['deployment']], args.input_token_allowance, args.max_completion_tokens) for j in jobs)
    if reservation > args.max_budget_usd:
        raise ValueError(f'Planned token allowance ${reservation:.4f} exceeds budget ${args.max_budget_usd:.4f}.')
    source_paths = ['server/services/plain_guide.py', 'server/data/medicine_terms.json',
                    'eval/plain_comparison.py', 'eval/run_plain_comparison.py']
    return {'experiment_version':exp.VERSION, 'created_utc':datetime.now(timezone.utc).isoformat(), 'git':state,
            'dataset_sha256':exp.digest(args.dataset.read_bytes()), 'selected_cases_sha256':exp.digest(cases),
            'config':config, 'selected_models':models, 'cases':cases, 'schedule':jobs, 'prompt':prompt,
            'prompt_label':args.prompt_label, 'prompt_sha256':exp.digest(prompt.encode('utf-8')),
            'schema':plain.OUTPUT_SCHEMA, 'schema_sha256':exp.digest(plain.OUTPUT_SCHEMA),
            'source_hashes':{p:exp.digest((ROOT/p).read_bytes()) for p in source_paths},
            'settings':{'timeout_seconds':args.timeout, 'max_completion_tokens':args.max_completion_tokens,
                        'input_token_allowance':args.input_token_allowance, 'min_model_interval_seconds':args.min_model_interval,
                        'seed':args.seed, 'repetitions':args.repetitions, 'split':args.split,
                        'reasoning_effort':'provider_default_not_explicitly_set', 'sdk_retries':0,
                        'application_cache':'bypassed', 'provider_prompt_cache':'not_controlled; usage recorded'},
            'planned_call_count':len(jobs), 'token_cost_allowance_usd':reservation, 'budget_usd':args.max_budget_usd,
            'pricing_note':'User-supplied public short-context rates, not invoice rates. Cache-write charges, tax and FX not included. Allowance is a planning guard, not an Azure spending limit.'}


def create_client(args):
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(ROOT/'server/.env', encoding='utf-8-sig')
    load_dotenv(ROOT/'.env', encoding='utf-8-sig')
    endpoint = os.environ.get('AZURE_OPENAI_ENDPOINT', '').rstrip('/')
    key = os.environ.get('AZURE_OPENAI_KEY', '')
    if not endpoint.startswith('https://') or not key:
        raise ValueError('Azure endpoint/key missing; keys are never written to experiment files.')
    base = endpoint+'/' if endpoint.endswith('/openai/v1') else endpoint+'/openai/v1/'
    return OpenAI(api_key=key, base_url=base, max_retries=0, timeout=args.timeout)


def call_once(client, model, case, plan, call_id):
    started = time.perf_counter()
    record = {'call_id':call_id, 'case_id':case['case_id'], 'deployment':model['deployment'],
              'started_utc':datetime.now(timezone.utc).isoformat()}
    try:
        response = client.chat.completions.create(model=model['deployment'],
            messages=[{'role':'system','content':plan['prompt']},
                      {'role':'user','content':json.dumps(exp.payload(case),ensure_ascii=False)}],
            response_format={'type':'json_schema','json_schema':{'name':'plain_guides','strict':True,'schema':plan['schema']}},
            max_completion_tokens=plan['settings']['max_completion_tokens'])
        choice = response.choices[0]
        usage = response.usage.model_dump(mode='json') if response.usage else None
        record.update(provider_model=response.model, provider_response_id=response.id, usage=usage,
                      finish_reason=choice.finish_reason, raw_content=choice.message.content,
                      assessment=exp.assess_output(case, choice.message.content, choice.finish_reason, getattr(choice.message,'refusal',None)),
                      estimated_token_cost_usd=exp.estimate_usage_cost(usage,model))
        record['status'] = record['assessment']['status']
        record['input_allowance_exceeded'] = bool(usage and usage.get('prompt_tokens',0)>plan['settings']['input_token_allowance'])
    except Exception as error:
        # Never log exception bodies, credentials, provider messages or request headers.
        record.update(status='request_error', error_type=type(error).__name__,
                      http_status=getattr(error,'status_code',None), usage=None, estimated_token_cost_usd=None)
    record['call_seconds'] = round(time.perf_counter()-started,3)
    return record


def execute(args, plan, client):
    out = args.out or ROOT/'data/plain-comparison'/datetime.now().strftime('%Y%m%d-%H%M%S')
    out.mkdir(parents=True, exist_ok=False)  # Never resume or overwrite an uncertain paid request.
    exp.write_json(out/'plan.json',plan)
    (out/'calls').mkdir()
    cases = {c['case_id']:c for c in plan['cases']}
    models = {m['deployment']:m for m in plan['selected_models']}
    records, last_started = [], {}
    reserved = 0
    for job in plan['schedule']:
        for path, expected in plan['source_hashes'].items():
            if exp.digest((ROOT/path).read_bytes()) != expected:
                raise ValueError('Experiment source changed during run; no further requests sent.')
        model = models[job['deployment']]
        allowance = exp.upper_allowance(model,args.input_token_allowance,args.max_completion_tokens)
        if reserved+allowance > args.max_budget_usd+1e-9:
            break
        pause = max(0,args.min_model_interval-(time.monotonic()-last_started.get(job['deployment'],-1e10)))
        if pause:
            print(f'Waiting {pause:.1f}s for deployment pacing',flush=True)
            until=time.monotonic()+pause
            while time.monotonic()<until:
                time.sleep(min(1,max(0,until-time.monotonic())))
        call_id=uuid.uuid4().hex
        reserved+=allowance
        last_started[job['deployment']]=time.monotonic()
        start={'call_id':call_id,**job,'status':'calling','token_allowance_usd':allowance}
        exp.write_json(out/'calls'/f'{call_id}.json',start)
        record={**call_once(client,model,cases[job['case_id']],plan,call_id),
                'repetition':job['repetition'],'token_allowance_usd':allowance,'pacing_seconds':round(pause,3)}
        exp.write_json(out/'calls'/f'{call_id}.json',record)
        records.append(record)
        exp.write_json(out/'results.json',records)
        print(f"{job['case_id']} {job['deployment']} repeat={job['repetition']} {record['status']} {record['call_seconds']}s",flush=True)
        if record.get('input_allowance_exceeded'):
            break
    exp.export_reviews(out,plan['cases'],records,args.seed)
    exp.write_json(out/'run-status.json',{'completed_calls':len(records),'planned_calls':len(plan['schedule']),
        'completed':len(records)==len(plan['schedule']),'reserved_token_allowance_usd':reserved,
        'human_review':'pending; automatic acceptance is not semantic accuracy'})
    return out


def main(argv=None):
    args=parser().parse_args(argv)
    plan=prepare(args)
    print(json.dumps({'mode':'execute' if args.execute else 'offline_plan','cases':len(plan['cases']),
        'deployments':[m['deployment'] for m in plan['selected_models']], 'calls':plan['planned_call_count'],
        'token_cost_allowance_usd':round(plan['token_cost_allowance_usd'],4),'prompt_sha256':plan['prompt_sha256'],
        'human_review':'required; example inputs are synthetic DEV and unreviewed'},ensure_ascii=False))
    if not args.execute:
        return 0
    client=create_client(args)
    plan['endpoint_sha256']=exp.digest(str(client.base_url).encode('utf-8'))
    try:
        out=execute(args,plan,client)
    finally:
        client.close()
    print('Saved '+str(out))
    return 0


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except ValueError as error:
        raise SystemExit(str(error))
