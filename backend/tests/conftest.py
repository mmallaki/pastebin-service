"""Shared test fixtures for the pastebin test suite."""

import pytest
import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker

from app.core import settings
from app.core.database import Base, get_db
from app.main import app
import app.core.database as database_mod
import app.middleware.rate_limit as rate_limit_mod
import app.services as services_mod

TEST_DB_URL = "sqlite+aiosqlite:///./test_pastebin.db"
TEST_REDIS_DB = 15


@pytest.fixture(scope="session")
async def engine():
    eng = create_async_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest.fixture
async def db_session(engine):
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session


@pytest.fixture
async def test_redis():
    r = aioredis.Redis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        db=TEST_REDIS_DB,
        decode_responses=True,
    )
    await r.flushdb()
    yield r
    await r.flushdb()
    await r.aclose()


@pytest.fixture
async def client(db_session, test_redis):
    from httpx import AsyncClient, ASGITransport

    async def override_get_db():
        yield db_session

    original_database = database_mod.redis_client
    original_rate_limit = rate_limit_mod.redis_client
    original_services = services_mod.redis_client
    original_admin_key = settings.ADMIN_API_KEY
    database_mod.redis_client = test_redis
    rate_limit_mod.redis_client = test_redis
    services_mod.redis_client = test_redis
    settings.ADMIN_API_KEY = "test-admin-key"

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
    database_mod.redis_client = original_database
    rate_limit_mod.redis_client = original_rate_limit
    services_mod.redis_client = original_services
    settings.ADMIN_API_KEY = original_admin_key
