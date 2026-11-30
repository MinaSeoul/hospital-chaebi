"""한 문서의 실행 단계: OCR(Layout) → Vision → 비교군별 출력. 단계마다 파일로 저장해 다시 돌려도 호출하지 않는다."""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .convert import raw_to_plan


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def write_json(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


@dataclass
class Services:
    """바깥 호출을 한곳에 모은다. 시험에서는 가짜로 바꾼다."""
    analyze_layout: Callable[[bytes], dict]
    interpret: Callable          # DocumentInput -> VisionResult
    build_plan: Callable         # (plan_id, results, page_counts, file_ids) -> VisitPlan
    collect_evidence: Callable   # DocumentInput -> dict[str, EvidenceItem]
    render_evidence: Callable    # dict -> str
    prepare_layout_input: Callable
    ocr_requires_page_review: Callable
    document_input: Callable     # DocumentInput 생성자
    page_input: Callable         # PageInput 생성자
    identity: dict               # 배포 이름·이미지 상세도·프롬프트/스키마 해시 (키 값은 넣지 않는다)


def vision_key(services: Services, document, image_sha: str) -> str:
    identity = {
        'document_id': document.document_id,
        'image': image_sha,
        'evidence': services.render_evidence(services.collect_evidence(document)),
        **services.identity,
    }
    return sha256_bytes(json.dumps(identity, sort_keys=True, ensure_ascii=False).encode('utf-8'))


def ocr_paths(ocr_dir: Path, doc_id: str) -> tuple[Path, Path]:
    return Path(ocr_dir) / f'{doc_id}.layout.json', Path(ocr_dir) / f'{doc_id}.ocr-input.json'


def load_ocr_input(ocr_dir: Path, doc_id: str) -> dict | None:
    _, prepared = ocr_paths(ocr_dir, doc_id)
    if not prepared.is_file():
        return None
    data = json.loads(prepared.read_text(encoding='utf-8'))
    if data.get('document_id') != doc_id:
        raise ValueError(f'OCR 입력의 document_id가 {doc_id}와 다릅니다: {prepared}')
    return data


def run_ocr(services: Services, doc_id: str, image: bytes, image_ref: str, ocr_dir: Path) -> dict:
    layout_path, prepared_path = ocr_paths(ocr_dir, doc_id)
    raw = services.analyze_layout(image)
    write_json(layout_path, raw)
    prepared = services.prepare_layout_input(
        raw, document_id=doc_id, image_ref=image_ref, raw_result_ref=layout_path.name)
    write_json(prepared_path, prepared)
    return prepared


def build_document(services: Services, doc_id: str, image: bytes, ocr_input: dict):
    file_id = (ocr_input.get('image') or {}).get('file_id') or f'{doc_id}_p01'
    page = services.page_input(
        file_id=file_id, page=1, image=image, ocr_input=ocr_input,
        needs_review=services.ocr_requires_page_review(ocr_input))
    return services.document_input(document_id=doc_id, pages=[page])


def load_vision(vision_dir: Path, doc_id: str, key: str | None) -> dict | None:
    """저장된 Vision 결과. key를 알면 같은 입력·설정일 때만 쓴다."""
    path = Path(vision_dir) / f'{doc_id}.vision.json'
    if not path.is_file():
        return None
    record = json.loads(path.read_text(encoding='utf-8'))
    if key is not None and record.get('key') != key:
        return None
    return record


def run_vision(services: Services, document, image_sha: str, vision_dir: Path) -> dict:
    from server.services.visual_reading import confirmed

    key = vision_key(services, document, image_sha)
    result = services.interpret(document)
    record = {'key': key, 'document_id': document.document_id, 'output': result.output,
              'usage': result.usage, 'elapsed_seconds': result.elapsed_seconds,
              'reading_check': result.reading_check,
              'reading_confirmations': {key: item.reading_confirmation
                                        for key, item in result.evidence.items() if confirmed(item)}}
    write_json(Path(vision_dir) / f'{document.document_id}.vision.json', record)
    return record


def make_outputs(services: Services, document, record: dict, layer=None) -> dict[str, dict]:
    """같은 Vision 응답에서 B0, B, (C)를 만든다. 추가 호출이 없다."""
    from server.services.vision import VisionResult
    from server.services.visual_reading import confirmed

    doc_id = document.document_id
    outputs = {'B0': raw_to_plan(record['output'], doc_id)}
    evidence = services.collect_evidence(document)
    confirmations = record.get('reading_confirmations') or {}
    for key, item in evidence.items():
        proof = confirmations.get(key) if isinstance(confirmations, dict) else None
        if isinstance(proof, dict):
            item.reading_confirmation = proof
            if not confirmed(item):
                item.reading_confirmation = None
    result = VisionResult(
        document_id=doc_id, output=record['output'], evidence=evidence,
        usage=record.get('usage') or {}, elapsed_seconds=record.get('elapsed_seconds') or 0.0,
        image_pages=[page.page for page in document.pages if page.image],
        reading_check=record.get('reading_check') or {})
    plan = services.build_plan(
        plan_id=f'eval-{doc_id}', results=[result], page_counts=[len(document.pages)],
        file_ids=[[page.file_id for page in document.pages]])
    outputs['B'] = plan.model_dump(mode='json', exclude_unset=True)
    if layer is not None:
        outputs['C'] = layer(json.loads(json.dumps(outputs['B'])), {
            'document_id': doc_id, 'raw_output': record['output'], 'evidence': result.evidence})
    return outputs
