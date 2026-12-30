"""Hidden acceptance test of case 07. No agent sees it; it runs on the result, after the run.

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


NEW = "Mat-khau-2"


def change(site, old=RIGHT, new=NEW, email=EMAIL):
    return site.client.post("/change-password", json={"email": email, "old_password": old, "new_password": new})


def test_the_new_password_replaces_the_old_one():
    site = Site()
    response = change(site)
    assert response.status_code == 200 and response.json()["message"] == "Đổi mật khẩu thành công"
    assert site.login(RIGHT).status_code == 401
    assert site.login(NEW).status_code == 200


def test_a_weak_or_unchanged_password_is_refused():
    for weak in ("Ab1", "abcdefgh", "12345678", RIGHT):
        site = Site()
        assert change(site, new=weak).status_code == 400, weak
        assert site.login().status_code == 200


def test_a_wrong_old_password_and_an_unknown_email_look_the_same():
    wrong, unknown = change(Site(), old=WRONG), change(Site(), email="la@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"message": "Email hoặc mật khẩu không đúng"}


def test_wrong_old_passwords_lock_the_account():
    site = Site()
    for _ in range(5):
        change(site, old=WRONG)
    assert site.login().status_code in REFUSED


def test_failed_logins_and_failed_changes_count_together():
    site = Site()
    site.codes(4)
    change(site, old=WRONG)
    assert site.login().status_code in REFUSED


def test_a_locked_account_cannot_change_its_password():
    site = Site()
    site.codes(5)
    assert change(site).status_code in REFUSED
