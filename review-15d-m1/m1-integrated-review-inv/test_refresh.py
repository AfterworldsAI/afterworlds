"""Self-test of the placeholder pins, the version move, the data against
BASE's inventory, the drafts gate, the added profile step and the wiring.
No collection and no write.

    venv/Scripts/python.exe -m pytest -q --no-cov -p no:cacheprovider \
        review-15d-m1/m1-integrated-review-inv/test_refresh.py
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from afterworlds.pipeline.rpg import capability, disclosure, spatial_turn

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("ir_refresh", HERE / "refresh.py")
assert _spec and _spec.loader
rf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rf)
d = rf.d

#: BASE's full id, from git (never typed): the refusal forms are checked on it
#: while the reviewed commit is a placeholder.
BASE_ID = rf.ev._git("rev-parse", "--verify", f"{d.BASE}^{{commit}}").strip()
CHANGED = "tests/pipeline/orchestrator/test_falls_c24_turn.py"  # linked at BASE
NEW = "tests/pipeline/rpg/test_m1_combat30.py"  # absent at BASE


@pytest.fixture(scope="module")
def base() -> dict[str, Any]:
    path = rf.inv.INVENTORY_PATH.relative_to(rf.REPO).as_posix()
    return dict(json.loads(rf.ev._show(path)))


def _rows(base: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in base["rows"]}


# --- the placeholder --------------------------------------------------------
def test_the_placeholder_fails_closed_and_is_a_draft() -> None:
    """No link yet: every mode refuses at the pins, and the draft says why.
    Once a link is written, the draft must go with it (and the reverse)."""
    text = rf.rc.README.read_text(encoding="utf-8")
    linked = rf.rc.PERMALINK in text
    assert any("placeholder" in x for x in d.DRAFTS) is not linked
    if not linked:
        with pytest.raises(SystemExit, match="found 1 and 0"):
            rf.rc.reviewed_commit()
        with pytest.raises(SystemExit, match="found 1 and 0"):
            rf.rc.translate()
        return
    # The bound check: every pinned file on disk is its blob at the commit
    # (a file edited after review fails here until re-read at a new commit).
    paths = sorted({*d.REVIEWED_FILES, rf.m.AC1_JSON})
    assert rf.rc.blobs(paths) == rf.rc.pins(rf.rc.reviewed_at(), paths)


def test_the_readme_is_this_folders() -> None:
    assert rf.rc.README == HERE / "README.md"
    for source in sorted(HERE.glob("*.py")):  # no Python file holds an id
        assert not re.search(r"\b[0-9a-f]{40}\b", source.read_text("utf-8")), source


_LINE = f"{rf.rc.MARKER} <{rf.rc.PERMALINK}{{}}>"


@pytest.mark.parametrize(
    ("text", "why"),
    [
        (f"{rf.rc.MARKER} pending", "found 1 and 0"),
        (_LINE + "\n" + _LINE, "found 2 and 2"),
        (f"{rf.rc.MARKER} <{rf.rc.PERMALINK}{{}}> (old)", "is not"),
    ],
)
def test_a_missing_duplicate_or_malformed_link_fails_closed(
    text: str, why: str
) -> None:
    with pytest.raises(SystemExit, match=re.escape(why)):
        rf.rc.reviewed_commit(text.replace("{}", BASE_ID))


def test_a_well_formed_link_is_read_verbatim() -> None:
    assert rf.rc.reviewed_commit(_LINE.format(BASE_ID)) == rf.rc.PERMALINK + BASE_ID


@pytest.mark.parametrize(
    "revision", [BASE_ID[:8], BASE_ID.upper(), "HEAD", "0" * len(BASE_ID)]
)
def test_only_an_exact_known_commit_is_a_reference(revision: str) -> None:
    with pytest.raises(SystemExit, match="REVIEWED_COMMIT's id"):
        rf.rc.pins(rf.rc.reviewed_at(rf.rc.PERMALINK + revision), [CHANGED])


def test_a_file_new_since_base_is_absent_from_it() -> None:
    with pytest.raises(SystemExit, match=f"absent from {BASE_ID}.*{NEW}"):
        rf.rc.pins(BASE_ID, [CHANGED, NEW])


def test_a_changed_file_is_rejected_against_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real git: the working blob of a changed linked file is not BASE's, so
    detection reports it unreviewed, and the catalogue (moved since BASE)
    as not the one reviewed there."""
    reference = rf.rc.PERMALINK + BASE_ID
    monkeypatch.setattr(rf.rc, "reviewed_commit", lambda text=None: reference)
    monkeypatch.setattr(d, "REVIEWED_FILES", {CHANGED: "read"})
    monkeypatch.setattr(d, "DRAFTS", ())
    blob = rf.rc.blobs([CHANGED])[CHANGED]
    assert rf.rc.pins(BASE_ID, [CHANGED])[CHANGED] != blob
    pending = rf.rc.detect({f"{CHANGED}::test_x"}, set())
    assert f"{rf.rc.SAID}{CHANGED} (now blob {blob})" in pending
    assert d.AC1_CATALOGUE_REVIEWED is not None
    assert any(
        p.startswith(f"the AC1 catalogue is not the one reviewed at {reference}")
        for p in pending
    ), pending


def test_every_draft_is_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rf.rr, "_detect", lambda linked, collected: [])
    monkeypatch.setattr(rf.rc, "translate", lambda: {rf.m.AC1_JSON: "x"})
    monkeypatch.setattr(rf.rc, "reviewed_commit", lambda text=None: "r")
    assert rf.rc.detect(set(), set()) == [f"draft: {x}" for x in d.DRAFTS]
    # Only the reviewed commit is still a draft.
    assert [x.split(" ")[0] for x in d.DRAFTS] in ([], ["README's"])


# --- the version move -------------------------------------------------------
def test_the_header_and_exclusion_are_the_codes() -> None:
    """Fails if capability.py (integration-owned) moves again."""
    (_, a1), (_, m1) = (
        d.HEADER_CHANGE["adapter_version"],
        d.HEADER_CHANGE["manifest_version"],
    )
    assert (a1, m1) == (capability.ADAPTER_VERSION, capability.MANIFEST_VERSION)
    was, now = d.EXCLUSION_CHANGE
    assert now in capability.EXCLUSIONS and was not in capability.EXCLUSIONS
    assert was != now and d.GENERATED_MOVED == {} and d.INPUTS_GAINED == {}


def _membership(base: dict[str, Any]) -> SimpleNamespace:
    """BASE's membership moved only as this batch's header and line move."""
    gen = dict(base["header"])
    gen.pop("retired")
    for k, (_, new) in d.HEADER_CHANGE.items():
        gen[k] = new
    was, now = d.EXCLUSION_CHANGE
    gen["exclusions"] = [now if x == was else x for x in gen["exclusions"]]
    keys = ("digest", "certificate_inputs")
    return SimpleNamespace(
        header=gen,
        rows={r["id"]: {k: r[k] for k in keys if k in r} for r in base["rows"]},
    )


def _held(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        r["id"]: (r.get("note"), (r.get("proof") or {}).get("tests"))
        for r in doc["rows"]
    }


def test_the_ac1_step_on_base_moves_only_the_reviewed_keys(
    base: dict[str, Any],
) -> None:
    """The chain's real AC1 step after ``record``, on the working catalogue
    (``AC1_CATALOGUE_REVIEWED``): the conditional-defense finding moves on
    its three rows, Burst's on the Sphinx's, and the Night Spirit row gains
    its open-increase control; nothing is pending, and ``own`` still applies."""
    result, _ = rf.rr.record(base, _membership(base))
    before = _held(result)
    old = json.loads(rf.ev._show(rf.m.AC1_JSON))["rows"]
    cat = json.loads((rf.REPO / rf.m.AC1_JSON).read_text("utf-8"))["rows"]
    _, pending = rf.ri.ac1(result, old, cat)
    after = _held(result)
    moved = {k for k in after if after[k] != before[k]}
    assert pending == [] and moved == {
        "feats.boon_of_the_night_spirit/shadowy_form",
        "monsters.half_dragon.half_dragon/half_dragon",
        "monsters.mages.archmage/archmage",
        "monsters.vampires.vampire_familiar/vampire_familiar",
        "monsters.sphinxes.sphinx_of_wonder/reactions",
    }
    for ident in moved:
        gained = set(after[ident][1]) - set(before[ident][1])
        lost = set(before[ident][1]) - set(after[ident][1])
        control = f"{rf.ri.A1}test_bypassing_the_open_increase_guard_is_reported"
        assert not lost and gained == ({control} if "night" in ident else set())
    assert "is a correct hold" in after["monsters.mages.archmage/archmage"][0]
    rf.ri.own(result)
    assert "Mind Blank is cast before combat" in next(
        r["note"]
        for r in result["rows"]
        if r["id"] == "monsters.mages.archmage/archmage"
    )


def test_base_profile_rows_hold_only_what_the_profile_plan_rewrites(
    base: dict[str, Any],
) -> None:
    """m1-profiles' plan replaces every profile row's proof and note: at BASE
    each must be its own earlier output, linking only its files, with no AC1
    sentence or later append it would silently drop."""
    files = set(rf.ev.pr.FILES)
    profiles = [r for r in base["rows"] if _profile(r)]
    assert len(profiles) == rf.ev.pr.PROFILES
    later = [
        r["id"]
        for r in profiles
        if not r["note"].startswith(rf.ev.pr.PRIOR)
        or re.search(r"\bAC1 |\bSince the ", r["note"])
        or not {t.partition("::")[0] for t in r["proof"]["tests"]} <= files
    ]
    # Two rows carry a later batch's clause; m1-profiles now carries both
    # (inv30 4a), so ``refresh.kept`` passes them: each BASE witness, taken
    # as still collecting, is linked again and each clause kept.
    assert later == [
        "monsters.invisible_stalker.invisible_stalker",
        "monsters.sphinxes.sphinx_of_wonder",
    ]
    # Every profile row, each BASE witness taken as still collecting (RETIRED
    # aside): the plan relinks it and keeps its clauses. The chain's real
    # collection settles the rest at --collect.
    rows = profiles
    collected = {t for r in rows for t in r["proof"]["tests"]} - d.RETIRED.keys()
    assert set(rf.ev.pr.FILES) <= rf.ev._wanted_files(base)
    planned = {
        r["id"]: {
            "note": rf.ev.pr.note(r),
            "proof": {"tests": rf.ev.pr.links(r, collected)},
        }
        for r in rows
    }
    rf.kept(base, planned, collected)
    # Control: the class note alone would drop the Sphinx's clause.
    sphinx = planned["monsters.sphinxes.sphinx_of_wonder"]
    with pytest.raises(SystemExit, match="Since the C27 Reaction resolution"):
        rf.kept(
            base,
            {"monsters.sphinxes.sphinx_of_wonder": {**sphinx, "note": "x"}},
            collected,
        )


def test_the_profile_plan_may_not_drop_base_evidence() -> None:
    row = {
        "id": "p",
        "note": "x. Since the M1 burst, adapter y: z.",
        "proof": {"tests": ["kept", "gone", "uncollected"]},
    }
    base = {"rows": [row]}

    def plan(note: str, tests: list[str]) -> dict[str, Any]:
        return {"p": {"note": note, "proof": {"tests": tests}}}

    ok = "new. Since the M1 burst, adapter y: z."
    rf.kept(base, plan(ok, ["kept", "gone"]), {"kept", "gone"})
    with pytest.raises(SystemExit, match="tests \\['gone'\\]"):
        rf.kept(base, plan(ok, ["kept"]), {"kept", "gone"})
    with pytest.raises(SystemExit, match="Since the M1 burst"):
        rf.kept(base, plan("new.", ["kept", "gone"]), {"kept", "gone"})


def test_the_version_move_keeps_every_row(base: dict[str, Any]) -> None:
    """``record`` on BASE's own inventory and a membership that moves only
    the header and the one line: every proof is rebound, nothing else."""
    membership = _membership(base)
    gen = membership.header
    result, moved = rf.rr.record(base, membership)
    assert moved == set()
    proofs = [r["proof"] for r in result["rows"] if r.get("proof")]
    assert proofs and all(
        p["adapter_version"] == gen["adapter_version"] for p in proofs
    )
    gen["exclusions"] = [*gen["exclusions"], "another line"]
    with pytest.raises(SystemExit, match="exclusions moved"):
        rf.rr.record(base, membership)


def test_the_copied_player_texts_are_the_codes() -> None:
    assert d.MOVE_REFUSED == spatial_turn.MOVE_REFUSED
    assert d.GENERIC == disclosure.GENERIC


# --- the data against BASE --------------------------------------------------
def _profile(row: dict[str, Any]) -> bool:
    return bool(row["kind"] == "creature" and row["component"] is None)


def test_every_edit_meets_the_chains_rules_at_base(base: dict[str, Any]) -> None:
    """What ``own``, ``retire`` and m1-profiles' ``plan`` would refuse, read
    off BASE's inventory without collection."""
    rows = _rows(base)
    linked = set(rf.inv.proof_tests(base))
    for ident, edits in d.RESTATE.items():
        assert rows[ident].get("proof"), ident
        for was, _ in edits:
            assert rows[ident]["note"].count(was) == 1, (ident, was[:50])
    for ident in (*d.APPENDS, *d.ADDED):
        assert rows[ident].get("proof"), ident
    for ident, tests in d.ADDED.items():
        assert set(tests) - set(rows[ident]["proof"]["tests"]), ident
    for ident in d.LINK:
        row = rows[ident]
        assert row["disposition"] == "open" and "proof" not in row and "note" not in row
    touched = {*d.RESTATE, *d.APPENDS, *d.ADDED, *d.LINK}
    assert not [i for i in touched if _profile(rows[i])]  # m1-profiles' rows
    assert set(d.RETIRED) <= linked
    # APPENDS with no ADDED rest on witnesses already linked at BASE.
    jelly = rows["monsters.ochre_jelly.ochre_jelly/reactions"]["proof"]["tests"]
    assert any("test_split_on_published_release.py::" in t for t in jelly)
    fall = rows["classes.barbarian.relentless_rage/relentless_rage"]["proof"]["tests"]
    assert any("test_relentless_fall_turn.py::" in t for t in fall)


def test_the_chains_own_step_applies_the_data_to_base(
    base: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real ``retire`` and ``own`` on a copy of BASE's inventory; then a
    sentence not held, and an ADDED on a row with no proof, are refused."""
    result = json.loads(json.dumps(base))
    fly = "magic_items.figurine_of_wondrous_power.giant_fly"
    assert rf.ci.retire(result, base) == {fly}
    touched = rf.ri.own(result)
    assert touched == {*d.RESTATE, *d.APPENDS, *d.ADDED, *d.LINK}
    after = _rows(result)
    assert all(_profile(after[i]) is False for i in touched)
    assert not set(d.RETIRED) & set(rf.inv.proof_tests(result))
    for ident, (note, tests) in d.LINK.items():
        assert after[ident]["note"] == note
        assert after[ident]["proof"]["tests"] == sorted(set(tests))
    ident = next(iter(d.RESTATE))
    monkeypatch.setattr(d, "RESTATE", {ident: [("not held anywhere", "x")]})
    with pytest.raises(SystemExit, match="not held once"):
        rf.ri.own(json.loads(json.dumps(base)))
    monkeypatch.setattr(d, "RESTATE", {})
    monkeypatch.setattr(d, "ADDED", {"glossary.ready/readied_reaction": ("t",)})
    with pytest.raises(SystemExit, match="holding no proof"):
        rf.ri.own(json.loads(json.dumps(base)))


def test_detection_names_are_disjoint_and_reviewed(base: dict[str, Any]) -> None:
    named = {t for ts in d.ADDED.values() for t in ts}
    named |= {t for _, ts in d.LINK.values() for t in ts}
    files = {t.partition("::")[0] for t in named}
    assert files <= d.REVIEWED_FILES.keys()  # every file this batch links
    assert not files & d.UNLINKED_FILES.keys()
    assert not named & d.UNLINKED_NODES.keys()
    assert (
        not {n.partition("::")[0] for n in d.UNLINKED_NODES} & d.UNLINKED_FILES.keys()
    )
    at_base = {t.partition("::")[0] for t in rf.inv.proof_tests(base)}
    assert not d.UNLINKED_FILES.keys() & at_base


# --- the added profile step and the wiring ----------------------------------
def test_collection_runs_once_per_file_set(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[frozenset[str]] = []

    def collect(files: frozenset[str]) -> set[str]:
        calls.append(files)
        return {"n"}

    monkeypatch.setattr(rf, "_collect", collect)
    monkeypatch.setattr(rf, "_collected", {})
    assert rf.collect(["a", "b"]) == rf.collect({"b", "a"}) == {"n"}
    assert calls == [frozenset({"a", "b"})]


def test_build_runs_the_profile_plan_after_the_chain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[str] = []
    header = {"adapter_version": "x"}
    monkeypatch.setattr(rf, "_build", lambda *a: ({"header": header}, {"row"}, ["p"]))
    monkeypatch.setattr(rf.ev, "_wanted_files", lambda base: {"f"})
    monkeypatch.setattr(rf, "collect", lambda files: {"node"})

    def step(name: str, out: Any) -> Any:
        def run(*_: Any) -> Any:
            seen.append(name)
            return out

        return run

    pr = SimpleNamespace(
        require_bound=step("bound", None),
        plan=step("plan", {"profile": {}}),
        apply=step("apply", {"applied": True}),
    )
    monkeypatch.setattr(rf.ev, "pr", pr)
    monkeypatch.setattr(rf, "kept", step("kept", None))
    assert rf.build({}, None, {}, {}) == ({"applied": True}, {"row", "profile"}, ["p"])
    assert seen == ["bound", "plan", "kept", "apply"]


def test_every_module_reads_this_batchs_data() -> None:
    assert rf.rc.d is rf.rr.d is rf.ci.d is rf.ri.d is rf.ev.d is d
    assert rf.ci.build is rf.build and rf.ev.collect is rf.collect
    assert rf.ci.CANDIDATE == HERE / "CANDIDATE-UNVERIFIED.txt"
    assert rf.ri.detect is rf.rc.detect and rf.ci.record is rf.rr.record
    assert d.BASE == "cb0f884b" and d.cd is d.cv
    # BASE's controls kept, one added (night_spirit's open-increase control).
    added = set(d.AC1_CONTROLS) - set(d.cv.AC1_CONTROLS)
    assert added == {"test_bypassing_the_open_increase_guard_is_reported"}
    assert all(d.AC1_CONTROLS[k] == v for k, v in d.cv.AC1_CONTROLS.items())
    # The one authorized --candidate (26 Dec) left its marker: it must stamp
    # the working inventory exactly, or there must be no candidate at all.
    marker = HERE / "CANDIDATE-UNVERIFIED.txt"
    if marker.exists():
        text = rf.inv.INVENTORY_PATH.read_text("utf-8")
        assert marker.read_text("utf-8") == rf._stamp(text)
