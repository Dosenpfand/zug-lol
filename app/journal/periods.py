from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from flask_babel import format_date

from app.models import Journey


def _anniversary_in_year(anchor: date, year: int) -> date:
    """Return the anchor's month/day clamped to the valid days of `year`."""
    day = min(anchor.day, monthrange(year, anchor.month)[1])
    return date(year, anchor.month, day)


def get_period_start_for_date(anchor: date, target_date: date) -> date:
    """Return the validity period start date containing `target_date` for `anchor`."""
    candidate = _anniversary_in_year(anchor, target_date.year)
    if candidate <= target_date:
        return candidate
    return _anniversary_in_year(anchor, target_date.year - 1)


def get_period_bounds(anchor: date, target_date: date) -> Tuple[date, date]:
    """Return inclusive `(start_date, end_date)` of the validity period for `target_date`."""
    period_start = get_period_start_for_date(anchor, target_date)
    next_start = _anniversary_in_year(anchor, period_start.year + 1)
    return period_start, next_start - timedelta(days=1)


def get_current_klimaticket_start_date(
    start_date: date, today: Optional[date] = None
) -> date:
    """Return the start date of the current Klimaticket validity period.

    Uses the month and day of `start_date` in the year that anniversary most
    recently occurred, unless `start_date` is still in the future.
    """
    if today is None:
        today = date.today()
    if start_date > today:
        return start_date
    return get_period_start_for_date(start_date, today)


@dataclass
class ValidityPeriodStats:
    start_date: date
    end_date: date
    journeys: List[Journey]
    journey_count: int
    price_sum: float
    klimaticket_gains: float

    @property
    def start_date_formatted(self) -> str:
        return format_date(self.start_date)

    @property
    def end_date_formatted(self) -> str:
        return format_date(self.end_date)


def group_journeys_by_period(
    journeys: List[Journey], anchor: date, klimaticket_price: float
) -> List[ValidityPeriodStats]:
    """Group journeys into validity periods ordered from newest to oldest."""
    grouped: Dict[Tuple[date, date], List[Journey]] = defaultdict(list)
    for journey in journeys:
        bounds = get_period_bounds(anchor, journey.date)
        grouped[bounds].append(journey)

    periods: List[ValidityPeriodStats] = []
    for (period_start, period_end), period_journeys in sorted(
        grouped.items(), key=lambda item: item[0][0], reverse=True
    ):
        price_sum = round(sum(j.price for j in period_journeys), 2)
        klimaticket_gains = round(price_sum - klimaticket_price, 2)
        periods.append(
            ValidityPeriodStats(
                start_date=period_start,
                end_date=period_end,
                journeys=period_journeys,
                journey_count=len(period_journeys),
                price_sum=price_sum,
                klimaticket_gains=klimaticket_gains,
            )
        )
    return periods


def partition_journeys_by_period(
    journeys: List[Journey],
    start_date: Optional[date],
    klimaticket_price: float,
    today: Optional[date] = None,
) -> Tuple[
    List[Journey],
    List[Journey],
    List[ValidityPeriodStats],
    Optional[date],
    Optional[date],
]:
    """Split journeys into current and archived periods based on `start_date`."""
    if not start_date:
        return journeys, [], [], None, None

    current_start, current_end = get_period_bounds(
        start_date, get_current_klimaticket_start_date(start_date, today=today)
    )
    current_journeys = [j for j in journeys if j.date >= current_start]
    archived_journeys = [j for j in journeys if j.date < current_start]
    archived_periods = group_journeys_by_period(
        archived_journeys, start_date, klimaticket_price
    )
    return (
        current_journeys,
        archived_journeys,
        archived_periods,
        current_start,
        current_end,
    )
