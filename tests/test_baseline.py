"""The two intentional bugs in the sample repo must still exist, or later steps would prove the wrong thing."""
import pytest
from fastapi.testclient import TestClient

EMAIL, GOOD, WRONG = "an@example.com", "Demo-pass-1", "sai-mat-khau"


@pytest.fixture
def api(sample_api):
    clock = [1000.0]
    client = TestClient(sample_api.create_app(clock=lambda: clock[0]))

    def login(password):
        return client.post("/login", json={"email": EMAIL, "password": password})

    def advance(minutes):
        clock[0] += minutes * 60

    return login, advance


def test_lock_after_five_failures_works(api):
    login, _ = api
    assert [login(WRONG).status_code for _ in range(5)] == [401, 401, 401, 401, 423]
    assert login(GOOD).status_code == 423


def test_bug_account_never_unlocks_after_15_minutes(api):
    login, advance = api
    for _ in range(5):
        login(WRONG)
    advance(16)
    assert login(GOOD).status_code == 423


def test_bug_success_does_not_reset_failure_count(api):
    login, _ = api
    for _ in range(4):
        login(WRONG)
    assert login(GOOD).status_code == 200
    assert login(WRONG).status_code == 423
