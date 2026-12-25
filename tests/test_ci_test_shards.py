"""Tests for scripts/ci_test_shards.py: the CI shards are the whole suite."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "ci_test_shards.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ci_test_shards", _SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    (tmp_path / "test_prefixed.py").write_text("def test_one():\n    pass\n")
    (tmp_path / "suffixed_test.py").write_text("def test_two():\n    pass\n")
    (tmp_path / "helper.py").write_text("def test_not_collected():\n    pass\n")
    return tmp_path


def test_every_collected_file_is_in_exactly_one_shard(project: Path) -> None:
    shards = _load()
    selected = [shards.main(["2", str(index)], root=project) for index in (0, 1)]
    assert sorted(selected) == ["suffixed_test.py", "test_prefixed.py"]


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
    (project / "tests").mkdir()
    for name in ("test_installed_remote_runtime.py", "test_alpha.py"):
        (project / "tests" / name).write_text("def test_it():\n    pass\n")
    selected = _load().main(["1", "0"], root=project).splitlines()
    assert selected == [
        "tests/test_installed_remote_runtime.py",
        "suffixed_test.py",
        "test_prefixed.py",
        "tests/test_alpha.py",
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


def test_an_empty_shard_is_refused(project: Path) -> None:
    with pytest.raises(SystemExit, match="shard 2 of 3 is empty"):
        _load().main(["3", "2"], root=project)


def test_a_collection_failure_is_refused(project: Path) -> None:
    (project / "test_broken.py").write_text("def test_(:\n")
    with pytest.raises(SystemExit, match="pytest collection failed"):
        _load().main(["2", "0"], root=project)
