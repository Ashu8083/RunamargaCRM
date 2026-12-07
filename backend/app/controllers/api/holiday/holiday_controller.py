# backend/app/controllers/api/holiday/holiday_controller.py

from sqlalchemy.orm import Session

from app.schemas.api.holiday.holiday_schema import HolidayMonthResponse
from app.services.api.holiday.holiday_service import get_holidays_by_month


async def get_holidays_controller(
    db: Session,
    month: int | None = None,
) -> HolidayMonthResponse:
    """
    Controller for fetching active company holidays for a given month.
    """
    result = get_holidays_by_month(
        db=db,
        month=month,
    )

    return HolidayMonthResponse(**result)
