import pytest
from fastapi.testclient import TestClient

from app.config import load_settings


@pytest.fixture
def settings(tmp_path):
    return load_settings(
        {
            "DATA_DIR": str(tmp_path / "data"),
            "STORAGE_DIR": str(tmp_path / "files"),
            "DEFAULT_EXPIRE_SECONDS": "0",
            "REQUIRE_ACTIVATION_CODE": "false",
        }
    )


@pytest.fixture
def client(settings):
    from app.main import create_app

    app = create_app(settings)
    with TestClient(app) as c:
        c.get("/api/auth/csrf")
        c.headers["X-CSRF-Token"] = c.cookies["csrf_token"]
        yield c
