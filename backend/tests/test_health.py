import pytest
from app import create_app


@pytest.fixture
def client():
    """Test client fixture configured for testing."""
    app = create_app("testing")
    with app.test_client() as client:
        yield client


def test_health_check(client):
    """Verify that GET /api/health returns 200 and expected JSON payload."""
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.is_json
    data = response.get_json()
    assert data["status"] == "ok"
    assert data["service"] == "tallyo-backend"
