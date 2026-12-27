"""The published-release seed is built once per session and never leaks.

``shared_seed`` (``g1_seed`` / ``g1_store``) runs here in small throwaway
pytest projects, using a cheap SQLite builder in place of the six-minute real
one. The checks cover: distinct modules share one build and one seed, each
test's copy is private, a direct write to the seed is refused, tampering is
caught, and a module outside the seed's directory still builds its own. The
real wiring is checked by collecting real consumer modules and asking pytest
which definition of each fixture they resolve.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

STORES = """
import sqlite3
from pathlib import Path

import pytest

from tests.ingestion.mechanical.shared_seed import module_store

LOG = Path(__file__).with_name("log.jsonl")


def build(directory, candidate):
    path = directory / "store.db"
    db = sqlite3.connect(path)
    with db:
        db.execute("create table t (v text)")
        db.execute("insert into t values ('seed')")
    db.close()
    note("build", candidate)
    return path


def note(*row):
    with LOG.open("a") as f:
        f.write(__import__("json").dumps([str(v) for v in row]) + "\\n")


def private_copy(store, tmp_path):
    import shutil
    copy = tmp_path / "store.db"
    shutil.copyfile(store, copy)
    return sqlite3.connect(copy)


@pytest.fixture(scope="module")
def g1_store(request, tmp_path_factory):
    return module_store(request, tmp_path_factory, build)
"""

CONFTEST = """
import pytest

from probe.stores import build
from tests.ingestion.mechanical.shared_seed import checked, session_seed


@pytest.fixture(scope="session")
def source_candidate():
    return "session-candidate"


@pytest.fixture(scope="session")
def g1_seed(tmp_path_factory, source_candidate):
    seed = session_seed(tmp_path_factory, source_candidate, build)
    yield seed
    checked(seed)
"""

MODULE_A = """
from probe.stores import g1_store, note, private_copy

__all__ = ["g1_store"]


def test_a_writes_only_its_copy(g1_store, tmp_path):
    note("seed", g1_store)
    db = private_copy(g1_store, tmp_path)
    with db:
        db.execute("update t set v = 'written by a'")
    assert db.execute("select v from t").fetchone() == ("written by a",)
"""

MODULE_B = """
import sqlite3

import pytest

from probe.stores import g1_store, note, private_copy

__all__ = ["g1_store"]


def test_b_sees_the_seed_untouched(g1_store, tmp_path):
    note("seed", g1_store)
    db = private_copy(g1_store, tmp_path)
    assert db.execute("select v from t").fetchone() == ("seed",)


def test_b_cannot_write_the_seed_itself(g1_store):
    db = sqlite3.connect(g1_store)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        with db:
            db.execute("update t set v = 'leaked'")
    db.close()
"""

OUTSIDE = """
import pytest

from probe.stores import g1_store, note

__all__ = ["g1_store"]


@pytest.fixture(scope="session")
def source_candidate():
    return "outside-candidate"


def test_outside_builds_its_own(g1_store):
    note("outside", g1_store)
"""

TAMPER = """
import os
import stat

from probe.stores import g1_store

__all__ = ["g1_store"]


def test_tampers(g1_store):
    os.chmod(g1_store, stat.S_IREAD | stat.S_IWRITE)
    with open(g1_store, "ab") as f:
        f.write(b"leak")
"""


def _project(tmp_path: Path, modules: dict[str, str]) -> Path:
    files = {
        "pyproject.toml": "[tool.pytest.ini_options]\n",
        "probe/__init__.py": "",
        "probe/stores.py": STORES,
        "probe/shared/__init__.py": "",
        "probe/shared/conftest.py": CONFTEST,
        "probe/outside/__init__.py": "",
        **modules,
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    return tmp_path


def _pytest(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(project), str(ROOT)])}
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--no-cov", "-p", "no:cacheprovider"]
        + ["--basetemp", str(project / "tmp"), *args],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
    )


def _log(project: Path) -> list[list[str]]:
    lines = (project / "probe" / "log.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines]


def test_distinct_modules_share_one_build_and_writes_stay_private(
    tmp_path: Path,
) -> None:
    project = _project(
        tmp_path,
        {
            "probe/shared/test_a.py": MODULE_A,
            "probe/shared/test_b.py": MODULE_B,
            "probe/outside/test_outside.py": OUTSIDE,
        },
    )
    done = _pytest(project, "probe")
    assert done.returncode == 0, done.stdout + done.stderr
    log = _log(project)
    builds = [row[1] for row in log if row[0] == "build"]
    # One build for the two modules under the seed's conftest, one for the
    # module outside it (the evidence-tooling path), none more.
    assert sorted(builds) == ["outside-candidate", "session-candidate"]
    seeds = {row[1] for row in log if row[0] == "seed"}
    assert len(seeds) == 1 and "g1-seed" in next(iter(seeds))
    (outside,) = [row[1] for row in log if row[0] == "outside"]
    assert outside not in seeds and "bounded-d20" in outside


def test_a_tampered_seed_fails_the_next_module_and_the_session(
    tmp_path: Path,
) -> None:
    project = _project(
        tmp_path,
        {
            "probe/shared/test_a_tamper.py": TAMPER,
            "probe/shared/test_b.py": MODULE_B,
        },
    )
    done = _pytest(project, "probe/shared")
    assert done.returncode != 0
    assert "was modified" in done.stdout
    assert "1 passed" in done.stdout  # only the tampering test itself
    assert "test_b_sees_the_seed_untouched" in done.stdout


PLUGIN = """
import json
import os


def pytest_collection_finish(session):
    manager = session._fixturemanager  # private: which definition resolves
    rows = []
    for item in session.items:
        seed = manager.getfixturedefs("g1_seed", item)
        store = manager.getfixturedefs("g1_store", item)
        rows.append({
            "module": item.nodeid.split("::")[0],
            "seed": [(d.baseid, d.scope, id(d)) for d in seed or ()],
            "store": [(d.baseid, d.scope, id(d)) for d in store or ()],
        })
    with open(os.environ["SEED_WIRING_OUT"], "w") as f:
        json.dump(rows, f)
"""

#: Consumers through each path: ``client`` (bounded-d20), ``stack``
#: (sequence_stack), ``rpg_spine`` (lazy, getfixturevalue) and a direct lazy
#: request.
CONSUMERS = (
    "tests/ingestion/mechanical/test_rage_on_published_release.py",
    "tests/ingestion/mechanical/test_route_choice_sequence.py",
    "tests/ingestion/mechanical/test_creature_rest_on_published_release.py",
    "tests/ingestion/mechanical/test_m1_owner_play.py",
)


def test_real_consumers_resolve_one_session_seed(tmp_path: Path) -> None:
    (tmp_path / "seed_wiring.py").write_text(PLUGIN, encoding="utf-8")
    out = tmp_path / "wiring.json"
    env = {
        **os.environ,
        "PYTHONPATH": str(tmp_path),
        "SEED_WIRING_OUT": str(out),
    }
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "--no-cov"]
        + ["-p", "no:cacheprovider", "-p", "seed_wiring", *CONSUMERS],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    rows = json.loads(out.read_text())
    assert {row["module"] for row in rows} == set(CONSUMERS)
    seeds = {tuple(d) for row in rows for d in row["seed"]}
    # One definition, in the conftest, session-scoped: one cache for all.
    assert len(seeds) == 1
    ((baseid, scope, _),) = seeds
    assert (baseid, scope) == ("tests/ingestion/mechanical", "session")
    for row in rows:
        assert len(row["seed"]) == 1 and row["store"], row["module"]
        assert {d[1] for d in row["store"]} == {"module"}


def test_no_module_imports_the_session_seed() -> None:
    """An imported copy would be a second definition with its own cache."""
    found = subprocess.run(
        ["git", "grep", "-l", "-F", "g1_seed", "--", "tests", "review-15d-m1"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    ).stdout.split()
    importers = []
    for name in found:
        tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and any(
                alias.name == "g1_seed" for alias in node.names
            ):
                importers.append(name)
    assert importers == []
