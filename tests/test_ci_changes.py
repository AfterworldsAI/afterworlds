"""Tests for scripts/ci_changes.py: only unread documentation skips the CI suite."""

from __future__ import annotations

import importlib.util
import re
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT_PATH = _ROOT / "scripts" / "ci_changes.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("ci_changes", _SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ci_changes = _load()


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, files: dict[str, str | None]) -> str:
    for name, text in files.items():
        path = repo / name
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "change")
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "ci@example.invalid")
    _git(tmp_path, "config", "user.name", "CI")
    _commit(
        tmp_path,
        {
            "README.md": "# Project\n",
            "docs/decisions/adr-001-thing.md": "# ADR 1\n",
            "docs/architecture/plan.md": "# Plan\n",
            "docs/architecture/known.md": "# Read by a test\n",
            "docs/architecture/inventory/part.md": "# Read as a folder\n",
            "docs/prompts/planner.md": "Prompt\n",
            "src/app.py": 'PROMPT = "docs/prompts/planner.md"\n',
            "src/inventory.py": 'FOLDER = "docs/architecture/inventory"\n',
            "tests/test_known.py": 'NAME = "known.md"\n',
        },
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _decide(repo: Path, files: dict[str, str | None]) -> tuple[bool, str]:
    base = _git(repo, "rev-parse", "HEAD")
    head = _commit(repo, files)
    result: tuple[bool, str] = ci_changes.decide(base, head)
    return result


def test_unread_decision_and_architecture_notes_skip_the_suite(repo: Path) -> None:
    docs_only, reason = _decide(
        repo,
        {
            "docs/decisions/adr-001-thing.md": "# ADR 1, accepted\n",
            "docs/architecture/plan.md": "# Plan, revised\n",
            "docs/decisions/adr-002-new.md": "# ADR 2\n",
        },
    )
    assert docs_only, reason


def test_a_root_markdown_file_skips_the_suite(repo: Path) -> None:
    assert _decide(repo, {"README.md": "# Project, renamed\n"})[0]


def test_a_deleted_note_skips_the_suite(repo: Path) -> None:
    assert _decide(repo, {"docs/architecture/plan.md": None})[0]


@pytest.mark.parametrize(
    ("files", "why"),
    [
        ({"src/app.py": "PROMPT = 1\n"}, "not a Markdown file"),
        ({"docs/prompts/planner.md": "New prompt\n"}, "outside the documentation"),
        ({"docs/architecture/known.md": "# Changed\n"}, "read by the code"),
        ({"docs/architecture/inventory/part.md": "# Changed\n"}, "read by the code"),
        ({"notes/todo.md": "x\n"}, "outside the documentation"),
        ({"docs/architecture/data.json": "{}\n"}, "not a Markdown file"),
        (
            {"docs/decisions/adr-001-thing.md": "# x\n", "src/app.py": "X = 1\n"},
            "not a Markdown file",
        ),
    ],
)
def test_anything_else_runs_the_full_suite(
    repo: Path, files: dict[str, str | None], why: str
) -> None:
    docs_only, reason = _decide(repo, files)
    assert not docs_only
    assert why in reason


def test_a_note_moved_out_of_the_docs_folders_runs_the_full_suite(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "mv", "docs/architecture/plan.md", "src/plan.md")
    _git(repo, "commit", "-q", "-m", "move")
    docs_only, reason = ci_changes.decide(base, "HEAD")
    assert not docs_only and "src/plan.md" in reason


def test_no_change_and_an_unknown_commit_run_the_full_suite(repo: Path) -> None:
    assert ci_changes.decide("HEAD", "HEAD") == (False, "no changed files found")
    docs_only, reason = ci_changes.decide("0" * 40, "HEAD")
    assert not docs_only and reason.startswith("could not read the change")


def test_main_prints_the_output_line(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _git(repo, "rev-parse", "HEAD")
    head = _commit(repo, {"docs/architecture/plan.md": "# Plan 2\n"})
    assert ci_changes.main(["ci_changes.py", base, head]) == 0
    out = capsys.readouterr()
    assert out.out == "docs_only=true\n"
    assert out.err.startswith("Docs-only: ")
    assert ci_changes.main(["ci_changes.py"]) == 2


def test_the_workflow_gates_every_heavy_job_on_the_docs_only_answer() -> None:
    workflow = (_ROOT / ".github" / "workflows" / "ci.yml").read_text()
    jobs = re.split(r"\n  (?=[a-z0-9_-]+:\n)", workflow.split("\njobs:\n", 1)[1])
    by_name = {job.split(":", 1)[0].strip(): job for job in jobs}
    assert "python3 scripts/ci_changes.py HEAD^1 HEAD" in by_name["changes"]
    for name in ("tests", "frontend", "e2e"):
        assert "needs.changes.outputs.docs_only != 'true'" in by_name[name], name
    gate = by_name["ci"]
    assert "if: always()" in gate
    steps = gate.split("\n      - ")[1:]
    first, rest = steps[0], steps[1:]
    assert "needs.changes.result" in first
    unguarded = [s.splitlines()[0] for s in rest if "if: env.FULL == 'true'" not in s]
    assert unguarded == []
