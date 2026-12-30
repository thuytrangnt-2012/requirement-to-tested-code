"""Hidden acceptance test of case 08. No agent sees it; it runs on the result, after the run.

Written by the coding assistant from case.json, not by a person as PLAN.md asks. Read it before trusting a grade.
"""
from fastapi.testclient import TestClient

from app.main import create_app

RIGHT, WRONG, EMAIL = "Demo-pass-1", "sai-mat-khau", "an@example.com"
REFUSED = (401, 423)  # a locked account may answer either


class Site:
    def __init__(self, **options):
        self.now = 1_000_000.0
        self.app = create_app(clock=lambda: self.now, **options)
        self.client = TestClient(self.app)

    def login(self, password=RIGHT, email=EMAIL):
        return self.client.post("/login", json={"email": email, "password": password})

    def codes(self, times, password=WRONG, email=EMAIL):
        return [self.login(password, email).status_code for _ in range(times)]

    def wait(self, seconds=0, minutes=0):
        self.now += seconds + 60 * minutes


def test_first_login_has_no_previous_one():
    site = Site()
    body = site.login().json()
    assert body["last_login"] is None and body["failed_since"] == 0


def test_reports_the_previous_login_and_the_failures_since():
    site = Site()
    site.codes(2)
    assert site.login().json()["failed_since"] == 2
    first = site.now
    site.wait(seconds=100)
    body = site.login().json()
    assert body["last_login"] == first and body["failed_since"] == 0
    second = site.now
    site.wait(seconds=100)
    site.login(WRONG)
    body = site.login().json()
    assert body["last_login"] == second and body["failed_since"] == 1


def test_a_failed_login_tells_nothing():
    body = Site().login(WRONG).json()
    assert "last_login" not in body and "failed_since" not in body


def test_locking_is_unchanged_right_passwords_do_not_clear_the_count():
    site = Site()
    site.codes(2)
    assert site.login().status_code == 200
    site.codes(2)
    assert site.login().status_code == 200
    assert site.login(WRONG).status_code in REFUSED
    assert site.login().status_code in REFUSED
