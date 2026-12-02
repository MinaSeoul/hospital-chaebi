"""Summarize stored plain-language runs and optional blinded human judgments; no API calls."""
import argparse
import csv
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from eval import plain_comparison as exp


def summarize(out):
    out=Path(out)
    plan=exp.read_json(out/'plan.json')
    records=[exp.read_json(p) for p in sorted((out/'calls').glob('*.json'))]
    mapping=exp.read_json(out/'review-map.json') if (out/'review-map.json').exists() else {}
    reviews={}
    if (out/'human-review.csv').exists():
        with (out/'human-review.csv').open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):
                bid=row['blind_id']
                if bid not in mapping or bid in reviews:
                    raise ValueError('Unknown or duplicate blind_id in human review.')
                if row['critical_error'] not in {'','yes','no'} or row['meaning_preserved'] not in {'','yes','no'}:
                    raise ValueError('Human judgment values must be yes/no or empty.')
                if row['readability_1_to_5'] not in {'','1','2','3','4','5'}:
                    raise ValueError('Readability must be 1..5 or empty.')
                reviews[bid]=row
    rows=[]
    for model in plan['selected_models']:
        name=model['deployment']
        calls=[r for r in records if r['deployment']==name]
        items=[i for c in calls for i in c.get('assessment',{}).get('items',[])]
        durations=[r['call_seconds'] for r in calls if isinstance(r.get('call_seconds'),(int,float))]
        known=[r['estimated_token_cost_usd'] for r in calls if r.get('estimated_token_cost_usd') is not None]
        human=[]
        for bid,link in mapping.items():
            if link['deployment']!=name or bid not in reviews:
                continue
            r=reviews[bid]
            complete=r['critical_error'] in {'yes','no'} and r['meaning_preserved'] in {'yes','no'} and bool(r['reviewer'].strip())
            if link['has_output']:
                complete=complete and r['readability_1_to_5'] in {'1','2','3','4','5'}
            if complete:
                human.append(r)
        expected_reviews=sum(1 for x in mapping.values() if x['deployment']==name)
        request_completed=len(calls)==len([j for j in plan['schedule'] if j['deployment']==name]) and all(r.get('status')!='calling' for r in calls)
        valid_outputs=all(r.get('status')=='completed' for r in calls) and bool(calls)
        human_complete=expected_reviews>0 and len(human)==expected_reviews
        # A missing/invalid model response prevents a complete quality comparison even if all existing rows were reviewed.
        quality_complete=request_completed and valid_outputs and human_complete
        sorted_durations=sorted(durations)
        p95=sorted_durations[max(0,__import__('math').ceil(.95*len(durations))-1)] if durations else None
        rows.append({'deployment':name,'model_expected':model['expected_model'],'calls_recorded':len(calls),
            'completed_outputs':sum(r.get('status')=='completed' for r in calls),
            'failed_or_incomplete_calls':sum(r.get('status')!='completed' for r in calls),
            'input_tokens':sum((r.get('usage') or {}).get('prompt_tokens',0) or 0 for r in calls),
            'output_tokens':sum((r.get('usage') or {}).get('completion_tokens',0) or 0 for r in calls),
            'items_with_parsed_output':len(items), 'server_rule_accepted':sum(i['validation_reason'] is None for i in items),
            'fallback_items':sum(i['uses_original_fallback'] for i in items),
            'mean_call_seconds':round(statistics.mean(durations),3) if durations else None,
            'p95_call_seconds':p95,
            'estimated_known_token_cost_usd':round(sum(known),8),
            'unpriced_call_count':len(calls)-len(known),
            'mean_known_token_cost_per_call_usd':round(sum(known)/len(known),8) if known else None,
            'human_reviews_completed':len(human),'human_reviews_expected':expected_reviews,
            'quality_comparison_complete':quality_complete,
            'human_critical_errors_observed':sum(r['critical_error']=='yes' for r in human) if human else None,
            'human_meaning_preserved_observed':sum(r['meaning_preserved']=='yes' for r in human) if human else None,
            'human_mean_readability':round(statistics.mean(int(r['readability_1_to_5']) for r in human if r['readability_1_to_5']),3)
                if any(r['readability_1_to_5'] for r in human) else None})
    report={'experiment_version':plan['experiment_version'],'split':plan['settings']['split'],
        'prompt_sha256':plan['prompt_sha256'],'models':rows,
        'selection':'Not automatically selected. Predeclare safety/readability/latency thresholds and inspect failures before cost comparison.',
        'limitations':['Rule acceptance is not semantic accuracy. Human readability is reviewer judgment, not measured elderly-user comprehension.',
            'Token cost is an estimate from configured rates; cache-write charges/tax/FX excluded. Failed calls may still be billed.',
            'Timeout and output cap are equal evaluation settings and differ from the production plain endpoint default.',
            'Per-call totals are per case bundle, not per uploaded document unless the dataset explicitly maps them one-to-one.',
            'P95 is descriptive and unstable for small samples. Do not infer statistical equivalence.']}
    exp.write_json(out/'comparison.json',report)
    with (out/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);args=p.parse_args()
    print(json.dumps(summarize(args.run),ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
