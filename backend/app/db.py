from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


url = get_settings().database_url
connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


def ensure_schema(database_engine=engine) -> None:
    Base.metadata.create_all(bind=database_engine)
    if database_engine.dialect.name != "sqlite":
        return
    columns = {column["name"] for column in inspect(database_engine).get_columns("sites")}
    with database_engine.begin() as connection:
        if "internet_reachable" not in columns:
            connection.execute(text("ALTER TABLE sites ADD COLUMN internet_reachable BOOLEAN"))
        if "latency_ms" not in columns:
            connection.execute(text("ALTER TABLE sites ADD COLUMN latency_ms FLOAT"))
        if "is_silent" not in columns:
            connection.execute(text("ALTER TABLE sites ADD COLUMN is_silent BOOLEAN DEFAULT 0"))
        if "download_mbps" not in columns:
            connection.execute(text("ALTER TABLE sites ADD COLUMN download_mbps FLOAT"))
        device_columns = {column["name"] for column in inspect(database_engine).get_columns("devices")}
        if "device_type" not in device_columns:
            connection.execute(text("ALTER TABLE devices ADD COLUMN device_type VARCHAR(30) DEFAULT 'unknown'"))
        if "randomized_mac" not in device_columns:
            connection.execute(text("ALTER TABLE devices ADD COLUMN randomized_mac BOOLEAN DEFAULT 0"))


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
