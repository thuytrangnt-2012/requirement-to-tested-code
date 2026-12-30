"""Hidden acceptance test of case 04. No agent sees it; it runs on the result, after the run.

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


def answers(site, email, times):
    return [(r.status_code, r.json()) for r in (site.login(WRONG, email) for _ in range(times))]


def test_remaining_shows_only_when_two_or_one_tries_are_left():
    got = answers(Site(), EMAIL, 5)
    assert [body.get("remaining") for _, body in got] == [None, None, 2, 1, None]
    assert [code for code, _ in got[:4]] == [401] * 4 and got[4][0] in REFUSED


def test_an_unknown_email_answers_exactly_like_a_real_one():
    assert answers(Site(), "la@example.com", 7) == answers(Site(), EMAIL, 7)


def test_the_account_is_locked_after_five():
    site = Site()
    site.codes(5)
    assert site.login().status_code in REFUSED


def test_a_right_password_starts_the_count_again():
    site = Site()
    site.codes(3)
    assert site.login().status_code == 200
    assert "remaining" not in site.login(WRONG).json()
    assert site.codes(3) == [401] * 3
    assert site.login().status_code == 200
