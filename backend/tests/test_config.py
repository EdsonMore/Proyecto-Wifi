from pathlib import Path

from app.config import Settings


def test_default_database_url_is_relative_to_project_root(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    settings = Settings(_env_file=None)

    expected = Path(__file__).resolve().parents[2] / "wifi_continuity.db"
    assert settings.database_url == f"sqlite:///{expected.as_posix()}"
