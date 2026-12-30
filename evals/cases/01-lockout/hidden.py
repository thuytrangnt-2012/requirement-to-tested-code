"""Hidden acceptance test of case 01. No agent sees it; it runs on the result, after the run.

Written by the coding assistant from case.json, not by a person as PLAN.md asks. Read it before trusting a grade.
"""
from fastapi.testclient import TestClient

from app.main import create_app

RIGHT, WRONG = "Demo-pass-1", "sai-mat-khau"


class Site:
    def __init__(self):
        self.now = 1_000_000.0
        self.client = TestClient(create_app(clock=lambda: self.now))

    def login(self, password, email="an@example.com"):
        return self.client.post("/login", json={"email": email, "password": password}).status_code

    def wrong(self, times):
        return [self.login(WRONG) for _ in range(times)]

    def wait(self, minutes):
        self.now += 60 * minutes


# A locked account may answer 423 or the same 401 as a wrong password (docs/security.md): the notes do not say which.
def test_the_fifth_wrong_password_locks_the_account():
    site = Site()
    assert site.wrong(4) == [401, 401, 401, 401]
    assert site.login(WRONG) in (401, 423)
    assert site.login(RIGHT) in (401, 423)


def test_still_locked_after_14_minutes_and_open_after_16():
    site = Site()
    site.wrong(5)
    site.wait(14)
    assert site.login(RIGHT) in (401, 423)
    site.wait(2)
    assert site.login(RIGHT) == 200


def test_a_right_password_sets_the_count_back_to_zero():
    site = Site()
    site.wrong(4)
    assert site.login(RIGHT) == 200
    assert site.wrong(4) == [401, 401, 401, 401]
    assert site.login(RIGHT) == 200


def test_after_unlocking_the_count_starts_again():
    site = Site()
    site.wrong(5)
    site.wait(16)
    assert site.wrong(4) == [401, 401, 401, 401]
    assert site.login(RIGHT) == 200


def test_an_unknown_email_is_never_locked():
    site = Site()
    assert [site.login(WRONG, "la@example.com") for _ in range(7)] == [401] * 7
