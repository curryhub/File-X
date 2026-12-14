import pytest

from app.config import load_settings


def test_defaults(tmp_path):
    env = {"DATA_DIR": str(tmp_path / "data"), "STORAGE_DIR": str(tmp_path / "files")}
    s = load_settings(env)
    assert s.host == "127.0.0.1"
    assert s.port == 8000
    assert s.default_expire_seconds == 0
    assert s.cleanup_interval_seconds == 300
    assert s.max_upload_size == 1073741824
    assert s.session_expire_seconds == 604800
    assert s.data_dir == tmp_path / "data"
    assert s.storage_dir == tmp_path / "files"


def test_directories_created(tmp_path):
    data_dir = tmp_path / "d"
    storage_dir = tmp_path / "s"
    load_settings({"DATA_DIR": str(data_dir), "STORAGE_DIR": str(storage_dir)})
    assert data_dir.is_dir()
    assert storage_dir.is_dir()


def test_storage_dir_defaults_under_data_dir(tmp_path):
    data_dir = tmp_path / "d"
    s = load_settings({"DATA_DIR": str(data_dir)})
    assert s.storage_dir == data_dir / "files"
    assert s.storage_dir.is_dir()


@pytest.mark.parametrize(
    "key,value",
    [
        ("PORT", "abc"),
        ("PORT", "70000"),
        ("DEFAULT_EXPIRE_SECONDS", "-1"),
        ("CLEANUP_INTERVAL_SECONDS", "0"),
        ("MAX_UPLOAD_SIZE", "0"),
        ("SESSION_EXPIRE_SECONDS", "0"),
    ],
)
def test_invalid_values_raise(tmp_path, key, value):
    env = {"DATA_DIR": str(tmp_path / "d"), key: value}
    with pytest.raises(ValueError):
        load_settings(env)
