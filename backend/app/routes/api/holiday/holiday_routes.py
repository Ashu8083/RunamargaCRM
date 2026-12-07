# backend/app/routes/api/holiday/holiday_routes.py

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.controllers.api.holiday.holiday_controller import (
    get_holidays_controller,
)
from app.core.api_security import get_current_api_employee
from app.schemas.api.holiday.holiday_schema import HolidayMonthResponse


router = APIRouter(
    prefix="/holidays",
    tags=["Android Holidays"],
)


@router.get(
    "",
    response_model=HolidayMonthResponse,
    summary="Fetch company holidays by month",
)
async def get_holidays(
    month: int | None = Query(
        default=None,
        ge=1,
        le=12,
        description="Month (1-12). Defaults to current month if omitted.",
    ),
    db: Session = Depends(get_db),
    employee_id: int = Depends(get_current_api_employee),
):
    """
    Fetch active company holidays for the requested month (1-12).
    Defaults to the current month if omitted.
    """
    return await get_holidays_controller(
        db=db,
        month=month,
    )
