# backend/app/services/api/holiday/holiday_service.py

import calendar
from datetime import date

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.holidays import Holiday


def get_holidays_by_month(
    db: Session,
    month: int | None = None,
) -> dict:
    """
    Fetch active company holidays for a month in the current year.

    - If month is omitted, defaults to the current month.
    - If month is provided (1-12), fetches active holidays for that month
      of the current year.
    """
    today = date.today()
    target_year = today.year
    target_month = today.month if month is None else month

    if target_month < 1 or target_month > 12:
        raise HTTPException(
            status_code=400,
            detail="Month must be between 1 and 12.",
        )

    _, last_day = calendar.monthrange(target_year, target_month)
    filter_start_date = date(target_year, target_month, 1)
    filter_end_date = date(target_year, target_month, last_day)

    records = (
        db.query(Holiday)
        .filter(
            Holiday.is_active.is_(True),
            Holiday.date >= filter_start_date,
            Holiday.date <= filter_end_date,
        )
        .order_by(Holiday.date.asc(), Holiday.id.asc())
        .all()
    )

    data = [
        {
            "id": holiday.id,
            "name": holiday.name,
            "date": holiday.date,
            "day": holiday.date.strftime("%A"),
            "description": holiday.description,
            "is_active": holiday.is_active,
        }
        for holiday in records
    ]

    return {
        "month": target_month,
        "year": target_year,
        "total": len(data),
        "data": data,
    }
