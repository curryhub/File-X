import pytest

from app.config import load_settings


@pytest.fixture
def settings(tmp_path):
    return load_settings(
        {
            "DATA_DIR": str(tmp_path / "data"),
            "STORAGE_DIR": str(tmp_path / "files"),
            "DEFAULT_EXPIRE_SECONDS": "0",
        }
    )
