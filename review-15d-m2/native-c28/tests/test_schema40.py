"""CRD Issue 15d C28 -- focused tests of schema 40, run against the isolated
sandbox (``.claude-pr/m2-native/sandbox-src``), never the shared ``src``.

REVIEW MATERIAL ONLY. From the checkout root:

    venv/Scripts/python.exe -I -m pytest -c review-15d-m2/native-c28/tests/pytest.ini \
        review-15d-m2/native-c28/tests/test_schema40.py

The facts under test are read from the raw candidate (``../candidate/c28.json``)
and the base is the recorded C27 oracle, read only.
"""

from __future__ import annotations

import contextlib
import dataclasses
import importlib.util
import json
import sys
from functools import cache
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SANDBOX = REPO / ".claude-pr/m2-native/sandbox-src"
assert "afterworlds" not in sys.modules, "afterworlds was imported before the sandbox"
sys.path.insert(0, str(SANDBOX))

import afterworlds  # noqa: E402
from afterworlds.ingestion.mechanical.oracle import load_oracle  # noqa: E402
from afterworlds.ingestion.mechanical.representation import (  # noqa: E402
    REPRESENTATION_SCHEMA_VERSION,
    ActionAllowanceFact,
    AdvantageFact,
    AllowanceScope,
    ComponentHandling,
    ComponentReference,
    FactFamily,
    FactQualifier,
    HealingFact,
    RecordKind,
    _build_applicability,
    fact_from_payload,
    fact_invariant_violations,
    fact_key,
    fact_payload,
    post_schema_3_violations,
    representation_schema_hash,
)
from afterworlds.ingestion.mechanical.schema_lift import (  # noqa: E402
    SCHEMA_39_HASH,
    SCHEMA_39_VERSION,
    SCHEMA_40_HASH,
    SCHEMA_40_VERSION,
    lift_for,
    verify_lift,
)
from afterworlds.ingestion.mechanical.validation import (  # noqa: E402
    _validate_components,
    _validate_feature_effects,
    feature_effect_placement_violations,
)

assert Path(afterworlds.__file__).resolve().is_relative_to(SANDBOX)

ORACLE = REPO / (
    "src/afterworlds/ingestion/mechanical/oracles/"
    "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
)
CANDIDATE = json.loads((HERE.parent / "candidate/c28.json").read_text("utf-8"))
NEW = set(CANDIDATE["schema_delta"]["new_families"])
#: Pinned so a fact silently lost from the derivation fails here too.
EXPECTED_FACTS = 270
#: Pinned like EXPECTED_FACTS: a component-level disposition would otherwise
#: silently absorb a clause whose citation drifted.
EXPECTED_MEMBERSHIP = {
    "typed": 316,
    "partial": 1,
    "existing": 23,
    "runtime_only": 16,
    "out": 62,
    "open": 0,
}


@cache
def base() -> Any:
    return load_oracle(ORACLE).representation


def rows(family: str) -> list[dict[str, Any]]:
    return [f for f in CANDIDATE["facts"] if f["fact"]["family"] == family]


def only(family: str, component: str | None = None) -> Any:
    (row,) = [
        r for r in rows(family) if component is None or r["component_key"] == component
    ]
    return fact_from_payload(row["fact"])


def with_c28(
    draft: Any,
    facts: list[dict[str, Any]],
    quals: list[dict[str, Any]] | None = None,
) -> Any:
    """The C27 draft with *facts* added (each prose-bound or mixed target moved
    to ``mixed``; a structured one stays structured) and the candidate's fact
    qualifiers attached, by fact key."""
    adds: dict[tuple[str, str], list[Any]] = {}
    for f in facts:
        adds.setdefault((f["record_key"], f["component_key"]), []).append(
            fact_from_payload(f["fact"])
        )
    qadds: dict[tuple[str, str], list[Any]] = {}
    for q in quals or []:
        applies = _build_applicability(q["applies_when"], "candidate")
        for target in q["facts"]:
            qadds.setdefault((q["record_key"], q["component_key"]), []).append(
                FactQualifier(
                    fact_key=fact_key(fact_from_payload(target)),
                    applies_when=applies,
                    option_key=q["option_key"],
                )
            )

    def change(c: Any) -> Any:
        key = (c.record_key, c.semantic_key)
        if key in adds:
            handling = (
                c.handling
                if c.handling is ComponentHandling.STRUCTURED
                else ComponentHandling.MIXED
            )
            c = dataclasses.replace(c, handling=handling, facts=(*c.facts, *adds[key]))
        if key in qadds:
            c = dataclasses.replace(
                c, fact_qualifiers=(*c.fact_qualifiers, *qadds[key])
            )
        return c

    return dataclasses.replace(
        draft, components=tuple(change(c) for c in draft.components)
    )


def c28_draft() -> Any:
    return with_c28(base(), CANDIDATE["facts"], CANDIDATE["fact_qualifiers"])


# -- identity, lift and key preservation ------------------------------------


def test_schema_40_identity_and_lift() -> None:
    assert REPRESENTATION_SCHEMA_VERSION == SCHEMA_40_VERSION
    assert representation_schema_hash() == SCHEMA_40_HASH
    lift = lift_for(
        (SCHEMA_39_VERSION, SCHEMA_39_HASH), (SCHEMA_40_VERSION, SCHEMA_40_HASH)
    )
    assert lift.lift_id == "5d-lift-schema-39-to-40"


def test_recorded_c27_lifts_with_every_key_unchanged() -> None:
    """verify_lift proves every accepted payload, fact key and provenance
    coordinate byte-identical under 39 and 40, element by element."""
    lift = lift_for(
        (SCHEMA_39_VERSION, SCHEMA_39_HASH), (SCHEMA_40_VERSION, SCHEMA_40_HASH)
    )
    record = verify_lift(lift, base())
    assert record.lift_id == "5d-lift-schema-39-to-40"


def test_widened_families_keep_accepted_payloads() -> None:
    """Every accepted allowance and healing serializes without the new keys
    and keeps its key; the raw C27 JSON payloads round-trip exactly."""
    raw = json.loads(ORACLE.read_text("utf-8"))["representation"]["components"]
    seen = 0
    for c in raw:
        for f in c["facts"]:
            if f["family"] in ("action_allowance", "healing"):
                fact = fact_from_payload(f)
                assert fact_payload(fact) == f
                assert not {"instead_of", "excluding", "plus_class_level"} & set(
                    fact_payload(fact)
                )
                seen += 1
    assert seen >= 6
    old = ActionAllowanceFact(
        count=1, per=AllowanceScope.TURN, cost=None, activity=None
    )
    assert fact_key(old) == fact_key(dataclasses.replace(old, excluding=()))


# -- the candidate's facts -------------------------------------------------


def test_candidate_round_trips_and_is_admitted_only_under_40() -> None:
    assert len(CANDIDATE["facts"]) == EXPECTED_FACTS
    for row in CANDIDATE["facts"]:
        fact = fact_from_payload(row["fact"])
        assert fact_payload(fact) == row["fact"], row
        assert not fact_invariant_violations(fact), row
        assert not post_schema_3_violations(fact, SCHEMA_40_VERSION), row
        new = (
            row["fact"]["family"] in NEW
            or any(
                k in row["fact"]
                for k in (
                    "instead_of",
                    "excluding",
                    "plus_class_level",
                    "made_with",
                    "attack_ability",
                    "to_end_condition",
                    "die_from",
                )
            )
            or row["fact"].get("sense") == "darkvision"
        )
        assert bool(post_schema_3_violations(fact, SCHEMA_39_VERSION)) == new, row


def test_whole_release_relations_hold() -> None:
    """C27 plus the candidate passes every feature-effect and schema-40
    relational rule: each named component, record and class exists and holds
    what the fact needs."""
    draft = c28_draft()
    assert _validate_feature_effects(base()) == []
    assert _validate_feature_effects(draft) == []


def test_whole_release_components_hold_with_qualifiers() -> None:
    """The component validator (handling, options, every fact qualifier names
    exactly one fact in its scope, applicability contracts) passes on C27 and
    on C27 plus every C28 fact and qualifier."""
    assert _validate_components(base()) == []
    assert _validate_components(c28_draft()) == []


def test_replay_keeps_every_fact_and_qualifier() -> None:
    """Replay, no missing qualifiers: C27 plus every C28 fact and qualifier is
    emitted by projection's canonical payload, rebuilt by the oracle loader
    and equal to the draft; each qualifier's stored applicability is rebuilt
    by persistence's row loader unchanged. Each builder states Applicability
    field by field, so a field one of them forgets is caught here."""
    from afterworlds.ingestion.mechanical.oracle import _representation
    from afterworlds.ingestion.mechanical.persistence import (
        PersistedStateReconstructionError,
        _applicability_from_row,
    )
    from afterworlds.ingestion.mechanical.projection import (
        applicability_payload,
        representation_payload,
    )

    draft = c28_draft()
    payload = json.loads(json.dumps(representation_payload(draft)))
    rebuilt = _representation(payload)
    assert representation_payload(rebuilt) == representation_payload(draft)
    by = {(c.record_key, c.semantic_key): c for c in rebuilt.components}
    quals = 0
    for q in CANDIDATE["fact_qualifiers"]:
        held = by[(q["record_key"], q["component_key"])].fact_qualifiers
        want = _build_applicability(q["applies_when"], "q")
        for target in q["facts"]:
            key = fact_key(fact_from_payload(target))
            assert [x.applies_when for x in held if x.fact_key == key] == [want], q
            quals += 1
        # persist_draft writes applies_when with projection's
        # applicability_payload; read it back with persistence's row loader.
        stored = json.loads(json.dumps(applicability_payload(want)))
        assert _applicability_from_row(stored, "rp_mech_facts", "q") == want
    assert quals == sum(len(q["facts"]) for q in CANDIDATE["fact_qualifiers"])
    kinds = {q["applies_when"]["kind"] for q in CANDIDATE["fact_qualifiers"]}
    assert {"perception", "target_role", "roller_within_feet"} <= kinds
    # Seeded through the loaders: an emitted payload whose schema-40 operand
    # is dropped is refused or rebuilt differently, never silently equal.
    for name in ("perception", "target_role"):
        q = next(q for q in CANDIDATE["fact_qualifiers"] if q["applies_when"].get(name))
        want = _build_applicability(q["applies_when"], "q")
        stored = json.loads(json.dumps(applicability_payload(want)))
        del stored[name]
        with contextlib.suppress(PersistedStateReconstructionError):
            assert _applicability_from_row(stored, "rp_mech_facts", "q") != want
        cut = json.loads(json.dumps(payload))
        (comp,) = [
            c
            for c in cut["components"]
            if (c["record_key"], c["semantic_key"])
            == (q["record_key"], q["component_key"])
        ]
        hits = [fq for fq in comp["fact_qualifiers"] if fq["applies_when"].get(name)]
        assert hits, comp
        for fq in hits:
            del fq["applies_when"][name]
        try:
            again = _representation(cut)
        except Exception:  # noqa: BLE001 -- any refusal is the pass
            continue
        assert representation_payload(again) != representation_payload(draft)
    for f in CANDIDATE["facts"]:
        c = by[(f["record_key"], f["component_key"])]
        assert fact_from_payload(f["fact"]) in c.facts, f


def test_qualifiers_keep_accepted_fact_keys_and_need_schema_40() -> None:
    """A qualifier names an accepted fact by its unchanged key; its schema-40
    applicability is refused under 39."""
    comps = {(c.record_key, c.semantic_key): c for c in base().components}
    for q in CANDIDATE["fact_qualifiers"]:
        applies = _build_applicability(q["applies_when"], "q")
        assert post_schema_3_violations(applies, SCHEMA_40_VERSION) == []
        # A new field or a new ApplicabilityKind member: refused under 39.
        assert post_schema_3_violations(applies, SCHEMA_39_VERSION), q
        comp = comps[(q["record_key"], q["component_key"])]
        # In the named option when scoped (Help); C28 adds no option facts.
        held = (
            comp.facts
            if not q["option_key"]
            else next(
                o.facts for o in comp.options if o.semantic_key == q["option_key"]
            )
        )
        accepted = {fact_key(f) for f in held}
        added = (
            set()
            if q["option_key"]
            else {
                fact_key(fact_from_payload(f["fact"]))
                for f in CANDIDATE["facts"]
                if (f["record_key"], f["component_key"])
                == (q["record_key"], q["component_key"])
            }
        )
        for target in q["facts"]:
            key = fact_key(fact_from_payload(target))
            assert key in accepted | added, q


def test_new_members_on_old_vocabularies_refused_under_39() -> None:
    """Regression: the schema-40 member index joins the member gate, so a new
    member on a vocabulary schema 39 already had is refused under 39."""
    assert post_schema_3_violations(
        AllowanceScope.ATTACK_ACTION_ON_OWN_TURN, SCHEMA_39_VERSION
    )
    assert not post_schema_3_violations(AllowanceScope.TURN, SCHEMA_39_VERSION)


def test_improved_critical_scoped_by_made_with() -> None:
    """Codex SRD reading: weapons and Unarmed Strikes only (:4793). The field is
    omitted when empty, so Paralyzed's accepted rule keeps its key, and needs
    schema 40 when set; out-of-order or repeated means are refused."""
    accepted = fact_from_payload(
        {"family": "critical_hit_rule", "change": "automatic_on_hit", "threshold": None}
    )
    assert "made_with" not in fact_payload(accepted)
    assert not post_schema_3_violations(accepted, SCHEMA_39_VERSION)
    fact = only("critical_hit_rule")
    assert [m.value for m in fact.made_with] == ["weapon", "unarmed_strike"]
    assert fact.threshold == 19
    assert post_schema_3_violations(fact, SCHEMA_39_VERSION)
    assert not fact_invariant_violations(fact)
    for bad in (fact.made_with[::-1], fact.made_with[:1] * 2):
        assert fact_invariant_violations(dataclasses.replace(fact, made_with=bad))


def test_divine_sense_costs_one_channel_divinity_use() -> None:
    """Codex SRD reading (:5588-90): the cost sits on Channel Divinity's own
    span and names Divine Sense; Divine Sense cites only its own lines."""
    (row,) = rows("option_use_cost")
    assert row["component_key"] == "channel_divinity"
    assert row["fact"]["uses"] == 1
    assert row["fact"]["option"] == {
        "record_key": "classes.paladin.channel_divinity",
        "component_key": "divine_sense",
    }
    assert {s["line"] for s in [row["source"], *row["more_sources"]]} == {5588, 5590}
    assert not [
        r for r in rows("feature_use_cost") if r["component_key"] == "divine_sense"
    ]
    sense_lines = {
        s["line"]
        for r in CANDIDATE["facts"]
        if r["component_key"] == "divine_sense"
        for s in [r["source"], *r.get("more_sources", [])]
    }
    assert not sense_lines & {5588, 5590}
    # Relational: a missing option, or no feature_uses beside it, is refused.
    bad = dict(
        row,
        fact=dict(
            row["fact"], option=dict(row["fact"]["option"], component_key="nope")
        ),
    )
    kept = [f for f in CANDIDATE["facts"] if f is not row]
    found = _validate_feature_effects(with_c28(base(), [*kept, bad]))
    assert any("option_use_cost.option" in x for x in found), found
    alone = [
        f
        for f in CANDIDATE["facts"]
        if not (
            f["component_key"] == "channel_divinity"
            and f["fact"]["family"] == "feature_uses"
        )
    ]
    found = _validate_feature_effects(with_c28(base(), alone))
    assert any("feature_uses it spends" in x for x in found), found


def test_group_b1_c1_as_printed() -> None:
    restore = only("feature_use_restoration")
    assert (restore.on.value, restore.not_again_until_finishing.value) == (
        "rolling_initiative",
        "long_rest",
    )
    assert restore.uses_of.component_key == "monks_focus"
    jumper = only("ability_substitution", "jumper")
    assert [r.value for r in jumper.rolls] == ["jump_distance"]
    assert (jumper.from_ability.value, jumper.to_ability.value) == (
        "strength",
        "dexterity",
    )
    ranges = {
        r["record_key"]: r["fact"]["range_feet"] for r in rows("sensory_capability")
    }
    assert ranges == {
        "character_origins.dragonborn": 60,
        "character_origins.dwarf": 120,
        "character_origins.elf": 60,
        "character_origins.gnome": 60,
        "character_origins.orc": 120,
        "character_origins.tiefling": 60,
    }
    saves = sorted(
        r["fact"]["roll"]["ability"]
        for r in rows("advantage")
        if r["component_key"] == "gnomish_cunning"
    )
    assert saves == ["charisma", "intelligence", "wisdom"]


def test_membership_ledger_is_complete_and_pinned() -> None:
    sys.path.insert(0, str(HERE.parent / "candidate"))
    import membership

    oracle = json.loads(membership.ORACLE.read_text("utf-8"))
    dispositions = json.loads(
        (HERE.parent / "candidate/dispositions.json").read_text("utf-8")
    )
    out, problems = membership.ledger(CANDIDATE, dispositions, oracle)
    assert problems == []
    assert out["counts"] == EXPECTED_MEMBERSHIP
    assert all(
        r.get("blocker") for r in out["rows"] if r["status"] in ("open", "partial")
    )
    assert sum(1 for r in out["rows"] if r.get("table")) >= 2


def test_catalogued_thrown_items_each_have_a_ledger_status() -> None:
    """Acid, Alchemist's Fire and Net are purchasable (gear_catalogue), so none
    sits outside the ledger; each is typed, Alchemist's Fire's burning by the
    C27 Burning hazard it names."""
    sys.path.insert(0, str(HERE.parent / "candidate"))
    import membership

    oracle = json.loads(membership.ORACLE.read_text("utf-8"))
    dispositions = json.loads(
        (HERE.parent / "candidate/dispositions.json").read_text("utf-8")
    )
    out, _ = membership.ledger(CANDIDATE, dispositions, oracle)
    status: dict[str, set[str]] = {}
    for r in out["rows"]:
        status.setdefault(r["component"], set()).add(r["status"])
    ag = "equipment.adventuring_gear"
    assert status[f"{ag}.acid/acid"] == {"typed"}
    assert status[f"{ag}.alchemists_fire/alchemists_fire"] == {"typed"}
    assert status[f"{ag}.net/net"] == {"typed"}
    assert status["glossary.burning/burning_damage"] == {"existing"}
    catalogued = {
        f"{r.component.record_key}/{r.component.component_key}"
        for r in only("gear_catalogue", "adventuring_gear_table").rows
        if r.component is not None
    }
    assert {f"{ag}.acid/acid", f"{ag}.net/net"} <= catalogued
    acid = only("thrown_item_save", "acid")
    fire = only("thrown_item_save", "alchemists_fire")
    assert (acid.range_ft, acid.damage_type.value, fire.damage_type.value) == (
        20,
        "acid",
        "fire",
    )
    assert acid.objects_too and fire.objects_too and fire.coating is None
    assert acid.starts_burning is None
    burning = fire.starts_burning
    assert (burning.record_key, burning.component_key) == (
        "glossary.burning",
        "burning_damage",
    )
    assert fact_invariant_violations(dataclasses.replace(fire, damage=None))


def test_group_h10_prices_packs_don_doff_net_and_magical_breath() -> None:
    """Codex 30 Dec (items 5-7) and the gear lane's rows 1-5."""
    priced = {
        (r.item, r.variant.value if r.variant else None): r
        for c in ("weapons_table", "armor_table", "tools")
        for r in only("gear_catalogue", c).rows
    }
    money = {
        k: (r.cost.amount, r.cost.currency.value) for k, r in priced.items() if r.cost
    }
    assert money[("Longsword", None)] == (15, "gp")
    assert money[("Chain Mail", None)] == (75, "gp")
    assert money[("Shield", None)] == (10, "gp")
    assert money[("Thieves' Tools", None)] == (25, "gp")
    assert money[("Gaming Set", "dice")] == (1, "sp")
    assert money[("Musical Instrument", "flute")] == (2, "gp")
    assert priced[("Gaming Set", None)].cost_varies
    arrows = only("gear_catalogue", "ammunition").rows[0]
    assert (arrows.item, arrows.amount, arrows.cost.amount) == ("Arrows", 20, 1)
    bonus = only("item_check_bonus", "map")
    assert (bonus.ability.value, bonus.bonus) == ("wisdom", 5)
    # One price per item across every catalogue.
    comps = [
        (r.component.record_key, r.component.component_key, r.variant)
        for f in rows("gear_catalogue")
        for r in fact_from_payload(f["fact"]).rows
        if r.component is not None
    ]
    assert len(comps) == len(set(comps))
    explorer = only("pack_contents", "explorers_pack")
    assert [(c.component.component_key, c.quantity) for c in explorer.contents] == [
        ("backpack", 1),
        ("bedroll", 1),
        ("oil", 2),
        ("rations", 10),
        ("rope", 1),
        ("tinderbox", 1),
        ("torch", 10),
        ("waterskin", 1),
    ]
    assert len(rows("pack_contents")) == 7
    don = only("armor_don_doff")
    assert [(r.category.value, r.don_minutes, r.doff_minutes) for r in don.rows] == [
        ("light", 1, 1),
        ("medium", 5, 1),
        ("heavy", 10, 5),
    ]
    assert don.shield_action == "glossary.utilize"
    assert fact_invariant_violations(dataclasses.replace(don, rows=don.rows[::-1]))
    net = only("thrown_restraint", "net")
    assert (net.range_ft, net.condition.value, net.auto_success_min_size.value) == (
        15,
        "restrained",
        "huge",
    )
    assert (net.escape_dc, net.escape_helper_within_ft, net.object_hit_points) == (
        10,
        5,
        5,
    )
    # Breath Weapon is magical because its rule says so; nothing else is
    # (no monster breath), and the label needs the effect beside it.
    (magic,) = rows("magical_effect")
    assert (magic["component_key"], magic["fact"]["of_family"]) == (
        "breath_weapon",
        "area_save_attack",
    )
    assert feature_effect_placement_violations(
        [only("magical_effect")], RecordKind.CREATURE, "m"
    )
    assert fact_invariant_violations(
        dataclasses.replace(only("magical_effect"), of_family=FactFamily.MAGICAL_EFFECT)
    )

    def mutate(f: dict[str, Any]) -> dict[str, Any]:
        if f["fact"]["family"] == "magical_effect":
            return dict(f, fact=dict(f["fact"], of_family="trait_choice"))
        if f["component_key"] == "alchemists_fire":
            burn = {
                "record_key": "glossary.burning",
                "component_key": "self_extinguish",
            }
            return dict(f, fact=dict(f["fact"], starts_burning=burn))
        if f["fact"]["family"] == "pack_contents":
            item = {
                "component": {"record_key": "x", "component_key": "y"},
                "quantity": 1,
            }
            return dict(f, fact=dict(f["fact"], contents=[item]))
        return f

    found = _validate_feature_effects(
        with_c28(base(), [mutate(f) for f in CANDIDATE["facts"]])
    )
    assert any("magical_effect labels trait_choice" in x for x in found), found
    assert any(
        "starts_burning names glossary.burning/self_extinguish" in x for x in found
    )
    assert any("names x/y" in x for x in found), found


def test_group_h11_flight_rules_as_printed() -> None:
    """Owner B: 15d types every flight rule; the map's heights are Duet's."""
    flight = {
        (r["component_key"], r["fact"]["rule"]): fact_from_payload(r["fact"])
        for r in rows("flight_rule")
    }
    assert sorted(flight) == [
        ("falling", "falls_on_trigger"),
        ("falling", "hover_holds_aloft"),
        ("fly_speed_use", "aloft_until_land_fall_or_die"),
        ("fly_speed_use", "fly_speed_travels_through_air"),
        ("hovering", "hover_from_stat_block_or_effect"),
        ("hovering", "hover_holds_aloft"),
    ]
    falls = flight[("falling", "falls_on_trigger")]
    # The consumer's causes (pipeline/rpg/flight.py): prone, incapacitated, speed 0.
    assert [c.value for c in falls.fall_conditions] == ["incapacitated", "prone"]
    assert falls.fall_on_fly_speed_zero
    held = flight[("hovering", "hover_holds_aloft")].hover_holds_against
    assert (held.record_key, held.component_key) == ("glossary.flying", "falling")
    assert fact_invariant_violations(
        dataclasses.replace(falls, fall_on_fly_speed_zero=False)
    )
    assert fact_invariant_violations(
        dataclasses.replace(falls, fall_conditions=falls.fall_conditions[::-1])
    )
    assert fact_invariant_violations(
        dataclasses.replace(
            flight[("hovering", "hover_holds_aloft")], hover_holds_against=None
        )
    )
    assert feature_effect_placement_violations([falls], RecordKind.CREATURE, "f")

    def mutate(f: dict[str, Any]) -> dict[str, Any]:
        if f["component_key"] == "hovering" and f["fact"].get("hover_holds_against"):
            lamp = {"record_key": "equipment.adventuring_gear", "component_key": "lamp"}
            return dict(f, fact=dict(f["fact"], hover_holds_against=lamp))
        return f

    found = _validate_feature_effects(
        with_c28(base(), [mutate(f) for f in CANDIDATE["facts"]])
    )
    assert any(
        "hover_holds_against names equipment.adventuring_gear/lamp" in x for x in found
    )
    # Both batches are recovered at their C27 anchors and pinned.
    pinned = {a["batch"] for a in CANDIDATE["accepted_proposals"]}
    assert {"movement-closure", "reference-closure"} <= pinned


def test_group_h12_gear_rules_and_open_flight() -> None:
    """Inc12: the 26 reachable gear clauses left open at inc11 are typed or
    dispositioned; inc13: flight is typed but for its unbound first sentence."""
    rules = {
        (r["component_key"], r["fact"]["rule"]): fact_from_payload(r["fact"])
        for r in rows("gear_rule")
    }
    assert len(rules) == len(rows("gear_rule")) == 21
    anti = rules[("antitoxin", "drink_for_condition_save_advantage")]
    assert (anti.cost.value, anti.condition.value, anti.lasts.amount) == (
        "bonus_action",
        "poisoned",
        1,
    )
    hit = rules[("poison_basic", "coated_hit_extra_damage")]
    assert [t.value for t in hit.on_damage_types] == ["piercing", "slashing"]
    assert (hit.dice.count, hit.dice.die.value, hit.damage_type.value) == (
        1,
        "d4",
        "poison",
    )
    assert rules[("poison_basic", "coating_potency")].ends_when_damage_dealt
    hook = rules[("grappling_hook", "throw_hook_to_catch")]
    assert (hook.within_ft, hook.dc, hook.check.skill.value) == (50, 13, "acrobatics")
    barrel = rules[("barrel", "container_capacity")]
    assert barrel.capacity_alternatives and len(barrel.capacity) == 2
    bottle = rules[("bottle_glass", "container_capacity")].capacity[0]
    assert (bottle.amount, bottle.per, bottle.unit.value) == (3, 2, "pint")
    assert rules[("quiver", "holds_items")].count == 20
    assert rules[("block_and_tackle", "hoist_multiple_of_lift")].lift_multiplier == 4
    lights = {r["component_key"]: r["fact"]["cone"] for r in rows("light_emission")}
    assert [k for k, cone in lights.items() if cone] == ["lantern_bullseye"]
    # Each rule states exactly its own fields; capacities are in lowest terms.
    touch = rules[("pole", "touch_at_reach")]
    assert fact_invariant_violations(dataclasses.replace(touch, dc=10))
    assert fact_invariant_violations(dataclasses.replace(anti, lasts=None))
    two_quarters = dataclasses.replace(bottle, amount=2, per=4)
    bad = dataclasses.replace(
        rules[("jug", "container_capacity")], capacity=(two_quarters,)
    )
    assert fact_invariant_violations(bad)
    assert feature_effect_placement_violations([touch], RecordKind.CREATURE, "g")

    def mutate(f: dict[str, Any]) -> dict[str, Any]:
        if f["component_key"] == "quiver":
            return dict(
                f,
                fact=dict(
                    f["fact"], holds_item={"record_key": "x", "component_key": "q"}
                ),
            )
        return f

    found = _validate_feature_effects(
        with_c28(base(), [mutate(f) for f in CANDIDATE["facts"]])
    )
    assert any("names x/q" in x for x in found), found
    ledger = json.loads((HERE.parent / "candidate/membership.json").read_text("utf-8"))
    gear = [
        r
        for r in ledger["rows"]
        if r["component"].startswith("equipment.adventuring_gear.")
    ]
    assert not [r for r in gear if r["status"] == "open"]
    flight = [
        r
        for r in ledger["rows"]
        if r["component"].split("/")[0]
        in ("glossary.flying", "glossary.fly_speed", "glossary.hover")
    ]
    assert sorted(r["status"] for r in flight) == ["out"] + ["typed"] * 6
    (out,) = [r for r in flight if r["status"] == "out"]
    assert out["clause"] == "A variety of effects allow a creature to fly."


def test_group_b2_as_printed() -> None:
    dc = only("feature_save_dc", "cunning_strike").dc
    assert (dc.base, dc.ability.value, dc.plus_proficiency_bonus) == (
        8,
        "dexterity",
        True,
    )
    assert only("feature_use_cost", "stunning_strike").uses == 1
    assert only("bonus_action_grant", "use_an_object").grants == ("glossary.utilize",)
    flight = only("uses_until_rest", "draconic_flight")
    assert flight.uses == 1 and [r.value for r in flight.regained_on_finishing] == [
        "long_rest"
    ]


def test_glossary_obscured_restates_play_exploration() -> None:
    """The glossary entries carry play.exploration's accepted payloads on their
    own components, and Lightly Obscured the same sight qualifier."""
    comps = {(c.record_key, c.semantic_key): c for c in base().components}
    for name in ("heavily_obscured", "lightly_obscured"):
        (row,) = [r for r in CANDIDATE["facts"] if r["component_key"] == name]
        assert row["record_key"] == f"glossary.{name}"
        accepted = comps[("play.exploration", name)].facts
        assert fact_from_payload(row["fact"]) in accepted
    q = {
        q["record_key"]: q["applies_when"]["perception"]
        for q in CANDIDATE["fact_qualifiers"]
        if q["component_key"] == "lightly_obscured"
    }
    assert q == {
        "play.exploration": "check_requires_sight",
        "glossary.lightly_obscured": "check_requires_sight",
    }


def test_group_d1_as_printed() -> None:
    sizes = {
        r["record_key"].split(".")[1]: r["fact"]["sizes"]
        for r in rows("character_size")
    }
    assert sizes == {
        **{s: ["medium"] for s in ("dragonborn", "dwarf", "elf", "goliath", "orc")},
        "gnome": ["small"],
        "halfling": ["small"],
        "human": ["small", "medium"],
        "tiefling": ["small", "medium"],
    }
    assert sorted(r["fact"]["rule"] for r in rows("grapple_rule")) == [
        "one_creature_per_part",
        "part_cant_target_others",
        "requires_free_hand",
    ]
    assert len({r["fact"]["rule"] for r in rows("hit_point_rule")}) == 6
    kit = only("item_stabilization")
    assert (kit.action, kit.expends_uses, kit.target_at_hit_points) == (
        "glossary.utilize",
        1,
        0,
    )
    assert only("item_uses").uses == 10


def test_group_d1_refusals() -> None:
    human = fact_from_payload(
        next(r for r in rows("character_size") if "human" in r["record_key"])["fact"]
    )
    assert fact_invariant_violations(
        dataclasses.replace(human, sizes=human.sizes[::-1])
    )
    assert fact_invariant_violations(dataclasses.replace(human, sizes=()))
    # Placement: size only on a species; a creature profile is not one.
    assert not feature_effect_placement_violations([human], RecordKind.SPECIES, "c")
    assert feature_effect_placement_violations([human], RecordKind.CREATURE, "c")
    rule = fact_from_payload(rows("hit_point_rule")[0]["fact"])
    assert not feature_effect_placement_violations([rule], RecordKind.GENERAL_RULE, "c")
    assert feature_effect_placement_violations(
        [rule, rule], RecordKind.GENERAL_RULE, "c"
    )
    assert feature_effect_placement_violations([rule], RecordKind.SPECIES, "c")
    # Regression: the rule families were filtered out before their placement
    # check, so a misplaced or repeated perception_rule passed.
    seen = fact_from_payload(rows("perception_rule")[0]["fact"])
    assert feature_effect_placement_violations([seen], RecordKind.SPECIES, "c")
    assert feature_effect_placement_violations(
        [seen, seen], RecordKind.GLOSSARY_RULE, "c"
    )
    grapple = fact_from_payload(rows("grapple_rule")[0]["fact"])
    assert feature_effect_placement_violations([grapple], RecordKind.GENERAL_RULE, "c")
    # Relational: the kit's stabilization spends the kit's own uses.
    kept = [f for f in CANDIDATE["facts"] if f["fact"]["family"] != "item_uses"]
    found = _validate_feature_effects(with_c28(base(), kept))
    assert any("item_uses it spends" in x for x in found), found
    bad = [
        (
            dict(f, fact=dict(f["fact"], action="glossary.nope"))
            if f["fact"]["family"] == "item_stabilization"
            else f
        )
        for f in CANDIDATE["facts"]
    ]
    found = _validate_feature_effects(with_c28(base(), bad))
    assert any("item_stabilization.action" in x for x in found), found


def test_group_d2_one_move_per_event() -> None:
    """Each half-Speed move is one fact keyed by its printed event, never a
    standing movement allowance or provocation exemption."""
    after = {
        r["component_key"]: r["fact"]["after"]
        for r in rows("half_speed_unprovoked_move")
    }
    assert after == {
        "tactical_shift": "second_wind_activated_with_bonus_action",
        "remarkable_athlete": "critical_hit_scored",
        "withdraw_cost_1d6": "cunning_strike_attack_made",
    }
    assert not rows("movement_allowance") and not rows("reaction_provocation")
    move = only("half_speed_unprovoked_move", "tactical_shift")
    assert post_schema_3_violations(move, SCHEMA_39_VERSION)
    assert not feature_effect_placement_violations(
        [move], RecordKind.CLASS_FEATURE, "c"
    )
    assert feature_effect_placement_violations(
        [move, move], RecordKind.CLASS_FEATURE, "c"
    )


def test_group_d3_save_riders_as_printed() -> None:
    """Each rider whose success has no effect; Stunning Strike, whose success
    does something, is a turn_rider instead."""
    by = {r["component_key"]: r["fact"] for r in rows("save_rider")}
    got = {k: (v["save_ability"], v["dc_of"]["component_key"]) for k, v in by.items()}
    assert got == {
        "push": ("strength", "monks_focus"),
        "topple": ("dexterity", "monks_focus"),
        "poison_cost_1d6": ("constitution", "cunning_strike"),
        "trip_cost_1d6": ("dexterity", "cunning_strike"),
    }
    assert by["push"]["on_failure_push_ft"] == 15
    assert by["trip_cost_1d6"]["target_max_size"] == "large"
    poison = only("save_rider", "poison_cost_1d6")
    assert poison.lasts.amount == 1 and poison.repeat_save_at_end_of_target_turns
    topple = only("save_rider", "topple")
    push = only("save_rider", "push")
    for fact, bad, needle in (
        (topple, {"on_failure_push_ft": 5}, "one failure"),
        (topple, {"repeat_save_at_end_of_target_turns": True}, "lasts a span"),
        (push, {"lasts": poison.lasts}, "no duration"),
    ):
        found = fact_invariant_violations(dataclasses.replace(fact, **bad))
        assert any(needle in x for x in found), found
    # Relational: the DC must be a component holding feature_save_dc.
    moved = [
        (
            dict(f, fact=dict(f["fact"], dc_of=ref_to("classes.monk.monks_focus", "x")))
            if f["fact"]["family"] == "save_rider"
            else f
        )
        for f in CANDIDATE["facts"]
    ]
    found = _validate_feature_effects(with_c28(base(), moved))
    assert any("save_rider.dc_of" in x for x in found), found


def test_group_d3_turn_riders_as_printed() -> None:
    """Stunning Strike types its save and both outcomes; Addle has no save."""
    stun = only("turn_rider", "stunning_strike")
    assert (stun.save_ability, stun.on_failure_condition) == ("constitution", "stunned")
    assert stun.dc_of.component_key == "monks_focus"
    assert [e.value for e in stun.effects] == [
        "speed_halved",
        "next_attack_roll_against_has_advantage",
    ]
    assert (stun.until.until, stun.until.turn, stun.until.turn_of) == (
        "start_of_turn",
        "next",
        "subject",
    )
    addle = only("turn_rider", "addle")
    assert addle.save_ability is None and addle.dc_of is None
    assert [e.value for e in addle.effects] == ["no_opportunity_attacks"]
    assert addle.until.turn_of == "target"
    for fact, bad, needle in (
        (stun, {"on_failure_condition": None}, "together"),
        (addle, {"save_ability": stun.save_ability}, "together"),
        (stun, {"effects": ()}, "each effect once"),
        (stun, {"effects": stun.effects[::-1]}, "each effect once"),
    ):
        found = fact_invariant_violations(dataclasses.replace(fact, **bad))
        assert any(needle in x for x in found), found
    assert not feature_effect_placement_violations(
        [addle], RecordKind.CLASS_FEATURE, "c"
    )
    assert feature_effect_placement_violations([addle], RecordKind.SPECIES, "c")
    assert feature_effect_placement_violations(
        [addle, addle], RecordKind.CLASS_FEATURE, "c"
    )
    moved = [
        (
            dict(f, fact=dict(f["fact"], dc_of=ref_to("classes.monk.monks_focus", "x")))
            if f["fact"]["family"] == "turn_rider" and f["fact"]["dc_of"]
            else f
        )
        for f in CANDIDATE["facts"]
    ]
    found = _validate_feature_effects(with_c28(base(), moved))
    assert any("turn_rider.dc_of" in x for x in found), found


def test_group_e1_triggers_options_and_die_costs() -> None:
    on = {r["component_key"]: r["fact"] for r in rows("feature_trigger")}
    assert {k: (v["on"], v["once_per_turn"]) for k, v in on.items()} == {
        "reckless_attack": ("first_attack_roll_on_own_turn", False),
        "stunning_strike": ("hit_with_monk_weapon_or_unarmed_strike", True),
        "open_hand_technique": ("flurry_of_blows_hit", False),
        "sacred_weapon": ("attack_action_taken", False),
        "cunning_strike": ("sneak_attack_damage_dealt", False),
    }
    choice = {
        r["component_key"]: r["fact"]["options"] for r in rows("effect_option_choice")
    }
    assert choice == {
        "open_hand_technique": ["addle", "push", "topple"],
        "cunning_strike": ["poison_cost_1d6", "trip_cost_1d6", "withdraw_cost_1d6"],
        # Group H8.
        "fast_hands": ["sleight_of_hand", "use_an_object"],
    }
    reckless = [
        r["fact"]
        for r in CANDIDATE["facts"]
        if r["component_key"] == "reckless_attack"
        and r["fact"]["family"] == "advantage"
    ]
    assert sorted((f["roll"]["actor"], f.get("attack_ability")) for f in reckless) == [
        ("against_subject", None),
        ("subject", "strength"),
    ]
    strength = fact_from_payload(next(f for f in reckless if f.get("attack_ability")))
    save = dataclasses.replace(
        strength.roll, context=type(strength.roll.context)("saving_throw")
    )
    found = fact_invariant_violations(dataclasses.replace(strength, roll=save))
    assert any("attack roll only" in x for x in found), found
    costs = {r["component_key"]: r["fact"]["dice"] for r in rows("die_cost")}
    assert costs == dict.fromkeys(choice["cunning_strike"], 1)
    # Placement: a class feature now holds a per-use choice; a species never.
    cs = only("effect_option_choice", "cunning_strike")
    assert not feature_effect_placement_violations([cs], RecordKind.CLASS_FEATURE, "c")
    assert not feature_effect_placement_violations([cs], RecordKind.GLOSSARY_RULE, "c")
    assert feature_effect_placement_violations([cs], RecordKind.SPECIES, "c")
    for family, component in (
        ("feature_trigger", "reckless_attack"),
        ("die_cost", "trip_cost_1d6"),
    ):
        f = only(family, component)
        assert feature_effect_placement_violations([f], RecordKind.SPECIES, "c")
        assert feature_effect_placement_violations(
            [f, f], RecordKind.CLASS_FEATURE, "c"
        )
    assert fact_invariant_violations(
        dataclasses.replace(only("die_cost", "trip_cost_1d6"), dice=0)
    )
    # Relational: a die cost forgoes the dice of an extra_damage_dice; a choice
    # names sibling components.
    moved = [
        (
            dict(
                f,
                fact=dict(
                    f["fact"], forgone_from=ref_to("classes.rogue.sneak_attack", "x")
                ),
            )
            if f["fact"]["family"] == "die_cost"
            else (
                dict(f, fact=dict(f["fact"], options=["addle", "push", "nope"]))
                if f["component_key"] == "open_hand_technique"
                and f["fact"]["family"] == "effect_option_choice"
                else f
            )
        )
        for f in CANDIDATE["facts"]
    ]
    found = _validate_feature_effects(with_c28(base(), moved))
    assert any("die_cost.forgone_from" in x for x in found), found
    assert any("nope" in x for x in found), found


def test_group_f1_items_as_printed() -> None:
    lights = {
        r["component_key"]: (
            r["fact"]["bright_radius_ft"],
            r["fact"]["dim_beyond_ft"],
            (r["fact"]["lasts"] or {}).get("amount"),
            (r["fact"]["fuel"] or {}).get("component_key"),
        )
        for r in rows("light_emission")
    }
    assert lights == {
        "candle": (5, 5, 1, None),
        "lamp": (15, 30, None, "oil"),
        "lantern_hooded": (30, 30, None, "oil"),
        "torch": (20, 20, 1, None),
        "sacred_weapon": (20, 20, None, None),
        # Inc12 (group H12): a 60-foot Cone, ``cone`` set.
        "lantern_bullseye": (60, 60, None, "oil"),
    }
    bb = only("area_hazard", "ball_bearings")
    cal = only("area_hazard", "caltrops")
    assert (bb.square_ft, bb.within_ft, bb.level, bb.save_dc) == (10, 10, True, 10)
    assert bb.on_failure_condition == "prone" and bb.speed_zero_until is None
    assert (cal.square_ft, cal.within_ft, cal.level, cal.save_dc) == (5, 5, False, 15)
    assert (cal.on_failure_damage, cal.on_failure_damage_type) == (1, "piercing")
    assert cal.speed_zero_until.turn_of == "target" and cal.on_failure_condition is None
    assert bb.recover_minutes == cal.recover_minutes == 10
    for fact, bad, needle in (
        (cal, {"on_failure_damage_type": None}, "together"),
        (bb, {"on_failure_condition": None}, "a condition, or"),
        (cal, {"on_failure_condition": bb.on_failure_condition}, "a condition, or"),
        (bb, {"save_dc": 0}, "least source-valid"),
    ):
        found = fact_invariant_violations(dataclasses.replace(fact, **bad))
        assert any(needle in x for x in found), found
    torch = only("light_emission", "torch")
    for kind in (RecordKind.EQUIPMENT, RecordKind.CLASS_FEATURE):
        assert not feature_effect_placement_violations([torch], kind, "c")
    assert feature_effect_placement_violations([torch], RecordKind.SPECIES, "c")
    assert feature_effect_placement_violations([bb], RecordKind.CLASS_FEATURE, "c")
    crowbar = only("advantage", "crowbar")
    assert (crowbar.roll.context, crowbar.roll.ability) == ("ability_check", "strength")
    moved = [
        (
            dict(f, fact=dict(f["fact"], fuel=ref_to("glossary.utilize", "x")))
            if f["component_key"] == "lamp"
            else (
                dict(f, fact=dict(f["fact"], action="glossary.nope"))
                if f["component_key"] == "caltrops"
                else f
            )
        )
        for f in CANDIDATE["facts"]
    ]
    found = _validate_feature_effects(with_c28(base(), moved))
    assert any("light_emission.fuel" in x for x in found), found
    assert any("area_hazard.action names glossary.nope" in x for x in found), found


def test_group_f2_light_levels_and_senses() -> None:
    levels = sorted(
        (r["record_key"], r["fact"]["level"], r["fact"]["obscurement"])
        for r in rows("light_level")
    )
    assert levels == [
        ("glossary.bright_light", "bright_light", None),
        ("glossary.darkness", "darkness", "heavily_obscured"),
        ("glossary.dim_light", "dim_light", "lightly_obscured"),
        ("play.exploration", "bright_light", None),
        ("play.exploration", "darkness", "heavily_obscured"),
        ("play.exploration", "dim_light", "lightly_obscured"),
    ]
    senses = {
        (r["record_key"], r["fact"]["rule"])
        for r in rows("perception_rule")
        if r["record_key"].split(".")[1]
        in ("darkvision", "blindsight", "truesight", "tremorsense")
    }
    assert len(senses) == 9
    assert ("glossary.truesight", "sees_invisible_in_range") in senses
    assert ("glossary.blindsight", "sees_invisible_in_range") in senses
    dim = [
        fact_from_payload(r["fact"])
        for r in rows("light_level")
        if r["record_key"] == "play.exploration"
    ]
    assert not feature_effect_placement_violations(dim, RecordKind.GENERAL_RULE, "c")
    assert feature_effect_placement_violations(dim, RecordKind.CLASS_FEATURE, "c")
    assert feature_effect_placement_violations(
        [dim[0], dim[0]], RecordKind.GENERAL_RULE, "c"
    )
    # The new member is refused under schema 39; the old one is not.
    lightly = next(f for f in dim if f.obscurement == "lightly_obscured")
    assert post_schema_3_violations(lightly.obscurement, SCHEMA_39_VERSION)
    heavily = next(f for f in dim if f.obscurement == "heavily_obscured")
    assert not post_schema_3_violations(heavily.obscurement, SCHEMA_39_VERSION)


def blinded_by_obscurement(component: Any, answers: dict[str, bool | None]) -> bool:
    """Reference consumer (test-only): a qualified condition_effect applies
    only when the GM answers every perception relation it is qualified by
    True. An unanswered relation (None or absent) fails closed: no Blinded."""
    (fact,) = [f for f in component.facts if f.FAMILY.value == "condition_effect"]
    quals = [q for q in component.fact_qualifiers if q.fact_key == fact_key(fact)]
    if not quals:
        return True
    return all(answers.get(q.applies_when.perception.value) is True for q in quals)


def test_heavily_obscured_blinds_only_while_trying_to_see() -> None:
    """Codex review 06:06: never Blinded for being in the space."""
    draft = c28_draft()
    by = {(c.record_key, c.semantic_key): c for c in draft.components}
    looking = {"trying_to_see_into_obscured_space": True}
    for key in (
        ("glossary.heavily_obscured", "heavily_obscured"),
        ("play.exploration", "heavily_obscured"),
    ):
        comp = by[key]
        assert len(comp.fact_qualifiers) == 1, key
        assert blinded_by_obscurement(comp, looking)
        assert not blinded_by_obscurement(
            comp, {"trying_to_see_into_obscured_space": False}
        )
        # An occupant the GM gives no answer for is not Blinded.
        assert not blinded_by_obscurement(comp, {})
        assert not blinded_by_obscurement(comp, {"check_requires_sight": True})
    # Without the qualifier the consumer would blind every occupant: the
    # recorded C27 component (no C28 qualifier) shows the defect it closes.
    bare = {(c.record_key, c.semantic_key): c for c in base().components}
    assert blinded_by_obscurement(bare[("play.exploration", "heavily_obscured")], {})
    assert post_schema_3_violations(
        type(
            by[("play.exploration", "heavily_obscured")]
            .fact_qualifiers[0]
            .applies_when.perception
        )("trying_to_see_into_obscured_space"),
        SCHEMA_39_VERSION,
    )


def test_group_g1_starting_kits_as_printed() -> None:
    kits = {
        r["record_key"]: fact_from_payload(r["fact"])
        for r in rows("starting_equipment")
    }
    assert len(kits) == 10
    fighter = kits["classes.fighter"]
    assert [(o.label, o.gold_pieces) for o in fighter.options] == [
        ("A", 4),
        ("B", 11),
        ("C", 155),
    ]
    assert not fighter.options[2].items
    barb = kits["classes.barbarian"].options[0]
    assert [(i.any_of[0].component_key, i.quantity) for i in barb.items] == [
        ("greataxe", 1),
        ("handaxe", 4),
        ("explorers_pack", 1),
    ]
    monk = kits["classes.monk"].options[0].items[2]
    assert [r.component_key for r in monk.any_of] == [
        "artisans_tools",
        "musical_instrument",
    ]
    assert monk.as_chosen_tool_proficiency
    acolyte = {
        i.any_of[0].component_key: i
        for i in kits["character_origins.acolyte"].options[0].items
    }
    assert acolyte["book"].detail == "prayers" and acolyte["parchment"].quantity == 10
    soldier = {
        i.any_of[0].component_key: i
        for i in kits["character_origins.soldier"].options[0].items
    }
    assert soldier["gaming_set"].as_chosen_tool_proficiency
    ranger = {
        i.any_of[0].component_key: i for i in kits["classes.ranger"].options[0].items
    }
    assert ranger["druidic_focus"].detail == "sprig of mistletoe"
    assert ranger["arrows"].quantity == 20
    # Shape refusals.
    one = dataclasses.replace(kits["classes.rogue"], options=fighter.options[:1])
    assert any("two or more" in x for x in fact_invariant_violations(one))
    empty = dataclasses.replace(fighter.options[2], gold_pieces=0)
    found = fact_invariant_violations(
        dataclasses.replace(fighter, options=(*fighter.options[:2], empty))
    )
    assert any("gives nothing" in x for x in found), found
    pick = dataclasses.replace(monk, as_chosen_tool_proficiency=False)
    a = dataclasses.replace(
        kits["classes.monk"].options[0],
        items=(*kits["classes.monk"].options[0].items[:2], pick),
    )
    found = fact_invariant_violations(
        dataclasses.replace(
            kits["classes.monk"], options=(a, kits["classes.monk"].options[1])
        )
    )
    assert any("chosen tool" in x for x in found), found
    # Placement: a class or a background, nowhere else.
    for kind in (RecordKind.CLASS, RecordKind.BACKGROUND):
        assert not feature_effect_placement_violations([fighter], kind, "c")
    assert feature_effect_placement_violations([fighter], RecordKind.SPECIES, "c")
    # Relational: every item is an equipment component of this release.
    moved = [
        (
            dict(
                f,
                fact=json.loads(
                    json.dumps(f["fact"]).replace(
                        '"component_key": "greataxe"', '"component_key": "greataxx"'
                    )
                ),
            )
            if f["fact"]["family"] == "starting_equipment"
            else f
        )
        for f in CANDIDATE["facts"]
    ]
    found = _validate_feature_effects(with_c28(base(), moved))
    assert any("greataxx" in x for x in found), found


def test_group_g2_draconic_ancestry_and_breath_weapon() -> None:
    choice = only("trait_choice", "draconic_ancestry")
    table = {o.option: o.damage_type.value for o in choice.options}
    assert len(table) == 10 and table["gold"] == "fire" and table["white"] == "cold"
    # C27's Damage Resistance grants, one per chosen option, agree with the table.
    (resist,) = [
        c
        for c in base().components
        if (c.record_key, c.semantic_key)
        == ("character_origins.dragonborn", "damage_resistance")
    ]
    granted = {f.chosen.option: f.damage_type.value for f in resist.facts}
    assert granted == table
    bw = only("area_save_attack", "breath_weapon")
    assert [(a.shape.value, a.size_ft, a.width_ft) for a in bw.areas] == [
        ("cone", 15, None),
        ("line", 30, 5),
    ]
    assert (bw.save_ability.value, bw.dc.base, bw.dc.ability.value) == (
        "dexterity",
        8,
        "constitution",
    )
    assert bw.dc.plus_proficiency_bonus and bw.half_on_success
    assert [(r.level, r.count) for r in bw.dice_by_character_level] == [
        (1, 1),
        (5, 2),
        (11, 3),
        (17, 4),
    ]
    assert bw.damage_type_from.component_key == "draconic_ancestry"
    uses = only("uses_by_proficiency_bonus", "breath_weapon")
    assert [k.value for k in uses.regained_on_finishing] == ["long_rest"]

    # Relational: a damage_type_from choice gives a type on every option, and
    # every ChosenOption naming the choice (C27's grants too) names an option.
    def untyped(f: dict[str, Any]) -> dict[str, Any]:
        if f["component_key"] != "draconic_ancestry":
            return f
        bare = json.loads(json.dumps(f["fact"]))
        bare["options"][0]["damage_type"] = None
        bare["options"][1]["option"] = "blu"
        return dict(f, fact=bare)

    found = _validate_feature_effects(
        with_c28(base(), [untyped(f) for f in CANDIDATE["facts"]])
    )
    assert any("do not each give a damage type" in x for x in found), found
    assert any("option 'blue'" in x for x in found), found
    # Nested int domains hold under the new family.
    flat = dataclasses.replace(
        bw, areas=(dataclasses.replace(bw.areas[0], size_ft=0), bw.areas[1])
    )
    zero = dataclasses.replace(
        bw,
        dice_by_character_level=(
            dataclasses.replace(bw.dice_by_character_level[0], count=0),
            *bw.dice_by_character_level[1:],
        ),
    )
    for bad in (flat, zero):
        assert post_schema_3_violations(
            bad, SCHEMA_40_VERSION
        ) or fact_invariant_violations(bad), bad
    # Shape refusals.
    one = dataclasses.replace(choice, options=choice.options[:1])
    assert fact_invariant_violations(one)
    twice = dataclasses.replace(choice, options=(*choice.options, choice.options[0]))
    assert fact_invariant_violations(twice)
    down = dataclasses.replace(
        bw, dice_by_character_level=tuple(reversed(bw.dice_by_character_level))
    )
    assert fact_invariant_violations(down)
    # Placement: a species only.
    assert not feature_effect_placement_violations([bw], RecordKind.SPECIES, "c")
    assert feature_effect_placement_violations([bw], RecordKind.CLASS_FEATURE, "c")
    assert feature_effect_placement_violations([choice], RecordKind.CLASS, "c")
    # Relational: damage_type_from must hold a trait_choice.
    moved = [
        (
            dict(
                f,
                fact=dict(
                    f["fact"],
                    damage_type_from=ref_to(
                        "character_origins.dragonborn", "damage_resistance"
                    ),
                ),
            )
            if f["fact"]["family"] == "area_save_attack"
            else f
        )
        for f in CANDIDATE["facts"]
    ]
    found = _validate_feature_effects(with_c28(base(), moved))
    assert any("damage_type_from" in x for x in found), found


def test_group_h1_endings_and_imbued_weapon() -> None:
    ends = {r["record_key"]: r["fact"]["on"] for r in rows("effect_ends_on")}
    assert ends["glossary.dodge"] == ["has_incapacitated_condition", "speed_is_zero"]
    assert ends["glossary.hide"] == [
        "makes_sound_louder_than_whisper",
        "found_by_enemy",
        "makes_attack_roll",
        "casts_spell_with_verbal_component",
    ]
    sw = "classes.paladin.oath_of_devotion.sacred_weapon"
    assert ends[sw] == ["feature_used_again", "subject_ends_it", "weapon_not_carried"]
    # Dodge's component stays structured (a fact beside accepted provenance).
    assert {
        (m["record_key"], m["component_key"])
        for m in CANDIDATE["facts_added_to_structured"]
    } == {("glossary.dodge", "benefits_lost")}
    imbue = only("imbued_weapon")
    assert (imbue.attack_bonus_ability.value, imbue.minimum_bonus) == ("charisma", 1)
    assert imbue.alternative_damage_type.value == "radiant"
    assert (imbue.lasts.amount, imbue.lasts.unit.value) == (10, "minute")
    dodge = fact_from_payload(rows("effect_ends_on")[0]["fact"])
    for bad in ((), dodge.on[::-1], dodge.on * 2):
        assert fact_invariant_violations(dataclasses.replace(dodge, on=bad)), bad
    assert not feature_effect_placement_violations(
        [dodge], RecordKind.GLOSSARY_RULE, "c"
    )
    assert not feature_effect_placement_violations(
        [dodge], RecordKind.CLASS_FEATURE, "c"
    )
    assert feature_effect_placement_violations([dodge], RecordKind.SPECIES, "c")
    assert feature_effect_placement_violations([imbue], RecordKind.GLOSSARY_RULE, "c")


def test_group_h2_giant_ancestry_is_option_scoped_and_coherent() -> None:
    choice = only("trait_choice", "giant_ancestry")
    table = {o.option: o.damage_type for o in choice.options}
    assert list(table) == [
        "clouds_jaunt",
        "fires_burn",
        "frosts_chill",
        "hills_tumble",
        "stones_endurance",
        "storms_thunder",
    ]
    benefits = [fact_from_payload(r["fact"]) for r in rows("ancestry_benefit")]
    assert [b.chosen.option for b in benefits] == list(table)
    # Six facts, six keys: the option is part of each benefit's identity.
    assert len({fact_key(b) for b in benefits}) == 6
    by = {b.chosen.option: b for b in benefits}
    assert by["frosts_chill"].speed_reduction_ft == 10
    assert by["hills_tumble"].target_max_size.value == "large"
    assert by["stones_endurance"].plus_ability.value == "constitution"
    for b in benefits:
        assert b.damage_type == table[b.chosen.option]
    # Several per component, on a species (a sheet grant).
    assert not feature_effect_placement_violations(benefits, RecordKind.SPECIES, "c")
    # Shape: each kind states exactly its fields; a rider names both halves.
    fire = by["fires_burn"]
    assert fact_invariant_violations(dataclasses.replace(fire, distance_ft=30))
    assert fact_invariant_violations(dataclasses.replace(fire, speed_reduction_ft=10))
    assert fact_invariant_violations(
        dataclasses.replace(by["clouds_jaunt"], distance_ft=None)
    )

    # Relational: an option the choice lacks, a type the option does not give,
    # and Breath Weapon may not take its type from this choice (untyped rows).
    def mutate(f: dict[str, Any]) -> dict[str, Any]:
        fact = json.loads(json.dumps(f["fact"]))
        if fact["family"] == "ancestry_benefit":
            if fact["chosen"]["option"] == "fires_burn":
                fact["damage_type"] = "cold"
            if fact["chosen"]["option"] == "clouds_jaunt":
                fact["chosen"]["option"] = "cloud_jaunt"
            if fact["chosen"]["option"] == "frosts_chill":
                # A typed benefit moved onto an untyped option.
                fact["chosen"]["option"] = "hills_tumble"
        if fact["family"] == "area_save_attack":
            fact["damage_type_from"] = ref_to(
                "character_origins.goliath", "giant_ancestry"
            )
        return dict(f, fact=fact)

    found = _validate_feature_effects(
        with_c28(base(), [mutate(f) for f in CANDIDATE["facts"]])
    )
    assert any("not option fires_burn's damage type" in x for x in found), found
    assert any("not option hills_tumble's damage type" in x for x in found), found
    assert any("option 'cloud_jaunt'" in x for x in found), found
    assert any("do not each give a damage type" in x for x in found), found


def test_group_h3_species_activations_and_allowances() -> None:
    acts = {
        r["component_key"]: fact_from_payload(r["fact"])
        for r in rows("species_activation")
    }
    flight = acts["draconic_flight"]
    assert flight.from_character_level == 5 and flight.fly_speed_equal_to_speed
    assert flight.ends_when_subject_chooses
    assert flight.ends_on_condition.value == "incapacitated"
    stone = acts["stonecunning"]
    assert (stone.sense.value, stone.sense_range_ft) == ("tremorsense", 60)
    assert stone.sense_requires_stone and stone.from_character_level is None
    large = acts["large_form"]
    assert large.becomes_size.value == "large" and large.requires_space_for_size
    assert large.strength_check_advantage and large.speed_increase_ft == 10
    rush = acts["adrenaline_rush"]
    assert rush.takes == "glossary.dash" and rush.temporary_hit_points_proficiency_bonus
    assert rush.lasts is None
    # Shape refusals.
    assert fact_invariant_violations(
        dataclasses.replace(stone, sense=None, sense_range_ft=None)
    )
    assert fact_invariant_violations(dataclasses.replace(stone, sense_range_ft=None))
    assert fact_invariant_violations(dataclasses.replace(rush, lasts=stone.lasts))
    assert fact_invariant_violations(dataclasses.replace(large, becomes_size=None))
    assert feature_effect_placement_violations([stone], RecordKind.CLASS_FEATURE, "c")
    build = only("advantage", "powerful_build")
    assert build.to_end_condition.value == "grappled"
    assert post_schema_3_violations(build, SCHEMA_39_VERSION)
    assert fact_invariant_violations(
        dataclasses.replace(
            build,
            roll=dataclasses.replace(
                build.roll, context=type(build.roll.context)("saving_throw")
            ),
        )
    )
    allow = {r["component_key"]: r["fact"]["allowance"] for r in rows("size_allowance")}
    assert allow == {
        "halfling_nimbleness": "move_through_space_without_stopping",
        "naturally_stealthy": "hide_obscured_by_creature",
    }
    moved = [
        (
            dict(f, fact=dict(f["fact"], takes="glossary.nope"))
            if f["component_key"] == "adrenaline_rush"
            and f["fact"]["family"] == "species_activation"
            else f
        )
        for f in CANDIDATE["facts"]
    ]
    found = _validate_feature_effects(with_c28(base(), moved))
    assert any("takes names glossary.nope" in x for x in found), found


def test_group_h4_monk_packages_charge_only_their_mode() -> None:
    packs = {
        r["component_key"]: fact_from_payload(r["fact"])
        for r in rows("bonus_action_package")
    }
    flurry = packs["flurry_of_blows"]
    assert (flurry.takes, flurry.times, flurry.uses_of) == (
        ("glossary.unarmed_strike",),
        2,
        None,
    )
    pd = packs["patient_defense"]
    assert pd.takes == ("glossary.disengage", "glossary.dodge") and pd.uses == 1
    sotw = packs["step_of_the_wind"]
    assert sotw.takes == ("glossary.dash", "glossary.disengage")
    assert sotw.jump_distance_doubled and not pd.jump_distance_doubled
    free = {
        r["component_key"]: r["fact"]["grants"]
        for r in rows("bonus_action_grant")
        if r["record_key"] == "classes.monk.monks_focus"
    }
    assert free == {
        "patient_defense": ["glossary.disengage"],
        "step_of_the_wind": ["glossary.dash"],
    }
    assert fact_invariant_violations(dataclasses.replace(pd, times=2))
    assert fact_invariant_violations(dataclasses.replace(pd, uses=None))
    assert fact_invariant_violations(dataclasses.replace(pd, takes=pd.takes[::-1]))
    heal = only("healing", "uncanny_metabolism")
    assert heal.dice is None and heal.plus_class_level == "classes.monk"
    assert heal.die_from.component_key == "martial_arts_die"
    assert fact_invariant_violations(dataclasses.replace(heal, plus_class_level=None))
    assert post_schema_3_violations(heal, SCHEMA_39_VERSION)

    # Relational: a package charged twice (own cost beside Flurry's
    # feature_use_cost), or not at all; a die from a component without one.
    def mutate(f: dict[str, Any]) -> dict[str, Any]:
        fact = dict(f["fact"])
        if fact["family"] == "bonus_action_package":
            if f["component_key"] == "flurry_of_blows":
                fact["uses_of"], fact["uses"] = fact_payload(pd)["uses_of"], 1
            if f["component_key"] == "patient_defense":
                fact["uses_of"], fact["uses"] = None, None
        if fact["family"] == "healing" and "die_from" in fact:
            fact["die_from"] = ref_to("classes.monk.monks_focus", "monks_focus")
        return dict(f, fact=fact)

    found = _validate_feature_effects(
        with_c28(base(), [mutate(f) for f in CANDIDATE["facts"]])
    )
    charged = [x for x in found if "exactly one" in x]
    assert len(charged) == 2, found
    assert any("healing.die_from" in x for x in found), found


def test_group_h5_feat_rules_once_each_on_feats_only() -> None:
    feat_rules = [fact_from_payload(r["fact"]) for r in rows("feat_rule")]
    assert sorted(r.rule.value for r in feat_rules) == sorted(
        m.value for m in type(feat_rules[0].rule)
    )
    by_feat = {(r["record_key"], r["fact"]["rule"]) for r in rows("feat_rule")}
    assert ("feats.alert", "initiative_swap_with_willing_ally") in by_feat
    assert ("feats.savage_attacker", "weapon_damage_dice_twice_once_per_turn") in (
        by_feat
    )
    assert not feature_effect_placement_violations(feat_rules[:1], RecordKind.FEAT, "c")
    assert feature_effect_placement_violations(feat_rules[:1], RecordKind.CLASS, "c")
    # Distinct rules may share a component; the same rule twice may not.
    assert not feature_effect_placement_violations(feat_rules[:2], RecordKind.FEAT, "c")
    assert feature_effect_placement_violations(
        [feat_rules[0], feat_rules[0]], RecordKind.FEAT, "c"
    )


def test_group_h6_items_coins_and_gear_as_printed() -> None:
    saves = {
        r["component_key"]: fact_from_payload(r["fact"])
        for r in rows("thrown_item_save")
    }
    holy, oil = saves["holy_water"], saves["oil"]
    assert [t.value for t in holy.only_creature_types] == ["fiend", "undead"]
    assert holy.must_see_target and holy.coating is None
    assert oil.damage is None and oil.objects_too
    assert (oil.coating.extra_fire_damage, oil.coating.dries_after_minutes) == (5, 1)
    assert fact_invariant_violations(dataclasses.replace(oil, coating=None))
    assert fact_invariant_violations(
        dataclasses.replace(holy, only_creature_types=holy.only_creature_types[::-1])
    )
    assert fact_invariant_violations(dataclasses.replace(holy, damage_type=None))
    coins = only("coin_values")
    assert [r.coin.value for r in coins.rows] == ["cp", "sp", "ep", "gp", "pp"]
    swapped = dataclasses.replace(coins, rows=coins.rows[::-1])
    assert fact_invariant_violations(swapped)
    assert only("coin_weight").coins_per_pound == 50
    rope = only("binding", "rope")
    assert rope.escape_dc == 15 and rope.legs_bound_condition.value == "restrained"
    gear = only("gear_catalogue", "adventuring_gear_table")
    assert len(gear.rows) == 82
    unbound = [r.item for r in gear.rows if r.component is None]
    assert unbound == ["Spell Scroll (Cantrip)", "Spell Scroll (Level 1)"]
    # Coherence: every adventuring-gear kit item is priced by the catalogue,
    # except Arrows, which the table prices only through its Ammunition row.
    priced = {
        (r.component.record_key, r.component.component_key)
        for r in gear.rows
        if r.component
    }
    kit_gear = {
        (a["record_key"], a["component_key"])
        for r in rows("starting_equipment")
        for o in r["fact"]["options"]
        for i in o["items"]
        for a in i["any_of"]
        if a["record_key"].startswith("equipment.adventuring_gear")
    }
    assert kit_gear - priced == {("equipment.adventuring_gear.arrows", "arrows")}

    # Relational: a gear row, a fuel holder and a light mode each need their
    # equipment component; a light mode needs a light emission beside it.
    def mutate(f: dict[str, Any]) -> list[dict[str, Any]]:
        text = json.dumps(f["fact"])
        fam = f["fact"]["family"]
        if fam == "gear_catalogue":
            text = text.replace(
                '"component_key": "crowbar"', '"component_key": "crowbax"'
            )
        if fam == "fuel_duration":
            text = text.replace('"component_key": "lamp"', '"component_key": "lampx"')
        if fam == "light_emission" and f["component_key"] == "lantern_hooded":
            return []
        return [dict(f, fact=json.loads(text))]

    draft = with_c28(base(), [g for f in CANDIDATE["facts"] for g in mutate(f)])
    found = _validate_feature_effects(draft)
    assert any("crowbax" in x for x in found), found
    assert any("lampx" in x for x in found), found
    assert any("light_mode" in x for x in found), found


def test_group_h7_frenzy_oath_dc_checks_improvised_and_languages() -> None:
    frenzy = only("bonus_dice_damage", "frenzy")
    assert frenzy.die.value == "d6" and frenzy.count_of.component_key == "rage_damage"
    assert (frenzy.while_active, frenzy.after_using) == (
        "classes.barbarian.rage",
        "classes.barbarian.reckless_attack",
    )
    assert frenzy.first_target_hit_on_turn and frenzy.damage_type_of_attack
    oath = only("feature_save_dc", "channel_divinity")
    assert (oath.dc.ability.value, oath.dc.base) == ("charisma", 8)
    assert not [
        r for r in CANDIDATE["facts"] if r["component_key"] == "breaking_your_oath"
    ]
    checks = {r["component_key"]: r["fact"] for r in rows("ability_check")}
    assert {k: v["ability"] for k, v in checks.items()} == {
        "search_check": "wisdom",
        "study_check": "intelligence",
    }
    assert {v["dc_kind"] for v in checks.values()} == {"gamemaster_set"}
    improvised = {
        r["component_key"]: fact_from_payload(r["fact"])
        for r in rows("improvised_weapon")
    }
    assert improvised["damage"].damage.count == 1
    rng = improvised["range"]
    assert (rng.normal_range_ft, rng.long_range_ft) == (20, 60)
    assert fact_invariant_violations(dataclasses.replace(rng, long_range_ft=None))
    assert fact_invariant_violations(dataclasses.replace(rng, long_range_ft=20))
    assert fact_invariant_violations(
        dataclasses.replace(
            improvised["proficiency"], damage=improvised["damage"].damage
        )
    )
    cant = only("language_grant", "thieves_cant")
    assert cant.known == ("Thieves' Cant",) and cant.choose == 1
    deft = only("language_grant", "languages")
    assert deft.known == () and deft.choose == 2
    assert fact_invariant_violations(dataclasses.replace(deft, choose=0))
    assert fact_invariant_violations(dataclasses.replace(deft, from_tables=()))
    # Placement: improvised rules on a glossary rule, languages on a feature.
    assert feature_effect_placement_violations([rng], RecordKind.CLASS_FEATURE, "c")
    assert feature_effect_placement_violations([deft], RecordKind.GLOSSARY_RULE, "c")

    # Relational: Frenzy's count holds the Rage Damage bonus, its gates are
    # records, and a language table is a component of this release.
    def mutate(f: dict[str, Any]) -> dict[str, Any]:
        fact = dict(f["fact"])
        if fact["family"] == "bonus_dice_damage":
            fact["count_of"] = ref_to("classes.barbarian.rage", "rage")
            fact["after_using"] = "classes.barbarian.reckless_attackx"
        if fact["family"] == "language_grant" and f["component_key"] == "languages":
            fact["from_tables"] = [
                ref_to("character_creation.create_your_character", "exotic_languages")
            ]
        return dict(f, fact=fact)

    found = _validate_feature_effects(
        with_c28(base(), [mutate(f) for f in CANDIDATE["facts"]])
    )
    assert any("count_of" in x for x in found), found
    assert any("reckless_attackx" in x for x in found), found
    assert any("exotic_languages" in x for x in found), found


def test_group_h8_costs_martial_options_help_and_potion() -> None:
    # Active species: each activation's printed Bonus Action, and each Giant
    # Ancestry benefit's own cost (none for the on-hit benefits).
    costs = {
        r["component_key"]: r["fact"]["cost"]
        for r in rows("action_economy")
        if r["record_key"].startswith("character_origins.")
    }
    assert costs == {
        "draconic_flight": "bonus_action",
        "stonecunning": "bonus_action",
        "large_form": "bonus_action",
    }
    giant = {
        r["fact"]["chosen"]["option"]: r["fact"]["cost"]
        for r in rows("ancestry_benefit")
    }
    assert giant == {
        "clouds_jaunt": "bonus_action",
        "fires_burn": None,
        "frosts_chill": None,
        "hills_tumble": None,
        "stones_endurance": "reaction",
        "storms_thunder": "reaction",
    }
    jaunt = next(
        fact_from_payload(r["fact"])
        for r in rows("ancestry_benefit")
        if r["fact"]["chosen"]["option"] == "clouds_jaunt"
    )
    assert fact_invariant_violations(dataclasses.replace(jaunt, cost=None))
    # Hunter's Prey: a standing choice of two sibling options, swapped on rests.
    prey = only("feature_option_selection", "hunters_prey")
    assert prey.options == ("colossus_slayer", "horde_breaker")
    assert [r.value for r in prey.replace_on_finishing] == ["short_rest", "long_rest"]
    assert fact_invariant_violations(
        dataclasses.replace(prey, options=prey.options[:1])
    )
    slayer = only("weapon_hit_extra_damage", "colossus_slayer")
    assert slayer.dice.count == 1 and slayer.target_missing_hit_points
    assert slayer.once_per_turn
    horde = only("follow_up_attack", "horde_breaker")
    assert horde.within_ft_of_original_target == 5
    assert horde.target_not_attacked_this_turn
    # Cunning Strike's die-cost rule and the Poisoner's Kit.
    rule = only("die_cost_rule", "cunning_strike")
    assert rule.forgone_from.component_key == "sneak_attack"
    assert rule.removed_before_rolling and rule.effect_after_damage_dealt
    kit = only("item_possession_requirement", "poison_cost_1d6")
    assert kit.item.component_key == "poisoners_kit"
    # Fast Hands: one Bonus Action, one of two sibling options per use.
    hands = {
        r["fact"]["family"]: r["fact"]
        for r in CANDIDATE["facts"]
        if r["component_key"] == "fast_hands"
    }
    assert hands["action_economy"]["cost"] == "bonus_action"
    assert hands["effect_option_choice"]["options"] == [
        "sleight_of_hand",
        "use_an_object",
    ]
    soh = only("skill_check_use", "sleight_of_hand")
    assert [u.value for u in soh.uses] == [
        "pick_a_lock",
        "disarm_a_trap",
        "pick_a_pocket",
    ]
    assert fact_invariant_violations(dataclasses.replace(soh, tool=None))
    assert fact_invariant_violations(dataclasses.replace(soh, uses=soh.uses[2:]))
    # Help: the accepted ability-check Advantage (key unchanged) is qualified
    # in its own option by the helper's chosen proficiency; the attack-roll
    # option is not.
    (help_q,) = [
        q for q in CANDIDATE["fact_qualifiers"] if q["record_key"] == "glossary.help"
    ]
    assert help_q["option_key"] == "assist_ability_check"
    assert help_q["applies_when"]["kind"] == "roll_with_helpers_chosen_proficiency"
    assistance = next(
        c
        for c in c28_draft().components
        if (c.record_key, c.semantic_key) == ("glossary.help", "assistance")
    )
    by_option = {
        o.semantic_key: [f for f in o.facts if isinstance(f, AdvantageFact)]
        for o in assistance.options
    }
    (check_adv,) = by_option["assist_ability_check"]
    (attack_adv,) = by_option["assist_attack_roll"]
    when = assistance.qualifier_for(check_adv, "assist_ability_check")
    assert when is not None and when.kind.value == (
        "roll_with_helpers_chosen_proficiency"
    )
    assert assistance.qualifier_for(attack_adv, "assist_attack_roll") is None
    assert assistance.qualifier_for(check_adv, "") is None
    potion = only("item_administer", "potion_of_healing")
    assert potion.within_ft == 5
    # Placement.
    assert feature_effect_placement_violations([prey], RecordKind.SPECIES, "c")
    assert feature_effect_placement_violations([potion], RecordKind.CLASS_FEATURE, "c")

    # Relational refusals, one per new reference.
    def mutate(f: dict[str, Any]) -> dict[str, Any]:
        fact = json.loads(json.dumps(f["fact"]))
        family = fact["family"]
        if family == "feature_option_selection":
            fact["options"] = ["colossus_slayer", "hordebreaker"]
        if family == "die_cost_rule":
            fact["forgone_from"] = ref_to(
                "classes.rogue.cunning_strike", "cunning_strike"
            )
        if family == "item_possession_requirement":
            fact["item"] = ref_to("classes.rogue.cunning_strike", "trip_cost_1d6")
        if family == "skill_check_use":
            fact["tool"] = ref_to("equipment.tools.poisoners_kitx", "poisoners_kitx")
        return dict(f, fact=fact)

    found = _validate_feature_effects(
        with_c28(base(), [mutate(f) for f in CANDIDATE["facts"]])
    )
    for needle in (
        "'hordebreaker'",
        "die_cost_rule.forgone_from",
        "item_possession_requirement.item",
        "skill_check_use.tool",
    ):
        assert any(needle in x for x in found), (needle, found)


def test_group_h9_paragraph_sweep_uses_carrying_and_oil() -> None:
    uses = {
        r["component_key"]: r["fact"]["regained_on_finishing"]
        for r in rows("uses_by_proficiency_bonus")
    }
    assert uses["stonecunning"] == ["long_rest"]
    cap = only("carrying_capacity")
    assert [[s.value for s in r.sizes] for r in cap.rows] == [
        ["tiny"],
        ["small", "medium"],
        ["large"],
        ["huge"],
        ["gargantuan"],
    ]
    tiny = cap.rows[0]
    assert (
        tiny.carry_lb_per_strength.numerator,
        tiny.carry_lb_per_strength.denominator,
    ) == (15, 2)
    assert [r.drag_lb_per_strength.numerator for r in cap.rows] == [
        15,
        30,
        60,
        120,
        240,
    ]
    assert fact_invariant_violations(dataclasses.replace(cap, rows=cap.rows[::-1]))
    swapped = dataclasses.replace(
        tiny,
        carry_lb_per_strength=tiny.drag_lb_per_strength,
        drag_lb_per_strength=tiny.carry_lb_per_strength,
    )
    assert fact_invariant_violations(
        dataclasses.replace(cap, rows=(swapped, *cap.rows[1:]))
    )
    assert only("over_carry_speed_limit").speed_max_ft == 5
    assert only("carrying_size_bonus", "powerful_build").sizes_larger == 1
    fuel = only("fuel_duration", "oil")
    assert fuel.cumulative and fuel.extinguish_action == "glossary.utilize"
    assert fact_invariant_violations(dataclasses.replace(fuel, extinguish_action=None))
    assert feature_effect_placement_violations(
        [only("carrying_size_bonus")], RecordKind.CLASS_FEATURE, "c"
    )

    def mutate(f: dict[str, Any]) -> dict[str, Any]:
        if f["fact"]["family"] == "fuel_duration":
            return dict(f, fact=dict(f["fact"], extinguish_action="glossary.utilise"))
        return f

    found = _validate_feature_effects(
        with_c28(base(), [mutate(f) for f in CANDIDATE["facts"]])
    )
    assert any("glossary.utilise" in x for x in found), found


def test_span_leads_are_per_clause_not_per_line() -> None:
    """Regression (Codex source proof 06:08): clauses sharing a line sit in
    different spans. Keyed by line, :1499's three clauses all got one ID."""
    spec = importlib.util.spec_from_file_location(
        "span_leads", HERE.parent / "candidate/span_leads.py"
    )
    assert spec and spec.loader
    sl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sl)
    src = {"file": "rules-glossary.md", "line": 1499}
    rows = [
        {
            "record_key": "glossary.unarmed_strike",
            "component_key": "grapple_option",
            "source": {**src, "clause": c, "span_lead": {"span_id": i}},
        }
        for c, i in (("a", "s1"), ("b", "s2"))
    ]
    got = sl.index_leads(rows)
    assert {v["span_id"] for v in got.values()} == {"s1", "s2"}
    # Two leads for one clause are refused, never one silently kept.
    clash = sl.index_leads(
        [
            rows[0],
            {
                **rows[0],
                "source": {**rows[0]["source"], "span_lead": {"span_id": "s9"}},
            },
        ]
    )
    assert [v["span_id"] for v in clash.values()] == [None]
    # The written leads: Codex's three spans per line, one per clause.
    leads = json.loads((HERE.parent / "candidate/span_leads.json").read_text("utf-8"))
    per_line: dict[tuple[str, int], set[str]] = {}
    for lead in leads["leads"]:
        for c in lead["clauses"]:
            per_line.setdefault((lead["component"], c["line"]), set()).add(c["span_id"])
    assert per_line[("glossary.unarmed_strike/grapple_option", 1499)] == {
        "3c64d96e-1aa7-5663-bcdf-da663196b7d0",
        "60236c33-e721-514d-93b3-5e3fa565d28a",
        "a07b7230-b3c5-506a-b6d4-f201a2751818",
    }
    assert per_line[("glossary.unarmed_strike/shove_option", 1501)] == {
        "6c896d23-b0f8-501f-8d88-4d73df0e9810",
        "76ab9dbc-1f45-5b68-abd0-d82be18f0ba9",
        "f71e9fd1-73ef-5b60-b59a-a010a575c6be",
    }
    cd = "classes.paladin.channel_divinity"
    assert per_line[(f"{cd}/channel_divinity", 5588)] == {
        "83a80dcc-d2dd-5d4c-a4b9-3adcbf1ce6bd"
    }
    assert per_line[(f"{cd}/divine_sense", 5601)] == {
        "c3212bf5-e9da-5a02-a4da-6feabb3762ab"
    }
    assert not leads["missing"]
    # A table cell is led by its whole captioned table block, exactly.
    kit = {
        d["component"]: d["lead"]
        for d in leads["srd_derived_leads"]
        if d["lead"].get("matched") == "table_block_raw"
    }
    assert kit["classes.barbarian/core_traits"]["block_lines"] == [5, 38]
    assert kit["classes.barbarian/core_traits"]["length"] == 826
    assert len(kit) == 6
    off = sl.table_block_lead(
        sl.DERIVE.oracle_index(json.loads(ORACLE.read_text("utf-8"))),
        ("classes.barbarian", "core_traits"),
        {"file": "classes.md", "line": 34, "clause": "(A) Greataxe"},
    )
    assert off["span_id"] is None


def test_channel_divinity_dc_sits_on_the_span_that_holds_it() -> None:
    """Regression (Codex inc8 --dry, classes.md:5599): the lane led the DC
    sentence to breaking_your_oath's only span [0,551) by a sole-span fit. The
    sentence is span 1fa2affa [554,679), bound to channel_divinity."""
    spec = importlib.util.spec_from_file_location(
        "span_leads", HERE.parent / "candidate/span_leads.py"
    )
    assert spec and spec.loader
    sl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sl)
    import membership

    good, bad = "1fa2affa-50b8-532c-b4fa-feb5ac383033", "43805246"
    cd = "classes.paladin.channel_divinity"
    leads = json.loads((HERE.parent / "candidate/span_leads.json").read_text("utf-8"))
    at_5599 = {
        (lead["component"], c["span_id"])
        for lead in leads["leads"]
        for c in lead["clauses"]
        if c["line"] == 5599
    }
    assert at_5599 == {(f"{cd}/channel_divinity", good)}
    assert not any(bad in str(lead) for lead in leads["leads"])
    # Guard: a lane lead fitted only as a sole bound span is refused.
    row = {
        "record_key": cd,
        "component_key": "breaking_your_oath",
        "source": {
            "file": "classes.md",
            "line": 5599,
            "clause": "x",
            "span_lead": {"span_id": bad, "matched": "sole_bound_span"},
        },
    }
    assert [v["span_id"] for v in sl.index_leads([row]).values()] == [None]
    # The ledger re-homes the lane clause; a correction C27 does not prove is
    # refused (span bound elsewhere, or offsets not holding the clause).
    oracle = json.loads(membership.ORACLE.read_text("utf-8"))
    problems: list[str] = []
    fix = membership.corrections(oracle, problems)
    assert not problems and list(fix.values()) == ["channel_divinity"]
    ledger = json.loads((HERE.parent / "candidate/membership.json").read_text("utf-8"))
    (got,) = [r for r in ledger["rows"] if r["line"] == 5599]
    assert (got["component"], got["origins"], got["status"]) == (
        f"{cd}/channel_divinity",
        ["lane:corrected"],
        "typed",
    )
    entry = json.loads(membership.CORRECTIONS.read_text("utf-8"))["corrections"][0]
    for broken in (
        {**entry, "component": "breaking_your_oath"},
        {**entry, "char_start": 0},
        {**entry, "refused_span_id": good},
    ):
        problems = []
        membership.corrections(oracle, problems, [broken])
        assert problems, broken


def ref_to(record: str, component: str) -> dict[str, str]:
    return {"record_key": record, "component_key": component}


def test_group_c2_species_uses() -> None:
    pb = {
        r["component_key"]: r["fact"]["regained_on_finishing"]
        for r in rows("uses_by_proficiency_bonus")
    }
    assert pb == {
        "breath_weapon": ["long_rest"],
        "giant_ancestry": ["long_rest"],
        "adrenaline_rush": ["short_rest", "long_rest"],
        # Group H9 (paragraph sweep): character-origins.md:178.
        "stonecunning": ["long_rest"],
    }
    assert only("uses_until_rest", "large_form").uses == 1
    dash = only("bonus_action_grant", "adrenaline_rush")
    assert dash.grants == ("glossary.dash",)
    # Bonus Action grants now sit on a species too, never on a creature.
    for kind in (RecordKind.SPECIES, RecordKind.CLASS_FEATURE):
        assert not feature_effect_placement_violations([dash], kind, "c")
    found = feature_effect_placement_violations([dash], RecordKind.CREATURE, "c")
    assert any("a class feature or species" in x for x in found), found
    uses = only("uses_by_proficiency_bonus", "adrenaline_rush")
    assert fact_invariant_violations(
        dataclasses.replace(
            uses, regained_on_finishing=uses.regained_on_finishing[::-1]
        )
    )
    assert post_schema_3_violations(uses, SCHEMA_39_VERSION)


def test_darkvision_member_needs_schema_40() -> None:
    fact = fact_from_payload(rows("sensory_capability")[0]["fact"])
    assert post_schema_3_violations(fact, SCHEMA_39_VERSION)
    sight = dataclasses.replace(fact, sense=type(fact.sense)("sight"))
    assert not post_schema_3_violations(sight, SCHEMA_39_VERSION)


def test_condition_qualifiers_as_printed() -> None:
    by = {
        (q["record_key"], q["applies_when"]["kind"]): q["applies_when"]
        for q in CANDIDATE["fact_qualifiers"]
    }
    assert by[("glossary.grappled", "target_role")]["negated"] is True
    assert by[("glossary.frightened", "perception")]["perception"] == (
        "condition_source_in_line_of_sight"
    )
    assert by[("glossary.dodge", "perception")]["perception"] == (
        "subject_sees_counterpart"
    )
    assert by[("glossary.invisible", "perception")]["negated"] is True
    assert (
        by[("glossary.blinded", "perception")]["perception"] == "check_requires_sight"
    )
    assert by[("glossary.deafened", "perception")]["perception"] == (
        "check_requires_hearing"
    )
    assert by[("glossary.hide", "perception")] == {
        **by[("glossary.hide", "perception")],
        "negated": True,
        "perception": "subject_in_enemy_line_of_sight",
    }
    prone = [
        q for q in CANDIDATE["fact_qualifiers"] if q["record_key"] == "glossary.prone"
    ]
    assert sorted(
        (q["applies_when"]["negated"], q["applies_when"]["value"]) for q in prone
    ) == [
        (False, 5),
        (True, 5),
    ]


def test_species_saves_reuse_dwarven_resilience_shape() -> None:
    rows = {
        (r["record_key"], r["component_key"]): r["fact"]
        for r in CANDIDATE["facts"]
        if r["fact"]["family"] == "condition_save_advantage"
    }
    assert rows == {
        ("character_origins.halfling", "brave"): {
            "family": "condition_save_advantage",
            "state": "advantage",
            "condition": "frightened",
        },
        ("character_origins.elf", "fey_ancestry"): {
            "family": "condition_save_advantage",
            "state": "advantage",
            "condition": "charmed",
        },
    }


def test_values_as_printed() -> None:
    sneak = only("extra_damage_dice")
    assert [r.count for r in sneak.count_by_level] == [
        (level + 1) // 2 for level in range(1, 21)
    ]
    assert (
        sneak.optional and sneak.once_per_turn and sneak.ally_within_ft_of_target == 5
    )
    die = only("damage_die_option")
    assert [r.die.value for r in die.die_by_level] == (
        ["d6"] * 4 + ["d8"] * 6 + ["d10"] * 6 + ["d12"] * 4
    )
    for cls in ("barbarian", "fighter", "monk", "paladin", "ranger"):
        (row,) = [
            r
            for r in rows("action_allowance")
            if r["record_key"] == f"classes.{cls}.extra_attack"
        ]
        assert row["fact"]["count"] == 2
    second_wind = only("healing", "second_wind")
    assert (second_wind.dice.count, second_wind.dice.die.value) == (1, "d10")
    assert second_wind.plus_class_level == "classes.fighter"
    surge = only("action_allowance", "action_surge")
    assert surge.excluding == ("glossary.magic",)


def test_codex_corrections_are_carried() -> None:
    # Bonus Unarmed Strike: no Attack-action prerequisite, only the gate.
    bonus = only("bonus_action_grant", "bonus_unarmed_strike")
    assert bonus.grants == ("glossary.unarmed_strike",)
    assert bonus.while_gate == ComponentReference(
        record_key="classes.monk.martial_arts", component_key="martial_arts"
    )
    # Deflect Attacks: B/P/S in the hit qualifies a TOTAL reduction; redirect
    # only at 0 with 5/60 ft, sight, cover, save and damage terms.
    deflect = only("hit_damage_reduction_reaction", "deflect_attacks")
    assert [t.value for t in deflect.damage_includes_any_of] == [
        "bludgeoning",
        "piercing",
        "slashing",
    ]
    assert deflect.reduces_total_damage and not deflect.halved_round_down
    r = deflect.redirect
    assert r.only_when_reduced_to_zero and r.cost == 1 and r.target_must_be_seen
    assert (r.melee_within_ft, r.ranged_within_ft) == (5, 60)
    assert r.ranged_target_not_behind_total_cover and r.damage_type_of_attack
    assert (r.save_ability.value, r.damage_die_rolls, r.damage_plus_ability.value) == (
        "dexterity",
        2,
        "dexterity",
    )
    # Divine Sense: fixed Bonus Action, types, radius, duration, early end and
    # consecration typed; nothing left to the GameMaster but scene facts.
    sense = only("creature_detection")
    assert [t.value for t in sense.creature_types] == ["celestial", "fiend", "undead"]
    assert (sense.within_ft, sense.lasts_minutes) == (60, 10)
    assert sense.ends_if_incapacitated and sense.detects_consecrated_or_desecrated
    assert only("action_economy", "divine_sense").cost.value == "bonus_action"
    # Steady Aim: a pre-attack Bonus Action with an unmoved precondition.
    assert only("unmoved_this_turn_requirement").requires_not_moved
    assert only("action_economy", "steady_aim").cost.value == "bonus_action"
    # Lay on Hands: amount and 5-point cure combinable in one use.
    pool = only("healing_pool")
    assert pool.cure_combines_with_amount and pool.cure.cost == 5
    assert not pool.cure.restores_hit_points and pool.pool.times == 5
    # Optional flags are per rider, from each clause's own words.
    assert only("failed_check_bonus").optional
    assert (
        only("ability_substitution", "dexterous_attacks").optional
        and only("damage_die_option").optional
    )


# -- seeded refusals --------------------------------------------------------


@pytest.mark.parametrize(
    ("family", "component", "changes", "needle"),
    [
        ("extra_damage_dice", None, {"count_by_level": ()}, "levels 1-20"),
        ("extra_damage_dice", None, {"ally_not": None}, "ally arm states"),
        (
            "extra_damage_dice",
            None,
            {
                "with_advantage": False,
                "ally_within_ft_of_target": None,
                "ally_not": None,
            },
            "",
        ),
        ("weapon_set_benefit_gate", None, {"members": ()}, "names each line once"),
        ("bonus_action_grant", "bonus_unarmed_strike", {"grants": ()}, "names what"),
        ("damage_die_option", None, {"die_by_level": ()}, "levels 1-20"),
        ("ability_substitution", "jumper", {"rolls": ()}, "each roll once"),
        ("unarmed_strike_option", "shove_option", {"push_ft": None}, "a push with"),
        ("unarmed_strike_option", "grapple_option", {"shove_outcomes": ("prone",)}, ""),
        ("grapple_escape", None, {"checks": ()}, "each check once"),
        (
            "hit_damage_reduction_reaction",
            "deflect_attacks",
            {"halved_round_down": True},
            "",
        ),
        (
            "hit_damage_reduction_reaction",
            "deflect_attacks",
            {"damage_includes_any_of": ()},
            "total is reduced",
        ),
        (
            "hit_damage_reduction_reaction",
            "uncanny_dodge",
            {"reduces_total_damage": True},
            "",
        ),
        ("creature_detection", None, {"creature_types": ()}, "names what it detects"),
        ("creature_detection", None, {"within_ft": 0}, "least source-valid"),
        ("feature_use_cost", "sacred_weapon", {"uses": 0}, "least source-valid"),
        ("option_use_cost", None, {"uses": 0}, "least source-valid"),
        ("item_uses", None, {"uses": 0}, "least source-valid"),
        ("item_stabilization", None, {"expends_uses": 0}, "least source-valid"),
        ("hit_point_dice_spend", None, {"minimum_per_die": 0}, "least source-valid"),
    ],
)
def test_shape_refusals(
    family: str, component: str | None, changes: dict[str, Any], needle: str
) -> None:
    fact = only(family, component)
    for k, v in list(changes.items()):
        if isinstance(v, tuple) and v and isinstance(v[0], str):
            hint = type(getattr(fact, k)[0]) if getattr(fact, k) else str
            changes[k] = tuple(hint(x) for x in v)
    found = fact_invariant_violations(dataclasses.replace(fact, **changes))
    assert found and any(needle in x for x in found), found


def test_widening_refusals() -> None:
    ea = fact_from_payload(rows("action_allowance")[0]["fact"])
    assert "instead of" in " ".join(
        fact_invariant_violations(dataclasses.replace(ea, instead_of=None))
    )
    surge = only("action_allowance", "action_surge")
    assert fact_invariant_violations(
        dataclasses.replace(surge, excluding=("glossary.magic", "glossary.magic"))
    )
    heal = only("healing", "second_wind")
    assert fact_invariant_violations(
        HealingFact(flat_amount=2, plus_class_level="classes.fighter")
    )
    assert fact_invariant_violations(dataclasses.replace(heal, plus_class_level="x"))


@pytest.mark.parametrize(
    ("family", "component", "kind"),
    [
        ("extra_damage_dice", None, RecordKind.CLASS_FEATURE),
        ("unarmed_strike_option", "grapple_option", RecordKind.GLOSSARY_RULE),
        ("healing_pool", None, RecordKind.CLASS_FEATURE),
        ("option_use_cost", None, RecordKind.CLASS_FEATURE),
    ],
)
def test_placement(family: str, component: str | None, kind: RecordKind) -> None:
    fact = only(family, component)
    assert not feature_effect_placement_violations([fact], kind, "c")
    other = RecordKind.CREATURE
    assert any(
        "sits only on" in x
        for x in feature_effect_placement_violations([fact], other, "c")
    )
    twice = feature_effect_placement_violations([fact, fact], kind, "c")
    assert any("at most one" in x for x in twice), twice


def test_rest_benefits_are_distinct_and_placed() -> None:
    lr = [fact_from_payload(r["fact"]) for r in rows("rest_benefit")][:3]
    assert not feature_effect_placement_violations(lr, RecordKind.GLOSSARY_RULE, "c")
    assert feature_effect_placement_violations(
        [lr[0], lr[0]], RecordKind.GLOSSARY_RULE, "c"
    )
    assert feature_effect_placement_violations(lr, RecordKind.CLASS_FEATURE, "c")


@pytest.mark.parametrize(
    ("drop", "needle"),
    [
        # A relation broken in the base: the gate, the Focus uses, the escape
        # option, the Reaction economy and the Grappled beside a grapple.
        (("classes.monk.martial_arts", "martial_arts"), "weapon_set_benefit_gate"),
        (("classes.monk.monks_focus", "monks_focus"), "holding feature_uses"),
        (("glossary.unarmed_strike", "grapple_option"), "unarmed_strike_option"),
        (("classes.rogue.uncanny_dodge", "uncanny_dodge"), "Reaction action_economy"),
        (("classes.fighter.second_wind", "second_wind"), "holding feature_uses"),
    ],
)
def test_relations_refuse_when_broken(drop: tuple[str, str], needle: str) -> None:
    kept = [
        f
        for f in CANDIDATE["facts"]
        if (f["record_key"], f["component_key"]) != drop
        or (drop[1] in ("uncanny_dodge",) and f["fact"]["family"] != "action_economy")
    ]
    if drop == ("glossary.unarmed_strike", "grapple_option"):
        kept = [f for f in CANDIDATE["facts"] if f["component_key"] != "grapple_option"]
    found = _validate_feature_effects(with_c28(base(), kept))
    assert any(needle in x for x in found), found
