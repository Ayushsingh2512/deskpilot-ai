import asyncio
from collections.abc import Callable


def pytest_asyncio_loop_factories() -> dict[str, Callable[[], asyncio.AbstractEventLoop]]:
    # Psycopg's async connection requires a selector on Windows.
    return {"selector": asyncio.SelectorEventLoop}
