"""Hidden acceptance test of case 02. No agent sees it; it runs on the result, after the run.

Written by the coding assistant from case.json, not by a person as PLAN.md asks. Read it before trusting a grade.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app

RIGHT = "Demo-pass-1"


def site():
    return TestClient(create_app(clock=lambda: 1_000_000.0))


def login(client, email, password=RIGHT):
    return client.post("/login", json={"email": email, "password": password})


@pytest.mark.parametrize("typed", ["an@example.com", "AN@Example.COM", "  an@example.com  "])
def test_any_spelling_of_the_email_logs_in_and_returns_the_clean_one(typed):
    response = login(site(), typed)
    assert response.status_code == 200
    assert response.json()["email"] == "an@example.com"
    assert response.json()["message"] == "Đăng nhập thành công"


@pytest.mark.parametrize("password", ["demo-pass-1", " Demo-pass-1", "Demo-pass-1 "])
def test_the_password_is_still_exact(password):
    response = login(site(), "an@example.com", password)
    assert response.status_code == 401
    assert "email" not in response.json()


def test_another_email_is_still_refused():
    assert login(site(), "anh@example.com").status_code == 401


def test_wrong_passwords_under_any_spelling_count_together():
    client = site()
    spellings = ["an@example.com", "AN@example.com", " an@example.com ", "An@Example.com", "an@EXAMPLE.com"]
    codes = [login(client, email, "sai").status_code for email in spellings]
    assert codes[:4] == [401] * 4 and codes[4] in (401, 423)
    assert login(client, "an@example.com").status_code in (401, 423)
