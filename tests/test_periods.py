from datetime import date
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flask import Flask


class TestPeriods:
    def test_current_start_date_before_anniversary(self, app: "Flask") -> None:
        with app.app_context():
            from app.journal.periods import get_current_klimaticket_start_date

            start = date(2023, 11, 15)
            assert get_current_klimaticket_start_date(
                start, today=date(2025, 11, 14)
            ) == date(2024, 11, 15)

    def test_current_start_date_on_anniversary(self, app: "Flask") -> None:
        with app.app_context():
            from app.journal.periods import get_current_klimaticket_start_date

            start = date(2023, 11, 15)
            assert get_current_klimaticket_start_date(
                start, today=date(2025, 11, 15)
            ) == date(2025, 11, 15)

    def test_current_start_date_after_anniversary(self, app: "Flask") -> None:
        with app.app_context():
            from app.journal.periods import get_current_klimaticket_start_date

            start = date(2023, 11, 15)
            assert get_current_klimaticket_start_date(
                start, today=date(2025, 12, 1)
            ) == date(2025, 11, 15)

    def test_current_start_date_future_start_preserved(self, app: "Flask") -> None:
        with app.app_context():
            from app.journal.periods import get_current_klimaticket_start_date

            start = date(2027, 3, 1)
            assert get_current_klimaticket_start_date(
                start, today=date(2026, 12, 30)
            ) == date(2027, 3, 1)

    def test_current_start_date_leap_day(self, app: "Flask") -> None:
        with app.app_context():
            from app.journal.periods import get_current_klimaticket_start_date

            start = date(2024, 2, 29)
            assert get_current_klimaticket_start_date(
                start, today=date(2025, 2, 27)
            ) == date(2024, 2, 29)
            assert get_current_klimaticket_start_date(
                start, today=date(2025, 2, 28)
            ) == date(2025, 2, 28)
            assert get_current_klimaticket_start_date(
                start, today=date(2026, 3, 1)
            ) == date(2026, 2, 28)
            assert get_current_klimaticket_start_date(
                start, today=date(2028, 2, 29)
            ) == date(2028, 2, 29)

    def test_period_bounds_adjacent_days(self, app: "Flask") -> None:
        with app.app_context():
            from app.journal.periods import get_period_bounds

            anchor = date(2022, 10, 26)
            assert get_period_bounds(anchor, date(2024, 10, 25)) == (
                date(2023, 10, 26),
                date(2024, 10, 25),
            )
            assert get_period_bounds(anchor, date(2024, 10, 26)) == (
                date(2024, 10, 26),
                date(2025, 10, 25),
            )

    def test_group_journeys_by_period(self, app: "Flask") -> None:
        with app.app_context():
            from app.journal.periods import group_journeys_by_period
            from app.models import Journey

            anchor = date(2022, 11, 1)
            journeys = [
                Journey(
                    origin="A", destination="B", price=50.0, date=date(2025, 3, 10)
                ),
                Journey(
                    origin="B", destination="A", price=75.5, date=date(2024, 12, 1)
                ),
                Journey(
                    origin="C", destination="D", price=1200.0, date=date(2024, 5, 1)
                ),
            ]
            periods = group_journeys_by_period(
                journeys, anchor, klimaticket_price=1095.0
            )
            assert len(periods) == 2

            assert periods[0].start_date == date(2024, 11, 1)
            assert periods[0].end_date == date(2025, 10, 31)
            assert periods[0].journey_count == 2
            assert periods[0].price_sum == 125.5
            assert periods[0].klimaticket_gains == -969.5

            assert periods[1].start_date == date(2023, 11, 1)
            assert periods[1].end_date == date(2024, 10, 31)
            assert periods[1].journey_count == 1
            assert periods[1].price_sum == 1200.0
            assert periods[1].klimaticket_gains == 105.0
