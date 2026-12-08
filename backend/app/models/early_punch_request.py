# backend/app/models/early_punch_request.py

from sqlalchemy import (
    Column,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
    TIMESTAMP,
    CheckConstraint,
    Index,
    Enum
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.Enums.EarlyLeaveStatus import EarlyLeaveStatus
from app.models.base import Base


class EarlyPunchRequest(Base):
    __tablename__ = "early_punch_requests"

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    # Employee who applied for the leave
    applied_by = Column(
        Integer,
        ForeignKey(
            "employees.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )
    date = Column(
        Date,
        nullable=False,
    )
    time = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
    )
    # Examples: Full Day Leave, WFH
    reason = Column(
        Text,
        nullable=True,
    )

    # Pending, Approved, Rejected
    status = Column(
        Enum(EarlyLeaveStatus, name="early_leave_status"),
        default=EarlyLeaveStatus.PENDING,
        nullable=False,
        index=True,
    )

    # EmployeeContext that reviewed the request
    approved_by = Column(
        Integer,
        ForeignKey(
            "employee_contexts.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    reviewed_at = Column(
        TIMESTAMP(timezone=True),
        nullable=True,
    )

    review_remarks = Column(
        Text,
        nullable=True,
    )

    created_at = Column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        TIMESTAMP(timezone=True),
        onupdate=func.now(),
    )

    # Relationships
    applicant = relationship(
        "Employee",
        foreign_keys=[applied_by],
    )

    approver_context = relationship(
        "EmployeeContext",
        foreign_keys=[approved_by],
    )

    __table_args__ = (
        Index(
            "ix_early_leave_applied_by_dates",
            "applied_by",
            "date",
        ),
    )