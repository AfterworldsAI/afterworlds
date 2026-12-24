"""Self-test of the m1-reactinv refresh's new logic: the pending header and the
carried multi-row AC1 relink (synthetic; no inventory read).
venv/Scripts/python.exe -m pytest -q --no-cov -p no:cacheprovider <this>"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

_spec = importlib.util.spec_from_file_location(
    "m1_reactinv_tool", Path(__file__).with_name("refresh.py")
)
assert _spec and _spec.loader
tool: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def _rows(*notes: str) -> dict[str, Any]:
    return {
        "header": {"adapter_version": "a"},
        "rows": [
            {"id": f"r{i}", "note": n, "proof": {"tests": ["old", "keep"]}}
            for i, n in enumerate(notes)
        ],
    }


@pytest.fixture
def synthetic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tool, "_carried", lambda: {"k": ("r0", "r1")})
    monkeypatch.setattr(tool, "_sentence", lambda k, row, label: f"<{row['v']}>")
    monkeypatch.setattr(
        tool, "_ids", lambda cat, k, new: {"old"} if cat[k]["v"] == 1 else {"new"}
    )
    monkeypatch.setattr(tool.m, "release_label", lambda header: "L")
    for name, value in (
        ("AC1_LINK", {}),
        ("AC1_UNLINKED", {}),
        ("AC1_CONTROLS", {}),
        ("AC1_EXPECT_MOVED", ("k",)),
    ):
        monkeypatch.setattr(tool.d, name, value)


def test_a_moved_key_is_relinked_on_every_row(synthetic: None) -> None:
    result = _rows("x <1> y", "<1>")
    touched, pending = tool.ac1(result, {"k": {"v": 1}}, {"k": {"v": 2}})
    assert touched == {"r0", "r1"} and pending == []
    assert [r["note"] for r in result["rows"]] == ["x <2> y", "<2>"]
    assert all(r["proof"]["tests"] == ["keep", "new"] for r in result["rows"])


def test_a_row_without_the_sentence_once_refuses(synthetic: None) -> None:
    with pytest.raises(SystemExit, match="not held once"):
        tool.ac1(_rows("<1>", "<1> <1>"), {"k": {"v": 1}}, {"k": {"v": 2}})


def test_an_expected_move_that_did_not_happen_is_pending(synthetic: None) -> None:
    result = _rows("<1>", "<1>")
    touched, pending = tool.ac1(result, {"k": {"v": 1}}, {"k": {"v": 1}})
    assert touched == set() and len(pending) == 1
    assert result["rows"][0]["note"] == "<1>"


def test_a_moved_key_no_one_disposes_is_pending(synthetic: None) -> None:
    _, pending = tool.ac1(
        _rows("<1>", "<1>"),
        {"k": {"v": 1}, "j": {"v": 1}},
        {"k": {"v": 2}, "j": {}},
    )
    assert pending == ["new or moved AC1 keys with no disposition: ['j']"]


def test_a_new_key_appends_to_a_proved_row_only(
    synthetic: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tool.d, "AC1_LINK", {"n": ("r0",)})
    result = _rows("note")
    assert tool.link_ac1(result, {"n": {"v": 2}}) == {"r0"}
    assert result["rows"][0]["note"] == "note <2>"
    assert result["rows"][0]["proof"]["tests"] == ["keep", "new", "old"]
    del result["rows"][0]["proof"]
    with pytest.raises(SystemExit, match="holds no proof"):
        tool.link_ac1(result, {"n": {"v": 2}})


def _gaining(proved: bool, generated: list[str]) -> Any:
    row: dict[str, Any] = {"id": "g", "certificate_inputs": ["a"]}
    if proved:
        row["proof"] = {}
    return {"rows": [row]}, SimpleNamespace(
        rows={"g": {"certificate_inputs": generated}}
    )


def test_inputs_gained_apply_exactly_to_an_unproved_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tool.d, "INPUTS_GAINED", {"g": ("b",)})
    base, membership = _gaining(False, ["a", "b"])
    assert tool.gain(base, membership)["rows"][0]["certificate_inputs"] == ["a", "b"]
    assert base["rows"][0]["certificate_inputs"] == ["a"]  # a copy
    for proved, generated in ((True, ["a", "b"]), (False, ["a", "b", "c"])):
        with pytest.raises(SystemExit, match="gaining exactly"):
            tool.gain(*_gaining(proved, generated))


def test_an_unmoved_header_is_pending_and_binds_nothing() -> None:
    base = {"header": {"adapter_version": "a"}, "rows": []}
    result, pending = tool.header_step(
        base, SimpleNamespace(header={"adapter_version": "a"})
    )
    assert result == base and result is not base and len(pending) == 1


def test_beyond_absent_sets_aside_only_each_linked_tests_absence() -> None:
    """--candidate's filter: exactly "absent" for a test the row links; a
    failed, an unlinked or another row's test, and other errors are kept."""
    doc = {"rows": [{"id": "r0", "proof": {"tests": ["t1", "t2"]}}, {"id": "r1"}]}
    errors = [
        "r0: proof t1 is absent",
        "r0: proof t2 is absent",
        "r0: proof t2 is failed",
        "r0: proof t3 is absent",
        "r1: proof t1 is absent",
        "header adapter_version: checked in 'a', generated 'b'",
    ]
    assert tool.beyond_absent(doc, errors) == errors[2:]
