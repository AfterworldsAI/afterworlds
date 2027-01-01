"""CRD Issue 15d (#231 M1): creature Reactions answering an attack roll
(:mod:`afterworlds.pipeline.rpg.hit_reactions`).

Each held Reaction refuses by name, before any die, on both attack routes
(a character's ``weapon_attack``, a creature's ``creature_attack``) where its
printed trigger and its holder's state let it answer; each is paired with
an inapplicable case that rolls: a ranged attack against Parry or Riposte, a
melee attack against Deflect Missile, a spent Reaction, an Incapacitated
holder, a spent Recharge, an unseen attacker, an uncovered bystander. The
Marilith's Reactive keeps its Parry held after a Reaction spent on an earlier
(or unrecorded) turn; one spent in the active turn rules it out. With C27
recorded, Parry's hold is read where no question can follow the die
(``no_question``).

Where recorded C27 types the holder's Parry (``CreatureHitArmorClassReactionFact``
on its own bound template, read by the real
:func:`.reaction_choices.executable`), all seven are one post-hit
GameMaster question on both routes (the last section), carrying the weapon
test: take is a miss with nothing but the d20 drawn; decline or inapplicable
(no weapon held) is the hit as rolled. A natural 20, a hit beyond the raised
AC, a miss and a ranged attack ask nothing. One witness runs the real
:class:`.steps.SequenceDice` pause, resume and ``claim_reactions``.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    GrantSource,
    UsageCounter,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.pipeline.rpg import hit_reactions, prose_holds, reaction_choices
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCreature, TurnSubject
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_m1_playability import _reaction_taken
from tests.pipeline.rpg.test_masteries import _actor_turn_service
from tests.pipeline.rpg.test_masteries import _fighter as _mastery_fighter
from tests.pipeline.rpg.test_prose_holds import _stating
from tests.pipeline.rpg.test_weapon_attacks import (
    _attacker,
    _creature,
    _dice,
    _proposal,
    _refused,
    _run,
)
from tests.rpg_characters import item
from tests.services.dnd5e_state.builders import real_index

CLUB = dataclasses.replace(item("equipment.weapons.club"), equipped=True)
DAGGER = dataclasses.replace(item("equipment.weapons.dagger"), equipped=True)

KNIGHT = "monsters.knight.knight"
MARILITH = "monsters.marilith.marilith"
PIRATE_CAPTAIN = "monsters.pirates.pirate_captain"
MUMMY_LORD = "monsters.mummies.mummy_lord"
GOBLIN_BOSS = "monsters.goblins.goblin_boss"
RUST_MONSTER = "monsters.rust_monster.rust_monster"
STONE_GIANT = "monsters.stone_giant.stone_giant"
GUARDIAN = "monsters.shield_guardian.shield_guardian"
SCOUT = "monsters.scout.scout"
PARRY = [k for k, r in hit_reactions.OWN.items() if r.entry == "Parry"]
#: Holders a thrown (ranged) attack still triggers; Parry and Riposte not.
ANY_ATTACK = [MUMMY_LORD, GOBLIN_BOSS, RUST_MONSTER, STONE_GIANT]
_SRD = Path(__file__).resolve().parents[3] / "docs/sources/community"
_MONSTERS = (_SRD / "dnd-5e-srd-markdown/monsters-A-Z.md").read_text(encoding="utf-8")


def _set(creature: TurnCreature, **update: Any) -> TurnCreature:
    state = creature.stored.state.model_copy(update=update)
    return dataclasses.replace(
        creature, stored=dataclasses.replace(creature.stored, state=state)
    )


def _foe(template: str, **update: Any) -> TurnCreature:
    return _set(_creature(template, hp=300), **update)


def _with(*conditions: ConditionKind) -> tuple[ConditionInstance, ...]:
    return tuple(
        ConditionInstance(
            instance_id=f"m1-hr-{c.value}",
            condition=c,
            visibility="visible",  # type: ignore[arg-type]
        )
        for c in conditions
    )


def _recharge(expended: int) -> tuple[UsageCounter, ...]:
    return (
        UsageCounter(
            counter_id=f"{STONE_GIANT}/Deflect Missile",
            source=GrantSource(record_key=STONE_GIANT),
            maximum=1,
            expended=expended,
        ),
    )


def _thrown(target: TurnSubject) -> Any:
    return _proposal(
        target,
        DAGGER,
        range="within_normal_range",
        thrown=True,
        hostiles_within_5_feet=(),
        ability="dexterity",
        target_within_5_feet=False,
    )


def _named(refusal: AdjudicationRefusal, entry: str) -> None:
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY, refusal
    assert refusal.detail == (
        f"the target's {entry} can answer this attack roll with a Reaction and is "
        "not executable here"
    )


def _rolls(record: Any) -> None:
    assert record.outcome in ("success", "critical_success", "failure")
    assert "damage" in json.loads(record.modifiers_json) or record.outcome == "failure"


# ---------------------------------------------------------------------------
# Source and binding
# ---------------------------------------------------------------------------


def test_every_attack_roll_reaction_in_the_source_is_held() -> None:
    """The scan: every stat-block Reaction whose trigger names an attack roll
    (or a hit) is in the tables at its printed line, under its own stat
    block (the nearest ``###`` heading above it); none other exists."""
    lines = _MONSTERS.splitlines()
    found = {
        n
        for n, text in enumerate(lines, 1)
        if re.search(r"_Trigger:_[^.]*\b(attack|hits?)\b", text)
    }
    tables = {**hit_reactions.OWN, **hit_reactions.BYSTANDER}
    assert found == {r.line for r in tables.values()}
    for template, reaction in tables.items():
        text = lines[reaction.line - 1]
        assert text.startswith(f"**_{reaction.entry}"), text
        heading = next(
            lines[i] for i in range(reaction.line - 1, -1, -1) if lines[i][:4] == "### "
        )
        leaf = template.rsplit(".", 1)[1].replace("_", " ")
        assert heading[4:].lower() == leaf, (template, heading)
    assert len(PARRY) == 7
    assert (
        lines[11142]
        == "**_Reactive._** The marilith can take one Reaction on every turn of combat."
    )
    assert {MARILITH} == hit_reactions.EVERY_TURN
    # Redirect Attack's sight reading: the Goblin Boss sees by Darkvision
    # only, so an Invisible attacker is unseen (no Truesight or Blindsight).
    sees = [h for h, r in tables.items() if r.sees_attacker]
    assert sees == [GOBLIN_BOSS]
    assert lines[7462] == "**Senses** Darkvision 60 ft.; Passive Perception 9<br>"
    assert lines[7403] == "### Goblin Boss"


def test_the_holders_exist_and_deflect_missiles_recharge_is_typed() -> None:
    from afterworlds.ingestion.mechanical.representation import (
        CreatureEntryUsageFact,
        UsageKind,
    )
    from afterworlds.pipeline.rpg.defense import facts_of

    index = real_index()
    tables = {**hit_reactions.OWN, **hit_reactions.BYSTANDER}
    assert sorted(k for k in tables if k not in index.records) == []
    typed = [
        (f.entry, f.kind, f.minimum_d6)
        for f in facts_of(index, STONE_GIANT)
        if isinstance(f, CreatureEntryUsageFact)
    ]
    assert ("Deflect Missile", UsageKind.RECHARGE, 5) in typed
    # Protective Magic stays the damage seam's (no double table).
    assert not tables.keys() & prose_holds.HIT_REACTIONS.keys()


# ---------------------------------------------------------------------------
# A character's weapon attack on the holder
# ---------------------------------------------------------------------------


@pytest.fixture
def no_question() -> Any:
    """Checked where no post-roll question can be asked
    (:func:`.steps.deciding` False): with C27 recorded, the only place the
    typed Parry keeps the pre-die hold these tests read (the others hold
    everywhere)."""
    from afterworlds.pipeline.rpg import steps

    with steps.deciding(False):
        yield


@pytest.mark.parametrize("template", sorted(hit_reactions.OWN))
def test_a_melee_hit_on_a_holder_refuses_by_name_before_any_die(
    no_question: Any, template: str
) -> None:
    """Melee (a Club): every holder but the stone giant can answer."""
    foe = _foe(template)
    proposal = _proposal(foe, CLUB)
    if template == STONE_GIANT:  # Deflect Missile: a ranged attack roll only
        _rolls(_run(_attacker(CLUB), foe, proposal, _dice((19,), (3,))))
        return
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _attacker(CLUB), foe, proposal
    )
    _named(refusal, hit_reactions.OWN[template].entry)


@pytest.mark.parametrize("template", sorted(hit_reactions.OWN))
def test_a_thrown_dagger_is_held_only_where_a_ranged_roll_triggers(
    template: str,
) -> None:
    """Ranged (a thrown Dagger, a ranged attack roll): Parry and Riposte
    ("hit by a melee attack roll") cannot answer, so it rolls."""
    foe = _foe(template)
    if template in ANY_ATTACK:
        refusal = _refused(
            RefusalKind.UNSUPPORTED_CAPABILITY, _attacker(DAGGER), foe, _thrown(foe)
        )
        _named(refusal, hit_reactions.OWN[template].entry)
        return
    _rolls(_run(_attacker(DAGGER), foe, _thrown(foe), _dice((19,), (3,))))


def test_no_reaction_left_lets_the_hit_land() -> None:
    """Inapplicable: the Knight's Reaction is taken (the Turn's coordination)
    or it is Incapacitated: the Club's hit deals its damage."""
    attacker = _attacker(CLUB)
    taken = _foe(KNIGHT)
    for foe, document in (
        (taken, _reaction_taken(attacker, taken)),
        (_foe(KNIGHT, conditions=_with(ConditionKind.INCAPACITATED)), None),
    ):
        record = D20RulesSystemAdapter().resolve_roll(
            _proposal(foe, CLUB),
            attacker,
            None,
            _dice((19,), (3,)),
            gm_cheating=False,
            subjects={("creature", str(foe.subject_id)): foe},
            coordination=document,
        )
        assert json.loads(record.modifiers_json)["damage"]["taken"] > 0


@pytest.mark.parametrize("when", ["this_turn", "earlier_turn", "unrecorded_turn"])
def test_the_mariliths_reactive_keeps_its_parry_after_an_earlier_reaction(
    no_question: Any, when: str
) -> None:
    """Reactive: "one Reaction on every turn of combat" (:11143). Spent in
    the active turn, the Parry is ruled out and the Club rolls, as for the
    Knight (``test_no_reaction_left_lets_the_hit_land``). Spent on an
    earlier turn, or in a record naming no turn (stored before
    ``taken_in_turn``), it may be renewed, so the Parry stays held."""
    from afterworlds.services.dnd5e_state import coordination

    attacker = _attacker(CLUB)
    marilith = _foe(MARILITH)
    document = _reaction_taken(attacker, marilith)
    assert document.encounter is not None and document.active is not None
    if when == "earlier_turn":
        document = document.model_copy(
            update={"active": document.active.model_copy(update={"instance": 2})}
        )
    if when == "unrecorded_turn":
        [spent] = document.encounter.reactions_spent
        legacy = spent.model_dump(mode="json")
        del legacy["taken_in_turn"]
        document = document.model_validate(
            {
                **document.model_dump(mode="json"),
                "encounter": {
                    **document.encounter.model_dump(mode="json"),
                    "reactions_spent": [legacy],
                },
            }
        )
    from afterworlds.pipeline.rpg.mastery import reference

    assert coordination.reaction_spent_this_turn(document, reference(marilith)) is (
        when == "this_turn"
    )
    subjects = {("creature", str(marilith.subject_id)): marilith}
    if when == "this_turn":
        record = D20RulesSystemAdapter().resolve_roll(
            _proposal(marilith, CLUB),
            attacker,
            None,
            _dice((19,), (3,)),
            gm_cheating=False,
            subjects=subjects,
            coordination=document,
        )
        assert json.loads(record.modifiers_json)["damage"]["taken"] > 0
        return
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(
            _proposal(marilith, CLUB), attacker, subjects, document
        )
    _named(caught.value, "Parry")


def test_redirect_attack_needs_the_goblin_to_see_the_attacker() -> None:
    """ "A creature the goblin can see" (:7487): a Blinded goblin, or an
    Invisible attacker, cannot. The selected release types the Goblin Boss's
    Senses line (C29: Darkvision 60, no Blindsight or Truesight), so the route
    computes that sight rather than refusing for a statement: the attack
    plays at the unseen attacker's Advantage, Redirect Attack ruled out. One
    it can see, in Bright Light or within its Darkvision, keeps the hold."""
    call: dict[str, Any] = dict(
        ranged=False, damage_types=(), coordination=None, subjects=(), in_range=()
    )
    seen, wizard = _foe(GOBLIN_BOSS), _attacker(CLUB)
    from afterworlds.pipeline.rpg import vision

    assert vision.creature_senses(seen) == ((vision.DARKVISION, 60),)
    with pytest.raises(AdjudicationRefusal) as caught:
        hit_reactions.refuse(seen, wizard, **call)
    _named(caught.value, "Redirect Attack")
    blind = _foe(GOBLIN_BOSS, conditions=_with(ConditionKind.BLINDED))
    hit_reactions.refuse(blind, wizard, **call)
    unseen = _attacker(CLUB, conditions=_with(ConditionKind.INVISIBLE))
    hit_reactions.refuse(seen, unseen, **call)

    def sight(record: Any) -> dict[str, Any]:
        return json.loads(record.modifiers_json)  # type: ignore[no-any-return]

    # Unable to see: the Invisible attacker, or the Blinded goblin.
    for attacker, target in ((unseen, seen), (wizard, blind)):
        played = sight(
            _run(attacker, target, _proposal(target, CLUB), _dice((19, 19), (3,)))
        )
        assert "play.combat/unseen_attacker" in played["advantage_sources"]
        assert played["sight"]["target"]["sees"] is False
    # Able to see: Bright Light, or ordinary Darkness within its Darkvision.
    for facts in ({}, {"attacker_light": "darkness", "distance_ft": 5}):
        refusal = _refused(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            wizard,
            seen,
            _proposal(seen, CLUB, **facts),
        )
        _named(refusal, "Redirect Attack")


@pytest.mark.parametrize(
    ("counters", "held"),
    [(None, True), (_recharge(0), True), (_recharge(1), False)],
)
def test_deflect_missile_is_held_until_its_recharge_is_spent(
    counters: Any, held: bool
) -> None:
    """Unrecorded counters leave a use possible; a spent Recharge rules it
    out (the d6 at its turn's start recharges it, ``creature_effects``)."""
    giant = _foe(STONE_GIANT, usage_counters=counters)
    if held:
        refusal = _refused(
            RefusalKind.UNSUPPORTED_CAPABILITY, _attacker(DAGGER), giant, _thrown(giant)
        )
        _named(refusal, "Deflect Missile")
    else:
        _rolls(_run(_attacker(DAGGER), giant, _thrown(giant), _dice((19,), (3,))))


def test_a_reach_weapon_from_10_feet_is_still_a_melee_attack_roll(
    no_question: Any,
) -> None:
    """A Whip (Reach) from beyond 5 feet is a melee attack roll: Parry
    answers it as it does a Club."""
    whip = dataclasses.replace(item("equipment.weapons.whip"), equipped=True)
    knight = _foe(KNIGHT)
    proposal = _proposal(knight, whip, target_within_5_feet=False, ability="strength")
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _attacker(whip), knight, proposal
    )
    _named(refusal, "Parry")


def test_deflect_missile_reads_the_damage_type() -> None:
    """Bludgeoning, Piercing or Slashing only (:16563): a ranged Fire hit is
    not deflected; a type chosen at use could be one of them."""
    from afterworlds.ingestion.mechanical.representation import DamageType

    giant, wizard = _foe(STONE_GIANT), _attacker()
    call: dict[str, Any] = dict(coordination=None, subjects=(), in_range=())
    hit_reactions.refuse(
        giant, wizard, ranged=True, damage_types=(DamageType.FIRE,), **call
    )
    for types in ((DamageType.FIRE, None), (DamageType.FIRE, DamageType.PIERCING)):
        with pytest.raises(AdjudicationRefusal):
            hit_reactions.refuse(giant, wizard, ranged=True, damage_types=types, **call)


def test_a_dead_holder_answers_nothing(no_question: Any) -> None:
    """At the seam (an attack on a dead creature is otherwise refused)."""
    knight = _foe(KNIGHT)
    death = knight.stored.state.death_state
    assert death is not None
    dead = _set(knight, death_state=death.model_copy(update={"dead": True}))
    wizard = _attacker(CLUB)
    call: dict[str, Any] = dict(
        ranged=False, damage_types=(), coordination=None, subjects=(), in_range=()
    )
    with pytest.raises(AdjudicationRefusal):
        hit_reactions.refuse(knight, wizard, **call)
    hit_reactions.refuse(dead, wizard, **call)


# ---------------------------------------------------------------------------
# A creature's attack on the holder
# ---------------------------------------------------------------------------


def _scout_attack(target: TurnSubject, entry: str) -> Any:
    scout = _creature(SCOUT, hp=16)
    facts: dict[str, Any] = {"entry": entry}
    if entry == "Longbow":
        facts |= {"range": "within_normal_range", "hostiles_within_5_feet": ()}
    else:
        facts |= {"target_within_5_feet": True}
    return scout, _bite(scout, target, **facts)


@pytest.mark.parametrize(
    ("template", "entry", "held"),
    [
        (KNIGHT, "Shortsword", "Parry"),
        (KNIGHT, "Longbow", None),
        (PIRATE_CAPTAIN, "Shortsword", "Riposte"),
        (MUMMY_LORD, "Longbow", "Whirlwind of Sand"),
        (RUST_MONSTER, "Longbow", "Reflexive Antennae"),
        (GOBLIN_BOSS, "Longbow", "Redirect Attack"),
        (STONE_GIANT, "Longbow", "Deflect Missile"),
        (STONE_GIANT, "Shortsword", None),
    ],
)
def test_a_creatures_attack_on_a_holder_is_held_or_checked(
    no_question: Any, template: str, entry: str, held: str | None
) -> None:
    foe = _foe(template)
    scout, attack = _scout_attack(foe, entry)
    subjects = {("creature", str(c.subject_id)): c for c in (scout, foe)}
    adapter, wizard = D20RulesSystemAdapter(), _attacker()
    if held is None:
        adapter.require_supported(attack, wizard, subjects)
        return
    with pytest.raises(AdjudicationRefusal) as caught:
        adapter.require_supported(attack, wizard, subjects)
    _named(caught.value, held)
    # Its Reaction taken in the Turn's coordination: checked as before.
    adapter.require_supported(attack, wizard, subjects, _reaction_taken(scout, foe))


# ---------------------------------------------------------------------------
# Protection: a bystander guardian's Reaction
# ---------------------------------------------------------------------------


def _bound_bypassed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bound (the guardian's damage share) is its own hold; emptied here so
    Protection's own refusal is what the test sees."""
    monkeypatch.setattr(prose_holds, "SHARED_DAMAGE", {})


@pytest.mark.parametrize("route", ["weapon", "creature"])
def test_protection_on_a_covered_target_refuses_without_naming_it(
    monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    """Protection (:15147): named in ``auras_in_range`` (the wearer within
    60 feet, so possibly within 5), the hit refuses; unstated, it asks;
    stated empty, it is checked. Character and creature targets."""
    _bound_bypassed(monkeypatch)
    guardian = _foe(GUARDIAN)
    if route == "weapon":
        victim: TurnSubject = _creature("animals.wolf", hp=40)
        attacker: Any = _attacker(CLUB)
        attack = _proposal(victim, CLUB)
        subjects = {("creature", str(s.subject_id)): s for s in (victim, guardian)}
    else:
        attacker = _attacker()
        victim = attacker
        scout, attack = _scout_attack(victim, "Shortsword")
        subjects = {("creature", str(s.subject_id)): s for s in (scout, guardian)}
    adapter = D20RulesSystemAdapter()
    with pytest.raises(AdjudicationRefusal) as caught:
        adapter.require_supported(_stating(attack, guardian), attacker, subjects)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    lowered = caught.value.detail.lower()
    assert str(guardian.subject_id) not in lowered
    for word in ("guardian", "protection", "amulet", "wearer"):
        assert word not in lowered
    with pytest.raises(AdjudicationRefusal) as asked:
        adapter.require_supported(attack, attacker, subjects)
    assert asked.value.kind is RefusalKind.MISSING_STATE
    assert "auras_in_range" in asked.value.detail
    adapter.require_supported(_stating(attack), attacker, subjects)


def test_the_guardians_own_fist_at_a_named_wearer_is_held(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Protection's trigger names no attacker, so the guardian striking its
    own wearer is asked as Bound asks; stated empty, the Fist is checked."""
    _bound_bypassed(monkeypatch)
    wizard, guardian = _attacker(), _foe(GUARDIAN)
    fist = _bite(guardian, wizard, entry="Fist", target_within_5_feet=True)
    subjects = {("creature", str(guardian.subject_id)): guardian}
    adapter = D20RulesSystemAdapter()
    with pytest.raises(AdjudicationRefusal) as caught:
        adapter.require_supported(_stating(fist, guardian), wizard, subjects)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    adapter.require_supported(_stating(fist), wizard, subjects)


def test_a_guardian_that_cannot_react_protects_no_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Inapplicable: its Reaction taken, or Incapacitated, the named
    guardian's Protection cannot answer; the hit is checked."""
    _bound_bypassed(monkeypatch)
    attacker = _attacker(CLUB)
    victim = _creature("animals.wolf", hp=40)
    taken = _foe(GUARDIAN)
    for guardian, document in (
        (taken, _reaction_taken(attacker, taken)),
        (_foe(GUARDIAN, conditions=_with(ConditionKind.INCAPACITATED)), None),
    ):
        subjects = {("creature", str(s.subject_id)): s for s in (victim, guardian)}
        D20RulesSystemAdapter().require_supported(
            _stating(_proposal(victim, CLUB), guardian), attacker, subjects, document
        )


def test_bypassing_the_tables_lets_the_reactions_pass_silently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The controlled negative: with the tables emptied (and Bound), the
    Knight's Parry and the named guardian's Protection go unasked and the
    hit lands, the omission the guard exists to stop."""
    _bound_bypassed(monkeypatch)
    monkeypatch.setattr(hit_reactions, "OWN", {})
    monkeypatch.setattr(hit_reactions, "BYSTANDER", {})
    knight = _foe(KNIGHT)
    record = _run(_attacker(CLUB), knight, _proposal(knight, CLUB), _dice((19,), (3,)))
    assert json.loads(record.modifiers_json)["damage"]["taken"] > 0
    victim, guardian = _creature("animals.wolf", hp=40), _foe(GUARDIAN)
    subjects = {("creature", str(s.subject_id)): s for s in (victim, guardian)}
    D20RulesSystemAdapter().require_supported(
        _stating(_proposal(victim, CLUB), guardian), _attacker(CLUB), subjects
    )


# ---------------------------------------------------------------------------
# The delivered Turn
# ---------------------------------------------------------------------------


def test_an_ordinary_turn_refuses_the_parried_hit_and_rolls_the_uncovered_one() -> None:
    """A delivered Turn: a Fighter's Club at the Knight refuses before any
    die naming Parry; at an Incapacitated Knight, the Turn rolls."""
    fighter = _mastery_fighter(items=(CLUB,))
    knight = _foe(KNIGHT)
    with pytest.raises(AdjudicationRefusal) as caught:
        _actor_turn_service(fighter, [knight], _proposal(knight, CLUB))
    assert "Parry" in str(caught.value)
    down = _foe(KNIGHT, conditions=_with(ConditionKind.INCAPACITATED))
    result, dice = _actor_turn_service(fighter, [down], _proposal(down, CLUB))
    assert dice.roll.call_args_list and result.proposals


def _encounter(*by_initiative: Any, spent: Any) -> Any:
    """The first combatant's begun turn, *spent*'s Reaction already taken."""
    from uuid import uuid4

    from afterworlds.models.dnd5e_state import (
        Encounter,
        InitiativeEntry,
        TurnCoordination,
    )
    from afterworlds.pipeline.rpg.mastery import reference
    from afterworlds.services.dnd5e_state import coordination

    refs = [reference(s) for s in by_initiative]
    order = tuple(
        InitiativeEntry(subject=r, total=30 - 10 * i) for i, r in enumerate(refs)
    )
    document = TurnCoordination(encounter=Encounter(encounter_id=uuid4(), order=order))
    document, _ = coordination.apply_edge(
        document, "begin", refs[0], begun_this_turn=False
    )
    document, _ = coordination.take_reaction(document, reference(spent))
    return document


@pytest.mark.parametrize("renewed", [False, True])
def test_a_delivered_creature_attack_reads_the_reaction_the_turn_renews(
    renewed: bool,
) -> None:
    """The creature route through the delivered Turn. The Knight's Reaction
    is spent; a Giant Rat's Bite on it in the same Turn rolls (control).
    Its renewal cannot go stale inside a Turn: a Turn passing the Knight's
    own turn start and then another's begins two actor turns, which the
    service refuses before any die, so no attack reads the spent record
    after the renewal."""
    from tests.pipeline.rpg.test_prose_holds import _many, _turn_edge

    fighter = _mastery_fighter(items=(CLUB,))
    knight, rat = _foe(KNIGHT), _creature("animals.giant_rat", hp=7)
    bite = _bite(rat, knight, target_within_5_feet=True)
    if renewed:
        document = _encounter(fighter, knight, rat, spent=knight)
        edges = [
            _turn_edge("end_turn", fighter),
            _turn_edge("begin_turn", knight),
            _turn_edge("end_turn", knight),
            _turn_edge("begin_turn", rat),
        ]
        with pytest.raises(AdjudicationRefusal) as caught:
            _many(fighter, [*edges, bite], knight, rat, document=document)
        assert caught.value.kind is RefusalKind.INVALID_SELECTION
        assert "begins at most one actor turn" in caught.value.detail
        return
    document = _encounter(fighter, rat, knight, spent=knight)
    edges = [_turn_edge("end_turn", fighter), _turn_edge("begin_turn", rat)]
    assert _many(fighter, [*edges, bite], knight, rat, document=document).roll.called


CLOUD_GIANT = "monsters.cloud_giant.cloud_giant"


def _giant_turn(*operations: tuple[Any, str], **others: Any) -> Any:
    """A delivered Turn on the Cloud Giant's own turn: its Multiattack
    (:3967, "two attacks, using Thunderous Mace or Thundercloud in any
    combination") as (target, entry) pairs. *others*: more creatures read."""
    from afterworlds.models.dnd5e_state import (
        ActiveTurn,
        SubjectReference,
        TurnCoordination,
    )
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )

    giant = others.pop("giant")
    wizard = _attacker()
    me = SubjectReference(kind="creature", subject_id=giant.subject_id)
    document = TurnCoordination(
        active=ActiveTurn(subject=me, instance=1), next_instance=2
    )
    proposals = []
    for target, entry in operations:
        facts: dict[str, Any] = {"entry": entry, "multiattack": True}
        if entry == "Thundercloud":
            facts |= {"range": "within_normal_range", "hostiles_within_5_feet": ()}
        proposal = _bite(giant, target, **facts)
        if "in_range" in others:
            proposal = _stating(proposal, *others["in_range"])
        proposals.append(proposal.model_dump(mode="json", exclude_none=True))
    read = {str(s.subject_id): s for s in (giant, *others.get("read", ()))}
    dice = _dice((2,), (1,))
    RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: read[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        wizard,
        dice,
        provider=_FakeProvider(proposals),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return dice


def test_a_thundercloud_that_may_miss_does_not_silence_parry() -> None:
    """The Thundercloud is a ranged attack roll (Parry cannot answer it);
    its hit Incapacitates the Knight (:3971). The preflight checks the
    Mace with that Incapacitated projected, but if the Thundercloud misses
    the Knight can Parry the Mace: it must be held before any die."""
    giant, knight = _foe(CLOUD_GIANT), _foe(KNIGHT)
    with pytest.raises(AdjudicationRefusal) as caught:
        _giant_turn(
            (knight, "Thundercloud"),
            (knight, "Thunderous Mace"),
            giant=giant,
            read=(knight,),
        )
    assert "Parry" in str(caught.value.__cause__ or caught.value)


def test_a_knight_actually_incapacitated_is_not_held() -> None:
    """The real exemption stands: a recorded Incapacitated Knight cannot
    Parry, so the same Multiattack rolls."""
    giant = _foe(CLOUD_GIANT)
    knight = _foe(KNIGHT, conditions=_with(ConditionKind.INCAPACITATED))
    dice = _giant_turn(
        (knight, "Thundercloud"),
        (knight, "Thunderous Mace"),
        giant=giant,
        read=(knight,),
    )
    assert dice.roll.called


def test_a_thundercloud_on_the_guardian_does_not_silence_protection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The bystander shape (Bound bypassed, which also holds it today): a
    Thundercloud at the guardian may Incapacitate it, then a Mace at the
    named wearer is still held; a guardian already Incapacitated is not."""
    _bound_bypassed(monkeypatch)
    giant, wolf = _foe(CLOUD_GIANT), _creature("animals.wolf", hp=300)
    for guardian, held in (
        (_foe(GUARDIAN), True),
        (_foe(GUARDIAN, conditions=_with(ConditionKind.INCAPACITATED)), False),
    ):

        def run(guardian: TurnCreature = guardian) -> Any:
            return _giant_turn(
                (guardian, "Thundercloud"),
                (wolf, "Thunderous Mace"),
                giant=giant,
                read=(guardian, wolf),
                in_range=(guardian,),
            )

        if held:
            with pytest.raises(AdjudicationRefusal) as caught:
                run()
            assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
            assert "Reaction" in caught.value.detail
        else:
            assert run().roll.called


def test_a_hidden_turns_refusal_withholds_the_reaction() -> None:
    """#231 AC6: a hidden Turn refuses with its kind and no detail; the
    named Reaction stays on the chained cause."""
    fighter = _mastery_fighter(items=(CLUB,))
    knight = _foe(KNIGHT)
    hidden = _proposal(knight, CLUB).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        _actor_turn_service(fighter, [knight], hidden)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "Parry" not in caught.value.detail
    assert "Parry" in str(caught.value.__cause__)


# ---------------------------------------------------------------------------
# Parry, take, decline or inapplicable (#231 M1, :func:`.hit_reactions.parried`)
#
# Executes only where the holder's typed response does: recorded C27's
# ``CreatureHitArmorClassReactionFact`` on its own bound template, its bonus
# checked against the source line; no table, no injected stand-in. Only the
# negative cases edit that real fact (:func:`_retyped`). The GameMaster's one
# post-hit question carries the weapon test.
# ---------------------------------------------------------------------------


def _printed_parry(template: str) -> int:
    """The AC Parry adds, read from its own source line."""
    text = _MONSTERS.splitlines()[hit_reactions.OWN[template].line - 1]
    found = re.fullmatch(
        r"\*\*_Parry\._\*\* _Trigger:_ The \w+ is hit by a melee attack roll while "
        r"holding a weapon\. _Response:_ The \w+ adds (\d) to its AC against that "
        r"attack, possibly causing it to miss\.",
        text,
    )
    assert found is not None, text
    return int(found.group(1))


#: :1091 +2, :5882 +4, :7171 +3, :10280 +2, :11165 +5, :12409 +2, :17976 +2.
PRINTED = {t: _printed_parry(t) for t in PARRY}


def _retyped(holder: TurnCreature, family: type, edit: Any) -> TurnCreature:
    """*holder* with each of its own template's recorded *family* facts
    replaced by ``edit(fact)``, or dropped where that is ``None``: the
    negative cases (a fact C27 does not record), never a normal path."""
    index = holder.index
    assert index is not None
    key = holder.stored.state.template_record_key
    record = index.record(key)
    found = False

    def kept(c: Any) -> Any:
        nonlocal found
        facts = []
        for e in c.facts:
            if isinstance(e.fact, family):
                found = True
                changed = edit(e.fact)
                if changed is not None:
                    facts.append(dataclasses.replace(e, fact=changed))
            else:
                facts.append(e)
        return dataclasses.replace(c, facts=tuple(facts))

    components = tuple(kept(c) for c in record.components)
    assert found, (key, family)
    records = {**index.records, key: dataclasses.replace(record, components=components)}
    return dataclasses.replace(
        holder, index=dataclasses.replace(index, records=records)
    )


def _parrying(template: str, *, holding: bool = True, **update: Any) -> TurnCreature:
    """*template* as recorded C27 binds it (its real typed Parry); with
    *holding* False, that fact without the weapon test (a negative case)."""
    from afterworlds.ingestion.mechanical.representation import (
        CreatureHitArmorClassReactionFact as Parry,
    )

    foe = _foe(template, **update)
    if holding:
        return foe
    return _retyped(
        foe, Parry, lambda f: dataclasses.replace(f, requires_holding_weapon=False)
    )


def test_recorded_c27_types_each_printed_parry() -> None:
    """The seven typed Parry facts read through the real accessor: melee, the
    weapon test, and the bonus printed on the holder's own source line."""
    from afterworlds.ingestion.mechanical.representation import RangeClass

    for template in PARRY:
        response = reaction_choices.executable(_foe(template), "ac_bonus")
        assert response is not None, template
        assert (response.entry, response.amount) == ("Parry", PRINTED[template])
        assert response.range_class is RangeClass.MELEE
        assert response.requires_holding_weapon is True


_TAKE, _DECLINE, _INAPPLICABLE = "take", "decline", "inapplicable"


class _Asking:
    """Scripted dice with ``SequenceDice.react``'s signature: it records the
    GameMaster's question and answers *answer* (whether it is offered and
    how it is recorded are ``react``'s, tested with it, not here)."""

    def __init__(self, attack: tuple[int, ...], damage: tuple[int, ...], answer: str):
        self._dice = _dice(attack, damage)
        self.calls: list[str] = self._dice.calls
        self.answer = answer
        self.asked: list[tuple[Any, Any]] = []

    def roll(self, expression: str) -> Any:
        return self._dice.roll(expression)

    def react(
        self, responder: Any, *, gamemaster: Any, player: Any, die: int | None = None
    ) -> bool:
        assert self.answer in {o.option_id.split(":")[0] for o in gamemaster.options}
        self.asked.append((responder, gamemaster))
        return self.answer == _TAKE


def _knight_ac(template: str = KNIGHT) -> int:
    """The AC an attack on *template* rolls against (a declined Parry)."""
    foe = _parrying(template)
    record = _run(_attacker(CLUB), foe, _proposal(foe, CLUB), _dice((2,), (3,)))
    return int(record.dc)


# The Wizard's Club: Str 8 (-1) + PB 2 = +1 to hit, 1d4 - 1 damage.
_CLUB_BONUS = 1


@pytest.mark.parametrize("template", PARRY)
@pytest.mark.parametrize("answer", [_TAKE, _DECLINE, _INAPPLICABLE])
def test_parry_after_a_melee_hit_is_one_typed_gamemaster_question(
    template: str, answer: str
) -> None:
    """Each of the seven: a hit by exactly the AC (the bonus can change it)
    asks the GameMaster one typed question, after the d20 and before any
    damage die, carrying the weapon test (the holder's attack entries as
    hints, no in-hand record). A take is a miss: only the d20 drawn, no
    damage or other effect. A decline, or inapplicable (no weapon held), is
    the hit as rolled."""
    ac = _knight_ac(template)
    face = ac - _CLUB_BONUS
    assert 2 <= face <= 19, (template, ac)  # neither natural face
    foe = _parrying(template)
    attacker = _attacker(CLUB)
    dice = _Asking((face,), (3,), answer)
    record = _run(attacker, foe, _proposal(foe, CLUB), dice)
    [(responder, described)] = dice.asked
    assert responder.chooser is None  # the GameMaster's, never the Sojourner's
    assert responder.response.amount == PRINTED[template]
    assert described.decider == ("gamemaster", "")
    assert [o.option_id for o in described.options] == [
        reaction_choices.option_id(responder),
        _DECLINE,
        _INAPPLICABLE,
    ]
    question = described.question
    assert question["holder"] == {"kind": "creature", "id": str(foe.subject_id)}
    assert (question["reaction"], question["response"]) == ("Parry", "ac_bonus")
    assert question["amount"] == PRINTED[template]
    assert question["held"] is None
    assert question["weapons"] == hit_reactions.weapon_hints(foe)
    assert question["weapons"]  # every Parry holder prints a weapon attack
    assert question["roll"]["roller"] == {
        "kind": "character",
        "id": str(attacker.subject_id),
    }
    assert (question["roll"]["total"], question["roll"]["against"]) == (ac, ac)
    assert question["roll"]["against_if_taken"] == ac + PRINTED[template]
    if answer == _TAKE:
        assert dice.calls == ["1d20"]
        assert record.outcome == "failure"
        assert record.sheet_effects == ()
        assert json.loads(record.modifiers_json)["damage"] is None
    else:
        assert dice.calls == ["1d20", "1d4"]
        assert record.outcome == "success"
        assert json.loads(record.modifiers_json)["damage"]["taken"] == 2


def test_a_natural_20_or_a_hit_beyond_the_raised_ac_asks_nothing() -> None:
    """A natural 20 hits regardless of AC (and is a Critical Hit); a total
    at or above AC + 2 hits the raised AC too. Neither offers a pointless
    choice, so the Reaction is not spent."""
    ac = _knight_ac()
    knight = _parrying(KNIGHT)
    for face, outcome in ((20, "critical_success"), (ac + 2 - _CLUB_BONUS, "success")):
        assert face <= 20
        dice = _Asking((face,), (3,), _TAKE)
        record = _run(_attacker(CLUB), knight, _proposal(knight, CLUB), dice)
        assert dice.asked == []
        assert record.outcome == outcome
        assert json.loads(record.modifiers_json)["damage"]["taken"] > 0


def test_a_miss_or_a_ranged_attack_asks_nothing() -> None:
    """Inapplicable: a miss needs no Parry, and a thrown Dagger is a ranged
    attack roll, which cannot trigger it."""
    knight = _parrying(KNIGHT)
    missed = _Asking((2,), (3,), _TAKE)
    assert _run(_attacker(CLUB), knight, _proposal(knight, CLUB), missed).outcome == (
        "failure"
    )
    thrown = _Asking((19,), (3,), _TAKE)
    _rolls(_run(_attacker(DAGGER), knight, _thrown(knight), thrown))
    assert missed.asked == thrown.asked == []


def test_no_pre_roll_weapon_fact_and_the_other_reactions_stay_held() -> None:
    """The weapon test is only on the post-hit question: before any die,
    nothing asks whether the Knight holds a weapon, and the selection has no
    such field. Riposte (same trigger, :13122, but a counterattack on a
    miss) has no typed response and keeps its hold."""
    from afterworlds.models.rpg import CreatureAttackSelection, WeaponAttackSelection

    for model in (WeaponAttackSelection, CreatureAttackSelection):
        assert "target_holds_weapon" not in model.model_fields
    knight = _parrying(KNIGHT)
    D20RulesSystemAdapter().require_supported(
        _proposal(knight, CLUB),
        _attacker(CLUB),
        {("creature", str(knight.subject_id)): knight},
    )
    pirate = _foe(PIRATE_CAPTAIN)
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _attacker(CLUB),
        pirate,
        _proposal(pirate, CLUB),
    )
    _named(refusal, "Riposte")


def test_a_spent_reaction_lets_the_hit_land_unasked() -> None:
    attacker, knight = _attacker(CLUB), _parrying(KNIGHT)
    dice = _Asking((_knight_ac() - _CLUB_BONUS,), (3,), _TAKE)
    record = D20RulesSystemAdapter().resolve_roll(
        _proposal(knight, CLUB),
        attacker,
        None,
        dice,
        gm_cheating=False,
        subjects={("creature", str(knight.subject_id)): knight},
        coordination=_reaction_taken(attacker, knight),
    )
    assert dice.asked == []
    assert json.loads(record.modifiers_json)["damage"]["taken"] > 0


def test_dice_that_cannot_ask_refuse_before_any_damage() -> None:
    """A dice source with no decision path (a direct adapter call) cannot
    put the choice: the attack refuses after its d20, with no damage die."""
    knight = _parrying(KNIGHT)
    dice = _dice((_knight_ac() - _CLUB_BONUS,), (3,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _run(_attacker(CLUB), knight, _proposal(knight, CLUB), dice)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert dice.calls == ["1d20"]


def test_where_no_question_can_follow_the_die_parry_holds_before_it() -> None:
    """Checked where no post-roll decision can be asked
    (:func:`.steps.deciding` False: no sequence wired), every Parry keeps
    its pre-die hold on both routes, by name, with no die drawn."""
    from afterworlds.pipeline.rpg import steps

    knight = _parrying(KNIGHT)
    with steps.deciding(False):
        refusal = _refused(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            _attacker(CLUB),
            knight,
            _proposal(knight, CLUB),
        )
        _named(refusal, "Parry")
        scout, attack = _scout_attack(knight, "Shortsword")
        subjects = {("creature", str(c.subject_id)): c for c in (scout, knight)}
        dice = _dice((19,), (3,))
        with pytest.raises(AdjudicationRefusal) as caught:
            D20RulesSystemAdapter().resolve_roll(
                attack, _attacker(), None, dice, gm_cheating=False, subjects=subjects
            )
        _named(caught.value, "Parry")
        assert dice.calls == []


def test_a_parried_greatsword_grazes_as_any_miss() -> None:
    """The take runs the attack's ordinary miss branch: Graze ("If your
    attack roll misses", a reading of "possibly causing it to miss") deals
    its flat modifier, and no damage die is drawn."""
    from tests.pipeline.rpg.test_masteries import GREATSWORD

    knight = _parrying(KNIGHT)
    fighter = _mastery_fighter("greatsword", items=(GREATSWORD,))
    attack = _proposal(knight, GREATSWORD, mastery=True)
    probe = _run(fighter, knight, attack, _dice((2,)))
    bonus = int(probe.total) - 2
    dice = _Asking((int(probe.dc) - bonus,), (4, 4), _TAKE)
    record = _run(fighter, knight, attack, dice)
    [d20] = dice.calls  # only the attack's d20 (whatever its Advantage state)
    assert len(dice.asked) == 1 and "d20" in d20
    mastery = json.loads(record.modifiers_json)["mastery"]
    assert record.outcome == "failure" and mastery["result"] == "damaged"
    strength = json.loads(record.modifiers_json)["breakdown"]["strength_modifier"]
    assert mastery["damage"]["taken"] == max(0, strength)


def _marilith_document(attacker: Any, marilith: TurnCreature, when: str) -> Any:
    """The Turn's coordination with the Marilith's Reaction *when*: unspent,
    spent this turn, spent on an earlier turn, or in a record naming no
    turn (stored before ``taken_in_turn``)."""
    if when == "unspent":
        return None
    document = _reaction_taken(attacker, marilith)
    assert document.encounter is not None and document.active is not None
    if when == "this_turn":
        return document
    document = document.model_copy(
        update={"active": document.active.model_copy(update={"instance": 2})}
    )
    if when == "earlier_turn":
        return document
    [spent] = document.encounter.reactions_spent
    legacy = spent.model_dump(mode="json")
    del legacy["taken_in_turn"]
    return document.model_validate(
        {
            **document.model_dump(mode="json"),
            "encounter": {
                **document.encounter.model_dump(mode="json"),
                "reactions_spent": [legacy],
            },
        }
    )


@pytest.mark.parametrize(
    ("when", "allowance", "expected"),
    [
        ("unspent", False, "asked"),
        ("this_turn", True, "lands"),
        ("earlier_turn", True, "asked"),
        ("earlier_turn", False, "held"),
        ("unrecorded_turn", True, "held"),
    ],
)
def test_the_mariliths_parry_by_where_its_reaction_stands(
    when: str, allowance: bool, expected: str
) -> None:
    """Unspent, the Marilith parries as the others. Spent this turn, the hit
    lands unasked. Spent on an earlier turn, Reactive's recorded typed
    allowance (C27 ``CreatureReactionAllowanceFact``) renews it and it is
    asked; without the allowance (the fact removed: Reactive by name only),
    or from a record naming no turn, the hold stands before any die."""
    attacker = _attacker(CLUB)
    marilith = _parrying(MARILITH) if allowance else _name_only(MARILITH)
    document = _marilith_document(attacker, marilith, when)
    dice = _Asking((_knight_ac(MARILITH) - _CLUB_BONUS,), (3,), _TAKE)

    def resolve() -> Any:
        return D20RulesSystemAdapter().resolve_roll(
            _proposal(marilith, CLUB),
            attacker,
            None,
            dice,
            gm_cheating=False,
            subjects={("creature", str(marilith.subject_id)): marilith},
            coordination=document,
        )

    if expected == "held":
        with pytest.raises(AdjudicationRefusal) as caught:
            resolve()
        _named(caught.value, "Parry")
        assert dice.calls == []
        return
    record = resolve()
    if expected == "asked":
        assert len(dice.asked) == 1 and record.outcome == "failure"
    else:
        assert dice.asked == [] and record.outcome == "success"


def _name_only(template: str) -> TurnCreature:
    """*template* without its recorded ``CreatureReactionAllowanceFact``:
    Reactive known by name only, the legacy unknown (a negative case)."""
    from afterworlds.ingestion.mechanical.representation import (
        CreatureReactionAllowanceFact,
    )

    return _retyped(_foe(template), CreatureReactionAllowanceFact, lambda f: None)


def test_a_ready_holder_parries_unless_reactive_is_known_by_name_only() -> None:
    """A Knight holding a Ready parries (its one Reaction; the take ends the
    Ready). A Marilith whose per-turn allowance is typed parries too: a
    different Reaction keeps its Ready (renew51, 15b-43 as read). Reactive
    known only by name keeps the hold: whether the Ready survives is
    unknown."""
    from afterworlds.models.dnd5e_state import (
        ReadiedAction,
        ReadyResponse,
        ReadyTrigger,
        SubjectReference,
    )
    from afterworlds.pipeline.rpg import reactions

    assert reactions.per_turn_holder(_foe(MARILITH))
    assert not reactions.per_turn_holder(_name_only(MARILITH))
    assert not reactions.per_turn_holder(_foe(KNIGHT))
    attacker = _attacker(CLUB)
    for foe, held in (
        (_parrying(KNIGHT), False),
        (_parrying(MARILITH), False),
        (_name_only(MARILITH), True),
    ):
        template = foe.stored.state.template_record_key
        document = _reaction_taken(attacker, foe)
        assert document.encounter is not None
        ready = ReadiedAction(
            reactor=SubjectReference(kind="creature", subject_id=foe.subject_id),
            trigger=ReadyTrigger(squares=("C4",)),
            response=ReadyResponse(kind="attack", entry="Longsword"),
        )
        document = document.model_copy(
            update={
                "encounter": document.encounter.model_copy(
                    update={"reactions_spent": (), "readied": (ready,)}
                )
            }
        )
        dice = _Asking((_knight_ac(template) - _CLUB_BONUS,), (3,), _TAKE)
        if held:
            with pytest.raises(AdjudicationRefusal) as caught:
                _resolve_on(attacker, foe, dice, document)
            _named(caught.value, "Parry")
        else:
            record = _resolve_on(attacker, foe, dice, document)
            assert record.outcome == "failure" and len(dice.asked) == 1


def _resolve_on(attacker: Any, foe: TurnCreature, dice: Any, document: Any) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        _proposal(foe, CLUB),
        attacker,
        None,
        dice,
        gm_cheating=False,
        subjects={("creature", str(foe.subject_id)): foe},
        coordination=document,
    )


def test_a_typed_parry_without_the_weapon_test_offers_no_inapplicable() -> None:
    """The weapon test follows the typed trigger (``requires_holding_weapon``),
    not the name: without it, no hints and no inapplicable answer."""
    knight = _parrying(KNIGHT, holding=False)
    dice = _Asking((_knight_ac() - _CLUB_BONUS,), (3,), _DECLINE)
    assert _run(_attacker(CLUB), knight, _proposal(knight, CLUB), dice).outcome == (
        "success"
    )
    [(_, described)] = dice.asked
    assert described.question["weapons"] is None
    assert [o.option_id for o in described.options][1:] == [_DECLINE]


@pytest.mark.parametrize("answer", [_TAKE, _DECLINE, _INAPPLICABLE])
def test_a_creatures_melee_hit_on_the_knight_is_parried_or_lands(answer: str) -> None:
    """The creature route: the Scout's Shortsword hit asks the GameMaster
    after its d20; a take is a miss with no damage die or hit effect, a
    decline deals the hit. Its Longbow (ranged) asks nothing."""
    knight = _parrying(KNIGHT)
    scout, attack = _scout_attack(knight, "Shortsword")
    subjects = {("creature", str(c.subject_id)): c for c in (scout, knight)}

    def resolve(proposal: Any, dice: Any) -> Any:
        return D20RulesSystemAdapter().resolve_roll(
            proposal, _attacker(), None, dice, gm_cheating=False, subjects=subjects
        )

    probe = resolve(attack, _dice((2,), (3,)))
    bonus = int(probe.total) - 2
    dice = _Asking((int(probe.dc) - bonus,), (3,), answer)
    record = resolve(attack, dice)
    assert len(dice.asked) == 1 and dice.asked[0][0].chooser is None
    roll = dice.asked[0][1].question["roll"]
    assert roll["roller"] == {"kind": "creature", "id": str(scout.subject_id)}
    if answer == _TAKE:
        assert (dice.calls, record.outcome, record.sheet_effects) == (
            ["1d20"],
            "failure",
            (),
        )
    else:
        assert dice.calls[0] == "1d20" and len(dice.calls) > 1
        assert record.outcome == "success" and record.sheet_effects
    longbow = _bite(
        scout,
        knight,
        entry="Longbow",
        range="within_normal_range",
        hostiles_within_5_feet=(),
    )
    ranged = _Asking((19,), (3,), _TAKE)
    resolve(longbow, ranged)
    assert ranged.asked == []


class _Faces:
    """A backend drawing *faces* in order (a d20, then any damage die)."""

    def __init__(self, *faces: int) -> None:
        self.faces, self.calls = list(faces), 0

    def roll(self, expression: str) -> Any:
        from afterworlds.models.rpg import DiceResult

        self.calls += 1
        face = self.faces.pop(0)
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)


@pytest.mark.parametrize(
    ("answer", "outcome"),
    [(_TAKE, "failure"), (_DECLINE, "success"), (_INAPPLICABLE, "success")],
)
def test_the_real_sequence_dice_asks_after_the_hit_and_records_the_answer(
    answer: str, outcome: str
) -> None:
    """Witness on the shared seam (:meth:`.steps.SequenceDice.react`): the
    Club's hit on the Knight pauses for the GameMaster with this module's
    question, after the d20 and before any damage die; resumed with the
    answer, the d20 is served from the ledger (never drawn twice). A take is
    the miss with ``reactions_taken`` and a ``take`` decision; a decline or
    inapplicable is the hit, recorded as itself, with no Reaction spent."""
    from uuid import uuid4

    from afterworlds.pipeline.rpg.models import GameMasterDecisionRequired
    from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice

    knight, attacker = _parrying(KNIGHT), _attacker(CLUB)
    first = SequenceDice(
        backend=_Faces(_knight_ac() - _CLUB_BONUS, 3),  # type: ignore[arg-type]
        sequence_id=uuid4(),
        actor=("character", str(attacker.subject_id)),
        player_rolls=False,
        gamemaster=True,
    )
    first.holders = {}

    def resolve(dice: SequenceDice) -> Any:
        with dice.operation(0, False):
            return _run(attacker, knight, _proposal(knight, CLUB), dice)

    with pytest.raises(GameMasterDecisionRequired) as needed:
        resolve(first)
    assert first.backend.calls == 1  # type: ignore[attr-defined] - the d20 only
    snapshot, op, index = needed.value.decision
    question = needed.value.question
    assert question is not None and question["reaction"] == "Parry"
    assert question["weapons"] == hit_reactions.weapon_hints(knight)
    assert question["held"] is None
    option = f"take:{knight.subject_id}" if answer == _TAKE else answer
    assert option in {o.option_id for o in snapshot.options}
    again = first.restarted(AcceptedDecision(snapshot, option, op, index))
    again.holders = {}
    record = again.claim_reactions(resolve(again), 0)
    drawn = first.backend.calls  # type: ignore[attr-defined] - restarted shares it
    provenance = json.loads(record.modifiers_json)
    [decided] = provenance["reaction_decisions"]
    assert decided["decision"] == answer and decided["chooser"] == "gamemaster"
    assert record.outcome == outcome
    if answer == _TAKE:
        assert drawn == 1 and provenance["damage"] is None
        assert [r.subject_id for r in record.reactions_taken] == [knight.subject_id]
        [taken] = provenance["reactions"]
        assert (taken["response"], taken["added"]) == ("ac_bonus", PRINTED[KNIGHT])
    else:
        assert drawn == 2 and provenance["damage"]["taken"] == 2
        assert record.reactions_taken == () and "reactions" not in provenance
    again.unclaimed()
