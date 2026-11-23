"""커스텀 추출 필드와 원문 근거를 구성한다."""

from typing import Any

from .ocr_support import fingerprint, image_page, objects, regions_to_bbox, score, unwrap

VALUE_KEYS = {
    "string": "valueString", "date": "valueDate", "time": "valueTime",
    "number": "valueNumber", "integer": "valueInteger", "boolean": "valueBoolean",
    "phoneNumber": "valuePhoneNumber", "selectionMark": "valueSelectionMark",
}


def _valid_scalar(value_type: str | None, value: Any) -> bool:
    if value_type in ("string", "date", "time", "phoneNumber", "selectionMark"):
        return isinstance(value, str)
    if value_type == "boolean":
        return type(value) is bool
    if value_type == "integer":
        return type(value) is int
    if value_type == "number":
        return type(value) in (int, float)
    return False


def attach_custom_fields(
    bundle: dict | None, *, document_id: str, file_id: str,
    width: int, height: int, review_threshold: float,
) -> tuple[dict, list[dict], list[dict]]:
    output = {"status": "not_run", "model_id": None, "analysis_id": None,
              "raw_result_ref": None, "fields": []}
    evidence, warnings = [], []
    if bundle is None:
        return output, evidence, warnings

    def failed(code: str):
        output["status"] = "failed"
        warnings.append({"code": code, "item_id": f"{document_id}:custom"})
        return output, evidence, warnings

    if not isinstance(bundle, dict):
        return failed("custom_bundle_invalid")
    if bundle.get("file_id") != file_id:
        return failed("custom_image_mismatch")
    raw_ref = bundle.get("raw_result_ref")
    if raw_ref is not None and (not isinstance(raw_ref, str) or not raw_ref.strip()):
        return failed("custom_reference_invalid")
    output["raw_result_ref"] = raw_ref
    try:
        result = unwrap(bundle.get("result"))
        model_id = result.get("modelId")
        if not isinstance(model_id, str) or not model_id.strip() or model_id.startswith("prebuilt-"):
            return failed("custom_model_invalid")
        output["model_id"] = model_id
        _, custom_width, custom_height = image_page(result)
        if (custom_width, custom_height) != (width, height):
            return failed("custom_image_mismatch")
        output["analysis_id"] = fingerprint(result)
        documents = objects(result.get("documents"), "documents")
        if not documents:
            return failed("custom_documents_missing")
    except ValueError:
        return failed("custom_result_invalid")

    output["status"] = "succeeded"
    prefix = f"{document_id}:{file_id}:custom:{output['analysis_id']}"
    for document_index, document in enumerate(documents):
        fields = document.get("fields")
        if not isinstance(fields, dict):
            warnings.append({"code": "custom_fields_invalid", "item_id": f"{prefix}:d{document_index}"})
            output["status"] = "partial"
            continue
        # 입력 키 순서와 무관하게 같은 근거 ID를 부여한다.
        for index, name in enumerate(sorted(fields), 1):
            field = fields[name]
            field_id = f"{prefix}:d{document_index}:field:{index}"
            candidate: dict[str, Any] = {
                "name": name, "document_index": document_index, "value_type": None,
                "value": None, "raw_text": None, "confidence": None, "evidence_ids": [],
                "needs_review": False, "review_reasons": [],
            }
            output["fields"].append(candidate)
            reasons = candidate["review_reasons"]
            if not isinstance(field, dict):
                reasons.append("invalid_field")
                output["status"] = "partial"
            else:
                candidate["value_type"] = field.get("type") if isinstance(field.get("type"), str) else None
                candidate["raw_text"] = field.get("content") if isinstance(field.get("content"), str) else None
                candidate["confidence"] = score(field.get("confidence"))
                key = VALUE_KEYS.get(candidate["value_type"])
                value = field.get(key) if key else None
                if key is None:
                    reasons.append("unsupported_value_type")
                    output["status"] = "partial"
                elif value is None:
                    reasons.append("value_missing")
                elif not _valid_scalar(candidate["value_type"], value):
                    reasons.append("invalid_value")
                    output["status"] = "partial"
                else:
                    candidate["value"] = value
                if candidate["confidence"] is None:
                    reasons.append("confidence_unavailable")
                elif candidate["confidence"] < review_threshold:
                    reasons.append("low_confidence")
                try:
                    bbox = regions_to_bbox(field, width, height)
                except ValueError:
                    bbox = None
                    reasons.append("invalid_location")
                    output["status"] = "partial"
                if bbox is None:
                    reasons.append("location_unavailable")
                if not candidate["raw_text"]:
                    reasons.append("raw_text_missing")
                if candidate["raw_text"] or bbox is not None:
                    evidence.append({"id": field_id, "kind": "custom_field", "page": 1,
                                     "text": candidate["raw_text"] or "", "bbox": bbox,
                                     "source": "unknown"})
                    candidate["evidence_ids"] = [field_id]
                else:
                    reasons.append("evidence_missing")
            candidate["needs_review"] = bool(reasons)
            if reasons:
                warnings.append({"code": "custom_field_needs_review", "item_id": field_id})
    if not output["fields"]:
        warnings.append({"code": "custom_fields_empty", "item_id": prefix})
    return output, evidence, warnings
