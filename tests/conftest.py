"""Suite-wide guard for orjson PYSEC-2026-4403, -4404, -4405 and -4406.

No orjson release fixes them, and chromadb requires orjson, so CI's pip-audit
ignores the four advisories on one condition: no supported runtime path calls
the affected ``orjson.loads``/``orjson.dumps``. This guard enforces that for
everything the suite drives. Every call, on any thread, is recorded with its
stack and passed through unchanged. Callers that swallow errors (ADR-018 D7
Chroma writes, FastAPI's 500 handler) cannot hide the call. The test that made
it fails at teardown. ``tests/test_orjson_advisories.py`` proves the guard
binds and that nothing installed can bypass it.
"""

from __future__ import annotations

import traceback
from collections.abc import Callable, Iterator
from typing import Any

import orjson
import orjson.orjson
import pytest

ORJSON_CALLS: list[str] = []


def _recording(name: str, real: Callable[..., Any]) -> Callable[..., Any]:
    def call(*args: Any, **kwargs: Any) -> Any:
        stack = "".join(traceback.format_stack()[:-1])
        ORJSON_CALLS.append(f"orjson.{name} called from:\n{stack}")
        return real(*args, **kwargs)

    return call


# Installed at import, before collection, so import-time calls are seen too.
for _name in ("loads", "dumps"):
    _wrapped = _recording(_name, getattr(orjson.orjson, _name))
    setattr(orjson, _name, _wrapped)
    setattr(orjson.orjson, _name, _wrapped)


def take_orjson_calls() -> list[str]:
    calls = list(ORJSON_CALLS)
    ORJSON_CALLS.clear()
    return calls


@pytest.fixture(autouse=True)
def _no_affected_orjson_call() -> Iterator[None]:
    before = take_orjson_calls()
    assert not before, "affected orjson call before this test:\n" + before[0]
    yield
    after = take_orjson_calls()
    assert not after, "affected orjson call by this test:\n" + after[0]


def pytest_sessionfinish(session: pytest.Session) -> None:
    late = take_orjson_calls()
    if late:
        print("\naffected orjson call after the last test:\n" + late[0])
        session.exitstatus = pytest.ExitCode.TESTS_FAILED
