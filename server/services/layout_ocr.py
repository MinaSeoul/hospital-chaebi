"""Layout 응답을 OCR 입력 JSON으로 변환한다."""

from typing import Any

from .custom_fields import attach_custom_fields
from .ocr_support import (
    ImageReferenceError, fingerprint, image_page, integer, overlaps,
    polygon_to_bbox, regions_to_bbox, score, spans, unwrap,
)


def _text(item: Any) -> str:
    if not isinstance(item, dict) or not isinstance(item.get("content"), str):
        raise ValueError("OCR 항목의 content 문자열이 필요합니다.")
    return item["content"]


def prepare_layout_input(
    layout: dict[str, Any], *, document_id: str, image_ref: str,
    file_id: str | None = None, raw_result_ref: str | None = None,
    custom_result: dict | None = None, review_threshold: float = 0.8, page_number: int = 1,
) -> dict[str, Any]:
    """단일 이미지의 Layout 응답에서 원문 근거와 검토 항목을 추출한다.

    custom_result: 동일 이미지의 {file_id, result, raw_result_ref?}.
    review_threshold: 인식 점수의 검토 기준(0~1).
    """
    page_number = integer(page_number, "page_number", 1)
    file_id = file_id if file_id is not None else f"{document_id}_p{page_number:02d}"
    for name, value in (("document_id", document_id), ("file_id", file_id), ("image_ref", image_ref)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name}: 비어 있지 않은 문자열이 필요합니다.")
    if raw_result_ref is not None and (not isinstance(raw_result_ref, str) or not raw_result_ref.strip()):
        raise ValueError("raw_result_ref: 문자열 또는 null이 필요합니다.")
    if score(review_threshold) is None:
        raise ValueError("review_threshold는 0~1 사이의 수여야 합니다.")
    result = unwrap(layout)
    if result.get("modelId") != "prebuilt-layout":
        raise ValueError("layout: prebuilt-layout 응답 필요. 커스텀 응답 인자: custom_result.")
    content = _text(result)
    page, width, height = image_page(result)
    analysis_id = fingerprint(result)
    prefix = f"{document_id}:{file_id}:{analysis_id}"
    evidence: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []
    partial = False

    def warn(code: str, item_id: str, *, failed: bool = False) -> None:
        nonlocal partial
        warnings.append({"code": code, "item_id": item_id})
        partial = partial or failed

    def entries(value: Any, item_id: str) -> list:
        if value is None:
            return []
        if not isinstance(value, list):
            warn("invalid_collection", item_id, failed=True)
            return []
        return value

    def item_spans(value: Any, item_id: str) -> list:
        try:
            return spans(value)
        except ValueError:
            warn("spans_unavailable", item_id, failed=True)
            return []

    def box(polygon: Any, item_id: str) -> list[float] | None:
        bbox = polygon_to_bbox(polygon, width, height)
        if bbox is None:
            warn("location_unavailable", item_id)
        return bbox

    def region_box(item: dict, item_id: str) -> list[float] | None:
        try:
            bbox = regions_to_bbox(item, width, height)
        except ImageReferenceError:
            raise
        except ValueError:
            warn("invalid_location", item_id, failed=True)
            return None
        if bbox is None:
            warn("location_unavailable", item_id)
        return bbox

    styles = []
    for i, style in enumerate(entries(result.get("styles"), f"{prefix}:styles"), 1):
        style_id = f"{prefix}:style:{i}"
        if not isinstance(style, dict):
            warn("style_invalid", style_id, failed=True)
            continue
        if type(style.get("isHandwritten")) is not bool:
            continue
        style_spans = item_spans(style.get("spans"), style_id)
        if style_spans:
            styles.append({"is_handwritten": style["isHandwritten"],
                           "confidence": score(style.get("confidence")), "spans": style_spans})

    def add(item_id: str, kind: str, text: str, bbox: list | None, text_spans: Any = None) -> None:
        item_ranges = item_spans(text_spans, item_id)
        evidence.append({"id": item_id, "kind": kind, "page": page_number,
                         "text": text, "bbox": bbox, "source": "unknown",
                         "spans": item_ranges,
                         "style_hints": [s for s in styles if overlaps(item_ranges, s["spans"])]})

    for i, line in enumerate(entries(page.get("lines"), f"{prefix}:lines"), 1):
        item_id = f"{prefix}:line:{i}"
        try:
            text = _text(line)
        except ValueError:
            warn("line_failed", item_id, failed=True)
            continue
        if text.strip():
            add(item_id, "line", text, box(line.get("polygon"), item_id), line.get("spans"))
    if not evidence:
        for i, paragraph in enumerate(entries(result.get("paragraphs"), f"{prefix}:paragraphs"), 1):
            item_id = f"{prefix}:paragraph:{i}"
            try:
                text = _text(paragraph)
            except ValueError:
                warn("paragraph_failed", item_id, failed=True)
                continue
            if text.strip():
                add(item_id, "paragraph", text, region_box(paragraph, item_id), paragraph.get("spans"))
    if not evidence and content.strip():
        item_id = f"{prefix}:content"
        add(item_id, "content", content, box(None, item_id))
    if not content.strip():
        warn("no_text_recognized", prefix)

    tables = []
    for i, table in enumerate(entries(result.get("tables"), f"{prefix}:tables"), 1):
        table_id = f"{prefix}:table:{i}"
        prepared = {"id": table_id, "status": "failed", "row_count": None,
                    "column_count": None, "bbox": None, "cells": []}
        tables.append(prepared)
        try:
            if not isinstance(table, dict):
                raise ValueError("invalid table")
            rows = integer(table.get("rowCount"), "rowCount", 1)
            columns = integer(table.get("columnCount"), "columnCount", 1)
            if not isinstance(table.get("cells"), list):
                raise ValueError("invalid cells")
        except ValueError:
            warn("table_failed", table_id, failed=True)
            continue
        prepared.update(status="succeeded", row_count=rows, column_count=columns,
                        bbox=region_box(table, table_id))
        occupied = set()
        for j, cell in enumerate(table["cells"], 1):
            cell_id = f"{table_id}:cell:{j}"
            try:
                text = _text(cell)
                row, col = integer(cell.get("rowIndex"), "rowIndex"), integer(cell.get("columnIndex"), "columnIndex")
                row_span, col_span = integer(cell.get("rowSpan", 1), "rowSpan", 1), integer(cell.get("columnSpan", 1), "columnSpan", 1)
                if row + row_span > rows or col + col_span > columns:
                    raise ValueError("outside table")
                rect = (row, col, row + row_span, col + col_span)
                if any(rect[0] < b[2] and b[0] < rect[2] and rect[1] < b[3] and b[1] < rect[3] for b in occupied):
                    raise ValueError("overlapping cells")
            except ValueError:
                warn("table_cell_failed", cell_id, failed=True)
                prepared["status"] = "partial"
                continue
            bbox = region_box(cell, cell_id)
            occupied.add(rect)
            add(cell_id, "table_cell", text, bbox, cell.get("spans"))
            prepared["cells"].append({"row_index": row, "column_index": col, "row_span": row_span,
                                      "column_span": col_span, "kind": cell.get("kind"), "evidence_id": cell_id})
        if not prepared["cells"]:
            prepared["status"] = "failed"
            warn("table_failed", table_id, failed=True)

    selection_marks = []
    for i, mark in enumerate(entries(page.get("selectionMarks"), f"{prefix}:selection_marks"), 1):
        item_id = f"{prefix}:mark:{i}"
        if not isinstance(mark, dict):
            warn("selection_mark_failed", item_id, failed=True)
            continue
        state = mark.get("state")
        if state not in ("selected", "unselected"):
            state = "unknown"
            warn("selection_state_unknown", item_id)
        confidence = score(mark.get("confidence"))
        if confidence is None:
            warn("selection_confidence_unavailable", item_id)
        elif confidence < review_threshold:
            warn("low_selection_confidence", item_id)
        add(item_id, "selection_mark", "", box(mark.get("polygon"), item_id),
            [mark["span"]] if "span" in mark else None)
        selection_marks.append({"state": state, "confidence": confidence, "evidence_id": item_id})

    low_confidence_words = []
    words = entries(page.get("words"), f"{prefix}:words")
    if content.strip() and not words:
        warn("word_confidence_unavailable", prefix)
    for i, word in enumerate(words, 1):
        word_id = f"{prefix}:word:{i}"
        try:
            text = _text(word)
        except ValueError:
            warn("word_failed", word_id, failed=True)
            continue
        confidence = score(word.get("confidence"))
        if confidence is None:
            warn("word_confidence_unavailable", word_id)
        elif confidence < review_threshold:
            word_spans = item_spans([word["span"]] if "span" in word else None, word_id)
            refs = [e["id"] for e in evidence if overlaps(word_spans, e["spans"])]
            low_confidence_words.append({"text": text, "confidence": confidence,
                                         "bbox": box(word.get("polygon"), word_id),
                                         "spans": word_spans, "evidence_ids": refs})
            warn("low_word_confidence", word_id)

    extraction, custom_evidence, custom_warnings = attach_custom_fields(
        custom_result, document_id=document_id, file_id=file_id,
        width=width, height=height, review_threshold=review_threshold,
    )
    for item in custom_evidence:
        item["page"] = page_number
    evidence.extend(custom_evidence)
    warnings.extend(custom_warnings)
    partial = partial or extraction["status"] in ("partial", "failed")
    return {
        "document_id": document_id, "analysis_id": analysis_id,
        "image": {"file_id": file_id, "ref": image_ref, "page": page_number, "width_px": width, "height_px": height},
        "ocr": {"model_id": result["modelId"], "api_version": result.get("apiVersion"),
                "text": content, "raw_result_ref": raw_result_ref,
                "string_index_type": result.get("stringIndexType")},
        "evidence": evidence, "tables": tables, "selection_marks": selection_marks,
        "field_extraction": extraction, "processing_status": "partial" if partial else "succeeded",
        "quality": {"needs_review": bool(warnings), "review_threshold": review_threshold,
                    "low_confidence_words": low_confidence_words},
        "warnings": warnings,
    }
