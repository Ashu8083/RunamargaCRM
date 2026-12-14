# backend/app/controllers/api/logout_permission/logout_permission_controller.py

from sqlalchemy.orm import Session

from app.schemas.api.logout_permission.logout_permission_schema import (
    LogoutPermissionListResponse,
    LogoutPermissionRecordResponse,
    LogoutPermissionReviewRequest,
    LogoutPermissionStatusResponse,
)
from app.services.api.logout_permission.logout_permission_service import (
    consume_logout_permission,
    get_logout_permission_requests,
    get_logout_permission_status,
    get_my_logout_permission_requests,
    request_logout_permission,
    review_logout_permission_request,
)


async def request_logout_permission_controller(
    db: Session,
    employee_id: int,
) -> LogoutPermissionRecordResponse:
    result = request_logout_permission(
        db=db,
        employee_id=employee_id,
    )
    return LogoutPermissionRecordResponse(**result)


async def get_logout_permission_status_controller(
    db: Session,
    employee_id: int,
) -> LogoutPermissionStatusResponse:
    result = get_logout_permission_status(
        db=db,
        employee_id=employee_id,
    )
    return LogoutPermissionStatusResponse(**result)


async def consume_logout_permission_controller(
    db: Session,
    employee_id: int,
) -> LogoutPermissionStatusResponse:
    result = consume_logout_permission(
        db=db,
        employee_id=employee_id,
    )
    return LogoutPermissionStatusResponse(**result)


async def get_my_logout_permission_requests_controller(
    db: Session,
    employee_id: int,
    status: str | None = None,
    page: int = 1,
    limit: int = 10,
) -> LogoutPermissionListResponse:
    result = get_my_logout_permission_requests(
        db=db,
        employee_id=employee_id,
        status=status,
        page=page,
        limit=limit,
    )
    return LogoutPermissionListResponse(
        total=result["total"],
        page=result["page"],
        limit=result["limit"],
        total_pages=result["total_pages"],
        data=[LogoutPermissionRecordResponse(**item) for item in result["data"]],
    )


async def get_logout_permission_requests_controller(
    db: Session,
    reviewer_id: int,
    status: str | None = None,
    page: int = 1,
    limit: int = 20,
    context_id: int | None = None,
) -> LogoutPermissionListResponse:
    result = get_logout_permission_requests(
        db=db,
        reviewer_id=reviewer_id,
        status=status,
        page=page,
        limit=limit,
        context_id=context_id,
    )
    return LogoutPermissionListResponse(
        total=result["total"],
        page=result["page"],
        limit=result["limit"],
        total_pages=result["total_pages"],
        data=[LogoutPermissionRecordResponse(**item) for item in result["data"]],
    )


async def review_logout_permission_controller(
    db: Session,
    reviewer_id: int,
    request_id: int,
    data: LogoutPermissionReviewRequest,
    context_id: int | None = None,
) -> LogoutPermissionRecordResponse:
    result = review_logout_permission_request(
        db=db,
        reviewer_id=reviewer_id,
        request_id=request_id,
        is_approved=bool(data.is_approved),
        context_id=context_id,
    )
    return LogoutPermissionRecordResponse(**result)
