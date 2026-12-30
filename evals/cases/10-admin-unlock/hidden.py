"""Hidden acceptance test of case 10. No agent sees it; it runs on the result, after the run.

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


KEY = "khoa-quan-tri-123"


def unlock(site, key=KEY, email=EMAIL):
    headers = {} if key is None else {"X-Admin-Key": key}
    return site.client.post("/admin/unlock", json={"email": email}, headers=headers)


def locked():
    site = Site(admin_key=KEY)
    site.codes(5)
    return site


def test_the_right_key_unlocks_and_clears_the_count():
    site = locked()
    assert unlock(site).status_code == 200
    assert site.codes(4) == [401] * 4
    assert site.login().status_code == 200


def test_a_missing_or_wrong_key_changes_nothing():
    site = locked()
    assert unlock(site, key=None).status_code == 403
    assert unlock(site, key="sai").status_code == 403
    assert unlock(site, key=KEY + "x").status_code == 403
    assert site.login().status_code in REFUSED


def test_without_a_configured_key_the_path_is_closed():
    for options, key in (({}, "abc"), ({"admin_key": None}, ""), ({"admin_key": ""}, ""), ({}, None)):
        assert unlock(Site(**options), key=key).status_code == 403, (options, key)


def test_an_unlocked_account_and_an_unknown_email():
    site = Site(admin_key=KEY)
    assert unlock(site).status_code == 200
    assert unlock(site, email="la@example.com").status_code == 404
    assert unlock(site, key="sai", email="la@example.com").status_code == 403
