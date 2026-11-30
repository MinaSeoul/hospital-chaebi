from fastapi import APIRouter, Depends, HTTPException
from azure.core.exceptions import AzureError
from ..services.operations import get_status, OperationError
from ..services.blob import BlobNotConfigured
from ..services.plan_repository import PlanStoreNotConfigured
from ..services.device_access import current_device_hash, check_document_access, check_plan_access

router = APIRouter(prefix='/api/operations', tags=['operations'])


@router.get('/{operation_id}')
def read_operation(operation_id: str, device_hash: str | None = Depends(current_device_hash)):
    try:
        status = get_status(operation_id)
        if operation_id.startswith('ocr_'):
            check_document_access(status['result_id'], device_hash)
        else:
            check_plan_access(status['result_id'], device_hash)
        return status
    except HTTPException as exc:
        if exc.status_code == 404:
            # Match the existing missing-operation response, including its body.
            raise OperationError(404, 'operation_not_found', operation_id, 'unknown') from None
        raise
    except (AzureError, BlobNotConfigured, PlanStoreNotConfigured):
        raise HTTPException(status_code=503, detail='처리 상태 저장소에 연결하지 못했습니다.') from None
