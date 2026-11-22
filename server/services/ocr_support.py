"""Azure 분석 응답 검증 및 좌표 변환."""

import hashlib
import json
import math
from typing import Any


class ImageReferenceError(ValueError):
    """단일 픽셀 이미지 입력 조건 위반."""


def objects(value: Any, name: str) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list) or any(not isinstance(v, dict) for v in value):
        raise ValueError(f"{name}: 객체 목록이 필요합니다.")
    return value


def integer(value: Any, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name}: 유효한 정수가 필요합니다.")
    return value


def pixel_size(value: Any) -> int:
    if (type(value) not in (int, float) or not math.isfinite(value)
            or value <= 0 or int(value) != value):
        raise ValueError("이미지의 너비·높이는 양수 정수 픽셀이어야 합니다.")
    return int(value)


def score(value: Any) -> float | None:
    if type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1:
        return value
    return None


def spans(value: Any) -> list[dict[str, int]]:
    result = objects(value, "spans")
    return [{"offset": integer(s.get("offset"), "offset"),
             "length": integer(s.get("length"), "length", 1)} for s in result]


def overlaps(left: list[dict], right: list[dict]) -> bool:
    # textElements/UTF-16 오프셋은 Python 문자열 인덱스와 단위가 다르다.
    return any(a["offset"] < b["offset"] + b["length"] and b["offset"] < a["offset"] + a["length"]
               for a in left for b in right)


def fingerprint(result: dict) -> str:
    try:
        canonical = json.dumps(result, sort_keys=True, ensure_ascii=False,
                               separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        raise ValueError("입력에 JSON으로 표현할 수 없는 값이 있습니다.") from None
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def unwrap(response: Any) -> dict:
    if not isinstance(response, dict):
        raise ValueError("분석 결과 JSON 객체가 필요합니다.")
    if "analyzeResult" in response or "status" in response:
        if response.get("status") != "succeeded" or not isinstance(response.get("analyzeResult"), dict):
            raise ValueError("완료된 분석 결과가 필요합니다.")
        return response["analyzeResult"]
    return response


def image_page(result: dict) -> tuple[dict, int, int]:
    pages = objects(result.get("pages"), "pages")
    if len(pages) != 1 or type(pages[0].get("pageNumber")) is not int or pages[0]["pageNumber"] != 1:
        raise ImageReferenceError("이미지 한 장(pageNumber=1)이 필요합니다.")
    page = pages[0]
    if page.get("unit") != "pixel":
        raise ImageReferenceError("pixel 단위 이미지가 필요합니다.")
    return page, pixel_size(page.get("width")), pixel_size(page.get("height"))


def polygon_to_bbox(polygon: Any, width: int, height: int) -> list[float] | None:
    """원본 이미지 기준 [왼쪽, 위, 오른쪽, 아래]를 0~1 좌표로 반환한다."""
    if not isinstance(polygon, list) or len(polygon) < 6 or len(polygon) % 2:
        return None
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in polygon):
        return None
    xs, ys = polygon[0::2], polygon[1::2]
    if min(xs) < 0 or max(xs) > width or min(ys) < 0 or max(ys) > height:
        return None
    box = [round(min(xs) / width, 6), round(min(ys) / height, 6),
           round(max(xs) / width, 6), round(max(ys) / height, 6)]
    return box if box[0] < box[2] and box[1] < box[3] else None


def regions_to_bbox(item: dict, width: int, height: int) -> list[float] | None:
    regions = objects(item.get("boundingRegions"), "boundingRegions")
    if any(type(r.get("pageNumber")) is not int or r["pageNumber"] != 1 for r in regions):
        raise ImageReferenceError("현재 이미지가 아닌 페이지를 참조하는 영역이 있습니다.")
    boxes = [polygon_to_bbox(r.get("polygon"), width, height) for r in regions]
    if not boxes or any(b is None for b in boxes):
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes)]
