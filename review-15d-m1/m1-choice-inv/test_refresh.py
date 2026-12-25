"""Self-test of the m1-choice-inv refresh's new logic: the C27 recording step,
the retired IDs, the controls swap and the local candidate stamp (synthetic;
no inventory read).
venv/Scripts/python.exe -m pytest -q --no-cov -p no:cacheprovider <this>"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_spec = importlib.util.spec_from_file_location(
    "m1_choice_inv_tool", Path(__file__).with_name("refresh.py")
)
assert _spec and _spec.loader
tool: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def _base() -> dict[str, Any]:
    header = {"v": "old", "exclusions": ["keep", "was"], "retired": []}
    return {
        "header": header,
        "rows": [
            {
                "id": "moved",
                "digest": "d0",
                "note": "C26 claim",
                "proof": {"v": "old", "digest": "d0", "tests": ["t1"]},
            },
            {
                "id": "still",
                "digest": "s0",
                "note": "label C26",
                "proof": {"v": "old", "digest": "s0", "tests": ["t1", "t2"]},
            },
            {"id": "open", "digest": "o0", "certificate_inputs": ["a"]},
        ],
    }


def _membership(**rows: dict[str, Any]) -> Any:
    gen = {
        "moved": {"digest": "d1"},
        "still": {"digest": "s0"},
        "open": {"digest": "o0", "certificate_inputs": ["a", "b"]},
    }
    return SimpleNamespace(
        header={"v": "new", "exclusions": ["keep", "now"]}, rows=gen | rows
    )


@pytest.fixture
def synthetic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tool.inv, "_PROOF_BINDING", ("v",))
    monkeypatch.setattr(
        tool.m, "release_label", lambda h: "C26" if h["v"] == "old" else "C27"
    )
    for name, value in (
        ("HEADER_CHANGE", {"v": ("old", "new")}),
        ("EXCLUSION_CHANGE", ("was", "now")),
        ("GENERATED_MOVED", {"moved": ("d0", "d1")}),
        ("INPUTS_GAINED", {"open": ("b",)}),
        ("RESTATE", {"moved": [("C26 claim", "C27 claim")]}),
        ("APPENDS", {}),
        ("ADDED", {"moved": ("t3",)}),
        ("RETIRED", {"t2": "renamed"}),
    ):
        monkeypatch.setattr(tool.d, name, value)


def test_the_recording_rebinds_relabels_and_gains(synthetic: None) -> None:
    result, moved = tool.record(_base(), _membership())
    rows = {r["id"]: r for r in result["rows"]}
    assert moved == {"moved"}
    assert result["header"] == {
        "v": "new",
        "exclusions": ["keep", "now"],
        "retired": [],
    }
    assert rows["moved"]["proof"] == {"v": "new", "digest": "d1", "tests": ["t1"]}
    assert rows["still"]["proof"]["v"] == "new" and rows["still"]["note"] == "label C27"
    assert (
        rows["open"]["certificate_inputs"] == ["a", "b"] and "proof" not in rows["open"]
    )


@pytest.mark.parametrize(
    ("change", "match"),
    [
        ({"GENERATED_MOVED": {"moved": ("d0", "dX")}}, "moved unpinned"),
        ({"RESTATE": {}}, "restate it before rebinding"),
        ({"ADDED": {}}, "ADDED names no new witness"),
        ({"HEADER_CHANGE": {"v": ("old", "other")}}, "the header moved"),
        ({"EXCLUSION_CHANGE": ("keep", "now")}, "the exclusions moved"),
        ({"INPUTS_GAINED": {"open": ("c",)}}, "expected only"),
    ],
)
def test_the_recording_refuses_drift(
    synthetic: None, monkeypatch: pytest.MonkeyPatch, change: Any, match: str
) -> None:
    for name, value in change.items():
        monkeypatch.setattr(tool.d, name, value)
    with pytest.raises(SystemExit, match=match):
        tool.record(_base(), _membership())


def test_a_pinned_row_that_did_not_move_refuses(synthetic: None) -> None:
    with pytest.raises(SystemExit, match="did not move"):
        tool.record(_base(), _membership(moved={"digest": "d0"}))


def test_a_retired_id_leaves_its_rows(synthetic: None) -> None:
    base = _base()
    tool.retire(base, base)
    assert [r.get("proof", {}).get("tests") for r in base["rows"]] == [
        ["t1"],
        ["t1"],
        None,
    ]


@pytest.mark.parametrize(
    ("retired", "match"),
    [({"tX": "?"}, "does not link"), ({"t1": "?", "t2": "?"}, "leaves no witness")],
)
def test_retiring_refuses_an_unlinked_id_or_a_bare_row(
    synthetic: None, monkeypatch: pytest.MonkeyPatch, retired: Any, match: str
) -> None:
    monkeypatch.setattr(tool.d, "RETIRED", retired)
    base = _base()
    with pytest.raises(SystemExit, match=match):
        tool.retire(base, base)


def test_the_controls_swap_bases_and_current(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tool.sr, "ac1_ids", lambda cat, key: {"own"})
    monkeypatch.setattr(tool.rd, "AC1_CONTROLS", {"was[k]": ("k",)})
    monkeypatch.setattr(tool.d, "AC1_CONTROLS", {"now[k]": ("k",), "x": ("j",)})
    cat = {"k": {"cases": [1]}}
    assert tool._ids(cat, "k", new=False) == {"own", tool.ri.A1 + "was[k]"}
    assert tool._ids(cat, "k", new=True) == {"own", tool.ri.A1 + "now[k]"}


def test_a_moved_row_is_stale_at_base_and_rebound_after(synthetic: None) -> None:
    base = _base()
    result, _ = tool.record(base, _membership())
    assert tool.moved_unrebound(base, result) == []
    assert tool.moved_unrebound(base, base) == ["moved refreshed"]
    assert tool.moved_unrebound(result, result) == ["moved at BASE"]


def test_a_test_file_staged_new_is_audited_as_new(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tool, "_untracked", lambda: ["tests/a/test_u.py"])
    monkeypatch.setattr(
        tool.ev, "_git", lambda *a: "tests/a/test_s.py\ntests/a/helper.py\n"
    )
    assert tool._new_tests() == ["tests/a/test_s.py", "tests/a/test_u.py"]


def test_the_stamp_is_local_and_unverified() -> None:
    stamp = tool._stamp("x")
    assert stamp.startswith("UNVERIFIED CANDIDATE - LOCAL")
    assert "credits no test" in stamp and tool.d.BASE in stamp
