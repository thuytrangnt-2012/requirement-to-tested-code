"""Hidden acceptance test of case 03. No agent sees it; it runs on the result, after the run.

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


def lock(site):
    site.codes(5)
    assert site.login().status_code in REFUSED


def open_after(site, minutes):
    """Still locked a minute before, open a minute after."""
    site.wait(minutes=minutes - 1)
    assert site.login().status_code in REFUSED
    site.wait(minutes=2)


def test_the_first_lock_lasts_15_minutes():
    site = Site()
    lock(site)
    open_after(site, 15)
    assert site.login().status_code == 200


def test_the_second_lock_lasts_30_minutes():
    site = Site()
    lock(site)
    open_after(site, 15)
    lock(site)
    open_after(site, 30)
    assert site.login().status_code == 200


def test_the_third_and_later_locks_last_60_minutes():
    site = Site()
    for minutes in (15, 30, 60, 60):
        lock(site)
        open_after(site, minutes)
    assert site.login().status_code == 200


def test_a_right_password_starts_over_at_15_minutes():
    site = Site()
    lock(site)
    open_after(site, 15)
    assert site.login().status_code == 200
    lock(site)
    open_after(site, 15)
    assert site.login().status_code == 200


def test_attempts_while_locked_neither_extend_nor_count():
    site = Site()
    lock(site)
    site.wait(minutes=5)
    site.codes(10)
    site.wait(minutes=11)
    assert site.codes(4) == [401] * 4
    assert site.login().status_code == 200


def test_an_unknown_email_is_never_locked():
    assert Site().codes(12, email="la@example.com") == [401] * 12
