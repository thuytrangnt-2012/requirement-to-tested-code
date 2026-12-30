"""Hidden acceptance test of case 09. No agent sees it; it runs on the result, after the run.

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


def from_address(site, ip):
    async def asgi(scope, receive, send):
        await site.app({**scope, "client": (ip, 50000)}, receive, send)

    return TestClient(asgi)


def post(client, password=RIGHT, email=EMAIL, **headers):
    return client.post("/login", json={"email": email, "password": password}, headers=headers)


def fail(client, times):
    for n in range(times):
        post(client, WRONG, f"la{n}@example.com")


def test_ten_failures_block_the_address_even_with_the_right_password():
    site = Site()
    client = from_address(site, "10.0.0.1")
    fail(client, 10)
    response = post(client)
    assert response.status_code == 429
    assert response.json()["message"] == "Quá nhiều lần thử từ địa chỉ này"


def test_other_addresses_are_not_blocked_and_the_header_does_not_help():
    site = Site()
    client = from_address(site, "10.0.0.1")
    fail(client, 10)
    assert post(from_address(site, "10.0.0.2")).status_code == 200
    assert post(client, **{"X-Forwarded-For": "10.9.9.9"}).status_code == 429


def test_nine_failures_do_not_block_and_a_right_password_does_not_clear_them():
    site = Site()
    client = from_address(site, "10.0.0.1")
    fail(client, 9)
    assert post(client).status_code == 200
    fail(client, 1)
    assert post(client).status_code == 429


def test_the_block_runs_from_the_tenth_failure():
    site = Site()
    client = from_address(site, "10.0.0.1")
    fail(client, 9)
    site.wait(minutes=9)
    fail(client, 1)
    site.wait(minutes=9)
    assert post(client).status_code == 429
    site.wait(minutes=2)
    assert post(client).status_code == 200


def test_blocked_tries_do_not_extend_the_block():
    site = Site()
    client = from_address(site, "10.0.0.1")
    fail(client, 10)
    site.wait(minutes=5)
    fail(client, 3)
    site.wait(minutes=6)
    assert post(client).status_code == 200


def test_failures_more_than_10_minutes_apart_do_not_add_up():
    site = Site()
    client = from_address(site, "10.0.0.1")
    fail(client, 5)
    site.wait(minutes=11)
    fail(client, 5)
    assert post(client).status_code == 200
