"""Tests for authentication service and API endpoints."""
import os
import sys
import pytest
from fastapi.testclient import TestClient

# Ensure the backend directory is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main import app
from app.services.auth_service import (
    signup, login, decode_token, get_user_from_token,
    _hash_password, _verify_password, DB_PATH
)

client = TestClient(app)


# ── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def clean_auth_db():
    """Remove the auth DB before each test for isolation."""
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    yield
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)


@pytest.fixture
def registered_user():
    """Create a registered user and return (email, password, name, token, user_dict)."""
    email = "test@example.com"
    password = "securepassword123"
    name = "Test User"
    result = signup(email=email, password=password, name=name)
    assert result is not None
    return email, password, name, result["access_token"], result["user"]


# ── Password Hashing Tests ─────────────────────────────────────────────────

class TestPasswordHashing:
    def test_hash_returns_string(self):
        hashed = _hash_password("mypassword")
        assert isinstance(hashed, str)
        assert len(hashed) > 0

    def test_verify_correct_password(self):
        hashed = _hash_password("mypassword")
        assert _verify_password("mypassword", hashed) is True

    def test_verify_wrong_password(self):
        hashed = _hash_password("mypassword")
        assert _verify_password("wrongpassword", hashed) is False


# ── Signup Tests ────────────────────────────────────────────────────────────

class TestSignup:
    def test_signup_returns_token_and_user(self):
        result = signup("new@example.com", "pass123", "New User")
        assert result is not None
        assert "access_token" in result
        assert "user" in result
        assert result["user"]["email"] == "new@example.com"
        assert result["user"]["name"] == "New User"
        assert result["user"]["tier"] == "free"

    def test_signup_duplicate_email_returns_none(self):
        signup("dup@example.com", "pass123", "User One")
        result = signup("dup@example.com", "pass456", "User Two")
        assert result is None

    def test_signup_email_is_lowercased(self):
        result = signup("UPPER@EXAMPLE.COM", "pass123", "Upper User")
        assert result is not None
        assert result["user"]["email"] == "upper@example.com"


# ── Login Tests ─────────────────────────────────────────────────────────────

class TestLogin:
    def test_login_valid_credentials(self, registered_user):
        email, password, name, _, _ = registered_user
        result = login(email, password)
        assert result is not None
        assert "access_token" in result
        assert result["user"]["email"] == email

    def test_login_wrong_password(self, registered_user):
        email, _, _, _, _ = registered_user
        result = login(email, "wrongpassword")
        assert result is None

    def test_login_nonexistent_email(self):
        result = login("nobody@example.com", "anypassword")
        assert result is None


# ── Token Tests ─────────────────────────────────────────────────────────────

class TestToken:
    def test_decode_valid_token(self, registered_user):
        _, _, _, token, _ = registered_user
        payload = decode_token(token)
        assert payload is not None
        assert "sub" in payload
        assert "exp" in payload

    def test_decode_invalid_token(self):
        payload = decode_token("this.is.notavalidtoken")
        assert payload is None

    def test_get_user_from_valid_token(self, registered_user):
        _, _, _, token, user_dict = registered_user
        user = get_user_from_token(token)
        assert user is not None
        assert user.email == user_dict["email"]
        assert user.id == user_dict["id"]

    def test_get_user_from_invalid_token(self):
        user = get_user_from_token("invalid.token.value")
        assert user is None


# ── API Endpoint Tests ──────────────────────────────────────────────────────

class TestAuthAPI:
    def test_signup_endpoint(self):
        res = client.post("/api/auth/signup", json={
            "email": "api@test.com",
            "password": "testpass123",
            "name": "API Test"
        })
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data
        assert data["user"]["email"] == "api@test.com"

    def test_signup_duplicate_endpoint(self):
        payload = {"email": "dup@test.com", "password": "pass", "name": "Dup"}
        client.post("/api/auth/signup", json=payload)
        res = client.post("/api/auth/signup", json=payload)
        assert res.status_code == 409

    def test_login_endpoint(self, registered_user):
        email, password, _, _, _ = registered_user
        res = client.post("/api/auth/login", json={"email": email, "password": password})
        assert res.status_code == 200
        data = res.json()
        assert "access_token" in data

    def test_login_wrong_password_endpoint(self, registered_user):
        email, _, _, _, _ = registered_user
        res = client.post("/api/auth/login", json={"email": email, "password": "wrong"})
        assert res.status_code == 401

    def test_me_endpoint(self, registered_user):
        _, _, _, token, user_dict = registered_user
        res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200
        data = res.json()
        assert data["email"] == user_dict["email"]
        assert data["id"] == user_dict["id"]

    def test_me_no_token(self):
        res = client.get("/api/auth/me")
        assert res.status_code == 401

    def test_me_invalid_token(self):
        res = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.token"})
        assert res.status_code == 401

    def test_logout_endpoint(self, registered_user):
        _, _, _, token, _ = registered_user
        res = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200
        assert res.json()["success"] is True
