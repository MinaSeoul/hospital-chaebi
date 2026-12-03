"""이미지를 Azure Layout으로 분석해 원본 응답과 OCR 입력 JSON을 저장한다."""

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import HttpResponseError, ServiceRequestError
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server.services.layout_ocr import prepare_layout_input  # noqa: E402

SAMPLE = ROOT / "eval" / "fixtures" / "appointment_sample.png"
OUTPUT = ROOT / "data" / "ocr-results"


def main():
    parser = argparse.ArgumentParser(description="단일 이미지의 Azure Layout 분석")
    parser.add_argument("image", nargs="?", type=Path, default=SAMPLE)
    parser.add_argument("--check", action="store_true", help="로컬 환경 변수·파일 검사")
    parser.add_argument("--document-id", help="문서 ID(기본값: 이미지 파일명)")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    endpoint = os.getenv("DI_ENDPOINT", "").strip()
    key = os.getenv("DI_KEY", "").strip()
    image = args.image.resolve()

    if not image.is_file():
        raise SystemExit(f"이미지 파일이 없습니다: {image}")
    if not endpoint or not key:
        raise SystemExit("환경 변수 누락: DI_ENDPOINT 또는 DI_KEY. 설정 파일: 루트 .env")
    if "YOUR_" in endpoint.upper() or "YOUR_" in key.upper():
        raise SystemExit(".env에 예시 값이 남아 있습니다: DI_ENDPOINT 또는 DI_KEY")
    address = urlparse(endpoint)
    if address.scheme != "https" or not address.hostname or address.hostname == "portal.azure.com":
        raise SystemExit("DI_ENDPOINT 형식 오류: Document Intelligence 리소스의 HTTPS 주소 필요.")
    if args.check:
        print("설정·파일 검사 완료.")
        return

    print("Azure Layout 분석 요청 중...")
    try:
        with DocumentIntelligenceClient(
            endpoint=endpoint,
            credential=AzureKeyCredential(key),
            api_version="2024-11-30",
        ) as client:
            with image.open("rb") as file:
                poller = client.begin_analyze_document(
                    "prebuilt-layout",
                    body=file,
                    features=(
                        ["ocrHighResolution"]
                        if os.getenv("DI_OCR_HIGH_RESOLUTION", "false").lower() == "true"
                        else []
                    ),
                )
            result = poller.result()
    except HttpResponseError as error:
        raise SystemExit(
            f"Azure 요청 실패(HTTP {error.status_code}). 설정 안내: eval/README.md"
        ) from None
    except ServiceRequestError:
        raise SystemExit("Azure 연결 실패. 엔드포인트·네트워크 확인 필요.") from None

    OUTPUT.mkdir(parents=True, exist_ok=True)
    text_path = OUTPUT / f"{image.stem}.ocr.txt"
    json_path = OUTPUT / f"{image.stem}.ocr.json"
    text_path.write_text(result.content or "", encoding="utf-8")
    raw = result.as_dict()
    json_path.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"완료: {len(result.pages or [])}페이지, 표 {len(result.tables or [])}개")
    print(f"인식 텍스트: {text_path}")
    print(f"원본 응답: {json_path}")
    if not result.content:
        print("인식된 텍스트 없음. 이미지 해상도·선명도 확인 필요.")
    try:
        prepared = prepare_layout_input(
            raw, document_id=args.document_id or image.stem,
            image_ref=image.relative_to(ROOT).as_posix() if image.is_relative_to(ROOT) else str(image),
            raw_result_ref=json_path.relative_to(ROOT).as_posix(),
        )
    except ValueError as error:
        raise SystemExit(f"OCR 입력 JSON 변환 실패(원본 응답 저장 완료): {error}") from None
    prepared_path = OUTPUT / f"{image.stem}.ocr-input.json"
    prepared_path.write_text(json.dumps(prepared, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"OCR 입력 JSON: {prepared_path}")
    print(f"처리: {prepared['processing_status']} / 경고: {len(prepared['warnings'])}개")


if __name__ == "__main__":
    main()
