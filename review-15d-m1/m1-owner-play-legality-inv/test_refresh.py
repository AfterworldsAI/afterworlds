"""Self-test of the reviewed-commit pins, the drafts gate, the version move, the
data and the inherited profile step against BASE's inventory, and the
wiring. No collection and no write.

    venv/Scripts/python.exe -m pytest -q --no-cov -p no:cacheprovider \
        review-15d-m1/m1-owner-play-legality-inv/test_refresh.py
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from afterworlds.pipeline.rpg import capability

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("opl_refresh", HERE / "refresh.py")
assert _spec and _spec.loader
rf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rf)
d = rf.d

#: BASE's full id, from git (never typed): the refusal forms are checked on it
#: while the reviewed commit is a placeholder.
BASE_ID = rf.ev._git("rev-parse", "--verify", f"{d.BASE}^{{commit}}").strip()
NEW = "tests/pipeline/rpg/test_m1_open_maximum.py"  # absent at BASE


@pytest.fixture(scope="module")
def base() -> dict[str, Any]:
    path = rf.inv.INVENTORY_PATH.relative_to(rf.REPO).as_posix()
    return dict(json.loads(rf.ev._show(path)))


def _rows(base: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in base["rows"]}


# --- the placeholder and the pins --------------------------------------------
def test_the_placeholder_fails_closed_and_is_a_draft() -> None:
    """No link yet: every mode refuses at the pins, and the draft says why.
    Once a link is written, the draft must go with it (and the reverse)."""
    text = rf.rc.README.read_text(encoding="utf-8")
    linked = rf.rc.PERMALINK in text
    assert any(x.startswith("README's") for x in d.DRAFTS) is not linked
    if not linked:
        with pytest.raises(SystemExit, match="found 1 and 0"):
            rf.rc.reviewed_commit()
        with pytest.raises(SystemExit, match="found 1 and 0"):
            rf.rc.translate()
        return
    paths = sorted({*d.REVIEWED_FILES, rf.m.AC1_JSON})
    assert rf.rc.blobs(paths) == rf.rc.pins(rf.rc.reviewed_at(), paths)


def test_the_readme_is_this_folders_and_no_file_holds_an_id() -> None:
    assert rf.rc.README == HERE / "README.md"
    for source in sorted(HERE.glob("*.py")):  # the README's link is the one id
        text = source.read_text("utf-8")
        assert not re.search(r"\b[0-9a-f]{40}\b", text), source
    assert rf.rc.PERMALINK not in (HERE / "legalinv.py").read_text("utf-8")


def test_a_file_new_since_base_is_absent_from_it() -> None:
    with pytest.raises(SystemExit, match=f"absent from {BASE_ID}.*{NEW}"):
        rf.rc.pins(BASE_ID, [NEW])


def test_a_draft_is_pending_and_none_remain(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bound at the reviewed commit, no draft remains; the gate still holds
    any draft added back."""
    assert d.DRAFTS == ()
    monkeypatch.setattr(rf.rr, "_detect", lambda linked, collected: [])
    monkeypatch.setattr(rf.rc, "translate", lambda: {rf.m.AC1_JSON: "x"})
    monkeypatch.setattr(rf.rc, "reviewed_commit", lambda text=None: "r")
    monkeypatch.setattr(d, "DRAFTS", ("unsettled",))
    assert rf.rc.detect(set(), set()) == ["draft: unsettled"]


# --- the version (integration-owned) -----------------------------------------
def test_the_header_move_is_the_codes(base: dict[str, Any]) -> None:
    """Fails if capability.py (integration-owned) moves again: HEADER_CHANGE
    names exactly the versions that differ from BASE's, and the exclusion
    line is unmoved."""
    header = base["header"]
    code = {
        "adapter_version": capability.ADAPTER_VERSION,
        "manifest_version": capability.MANIFEST_VERSION,
    }
    moved = {k: (header[k], v) for k, v in code.items() if header[k] != v}
    assert moved == d.HEADER_CHANGE and moved
    assert d.ADAPTER == capability.ADAPTER_VERSION in d.SINCE
    was, now = d.EXCLUSION_CHANGE
    assert was == now and header["exclusions"].count(was) == 1
    assert header["exclusions"] == list(capability.EXCLUSIONS)


def _membership(base: dict[str, Any]) -> SimpleNamespace:
    """BASE's membership moved only as this batch's header moves."""
    gen = dict(base["header"])
    gen.pop("retired")
    for k, (_, new) in d.HEADER_CHANGE.items():
        gen[k] = new
    keys = ("digest", "certificate_inputs")
    return SimpleNamespace(
        header=gen,
        rows={r["id"]: {k: r[k] for k in keys if k in r} for r in base["rows"]},
    )


def test_the_version_move_rebinds_every_proof_and_nothing_else(
    base: dict[str, Any],
) -> None:
    """``record`` on BASE's inventory and a membership moved only by the
    header: every proof is rebound, no row moves; another move is refused,
    and so is none (the stale control would refuse it later anyway)."""
    membership = _membership(base)
    result, moved = rf.rr.record(base, membership)
    assert moved == set()
    proofs = [r["proof"] for r in result["rows"] if r.get("proof")]
    assert proofs and all(
        p["adapter_version"] == capability.ADAPTER_VERSION for p in proofs
    )
    assert [r["id"] for r in result["rows"]] == [r["id"] for r in base["rows"]]
    membership.header["manifest_version"] = "15b-manifest-next"
    with pytest.raises(SystemExit, match="the header moved"):
        rf.rr.record(base, membership)
    unmoved = _membership(base)
    unmoved.header.update({k: was for k, (was, _) in d.HEADER_CHANGE.items()})
    with pytest.raises(SystemExit, match="the header moved"):
        rf.rr.record(base, unmoved)


# --- the data against BASE ---------------------------------------------------
def _profile(row: dict[str, Any]) -> bool:
    return bool(row["kind"] == "creature" and row["component"] is None)


def test_every_edit_meets_the_chains_rules_at_base(base: dict[str, Any]) -> None:
    rows = _rows(base)
    for ident, edits in d.RESTATE.items():
        assert rows[ident].get("proof"), ident
        for was, now in edits:
            assert rows[ident]["note"].count(was) == 1, (ident, was[:50])
            assert now not in rows[ident]["note"], ident
    for ident, text in d.APPENDS.items():
        assert rows[ident].get("proof") and text not in rows[ident]["note"], ident
    for ident, tests in d.ADDED.items():
        assert set(tests) - set(rows[ident]["proof"]["tests"]) == set(tests), ident
    for ident in d.LINK:
        row = rows[ident]
        assert row["disposition"] == "open" and "proof" not in row and "note" not in row
    touched = {*d.RESTATE, *d.APPENDS, *d.ADDED, *d.LINK}
    assert not [i for i in touched if _profile(rows[i])]  # m1-profiles' rows
    assert d.RETIRED == {} and d.GENERATED_MOVED == {} == d.INPUTS_GAINED


def test_the_chains_own_step_applies_the_data_to_base(
    base: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real ``retire`` and ``own`` on a copy of BASE's inventory; then a
    sentence not held is refused."""
    result = json.loads(json.dumps(base))
    assert rf.ci.retire(result, base) == set()
    touched = rf.ri.own(result)
    assert touched == {*d.RESTATE, *d.APPENDS, *d.ADDED, *d.LINK}
    after, before = _rows(result), _rows(base)
    for ident, (note, tests) in d.LINK.items():
        assert after[ident]["note"] == note
        assert after[ident]["proof"]["tests"] == sorted(set(tests))
        assert after[ident]["disposition"] == "open"
    for ident, tests in d.ADDED.items():
        kept = set(before[ident]["proof"]["tests"])
        assert set(after[ident]["proof"]["tests"]) == kept | set(tests), ident
    door = after["glossary.ready/readied_reaction"]["note"]
    assert "Open: the manifest still lists" in door and door.endswith(d._DOORS)
    adjust = after["character_creation.create_your_character/adjust_scores"]["note"]
    assert "a stored maximum reads low" not in adjust
    assert adjust.endswith("Not playable: M1 closes no row.")
    ident = next(iter(d.RESTATE))
    monkeypatch.setattr(d, "RESTATE", {ident: [("not held anywhere", "x")]})
    with pytest.raises(SystemExit, match="not held once"):
        rf.ri.own(json.loads(json.dumps(base)))


def test_detection_names_are_disjoint_and_reviewed(base: dict[str, Any]) -> None:
    named = {t for ts in d.ADDED.values() for t in ts}
    named |= {t for _, ts in d.LINK.values() for t in ts}
    files = {t.partition("::")[0] for t in named}
    assert files <= d.REVIEWED_FILES.keys()
    assert not named & d.UNLINKED_NODES.keys()
    assert {n.partition("::")[0] for n in d.UNLINKED_NODES} <= files
    # Every reviewed file is linked here or at BASE (the chain refuses a
    # REVIEWED entry for a file it does not see changed and linked).
    at_base = {t.partition("::")[0] for t in rf.inv.proof_tests(base)}
    assert set(d.REVIEWED_FILES) <= files | at_base
    assert len(named) == len(set(named))


def test_the_cited_sources_say_what_the_notes_quote() -> None:
    src = rf.REPO / "docs/sources/community/dnd-5e-srd-markdown"
    feats = (src / "feats.md").read_text("utf-8").splitlines()
    assert feats[12].startswith("_Prerequisite._ To take a feat, you must meet")
    assert feats[16].startswith("_Repeatable._ A feat can be taken only once")
    assert "different spell list each time" in feats[42]
    assert "Level 4+, Strength or Dexterity 13+" in feats[70]
    assert "can't increase an ability score above 20" in feats[64]
    assert feats[116].endswith("to a maximum of 30.")
    making = (src / "character-creation.md").read_text("utf-8").splitlines()
    assert "Hit Point maximum increases by 1 for each level" in making[809]
    play = (src / "playing-the-game.md").read_text("utf-8").splitlines()
    assert play[1218].startswith("_Massive Damage._")
    assert play[1238].startswith("**Damage at 0 Hit Points.**")


def test_the_ac1_step_on_base_adds_only_the_new_control(
    base: dict[str, Any],
) -> None:
    """The chain's real AC1 step after ``record``, on the working catalogue:
    only the Night Spirit row moves, gaining the open-maximum control, and
    nothing is pending."""

    def held(doc: dict[str, Any]) -> dict[str, tuple[str, frozenset[str]]]:
        return {
            r["id"]: (
                r.get("note", ""),
                frozenset((r.get("proof") or {}).get("tests") or ()),
            )
            for r in doc["rows"]
        }

    result, _ = rf.rr.record(base, _membership(base))
    before = held(result)
    old = json.loads(rf.ev._show(rf.m.AC1_JSON))["rows"]
    cat = json.loads((rf.REPO / rf.m.AC1_JSON).read_text("utf-8"))["rows"]
    _, pending = rf.ri.ac1(result, old, cat)
    after = held(result)
    moved = {k for k in after if after[k] != before[k]}
    night = "feats.boon_of_the_night_spirit/shadowy_form"
    assert pending == [] and moved == {night}
    control = f"{rf.ri.A1}test_bypassing_the_open_maximum_guard_is_reported"
    assert after[night][1] - before[night][1] == {control}
    assert before[night][1] <= after[night][1]
    assert after[night][0] == before[night][0]


def test_the_profile_plan_restates_only_the_tag_and_drops_nothing(
    base: dict[str, Any],
) -> None:
    """The inherited m1-profiles step on BASE: its tag reads the code's
    adapter, so each of the 336 notes changes only there, and ``kept`` finds
    no BASE witness or later clause dropped (each witness taken as still
    collecting; the real collection settles the rest at --collect)."""
    pr = rf.ev.pr
    assert f"(adapter {capability.ADAPTER_VERSION})" in pr.TAG
    rows = [r for r in base["rows"] if _profile(r)]
    assert len(rows) == pr.PROFILES
    collected = {t for r in rows for t in r["proof"]["tests"]}
    planned = {
        r["id"]: {"note": pr.note(r), "proof": {"tests": pr.links(r, collected)}}
        for r in rows
    }
    rf.ir.kept(base, planned, collected)
    old_tag = f"(adapter {d.iv.ADAPTER})"
    for r in rows:
        new = planned[r["id"]]["note"]
        assert new == r["note"].replace(old_tag, f"(adapter {d.ADAPTER})"), r["id"]
        assert set(planned[r["id"]]["proof"]["tests"]) == set(r["proof"]["tests"])


# --- the wiring ----------------------------------------------------------------
def test_every_module_reads_this_batchs_data() -> None:
    assert rf.ir.d is rf.rc.d is rf.rr.d is rf.ci.d is rf.ri.d is rf.ev.d is d
    assert rf.rc.README == HERE / "README.md"
    assert rf.ci.build is rf.ir.build and rf.ev.collect is rf.ir.collect
    assert rf.ri.detect is rf.rc.detect and rf.ci.record is rf.rr.record
    assert rf.ci.CANDIDATE == HERE / "CANDIDATE-UNVERIFIED.txt"
    assert rf.ci._stamp is rf._stamp and "m1-owner-play-legality-inv" in rf._stamp("")
    assert d.BASE == "08caa06a" and d.cd is d.iv
    assert d.iv.AC1_LINK.keys() <= rf.ri.prev.AC1_LINK.keys()
    # BASE's controls kept, one added (night_spirit's open-maximum control).
    added = set(d.AC1_CONTROLS) - set(d.iv.AC1_CONTROLS)
    assert added == {"test_bypassing_the_open_maximum_guard_is_reported"}
    assert all(d.AC1_CONTROLS[k] == v for k, v in d.iv.AC1_CONTROLS.items())
    assert d.AC1_LINK == {} and d.AC1_CATALOGUE_REVIEWED
    # An authorized --candidate leaves its marker: it must stamp the working
    # inventory exactly, or there is no candidate at all.
    marker = HERE / "CANDIDATE-UNVERIFIED.txt"
    if marker.exists():
        text = rf.inv.INVENTORY_PATH.read_text("utf-8")
        assert marker.read_text("utf-8") == rf._stamp(text)
