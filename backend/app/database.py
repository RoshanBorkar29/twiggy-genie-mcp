from collections.abc import AsyncGenerator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


def normalize_async_database_url(raw_url: str) -> tuple[str, dict]:
    """Convert a standard Postgres/Neon URL into an asyncpg-compatible URL and connect_args."""
    parts = urlsplit(raw_url)
    scheme = parts.scheme
    if scheme in ("postgres", "postgresql"):
        scheme = "postgresql+asyncpg"

    query_params = dict(parse_qsl(parts.query, keep_blank_values=True))
    ssl_mode = query_params.pop("sslmode", "").lower()
    query_params.pop("channel_binding", None)

    connect_args: dict = {}
    if ssl_mode in ("require", "verify-ca", "verify-full") or "neon.tech" in (parts.hostname or ""):
        connect_args["ssl"] = True

    clean_query = urlencode(query_params)
    clean_url = urlunsplit((scheme, parts.netloc, parts.path, clean_query, parts.fragment))
    return clean_url, connect_args


settings = get_settings()
_db_url, _connect_args = normalize_async_database_url(settings.DATABASE_URL)

engine = create_async_engine(
    _db_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields an async database session."""
    async with AsyncSessionLocal() as session:
        yield session
