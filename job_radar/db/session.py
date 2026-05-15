from collections.abc import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from job_radar.config import get_settings

_engine = None
_session_factory = None


def get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            get_engine(), expire_on_commit=False, class_=AsyncSession
        )
    return _session_factory


def reset_session_factory() -> None:
    """Dispose the engine and clear cached singletons.

    Must be called before each Celery task run because run_async() creates a
    new event loop, and asyncpg connections are bound to the loop they were
    created on. Reusing them across loops causes 'Future attached to a different
    loop' errors.
    """
    global _engine, _session_factory
    if _engine is not None:
        # Dispose synchronously — engine.sync_engine is the underlying sync handle
        _engine.sync_engine.dispose()
    _engine = None
    _session_factory = None


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory()
    async with factory() as session:
        yield session
