"""Hidden acceptance test of case 05. No agent sees it; it runs on the result, after the run.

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


def token(site):
    return site.login().json()["token"]


def bearer(value):
    return {"Authorization": f"Bearer {value}"}


def me(site, value):
    return site.client.get("/me", headers=bearer(value))


def test_each_login_gives_its_own_long_token():
    site = Site()
    first, second = token(site), token(site)
    assert first != second and min(len(first), len(second)) >= 32
    assert "token" not in site.login(WRONG).json()


def test_me_needs_a_good_token():
    site = Site()
    response = me(site, token(site))
    assert response.status_code == 200 and response.json()["email"] == EMAIL
    assert me(site, "x" * 40).status_code == 401
    assert site.client.get("/me").status_code == 401
    assert site.client.post("/logout").status_code == 401


def test_logout_ends_only_that_token():
    site = Site()
    first, second = token(site), token(site)
    assert site.client.post("/logout", headers=bearer(first)).status_code == 200
    assert me(site, first).status_code == 401
    assert site.client.post("/logout", headers=bearer(first)).status_code == 401
    assert me(site, second).status_code == 200


def test_a_token_ends_30_minutes_after_it_was_given_even_if_used():
    site = Site()
    value = token(site)
    site.wait(minutes=29)
    assert me(site, value).status_code == 200
    site.wait(minutes=2)
    assert me(site, value).status_code == 401
    assert site.client.post("/logout", headers=bearer(value)).status_code == 401


def test_the_web_page_may_call_both_paths():
    site = Site()
    for path, method in (("/me", "GET"), ("/logout", "POST")):
        response = site.client.options(path, headers={"Origin": "http://127.0.0.1:5500",
                                                      "Access-Control-Request-Method": method,
                                                      "Access-Control-Request-Headers": "authorization"})
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5500"
