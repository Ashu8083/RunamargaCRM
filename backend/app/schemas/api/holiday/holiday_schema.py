# backend/app/schemas/api/holiday/holiday_schema.py

from datetime import date as DateType

from pydantic import BaseModel, ConfigDict, Field


class HolidayRecord(BaseModel):
    """
    Formatted active company holiday record for the Android API.
    """

    id: int
    name: str
    date: DateType
    day: str = Field(
        description="Day of the week (e.g. 'Monday').",
    )
    description: str | None = None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class HolidayMonthResponse(BaseModel):
    """
    Month-based holiday list response for Android.
    """

    month: int
    year: int
    total: int
    data: list[HolidayRecord]
