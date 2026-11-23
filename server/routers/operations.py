from fastapi import APIRouter, HTTPException
from azure.core.exceptions import AzureError
from ..services.operations import get_status
from ..services.blob import BlobNotConfigured
from ..services.plan_repository import PlanStoreNotConfigured

router = APIRouter(prefix='/api/operations', tags=['operations'])


@router.get('/{operation_id}')
def read_operation(operation_id: str):
    try:
        return get_status(operation_id)
    except (AzureError, BlobNotConfigured, PlanStoreNotConfigured):
        raise HTTPException(status_code=503, detail='처리 상태 저장소에 연결하지 못했습니다.') from None
