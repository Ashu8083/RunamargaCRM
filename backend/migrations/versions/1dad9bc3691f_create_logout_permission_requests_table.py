"""create logout permission requests table

Revision ID: 1dad9bc3691f
Revises: ea3822300f2e
Create Date: 2026-12-13 22:07:41.050308

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "1dad9bc3691f"
down_revision: Union[str, Sequence[str], None] = "ea3822300f2e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the logout_permission_requests table."""
    op.create_table(
        "logout_permission_requests",
        sa.Column(
            "id",
            sa.Integer(),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "requested_by",
            sa.Integer(),
            sa.ForeignKey(
                "employees.id",
                ondelete="CASCADE",
            ),
            nullable=False,
        ),
        sa.Column(
            "is_approved",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "status",
            sa.Enum(
                "Pending",
                "Approved",
                "Rejected",
                name="logout_permission_status_enum",
            ),
            nullable=False,
            server_default="Pending",
        ),
        sa.Column(
            "approved_by",
            sa.Integer(),
            sa.ForeignKey(
                "employees.id",
                ondelete="SET NULL",
            ),
            nullable=True,
        ),
        sa.Column(
            "reviewed_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "consumed_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
        ),
    )

    op.create_index(
        "ix_logout_permission_requests_id",
        "logout_permission_requests",
        ["id"],
        unique=False,
    )
    op.create_index(
        "ix_logout_permission_requests_requested_by",
        "logout_permission_requests",
        ["requested_by"],
        unique=False,
    )
    op.create_index(
        "ix_logout_permission_requests_is_approved",
        "logout_permission_requests",
        ["is_approved"],
        unique=False,
    )
    op.create_index(
        "ix_logout_permission_requests_status",
        "logout_permission_requests",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_logout_permission_requests_approved_by",
        "logout_permission_requests",
        ["approved_by"],
        unique=False,
    )
    op.create_index(
        "ix_logout_permission_requests_requested_by_status",
        "logout_permission_requests",
        ["requested_by", "status"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the logout_permission_requests table and enum."""
    op.drop_index(
        "ix_logout_permission_requests_requested_by_status",
        table_name="logout_permission_requests",
    )
    op.drop_index(
        "ix_logout_permission_requests_approved_by",
        table_name="logout_permission_requests",
    )
    op.drop_index(
        "ix_logout_permission_requests_status",
        table_name="logout_permission_requests",
    )
    op.drop_index(
        "ix_logout_permission_requests_is_approved",
        table_name="logout_permission_requests",
    )
    op.drop_index(
        "ix_logout_permission_requests_requested_by",
        table_name="logout_permission_requests",
    )
    op.drop_index(
        "ix_logout_permission_requests_id",
        table_name="logout_permission_requests",
    )

    op.drop_table("logout_permission_requests")

    sa.Enum(
        "Pending",
        "Approved",
        "Rejected",
        name="logout_permission_status_enum",
    ).drop(op.get_bind(), checkfirst=True)
