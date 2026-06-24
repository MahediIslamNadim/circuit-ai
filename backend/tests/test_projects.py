"""Tests for project CRUD endpoints and service."""
import pytest
import os
import sys
import tempfile
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path):
    """Create a test client with a temporary projects DB."""
    db_path = str(tmp_path / "projects.db")

    # Patch the DB_PATH before any service calls
    import app.services.project_service as ps
    original_path = ps.DB_PATH
    ps.DB_PATH = db_path
    try:
        yield TestClient(app)
    finally:
        ps.DB_PATH = original_path


class TestSaveProject:
    """Tests for POST /api/projects."""

    def test_save_project_returns_id(self, client):
        """Saving a project should return the project with an id."""
        res = client.post("/api/projects", json={
            "title": "LED Circuit",
            "prompt": "Simple LED circuit",
            "circuit_json": '{"title":"LED"}',
            "skidl_code": "from skidl import *",
            "firmware_code": "// firmware",
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["project"]["id"] is not None
        assert data["project"]["title"] == "LED Circuit"

    def test_save_project_default_title(self, client):
        """Saving without title should default to 'Untitled'."""
        res = client.post("/api/projects", json={
            "prompt": "test prompt",
        })
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["project"]["title"] == "Untitled"

    def test_save_project_has_timestamps(self, client):
        """Saved project should have created_at and updated_at."""
        res = client.post("/api/projects", json={
            "title": "Test",
            "prompt": "test",
        })
        assert res.status_code == 200
        project = res.json()["project"]
        assert project["created_at"] is not None
        assert project["updated_at"] is not None

    def test_save_project_stores_all_fields(self, client):
        """Saved project should store all provided fields."""
        res = client.post("/api/projects", json={
            "title": "Full Project",
            "prompt": "My prompt",
            "circuit_json": '{"components":[]}',
            "skidl_code": "print('hi')",
            "firmware_code": "void setup() {}",
        })
        assert res.status_code == 200
        project = res.json()["project"]
        assert project["title"] == "Full Project"
        assert project["prompt"] == "My prompt"
        assert project["circuit_json"] == '{"components":[]}'
        assert project["skidl_code"] == "print('hi')"
        assert project["firmware_code"] == "void setup() {}"


class TestListProjects:
    """Tests for GET /api/projects."""

    def test_list_empty(self, client):
        """Listing when no projects exist returns empty list."""
        res = client.get("/api/projects")
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["projects"] == []

    def test_list_returns_saved(self, client):
        """Should list saved projects newest first."""
        r1 = client.post("/api/projects", json={"title": "First", "prompt": "p1"})
        assert r1.status_code == 200
        r2 = client.post("/api/projects", json={"title": "Second", "prompt": "p2"})
        assert r2.status_code == 200

        res = client.get("/api/projects")
        assert res.status_code == 200
        projects = res.json()["projects"]
        assert len(projects) == 2
        # Newest first
        assert projects[0]["title"] == "Second"
        assert projects[1]["title"] == "First"


class TestGetSingleProject:
    """Tests for GET /api/projects/{project_id}."""

    def test_get_existing(self, client):
        """Should return a single project by id (anonymous gets limited fields with title)."""
        saved = client.post("/api/projects", json={"title": "Find Me", "prompt": "test"})
        pid = saved.json()["project"]["id"]

        res = client.get(f"/api/projects/{pid}")
        assert res.status_code == 200
        project = res.json()["project"]
        assert project["title"] == "Find Me"
        # Anonymous response has limited fields (no prompt, no full data)
        assert "id" in project
        assert "prompt" not in project  # Sensitive field hidden from anonymous

    def test_get_existing_authenticated(self, client):
        """Authenticated user should get full project data."""
        # Sign up and login to get a token
        signup_res = client.post("/api/auth/signup", json={"email": "testauth@example.com", "password": "pass123", "name": "Auth User"})
        if signup_res.status_code == 200:
            token = signup_res.json()["access_token"]
        else:
            # Already registered, login
            login_res = client.post("/api/auth/login", json={"email": "testauth@example.com", "password": "pass123"})
            token = login_res.json()["access_token"]

        saved = client.post("/api/projects", json={"title": "Auth Project", "prompt": "secret"},
            headers={"Authorization": f"Bearer {token}"})
        pid = saved.json()["project"]["id"]

        res = client.get(f"/api/projects/{pid}", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200
        project = res.json()["project"]
        assert project["title"] == "Auth Project"
        assert project["prompt"] == "secret"

    def test_get_nonexistent(self, client):
        """Should return 404 for non-existent project."""
        res = client.get("/api/projects/99999")
        assert res.status_code == 404


class TestDeleteProject:
    """Tests for DELETE /api/projects/{project_id}."""

    def test_delete_existing(self, client):
        """Should delete and return success for authenticated user."""
        # Sign up and login to get a token
        signup_res = client.post("/api/auth/signup", json={"email": "testdel@example.com", "password": "pass123", "name": "Del User"})
        if signup_res.status_code == 200:
            token = signup_res.json()["access_token"]
        else:
            login_res = client.post("/api/auth/login", json={"email": "testdel@example.com", "password": "pass123"})
            token = login_res.json()["access_token"]

        saved = client.post("/api/projects", json={"title": "To Delete", "prompt": "gone"},
            headers={"Authorization": f"Bearer {token}"})
        pid = saved.json()["project"]["id"]

        res = client.delete(f"/api/projects/{pid}", headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["deleted"] is True

    def test_delete_anonymous_forbidden(self, client):
        """Anonymous user should not be able to delete projects."""
        saved = client.post("/api/projects", json={"title": "Protected", "prompt": "keep"})
        pid = saved.json()["project"]["id"]

        res = client.delete(f"/api/projects/{pid}")
        assert res.status_code == 401

    def test_delete_removes_from_list(self, client):
        """Deleted project should not appear in list."""
        # Sign up and login
        signup_res = client.post("/api/auth/signup", json={"email": "testlist@example.com", "password": "pass123", "name": "List User"})
        if signup_res.status_code == 200:
            token = signup_res.json()["access_token"]
        else:
            login_res = client.post("/api/auth/login", json={"email": "testlist@example.com", "password": "pass123"})
            token = login_res.json()["access_token"]

        saved = client.post("/api/projects", json={"title": "Gone", "prompt": "bye"},
            headers={"Authorization": f"Bearer {token}"})
        pid = saved.json()["project"]["id"]

        client.delete(f"/api/projects/{pid}", headers={"Authorization": f"Bearer {token}"})

        res = client.get("/api/projects", headers={"Authorization": f"Bearer {token}"})
        assert res.json()["projects"] == []

    def test_delete_nonexistent(self, client):
        """Should return 404 for non-existent project."""
        res = client.delete("/api/projects/99999")
        assert res.status_code == 404


class TestServiceDirectly:
    """Tests for the project_service module functions."""

    def test_save_and_get(self, tmp_path):
        """Direct service: save then get should return same data."""
        import app.services.project_service as ps
        original = ps.DB_PATH
        ps.DB_PATH = str(tmp_path / "direct.db")
        try:
            saved = ps.save_project({"title": "Direct", "prompt": "svc", "circuit_json": "{}", "skidl_code": "", "firmware_code": ""})
            assert saved["id"] is not None
            fetched = ps.get_project(saved["id"])
            assert fetched["title"] == "Direct"
        finally:
            ps.DB_PATH = original

    def test_delete_returns_bool(self, tmp_path):
        """Direct service: delete should return True then False."""
        import app.services.project_service as ps
        original = ps.DB_PATH
        ps.DB_PATH = str(tmp_path / "del.db")
        try:
            saved = ps.save_project({"title": "Del", "prompt": "x"})
            assert ps.delete_project(saved["id"]) is True
            assert ps.delete_project(saved["id"]) is False
        finally:
            ps.DB_PATH = original

    def test_get_none_for_missing(self, tmp_path):
        """Direct service: get_project returns None for missing id."""
        import app.services.project_service as ps
        original = ps.DB_PATH
        ps.DB_PATH = str(tmp_path / "none.db")
        try:
            assert ps.get_project(999999) is None
        finally:
            ps.DB_PATH = original

    def test_list_limits_results(self, tmp_path):
        """Direct service: list_projects respects limit."""
        import app.services.project_service as ps
        original = ps.DB_PATH
        ps.DB_PATH = str(tmp_path / "limit.db")
        try:
            for i in range(5):
                ps.save_project({"title": f"P{i}", "prompt": "x"})

            assert len(ps.list_projects(limit=3)) == 3
            assert len(ps.list_projects(limit=10)) == 5
        finally:
            ps.DB_PATH = original
