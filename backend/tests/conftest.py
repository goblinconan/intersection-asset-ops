"""数据库测试公共夹具：全部测试在事务内执行并回滚，不污染开发库。"""

import os

# 必须在导入应用前设置，避免加载 local 环境配置
os.environ.setdefault("APP_ENV", "test")
# 测试默认关闭鉴权，鉴权用例通过覆盖依赖与开关单独验证
os.environ.setdefault("AUTH_ENABLED", "false")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import engine
from app.main import app


@pytest.fixture(scope="session")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def db_available() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:  # 边界：数据库未启动时跳过 DB 测试而不是整套失败
        return False


@pytest.fixture
def db_session(db_available: bool) -> Session:
    if not db_available:
        pytest.skip("PostgreSQL 不可用，先执行 make dev-up")

    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()
