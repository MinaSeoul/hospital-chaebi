"""Vision 해석을 로컬에서 실제 Azure OpenAI로 시험한다 (서버·Blob 없이).

사용 예 (저장소 루트에서):
  .venv/bin/python eval/run_vision.py \
      --doc data/fixtures/appointment_sample.png data/fixtures/appointment_sample.ocr-input.json \
      --out data/vision_runs/appointment_sample.plan.json

--doc 하나가 안내문 1건이다. 여러 건을 합치려면 --doc를 여러 번 쓴다.
OCR 결과 없이 이미지만 보내려면 OCR 경로에 '-'를 쓴다.
키는 server/.env의 AZURE_OPENAI_ENDPOINT / AZURE_OPENAI_KEY / AZURE_OPENAI_DEPLOYMENT에서 읽는다.
가린 더미 문서만 쓴다. 평가셋(TEST) 문서로 프롬프트를 고치지 않는다.
"""
import argparse
import json
import sys
import time
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from server.services.plan_builder import build_plan  # noqa: E402
from server.services.vision import (  # noqa: E402
    DocumentInput, PageInput, interpret_document, ocr_requires_page_review,
)


def load_document(index: int, image_path: str, ocr_path: str) -> DocumentInput:
    ocr_input = None if ocr_path == '-' else json.loads(Path(ocr_path).read_text(encoding='utf-8'))
    document_id = (ocr_input or {}).get('document_id') or f'local_{index}'
    file_id = ((ocr_input or {}).get('image') or {}).get('file_id') or f'{document_id}_p01'
    return DocumentInput(document_id=document_id, pages=[
        PageInput(file_id=file_id, page=1, image=Path(image_path).read_bytes(), ocr_input=ocr_input,
                  needs_review=ocr_requires_page_review(ocr_input) if ocr_input else True),
    ])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--doc', nargs=2, action='append', required=True, metavar=('IMAGE', 'OCR_JSON'))
    parser.add_argument('--out', help='VisitPlan 저장 경로 (data/ 아래 권장, 깃에 안 올라감)')
    parser.add_argument('--raw-out', help='검증 전 모델 출력 저장 경로')
    parser.add_argument('--price-input', type=float, default=2.0, help='입력 100만 토큰당 USD')
    parser.add_argument('--price-output', type=float, default=10.0, help='출력 100만 토큰당 USD')
    args = parser.parse_args()

    load_dotenv(ROOT / 'server/.env')
    documents = [load_document(i, image, ocr) for i, (image, ocr) in enumerate(args.doc, 1)]

    started = time.perf_counter()
    results = [interpret_document(document) for document in documents]
    plan = build_plan(
        plan_id=str(uuid.uuid4()),
        results=results,
        page_counts=[len(d.pages) for d in documents],
        file_ids=[[p.file_id for p in d.pages] for d in documents],
    )
    total = time.perf_counter() - started

    plan_json = plan.model_dump(mode='json', exclude_unset=True)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(plan_json, ensure_ascii=False, indent=2), encoding='utf-8')
    if args.raw_out:
        Path(args.raw_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.raw_out).write_text(
            json.dumps([r.output for r in results], ensure_ascii=False, indent=2), encoding='utf-8')
    if not args.out:
        print(json.dumps(plan_json, ensure_ascii=False, indent=2))

    prompt = sum(r.usage.get('prompt_tokens') or 0 for r in results)
    completion = sum(r.usage.get('completion_tokens') or 0 for r in results)
    cost = prompt / 1e6 * args.price_input + completion / 1e6 * args.price_output
    review = sum(
        1 for e in plan_json['events'] for item in [*e['fields'].values(), *e['times']] if item['needs_review']
    ) + sum(1 for i in plan_json['instructions'] if i['needs_review'])
    print('\n--- 요약 ---', file=sys.stderr)
    for r in results:
        print(f'{r.document_id}: {r.elapsed_seconds}s, 입력 {r.usage.get("prompt_tokens")} / '
              f'출력 {r.usage.get("completion_tokens")} 토큰', file=sys.stderr)
    print(f'전체 {total:.1f}s | 일정 {len(plan_json["events"])}개, 준비사항 {len(plan_json["instructions"])}개, '
          f'확인 필요 {review}개 | 예상 비용 ${cost:.4f} (약 {cost * 1450:.0f}원)', file=sys.stderr)


if __name__ == '__main__':
    main()
