"""Kết nối database. Đọc chuỗi kết nối từ biến môi trường DATABASE_URL."""
import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+psycopg://shop:shop@localhost:5432/shop"
)

if DATABASE_URL.startswith("sqlite"):
    # Chỉ dùng khi chạy test: SQLite trong bộ nhớ, không cần cài Postgres
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_session():
    with SessionLocal() as session:
        yield session


def lock_db(conn) -> None:
    """Nhiều pod khởi động cùng lúc: chỉ cho một pod tạo bảng tại một thời điểm."""
    if conn.dialect.name == "postgresql":
        conn.execute(text("SELECT pg_advisory_xact_lock(20261215)"))
