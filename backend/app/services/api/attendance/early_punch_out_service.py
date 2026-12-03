# backend/app/services/api/attendance/early_punch_out_service.py

from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.Enums.EarlyLeaveStatus import EarlyLeaveStatus
from app.core.access_control import AccessControl
from app.models.attendance import Attendance
from app.models.early_punch_request import EarlyPunchRequest
from app.models.employees import Employee


def _validate_active_employee(employee: Employee | None) -> Employee:
    """Ensure the applicant employee exists and is permitted to request attendance actions."""
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found.")

    if employee.deleted_at is not None:
        raise HTTPException(status_code=403, detail="Employee account has been deleted.")

    if employee.deactivate:
        raise HTTPException(status_code=403, detail="Employee account is deactivated.")

    if employee.status not in ("active", "WFH"):
        raise HTTPException(status_code=403, detail="Employee account is inactive.")

    return employee


def _parse_status_filter(status: str | None) -> EarlyLeaveStatus | None:
    """Parse an optional status filter string into EarlyLeaveStatus."""
    if not status:
        return None

    normalized = status.strip().upper()
    try:
        return EarlyLeaveStatus(normalized)
    except ValueError:
        allowed = [member.value for member in EarlyLeaveStatus]
        raise HTTPException(
            status_code=422,
            detail=f"Invalid status. Allowed: {allowed}.",
        )


def _to_android_dict(
    early_request: EarlyPunchRequest,
    employee_name: str | None = None,
) -> dict:
    """Convert EarlyPunchRequest ORM model into an Android API response dictionary."""
    return {
        "id": early_request.id,
        "employee_id": early_request.applied_by,
        "employee_name": employee_name,
        "date": early_request.date,
        "time": early_request.time,
        "reason": early_request.reason,
        "status": early_request.status,
        "approved_by": early_request.approved_by,
        "reviewed_at": early_request.reviewed_at,
        "review_remarks": early_request.review_remarks,
        "created_at": early_request.created_at,
    }


def _to_admin_dict(
    early_request: EarlyPunchRequest,
    employee_name: str | None = None,
) -> dict:
    """Convert EarlyPunchRequest ORM model into an Admin response dictionary."""
    status_val = (
        early_request.status.value
        if isinstance(early_request.status, EarlyLeaveStatus)
        else str(early_request.status)
    )
    return {
        "id": early_request.id,
        "applied_by": early_request.applied_by,
        "employee_name": employee_name,
        "date": early_request.date,
        "time": early_request.time,
        "reason": early_request.reason,
        "status": status_val,
        "approved_by": early_request.approved_by,
        "reviewed_at": early_request.reviewed_at,
        "review_remarks": early_request.review_remarks,
        "created_at": early_request.created_at,
        "updated_at": early_request.updated_at,
    }


def _get_visible_employee_ids(
    db: Session,
    employee: Employee,
    context_id: int | None = None,
    team_lead_context_id: int | None = None,
) -> tuple[str | None, set[int]]:
    """Return (active_context_family, set_of_visible_employee_ids) for hierarchy scoping."""
    family = AccessControl.get_active_context_family(
        db=db,
        employee=employee,
        context_id=context_id,
    )

    visible_agents = AccessControl.get_visible_agents(
        db=db,
        employee=employee,
        context_id=context_id,
        team_lead_context_id=team_lead_context_id,
    )
    visible_rms = AccessControl.get_visible_rms(
        db=db,
        employee=employee,
        context_id=context_id,
        team_lead_context_id=team_lead_context_id,
    )
    visible_team_leads = (
        AccessControl.get_visible_team_leads(
            db=db,
            employee=employee,
            context_id=context_id,
        )
        if team_lead_context_id is None
        else []
    )

    visible_ids = {
        ctx.employee_id
        for ctx in [
            *(visible_agents or []),
            *(visible_rms or []),
            *(visible_team_leads or []),
        ]
        if ctx.employee_id is not None
    }
    return family, visible_ids


# ------------------------------------------------------------------------
# ANDROID: APPLY EARLY PUNCH-OUT REQUEST
# ------------------------------------------------------------------------

def create_early_punch_out_request(
    db: Session,
    employee_id: int,
    request_date: date | None = None,
    requested_time: datetime | None = None,
    reason: str | None = None,
) -> dict:
    """
    Create an early punch-out request for the authenticated Android employee.
    No permission check — the employee applies for their own request.
    """
    employee = _validate_active_employee(
        db.query(Employee).filter(Employee.id == employee_id).first()
    )

    target_date = request_date or date.today()
    if target_date < date.today():
        raise HTTPException(
            status_code=422,
            detail="Cannot apply early punch-out for a past date.",
        )

    local_tz = datetime.now().astimezone().tzinfo
    if requested_time is None:
        target_time = datetime.now(local_tz)
    elif requested_time.tzinfo is None:
        target_time = requested_time.replace(tzinfo=local_tz)
    else:
        target_time = requested_time

    # Prevent applying if already punched out for the target date
    attendance = (
        db.query(Attendance)
        .filter(
            Attendance.employee_id == employee.id,
            Attendance.date == target_date,
            Attendance.deleted_at.is_(None),
        )
        .first()
    )
    if attendance and attendance.check_out is not None:
        raise HTTPException(
            status_code=409,
            detail="You have already punched out for this date.",
        )

    # Prevent duplicate pending/approved request for the same date
    existing_request = (
        db.query(EarlyPunchRequest)
        .filter(
            EarlyPunchRequest.applied_by == employee.id,
            EarlyPunchRequest.date == target_date,
            EarlyPunchRequest.status.in_(
                [EarlyLeaveStatus.PENDING, EarlyLeaveStatus.APPROVED]
            ),
        )
        .first()
    )
    if existing_request:
        raise HTTPException(
            status_code=409,
            detail=(
                f"An early punch-out request for {target_date.isoformat()} "
                f"is already {existing_request.status.value}."
            ),
        )

    clean_reason = reason.strip() if isinstance(reason, str) and reason.strip() else None

    early_request = EarlyPunchRequest(
        applied_by=employee.id,
        date=target_date,
        time=target_time,
        reason=clean_reason,
        status=EarlyLeaveStatus.PENDING,
    )

    try:
        db.add(early_request)
        db.commit()
        db.refresh(early_request)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to submit early punch-out request. Please try again.",
        )

    return _to_android_dict(
        early_request=early_request,
        employee_name=getattr(employee, "name", None),
    )


# ------------------------------------------------------------------------
# ANDROID: GET OWN EARLY PUNCH-OUT REQUESTS
# ------------------------------------------------------------------------

def get_my_early_punch_requests(
    db: Session,
    employee_id: int,
    status: str | None = None,
    page: int = 1,
    limit: int | None = 10,
) -> dict:
    """
    Return the authenticated Android employee's own early punch-out requests.
    Optionally filter by status: 'PENDING', 'APPROVED', 'REJECTED'.
    """
    employee_name = db.query(Employee.name).filter(Employee.id == employee_id).scalar()

    query = db.query(EarlyPunchRequest).filter(
        EarlyPunchRequest.applied_by == employee_id
    )

    status_enum = _parse_status_filter(status)
    if status_enum is not None:
        query = query.filter(EarlyPunchRequest.status == status_enum)

    total = query.count()
    ordered = query.order_by(EarlyPunchRequest.created_at.desc())

    if limit is None:
        rows = ordered.all()
        effective_limit = total or 1
        total_pages = 1
    else:
        effective_limit = limit
        total_pages = max(1, -(-total // limit))
        rows = ordered.offset((page - 1) * limit).limit(limit).all()

    return {
        "total": total,
        "page": page,
        "limit": effective_limit,
        "total_pages": total_pages,
        "data": [
            _to_android_dict(early_request=row, employee_name=employee_name)
            for row in rows
        ],
    }


# ------------------------------------------------------------------------
# ADMIN: LIST EARLY PUNCH-OUT REQUESTS
# ------------------------------------------------------------------------

def get_early_punch_requests(
    db: Session,
    employee: Employee,
    status: str | None = None,
    request_date: date | None = None,
    context_id: int | None = None,
    team_lead_context_id: int | None = None,
) -> list[dict]:
    """List early punch-out requests visible to the admin/manager."""
    if not AccessControl.has_permission(
        db=db,
        employee=employee,
        permission="leave:view",
        context_id=context_id,
    ):
        raise HTTPException(status_code=403, detail="Permission denied")

    family, visible_employee_ids = _get_visible_employee_ids(
        db=db,
        employee=employee,
        context_id=context_id,
        team_lead_context_id=team_lead_context_id,
    )
    visible_employee_ids.add(employee.id)

    query = db.query(EarlyPunchRequest, Employee).join(
        Employee, EarlyPunchRequest.applied_by == Employee.id
    )

    if family != "GLOBAL" or team_lead_context_id is not None:
        query = query.filter(EarlyPunchRequest.applied_by.in_(visible_employee_ids))

    status_enum = _parse_status_filter(status)
    if status_enum is not None:
        query = query.filter(EarlyPunchRequest.status == status_enum)

    if request_date is not None:
        query = query.filter(EarlyPunchRequest.date == request_date)

    rows = query.order_by(EarlyPunchRequest.created_at.desc()).all()

    return [
        _to_admin_dict(
            early_request=req,
            employee_name=getattr(requester, "name", None),
        )
        for req, requester in rows
    ]


# ------------------------------------------------------------------------
# ADMIN: APPROVE / REJECT EARLY PUNCH-OUT REQUEST
# ------------------------------------------------------------------------

def review_early_punch_out_request(
    db: Session,
    employee: Employee,
    request_id: int,
    target_status: EarlyLeaveStatus | str,
    review_remarks: str | None = None,
    context_id: int | None = None,
) -> dict:
    """
    Approve or reject an early punch-out request.
    Enforces 'leave:update' permission, active context, and hierarchy visibility.
    """
    if not AccessControl.has_permission(
        db=db,
        employee=employee,
        permission="leave:update",
        context_id=context_id,
    ):
        raise HTTPException(status_code=403, detail="Permission denied")

    reviewer_context = AccessControl.get_active_context(
        db=db,
        employee=employee,
        context_id=context_id,
    )
    if not reviewer_context:
        raise HTTPException(status_code=403, detail="No active employee context found")

    resolved_status = (
        target_status
        if isinstance(target_status, EarlyLeaveStatus)
        else _parse_status_filter(target_status)
    )
    if resolved_status not in (EarlyLeaveStatus.APPROVED, EarlyLeaveStatus.REJECTED):
        raise HTTPException(
            status_code=422,
            detail="Review status must be APPROVED or REJECTED.",
        )

    early_request = (
        db.query(EarlyPunchRequest)
        .filter(EarlyPunchRequest.id == request_id)
        .with_for_update()
        .first()
    )
    if not early_request:
        raise HTTPException(status_code=404, detail="Early punch-out request not found")

    if early_request.status != EarlyLeaveStatus.PENDING:
        raise HTTPException(
            status_code=400,
            detail="Only pending early punch-out requests can be reviewed",
        )

    if early_request.applied_by == employee.id:
        raise HTTPException(
            status_code=403,
            detail="You cannot review your own early punch-out request",
        )

    family, visible_employee_ids = _get_visible_employee_ids(
        db=db,
        employee=employee,
        context_id=context_id,
    )
    if family != "GLOBAL" and early_request.applied_by not in visible_employee_ids:
        raise HTTPException(
            status_code=403,
            detail="You cannot review early punch-out requests outside your hierarchy",
        )

    early_request.status = resolved_status
    early_request.approved_by = reviewer_context.id
    early_request.reviewed_at = datetime.now(timezone.utc)
    early_request.review_remarks = (
        review_remarks.strip()
        if review_remarks and review_remarks.strip()
        else None
    )

    try:
        db.commit()
        db.refresh(early_request)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to update early punch-out request.",
        )

    requester = (
        db.query(Employee).filter(Employee.id == early_request.applied_by).first()
    )
    return _to_admin_dict(
        early_request=early_request,
        employee_name=getattr(requester, "name", None),
    )


def approve_early_punch_out_request(
    db: Session,
    employee: Employee,
    request_id: int,
    review_remarks: str | None = None,
    context_id: int | None = None,
) -> dict:
    """Approve a pending early punch-out request."""
    return review_early_punch_out_request(
        db=db,
        employee=employee,
        request_id=request_id,
        target_status=EarlyLeaveStatus.APPROVED,
        review_remarks=review_remarks,
        context_id=context_id,
    )


def reject_early_punch_out_request(
    db: Session,
    employee: Employee,
    request_id: int,
    review_remarks: str | None = None,
    context_id: int | None = None,
) -> dict:
    """Reject a pending early punch-out request."""
    return review_early_punch_out_request(
        db=db,
        employee=employee,
        request_id=request_id,
        target_status=EarlyLeaveStatus.REJECTED,
        review_remarks=review_remarks,
        context_id=context_id,
    )
