"""저장된 Layout 응답을 OCR 입력 JSON으로 변환한다."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.services.layout_ocr import prepare_layout_input  # noqa: E402

SAMPLE_INPUT = ROOT / "eval" / "fixtures" / "appointment_sample.layout.json"
SAMPLE_IMAGE_REF = "eval/fixtures/appointment_sample.png"


def main() -> None:
    parser = argparse.ArgumentParser(description="Layout 응답을 OCR 입력 JSON으로 변환")
    parser.add_argument("input", nargs="?", type=Path, default=SAMPLE_INPUT)
    parser.add_argument("--document-id", help="문서 ID(기본값: 입력 파일명)")
    parser.add_argument("--file-id", help="분석 이미지의 자산 ID")
    parser.add_argument("--image-ref", help="분석한 이미지의 경로 또는 서버 자산 참조")
    parser.add_argument("--output", type=Path, help="결과 JSON 경로")
    parser.add_argument("--custom-result", type=Path, help="같은 이미지의 {file_id, result} 커스텀 결과 JSON")
    parser.add_argument("--review-threshold", type=float, default=0.8, help="검토 표시 기준(기본 0.8)")
    args = parser.parse_args()
    input_path = args.input.resolve()
    if not input_path.is_file():
        parser.error("입력 JSON 파일을 찾을 수 없습니다.")
    image_ref = args.image_ref
    if image_ref is None:
        if input_path != SAMPLE_INPUT.resolve():
            parser.error("샘플 외 입력에는 --image-ref가 필요합니다.")
        image_ref = SAMPLE_IMAGE_REF
    stem = input_path.name.removesuffix(".json").removesuffix(".ocr").removesuffix(".layout")
    output_path = args.output or ROOT / "data" / "ocr-results" / f"{stem}.ocr-input.json"
    protected_inputs = {input_path}
    if args.custom_result:
        protected_inputs.add(args.custom_result.resolve())
    if output_path.resolve() in protected_inputs or output_path.suffix.lower() != ".json":
        parser.error("출력 경로: 입력 원본과 다른 .json 파일 필요.")
    try:
        custom = None
        if args.custom_result:
            custom_path = args.custom_result.resolve()
            custom = json.loads(custom_path.read_text(encoding="utf-8-sig"))
            if not isinstance(custom, dict):
                raise ValueError("커스텀 결과 형식 오류: file_id와 result를 포함한 JSON 객체 필요.")
            if "raw_result_ref" not in custom:
                custom["raw_result_ref"] = custom_path.relative_to(ROOT).as_posix() if custom_path.is_relative_to(ROOT) else str(custom_path)
        raw_ref = input_path.relative_to(ROOT).as_posix() if input_path.is_relative_to(ROOT) else str(input_path)
        result = prepare_layout_input(
            json.loads(input_path.read_text(encoding="utf-8-sig")),
            document_id=args.document_id or stem, file_id=args.file_id,
            image_ref=image_ref, raw_result_ref=raw_ref,
            custom_result=custom, review_threshold=args.review_threshold,
        )
        encoded = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(encoded, encoding="utf-8")
    except json.JSONDecodeError:
        parser.exit(1, "입력 파일의 JSON 문법 오류.\n")
    except ValueError as error:
        parser.exit(1, f"변환 실패: {error}\n")
    except OSError:
        parser.exit(1, "파일 읽기·쓰기 실패. 경로·접근 권한 확인 필요.\n")
    print(f"OCR 변환 완료: 근거 {len(result['evidence'])}개 / 표 {len(result['tables'])}개 / 체크 {len(result['selection_marks'])}개")
    print(f"결과: {output_path.resolve()}")
    print(f"처리: {result['processing_status']} / 커스텀 추출: {result['field_extraction']['status']} / 경고: {len(result['warnings'])}개")


if __name__ == "__main__":
    main()
