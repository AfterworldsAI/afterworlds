"""The C21 inventory migration refuses anything but the recorded C21 over the
accepted C20 baseline and real, passing release evidence, and writes exactly
what it checked (CRD Issue 15d, #231). Synthetic inputs and temporary files
only: no linked test runs, no peer test file is needed, and the real
inventory is never written.

    python scripts/run_focused_tests.py \
        review-15d-m1/recording-c21/inventory/tests/test_c21_inventory.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import c21_dispositions as d  # noqa: E402

# Loaded under its own name: C20's ``migrate`` may share this process.
_spec = importlib.util.spec_from_file_location("c21_migrate", HERE / "migrate.py")
assert _spec and _spec.loader
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)

inv = m.inv
C21_HEADER = {
    **{k: f"{k}-21" for k in d.BINDING},
    **d.EXPECTED_HEADER,
    "oracle_sha256": "sha256:" + "cd" * 32,
    "projection_uuid": "87654321-0000-0000-0000-000000000000",
}
LABEL = d.release_label(C21_HEADER)
OLD = "the recorded C20 (old)"
G, OPEN = d.GUARDED, "open"


def _rows(**dispositions: str) -> dict[str, Any]:
    return {"rows": [{"id": i, "disposition": v} for i, v in dispositions.items()]}


# -- the plan (c21_dispositions.py) ------------------------------------------


def test_the_labels_name_each_release_in_the_c20_form() -> None:
    assert LABEL == (
        "the recorded C21 (sha256 cdcdcdcd…, projection 87654321-…, schema 33; "
        "review-15d-m1/recording-c21/)"
    )
    # Read from the committed C20 script: the exact text the C20 notes hold.
    assert d.c20_label() == (
        "the recorded C20 (sha256 a2977e16…, projection 70905440-…, schema 32; "
        "review-15d-m1/recording-c20/)"
    )


def _guarded(note: str, tests: list[str]) -> dict[str, Any]:
    return {"note": note, "proof": {"tests": tests}}


def test_a_carried_row_is_relabelled_and_keeps_its_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(d, "C20_ONLY", frozenset({"t::c20_only"}))
    monkeypatch.setattr(d, "RENAMED", {"t::on_c20": "t::on_c21"})
    monkeypatch.setattr(d, "ADDED", {"a": ("Also X.", ["t::new"])})
    guarded = {
        "a": _guarded(f"Executed on {OLD}. On C20 it also resets.", ["t::b", "t::a"]),
        "b": _guarded("Names no release.", ["t::c20_only", "t::on_c20", "t::k"]),
    }
    assert d.plan(guarded, OLD, LABEL) == {
        "a": (
            f"Executed on {LABEL}. Since C20 it also resets. Also X.",
            ["t::a", "t::b", "t::new"],
        ),
        "b": ("Names no release.", ["t::k", "t::on_c21"]),
    }


@pytest.mark.parametrize(
    ("added", "reason"),
    [
        ({"not-guarded": ("", [])}, "not a C20-guarded row"),
        ({"a": (f"Still {OLD}.", [])}, "still names C20"),
    ],
)
def test_the_plan_refuses(
    monkeypatch: pytest.MonkeyPatch, added: Any, reason: str
) -> None:
    monkeypatch.setattr(d, "ADDED", added)
    with pytest.raises(SystemExit, match=reason):
        d.plan({"a": _guarded("n", ["t::a"])}, OLD, LABEL)


def test_the_c21_rows_are_disjoint_and_name_c21() -> None:
    groups = [d.NEW.keys(), d.PARTIAL.keys(), d.HELD.keys()]
    assert sum(map(len, groups)) == len(set().union(*groups))
    for note, tests in (*d.NEW.values(), *d.PARTIAL.values()):
        assert LABEL in note.format(release=LABEL) and tests
        assert set(tests) - d.NEGATIVES.keys(), note  # never negatives alone
    for note, _ in d.PARTIAL.values():
        assert note.startswith("Partial on {release}") and "Open:" in note
    assert all(d.HELD.values()) and all(d.NEGATIVES.values())


_MODULES = {
    "tests/helper.py": """
def _typed(index):
    return dataclasses.replace(index, records={})
def clean_helper():
    return 1
""",
    "tests/conftest.py": """
@pytest.fixture
def patched(monkeypatch):
    monkeypatch.setattr(damage, 'facts_of', lambda *a: [])
""",
    "tests/a/test_m.py": """
from tests.helper import _typed, clean_helper
def test_direct(monkeypatch):
    monkeypatch.setattr(damage, "facts_of", lambda *a: [])
def _mint():
    return EffectiveFact(fact_key='k', fact=None)
def test_through_a_helper():
    _mint()
def test_through_an_import():
    _typed(None)
def test_through_a_conftest_fixture(patched):
    pass
@pytest.mark.usefixtures('patched')
def test_through_usefixtures():
    pass
def test_a_registry_edit(monkeypatch):
    monkeypatch.delitem(saves.SAVE_CONTRIBUTORS, 'x')
def test_clean(monkeypatch):
    monkeypatch.setattr(dice, 'roll', lambda e: 2)
    clean_helper()
class TestGroup:
    def test_method(self):
        _mint()
""",
    "tests/a/test_auto.py": """
@pytest.fixture(autouse=True)
def everywhere(monkeypatch):
    monkeypatch.setattr(damage, 'facts_of', lambda *a: [])
def test_any():
    pass
""",
}


def test_injected_evidence_is_traced_per_test(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, text in _MODULES.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    listed = "tests/a/test_m.py::listed"
    monkeypatch.setattr(d, "SIMULATED_NODES", frozenset({listed}))
    injected = [
        f"tests/a/test_m.py::{n}"
        for n in (
            "test_direct",
            "test_through_a_helper[p1]",
            "test_through_an_import",
            "test_through_a_conftest_fixture",
            "test_through_usefixtures",
            "test_a_registry_edit",
            "TestGroup::test_method",
        )
    ] + [listed, "tests/a/test_auto.py::test_any"]
    clean = ["tests/a/test_m.py::test_clean[a b]", "tests/gone.py::test_x"]
    assert d.unusable_evidence(injected + clean, tmp_path) == sorted(injected)


def test_header_problems_name_each_mismatch() -> None:
    assert d.header_problems(C21_HEADER, d.EXPECTED_HEADER) == []
    assert len(d.header_problems(d.BASELINE_HEADER, d.EXPECTED_HEADER)) == 2


# -- step 2 (migrate.migrate) ------------------------------------------------

NEW_ID, PART_ID, HELD_ID = "new-row", "partial-row", "held-row"


def _proof(digest: str, override: str = "own-set") -> dict[str, Any]:
    return {
        **{k: f"{k}-20" for k in d.BINDING},
        "override_set_uuid": override,
        "digest": digest,
        "tests": ["t::a"],
    }


def _scenario(monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any]:
    """One carried row, one credited row, one held row."""
    monkeypatch.setattr(d, "BASELINE_GUARDED", 1)
    monkeypatch.setattr(d, "c20_label", lambda: OLD)
    monkeypatch.setattr(d, "NEW", {NEW_ID: ("On {release}.", ["t::n"])})
    monkeypatch.setattr(d, "PARTIAL", {PART_ID: ("Partial on {release}.", ["t::p"])})
    monkeypatch.setattr(d, "HELD", {HELD_ID: "a gap"})
    monkeypatch.setattr(d, "NEGATIVES", {})
    monkeypatch.setattr(d, "ADDED", {})
    monkeypatch.setattr(inv, "PRIORITY_FINDINGS", {PART_ID: "a finding"})
    monkeypatch.setattr(d, "unusable_evidence", lambda tests: [])
    carried = {
        "id": "carried",
        "disposition": G,
        "digest": "x",
        "note": f"On {OLD}.",
        "proof": _proof("x"),
    }
    baseline = {
        "header": dict(d.BASELINE_HEADER),
        "rows": [
            carried,
            {"id": NEW_ID, "disposition": OPEN, "digest": "n"},
            {"id": PART_ID, "disposition": OPEN, "digest": "p"},
            {"id": HELD_ID, "disposition": OPEN, "digest": "h"},
        ],
    }
    inventory = {"header": C21_HEADER, "rows": json.loads(json.dumps(baseline["rows"]))}
    return inventory, baseline


def test_the_migration_carries_credits_and_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    result = m.migrate(inventory, {}, baseline)
    rows = {r["id"]: r for r in result["rows"]}
    carried, new, held = rows["carried"], rows[NEW_ID], rows[HELD_ID]
    assert carried["note"] == f"On {LABEL}." and carried["disposition"] == G
    assert carried["proof"] == {
        **{k: C21_HEADER[k] for k in d.BINDING},
        "override_set_uuid": "own-set",  # a carried proof keeps its own set
        "digest": "x",
        "tests": ["t::a"],
    }
    assert new["disposition"] == G and new["transition"]["from"] == OPEN
    assert new["proof"]["override_set_uuid"] == C21_HEADER["override_set_uuid"]
    assert (new["note"], new["proof"]["tests"]) == (f"On {LABEL}.", ["t::n"])
    assert held == {"id": HELD_ID, "disposition": OPEN, "digest": "h"}
    part = rows[PART_ID]
    assert part["disposition"] == OPEN and "transition" not in part
    # A priority row keeps its finding first.
    note = f"priority finding: a finding. Partial on {LABEL}."
    assert (part["note"], part["proof"]["tests"]) == (note, ["t::p"])
    assert part["proof"]["digest"] == "p"
    assert inventory["rows"][0]["note"] == f"On {OLD}."  # the input is a copy


def _set(rows: list[dict[str, Any]], ident: str, **fields: Any) -> None:
    next(r for r in rows if r["id"] == ident).update(fields)


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (lambda i, b, mp: i.update(header={"oracle_file": "x-c20.json"}), "header"),
        (lambda i, b, mp: b.update(header=C21_HEADER), "baseline"),
        (lambda i, b, mp: mp.setattr(d, "PENDING", {"c": ["gap"]}), "gaps open"),
        (lambda i, b, mp: mp.setattr(d, "HELD", {NEW_ID: "x"}), "more than one"),
        (lambda i, b, mp: mp.setattr(d, "HELD", {"carried": "x"}), "already guarded"),
        (lambda i, b, mp: mp.setattr(d, "BASELINE_GUARDED", 25), "guards 1, not 25"),
        (
            lambda i, b, mp: mp.setattr(d, "unusable_evidence", lambda t: ["t::n"]),
            "not declared a negative",
        ),
        (lambda i, b, mp: mp.setattr(d, "NEGATIVES", {"t::x": "r"}), "not linked"),
        (
            lambda i, b, mp: (
                mp.setattr(d, "NEGATIVES", {"t::p": "r"}),
                mp.setattr(d, "unusable_evidence", lambda t: ["t::p"]),
            ),
            "partial-row is proved by negative controls alone",
        ),
        (lambda i, b, mp: _set(i["rows"], PART_ID, disposition=G), "partial-row is"),
        (lambda i, b, mp: _set(i["rows"], "carried", note="edited"), "differs"),
        (lambda i, b, mp: _set(i["rows"], "carried", digest="y"), "moved carried"),
        (
            lambda i, b, mp: _set(b["rows"], NEW_ID, disposition="proposed_gm_judged"),
            "not open in the",
        ),
        (lambda i, b, mp: _set(i["rows"], NEW_ID, disposition=G), "is guarded"),
        (lambda i, b, mp: _set(i["rows"], HELD_ID, proof={"t": 1}), "outside"),
    ],
)
def test_the_migration_refuses_before_any_test(
    monkeypatch: pytest.MonkeyPatch, edit: Any, reason: str
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    edit(inventory, baseline, monkeypatch)
    with pytest.raises(SystemExit, match=reason):
        m.migrate(inventory, {}, baseline)


def test_a_reviewed_digest_move_takes_the_new_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inventory, baseline = _scenario(monkeypatch)
    _set(inventory["rows"], "carried", digest="y")
    monkeypatch.setattr(d, "DIGEST_REVIEWED", frozenset({"carried"}))
    rows = {r["id"]: r for r in m.migrate(inventory, {}, baseline)["rows"]}
    assert rows["carried"]["proof"]["digest"] == "y"


# -- step 4 (migrate.verify) -------------------------------------------------

BASELINE = _rows(**{NEW_ID: OPEN, HELD_ID: OPEN, "kept": G})
RESULT = _rows(**{NEW_ID: G, HELD_ID: OPEN, "kept": G})
PASSED = {"t": inv.Evidence.PASSED}


def _check(result_ok: bool, stale_ok: bool) -> Any:
    def check(inventory: Any, *_: Any, **__: Any) -> inv.Report:
        ok = stale_ok if inventory is BASELINE else result_ok
        return inv.Report(errors=[] if ok else ["an error"])

    return check


def _held_with_proof() -> dict[str, Any]:
    result = _rows(**{NEW_ID: G, HELD_ID: OPEN, "kept": G})
    _set(result["rows"], HELD_ID, proof={"tests": ["t"]})
    return result


@pytest.mark.parametrize(
    ("result", "evidence", "result_ok", "stale_ok", "reason"),
    [
        (RESULT, {"t": inv.Evidence.FAILED}, True, False, "did not pass"),
        (RESULT, {"t": inv.Evidence.ABSENT}, True, False, "did not pass"),
        (RESULT, {"t": inv.Evidence.SKIPPED}, True, False, "did not pass"),
        (RESULT, PASSED, False, False, "inv.check of the migrated"),
        # Nothing moved; then a held row moved too.
        (_rows(**{NEW_ID: OPEN, HELD_ID: OPEN, "kept": G}), PASSED, True, False, "exa"),
        (_rows(**{NEW_ID: G, HELD_ID: G, "kept": G}), PASSED, True, False, "exactly"),
        (_held_with_proof(), PASSED, True, False, "held rows must stay open"),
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
    monkeypatch.setattr(d, "BASELINE_GUARDED", 1)
    monkeypatch.setattr(d, "NEW", {NEW_ID: ("", [])})
    monkeypatch.setattr(d, "HELD", {HELD_ID: "a gap"})
    monkeypatch.setattr(d, "PARTIAL", {})
    monkeypatch.setattr(inv, "load_approvals", lambda: [])
    monkeypatch.setattr(inv, "check", _check(result_ok, stale_ok))
    with pytest.raises(SystemExit, match=reason):
        m.verify(result, BASELINE, None, evidence)


def test_verify_passes_the_expected_migration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(d, "BASELINE_GUARDED", 1)
    monkeypatch.setattr(d, "NEW", {NEW_ID: ("", [])})
    monkeypatch.setattr(d, "HELD", {HELD_ID: "a gap"})
    monkeypatch.setattr(d, "PARTIAL", {})
    monkeypatch.setattr(inv, "load_approvals", lambda: [])
    monkeypatch.setattr(inv, "check", _check(True, False))
    m.verify(RESULT, BASELINE, None, PASSED)


def test_with_nothing_credited_the_carry_alone_verifies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The carry is mandatory once C21 is selected, ready credits or not."""
    monkeypatch.setattr(d, "BASELINE_GUARDED", 1)
    monkeypatch.setattr(d, "NEW", {})
    monkeypatch.setattr(d, "HELD", {HELD_ID: "a gap"})
    monkeypatch.setattr(d, "PARTIAL", {})
    monkeypatch.setattr(inv, "load_approvals", lambda: [])
    monkeypatch.setattr(inv, "check", _check(True, False))
    m.verify(_rows(**{NEW_ID: OPEN, HELD_ID: OPEN, "kept": G}), BASELINE, None, PASSED)


@pytest.mark.parametrize(
    ("partial", "reason"),
    [({"disposition": G}, "exactly"), ({"proof": None}, "partial rows must stay open")],
)
def test_verify_refuses_a_partial_row_closed_or_without_proof(
    monkeypatch: pytest.MonkeyPatch, partial: dict[str, Any], reason: str
) -> None:
    result = _rows(**{NEW_ID: G, HELD_ID: OPEN, PART_ID: OPEN, "kept": G})
    _set(result["rows"], PART_ID, proof={"tests": ["t"]})
    _set(result["rows"], PART_ID, **partial)
    monkeypatch.setattr(d, "BASELINE_GUARDED", 1)
    monkeypatch.setattr(d, "NEW", {NEW_ID: ("", [])})
    monkeypatch.setattr(d, "HELD", {HELD_ID: "a gap"})
    monkeypatch.setattr(d, "PARTIAL", {PART_ID: ("", [])})
    monkeypatch.setattr(inv, "load_approvals", lambda: [])
    monkeypatch.setattr(inv, "check", _check(True, False))
    with pytest.raises(SystemExit, match=reason):
        m.verify(result, BASELINE, None, PASSED)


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


@pytest.mark.parametrize("missing", [[], ["t::gone"]])
def test_the_collect_preflight_runs_no_test_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, missing: list[str]
) -> None:
    path = _main_inputs(monkeypatch, tmp_path)
    before = path.read_bytes()
    monkeypatch.setattr(m, "uncollected", lambda tests: missing)
    monkeypatch.setattr(m, "verify", lambda *_: pytest.fail("verified"))
    monkeypatch.setattr(inv, "run_evidence", lambda *_: pytest.fail("ran tests"))
    monkeypatch.setattr(inv, "proof_tests", lambda inventory: ["t::a", "t::gone"])
    if missing:
        with pytest.raises(SystemExit, match="1 linked IDs do not collect"):
            m.main("REF", collect=True)
    else:
        m.main("REF", collect=True)
    assert path.read_bytes() == before


def test_uncollected_names_ids_pytest_does_not_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[Any] = []

    def run(command: list[str], **_: Any) -> Any:
        seen.append(command)
        out = "a.py::t1\na.py::t2[x-spent Hit Dice]\n\n2 tests\n"
        return type("Done", (), {"stdout": out})

    monkeypatch.setattr(m.subprocess, "run", run)
    tests = ["a.py::t1", "a.py::t2[x-spent Hit Dice]", "a.py::t2[y]", "b.py::t"]
    assert m.uncollected(tests) == ["a.py::t2[y]", "b.py::t"]
    assert seen[0][-2:] == ["a.py", "b.py"] and "--collect-only" in seen[0]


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
