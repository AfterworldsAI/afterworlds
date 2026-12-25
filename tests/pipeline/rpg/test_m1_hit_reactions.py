"""CRD Issue 15d (#231 M1): creature Reactions answering an attack roll
(:mod:`afterworlds.pipeline.rpg.hit_reactions`).

Each held Reaction refuses by name, before any die, on both attack routes
(a character's ``weapon_attack``, a creature's ``creature_attack``) where its
printed trigger and its holder's state let it answer; each is paired with
an inapplicable case that rolls: a ranged attack against Parry or Riposte, a
melee attack against Deflect Missile, a spent Reaction, an Incapacitated
holder, a spent Recharge, an unseen attacker, an uncovered bystander. The
Marilith's Reactive keeps its Parry held after a Reaction spent on an earlier
(or unrecorded) turn; one spent in the active turn rules it out.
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
from afterworlds.pipeline.rpg import hit_reactions, prose_holds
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


@pytest.mark.parametrize("template", sorted(hit_reactions.OWN))
def test_a_melee_hit_on_a_holder_refuses_by_name_before_any_die(
    template: str,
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
    when: str,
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
    Invisible attacker (the Goblin Boss has Darkvision only), cannot. At the
    seam only: both routes refuse either condition earlier, on their own
    sight rule ("sight that depends on a sense's range")."""
    call: dict[str, Any] = dict(
        ranged=False, damage_types=(), coordination=None, subjects=(), in_range=()
    )
    seen, wizard = _foe(GOBLIN_BOSS), _attacker(CLUB)
    with pytest.raises(AdjudicationRefusal) as caught:
        hit_reactions.refuse(seen, wizard, **call)
    _named(caught.value, "Redirect Attack")
    blind = _foe(GOBLIN_BOSS, conditions=_with(ConditionKind.BLINDED))
    hit_reactions.refuse(blind, wizard, **call)
    unseen = _attacker(CLUB, conditions=_with(ConditionKind.INVISIBLE))
    hit_reactions.refuse(seen, unseen, **call)
    with pytest.raises(AdjudicationRefusal, match="sight"):
        _run(unseen, seen, _proposal(seen, CLUB), _dice((19, 19), (3,)))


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


def test_a_reach_weapon_from_10_feet_is_still_a_melee_attack_roll() -> None:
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


def test_a_dead_holder_answers_nothing() -> None:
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
    template: str, entry: str, held: str | None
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
