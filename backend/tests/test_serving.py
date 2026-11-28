import pytest
from app import create_app


@pytest.fixture
def client():
    """Test client fixture."""
    app = create_app("testing")
    with app.test_client() as client:
        yield client


def test_health_endpoint_returns_json(client):
    """Verify health endpoint continues to return 200 JSON."""
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.is_json
    data = response.get_json()
    assert data["status"] == "ok"
    assert data["service"] == "tallyo-backend"


def test_unknown_api_route_returns_json_404(client):
    """Verify unknown /api routes return JSON error, never frontend HTML."""
    response = client.get("/api/nonexistent-endpoint")
    assert response.status_code == 404
    assert response.is_json
    data = response.get_json()
    assert data["error"] == "Not Found"
    assert "nonexistent-endpoint" in data["message"]


def test_frontend_spa_serving_and_fallback(client):
    """Verify frontend index.html is served for root and non-API SPA routes."""
    # Root route
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert "text/html" in root_res.content_type
    assert b"Tallyo" in root_res.data

    # Client-side router path
    spa_res = client.get("/catalogue/items")
    assert spa_res.status_code == 200
    assert "text/html" in spa_res.content_type
    assert b"Tallyo" in spa_res.data
