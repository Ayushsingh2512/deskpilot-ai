from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def database(url: str) -> AsyncEngine:
    return create_async_engine(
        url,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        hide_parameters=True,
        connect_args={"connect_timeout": 10, "options": "-c statement_timeout=8000"},
    )
