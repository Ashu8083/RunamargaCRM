# backend/app/services/api/logout_permission/logout_permission_service.py

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, aliased

from app.core.access_control import AccessControl
from app.Enums.LogoutPermissionStatus import LogoutPermissionStatus
from app.models.auth_tokens import AuthToken
from app.models.employees import Employee
from app.models.logout_permission_requests import LogoutPermissionRequest


ALLOWED_STATUSES = {member.value for member in LogoutPermissionStatus}
LOGOUT_PERMISSION_VIEW_PERMISSIONS = [
    "logout-permission:view",
    "logout-permission:update",
]
LOGOUT_PERMISSION_REVIEW_PERMISSIONS = [
    "logout-permission:update",
]
FULL_VISIBILITY_CONTEXT_FAMILIES = {"GLOBAL", "MANAGER"}


def _to_naive_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _validate_employee(db: Session, employee_id: int) -> Employee:
    """Validate that an employee exists and is active."""
    employee = (
        db.query(Employee)
        .filter(
            Employee.id == employee_id,
            Employee.deleted_at.is_(None),
        )
        .first()
    )
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found.")
    if employee.deactivate:
        raise HTTPException(status_code=403, detail="Employee account is deactivated.")
    if employee.status == "inactive":
        raise HTTPException(status_code=403, detail="Employee account is inactive.")
    return employee


def _normalize_status_filter(status: str | None) -> str | None:
    if not status:
        return None
    normalized = status.strip().capitalize()
    if normalized not in ALLOWED_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid status. Allowed: {sorted(ALLOWED_STATUSES)}.",
        )
    return normalized


def _get_latest_login_time(db: Session, employee_id: int) -> datetime | None:
    """Return timestamp of the employee's latest login session (refresh token creation)."""
    return (
        db.query(func.max(AuthToken.created_at))
        .filter(
            AuthToken.employee_id == employee_id,
            AuthToken.token_type == "refresh",
        )
        .scalar()
    )


def _is_current_session_request(
    req: LogoutPermissionRequest,
    latest_login: datetime | None,
) -> bool:
    """Return True if the request has not been consumed and belongs to the latest login session."""
    if req.consumed_at is not None:
        return False
    if latest_login is None:
        return True
    req_time = _to_naive_utc(req.created_at)
    login_time = _to_naive_utc(latest_login)
    if req_time is None or login_time is None:
        return True
    return req_time >= login_time


def _get_current_session_request(
    db: Session,
    employee_id: int,
    statuses: list[LogoutPermissionStatus] | None = None,
) -> LogoutPermissionRequest | None:
    """Fetch the newest unconsumed request for the employee's current login session."""
    latest_login = _get_latest_login_time(db=db, employee_id=employee_id)
    query = db.query(LogoutPermissionRequest).filter(
        LogoutPermissionRequest.requested_by == employee_id,
        LogoutPermissionRequest.consumed_at.is_(None),
    )
    if statuses:
        query = query.filter(LogoutPermissionRequest.status.in_(statuses))

    latest_request = query.order_by(LogoutPermissionRequest.id.desc()).first()
    if not latest_request:
        return None
    if not _is_current_session_request(latest_request, latest_login):
        return None
    return latest_request


def _record_to_dict(
    req: LogoutPermissionRequest,
    requester_name: str | None = None,
    approver_name: str | None = None,
    message: str | None = None,
) -> dict:
    status_val = (
        req.status.value
        if isinstance(req.status, LogoutPermissionStatus)
        else str(req.status)
    )
    can_logout = bool(
        req.is_approved
        and status_val == LogoutPermissionStatus.APPROVED.value
        and req.consumed_at is None
    )
    return {
        "id": req.id,
        "requested_by": req.requested_by,
        "requested_by_name": requester_name,
        "is_approved": bool(req.is_approved),
        "can_logout": can_logout,
        "status": status_val,
        "approved_by": req.approved_by,
        "approved_by_name": approver_name,
        "reviewed_at": req.reviewed_at,
        "consumed_at": req.consumed_at,
        "created_at": req.created_at,
        "message": message,
    }


def _resolve_names(
    db: Session,
    requested_by: int,
    approved_by: int | None,
) -> tuple[str | None, str | None]:
    ids = {requested_by}
    if approved_by is not None:
        ids.add(approved_by)
    rows = db.query(Employee.id, Employee.name).filter(Employee.id.in_(ids)).all()
    name_map = {emp_id: name for emp_id, name in rows}
    return name_map.get(requested_by), name_map.get(approved_by)


# ------------------------------------------------------------------------
# EMPLOYEE: REQUEST LOGOUT PERMISSION
# ------------------------------------------------------------------------

def request_logout_permission(
    db: Session,
    employee_id: int,
) -> dict:
    """
    Create a fresh logout permission approval request for the authenticated employee.
    Starts with is_approved=False (can_logout=False) and status='Pending'.
    Requires a fresh request per session; old approvals from prior logins/logouts are ignored.
    """
    employee = _validate_employee(db=db, employee_id=employee_id)

    existing = _get_current_session_request(
        db=db,
        employee_id=employee.id,
        statuses=[LogoutPermissionStatus.PENDING, LogoutPermissionStatus.APPROVED],
    )
    if existing:
        if existing.status == LogoutPermissionStatus.PENDING:
            raise HTTPException(
                status_code=409,
                detail="A logout permission request is already pending approval.",
            )
        raise HTTPException(
            status_code=409,
            detail="Your logout permission request is already approved. You can logout now.",
        )

    new_request = LogoutPermissionRequest(
        requested_by=employee.id,
        is_approved=False,
        status=LogoutPermissionStatus.PENDING,
        created_at=datetime.now(timezone.utc),
    )

    try:
        db.add(new_request)
        db.commit()
        db.refresh(new_request)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to submit logout permission request.",
        )

    return _record_to_dict(
        req=new_request,
        requester_name=employee.name,
        approver_name=None,
        message="Logout permission request submitted. Waiting for approval.",
    )


# ------------------------------------------------------------------------
# EMPLOYEE: CHECK LOGOUT PERMISSION BOOLEAN STATUS (false -> fade, true -> allow)
# ------------------------------------------------------------------------

def get_logout_permission_status(
    db: Session,
    employee_id: int,
) -> dict:
    """
    Return simple boolean can_logout for the Android frontend:
    - False when not requested, Pending, Rejected, or belonging to an older session
    - True only when freshly Approved in the current session
    """
    employee = _validate_employee(db=db, employee_id=employee_id)
    latest_request = _get_current_session_request(db=db, employee_id=employee.id)

    if not latest_request:
        return {
            "can_logout": False,
            "is_approved": False,
            "status": "None",
            "request_id": None,
            "requested_by": employee.id,
            "requested_by_name": employee.name,
            "approved_by": None,
            "approved_by_name": None,
            "requested_at": None,
            "reviewed_at": None,
            "message": "Logout permission not requested yet.",
        }

    requester_name, approver_name = _resolve_names(
        db=db,
        requested_by=latest_request.requested_by,
        approved_by=latest_request.approved_by,
    )
    status_val = (
        latest_request.status.value
        if isinstance(latest_request.status, LogoutPermissionStatus)
        else str(latest_request.status)
    )
    can_logout = bool(
        latest_request.is_approved
        and status_val == LogoutPermissionStatus.APPROVED.value
    )

    if can_logout:
        msg = "Logout permission approved."
    elif status_val == LogoutPermissionStatus.PENDING.value:
        msg = "Logout permission request is pending approval."
    else:
        msg = "Logout permission request was rejected."

    return {
        "can_logout": can_logout,
        "is_approved": bool(latest_request.is_approved),
        "status": status_val,
        "request_id": latest_request.id,
        "requested_by": latest_request.requested_by,
        "requested_by_name": requester_name,
        "approved_by": latest_request.approved_by,
        "approved_by_name": approver_name,
        "requested_at": latest_request.created_at,
        "reviewed_at": latest_request.reviewed_at,
        "message": msg,
    }


# ------------------------------------------------------------------------
# EMPLOYEE: CONSUME APPROVED LOGOUT PERMISSION AFTER LOGOUT
# ------------------------------------------------------------------------

def consume_logout_permission(
    db: Session,
    employee_id: int,
) -> dict:
    """
    Mark unconsumed logout permission requests as consumed once logout completes,
    resetting can_logout back to False for future sessions.
    """
    employee = _validate_employee(db=db, employee_id=employee_id)
    now = datetime.now(timezone.utc)

    active_approved = (
        db.query(LogoutPermissionRequest)
        .filter(
            LogoutPermissionRequest.requested_by == employee.id,
            LogoutPermissionRequest.status == LogoutPermissionStatus.APPROVED,
            LogoutPermissionRequest.is_approved.is_(True),
            LogoutPermissionRequest.consumed_at.is_(None),
        )
        .all()
    )

    if active_approved:
        unconsumed = (
            db.query(LogoutPermissionRequest)
            .filter(
                LogoutPermissionRequest.requested_by == employee.id,
                LogoutPermissionRequest.consumed_at.is_(None),
            )
            .all()
        )
        for req in unconsumed:
            req.consumed_at = now
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail="Failed to consume logout permission.",
            )

    last_req = active_approved[-1] if active_approved else None
    approver_name = None
    if last_req and last_req.approved_by is not None:
        _, approver_name = _resolve_names(
            db=db,
            requested_by=last_req.requested_by,
            approved_by=last_req.approved_by,
        )

    return {
        "can_logout": False,
        "is_approved": False,
        "status": "None",
        "request_id": last_req.id if last_req else None,
        "requested_by": employee.id,
        "requested_by_name": employee.name,
        "approved_by": last_req.approved_by if last_req else None,
        "approved_by_name": approver_name,
        "requested_at": last_req.created_at if last_req else None,
        "reviewed_at": last_req.reviewed_at if last_req else None,
        "message": (
            "Logout permission consumed."
            if active_approved
            else "No active approved logout permission to consume."
        ),
    }


# ------------------------------------------------------------------------
# EMPLOYEE: OWN LOGOUT PERMISSION REQUEST HISTORY
# ------------------------------------------------------------------------

def get_my_logout_permission_requests(
    db: Session,
    employee_id: int,
    status: str | None = None,
    page: int = 1,
    limit: int = 10,
) -> dict:
    """Return paginated logout permission history for the authenticated employee."""
    employee = _validate_employee(db=db, employee_id=employee_id)

    approver_alias = aliased(Employee)
    query = (
        db.query(LogoutPermissionRequest, approver_alias.name)
        .outerjoin(approver_alias, LogoutPermissionRequest.approved_by == approver_alias.id)
        .filter(LogoutPermissionRequest.requested_by == employee.id)
    )

    normalized_status = _normalize_status_filter(status)
    if normalized_status:
        query = query.filter(LogoutPermissionRequest.status == normalized_status)
        if normalized_status == LogoutPermissionStatus.PENDING.value:
            query = query.filter(LogoutPermissionRequest.consumed_at.is_(None))

    total = query.count()
    total_pages = max(1, -(-total // limit))

    rows = (
        query.order_by(
            LogoutPermissionRequest.created_at.desc(),
            LogoutPermissionRequest.id.desc(),
        )
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": total_pages,
        "data": [
            _record_to_dict(
                req=req,
                requester_name=employee.name,
                approver_name=approver_name,
            )
            for req, approver_name in rows
        ],
    }


# ------------------------------------------------------------------------
# WEBSITE AUTHORIZED REVIEWER: LIST & APPROVE / REJECT
# ------------------------------------------------------------------------

def _get_authorized_reviewer_scope(
    db: Session,
    reviewer: Employee,
    required_permissions: list[str],
    context_id: int | None = None,
) -> tuple[str | None, set[int]]:
    """
    Validate that the website reviewer has an active context and is authorized
    (via logout-permission RBAC permission / '*' wildcard or GLOBAL Admin context).
    Returns (context_family, visible_employee_ids).
    """
    reviewer_context = AccessControl.get_active_context(
        db=db,
        employee=reviewer,
        context_id=context_id,
    )
    if not reviewer_context or not reviewer_context.context:
        raise HTTPException(
            status_code=403,
            detail="No valid active employee context.",
        )

    family = AccessControl.get_context_family(reviewer_context.context.code)
    has_explicit_permission = AccessControl.has_any_permission(
        db=db,
        employee=reviewer,
        permissions=required_permissions,
        context_id=reviewer_context.id,
    )
    if family != "GLOBAL" and not has_explicit_permission:
        raise HTTPException(
            status_code=403,
            detail="Permission denied. Only authorized users can manage logout permissions.",
        )

    if family in FULL_VISIBILITY_CONTEXT_FAMILIES:
        return family, set()

    visible_agents = AccessControl.get_visible_agents(
        db=db,
        employee=reviewer,
        context_id=reviewer_context.id,
    )
    visible_rms = AccessControl.get_visible_rms(
        db=db,
        employee=reviewer,
        context_id=reviewer_context.id,
    )
    visible_employee_ids = {
        ctx.employee_id
        for ctx in [*(visible_agents or []), *(visible_rms or [])]
        if ctx.employee_id is not None
    }
    return family, visible_employee_ids


def get_logout_permission_requests(
    db: Session,
    reviewer_id: int,
    status: str | None = None,
    page: int = 1,
    limit: int = 20,
    context_id: int | None = None,
) -> dict:
    """List logout permission requests for authorized website users."""
    reviewer = _validate_employee(db=db, employee_id=reviewer_id)
    family, visible_employee_ids = _get_authorized_reviewer_scope(
        db=db,
        reviewer=reviewer,
        required_permissions=LOGOUT_PERMISSION_VIEW_PERMISSIONS,
        context_id=context_id,
    )

    requester_alias = aliased(Employee)
    approver_alias = aliased(Employee)

    query = (
        db.query(
            LogoutPermissionRequest,
            requester_alias.name,
            approver_alias.name,
        )
        .join(requester_alias, LogoutPermissionRequest.requested_by == requester_alias.id)
        .outerjoin(approver_alias, LogoutPermissionRequest.approved_by == approver_alias.id)
    )

    if family not in FULL_VISIBILITY_CONTEXT_FAMILIES:
        if not visible_employee_ids:
            return {
                "total": 0,
                "page": page,
                "limit": limit,
                "total_pages": 1,
                "data": [],
            }
        query = query.filter(
            LogoutPermissionRequest.requested_by.in_(visible_employee_ids)
        )

    normalized_status = _normalize_status_filter(status)
    if normalized_status:
        query = query.filter(LogoutPermissionRequest.status == normalized_status)
        if normalized_status == LogoutPermissionStatus.PENDING.value:
            query = query.filter(LogoutPermissionRequest.consumed_at.is_(None))

    total = query.count()
    total_pages = max(1, -(-total // limit))

    rows = (
        query.order_by(
            LogoutPermissionRequest.created_at.desc(),
            LogoutPermissionRequest.id.desc(),
        )
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": total_pages,
        "data": [
            _record_to_dict(
                req=req,
                requester_name=requester_name,
                approver_name=approver_name,
            )
            for req, requester_name, approver_name in rows
        ],
    }


def review_logout_permission_request(
    db: Session,
    reviewer_id: int,
    request_id: int,
    is_approved: bool,
    context_id: int | None = None,
) -> dict:
    """
    Approve (is_approved=True) or reject (is_approved=False) a fresh pending logout request.
    Restricted to authorized website reviewers; records approved_by and reviewed_at.
    """
    reviewer = _validate_employee(db=db, employee_id=reviewer_id)
    family, visible_employee_ids = _get_authorized_reviewer_scope(
        db=db,
        reviewer=reviewer,
        required_permissions=LOGOUT_PERMISSION_REVIEW_PERMISSIONS,
        context_id=context_id,
    )

    req = (
        db.query(LogoutPermissionRequest)
        .filter(LogoutPermissionRequest.id == request_id)
        .with_for_update()
        .first()
    )
    if not req:
        raise HTTPException(
            status_code=404,
            detail="Logout permission request not found.",
        )

    if req.requested_by == reviewer.id:
        raise HTTPException(
            status_code=403,
            detail="You cannot review your own logout permission request.",
        )

    if (
        family not in FULL_VISIBILITY_CONTEXT_FAMILIES
        and req.requested_by not in visible_employee_ids
    ):
        raise HTTPException(
            status_code=403,
            detail="You cannot review logout permission requests outside your hierarchy.",
        )

    if req.consumed_at is not None:
        raise HTTPException(
            status_code=400,
            detail="This logout permission request has already been consumed/expired. A fresh request is required.",
        )

    latest_login = _get_latest_login_time(db=db, employee_id=req.requested_by)
    if not _is_current_session_request(req, latest_login):
        raise HTTPException(
            status_code=400,
            detail="This logout permission request belongs to an older session. A fresh request is required.",
        )

    if req.status != LogoutPermissionStatus.PENDING:
        raise HTTPException(
            status_code=400,
            detail="Only pending logout permission requests can be reviewed.",
        )

    req.is_approved = bool(is_approved)
    req.status = (
        LogoutPermissionStatus.APPROVED
        if is_approved
        else LogoutPermissionStatus.REJECTED
    )
    req.approved_by = reviewer.id
    req.reviewed_at = datetime.now(timezone.utc)

    try:
        db.commit()
        db.refresh(req)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to update logout permission request.",
        )

    requester_name, approver_name = _resolve_names(
        db=db,
        requested_by=req.requested_by,
        approved_by=req.approved_by,
    )

    return _record_to_dict(
        req=req,
        requester_name=requester_name,
        approver_name=approver_name,
        message=(
            "Logout permission approved."
            if req.is_approved
            else "Logout permission rejected."
        ),
    )
