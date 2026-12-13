"""The C20 inventory migration refuses anything but the recorded C20 and
real, passing release evidence, and writes exactly what it checked (CRD
Issue 15d, #231). Synthetic inputs and temporary files only: no linked test
runs and the real inventory is never written.

    python scripts/run_focused_tests.py \
        review-15d-m1/recording-c20/inventory/tests/test_dispositions.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.dont_write_bytecode = True

import dispositions as d  # noqa: E402
import migrate as m  # noqa: E402

inv = m.inv
C20_HEADER = {
    **d.EXPECTED_HEADER,
    "oracle_sha256": "sha256:" + "ab" * 32,
    "projection_uuid": "12345678-0000-0000-0000-000000000000",
}
LABEL = d.release_label(C20_HEADER)
G, OPEN = d.GUARDED, "open"


def _rows(**dispositions: str) -> dict[str, Any]:
    return {"rows": [{"id": i, "disposition": v} for i, v in dispositions.items()]}


# -- the plan (dispositions.py) ---------------------------------------------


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


# -- steps 2 and 3 (migrate.migrate, migrate.rebind) -------------------------


@pytest.mark.parametrize(
    ("header", "pending", "fixtures", "reason"),
    [
        ({"oracle_file": "x-c19.json"}, {}, [], "header"),
        (C20_HEADER, {d.RELENTLESS: ["a gap"]}, [], "reviewer gaps open"),
        (C20_HEADER, {}, ["fixture.py"], "fixture evidence linked"),
    ],
)
def test_the_move_refuses_before_any_test(
    monkeypatch: pytest.MonkeyPatch,
    header: Any,
    pending: Any,
    fixtures: list[str],
    reason: str,
) -> None:
    monkeypatch.setattr(d, "PENDING", pending)
    monkeypatch.setattr(d, "fixture_files", lambda tests: fixtures)
    with pytest.raises(SystemExit, match=reason):
        m.migrate({"header": header, "rows": []}, {}, {"rows": []})


def test_the_rebind_moves_only_proofs_whose_digest_held() -> None:
    header = {
        "projection_uuid": "new",
        "adapter_version": "a2",
        "manifest_version": "m2",
    }
    old = {"projection_uuid": "old", "adapter_version": "a1", "manifest_version": "m1"}
    rows = {
        "held": {"proof": {**old, "digest": "x"}},
        "moved": {"proof": {**old, "digest": "y"}},
        "skipped": {"proof": {**old, "digest": "x"}},
        "unproved": {},
    }
    gen = {i: {"digest": "x"} for i in rows}
    assert m.rebind(rows, gen, header, skip={"skipped"}) == ["held"]
    assert rows["held"]["proof"] == {**header, "digest": "x"}
    assert rows["moved"]["proof"]["projection_uuid"] == "old"
    assert rows["skipped"]["proof"]["projection_uuid"] == "old"


def test_changed_dispositions_names_only_shared_rows() -> None:
    stale = _rows(a=OPEN, b=G, gone=OPEN)
    current = _rows(a=G, b=G, new=OPEN)
    assert m.changed_dispositions(stale, current) == {"a": (OPEN, G)}


# -- step 5 (migrate.verify) -------------------------------------------------

BASELINE = _rows(**{d.FERAL: OPEN, "kept": G})
RESULT = _rows(**{d.FERAL: G, "kept": G})
PASSED = {"t": inv.Evidence.PASSED}


def _check(result_ok: bool, stale_ok: bool) -> Any:
    def check(inventory: Any, *_: Any, **__: Any) -> inv.Report:
        ok = stale_ok if inventory is BASELINE else result_ok
        return inv.Report(errors=[] if ok else ["an error"])

    return check


@pytest.mark.parametrize(
    ("result", "evidence", "result_ok", "stale_ok", "reason"),
    [
        (RESULT, {"t": inv.Evidence.FAILED}, True, False, "did not pass"),
        (RESULT, {"t": inv.Evidence.ABSENT}, True, False, "did not pass"),
        (RESULT, PASSED, False, False, "inv.check of the migrated"),
        # Nothing moved; then the wrong row moved too.
        (_rows(**{d.FERAL: OPEN, "kept": G}), PASSED, True, False, "change by exactly"),
        (_rows(**{d.FERAL: G, "kept": OPEN}), PASSED, True, False, "change by exactly"),
        (RESULT, PASSED, True, True, "baseline inventory passed"),
    ],
)
def test_verify_refuses(
    monkeypatch: pytest.MonkeyPatch,
    result: Any,
    evidence: Any,
    result_ok: bool,
    stale_ok: bool,
    reason: str,
) -> None:
    monkeypatch.setattr(inv, "load_approvals", lambda: [])
    monkeypatch.setattr(inv, "check", _check(result_ok, stale_ok))
    with pytest.raises(SystemExit, match=reason):
        m.verify(result, BASELINE, None, evidence)  # type: ignore[arg-type]


def test_verify_passes_the_expected_migration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(inv, "load_approvals", lambda: [])
    monkeypatch.setattr(inv, "check", _check(True, False))
    m.verify(RESULT, BASELINE, None, PASSED)  # type: ignore[arg-type]


# -- the whole run (migrate.main) --------------------------------------------


class _Membership:
    rows: dict[str, Any] = {}


def _main_inputs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "inventory.json"
    path.write_text('{"header": {}, "rows": []}\n', encoding="utf-8")
    result = {"header": {"h": 1}, "rows": [{"id": "a", "disposition": G}]}
    monkeypatch.setattr(inv, "INVENTORY_PATH", path)
    monkeypatch.setattr(inv, "generate_membership", _Membership)
    monkeypatch.setattr(inv, "merge", lambda membership, prior: prior)
    monkeypatch.setattr(inv, "load_baseline", lambda ref: BASELINE)
    monkeypatch.setattr(m, "migrate", lambda inventory, rows, baseline: result)
    monkeypatch.setattr(inv, "run_evidence", lambda tests: dict.fromkeys(tests))
    return path


def test_main_checks_and_writes_the_same_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = _main_inputs(monkeypatch, tmp_path)
    seen: list[Any] = []
    monkeypatch.setattr(m, "verify", lambda checked, *_: seen.append(checked))
    m.main("REF")
    assert seen == [json.loads(path.read_text(encoding="utf-8"))]
    assert path.read_text(encoding="utf-8") == inv.serialize_inventory(seen[0])


def test_main_writes_nothing_when_verification_refuses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = _main_inputs(monkeypatch, tmp_path)
    before = path.read_bytes()

    def refuses(*_: Any) -> None:
        raise SystemExit("refused: a linked test did not pass")

    monkeypatch.setattr(m, "verify", refuses)
    with pytest.raises(SystemExit, match="did not pass"):
        m.main("REF")
    assert path.read_bytes() == before


def test_main_refuses_a_file_changed_during_the_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = _main_inputs(monkeypatch, tmp_path)

    def peer_edit(*_: Any) -> None:
        path.write_text('{"edited": true}\n', encoding="utf-8")

    monkeypatch.setattr(m, "verify", peer_edit)
    with pytest.raises(SystemExit, match="changed during the run"):
        m.main("REF")
    assert path.read_text(encoding="utf-8") == '{"edited": true}\n'
