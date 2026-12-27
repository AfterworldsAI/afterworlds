"""CRD Issue 15d (#231) — the SRD source-to-play inventory and its CI contract.

The first test *is* the development CI check: the checked-in inventory must
equal what the committed effective successor and the pinned source generate,
with every claim's linked proof run and passing. The rest are reconciliation
figures from the issue and negative controls, each driven through
:func:`srd_inventory.check` (or the script that calls it): a mutation that
must turn a passing inventory into a failing one.
"""

from __future__ import annotations

import copy
import json
import os
import runpy
import subprocess
import sys
from collections import Counter
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from afterworlds.pipeline.rpg import srd_inventory as inv
from afterworlds.pipeline.rpg.capability import (
    MANIFEST,
    CapabilityStatus,
    Operation,
)

PASSED, SKIPPED, FAILED, ABSENT = (
    inv.Evidence.PASSED,
    inv.Evidence.SKIPPED,
    inv.Evidence.FAILED,
    inv.Evidence.ABSENT,
)
#: A stand-in play test for negative controls that are not about evidence;
#: each control supplies its outcome explicitly.
PLAY = "tests/pipeline/rpg/test_order_check_bonus.py::test_play[x]"
CLIMB = "glossary.climbing/difficult_climb"
TOOLS = "equipment.tools.alchemists_supplies/alchemists_supplies"
S1 = "ffcb9a48-901a-5fe7-9e80-9054b05a9097"


@cache
def _membership() -> inv.Membership:
    return inv.generate_membership()


@cache
def _checked_in() -> dict[str, Any]:
    return inv.load_inventory()


def _inventory() -> dict[str, Any]:
    return copy.deepcopy(_checked_in())


def _row(inventory: dict[str, Any], ident: str) -> dict[str, Any]:
    return next(r for r in inventory["rows"] if r["id"] == ident)


def _check(
    inventory: dict[str, Any],
    approvals: list[dict[str, Any]] | None = None,
    *,
    evidence: dict[str, inv.Evidence] | None = None,
    baseline: dict[str, Any] | None = None,
    release: bool = False,
    membership: inv.Membership | None = None,
) -> inv.Report:
    """The check against the checked-in inventory as baseline, with the
    checked-in proofs passing (the development test runs them for real)."""
    passing = {t: PASSED for t in inv.proof_tests(_checked_in())}
    return inv.check(
        inventory,
        membership or _membership(),
        approvals if approvals is not None else [],
        evidence={**passing, **(evidence or {})},
        baseline=baseline if baseline is not None else _checked_in(),
        release=release,
    )


def _claim(
    inventory: dict[str, Any], ident: str, disposition: str, **proof: Any
) -> dict[str, Any]:
    """Set *ident* to *disposition* with a complete proof and a transition
    from the baseline's ``open``; *proof* overrides proof fields."""
    header = _membership().header
    row = _row(inventory, ident)
    row["disposition"] = disposition
    row["transition"] = {"from": "open", "to": disposition, "reason": "test"}
    row["proof"] = {
        **{k: header[k] for k in inv._PROOF_BINDING},
        "override_set_uuid": header["override_set_uuid"],
        "digest": row["digest"],
        "tests": [PLAY],
        "options": row["options"],
        **proof,
    }
    return row


# ---------------------------------------------------------------------------
# The CI contract
# ---------------------------------------------------------------------------


def test_the_checked_in_inventory_passes_the_development_check() -> None:
    """Runs every linked proof locally; CI runs this node once in its gate job
    over the same run's shard outcomes (:func:`inv.proof_evidence`)."""
    inventory = _inventory()
    evidence = inv.proof_evidence(inv.proof_tests(inventory))
    assert evidence and set(evidence.values()) == {PASSED}
    report = inv.check(
        inventory,
        _membership(),
        inv.load_approvals(),
        evidence=evidence,
        baseline=inv.load_baseline("HEAD"),
    )
    assert report.errors == []
    assert report.invalidated == []


def test_regeneration_reproduces_the_checked_in_bytes() -> None:
    """Generation is deterministic and keeps every reviewed field."""
    regenerated = inv.serialize_inventory(inv.merge(_membership(), _checked_in()))
    assert regenerated == inv.INVENTORY_PATH.read_text(encoding="utf-8")


def test_the_release_check_fails_while_any_row_is_open() -> None:
    report = _check(_inventory(), inv.load_approvals(), release=True)
    assert any(e.startswith("release check:") for e in report.errors)
    assert len(report.open_rows) == len(_membership().rows)


def test_check_and_report_require_a_baseline() -> None:
    sys_argv = sys.argv
    sys.argv = ["srd_inventory.py", "check"]
    try:
        with pytest.raises(SystemExit) as caught:
            runpy.run_path(
                str(inv.REPO_ROOT / "scripts/srd_inventory.py"), run_name="__main__"
            )
    finally:
        sys.argv = sys_argv
    assert caught.value.code == 2


# ---------------------------------------------------------------------------
# Reconciliation to the issue's independently counted baseline
# ---------------------------------------------------------------------------


def test_the_inventory_covers_every_accepted_record_and_component() -> None:
    header, rows = _membership().header, _membership().rows
    assert header["oracle_sha256"] == (
        "sha256:919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b"
    )
    assert header["projection_uuid"] == "25e1654b-2db5-5d8a-b340-f0a060407f29"
    assert header["representation_schema"] == "5d-representation-schema-39"
    assert (header["records"], header["components"]) == (1847, 3956)
    records = [r for r in rows.values() if r["component"] is None]
    assert (len(records), len(rows) - len(records)) == (1847, 3956)
    for row in rows.values():
        assert row["anchor"]["source"].split(":")[0].endswith(".md")


def test_a_multi_span_row_keeps_every_source_location() -> None:
    """The anchor is the earliest span; ``sources`` keeps all of them, so a
    row drawing on several sections or files shows its whole membership."""
    rows = _membership().rows
    actions = rows["animals.allosaurus/actions"]
    assert actions["anchor"]["source"] == "animals.md:65"
    assert actions["sources"][0] == "animals.md:65"
    assert {s.split(":")[0] for s in actions["sources"]} == {
        "animals.md",
        "monsters.md",
    }
    for row in rows.values():
        if row["component"] is not None:
            assert row["anchor"]["source"] == row["sources"][0]


def test_every_release_source_unit_has_a_disposition() -> None:
    """Each unit of the release's source files reaches a row through an
    accepted span, or carries an accepted 5d review disposition."""
    source = _membership().header["source_units"]
    excluded = sum(source["excluded_by_accepted_review"].values())
    assert (source["spanned"], excluded, source["supporting_only"]) == (9961, 450, 53)
    assert source["total"] == 9961 + 450 + 53


def test_a_source_unit_without_a_disposition_refuses_generation() -> None:
    payload = json.loads(
        inv._committed_oracle_path(
            _membership().header["package_uuid"],
            _membership().header["release_version"],
        ).read_bytes()
    )
    for unit in payload["review_units"]:
        unit["excluded_groups"] = []
    with pytest.raises(ValueError, match="source units with no disposition"):
        inv.generate_membership(payload)


def test_the_judgment_count_matches_the_issue() -> None:
    judged = [r for r in _membership().rows.values() if r.get("judgment")]
    assert (len(judged), len({r["record"] for r in judged})) == (240, 134)


def test_each_creature_entry_is_traceable_to_its_owning_component() -> None:
    rows = _membership().rows
    profiles = [
        r for r in rows.values() if r["kind"] == "creature" and r["component"] is None
    ]
    assert len(profiles) == 336
    owners = [r for r in rows.values() if "roster_admitted" in r]
    assert all(r["component"] is not None for r in owners)
    admitted = sum(len(r["roster_admitted"]) for r in owners)
    off = sum(len(r["roster_off"]) for r in owners)
    assert (admitted, admitted + off) == (390, 616)
    assert len({r["record"] for r in owners if r["roster_admitted"]}) == 278
    readings = Counter(r["initiative"] for r in profiles)
    assert readings == {
        "admitted": 324,
        "sunlight": 8,
        "unprinted": 4,
    }
    snake = rows["animals.constrictor_snake/actions"]
    assert (snake["roster_admitted"], snake["roster_off"]) == (["Bite"], ["Constrict"])


def test_certificate_inputs_are_labelled_and_never_credit_a_row() -> None:
    """The manifest join is a fingerprint dependency, held and
    supplement-bound operations marked; S1's authored component is not in the
    base binding and is listed in the header instead of being dropped."""
    statuses = [c.status for c in MANIFEST.values()]
    # CRD Issue 15d adds join_encounter, then rage, then rest.
    assert len(statuses) == 26
    assert statuses.count(CapabilityStatus.HELD) == 1
    assert MANIFEST[Operation.SAVING_THROW].status is CapabilityStatus.HELD
    rows, header = _membership().rows, _membership().header
    assert rows[CLIMB]["certificate_inputs"] == ["fixed_dc_check"]
    contest = f"contest (requires supplement {S1})"
    assert contest in rows["glossary.attack/attack_roll"]["certificate_inputs"]
    assert header["certificate_inputs_outside_binding"] == {
        "play.d20_tests/contest": [contest]
    }
    assert header["supplements"] == {"contest": S1}
    # A rule with no operation still has its row.
    assert rows["spells.fireball/effect"]["certificate_inputs"] == []
    assert rows["spells.fireball"]["anchor"]["source"] == "spells.md:2435"
    # Being a certificate input credits nothing: the row stays open.
    assert _row(_inventory(), CLIMB)["disposition"] == "open"


def test_the_supplement_identity_is_the_accepted_s1() -> None:
    from afterworlds.services.rules_authority.override_set import (
        override_set_identity,
    )
    from tests.services.dnd5e_state.builders import s1_entry

    assert inv.SUPPLEMENTS["contest"] == override_set_identity((s1_entry(),)) == S1


def test_every_priority_finding_is_an_open_milestone_1_row() -> None:
    """Open or guarded: a refusal protects play but does not close a row."""
    inventory = _inventory()
    for ident, finding in inv.PRIORITY_FINDINGS.items():
        row = _row(inventory, ident)
        assert row["milestone"] == "M1"
        assert row["disposition"] in ("open", "guarded_refusal")
        assert row["note"].startswith("priority finding: " + finding)
    guarded = {
        r["id"] for r in inventory["rows"] if r["disposition"] == "guarded_refusal"
    }
    # The two order bonuses (M1), then the Rage batch guarded at C19 and moved
    # onto the recorded C20, C21, C23, C24, then C25: executed where play reaches
    # it, refused precisely elsewhere, so none closes (review-15d-m1/
    # recording-c19/inventory/, review-15d-m1/recording-c20/inventory/
    # dispositions.py, review-15d-m1/recording-c21/inventory/c21_dispositions.py,
    # review-15d-m1/m1-contributors/inventory/m1_dispositions.py and
    # review-15d-m1/m1-combat-contributors/inventory/c24_dispositions.py).
    assert guarded == {
        "classes.cleric.divine_order/thaumaturge",
        "classes.druid.primal_order/magician",
        "classes.barbarian.unarmored_defense/unarmored_defense",
        *(
            f"classes.barbarian.rage/{c}"
            for c in (
                "rage",
                "duration",
                "strength_advantage",
                "damage_resistance",
                "rage_damage",
                "no_concentration_or_spells",
            )
        ),
        "classes.barbarian.persistent_rage/persistent_rage",
        "classes.barbarian.relentless_rage/relentless_rage",
        # Typed by C20 and guarded with it.
        "classes.barbarian.feral_instinct/feral_instinct",
        *(
            f"glossary.short_rest/{c}"
            for c in ("short_rest", "starting", "interruptions", "benefits")
        ),
        *(
            f"glossary.long_rest/{c}"
            for c in (
                "long_rest",
                "starting",
                "interruptions",
                "resuming",
                "benefits",
                "frequency",
            )
        ),
        "character_origins.elf/trance",
        "character_origins.human/resourceful",
        "play.d20_tests/only_one_heroic_inspiration",
        # Guarded on C21; partial and held C21 rows stay open.
        "classes.barbarian.danger_sense/danger_sense",
        "monsters.zombies.zombie/traits",
        "monsters.zombies.ogre_zombie/traits",
        "monsters.oni.oni/traits",
        "classes.warlock.fiend_patron.dark_ones_own_luck/dark_ones_own_luck",
        "classes.ranger.hunter.defensive_tactics/defensive_tactics",
        # Guarded on C23 (review-15d-m1/m1-contributors/inventory/): the M1
        # priority findings, the AC1 contributors refused or executed by name,
        # and every creature profile's Initiative. Partial rows stay open.
        "character_origins.dwarf/dwarven_resilience",
        "character_origins.goliath/giant_ancestry",
        "character_origins.halfling/luck",
        "character_origins.orc/relentless_endurance",
        "classes.fighter.champion.remarkable_athlete/remarkable_athlete",
        "classes.fighter.champion.survivor/heroic_rally",
        "classes.monk.slow_fall/slow_fall",
        "classes.monk.unarmored_defense/unarmored_defense",
        "classes.rogue.sneak_attack/sneak_attack",
        "classes.rogue.stroke_of_luck/stroke_of_luck",
        "classes.rogue.thief.thiefs_reflexes/thiefs_reflexes",
        "feats.boon_of_the_night_spirit/shadowy_form",
        "glossary.falling/fall_damage",
        "magic_items.ring_of_feather_falling/ring_of_feather_falling",
        "character_origins.dragonborn/damage_resistance",
        "character_origins.elf/fey_ancestry",
        "character_origins.gnome/gnomish_cunning",
        "character_origins.goliath/large_form",
        "character_origins.goliath/powerful_build",
        "character_origins.halfling/brave",
        "classes.barbarian.indomitable_might/indomitable_might",
        "classes.barbarian.path_of_the_berserker.mindless_rage/mindless_rage",
        "classes.barbarian.path_of_the_berserker.retaliation/retaliation",
        "classes.bard.college_of_lore.cutting_words/cutting_words",
        "classes.bard.college_of_lore.peerless_skill/peerless_skill",
        "classes.bard.countercharm/countercharm",
        "classes.bard.jack_of_all_trades/jack_of_all_trades",
        "classes.cleric.blessed_strikes/divine_strike",
        "classes.druid.circle_of_the_land.natures_ward/natures_ward",
        "classes.druid.elemental_fury/primal_strike",
        "classes.fighter.champion.improved_critical/improved_critical",
        "classes.fighter.indomitable/indomitable",
        "classes.fighter.studied_attacks/studied_attacks",
        "classes.fighter.tactical_mind/tactical_mind",
        "classes.monk.deflect_attacks/deflect_attacks",
        "classes.monk.disciplined_survivor/disciplined_survivor",
        "classes.monk.evasion/evasion",
        "classes.paladin.aura_of_courage/aura_of_courage",
        "classes.paladin.radiant_strikes/radiant_strikes",
        "classes.ranger.hunter.superior_hunters_defense/superior_hunters_defense",
        "classes.rogue.elusive/elusive",
        "classes.rogue.evasion/evasion",
        "classes.rogue.reliable_talent/reliable_talent",
        "classes.rogue.uncanny_dodge/uncanny_dodge",
        "classes.sorcerer.draconic_sorcery.elemental_affinity/elemental_affinity",
        "classes.warlock.fiend_patron.dark_ones_blessing/dark_ones_blessing",
        # Guarded on C24 (review-15d-m1/m1-combat-contributors/inventory/).
        "classes.fighter.champion.heroic_warrior/heroic_warrior",
        "classes.warlock.fiend_patron.fiendish_resilience/fiendish_resilience",
        "feats.alert/initiative_proficiency",
        "feats.boon_of_combat_prowess/peerless_aim",
        "feats.boon_of_fate/improve_fate",
        "feats.boon_of_irresistible_offense/overwhelming_strike",
        "feats.grappler/attack_advantage",
        "monsters.parts_of_a_stat_block/initiative",
        # Guarded at M1 playtest readiness (review-15d-m1/m1-playtest-inventory/).
        "classes.paladin.oath_of_devotion.aura_of_devotion/aura_of_devotion",
        "classes.paladin.aura_of_protection/aura_of_protection",
        # Guarded on C25 (review-15d-m1/m1-c25-inventory/): the GameMaster's award.
        "play.d20_tests/gaining_heroic_inspiration",
        # Reopened on C26 (review-15d-m1/m1-styles-inventory/): Archery
        # (guarded on C24) and the Troll's traits (at M1 playtest readiness)
        # now execute where they apply, so each is open with a partial proof.
    }
    # Nothing in 15d is closed yet.
    assert not [r for r in inventory["rows"] if r["disposition"] in inv.CLOSED]


# ---------------------------------------------------------------------------
# Negative controls: membership
# ---------------------------------------------------------------------------


def test_a_missing_row_is_unmapped() -> None:
    inventory = _inventory()
    inventory["rows"] = [r for r in inventory["rows"] if r["id"] != CLIMB]
    errors = _check(inventory).errors
    assert f"unmapped identity {CLIMB}: generated but has no inventory row" in errors
    assert (
        f"{CLIMB}: removed relative to the accepted baseline without a reason" in errors
    )


def test_a_duplicate_row_fails() -> None:
    inventory = _inventory()
    inventory["rows"].append(copy.deepcopy(_row(inventory, CLIMB)))
    assert f"duplicate identity {CLIMB}" in _check(inventory).errors


def test_an_unexplained_removal_fails_and_a_retirement_explains_it() -> None:
    inventory = _inventory()
    gone = {**_row(inventory, CLIMB), "id": "glossary.retired/rule"}
    inventory["rows"].append(gone)
    assert any(
        "unexplained removal of glossary.retired/rule" in e
        for e in (_check(inventory).errors)
    )
    inventory["header"]["retired"] = [
        {"id": "glossary.retired/rule", "reason": "removed by successor C11"}
    ]
    assert not any("glossary.retired/rule" in e for e in _check(inventory).errors)


def test_retiring_a_live_identity_fails() -> None:
    inventory = _inventory()
    inventory["header"]["retired"] = [{"id": CLIMB, "reason": "wrong"}]
    assert f"{CLIMB} is retired but still in the accepted successor" in (
        _check(inventory).errors
    )


def test_a_stale_generated_field_fails() -> None:
    inventory = _inventory()
    _row(inventory, CLIMB)["anchor"] = {"source": "x.md:1", "heading": "x"}
    assert f"{CLIMB}: generated field anchor is stale; regenerate" in (
        _check(inventory).errors
    )


def test_a_stale_oracle_header_fails() -> None:
    inventory = _inventory()
    inventory["header"]["oracle_sha256"] = "0" * 64
    assert any(e.startswith("header oracle_sha256") for e in _check(inventory).errors)


def test_a_missing_owner_or_milestone_fails() -> None:
    inventory = _inventory()
    _row(inventory, CLIMB)["milestone"] = "M9"
    assert f"{CLIMB}: needs an owner and a milestone" in _check(inventory).errors


def test_an_unknown_disposition_fails() -> None:
    inventory = _inventory()
    _row(inventory, CLIMB)["disposition"] = "done"
    assert f"{CLIMB}: unknown disposition 'done'" in _check(inventory).errors


def test_the_generator_reads_the_accepted_artifact_not_the_inventory() -> None:
    """Membership is regenerated from the artifact: a component removed from
    it is an unexplained removal and one added is unmapped, against the
    unchanged checked-in inventory."""
    payload = json.loads(
        inv._committed_oracle_path(
            _membership().header["package_uuid"],
            _membership().header["release_version"],
        ).read_bytes()
    )
    rep = payload["representation"]
    record, component = CLIMB.split("/")
    # An unanchored clause cannot enter the inventory at all.
    orphan = copy.deepcopy(
        next(c for c in rep["components"] if c["record_key"] == record)
    )
    orphan["semantic_key"] = "orphan"
    with pytest.raises(ValueError, match="orphan has no source span"):
        inv.generate_membership(
            {
                **payload,
                "representation": {**rep, "components": [*rep["components"], orphan]},
            }
        )
    # Rekey the clause with its spans: the old identity disappears, a new
    # one appears.
    for c in rep["components"]:
        if (c["record_key"], c["semantic_key"]) == (record, component):
            c["semantic_key"] = "renamed_clause"
    for p in rep["prose_bindings"]:
        if (p["record_key"], p["component_key"]) == (record, component):
            p["component_key"] = "renamed_clause"
    for p in rep["provenance"]:
        if p["target_kind"] != "relationship" and p["target_key"][:2] == [
            record,
            component,
        ]:
            p["target_key"][1] = "renamed_clause"
    renamed = inv.generate_membership(payload)
    errors = _check(_inventory(), membership=renamed).errors
    assert any(f"unexplained removal of {CLIMB}" in e for e in errors)
    assert any(
        "unmapped identity glossary.climbing/renamed_clause" in e for e in errors
    )
    # Regenerating does not erase the removal: the unretired row is kept and
    # the check still fails on it (the scripted ``generate`` path).
    regenerated = inv.merge(renamed, _inventory())
    assert CLIMB in {r["id"] for r in regenerated["rows"]}
    errors = _check(regenerated, membership=renamed).errors
    assert f"unexplained removal of {CLIMB}: not in the accepted successor" in errors
    # Only a recorded reason lets regeneration drop it.
    prior = _inventory()
    prior["header"]["retired"] = [{"id": CLIMB, "reason": "rekeyed by the successor"}]
    regenerated = inv.merge(renamed, prior)
    assert CLIMB not in {r["id"] for r in regenerated["rows"]}
    assert not any(CLIMB in e for e in _check(regenerated, membership=renamed).errors)


def test_a_creature_entry_without_one_owner_refuses_generation() -> None:
    payload = json.loads(
        inv._committed_oracle_path(
            _membership().header["package_uuid"],
            _membership().header["release_version"],
        ).read_bytes()
    )
    for c in payload["representation"]["components"]:
        if (c["record_key"], c["semantic_key"]) == (
            "animals.constrictor_snake",
            "actions",
        ):
            for f in c["facts"]:
                if f.get("entry") == "Constrict":
                    f["entry"] = "Renamed"
    with pytest.raises(ValueError, match="constrictor_snake:Constrict has 0 owning"):
        inv.generate_membership(payload)


# ---------------------------------------------------------------------------
# Negative controls: transitions against the accepted baseline
# ---------------------------------------------------------------------------


def test_a_disposition_change_needs_a_recorded_transition() -> None:
    inventory = _inventory()
    row = _row(inventory, CLIMB)
    row["disposition"] = "proposed_gm_judged"
    message = (
        f"{CLIMB}: open -> proposed_gm_judged relative to the accepted baseline "
        "needs a recorded transition reason"
    )
    assert message in _check(inventory).errors
    row["transition"] = {"from": "open", "to": "proposed_gm_judged", "reason": ""}
    assert message in _check(inventory).errors
    row["transition"]["reason"] = "clause read as wholly GM-judged; batch 1"
    assert _check(inventory).ok


def test_downgrading_a_baseline_claim_needs_a_reason() -> None:
    """Regeneration keeps reviewed fields, but a reviewer setting a guarded
    row back to open (to silence its failing proof) is a recorded change."""
    inventory = _inventory()
    row = _row(inventory, "classes.cleric.divine_order/thaumaturge")
    row["disposition"] = "open"
    assert (
        "classes.cleric.divine_order/thaumaturge: guarded_refusal -> open relative "
        "to the accepted baseline needs a recorded transition reason"
    ) in _check(inventory).errors


def test_a_new_identity_starts_open_against_an_empty_baseline() -> None:
    """With no accepted inventory, every row compares against ``open``; the
    guarded rows carry their recorded transitions."""
    report = _check(_inventory(), baseline=copy.deepcopy(inv.EMPTY_BASELINE))
    assert report.ok
    inventory = _inventory()
    del _row(inventory, "classes.druid.primal_order/magician")["transition"]
    assert any(
        "magician: open -> guarded_refusal" in e
        for e in _check(inventory, baseline=copy.deepcopy(inv.EMPTY_BASELINE)).errors
    )


def test_a_baseline_retirement_cannot_be_erased() -> None:
    baseline = _inventory()
    baseline["header"]["retired"] = [{"id": "glossary.gone/x", "reason": "C11"}]
    inventory = _inventory()
    assert (
        "glossary.gone/x: the accepted baseline's retirement was removed or changed"
        in _check(inventory, baseline=baseline).errors
    )
    inventory["header"]["retired"] = [{"id": "glossary.gone/x", "reason": "C11"}]
    assert _check(inventory, baseline=baseline).ok


def test_the_baseline_is_read_from_git(tmp_path: Path) -> None:
    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "base without an inventory")
    assert inv.load_baseline("HEAD", tmp_path) == inv.EMPTY_BASELINE
    with pytest.raises(ValueError, match="not available"):
        inv.load_baseline("no-such-revision", tmp_path)
    assert inv.load_baseline("HEAD")["header"]["issue"] == "CRD Issue 15d (#231)"


# ---------------------------------------------------------------------------
# Negative controls: claims and their evidence
# ---------------------------------------------------------------------------


def test_a_playable_claim_without_proof_fails() -> None:
    inventory = _inventory()
    _claim(inventory, CLIMB, "playable")["proof"]["tests"] = []
    assert f"{CLIMB}: playable without linked proof" in _check(inventory).errors


@pytest.mark.parametrize("outcome", [ABSENT, SKIPPED, FAILED])
def test_a_claim_needs_passing_evidence(outcome: inv.Evidence) -> None:
    inventory = _inventory()
    _claim(inventory, CLIMB, "playable")
    assert _check(inventory, evidence={PLAY: PASSED}).ok
    errors = _check(inventory, evidence={PLAY: outcome}).errors
    assert errors == [f"{CLIMB}: proof {PLAY} is {outcome.value}"]
    # Evidence the run did not report is absent, never assumed.
    assert f"{CLIMB}: proof {PLAY} is absent" in _check(inventory).errors


def test_an_inventory_test_is_not_play_evidence() -> None:
    inventory = _inventory()
    own = f"{inv.INVENTORY_TESTS}::test_a_duplicate_row_fails"
    _claim(inventory, CLIMB, "playable", tests=[own])
    assert f"{CLIMB}: proof {own} is an inventory test, not play evidence" in (
        _check(inventory, evidence={own: PASSED}).errors
    )


@pytest.mark.parametrize(
    "key",
    [
        "package_uuid",
        "release_version",
        "projection_uuid",
        "adapter_version",
        "manifest_version",
    ],
)
def test_a_proof_bound_to_another_binding_fails(key: str) -> None:
    inventory = _inventory()
    _claim(inventory, CLIMB, "playable", **{key: "other"})
    assert f"{CLIMB}: proof is not bound to the current {key}" in (
        _check(inventory, evidence={PLAY: PASSED}).errors
    )


def test_a_proof_needs_the_applicable_override_set() -> None:
    """The base set for a base-certified rule; S1 for a rule only the contest
    reads; either where both read it; never S1 where no contest does."""
    header = _membership().header
    base = header["override_set_uuid"]
    rows = copy.deepcopy(_membership().rows)
    contest_only = f"contest (requires supplement {S1})"
    rows[CLIMB]["certificate_inputs"] = [contest_only]
    contested = inv.Membership(header, rows)

    def errors(override: str, membership: inv.Membership | None = None) -> list[str]:
        inventory = _inventory()
        _claim(inventory, CLIMB, "playable", override_set_uuid=override)
        if membership is not None:
            _row(inventory, CLIMB)["certificate_inputs"] = [contest_only]
        return _check(inventory, evidence={PLAY: PASSED}, membership=membership).errors

    assert errors(base) == []
    assert any("does not apply" in e for e in errors(S1))
    assert any("does not apply" in e for e in errors(base, contested))
    assert errors(S1, contested) == []
    assert any("does not apply" in e for e in errors("unsupported-override"))
    shared = "glossary.attack/attack_roll"
    for override in (base, S1):
        inventory = _inventory()
        _claim(inventory, shared, "playable", override_set_uuid=override)
        assert _check(inventory, evidence={PLAY: PASSED}).ok


def test_a_playable_claim_must_cover_every_named_option() -> None:
    inventory = _inventory()
    _claim(inventory, TOOLS, "playable", options=["identify_a_substance"])
    assert f"{TOOLS}: playable proof does not cover options ['start_a_fire']" in (
        _check(inventory, evidence={PLAY: PASSED}).errors
    )


def test_a_shared_family_proof_closes_rows_without_per_row_sign_off() -> None:
    """Ordinary proof sufficiency is Codex's review under #231, not a field
    the check demands: one passing family proof may back several rows."""
    inventory = _inventory()
    for ident in (CLIMB, "glossary.long_jump/low_obstacle"):
        _claim(inventory, ident, "playable")
    report = _check(inventory, evidence={PLAY: PASSED})
    assert report.ok
    assert CLIMB not in {r[0] for r in report.open_rows}


def test_evidence_runs_batch_the_file_arguments() -> None:
    """At v1 scale the linked files would exceed Windows' command line, so
    each run takes a bounded batch; the node IDs travel in a file."""
    files = [f"tests/pipeline/rpg/test_family_{n:04}.py" for n in range(2000)]
    batches = inv._batches(files)
    assert [f for b in batches for f in b] == files
    assert len(batches) > 1
    assert all(sum(len(f) + 1 for f in b) <= inv._ARGUMENT_BUDGET for b in batches)


def test_a_proven_claim_closes_its_row_until_its_evidence_changes() -> None:
    inventory = _inventory()
    _claim(inventory, CLIMB, "playable")
    report = _check(inventory, evidence={PLAY: PASSED})
    assert report.ok
    assert CLIMB not in {r[0] for r in report.open_rows}
    # The component's evidence changes under a successor: the claim is
    # listed as invalidated and the check fails until it is re-proven.
    membership = _membership()
    changed = copy.deepcopy(membership.rows)
    changed[CLIMB]["digest"] = "1" * 64
    _row(inventory, CLIMB)["digest"] = "1" * 64
    report = _check(
        inventory,
        evidence={PLAY: PASSED},
        membership=inv.Membership(membership.header, changed),
    )
    assert report.invalidated == [CLIMB]
    assert not report.ok


def test_a_guarded_refusal_needs_proof_and_stays_open() -> None:
    inventory = _inventory()
    row = _claim(inventory, CLIMB, "guarded_refusal")
    row["proof"]["tests"] = []
    assert f"{CLIMB}: guarded_refusal without linked proof" in _check(inventory).errors
    row["proof"]["tests"] = [PLAY]
    report = _check(inventory, evidence={PLAY: PASSED})
    assert report.ok
    assert (CLIMB, "guarded_refusal", "crd-15d", "M2") in report.open_rows


def test_an_approval_alone_does_not_close_a_gm_judged_row() -> None:
    """The reviewer's case: an approvals entry and no GM-route proof must not
    pass the release check."""
    inventory = _inventory()
    for row in inventory["rows"]:
        row["disposition"] = "gm_judged"
        row["transition"] = {"from": "open", "to": "gm_judged", "reason": "batch"}
        row.pop("proof", None)
    approvals = [
        {"id": r["id"], "disposition": "gm_judged", "digest": r["digest"]}
        for r in inventory["rows"]
    ]
    report = _check(
        inventory, approvals, release=True, baseline=copy.deepcopy(inv.EMPTY_BASELINE)
    )
    assert report.open_rows == []
    assert f"{CLIMB}: gm_judged without linked proof" in report.errors
    # With a passing, reviewed route proof (and its approval) it closes.
    single = _inventory()
    _claim(single, CLIMB, "gm_judged")
    approved = [
        {
            "id": CLIMB,
            "disposition": "gm_judged",
            "digest": _row(single, CLIMB)["digest"],
        }
    ]
    assert _check(single, approved, evidence={PLAY: PASSED}).ok
    assert f"{CLIMB}: gm_judged has no Owner approval for its digest" in (
        _check(single, evidence={PLAY: PASSED}).errors
    )
    stale = [{**approved[0], "digest": "2" * 64}]
    assert f"{CLIMB}: gm_judged has no Owner approval for its digest" in (
        _check(single, stale, evidence={PLAY: PASSED}).errors
    )


def test_a_release_with_every_row_closed_passes() -> None:
    """Non-mechanical rows close on approval alone; every other closure needs
    evidence, so this control approves every row as non-mechanical."""
    inventory = _inventory()
    for row in inventory["rows"]:
        row["disposition"] = "nonmechanical"
        row["transition"] = {"from": "open", "to": "nonmechanical", "reason": "x"}
        row.pop("proof", None)
    approvals = [
        {"id": r["id"], "disposition": "nonmechanical", "digest": r["digest"]}
        for r in inventory["rows"]
    ]
    report = _check(
        inventory, approvals, release=True, baseline=copy.deepcopy(inv.EMPTY_BASELINE)
    )
    assert report.errors == [] and report.open_rows == []


def test_a_record_cannot_close_over_an_open_component() -> None:
    inventory = _inventory()
    record = _row(inventory, "glossary.climbing")
    record["disposition"] = "nonmechanical"
    record["transition"] = {"from": "open", "to": "nonmechanical", "reason": "x"}
    approved = [
        {
            "id": "glossary.climbing",
            "disposition": "nonmechanical",
            "digest": record["digest"],
        }
    ]
    errors = _check(inventory, approved).errors
    assert any(
        e.startswith("glossary.climbing: nonmechanical while components are not closed")
        for e in errors
    )


def test_pending_claims_are_kept_and_never_credited() -> None:
    """Evidence that cannot be provided yet keeps the claim visible: an
    approved exception awaiting its route proof stays proposed with its
    approval, and a proof linked to an open row is run and reported."""
    inventory = _inventory()
    row = _row(inventory, CLIMB)
    row["disposition"] = "proposed_gm_judged"
    row["transition"] = {
        "from": "open",
        "to": "proposed_gm_judged",
        "reason": "batch 1",
    }
    row["proof"] = {"tests": [PLAY]}
    approved = [{"id": CLIMB, "disposition": "gm_judged", "digest": row["digest"]}]
    report = _check(inventory, approved, evidence={PLAY: SKIPPED})
    assert report.ok
    assert report.pending[CLIMB] == {PLAY: "skipped", "approval": "gm_judged"}
    assert (CLIMB, "proposed_gm_judged", "crd-15d", "M2") in report.open_rows
    assert any(
        e.startswith("release check:")
        for e in _check(
            inventory, approved, evidence={PLAY: SKIPPED}, release=True
        ).errors
    )
    # An approval for a different disposition is still an explicit retirement.
    row["disposition"] = "open"
    row["transition"] = {}
    assert any(
        "retire the approval explicitly" in e
        for e in _check(inventory, approved).errors
    )


# ---------------------------------------------------------------------------
# Evidence: exact node identity and outcome, through the check
# ---------------------------------------------------------------------------

_FAKE_TESTS = """
import pytest

def test_passes():
    pass

def test_skips():
    pytest.skip("no evidence yet")

def test_fails():
    assert False

@pytest.mark.xfail(reason="known gap")
def test_xfails():
    assert False

@pytest.mark.parametrize("n", [1], ids=["one"])
def test_param(n):
    pass

class TestGroup:
    def test_inner(self):
        pass

def helper():
    pass
"""


def test_evidence_is_the_exact_outcome_of_each_linked_test(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # One file per run, so outcomes are merged across batched runs.
    monkeypatch.setattr(inv, "_ARGUMENT_BUDGET", 1)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests/test_fake.py").write_text(_FAKE_TESTS, encoding="utf-8")
    (tmp_path / "tests/test_broken.py").write_text(
        "raise ImportError\n", encoding="utf-8"
    )
    f = "tests/test_fake.py::"
    expected = {
        f + "test_passes": PASSED,
        f + "test_param[one]": PASSED,
        f + "TestGroup::test_inner": PASSED,
        f + "test_skips": SKIPPED,
        f + "test_xfails": SKIPPED,
        f + "test_fails": FAILED,
        "tests/test_broken.py::test_anything": FAILED,
        f + "test_param[missing]": ABSENT,
        f + "test_param": ABSENT,
        f + "MissingClass::test_inner": ABSENT,
        f + "test_inner": ABSENT,
        f + "helper": ABSENT,
        f + "test_nope": ABSENT,
        "tests/test_missing.py::test_x": ABSENT,
        "tests/test_fake.py": ABSENT,
        "src/x.py::test_x": ABSENT,
    }
    evidence = inv.run_evidence(expected, tmp_path)
    assert evidence == expected
    # Through the check: only the passing tests may close the claim.
    for test, outcome in expected.items():
        inventory = _inventory()
        _claim(inventory, CLIMB, "playable", tests=[test])
        errors = _check(inventory, evidence=evidence).errors
        if outcome is PASSED:
            assert errors == []
        else:
            assert errors == [f"{CLIMB}: proof {test} is {outcome.value}"]


# ---------------------------------------------------------------------------
# Evidence reused from the CI shards of the same run and commit
# ---------------------------------------------------------------------------


def _fake_repo(root: Path) -> str:
    """The fake tests above in a git repository of their own; its HEAD."""
    (root / "tests").mkdir(parents=True)
    (root / "tests/test_fake.py").write_text(_FAKE_TESTS, encoding="utf-8")
    (root / "tests/test_broken.py").write_text("raise ImportError\n", encoding="utf-8")
    for args in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "fake"]):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
            cwd=root,
            check=True,
            capture_output=True,
        )
    return inv._head(root)


def _pytest(root: Path, *args: str, **env: str) -> str:
    plugin = root / "plugin"
    plugin.mkdir(exist_ok=True)
    (plugin / "srd_evidence_plugin.py").write_text(
        inv.EVIDENCE_PLUGIN_PATH.read_text(encoding="utf-8"), encoding="utf-8"
    )
    clean = {
        k: v for k, v in os.environ.items() if not k.startswith(("SRD_", "GITHUB_"))
    }
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--no-cov", "-q"]
        + ["--continue-on-collection-errors", "--rootdir", str(root), *args],
        cwd=root,
        env={**clean, "PYTHONPATH": str(plugin), **env},
        capture_output=True,
        text=True,
    )
    return done.stdout


def test_shard_outcomes_are_the_same_evidence_as_a_local_run(tmp_path: Path) -> None:
    """Positive control: the plugin, loaded as each CI shard loads it, records
    outcomes that classify exactly as the local nested run does."""
    _fake_repo(tmp_path)
    for shard, file in enumerate(["tests/test_fake.py", "tests/test_broken.py"]):
        _pytest(
            tmp_path,
            "-p",
            "srd_evidence_plugin",
            file,
            SRD_EVIDENCE_OUT=str(tmp_path / f"outcomes-shard-{shard}.json"),
            SRD_EVIDENCE_SHARD=str(shard),
            GITHUB_RUN_ID="77",
        )
    nodes = [n for n in _pytest(tmp_path, "--collect-only").splitlines() if "::" in n]
    (tmp_path / "nodes-all.txt").write_text("\n".join(nodes), encoding="utf-8")
    f = "tests/test_fake.py::"
    expected = {
        f + "test_passes": PASSED,
        f + "test_param[one]": PASSED,
        f + "TestGroup::test_inner": PASSED,
        f + "test_skips": SKIPPED,
        f + "test_xfails": SKIPPED,
        f + "test_fails": FAILED,
        "tests/test_broken.py::test_anything": FAILED,
        f + "test_param[missing]": ABSENT,
        f + "helper": ABSENT,
        "tests/test_missing.py::test_x": ABSENT,
        INVENTORY_TESTS_NODE: ABSENT,
    }
    reused = inv.shard_evidence(
        expected, tmp_path, shards=2, run_id="77", root=tmp_path
    )
    assert reused == expected == inv.run_evidence(expected, tmp_path)
    durations = json.loads((tmp_path / "outcomes-shard-0.json").read_text())
    assert set(durations["durations"]) == set(durations["collected"])


def test_a_shard_records_no_node_it_deselected(tmp_path: Path) -> None:
    """CI deselects the development check from the shards; the plugin runs
    after ``--deselect``, so that node is neither collected nor credited."""
    _fake_repo(tmp_path)
    out = tmp_path / "outcomes-shard-0.json"
    _pytest(
        tmp_path,
        "-p",
        "srd_evidence_plugin",
        "--deselect",
        "tests/test_fake.py::test_passes",
        "tests/test_fake.py",
        SRD_EVIDENCE_OUT=str(out),
    )
    state = json.loads(out.read_text(encoding="utf-8"))
    assert "tests/test_fake.py::test_fails" in state["collected"]
    assert "tests/test_fake.py::test_passes" not in state["collected"]
    assert "tests/test_fake.py::test_passes" not in state["outcomes"]


INVENTORY_TESTS_NODE = f"{inv.INVENTORY_TESTS}::test_x"
_PASS = "tests/test_a.py::test_a"
_OTHER = "tests/test_b.py::test_b"


def _shard_files(root: Path, **change: Any) -> str:
    """Two valid hand-written shard files for *root*'s HEAD and run ``9``;
    *change* overrides shard 1's ``stamp`` keys or top-level fields."""
    head = _fake_repo(root)
    (root / "tests/test_a.py").write_text("", encoding="utf-8")
    (root / "tests/test_b.py").write_text("", encoding="utf-8")
    states = [
        {"collected": [_PASS], "broken": [], "outcomes": {_PASS: "passed"}},
        {"collected": [_OTHER], "broken": [], "outcomes": {_OTHER: "passed"}},
    ]
    for shard, state in enumerate(states):
        state["stamp"] = {"commit": head, "run_id": "9", "shard": str(shard)}
    for key, value in change.items():
        target = states[1]["stamp"] if key in states[1]["stamp"] else states[1]
        target[key] = value
    for shard, state in enumerate(states):
        (root / f"outcomes-shard-{shard}.json").write_text(json.dumps(state))
    (root / "nodes-all.txt").write_text(f"{_PASS}\n{_OTHER}\n{inv.DEVELOPMENT_CHECK}")
    return head


def test_valid_shard_files_credit_their_passes(tmp_path: Path) -> None:
    _shard_files(tmp_path)
    assert inv.shard_evidence(
        [_PASS, _OTHER], tmp_path, shards=2, run_id="9", root=tmp_path
    ) == {_PASS: PASSED, _OTHER: PASSED}


@pytest.mark.parametrize(
    ("change", "match"),
    [
        ({"commit": "0" * 40}, "commit"),
        ({"commit": None}, "commit"),
        ({"run_id": "8"}, "run 8"),
        ({"shard": "0"}, "shard indices"),
        ({"collected": [_PASS]}, "collected twice"),
        ({"collected": [_OTHER, _OTHER]}, "collected twice"),
        ({"outcomes": {_OTHER: "passed", "tests/test_b.py::x": "passed"}}, "uncoll"),
        # A pass for a node the gate's own collection lacks.
        ({"collected": [_OTHER, "tests/test_b.py::x"]}, "differs"),
        ({"collected": [], "outcomes": {}}, "differs"),
    ],
)
def test_shard_files_not_from_this_run_and_commit_are_refused(
    tmp_path: Path, change: dict[str, Any], match: str
) -> None:
    _shard_files(tmp_path, **change)
    with pytest.raises(ValueError, match=match):
        inv.shard_evidence([_PASS], tmp_path, shards=2, run_id="9", root=tmp_path)


def test_a_missing_or_extra_shard_file_is_refused(tmp_path: Path) -> None:
    _shard_files(tmp_path)
    with pytest.raises(ValueError, match="expected 3 shard outcome files, found 2"):
        inv.shard_evidence([_PASS], tmp_path, shards=3, run_id="9", root=tmp_path)
    (tmp_path / "outcomes-shard-1.json").unlink()
    with pytest.raises(ValueError, match="expected 2 shard outcome files, found 1"):
        inv.shard_evidence([_PASS], tmp_path, shards=2, run_id="9", root=tmp_path)


def test_a_shard_outcome_short_of_a_pass_is_not_credited(tmp_path: Path) -> None:
    _shard_files(tmp_path, outcomes={})
    evidence = inv.shard_evidence(
        [_PASS, _OTHER], tmp_path, shards=2, run_id="9", root=tmp_path
    )
    assert evidence == {_PASS: PASSED, _OTHER: FAILED}
    _shard_files(tmp_path / "s", outcomes={_OTHER: "skipped"})
    evidence = inv.shard_evidence(
        [_OTHER], tmp_path / "s", shards=2, run_id="9", root=tmp_path / "s"
    )
    assert evidence == {_OTHER: SKIPPED}


def test_requested_shard_evidence_never_falls_back_to_a_local_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(inv, "run_evidence", lambda *a: pytest.fail("fell back"))
    monkeypatch.setenv("SRD_EVIDENCE_FROM", str(tmp_path))
    monkeypatch.setenv("SRD_EVIDENCE_SHARDS", "8")
    monkeypatch.setenv("GITHUB_RUN_ID", "9")
    with pytest.raises(ValueError, match="expected 8 shard outcome files, found 0"):
        inv.proof_evidence([_PASS], inv.REPO_ROOT)
    monkeypatch.delenv("SRD_EVIDENCE_SHARDS")
    with pytest.raises(ValueError, match="shard count and the run id"):
        inv.proof_evidence([_PASS], tmp_path)
    _shard_files(tmp_path)
    monkeypatch.setenv("SRD_EVIDENCE_SHARDS", "8")
    with pytest.raises(ValueError, match="expected 8"):
        inv.proof_evidence([_PASS], tmp_path)


def test_without_the_gate_environment_the_check_runs_its_proofs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SRD_EVIDENCE_FROM", raising=False)
    calls: list[list[str]] = []
    monkeypatch.setattr(inv, "run_evidence", lambda t, root: calls.append(list(t)))
    inv.proof_evidence([_PASS])
    assert calls == [[_PASS]]


def test_ci_runs_the_development_check_in_the_gate_not_a_shard() -> None:
    workflow = (inv.REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert f"DEV_CHECK: {inv.DEVELOPMENT_CHECK}" in workflow
    # Once, in the shards' only pytest run; their node lists come from it.
    assert workflow.count('--deselect "$DEV_CHECK"') == 1
    assert workflow.count("SRD_EVIDENCE_FROM: ${{ github.workspace }}") == 2
    assert "-p srd_evidence_plugin" in workflow


def test_a_missing_class_and_parameter_on_a_real_test_is_absent() -> None:
    """The reviewer's case: the function exists, the class and parameter do
    not, so the node is not evidence."""
    missing = (
        "tests/pipeline/rpg/test_certification.py::MissingClass::"
        "test_every_executable_operation_certifies_on_the_selected_c10_successor"
        "[missing]"
    )
    evidence = inv.run_evidence([missing])
    assert evidence == {missing: ABSENT}
    inventory = _inventory()
    _claim(inventory, CLIMB, "playable", tests=[missing])
    errors = _check(inventory, evidence=evidence, release=True).errors
    assert f"{CLIMB}: proof {missing} is absent" in errors
