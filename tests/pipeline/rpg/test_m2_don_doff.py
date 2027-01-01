"""#231 M2 gear: donning and doffing armor and a Shield (``equipment.md``
:451, :474, :501, :544, :579, :602).

The times are the C28 candidate's own ``armor_don_doff`` rule
(``equipment.armor.category``), asserted recorded in the selected C28 index
(never a product fallback); C27 types none.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import fact_from_payload
from afterworlds.models.dnd5e_state import (
    ActiveEffect,
    ActiveTurn,
    Encounter,
    GrantSource,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import LifecycleAttestation, RollProposal
from afterworlds.pipeline.rpg import don_doff, economy, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    COMPANION_OPERATIONS,
    AdjudicationRefusal,
    Operation,
    RefusalKind,
)
from afterworlds.pipeline.rpg.defense import armor_class
from afterworlds.services.dnd5e_state.turn import with_effects
from tests.pipeline.rpg.c28_pending import (
    _entries,
    recorded,
    with_pending,
    without_families,
)
from tests.pipeline.rpg.test_grapple_route import recertified  # noqa: F401 - fixture
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

CHAIN = "equipment.armor.chain_mail"
LEATHER = "equipment.armor.leather_armor"
SHIELD = "equipment.armor.shield"
WHERE = (don_doff.RULE, "category")

#: The candidate's rule (equipment.md:474, :501, :544, :579), checked here
#: against the printed table headers rather than taken on trust.
(PAYLOAD,) = [
    e["fact"]
    for e in _entries()
    if (e["record_key"], e["component_key"]) == WHERE
    and e["fact"]["family"] == "armor_don_doff"
]
TABLE: Any = fact_from_payload(PAYLOAD)  # the schema-40 class, as C28 records it


def _index(*rules: object) -> Any:
    """The selected release, which records the rule (:data:`TABLE`); a
    negative control types exactly *rules* instead (none: as C27)."""
    if rules == (TABLE,):
        return recorded(real_index(), {WHERE: [TABLE]})
    base = without_families(real_index(), "armor_don_doff")
    return with_pending(base, {WHERE: list(rules)})


def test_the_candidate_rule_is_the_printed_table() -> None:
    rows = {
        r.category: (r.don_minutes, r.doff_minutes)
        for r in TABLE.rows  # type: ignore[attr-defined]
    }
    assert rows == {"light": (1, 1), "medium": (5, 1), "heavy": (10, 5)}
    assert TABLE.shield_action == "glossary.utilize"  # type: ignore[attr-defined]


def _fighter(*items: Any, rules: tuple[object, ...] = (TABLE,)) -> Any:
    index = _index(*rules)
    state = legal_character(real_index(), "classes.fighter", 1)
    return srd_character(state, items=items, index=index)


def _refused(kind: RefusalKind, run: Any) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        run()
    assert caught.value.kind is kind, caught.value.detail
    return caught.value.detail


def _worn(i: Any) -> Any:
    return dataclasses.replace(i, equipped=True)


def test_donning_heavy_armor_takes_ten_minutes_and_changes_armor_class() -> None:
    chain = item(CHAIN)
    fighter = _fighter(chain)
    effect, record = don_doff.change(
        fighter, chain.item_id, don=True, in_encounter=False
    )
    assert json.loads(effect.value_json) == {
        "item_id": str(chain.item_id),
        "equipped": True,
    }
    assert (record["category"], record["minutes"], record["donned"]) == (
        "heavy",
        10,
        True,
    )
    assert f"source:{CHAIN}" in record["authorities"]
    # Worn is what Armor Class reads: the write is the change, nothing else.
    before = armor_class(fighter)
    after = armor_class(dataclasses.replace(fighter, items=(_worn(chain),)))
    assert (before.source, after.source) != (CHAIN, CHAIN) and after.source == CHAIN
    assert after.breakdown["armor_base"] == 16
    # Doffing takes its own time (5 minutes).
    worn = _fighter(_worn(chain))
    _, off = don_doff.change(worn, chain.item_id, don=False, in_encounter=False)
    assert (off["minutes"], off["doffed"]) == (5, True)


def test_a_shield_is_the_utilize_action_even_in_an_encounter() -> None:
    shield = item(SHIELD)
    fighter = _fighter(shield)
    _, record = don_doff.change(fighter, shield.item_id, don=True, in_encounter=True)
    assert record["action"] == "glossary.utilize" and "minutes" not in record


def test_minutes_never_fit_a_tracked_encounter() -> None:
    chain = item(CHAIN)
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: don_doff.change(
            _fighter(chain), chain.item_id, don=True, in_encounter=True
        ),
    )
    assert "takes 10 minutes" in detail


def test_one_suit_and_one_shield_at_a_time() -> None:
    chain, leather, shield, other = (
        item(CHAIN),
        item(LEATHER),
        item(SHIELD),
        item(SHIELD),
    )
    second = _fighter(_worn(chain), leather)
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: don_doff.change(second, leather.item_id, don=True, in_encounter=False),
    )
    assert "equipment.md:602" in detail and CHAIN in detail
    # A Shield is not a suit: worn armor does not block it, a Shield does.
    armored = _fighter(_worn(chain), shield)
    don_doff.change(armored, shield.item_id, don=True, in_encounter=False)
    two = _fighter(_worn(shield), other)
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: don_doff.change(two, other.item_id, don=True, in_encounter=False),
    )


@pytest.mark.parametrize(
    ("held", "target", "don", "named"),
    [
        ((), "missing", True, "holds no such item"),
        ((item("equipment.weapons.longsword"),), 0, True, "not armor or a Shield"),
        ((item(CHAIN, 2),), 0, True, "a stack of 2"),
        ((_worn(item(CHAIN)),), 0, True, "already worn"),
        ((item(CHAIN),), 0, False, "already not worn"),
    ],
)
def test_what_cannot_be_donned_or_doffed_is_refused_before_any_write(
    held: tuple[Any, ...], target: Any, don: bool, named: str
) -> None:
    fighter = _fighter(*held)
    item_id = held[target].item_id if held else "missing"
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: don_doff.change(fighter, item_id, don=don, in_encounter=False),
    )
    assert named in detail


def test_untyped_times_refuse_by_name_under_the_published_release() -> None:
    """C27 typed no don/doff time: nothing is assumed."""
    chain = item(CHAIN)
    fighter = _fighter(chain, rules=())
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: don_doff.change(fighter, chain.item_id, don=True, in_encounter=False),
    )
    assert "types no time to don heavy armor" in detail
    # Two rules, or one category typed twice, are not picked between.
    heavy = next(r for r in TABLE.rows if r.category == "heavy")
    doubled = dataclasses.replace(
        TABLE,
        rows=(*TABLE.rows, dataclasses.replace(heavy, don_minutes=1, doff_minutes=1)),
    )
    # Read, not ignored: only the category typed twice is dropped.
    kept = don_doff.times(_fighter(chain, rules=(doubled,)))
    assert "light" in kept and "heavy" not in kept
    for rules in ((TABLE, TABLE), (doubled,)):
        twice = _fighter(chain, rules=rules)
        _refused(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            lambda twice=twice: don_doff.change(
                twice, chain.item_id, don=True, in_encounter=False
            ),
        )


def test_training_and_strength_are_consequences_not_bars() -> None:
    """equipment.md: untrained armor and a Strength below the requirement
    change rolls and Speed while worn (:mod:`.defense`, ``speed_hold``); a
    Wizard may still don Chain Mail."""
    chain = item(CHAIN)
    wizard = srd_character(
        legal_character(real_index(), "classes.wizard", 1),
        items=(chain,),
        index=_index(TABLE),
    )
    _, record = don_doff.change(wizard, chain.item_id, don=True, in_encounter=False)
    assert record["donned"] is True


# -- the don_doff operation: the GameMaster's time, the source's minutes ------


def _turn(**fields: Any) -> RollProposal:
    return RollProposal(
        check_label="Armor",
        subsystem_tag="armor",
        visibility=RollVisibility.SHOWN,
        operation="don_doff",
        **fields,
    )


def _attested(instance_id: str, seconds: int) -> LifecycleAttestation:
    return LifecycleAttestation(instance_id=instance_id, elapsed_seconds=seconds)


def _ref(hero: Any) -> SubjectReference:
    return SubjectReference(kind="character", subject_id=hero.subject_id)


def _fighting(hero: Any, own_turn: bool = True) -> TurnCoordination:
    """A tracked encounter, the hero's turn active (or no one's)."""
    return TurnCoordination(
        active=ActiveTurn(subject=_ref(hero), instance=1) if own_turn else None,
        next_instance=2,
        encounter=Encounter(
            encounter_id=uuid4(), order=(InitiativeEntry(subject=_ref(hero), total=12),)
        ),
    )


def _run(hero: Any, coordination: TurnCoordination | None = None, **fields: Any) -> Any:
    """The operation through the adapter, then the sheet and holdings after
    it, reloaded from the stored JSON (a pause and reload)."""
    record = D20RulesSystemAdapter().resolve_roll(
        _turn(**fields), hero, None, None, False, {}, coordination
    )
    after = with_effects(hero, list(record.sheet_effects))
    state = type(after.stored.state).model_validate_json(
        after.stored.state.model_dump_json()
    )
    reloaded = dataclasses.replace(
        after, stored=dataclasses.replace(after.stored, state=state)
    )
    return reloaded, json.loads(record.modifiers_json), record


def _worn_ids(hero: Any) -> set[str]:
    return {str(i.item_id) for i in hero.items if i.equipped}


def test_donning_chain_mail_waits_for_ten_attested_minutes_across_reloads() -> None:
    chain = item(CHAIN)
    hero = _fighter(chain)
    plain = armor_class(hero).breakdown
    hero, begun, _ = _run(hero, don_doff="don", armor_item_id=chain.item_id)
    instance = f"don:{chain.item_id}"
    assert (begun["result"], begun["instance_id"], begun["required_seconds"]) == (
        "begun",
        instance,
        600,
    )
    assert "donned" not in begun
    assert don_doff.in_progress(hero).elapsed_seconds == 0  # type: ignore[union-attr]
    assert not _worn_ids(hero) and armor_class(hero).breakdown == plain
    # The GameMaster's scene shows the change and the armor for attestation.
    shown = scene._subject(hero, True)  # noqa: SLF001
    assert shown["armor_change"] == [
        {"instance_id": instance, "item_id": str(chain.item_id), "elapsed_seconds": 0}
    ]
    assert shown["armor"] == [
        {"item_id": str(chain.item_id), "record": CHAIN, "worn": False}
    ]
    hero, part, _ = _run(
        hero,
        don_doff="elapsed",
        armor_item_id=chain.item_id,
        attestation=_attested(instance, 300),
    )
    assert (part["result"], part["elapsed_seconds"]) == ("recorded", 300)
    assert not _worn_ids(hero)
    # Time only moves forward; the same total again changes nothing.
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _run(
            hero,
            don_doff="elapsed",
            armor_item_id=chain.item_id,
            attestation=_attested(instance, 200),
        ),
    )
    _, same, record = _run(
        hero,
        don_doff="elapsed",
        armor_item_id=chain.item_id,
        attestation=_attested(instance, 300),
    )
    assert same["result"] == "unchanged" and record.sheet_effects == ()
    hero, done, _ = _run(
        hero,
        don_doff="elapsed",
        armor_item_id=chain.item_id,
        attestation=_attested(instance, 600),
    )
    assert (done["result"], done["donned"]) == ("completed", True)
    assert don_doff.in_progress(hero) is None
    assert _worn_ids(hero) == {str(chain.item_id)}
    worn = armor_class(hero)
    assert worn.source == CHAIN and worn.breakdown["armor_base"] == 16


def test_begun_and_finished_in_one_turn_with_the_attestation() -> None:
    leather = item(LEATHER)
    hero, done, record = _run(
        _fighter(leather),
        don_doff="don",
        armor_item_id=leather.item_id,
        attestation=_attested(f"don:{leather.item_id}", 60),
    )
    assert done["result"] == "completed" and len(record.sheet_effects) == 1
    assert _worn_ids(hero) == {str(leather.item_id)}
    assert don_doff.in_progress(hero) is None


def test_doffing_in_progress_is_still_worn_for_armor_class() -> None:
    chain = _worn(item(CHAIN))
    hero, begun, _ = _run(_fighter(chain), don_doff="doff", armor_item_id=chain.item_id)
    assert begun["required_seconds"] == 300
    assert armor_class(hero).source == CHAIN
    hero, done, _ = _run(
        hero,
        don_doff="elapsed",
        armor_item_id=chain.item_id,
        attestation=_attested(f"doff:{chain.item_id}", 300),
    )
    assert done["doffed"] is True and not _worn_ids(hero)
    assert armor_class(hero).source != CHAIN


def test_combat_interrupts_the_change_which_waits_or_is_abandoned() -> None:
    chain, leather = item(CHAIN), item(LEATHER)
    hero, _, _ = _run(
        _fighter(chain, leather), don_doff="don", armor_item_id=chain.item_id
    )
    fight = _fighting(hero)
    instance = f"don:{chain.item_id}"
    # No time is attested in a tracked encounter, and no armor is begun.
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _run(
            hero,
            fight,
            don_doff="elapsed",
            armor_item_id=chain.item_id,
            attestation=_attested(instance, 600),
        ),
    )
    assert "waits while a tracked encounter runs" in detail
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _run(hero, None, don_doff="don", armor_item_id=leather.item_id),
    )
    # It is carried through the fight unchanged, and resumes after it.
    assert don_doff.in_progress(hero).instance_id == instance  # type: ignore[union-attr]
    after, done, _ = _run(
        hero,
        don_doff="elapsed",
        armor_item_id=chain.item_id,
        attestation=_attested(instance, 600),
    )
    assert done["result"] == "completed"
    # Or the interrupted action is abandoned, even mid-fight: nothing changed.
    stopped, gone, _ = _run(
        hero, fight, don_doff="abandon", armor_item_id=chain.item_id
    )
    assert gone["abandoned"] == instance and don_doff.in_progress(stopped) is None
    assert not _worn_ids(stopped)
    # Armor is never begun inside an encounter.
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _run(stopped, fight, don_doff="don", armor_item_id=chain.item_id),
    )
    assert "begin it outside a tracked encounter" in detail


def test_armor_time_never_runs_past_a_rages_own_clock() -> None:
    chain = item(CHAIN)
    hero = _fighter(chain)
    rage = ActiveEffect(
        instance_id="rage-1",
        source=GrantSource(record_key="classes.barbarian.rage", component_key="rage"),
        concentration=False,
        elapsed_seconds=30,
    )
    state = hero.stored.state.model_copy(update={"active_effects": (rage,)})
    raging = dataclasses.replace(
        hero, stored=dataclasses.replace(hero.stored, state=state)
    )
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _run(
            raging,
            don_doff="don",
            armor_item_id=chain.item_id,
            attestation=_attested(f"don:{chain.item_id}", 600),
        ),
    )
    assert "classes.barbarian.rage (rage-1) keeps its own attested game time" in detail
    assert "must have ended first" in detail
    # Begun without time, it is allowed; once the Rage has ended, time passes.
    begun, _, _ = _run(raging, don_doff="don", armor_item_id=chain.item_id)
    ended = begun.stored.state.model_copy(
        update={
            "active_effects": tuple(
                e
                for e in begun.stored.state.active_effects
                if e.instance_id != "rage-1"
            )
        }
    )
    calm = dataclasses.replace(
        begun, stored=dataclasses.replace(begun.stored, state=ended)
    )
    _, done, _ = _run(
        calm,
        don_doff="elapsed",
        armor_item_id=chain.item_id,
        attestation=_attested(f"don:{chain.item_id}", 600),
    )
    assert done["result"] == "completed"


def test_a_shield_in_combat_is_the_action_on_the_own_turn() -> None:
    shield = item(SHIELD)
    hero = _fighter(shield)
    proposal = _turn(don_doff="don", armor_item_id=shield.item_id)
    (use,) = economy.costs(proposal, hero, {}, _fighting(hero))
    assert (use.by, use.key) == (_ref(hero), economy.ACTION)
    with pytest.raises(AdjudicationRefusal):
        economy.costs(proposal, hero, {}, _fighting(hero, own_turn=False))
    assert economy.costs(proposal, hero, {}, TurnCoordination()) == []
    worn, record, _ = _run(
        hero, _fighting(hero), don_doff="don", armor_item_id=shield.item_id
    )
    assert record["action"] == "glossary.utilize" and _worn_ids(worn)
    assert Operation.DON_DOFF.value in COMPANION_OPERATIONS


# Untyped times strip a family, which the certification gate would refuse
# first; recertify so the untyped-time refusal itself is what is asserted.
@pytest.mark.usefixtures("recertified")
def test_untyped_times_refuse_the_operation_by_name() -> None:
    chain = item(CHAIN)
    hero = _fighter(chain, rules=())
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: _run(hero, don_doff="don", armor_item_id=chain.item_id),
    )
    assert "types no time to don heavy armor" in detail


def test_a_fight_mid_change_attacks_and_takes_damage_then_the_don_completes() -> None:
    """Ambushed mid-don: a wolf's bite hits and damages the hero, the hero's
    own Club attack is made, neither refused by the change in progress (the
    damage and attack reads of :data:`.mastery.EXECUTED_ELSEWHERE`); after
    the fight the GameMaster's attestation completes the don."""
    from tests.pipeline.rpg.test_creature_attacks import _bite
    from tests.pipeline.rpg.test_weapon_attacks import _creature, _dice
    from tests.pipeline.rpg.test_weapon_attacks import _proposal as _club

    chain, club = item(CHAIN), _worn(item("equipment.weapons.club"))
    hero, _, _ = _run(
        _fighter(chain, club), don_doff="don", armor_item_id=chain.item_id
    )
    wolf = _creature(hp=40)
    wolves = {("creature", str(wolf.subject_id)): wolf}
    adapter = D20RulesSystemAdapter()
    bitten = adapter.resolve_roll(
        _bite(wolf, _ref(hero)), hero, None, _dice((18,), (3,)), False, wolves
    )
    damage = [e for e in bitten.sheet_effects if e.target == "current_hp"]
    assert damage and all(e.subject_id == hero.subject_id for e in damage)
    hero = with_effects(
        hero, [e for e in bitten.sheet_effects if e.subject_id == hero.subject_id]
    )
    swing = adapter.resolve_roll(
        _club(wolf, club), hero, None, _dice((15,), (2,)), False, wolves
    )
    assert swing.expression
    hero, done, _ = _run(
        hero,
        don_doff="elapsed",
        armor_item_id=chain.item_id,
        attestation=_attested(f"don:{chain.item_id}", 600),
    )
    assert done["result"] == "completed" and str(chain.item_id) in _worn_ids(hero)


def test_rolls_mid_change_are_not_refused() -> None:
    """A change in progress changes no roll: a check, a save and Armor Class
    read past it (:data:`.mastery.EXECUTED_ELSEWHERE`)."""
    from afterworlds.ingestion.mechanical.representation import AbilityScore
    from afterworlds.pipeline.rpg import checks, saves
    from tests.pipeline.rpg.test_bounded_checks import _op

    chain = item(CHAIN)
    hero, _, _ = _run(_fighter(chain), don_doff="don", armor_item_id=chain.item_id)
    checks.prepare(
        _op(
            "difficulty_check", ability="strength", skill="athletics", difficulty="easy"
        ),
        hero,
    )
    saves.prepare(hero, AbilityScore.DEXTERITY, 12, "test")
    armor_class(hero)
