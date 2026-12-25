"""Schedules for recurring jobs: every day, chosen weekdays, or every N hours."""

from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from . import config

Day = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAYS: list[Day] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class Schedule(BaseModel):
    frequency: Literal["daily", "weekly", "hourly"]
    time: str = Field("09:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="24-hour local time, HH:MM")
    days: list[Day] = Field(default_factory=list, description="Weekdays, for weekly schedules")
    every_hours: int = Field(1, ge=1, le=168, description="Interval, for hourly schedules")

    @model_validator(mode="after")
    def weekly_needs_days(self):
        if self.frequency == "weekly" and not self.days:
            raise ValueError("A weekly schedule needs at least one weekday.")
        return self

    def next_run(self, after: datetime) -> datetime:
        if self.frequency == "hourly":
            return after + timedelta(hours=self.every_hours)
        local = after.astimezone(config.timezone())
        hour, minute = map(int, self.time.split(":"))
        wanted = self.days if self.frequency == "weekly" else DAYS
        for offset in range(8):
            day = local.date() + timedelta(days=offset)
            moment = datetime(day.year, day.month, day.day, hour, minute, tzinfo=config.timezone())
            if DAYS[day.weekday()] in wanted and moment.timestamp() > after.timestamp():
                return moment
        raise AssertionError("unreachable: a week always contains a wanted day")

    def describe(self) -> str:
        if self.frequency == "hourly":
            return "every hour" if self.every_hours == 1 else f"every {self.every_hours} hours"
        if self.frequency == "daily":
            return f"every day at {self.time}"
        return f"every {', '.join(day.capitalize() for day in DAYS if day in self.days)} at {self.time}"


def local_now() -> datetime:
    return datetime.now(config.timezone())


def parse_future(text: str) -> datetime:
    """Parse an ISO date and time. Without an offset it is local time."""
    try:
        moment = datetime.fromisoformat(text.strip())
    except ValueError:
        raise ValueError(f"'{text}' is not a date and time I can use.") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=config.timezone())
    if moment <= local_now():
        raise ValueError(f"{moment:%d %b %Y %H:%M} is in the past.")
    return moment


def show(utc_text: str) -> str:
    moment = datetime.fromisoformat(utc_text.replace("Z", "+00:00")).astimezone(config.timezone())
    return f"{moment:%a %d %b, %H:%M}"
