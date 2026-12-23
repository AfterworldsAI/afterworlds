"""Suite-wide guard for orjson PYSEC-2026-4403, -4404, -4405 and -4406.

No orjson release fixes them, and chromadb requires orjson, so CI's pip-audit
ignores the four advisories on one condition: no supported runtime path calls
the affected ``orjson.loads``/``orjson.dumps``. This guard enforces that for
everything the suite drives. Every call, on any thread, is recorded with its
stack and passed through unchanged. Callers that swallow errors (ADR-018 D7
Chroma writes, FastAPI's 500 handler) cannot hide the call. The test that made
it fails at teardown. ``tests/test_orjson_advisories.py`` proves the guard
binds and that nothing installed can bypass it.

The same guard covers Pillow GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940 (no fixed
release): ImageMath's integer divide and modulo. Every ImageMath binary
operation reaches ``PIL._imagingmath.binop`` through the module attribute, so
calls with the affected ``div_I``/``mod_I`` operations are recorded here.
``tests/test_pillow_imagemath_advisory.py`` holds its evidence.
"""

from __future__ import annotations

import traceback
from collections.abc import Callable, Iterator
from typing import Any

import orjson
import orjson.orjson
import pytest
from PIL import _imagingmath

ORJSON_CALLS: list[str] = []
IMAGEMATH_CALLS: list[str] = []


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


_real_binop = _imagingmath.binop
_AFFECTED_IMAGEMATH_OPS = {"div_I": _imagingmath.div_I, "mod_I": _imagingmath.mod_I}


def _recording_binop(op: object, *args: Any) -> Any:
    for name, affected in _AFFECTED_IMAGEMATH_OPS.items():
        if op is affected:
            stack = "".join(traceback.format_stack()[:-1])
            IMAGEMATH_CALLS.append(f"ImageMath {name} called from:\n{stack}")
    return _real_binop(op, *args)


_imagingmath.binop = _recording_binop


def take_orjson_calls() -> list[str]:
    calls = list(ORJSON_CALLS)
    ORJSON_CALLS.clear()
    return calls


def take_imagemath_calls() -> list[str]:
    calls = list(IMAGEMATH_CALLS)
    IMAGEMATH_CALLS.clear()
    return calls


@pytest.fixture(autouse=True)
def _no_affected_orjson_call() -> Iterator[None]:
    before = take_orjson_calls()
    assert not before, "affected orjson call before this test:\n" + before[0]
    yield
    after = take_orjson_calls()
    assert not after, "affected orjson call by this test:\n" + after[0]


@pytest.fixture(autouse=True)
def _no_affected_imagemath_call() -> Iterator[None]:
    before = take_imagemath_calls()
    assert not before, "affected ImageMath call before this test:\n" + before[0]
    yield
    after = take_imagemath_calls()
    assert not after, "affected ImageMath call by this test:\n" + after[0]


def pytest_sessionfinish(session: pytest.Session) -> None:
    for kind, late in (
        ("orjson", take_orjson_calls()),
        ("ImageMath", take_imagemath_calls()),
    ):
        if late:
            print(f"\naffected {kind} call after the last test:\n" + late[0])
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
