"""Tests for the JASPER Command Center dashboard."""

from app import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_index_returns_200():
    response = client.get("/")
    assert response.status_code == 200
    assert "JASPER" in response.text
    assert "COMMAND CENTER" in response.text


def test_index_contains_owner_and_lessons():
    response = client.get("/")
    assert "Youssef Nagy" in response.text
    assert "Lessons Database" in response.text


def test_api_status_returns_200_json():
    response = client.get("/api/status")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert data["owner"] == "Youssef Nagy"
    assert data["lessons_count"] >= 1
    assert data["files_count"] >= 1
    assert "timestamp" in data
