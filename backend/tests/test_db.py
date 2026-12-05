from sqlalchemy import create_engine, inspect, text

from app.db import ensure_schema


def test_ensure_schema_adds_new_site_columns(tmp_path):
    database = tmp_path / "legacy.db"
    engine = create_engine(f"sqlite:///{database}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE sites (id VARCHAR(36) PRIMARY KEY, name VARCHAR(120), location VARCHAR(200), created_at DATETIME, last_seen_at DATETIME)"))

    ensure_schema(engine)

    columns = {column["name"] for column in inspect(engine).get_columns("sites")}
    assert {"internet_reachable", "latency_ms"}.issubset(columns)
