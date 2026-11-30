"""비교군 A 실행기. 기본은 점검만 하고(호출 없음), --execute를 줘야 모델을 호출한다."""
import argparse
import datetime
import json
import os
import sys
from pathlib import Path

from . import variant_a
from .cli import ROOT, add_selection_args, prepare_git, select_documents, usage_cost_krw
from .stages import sha256_bytes, sha256_file, write_json


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description='비교군 A: 가린 이미지를 상용 멀티모달 모델에 단독으로 보내 출력. 기본은 점검만(호출 없음).')
    add_selection_args(p)
    p.add_argument('--deployment', help='A에 쓸 모델 배포 이름 (환경 변수 A_AZURE_OPENAI_DEPLOYMENT도 가능). 모델이 확정되기 전에는 지정하지 않는다')
    p.add_argument('--detail', default='auto', choices=['auto', 'low', 'high'], help='이미지 상세도. B와 같게 맞춘다')
    p.add_argument('--max-completion-tokens', type=int, default=8000)
    p.add_argument('--est-a-krw', type=float, default=45.0,
                   help='A 1장 추정(가정): OCR 줄 목록이 없어 B의 Vision(약 52원)보다 입력이 적다고 보고 둔 값. 실측 전')
    return p


def default_call(deployment: str, args):
    """환경 변수에서 접속 값을 읽어 호출 함수를 만든다. 값은 출력하거나 기록하지 않는다."""
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(ROOT / 'server/.env')
    endpoint = os.environ.get('A_AZURE_OPENAI_ENDPOINT') or os.environ.get('AZURE_OPENAI_ENDPOINT', '')
    key = os.environ.get('A_AZURE_OPENAI_KEY') or os.environ.get('AZURE_OPENAI_KEY', '')
    if not endpoint or not key:
        raise SystemExit('접속 값이 없습니다: A_AZURE_OPENAI_ENDPOINT/KEY 또는 AZURE_OPENAI_ENDPOINT/KEY (server/.env)')
    base = endpoint.rstrip('/')
    base = base + '/' if base.endswith('/openai/v1') else base + '/openai/v1/'
    client = OpenAI(api_key=key, base_url=base, timeout=float(os.environ.get('VISION_TIMEOUT_SECONDS', '75')), max_retries=0)
    return lambda image: variant_a.call_model(client, deployment, image, args.detail, args.max_completion_tokens)


def cache_key(image_sha: str, deployment: str, detail: str) -> str:
    identity = {'image': image_sha, 'deployment': deployment, 'detail': detail,
                'prompt': variant_a.A_PROMPT_SHA, 'schema': variant_a.A_SCHEMA_SHA}
    return sha256_bytes(json.dumps(identity, sort_keys=True).encode('utf-8'))


def load_cached(raw_dir: Path, doc_id: str, key: str | None) -> dict | None:
    path = raw_dir / f'{doc_id}.a.json'
    if not path.is_file():
        return None
    record = json.loads(path.read_text(encoding='utf-8'))
    return record if key is None or record.get('key') == key else None


def main(argv=None, call=None) -> int:
    """call: (이미지 bytes) -> (출력 dict, 사용량 dict, 초). 시험에서는 가짜로 바꾼다."""
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    args = build_parser().parse_args(argv)
    deployment = args.deployment or os.environ.get('A_AZURE_OPENAI_DEPLOYMENT', '')
    raw_dir = args.out / 'A_raw'
    selected, notes = select_documents(args)
    for note in notes[:15]:
        print(f'  - {note}')
    if len(notes) > 15:
        print(f'  - ... 그 밖에 {len(notes) - 15}건')
    if not selected:
        print('실행할 문서가 없습니다. --ids, --usage를 확인하세요.')
        return 2
    git, refusal = prepare_git(args)
    if refusal:
        print(refusal)
        return 2

    rows = [(doc, args.masked_root / doc['masked']) for doc in selected]
    need = sum(1 for doc, _ in rows if load_cached(raw_dir, doc['doc_id'], None) is None)
    estimate = need * args.est_a_krw
    print(f'대상 {len(selected)}건 | A 호출 {need}건 | 추정 비용 약 {estimate:,.0f}원 (단가는 가정값) '
          f'| 모델: {deployment or "(미지정)"}')
    missing = [str(path) for _, path in rows if not path.is_file()]
    if missing:
        print(f'가림본 이미지가 없는 문서 {len(missing)}건: {missing[:3]}')
        return 2
    if not args.execute:
        print('점검만 했습니다. 호출하려면 모델을 --deployment로 지정하고 --execute를 붙이세요. '
              '(이미 저장된 결과는 다시 호출하지 않습니다)')
        return 0
    if not deployment:
        print('A에 쓸 모델이 지정되지 않았습니다. 팀에서 A 모델을 확정한 뒤 --deployment로 지정하세요.')
        return 2
    if args.max_cost_krw is not None and estimate > args.max_cost_krw:
        print(f'추정 비용이 한도({args.max_cost_krw:,.0f}원)를 넘어 실행하지 않습니다. --max-docs로 줄이거나 한도를 조정하세요.')
        return 2

    call = call or default_call(deployment, args)
    spent, records = 0.0, []
    for doc, image_path in rows:
        doc_id = doc['doc_id']
        record = {'doc_id': doc_id, 'usage': doc['usage'], 'masked': doc['masked'], 'warning': doc['warning'],
                  'a': None, 'error': None}
        records.append(record)
        try:
            image = image_path.read_bytes()
            image_sha = sha256_file(image_path)
            record['image_sha256'] = image_sha
            key = cache_key(image_sha, deployment, args.detail)
            cached = load_cached(raw_dir, doc_id, key)
            record['a'] = 'cached' if cached else 'called'
            if cached is None:
                output, usage, seconds = call(image)
                cached = {'key': key, 'document_id': doc_id, 'deployment': deployment, 'output': output,
                          'usage': usage, 'elapsed_seconds': seconds}
                write_json(raw_dir / f'{doc_id}.a.json', cached)
                spent += usage_cost_krw(usage, args) or args.est_a_krw
            record['tokens'] = {k: (cached.get('usage') or {}).get(k) for k in ('prompt_tokens', 'completion_tokens')}
            record['seconds'] = cached.get('elapsed_seconds')
            write_json(args.out / 'A' / f'{doc_id}.plan.json', variant_a.a_to_plan(cached['output'], doc_id))
        except Exception as error:  # 한 문서가 실패해도 나머지는 계속한다. 같은 호출을 자동으로 다시 보내지 않는다.
            record['error'] = f'{type(error).__name__}: {str(error)[:200]}'
        print(f"{doc_id}: A {record['a']}" + (f" | 실패 {record['error']}" if record['error'] else ''))
        if args.max_cost_krw is not None and spent >= args.max_cost_krw:
            print(f'비용 한도 {args.max_cost_krw:,.0f}원에 도달해 멈춥니다.')
            break

    done = sum(1 for r in records if not r['error'])
    manifest = {
        'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'git': git, 'python': sys.version.split()[0],
        'variant': 'A', 'deployment': deployment, 'detail': args.detail,
        'prompt_sha256': variant_a.A_PROMPT_SHA, 'schema_sha256': variant_a.A_SCHEMA_SHA,
        'ocr_used': False, 'server_validation_used': False,
        'usage_values': sorted(set(args.usage or ['dev'])), 'final_test': args.final_test,
        'selected': len(selected), 'processed': len(records), 'succeeded': done,
        'estimated_cost_krw': round(spent), 'prices_are_assumptions': True, 'documents': records,
    }
    stamp = datetime.datetime.now().strftime('%Y%m%dT%H%M%S')
    write_json(args.out / 'manifests' / f'runA-{stamp}.json', manifest)
    print(f'완료 {done}/{len(records)}건 | 사용 추정 약 {spent:,.0f}원 | 기록: {args.out / "manifests"}')
    return 0 if done == len(records) else 1
