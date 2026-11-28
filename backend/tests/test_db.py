import pytest
from app import create_app


def test_testing_config_database_isolation():
    """Verify that TestingConfig uses a distinct database from DevelopmentConfig."""
    dev_app = create_app("development")
    test_app = create_app("testing")

    dev_db = dev_app.config["SQLALCHEMY_DATABASE_URI"]
    test_db = test_app.config["SQLALCHEMY_DATABASE_URI"]

    assert dev_db, "Development database URI must be configured"
    assert test_db, "Testing database URI must be configured"
    assert dev_db != test_db, "Testing database must never match development database"
    assert "tallyo_test" in test_db, "Testing database URI should target tallyo_test"
    assert "tallyo_dev" in dev_db, "Development database URI should target tallyo_dev"


def test_testing_config_flags():
    """Verify testing configuration flags are appropriately hardened."""
    test_app = create_app("testing")

    assert test_app.config["TESTING"] is True
    assert test_app.config["DEBUG"] is False
    assert test_app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] is False
