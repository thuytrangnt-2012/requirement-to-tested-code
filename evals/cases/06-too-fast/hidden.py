"""Hidden acceptance test of case 06. No agent sees it; it runs on the result, after the run.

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


def test_the_fourth_try_within_a_minute_is_told_to_wait():
    site = Site()
    assert site.codes(3) == [401] * 3
    response = site.login()
    assert response.status_code == 429
    assert response.json()["message"] == "Bạn thử quá nhanh, hãy đợi một lát"
    assert response.json()["retry_after"] == 60
    site.wait(seconds=30)
    assert site.login().json()["retry_after"] == 30
    site.wait(seconds=31)
    assert site.login().status_code == 200


def test_right_passwords_count_too():
    site = Site()
    assert site.codes(3, password=RIGHT) == [200] * 3
    assert site.login().status_code == 429


def test_the_window_slides():
    site = Site()
    site.login(WRONG)
    site.wait(seconds=30)
    site.login(WRONG)
    site.wait(seconds=20)
    site.login(WRONG)
    site.wait(seconds=9)
    assert site.login(WRONG).json()["retry_after"] == 1
    site.wait(seconds=2)
    assert site.login(WRONG).status_code == 401
    site.wait(seconds=1)
    response = site.login(WRONG)
    assert response.status_code == 429 and response.json()["retry_after"] == 28


def test_each_email_has_its_own_limit_also_unknown_ones():
    site = Site()
    assert site.codes(4, email="la@example.com") == [401, 401, 401, 429]
    assert site.login().status_code == 200


def test_refused_tries_do_not_lead_to_a_lock():
    site = Site()
    site.codes(3)
    assert site.codes(5) == [429] * 5
    site.wait(seconds=61)
    first, second = site.codes(2)
    assert first == 401 and second in REFUSED
    site.wait(seconds=61)
    assert site.login().status_code in REFUSED
