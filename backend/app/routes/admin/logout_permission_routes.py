# backend/app/routes/admin/logout_permission_routes.py

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.controllers.api.logout_permission.logout_permission_controller import (
    get_logout_permission_requests_controller,
    review_logout_permission_controller,
)
from app.core.security import get_current_employee
from app.models.employees import Employee
from app.schemas.api.logout_permission.logout_permission_schema import (
    LogoutPermissionListResponse,
    LogoutPermissionRecordResponse,
    LogoutPermissionReviewRequest,
)


router = APIRouter(
    prefix="/logout-permission",
    tags=["Logout Permission"],
    dependencies=[Depends(get_current_employee)],
)


def _resolve_context_id(request: Request, context_id: int | None) -> int | None:
    if context_id is not None:
        return context_id
    return getattr(request.state, "employee_context_id", None)


# ========================================================================
# GET /api/logout-permission/requests
# ========================================================================

@router.get(
    "/requests",
    response_model=LogoutPermissionListResponse,
    summary="List logout permission requests (authorized website users only)",
)
async def get_logout_permission_requests_route(
    request: Request,
    status: str | None = Query(
        default=None,
        description="Filter by status: 'Pending', 'Approved', or 'Rejected'.",
    ),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    context_id: int | None = Query(
        default=None,
        description="Optional active EmployeeContext ID override.",
    ),
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    return await get_logout_permission_requests_controller(
        db=db,
        reviewer_id=current_employee.id,
        status=status,
        page=page,
        limit=limit,
        context_id=_resolve_context_id(request, context_id),
    )


# ========================================================================
# PATCH /api/logout-permission/{request_id}/review
# ========================================================================

@router.patch(
    "/{request_id}/review",
    response_model=LogoutPermissionRecordResponse,
    summary="Approve or reject a logout permission request (authorized website users only)",
)
async def review_logout_permission_route(
    request_id: int,
    review_data: LogoutPermissionReviewRequest,
    request: Request,
    context_id: int | None = Query(
        default=None,
        description="Optional active EmployeeContext ID override.",
    ),
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    return await review_logout_permission_controller(
        db=db,
        reviewer_id=current_employee.id,
        request_id=request_id,
        data=review_data,
        context_id=_resolve_context_id(request, context_id),
    )


# ========================================================================
# PATCH /api/logout-permission/{request_id}/approve
# ========================================================================

@router.patch(
    "/{request_id}/approve",
    response_model=LogoutPermissionRecordResponse,
    summary="Approve a logout permission request (authorized website users only)",
)
async def approve_logout_permission_route(
    request_id: int,
    request: Request,
    context_id: int | None = Query(
        default=None,
        description="Optional active EmployeeContext ID override.",
    ),
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    return await review_logout_permission_controller(
        db=db,
        reviewer_id=current_employee.id,
        request_id=request_id,
        data=LogoutPermissionReviewRequest(is_approved=True),
        context_id=_resolve_context_id(request, context_id),
    )


# ========================================================================
# PATCH /api/logout-permission/{request_id}/reject
# ========================================================================

@router.patch(
    "/{request_id}/reject",
    response_model=LogoutPermissionRecordResponse,
    summary="Reject a logout permission request (authorized website users only)",
)
async def reject_logout_permission_route(
    request_id: int,
    request: Request,
    context_id: int | None = Query(
        default=None,
        description="Optional active EmployeeContext ID override.",
    ),
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    return await review_logout_permission_controller(
        db=db,
        reviewer_id=current_employee.id,
        request_id=request_id,
        data=LogoutPermissionReviewRequest(is_approved=False),
        context_id=_resolve_context_id(request, context_id),
    )
