"""Tests for scripts/ci_test_shards.py: the CI shards are the whole suite."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT_PATH = _ROOT / "scripts" / "ci_test_shards.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ci_test_shards", _SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _track(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    _track(
        tmp_path,
        {
            "tests/test_prefixed.py": "def test_one():\n    pass\n",
            "tests/suffixed_test.py": "def test_two():\n    pass\n",
            "tests/helper.py": "def test_not_collected():\n    pass\n",
            "tests/data/test_notes.txt": "not a module\n",
            # Outside testpaths: pytest never collects it.
            "scripts/test_elsewhere.py": "def test_three():\n    pass\n",
        },
    )
    return tmp_path


def test_every_collected_file_is_in_exactly_one_shard(project: Path) -> None:
    shards = _load()
    selected = [shards.main(["2", str(index)], root=project) for index in (0, 1)]
    assert sorted(selected) == ["tests/suffixed_test.py", "tests/test_prefixed.py"]


def test_an_untracked_file_is_not_listed(project: Path) -> None:
    (project / "tests" / "test_untracked.py").write_text("def test_x():\n    pass\n")
    assert _load().collected_files(project) == [
        "tests/suffixed_test.py",
        "tests/test_prefixed.py",
    ]


def test_the_listing_equals_pytests_collection_on_a_fixture(project: Path) -> None:
    """Positive control: same files, same order as pytest's own collection."""
    _track(
        project,
        {
            "tests/api/test_b.py": "def test_b():\n    pass\n",
            "tests/api-x/test_a.py": "def test_a():\n    pass\n",
            "tests/test_zz.py": "def test_z():\n    pass\n",
            "pyproject.toml": '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n',
        },
    )
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "--no-cov"]
        + ["-p", "no:cacheprovider"],
        cwd=project,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    nodes = [line for line in out.splitlines() if "::" in line]
    pytest_files = list(dict.fromkeys(n.split("::", 1)[0] for n in nodes))
    assert _load().collected_files(project) == pytest_files


def test_testpaths_match_the_pytest_configuration() -> None:
    config = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    testpaths = config["tool"]["pytest"]["ini_options"]["testpaths"]
    assert tuple(testpaths) == _load().TESTPATHS


def test_twelve_shards_hold_every_file_once_first_files_leading() -> None:
    shards = _load()
    light = [f"tests/test_light_{index}.py" for index in range(40)]
    first = list(shards.FIRST)
    # The serial order collects the heavyweight files last, as on CI.
    files = light[:20] + [n for n in shards.WEIGHTS if n not in first] + light[20:]
    files += first
    groups = shards.shards(files, 12)
    placed = [name for group in groups for name in group]
    assert len(groups) == 12 and all(groups)
    assert len(placed) == len(set(placed)) and sorted(placed) == sorted(files)
    for group in groups:
        leading = [name for name in group if name in first]
        assert group[: len(leading)] == leading
        rest = group[len(leading) :]
        assert rest == [name for name in files if name in rest]
    assert all(name in shards.WEIGHTS for name in first)


def test_a_first_file_leads_its_shard_from_collection(project: Path) -> None:
    _track(
        project,
        {
            name: "def test_it():\n    pass\n"
            for name in (
                "tests/test_installed_remote_runtime.py",
                "tests/test_alpha.py",
            )
        },
    )
    selected = _load().main(["1", "0"], root=project).splitlines()
    assert selected == [
        "tests/test_installed_remote_runtime.py",
        "tests/suffixed_test.py",
        "tests/test_alpha.py",
        "tests/test_prefixed.py",
    ]


def test_weights_sum_each_files_recorded_seconds(tmp_path: Path) -> None:
    for shard, durations in enumerate(
        [{"tests/a.py::x": 1.5, "tests/a.py::y[p]": 2.0}, {"tests/b.py::z": 9.0}]
    ):
        (tmp_path / f"o{shard}.json").write_text(json.dumps({"durations": durations}))
    paths = [str(tmp_path / "o0.json"), str(tmp_path / "o1.json")]
    assert _load().main(["--weights", *paths]).splitlines() == [
        '    "tests/b.py": 9,',
        '    "tests/a.py": 4,',
    ]


def test_a_shard_pays_the_shared_store_once() -> None:
    shards = _load()
    seed = shards.STORE_SECONDS
    users = [f"tests/test_user_{i}.py" for i in range(3)]
    plain = "tests/test_plain.py"
    weights = {plain: seed + 250, **{name: seed + 100 for name in users}}
    shards.WEIGHTS.update(weights)
    try:
        files = [plain, *users]
        # Once its shard has built the store a user costs 100, so the three
        # finish together (seed + 300) beside the plain file (seed + 250).
        assert sorted(shards.shards(files, 2, set(users))) == [[plain], users]
        # Counted as building one each, a user is sent to the plain file.
        alone = shards.shards(files, 2)
        assert any(plain in group and len(group) > 1 for group in alone)
    finally:
        for name in weights:
            del shards.WEIGHTS[name]


def test_store_users_are_the_files_naming_g1_store(project: Path) -> None:
    _track(project, {"tests/test_user.py": "from x import g1_store\n"})
    files = _load().collected_files(project)
    assert _load().store_users(project, files) == {"tests/test_user.py"}


def test_refreshed_weights_credit_later_users_the_build(tmp_path: Path) -> None:
    shards = _load()
    durations = {
        "tests/u1.py::a": 400.0,  # built the store
        "tests/plain.py::b": 3.0,
        "tests/u2.py::c": 20.0,  # reused it
        "tests/u2.py::d": 5.0,
    }
    path = tmp_path / "o.json"
    path.write_text(json.dumps({"durations": durations}))
    found = shards.weights([str(path)], {"tests/u1.py", "tests/u2.py"})
    assert found == {
        "tests/u1.py": 400.0,
        "tests/u2.py": 25.0 + shards.STORE_SECONDS,
        "tests/plain.py": 3.0,
    }


def test_the_real_suite_assigns_every_file_once_with_the_store_shared() -> None:
    shards = _load()
    files = shards.collected_files(_ROOT)
    users = shards.store_users(_ROOT, files)
    assert len(users) >= 37
    groups = shards.shards(files, 12, users)
    placed = [name for group in groups for name in group]
    assert sorted(placed) == sorted(files) and all(groups)


def test_an_empty_shard_is_refused(project: Path) -> None:
    with pytest.raises(SystemExit, match="shard 2 of 3 is empty"):
        _load().main(["3", "2"], root=project)


def test_a_failed_listing_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # No repository at all (tmp_path itself may sit inside one).
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "missing.git"))
    with pytest.raises(SystemExit, match="git ls-files failed"):
        _load().main(["2", "0"], root=tmp_path)


def _shard_job() -> str:
    workflow = (_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    return workflow.split("\n  tests:\n", 1)[1].split("\n  ci:\n", 1)[0]


def test_each_shard_collects_once_and_lists_the_nodes_its_run_collected() -> None:
    """Shards run one pytest session; the gate keeps the only full collection."""
    shard = _shard_job()
    workflow = (_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "--collect-only" not in shard
    assert workflow.count("pytest --collect-only") == 1
    assert re.search(
        r"\['collected'\].*\n\s+\"\$SRD_EVIDENCE_OUT\" > "
        r"nodes-shard-\$\{\{ matrix.shard \}\}.txt",
        shard,
    )
    assert "test -s nodes-shard-${{ matrix.shard }}.txt" in shard


def test_the_node_list_command_writes_one_collected_node_per_line(
    tmp_path: Path,
) -> None:
    """The workflow's one-liner, run on a recorded outcomes file."""
    line = next(
        row.strip() for row in _shard_job().splitlines() if "['collected']" in row
    )
    code = re.search(r'python -c "(.*)" \\$', line)
    assert code is not None
    nodes = ["tests/a.py::test_x", "tests/a.py::test_y[p q]"]
    out = tmp_path / "outcomes.json"
    out.write_text(json.dumps({"collected": nodes}))
    done = subprocess.run(
        [sys.executable, "-c", code.group(1), str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout.splitlines() == nodes
    out.write_text(json.dumps({"collected": []}))
    empty = subprocess.run(
        [sys.executable, "-c", code.group(1), str(out)], capture_output=True, text=True
    )
    # Empty output: the next step's `test -s` refuses it.
    assert empty.returncode == 0 and empty.stdout == ""
