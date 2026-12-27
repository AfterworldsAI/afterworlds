"""One immutable published-release seed per pytest session.

Building the published-release store takes about six minutes on CI (job
160475334839: 377-382 s per module), and every module under
``tests/ingestion/mechanical`` that needed it built its own identical copy.
``g1_seed`` (this directory's conftest) now builds it once per session, so
once per CI shard. Each test still copies it into its own ``tmp_path`` before
opening it, so no test sees another's writes.

The seed is made read-only. Its SHA-256 is checked when each module first uses
it and again at session end, so a consumer that opened the seed itself rather
than a copy fails loudly instead of leaking state into later modules. Nothing
persists across sessions and nothing is shared between processes.

``g1_seed`` must stay defined in the conftest only: pytest caches a fixture
per place it is defined, so a module importing it would build its own.
"""

from __future__ import annotations

import hashlib
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

#: Builds a store in the given directory from the source candidate.
Build = Callable[[Path, Any], Path]


@dataclass(frozen=True)
class Seed:
    """A built store file and the digest it must keep."""

    path: Path
    digest: str


def _digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def freeze(path: Path) -> Seed:
    """Seal a freshly built SQLite store as the session's seed."""
    # A copy takes only the main file: a journal or WAL beside it would mean
    # the copies miss committed state.
    for suffix in ("-wal", "-journal", "-shm"):
        sidecar = path.with_name(path.name + suffix)
        assert not sidecar.exists(), f"{sidecar} left beside the seed"
    path.chmod(stat.S_IREAD)
    return Seed(path, _digest(path))


def checked(seed: Seed) -> Path:
    """The seed's path, once its bytes are proved unchanged."""
    assert _digest(seed.path) == seed.digest, f"{seed.path} was modified"
    return seed.path


def session_seed(
    tmp_path_factory: pytest.TempPathFactory, candidate: Any, build: Build
) -> Seed:
    """Build the store once, for ``g1_seed``."""
    return freeze(build(tmp_path_factory.mktemp("g1-seed"), candidate))


def module_store(
    request: pytest.FixtureRequest,
    tmp_path_factory: pytest.TempPathFactory,
    build: Build,
) -> Path:
    """A module's store: the session seed where ``g1_seed`` is defined, else
    (a module importing ``g1_store`` from outside this directory) one built
    for the module, as every module did before."""
    try:
        seed: Seed = request.getfixturevalue("g1_seed")
    except pytest.FixtureLookupError as missing:
        if missing.argname != "g1_seed":
            raise
        candidate = request.getfixturevalue("source_candidate")
        return build(tmp_path_factory.mktemp("bounded-d20"), candidate)
    return checked(seed)
