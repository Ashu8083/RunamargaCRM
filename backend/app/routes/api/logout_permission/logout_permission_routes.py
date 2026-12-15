# backend/app/routes/api/logout_permission/logout_permission_routes.py

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.controllers.api.logout_permission.logout_permission_controller import (
    consume_logout_permission_controller,
    get_logout_permission_status_controller,
    get_my_logout_permission_requests_controller,
    request_logout_permission_controller,
)
from app.core.api_security import get_current_api_employee
from app.schemas.api.logout_permission.logout_permission_schema import (
    LogoutPermissionListResponse,
    LogoutPermissionRecordResponse,
    LogoutPermissionStatusResponse,
)


router = APIRouter(
    prefix="/logout-permission",
    tags=["Android — Logout Permission"],
)


# ========================================================================
# POST /android/logout-permission/request
# ========================================================================

@router.post(
    "/request",
    response_model=LogoutPermissionRecordResponse,
    summary="Request logout permission approval",
    description=(
        "Submit a fresh logout permission approval request for the authenticated employee.\n\n"
        "- Starts with `is_approved=false` (`can_logout=false`) and `status='Pending'`.\n"
        "- Records `requested_by` from the JWT token."
    ),
)
async def request_logout_permission_route(
    db: Session = Depends(get_db),
    employee_id: int = Depends(get_current_api_employee),
):
    return await request_logout_permission_controller(
        db=db,
        employee_id=employee_id,
    )


# ========================================================================
# GET /android/logout-permission/status
# ========================================================================

@router.get(
    "/status",
    response_model=LogoutPermissionStatusResponse,
    summary="Check logout permission status (true/false)",
    description=(
        "Returns `can_logout` (`false` initially / when Pending / Rejected / expired, `true` once Approved for the current session).\n\n"
        "Android uses `can_logout` (`is_approved`) to block/fade or allow the Logout button."
    ),
)
async def get_logout_permission_status_route(
    db: Session = Depends(get_db),
    employee_id: int = Depends(get_current_api_employee),
):
    return await get_logout_permission_status_controller(
        db=db,
        employee_id=employee_id,
    )


# ========================================================================
# POST /android/logout-permission/consume
# ========================================================================

@router.post(
    "/consume",
    response_model=LogoutPermissionStatusResponse,
    summary="Mark approved logout permission as consumed",
    description="Optional endpoint for the Android client to reset `can_logout` back to `false` after logout.",
)
async def consume_logout_permission_route(
    db: Session = Depends(get_db),
    employee_id: int = Depends(get_current_api_employee),
):
    return await consume_logout_permission_controller(
        db=db,
        employee_id=employee_id,
    )


# ========================================================================
# GET /android/logout-permission/my
# ========================================================================

@router.get(
    "/my",
    response_model=LogoutPermissionListResponse,
    summary="Track my logout permission requests",
)
async def get_my_logout_permission_requests_route(
    status: str | None = Query(
        default=None,
        description="Filter by status: 'Pending', 'Approved', or 'Rejected'.",
    ),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    employee_id: int = Depends(get_current_api_employee),
):
    return await get_my_logout_permission_requests_controller(
        db=db,
        employee_id=employee_id,
        status=status,
        page=page,
        limit=limit,
    )
