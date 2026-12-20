import os

# Test dùng SQLite trong bộ nhớ, không cần Postgres. Phải đặt trước khi import app.
os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:  # "with" để chạy lifespan: tạo bảng và dữ liệu mẫu
        yield c
