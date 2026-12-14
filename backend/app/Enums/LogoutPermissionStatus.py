# backend/app/Enums/LogoutPermissionStatus.py

from enum import Enum


class LogoutPermissionStatus(str, Enum):
    PENDING = "Pending"
    APPROVED = "Approved"
    REJECTED = "Rejected"
