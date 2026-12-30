import io
import re
from datetime import date, timedelta
from typing import TYPE_CHECKING, Tuple, Dict, Union

if TYPE_CHECKING:
    from conftest import AuthActions
    from flask import Flask
    from flask.testing import FlaskClient

import pytest
from flask_security import hash_password


class TestJourneys:
    @staticmethod
    def row_html_pattern(origin: str, destination: str, price: str) -> str:
        return (
            rf"<td>{origin}</td>(\s*)<td>{destination}</td>(\s*)<td>{price}</td>(\s*)"
            r'<td>(.*?)</td>(\s*)<td>(\s*)<form(.*?)action="/delete_journey/(?P<id>\d+)"'
        )

    @staticmethod
    def row_csv_pattern(origin: str, destination: str, price: str) -> str:
        return f"{origin},{destination},{price}"

    journeys = [
        ("Wien", "Innsbruck", "99"),
        ("Bozen", "Wels", "77"),
        ("St. Pölten", "Melk", "10"),
        ("Linz", "Berlin", "42"),
    ]

    @pytest.mark.parametrize("origin,destination,price", journeys)
    def test_add_journey(
        self,
        auth: "AuthActions",
        client: "FlaskClient",
        origin: str,
        destination: str,
        price: str,
    ) -> None:
        auth.login()
        response = client.get("/journeys")
        assert not re.search(
            self.row_html_pattern(origin, destination, price),
            response.text,
            flags=re.MULTILINE | re.DOTALL,
        )

        response = client.post(
            "/journeys",
            data=dict(
                origin=origin,
                destination=destination,
                price=price,
                date="",
                submit="Add+Journey",
            ),
            follow_redirects=True,
        )

        assert response.status_code == 200
        assert re.search(
            self.row_html_pattern(origin, destination, price),
            response.text,
            flags=re.MULTILINE | re.DOTALL,
        )

    def test_export_journeys(self, auth: "AuthActions", client: "FlaskClient") -> bytes:
        auth.login()
        response = client.get("/export_journeys")

        for journey in self.journeys:
            assert re.search(
                self.row_csv_pattern(journey[0], journey[1], journey[2]), response.text
            )
        return response.data

    @pytest.mark.parametrize("origin,destination,price", journeys)
    def test_delete_journey(
        self,
        auth: "AuthActions",
        client: "FlaskClient",
        origin: str,
        destination: str,
        price: str,
    ) -> None:
        auth.login()
        response = client.get("/journeys")
        assert response.status_code == 200
        match = re.search(
            self.row_html_pattern(origin, destination, price),
            response.text,
            flags=re.MULTILINE | re.DOTALL,
        )
        assert match
        journey_id = match.group("id")

        response = client.post(
            f"/delete_journey/{journey_id}",
            follow_redirects=True,
        )
        assert response.status_code == 200
        assert not re.search(
            self.row_html_pattern(origin, destination, price),
            response.text,
            flags=re.MULTILINE | re.DOTALL,
        )

    def test_delete_all_journeys(
        self, auth: "AuthActions", client: "FlaskClient"
    ) -> None:
        auth.login()
        for journey in self.journeys:
            self.test_add_journey(auth, client, journey[0], journey[1], journey[2])

        response = client.post(
            "/journeys",
            data=dict(delete="Delete"),
            follow_redirects=True,
        )

        for journey in self.journeys:
            assert not re.search(
                self.row_html_pattern(journey[0], journey[1], journey[2]),
                response.text,
                flags=re.MULTILINE | re.DOTALL,
            )

    def test_import_journeys(self, auth: "AuthActions", client: "FlaskClient") -> None:
        auth.login()
        for journey in self.journeys:
            self.test_add_journey(auth, client, journey[0], journey[1], journey[2])
        csv_data = self.test_export_journeys(auth, client)

        response = client.post(
            "/journeys",
            data=dict(delete="Delete"),
            follow_redirects=True,
        )
        assert response.status_code == 200

        data: Dict[str, Union[str, Tuple[io.BytesIO, str]]] = dict(upload="Import")
        data["file"] = (io.BytesIO(csv_data), "exported_journeys.csv")
        response = client.post(
            "/journeys",
            data=data,
            follow_redirects=True,
            content_type="multipart/form-data",
        )

        for journey in self.journeys:
            assert re.search(
                self.row_html_pattern(journey[0], journey[1], journey[2]),
                response.text,
                flags=re.MULTILINE | re.DOTALL,
            )


class TestKlimaticketRenewal:
    def test_statistics_reset_after_annual_renewal(
        self, app: "Flask", auth: "AuthActions", client: "FlaskClient"
    ) -> None:
        today = date.today()
        # Choose a start date 2 years ago (with a 1-day margin before today so
        # today is always in the third validity year, even on Feb 29).
        anchor_in_past = today - timedelta(days=30)
        start_date = date(
            today.year - 2,
            anchor_in_past.month,
            min(anchor_in_past.day, 28),
        )
        old_period_trip = date(
            today.year - 2,
            anchor_in_past.month,
            min(anchor_in_past.day, 28),
        ) + timedelta(days=5)
        prev_period_trip = date(
            today.year - 1,
            anchor_in_past.month,
            min(anchor_in_past.day, 28),
        ) + timedelta(days=5)
        current_period_trip = today

        email = "renewal@example1.com"
        password = "password"
        with app.app_context():
            from app.db import db
            from app.models import Journey

            datastore = app.extensions["security"].datastore
            user = datastore.find_user(email=email)
            if not user:
                user = datastore.create_user(
                    email=email, password=hash_password(password), roles=[]
                )
                db.session.commit()
            user.klimaticket_start_date = start_date
            user.klimaticket_price = 1095.0
            Journey.query.filter_by(user_id=user.id).delete()
            db.session.add_all(
                [
                    Journey(
                        user_id=user.id,
                        origin="Wien",
                        destination="Salzburg",
                        price=600.0,
                        date=old_period_trip,
                    ),
                    Journey(
                        user_id=user.id,
                        origin="Wien",
                        destination="Graz",
                        price=700.0,
                        date=prev_period_trip,
                    ),
                    Journey(
                        user_id=user.id,
                        origin="Wien",
                        destination="Linz",
                        price=100.0,
                        date=current_period_trip,
                    ),
                ]
            )
            db.session.commit()

        auth.login(email=email, password=password)
        try:
            response = client.get("/journeys")
            assert response.status_code == 200
            html = response.text

            # Current Travel Statistics should only reflect the current period (1 journey, 100 €, -995 €)
            assert "Validity period:" in html
            assert re.search(
                r"Journeys:\s*<mark[^>]*>\s*1\s*</mark>", html, flags=re.DOTALL
            )
            assert re.search(
                r"Sum ticket prices:\s*<mark[^>]*>\s*100\s*</mark>",
                html,
                flags=re.DOTALL,
            )
            assert re.search(
                r"Klimaticket gains:\s*<mark[^>]*>\s*-995\s*</mark>",
                html,
                flags=re.DOTALL,
            )

            # Archive tab should exist and contain per-period stats for both past periods
            assert 'id="archive-tab"' in html
            assert "Statistics by Validity Period" in html
            assert "-395" in html  # 700 - 1095
            assert "-495" in html  # 600 - 1095
        finally:
            auth.logout()

    def test_statistics_without_start_date(
        self, app: "Flask", auth: "AuthActions", client: "FlaskClient"
    ) -> None:
        today = date.today()
        email = "nostart@example1.com"
        password = "password"
        with app.app_context():
            from app.db import db
            from app.models import Journey

            datastore = app.extensions["security"].datastore
            user = datastore.find_user(email=email)
            if not user:
                user = datastore.create_user(
                    email=email, password=hash_password(password), roles=[]
                )
                db.session.commit()
            user.klimaticket_start_date = None
            user.klimaticket_price = 1095.0
            Journey.query.filter_by(user_id=user.id).delete()
            db.session.add_all(
                [
                    Journey(
                        user_id=user.id,
                        origin="Wien",
                        destination="Salzburg",
                        price=500.0,
                        date=date(today.year - 2, 5, 1),
                    ),
                    Journey(
                        user_id=user.id,
                        origin="Wien",
                        destination="Linz",
                        price=100.0,
                        date=today,
                    ),
                ]
            )
            db.session.commit()

        auth.login(email=email, password=password)
        try:
            response = client.get("/journeys")
            assert response.status_code == 200
            html = response.text
            assert "Validity period:" not in html
            assert 'id="archive-tab"' not in html
            assert re.search(
                r"Journeys:\s*<mark[^>]*>\s*2\s*</mark>", html, flags=re.DOTALL
            )
            assert re.search(
                r"Sum ticket prices:\s*<mark[^>]*>\s*600\s*</mark>",
                html,
                flags=re.DOTALL,
            )
        finally:
            auth.logout()

    def test_statistics_future_start_date(
        self, app: "Flask", auth: "AuthActions", client: "FlaskClient"
    ) -> None:
        today = date.today()
        future_start = today + timedelta(days=30)
        email = "future@example1.com"
        password = "password"
        with app.app_context():
            from app.db import db
            from app.models import Journey

            datastore = app.extensions["security"].datastore
            user = datastore.find_user(email=email)
            if not user:
                user = datastore.create_user(
                    email=email, password=hash_password(password), roles=[]
                )
                db.session.commit()
            user.klimaticket_start_date = future_start
            user.klimaticket_price = 1095.0
            Journey.query.filter_by(user_id=user.id).delete()
            db.session.add(
                Journey(
                    user_id=user.id,
                    origin="Wien",
                    destination="Linz",
                    price=100.0,
                    date=today,
                )
            )
            db.session.commit()

        auth.login(email=email, password=password)
        try:
            response = client.get("/journeys")
            assert response.status_code == 200
            html = response.text
            assert 'id="archive-tab"' in html
            assert re.search(
                r"Journeys:\s*<mark[^>]*>\s*0\s*</mark>", html, flags=re.DOTALL
            )
            assert re.search(
                r"Sum ticket prices:\s*<mark[^>]*>\s*0\s*</mark>", html, flags=re.DOTALL
            )
        finally:
            auth.logout()
