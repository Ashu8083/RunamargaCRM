# backend/app/models/logout_permission_requests.py

from sqlalchemy import (
    Boolean,
    Column,
    Enum,
    ForeignKey,
    Index,
    Integer,
    TIMESTAMP,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.Enums.LogoutPermissionStatus import LogoutPermissionStatus
from app.models.base import Base


class LogoutPermissionRequest(Base):
    __tablename__ = "logout_permission_requests"

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    # Employee who requested logout permission
    requested_by = Column(
        Integer,
        ForeignKey(
            "employees.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # Simple boolean flag for frontend: False (fade/blocked) -> True (allow logout)
    is_approved = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
        index=True,
    )

    # Pending, Approved, Rejected
    status = Column(
        Enum(
            LogoutPermissionStatus,
            name="logout_permission_status_enum",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=LogoutPermissionStatus.PENDING,
        server_default=LogoutPermissionStatus.PENDING.value,
        index=True,
    )

    # Employee who approved or rejected the request
    approved_by = Column(
        Integer,
        ForeignKey(
            "employees.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    reviewed_at = Column(
        TIMESTAMP(timezone=True),
        nullable=True,
    )

    consumed_at = Column(
        TIMESTAMP(timezone=True),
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
    requester = relationship(
        "Employee",
        foreign_keys=[requested_by],
    )

    approver = relationship(
        "Employee",
        foreign_keys=[approved_by],
    )

    __table_args__ = (
        Index(
            "ix_logout_permission_requests_requested_by_status",
            "requested_by",
            "status",
        ),
    )
