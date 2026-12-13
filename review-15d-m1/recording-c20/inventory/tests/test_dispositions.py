"""The prepared C20 inventory move refuses anything but the recorded C20 and
real release evidence (CRD Issue 15d, #231). Synthetic headers and temporary
files only; the inventory is never written.

    python scripts/run_focused_tests.py \
        review-15d-m1/recording-c20/inventory/tests/test_dispositions.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

import dispositions as d  # noqa: E402

C20_HEADER = {
    **d.EXPECTED_HEADER,
    "oracle_sha256": "sha256:" + "ab" * 32,
    "projection_uuid": "12345678-0000-0000-0000-000000000000",
}
LABEL = d.release_label(C20_HEADER)


def test_the_label_names_c20_in_the_c19_form() -> None:
    assert LABEL == (
        "the recorded C20 (sha256 abababab…, projection 12345678-…, schema 32; "
        "review-15d-m1/recording-c20/)"
    )


def test_every_c19_row_moves_without_its_c19_only_refusals() -> None:
    c19_rows, c19_label = d.load_c19_rows()
    planned = d.plan(c19_rows, c19_label, LABEL)
    assert planned.keys() == c19_rows.keys() and len(planned) == 22
    for ident, (note, tests) in planned.items():
        assert c19_label not in note and LABEL in note, ident
        assert not set(tests) & (d.C19_ONLY | d.SUPERSEDED_ONLY), ident
        assert set(d.ADDED.get(ident, ("", []))[1]) <= set(tests), ident
        assert tests == sorted(set(tests)), ident
    # Rows C20 does not touch keep C19's evidence whole.
    ud = "classes.barbarian.unarmored_defense/unarmored_defense"
    assert planned[ud][1] == sorted(c19_rows[ud][1])
    assert planned[ud][0] == c19_rows[ud][0].replace(c19_label, LABEL)
    # The two features carry no C19 test at all.
    for ident in (d.RELENTLESS, d.PERSISTENT):
        assert all(t.startswith((d.T, d.F, d.P, d.TR)) for t in planned[ident][1])


def test_new_rows_are_not_c19_rows_and_name_c20() -> None:
    c19_rows, _ = d.load_c19_rows()
    assert d.NEW.keys() == {d.FERAL} and not d.NEW.keys() & c19_rows.keys()
    for note, tests in d.NEW.values():
        assert LABEL in note.format(release=LABEL) and tests


def test_the_stale_control_names_only_changed_dispositions() -> None:
    import stale_control as sc

    def rows(**kw: str) -> dict[str, Any]:
        return {"rows": [{"id": i, "disposition": v} for i, v in kw.items()]}

    stale = rows(a="open", b="guarded_refusal", gone="open")
    current = rows(a="guarded_refusal", b="guarded_refusal", new="open")
    assert sc.changed_dispositions(stale, current) == {"a": ("open", "guarded_refusal")}


def test_a_row_c19_did_not_guard_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    c19_rows, c19_label = d.load_c19_rows()
    monkeypatch.setitem(d.ADDED, "glossary.initiative/turn_order", ("", []))
    with pytest.raises(SystemExit, match="not a C19-guarded row"):
        d.plan(c19_rows, c19_label, LABEL)


def test_only_the_c20_header_is_accepted() -> None:
    assert d.release_problems(C20_HEADER) == []
    c19 = {
        "oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c19.json",
        "representation_schema": "5d-representation-schema-31",
    }
    assert len(d.release_problems(c19)) == 2


def test_fixture_and_simulated_files_are_named(tmp_path: Path) -> None:
    (tmp_path / "fixture.py").write_text(
        "from x import c20_fixture\n", encoding="utf-8"
    )
    (tmp_path / "simulated.py").write_text(
        "@pytest.mark.usefixtures('simulated_feral_instinct')\n", encoding="utf-8"
    )
    (tmp_path / "release.py").write_text("def test_x(): ...\n", encoding="utf-8")
    tests = [f"{n}.py::test_x" for n in ("fixture", "simulated", "release", "gone")]
    assert d.fixture_files(tests, tmp_path) == ["fixture.py", "simulated.py"]


@pytest.mark.parametrize(
    ("header", "reason"),
    [
        ({"oracle_file": "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"}, "header"),
        (C20_HEADER, "reviewer gaps open"),
    ],
)
def test_main_refuses_before_any_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, header: Any, reason: str
) -> None:
    target = tmp_path / "inventory.json"
    monkeypatch.setattr(d.inv, "INVENTORY_PATH", target)
    monkeypatch.setattr(d.inv, "load_inventory", lambda: {"header": header})
    monkeypatch.setattr(d, "PENDING", {d.RELENTLESS: ["a gap"]})
    with pytest.raises(SystemExit, match=reason):
        d.main()
    assert not target.exists()


def test_main_refuses_fixture_evidence_before_any_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With the gaps closed, a linked fixture file still refuses."""
    target = tmp_path / "inventory.json"
    monkeypatch.setattr(d.inv, "INVENTORY_PATH", target)
    monkeypatch.setattr(d.inv, "load_inventory", lambda: {"header": C20_HEADER})
    monkeypatch.setattr(d, "PENDING", {})
    monkeypatch.setattr(d, "fixture_files", lambda tests: ["fixture.py"])
    with pytest.raises(SystemExit, match="fixture evidence linked"):
        d.main()
    assert not target.exists()
