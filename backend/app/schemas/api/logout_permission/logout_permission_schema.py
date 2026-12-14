# backend/app/schemas/api/logout_permission/logout_permission_schema.py

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class LogoutPermissionStatusResponse(BaseModel):
    """
    Frontend gate response:
    - can_logout = False -> keep logout button faded/disabled
    - can_logout = True  -> enable logout button
    """

    can_logout: bool = Field(
        description="False when unrequested/Pending/Rejected; True when Approved for the current session.",
    )
    is_approved: bool = False
    status: str = Field(
        description="'None', 'Pending', 'Approved', or 'Rejected'.",
    )
    request_id: int | None = None
    requested_by: int
    requested_by_name: str | None = None
    approved_by: int | None = None
    approved_by_name: str | None = None
    requested_at: datetime | None = None
    reviewed_at: datetime | None = None
    message: str


class LogoutPermissionRecordResponse(BaseModel):
    """Recorded logout permission request with requester and approver metadata."""

    id: int
    requested_by: int
    requested_by_name: str | None = None
    is_approved: bool
    can_logout: bool
    status: str
    approved_by: int | None = None
    approved_by_name: str | None = None
    reviewed_at: datetime | None = None
    consumed_at: datetime | None = None
    created_at: datetime | None = None
    message: str | None = None


class LogoutPermissionListResponse(BaseModel):
    """Paginated list of logout permission requests."""

    total: int
    page: int
    limit: int
    total_pages: int
    data: list[LogoutPermissionRecordResponse]


class LogoutPermissionReviewRequest(BaseModel):
    """Approve or reject a logout permission request."""

    is_approved: bool | None = Field(
        default=None,
        description="True to approve (allow logout), False to reject.",
    )
    status: Literal["Approved", "Rejected"] | None = Field(
        default=None,
        description="Review decision: 'Approved' or 'Rejected'.",
    )

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            return value.strip().capitalize()
        return value

    @model_validator(mode="after")
    def resolve_decision(self):
        if self.is_approved is None and self.status is None:
            raise ValueError(
                "Provide either 'is_approved' (bool) or 'status' ('Approved' / 'Rejected')."
            )

        if self.is_approved is not None and self.status is not None:
            expected_status = "Approved" if self.is_approved else "Rejected"
            if self.status != expected_status:
                raise ValueError("'is_approved' and 'status' conflict.")
        elif self.is_approved is not None:
            self.status = "Approved" if self.is_approved else "Rejected"
        else:
            self.is_approved = self.status == "Approved"

        return self
