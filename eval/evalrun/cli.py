"""A/B/C 실행기. 기본은 점검만 하고(호출 없음), --execute를 줘야 Azure를 호출한다."""
import argparse
import csv
import datetime
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

from .stages import (
    Services, build_document, load_ocr_input, load_vision, make_outputs, run_ocr, run_vision, sha256_file,
    vision_key, write_json,
)

ROOT = Path(__file__).resolve().parents[2]
VARIANT_DIRS = ('B0', 'B', 'C')


def _csv_rows(path: Path) -> list[dict]:
    with open(path, encoding='utf-8-sig', newline='') as handle:
        return [{(k or '').strip(): v for k, v in row.items()} for row in csv.DictReader(handle)]


def add_selection_args(p: argparse.ArgumentParser) -> None:
    """실행할 문서를 고르고 호출을 통제하는 공통 옵션 (B0/B/C 실행기와 A 실행기가 함께 쓴다)."""
    p.add_argument('--id-map', type=Path, default=Path('data/eval/id_map.csv'), help='문서ID↔가림본 경로 대응표')
    p.add_argument('--masked-root', type=Path, default=Path('data/eval/masked'), help='가림본 폴더')
    p.add_argument('--docs', type=Path, default=Path('data/eval/docs.csv'), help='평가시트 ① 문서별 CSV (용도 확인용)')
    p.add_argument('--out', type=Path, default=Path('data/eval/runs'), help='결과 폴더')
    p.add_argument('--ids', action='append', help='실행할 문서ID (쉼표로 여러 개, 여러 번 지정 가능)')
    p.add_argument('--ids-file', type=Path, help='문서ID 목록 파일 (한 줄에 하나)')
    p.add_argument('--usage', action='append', help='실행할 용도 값. 기본: dev')
    p.add_argument('--final-test', action='store_true', help='최종 TEST 실행 허용 (용도 test를 실행할 때만). '
                   '커밋되지 않은 변경이 있으면 --execute를 거절한다')
    p.add_argument('--require-commit', action='append', metavar='커밋',
                   help='이 커밋(수정)이 현재 코드(HEAD)에 포함돼 있는지 실행 기록에 남긴다. 여러 번 지정 가능. '
                        '포함 여부는 기록만 하고 막지 않으며, 찾을 수 없는 커밋은 오류로 멈춘다')
    p.add_argument('--max-docs', type=int, help='앞에서부터 이 개수까지만')
    p.add_argument('--execute', action='store_true', help='실제로 Azure를 호출한다 (비용 발생)')
    p.add_argument('--max-cost-krw', type=float, help='추정 비용이 이 금액을 넘으면 실행하지 않고, 실행 중 넘으면 멈춘다')
    p.add_argument('--price-input', type=float, default=2.0, help='입력 100만 토큰당 USD (가정, 실제 단가 확인 필요)')
    p.add_argument('--price-output', type=float, default=10.0, help='출력 100만 토큰당 USD (가정, 실제 단가 확인 필요)')
    p.add_argument('--exchange-rate', type=float, default=1450.0)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description='가림 이미지 → OCR → Vision → B0/B/C 출력. 기본은 점검만(호출 없음).')
    add_selection_args(p)
    p.add_argument('--ocr-dir', type=Path, help='OCR 입력 폴더 ({문서ID}.ocr-input.json). 기본: <out>/ocr')
    p.add_argument('--layer', help='C용 검증·최적화 레이어: 모듈경로:함수 (plan, context) -> plan')
    p.add_argument('--est-layout-krw', type=float, default=20.0,
                   help='Layout 1장 추정(가정): 11/23 시험 2장 약 75원에서 Vision 17원을 뺀 값. 실측하지 않음')
    p.add_argument('--est-vision-krw', type=float, default=50.0,
                   help='Vision 1장 추정(가정): 11/28 DEV 8건 실측 평균 약 51원 (토큰 단가 가정 기준)')
    return p


def select_documents(args) -> tuple[list[dict], list[str]]:
    id_map = {row['문서ID']: row for row in _csv_rows(args.id_map)}
    usage = {row['문서ID']: (row.get('용도') or '').strip() for row in _csv_rows(args.docs)}
    wanted = [x.strip() for chunk in args.ids or [] for x in chunk.split(',') if x.strip()]
    if args.ids_file:
        wanted += [line.strip() for line in args.ids_file.read_text(encoding='utf-8').splitlines() if line.strip()]
    allowed = set(args.usage or ['dev'])
    notes, selected = [], []
    for doc_id in wanted or sorted(id_map):
        if doc_id not in id_map:
            notes.append(f'{doc_id}: 대응표에 없음')
            continue
        value = usage.get(doc_id, '')
        if value == 'test' and not args.final_test:
            notes.append(f'{doc_id}: 용도가 test라서 건너뜀 (--final-test 필요)')
            continue
        if value not in allowed:
            notes.append(f'{doc_id}: 용도 "{value}"는 대상이 아님 (--usage {value} 로 지정 가능)')
            continue
        selected.append({'doc_id': doc_id, 'usage': value, 'masked': id_map[doc_id]['가림본경로'],
                         'warning': id_map[doc_id].get('경고', '')})
    if args.max_docs is not None:
        selected = selected[:args.max_docs]
    return selected, notes


def load_layer(spec: str | None):
    if not spec:
        return None
    module, _, name = spec.partition(':')
    if not module or not name:
        raise SystemExit('--layer는 모듈경로:함수 형식이어야 합니다. 예: eval.layer.validate:apply')
    sys.path.insert(0, str(ROOT))
    return getattr(importlib.import_module(module), name)


def default_services() -> Services:
    import asyncio
    import hashlib

    from dotenv import load_dotenv
    load_dotenv(ROOT / 'server/.env')
    load_dotenv(ROOT / '.env', encoding='utf-8-sig')
    sys.path.insert(0, str(ROOT))

    from server.services import vision
    from server.services.document_intelligence import analyze_layout
    from server.services.layout_ocr import prepare_layout_input
    from server.services.plan_builder import build_plan
    from server.services.visual_reading import PROMPT as READING_PROMPT, VERSION as READING_VERSION
    return Services(
        analyze_layout=lambda data: asyncio.run(analyze_layout(data)),
        interpret=vision.interpret_document,
        build_plan=build_plan,
        collect_evidence=vision.collect_evidence,
        render_evidence=vision.render_evidence,
        prepare_layout_input=prepare_layout_input,
        ocr_requires_page_review=vision.ocr_requires_page_review,
        document_input=vision.DocumentInput,
        page_input=vision.PageInput,
        identity={
            'deployment': os.environ.get('AZURE_OPENAI_DEPLOYMENT', ''),
            'detail': os.environ.get('VISION_IMAGE_DETAIL', 'auto'),
            'prompt': hashlib.sha256(vision.SYSTEM_PROMPT.encode('utf-8')).hexdigest(),
            'schema': hashlib.sha256(json.dumps(vision.OUTPUT_SCHEMA, sort_keys=True).encode('utf-8')).hexdigest(),
            'reading_version': READING_VERSION,
            'reading_prompt': hashlib.sha256(READING_PROMPT.encode('utf-8')).hexdigest(),
        })


def git_state(require_commits=()) -> dict:
    """실행한 코드의 기록. require_commits의 각 커밋이 현재 HEAD에 포함돼 있는지도 적는다 (HEAD의 조상이면 포함)."""
    def run(*args):
        try:
            return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, timeout=20).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ''

    def is_ancestor(commit: str) -> bool:
        try:
            return subprocess.run(['git', 'merge-base', '--is-ancestor', commit, 'HEAD'], cwd=ROOT,
                                  capture_output=True, timeout=20).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    included = {}
    for given in require_commits or ():
        resolved = run('rev-parse', '--verify', '--quiet', f'{given}^{{commit}}')
        included[given] = {'resolved': resolved or None, 'included': bool(resolved) and is_ancestor(resolved)}
    return {'head': run('rev-parse', 'HEAD'), 'branch': run('rev-parse', '--abbrev-ref', 'HEAD'),
            'uncommitted_changes': bool(run('status', '--porcelain')), 'included_commits': included}


def prepare_git(args) -> tuple[dict, str | None]:
    """실행 전에 코드 상태를 기록하고 실행해도 되는지 본다. (상태, 거절 사유). 포함 여부는 기록만 하고 막지 않는다."""
    git = git_state(args.require_commit or ())
    for given, info in git['included_commits'].items():
        label = '찾을 수 없음' if info['resolved'] is None else ('포함됨' if info['included'] else '포함되지 않음')
        print(f'  필수 커밋 {given}: {label} (현재 코드 {git["head"][:10]} 기준)')
    unknown = [given for given, info in git['included_commits'].items() if info['resolved'] is None]
    if unknown:
        return git, f'--require-commit의 커밋을 찾을 수 없습니다: {", ".join(unknown)}'
    final_test = args.final_test and 'test' in (args.usage or [])
    if args.execute and final_test and git['uncommitted_changes']:
        return git, ('커밋되지 않은 변경이 있어 최종 TEST를 실행하지 않습니다. 결과를 커밋 하나로 재현할 수 있도록 '
                     '변경을 커밋하거나 되돌린 뒤 다시 실행하세요.')
    return git, None


def usage_cost_krw(usage: dict, args) -> float:
    prompt, completion = (usage or {}).get('prompt_tokens') or 0, (usage or {}).get('completion_tokens') or 0
    return (prompt / 1e6 * args.price_input + completion / 1e6 * args.price_output) * args.exchange_rate


def main(argv=None, services: Services | None = None) -> int:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    args = build_parser().parse_args(argv)
    ocr_dir = args.ocr_dir or args.out / 'ocr'
    vision_dir = args.out / 'vision'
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
    layer = load_layer(args.layer)

    plan_rows, need_ocr, need_vision = [], 0, 0
    for doc in selected:
        image_path = args.masked_root / doc['masked']
        has_ocr = load_ocr_input(ocr_dir, doc['doc_id']) is not None
        has_vision = load_vision(vision_dir, doc['doc_id'], None) is not None
        need_ocr += 0 if has_ocr else 1
        need_vision += 0 if has_vision else 1
        plan_rows.append((doc, image_path))
    estimate = need_ocr * args.est_layout_krw + need_vision * args.est_vision_krw
    print(f'대상 {len(selected)}건 | Layout 호출 {need_ocr}건, Vision 호출 {need_vision}건 '
          f'| 추정 비용 약 {estimate:,.0f}원 (단가는 가정값)')
    missing = [str(path) for _, path in plan_rows if not path.is_file()]
    if missing:
        print(f'가림본 이미지가 없는 문서 {len(missing)}건: {missing[:3]}')
        return 2
    if not args.execute:
        print('점검만 했습니다. 호출하려면 --execute를 붙이세요. (이미 저장된 결과는 다시 호출하지 않습니다)')
        return 0
    if args.max_cost_krw is not None and estimate > args.max_cost_krw:
        print(f'추정 비용이 한도({args.max_cost_krw:,.0f}원)를 넘어 실행하지 않습니다. '
              '--max-docs로 줄이거나 한도를 조정하세요.')
        return 2

    services = services or default_services()
    spent, records = 0.0, []
    for doc, image_path in plan_rows:
        doc_id = doc['doc_id']
        record = {'doc_id': doc_id, 'usage': doc['usage'], 'masked': doc['masked'], 'warning': doc['warning'],
                  'ocr': None, 'vision': None, 'variants': [], 'error': None}
        records.append(record)
        try:
            image = image_path.read_bytes()
            image_sha = sha256_file(image_path)
            record['image_sha256'] = image_sha
            ocr_input = load_ocr_input(ocr_dir, doc_id)
            record['ocr'] = 'cached' if ocr_input else 'called'
            if ocr_input is None:
                ocr_input = run_ocr(services, doc_id, image, str(image_path), ocr_dir)
                spent += args.est_layout_krw
            document = build_document(services, doc_id, image, ocr_input)
            key = vision_key(services, document, image_sha)
            vision = load_vision(vision_dir, doc_id, key)
            record['vision'] = 'cached' if vision else 'called'
            if vision is None:
                vision = run_vision(services, document, image_sha, vision_dir)
                spent += usage_cost_krw(vision['usage'], args) or args.est_vision_krw
            record['tokens'] = {k: (vision.get('usage') or {}).get(k) for k in ('prompt_tokens', 'completion_tokens')}
            record['seconds'] = vision.get('elapsed_seconds')
            outputs = make_outputs(services, document, vision, layer)
            for name, plan in outputs.items():
                write_json(args.out / name / f'{doc_id}.plan.json', plan)
                record['variants'].append(name)
        except Exception as error:  # 한 문서가 실패해도 나머지는 계속한다. 같은 호출을 자동으로 다시 보내지 않는다.
            record['error'] = f'{type(error).__name__}: {str(error)[:200]}'
        line = f"{doc_id}: OCR {record['ocr']}, Vision {record['vision']}, 출력 {','.join(record['variants']) or '없음'}"
        print(line + (f" | 실패 {record['error']}" if record['error'] else ''))
        if args.max_cost_krw is not None and spent >= args.max_cost_krw:
            print(f'비용 한도 {args.max_cost_krw:,.0f}원에 도달해 멈춥니다.')
            break

    done = sum(1 for r in records if not r['error'])
    manifest = {
        'created_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'git': git, 'python': sys.version.split()[0],
        'identity': services.identity, 'layer': args.layer,
        'usage_values': sorted(set(args.usage or ['dev'])), 'final_test': args.final_test,
        'selected': len(selected), 'processed': len(records), 'succeeded': done,
        'estimated_cost_krw': round(spent), 'prices_are_assumptions': True,
        'variants_written': [v for v in VARIANT_DIRS if (args.out / v).is_dir()],
        'documents': records,
    }
    stamp = datetime.datetime.now().strftime('%Y%m%dT%H%M%S')
    write_json(args.out / 'manifests' / f'run-{stamp}.json', manifest)
    print(f'완료 {done}/{len(records)}건 | 사용 추정 약 {spent:,.0f}원 | 기록: {args.out / "manifests"}')
    return 0 if done == len(records) else 1
