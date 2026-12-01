"""Run a bounded DEV comparison without changing application providers."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import dotenv_values

from eval.cu_client import ContentUnderstanding, digest, record_submission, write_json
from eval.cu_schema import SCHEMA_VERSION, analyzer_definition
from eval.evalrun.cli import default_services, git_state
from eval.evalrun.stages import build_document, make_outputs, run_ocr, run_vision


def select(manifest: dict, ids: list[str], limit: int) -> list[dict]:
    if not 1 <= limit <= 5:
        raise ValueError('한 번에 1~5장만 실행할 수 있습니다.')
    documents = manifest['documents']
    selected = [d for d in documents if d['doc_id'] in ids] if ids else [d for d in documents if d['pilot']]
    if ids and set(ids) != {d['doc_id'] for d in selected}:
        raise ValueError('선정 목록에 없는 문서입니다.')
    if not selected:
        raise ValueError('선택한 DEV 문서가 없습니다.')
    if len(selected) > limit:
        raise ValueError('선택 문서가 실행 한도를 넘습니다.')
    for document in selected:
        if document.get('usage') != 'dev':
            raise ValueError('DEV 문서만 허용합니다.')
        if hashlib.sha256(Path(document['image_path']).read_bytes()).hexdigest() != document['image_sha256']:
            raise ValueError(f"이미지가 변경됐습니다: {document['doc_id']}")
    return selected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, default=Path('data/cu-comparison/selection.json'))
    parser.add_argument('--env', type=Path, default=Path('data/cu-comparison/.env'))
    parser.add_argument('--out', type=Path, default=Path('data/cu-comparison/pilot'))
    parser.add_argument('--provider', choices=['current', 'cu'], required=True)
    parser.add_argument('--ids', nargs='*', default=[])
    parser.add_argument('--max-docs', type=int, default=5)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    documents = select(json.loads(args.manifest.read_text(encoding='utf-8')), args.ids, args.max_docs)
    print(json.dumps({'provider': args.provider, 'ids': [d['doc_id'] for d in documents], 'execute': args.execute}), flush=True)
    if not args.execute:
        return
    config = dotenv_values(args.env)
    client = None
    if args.provider == 'cu':
        definition = analyzer_definition(config['CU_COMPLETION_MODEL'], config['CU_EMBEDDING_MODEL'])
        client = ContentUnderstanding(config)
        analyzer_id = client.ensure_analyzer(definition)
        provider_identity = {'analyzer': analyzer_id, 'definition_hash': digest(definition),
                             'schema_version': SCHEMA_VERSION,
                             'api_version': client.version, 'model': config['CU_COMPLETION_MODEL'],
                             'deployment': config['CU_COMPLETION_DEPLOYMENT']}
        write_json(args.out / 'cu' / 'analyzer-definition.json', definition)
    else:
        services = default_services()
        provider_identity = services.identity
    ids = [d['doc_id'] for d in documents]
    write_json(args.out / args.provider / f'run-{digest(ids)[:12]}.json', {
        'git': git_state(), 'provider': provider_identity, 'documents': ids})
    try:
        for document in documents:
            doc_id = document['doc_id']
            folder = args.out / args.provider / doc_id
            result_path = folder / 'result.json'
            identity = {'image_sha256': document['image_sha256'], 'document_id': doc_id,
                        'provider': provider_identity}
            if result_path.exists():
                cached = json.loads(result_path.read_text(encoding='utf-8'))
                if cached['identity'] != identity:
                    raise ValueError('캐시 설정이 다릅니다. 별도 출력 폴더를 사용하세요.')
                print(doc_id, 'cached', flush=True)
                continue
            image = Path(document['image_path']).read_bytes()
            started = time.monotonic()
            if client:
                response, elapsed = client.analyze(analyzer_id, image, folder / 'operation.json', identity)
                write_json(result_path, {'identity': identity, 'response': response, 'elapsed_seconds': elapsed})
            else:
                marker = folder / 'started.json'
                if marker.exists():
                    raise RuntimeError(f'{doc_id}: 이전 실행이 완료되지 않았습니다. 자동 재호출하지 않습니다.')
                record_submission(marker, identity)
                ocr = run_ocr(services, doc_id, image, document['image_path'], folder)
                ocr_seconds = time.monotonic() - started
                page = build_document(services, doc_id, image, ocr)
                record = run_vision(services, page, document['image_sha256'], folder)
                outputs = make_outputs(services, page, record)
                for name, value in outputs.items():
                    write_json(folder / f'{name}.json', value)
                write_json(result_path, {'identity': identity, 'record': record, 'ocr_seconds': ocr_seconds,
                                        'elapsed_seconds': time.monotonic() - started})
            print(doc_id, 'completed', round(time.monotonic() - started, 2), 'seconds', flush=True)
    finally:
        if client:
            client.close()


if __name__ == '__main__':
    main()
