"""CRD Issue 15d (#231): Relentless Rage (Barbarian 11) and Persistent Rage
(Barbarian 15), ``classes.md``:313-331.

Every executing case reads the recorded, selected release
(``test_rage.selected_index``). C20 typed its five schema-32 facts and Feral
Instinct's Advantage, checked equal to the package session's committed
payloads
(``tests/ingestion/mechanical/test_relentless_persistent_rage_facts.py``)
below. The superseded C19 (its pinned file) types none of them and is
refused at the release (``test_rage_combat``,
``test_the_superseded_c19_types_neither_higher_level_feature``).

Readings taken (ordinary SRD rules, not Owner Decisions):

* :315 "your Hit Points instead change": a success never reaches 0 Hit Points,
  so the holder never falls Unconscious and the Rage stands;
* :317 "each time you use this feature": a use is a save made, success or
  failure; declining, or no decision source, is no use;
* :317 the DC resets on finishing a Short or Long Rest, and a credited Long
  Rest interruption (Short Rest benefits, the fresh-hour ruling) is a Short
  Rest's benefits; Persistent Rage's regain returns only on finishing a Long
  Rest;
* :329 "regain all expended uses": with none expended there is nothing to
  regain, so nothing is offered or spent;
* :315 "twice your Barbarian level", held under the Hit Point ceiling
  (``playing-the-game.md``:1205).

#231 rulings applied:

* Owner ruling A: hidden damage dropping a raging holder to 0 asks at once;
  the question names only the drop and the character's own save;
* rest order (the engine's application of the Owner's player-favourable
  rule): Initiative over a running rest defers the regain to that
  interruption's settlement, after what it earned, for the uses still
  expended; nothing is spent when none are;
* a hidden Initiative never asks (Owner, 12 December): the preference
  chosen at acquisition decides (default: saved for later; opt-in
  ``regain_expended_uses``), after any rest benefit already earned.

Feral Instinct (Barbarian 7, ``classes.md``:300) is executed on every
Initiative route; there is no simulation.
"""

from __future__ import annotations

import dataclasses
import json
from functools import lru_cache
from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    DamageType,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    EffectEnd,
    GrantSource,
    TurnCoordination,
    UsageCounter,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import RollProposal, SubjectRef
from afterworlds.pipeline.rpg import checks, damage, rage
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.models import PlayerInputRequired
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from tests.ingestion.mechanical.test_relentless_persistent_rage_facts import (
    FERAL,
    FERAL_INSTINCT,
    HIT_POINT_CEILING,
    INITIATIVE_REGAIN,
    PERSISTENT_DURATION,
    PERSISTENT_ENDS_EARLY,
    RELENTLESS_SAVE,
)
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_rage import (
    C19_PROJECTION,
    PLATE,
    _applied,
    _barbarian,
    _check,
    _coordination,
    _Deciding,
    _rage,
    _rages,
    _resolve,
    _turn,
    _with_facts,
    _with_state,
    c19_index,
    c20_index,
    selected_index,
)
from tests.pipeline.rpg.test_rage_combat import (
    CLUB,
    _attack,
    _Backend,
    _Dice,
    _rage_effects,
    _trampled,
    _turn_of,
)
from tests.pipeline.rpg.test_rest import (
    DECLINE,
    _barb,
    _exertion,
    _long_finish,
    _run,
    _short_finish,
    _start,
    _step,
)
from tests.pipeline.rpg.test_weapon_attacks import _creature

RELENTLESS, PERSISTENT = rage.RELENTLESS_RAGE, rage.PERSISTENT_RAGE
#: Where the candidate places each schema-32 payload (the package session's
#: placement, ``1713af39``).
C20_FACTS: dict[tuple[str, str], tuple[dict[str, Any], ...]] = {
    (RELENTLESS, "relentless_rage"): (RELENTLESS_SAVE,),
    (PERSISTENT, "persistent_rage"): (
        INITIATIVE_REGAIN,
        PERSISTENT_DURATION,
        PERSISTENT_ENDS_EARLY,
    ),
    ("play.damage_and_healing", "receiving_healing"): (HIT_POINT_CEILING,),
    (FERAL, "feral_instinct"): (FERAL_INSTINCT,),
}


def test_c20_types_what_the_superseded_c19_did_not() -> None:
    """The superseded C19 (its pinned file) types none of the six facts; the
    recorded C20 (its pinned file) carries each beside C19's own facts there,
    and nothing else; the selected release carries them unchanged. On C19,
    Relentless Rage's reader refuses by name."""
    before, recorded = c19_index(), c20_index()
    for (record, component), payloads in C20_FACTS.items():
        prior = before.component(record, component)
        found = recorded.component(record, component)
        assert prior is not None and found is not None
        families = {f.fact.FAMILY.value for f in prior.facts}  # type: ignore[attr-defined]
        assert not families & {p["family"] for p in payloads}
        assert sorted(map(repr, (f.fact for f in found.facts))) == sorted(
            map(
                repr,
                (*(f.fact for f in prior.facts), *map(fact_from_payload, payloads)),
            )
        )
        now = selected_index().component(record, component)
        assert now is not None
        assert sorted(map(repr, (f.fact for f in now.facts))) == sorted(
            map(repr, (f.fact for f in found.facts))
        )
    assert rage.relentless_save(_raging(11)).dc == 10
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.relentless_save(_raging(11, index=before))
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "not typed under this binding" in caught.value.detail


def _raging(
    level: int,
    *,
    current: int = 80,
    index: AuthorityIndex | None = None,
    items: tuple[Any, ...] = (CLUB,),
) -> TurnCharacter:
    """A raging Barbarian *level* with 80 maximum Hit Points (the builder's
    sheet records fewer than twice its level), at *current*. A Persistent
    Rage holder's Rage is recorded as :func:`.rage.resolve` records it."""
    index = index or selected_index()
    character = _barbarian(level=level, index=index, raging=True, items=items)
    if level >= 15:
        effect = character.stored.state.active_effects[0]  # type: ignore[index]
        ends = EffectEnd(kind="special")  # type: ignore[arg-type]
        character = _with_state(
            character, active_effects=(effect.model_copy(update={"ends": ends}),)
        )
    hp = character.stored.state.hit_points
    assert hp is not None
    return _with_state(
        character,
        hit_points=hp.model_copy(update={"maximum": 80, "current": current}),
        classes=berserker(character),
    )


def berserker(character: TurnCharacter) -> tuple[Any, ...]:
    """The Barbarian's classes with its subclass recorded from level 3 (the
    SRD's one, Path of the Berserker): a legal sheet past its subclass level
    records one, and play refuses what an unchosen one could change (#231)."""
    return tuple(
        (
            c.model_copy(
                update={
                    "subclass_record_key": "classes.barbarian.path_of_the_berserker"
                }
            )
            if c.level >= 3
            else c
        )
        for c in character.stored.state.classes or ()
    )


def _counter(counter_id: str, expended: int, maximum: int | None = None) -> Any:
    record, component = counter_id.split("/")
    return UsageCounter(
        counter_id=counter_id,
        source=GrantSource(record_key=record, component_key=component),
        maximum=maximum,
        expended=expended,
    )


def _with_counter(character: TurnCharacter, counter: UsageCounter) -> TurnCharacter:
    kept = tuple(
        c
        for c in character.stored.state.usage_counters or ()
        if c.counter_id != counter.counter_id
    )
    return _with_state(character, usage_counters=(*kept, counter))


def _own(character: TurnCharacter, counter_id: str) -> int:
    found = [
        c
        for c in character.stored.state.usage_counters or ()
        if c.counter_id == counter_id
    ]
    return found[0].expended if found else 0


def _hp(character: TurnCharacter) -> int:
    hp = character.stored.state.hit_points
    assert hp is not None
    return hp.current


class _Decider:
    """A decision source and dice: each answer in turn, each d20 face."""

    def __init__(self, answer: str | None, *d20s: int) -> None:
        self.answer, self.d20s = answer, list(d20s)
        self.asked: list[Any] = []
        self.rolled: list[str] = []

    def roll_described(self, expression: str, request: Any) -> Any:
        from afterworlds.models.rpg import DiceResult

        self.rolled.append(expression)
        face = self.d20s.pop(0)
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    def roll(self, expression: str) -> Any:  # pragma: no cover - unused
        raise AssertionError("described rolls only")

    def decide(self, request: Any) -> str | None:
        self.asked.append(request)
        return self.answer


def _drop(character: TurnCharacter, dice: Any, extra: int = 1) -> Any:
    """Fire damage *extra* beyond its Hit Points (no resistance), not a
    creature's damage roll (so no Reaction such as Retaliation answers it)."""
    damage.preflight(character, DamageType.FIRE, relentless=True, creature=False)
    taken = damage.take_damage(
        character,
        _hp(character) + extra,
        DamageType.FIRE,
        critical=False,
        relentless=True,
    )
    return damage.with_relentless_rage(character, taken, dice)


# ---------------------------------------------------------------------------
# Relentless Rage
# ---------------------------------------------------------------------------


def test_a_success_sets_twice_the_barbarian_level_and_the_rage_stands() -> None:
    barbarian = _raging(11)
    dice = _Decider("relentless_rage", 18)
    taken = _drop(barbarian, dice)
    assert taken.outcome == "relentless_rage"
    assert taken.relentless["result"] == "succeeded"
    assert taken.relentless["dc"] == 10 and taken.relentless["hit_points"] == 22
    [question] = dice.asked
    assert [o.option_id for o in question.options] == ["relentless_rage", "drop_to_0"]
    after = with_effects(barbarian, list(taken.effects))
    assert _hp(after) == 22
    assert ConditionKind.UNCONSCIOUS not in {
        c.condition for c in after.stored.state.conditions or ()
    }
    assert rage.active(after) is not None
    assert _own(after, rage.RELENTLESS_COUNTER) == 1
    assert "relentless_rage" in taken.provenance()


def test_a_failure_drops_to_0_ends_the_rage_and_is_still_a_use() -> None:
    barbarian = _raging(11)
    taken = _drop(barbarian, _Decider("relentless_rage", 1))
    assert taken.outcome == "unconscious_and_dying"
    assert taken.relentless["result"] == "failed"
    after = with_effects(barbarian, list(taken.effects))
    assert _hp(after) == 0 and rage.active(after) is None
    assert _own(after, rage.RELENTLESS_COUNTER) == 1


@pytest.mark.parametrize(
    ("answer", "result"), [("drop_to_0", "declined"), (None, "not_asked")]
)
def test_declining_or_no_decision_source_drops_and_spends_nothing(
    answer: str | None, result: str
) -> None:
    barbarian = _raging(11)
    dice: Any = _Decider(answer) if answer else object()
    taken = _drop(barbarian, dice)
    assert taken.outcome == "unconscious_and_dying"
    assert taken.relentless["result"] == result
    after = with_effects(barbarian, list(taken.effects))
    assert rage.active(after) is None
    assert _own(after, rage.RELENTLESS_COUNTER) == 0


def test_the_dc_rises_by_5_per_use_and_resets_on_either_rest() -> None:
    barbarian = _raging(11)
    first = _drop(barbarian, _Decider("relentless_rage", 18))
    again = with_effects(barbarian, list(first.effects))
    assert rage.relentless_save(again).dc == 15
    second = _drop(again, _Decider("relentless_rage", 1))
    assert second.relentless["dc"] == 15
    assert second.relentless["uses_after"] == 2
    used = _with_counter(
        _barb(level=11, index=selected_index()), _counter(rage.RELENTLESS_COUNTER, 2)
    )
    for finish, kind in ((_short_finish(), "short"), (_long_finish(), "long")):
        after, _ = _run(_start(used, kind), finish)
        assert _own(after, rage.RELENTLESS_COUNTER) == 0, kind


def test_a_credited_interruption_resets_the_dc_but_a_fresh_10_minutes_does_not() -> (
    None
):
    """The fresh-hour ruling: 70 minutes, interrupted, is a Short Rest's
    benefits; 10 fresh minutes after resuming confer none."""
    used = _with_counter(
        _barb(level=11, index=selected_index()), _counter(rage.RELENTLESS_COUNTER, 2)
    )
    resting = _start(used, "long")
    resting, record = _run(
        resting, _step("interrupt", "rest-1.1", 70 * 60, **_exertion(), **DECLINE)
    )
    assert json.loads(record.modifiers_json)["credited"] is True
    assert _own(resting, rage.RELENTLESS_COUNTER) == 0
    resting = _with_counter(resting, _counter(rage.RELENTLESS_COUNTER, 1))
    resting, _ = _run(resting, _step("resume", "rest-1.1"))
    resting, record = _run(resting, _step("interrupt", "rest-1.2", 600, **_exertion()))
    assert json.loads(record.modifiers_json)["credited"] is False
    assert _own(resting, rage.RELENTLESS_COUNTER) == 1


def test_dying_outright_or_a_calm_holder_is_never_offered_it() -> None:
    """Massive damage, or an attack whose clause kills at 0 Hit Points (the
    Gibbering Mouther's Bite, ``monsters-A-Z.md``:7000), is dying outright."""
    barbarian = _raging(11)
    hp = barbarian.stored.state.hit_points
    assert hp is not None
    dice = _Decider("relentless_rage", 18)
    dead = _drop(barbarian, dice, extra=hp.maximum)
    assert dead.outcome != "relentless_rage" and dead.relentless is None
    bitten = damage.take_damage(
        barbarian,
        2 * hp.current + 2,  # halved by Rage: 1 past 0, not massive
        DamageType.PIERCING,
        critical=False,
        dies_at_zero=True,
        relentless=True,
    )
    assert bitten.outcome == "died_by_attack"
    assert damage.with_relentless_rage(barbarian, bitten, dice) is bitten
    assert dice.asked == []
    calm = _barbarian(level=11, index=selected_index())
    taken = _drop(calm, dice)
    assert taken.outcome == "unconscious_and_dying" and taken.relentless is None


def test_the_hit_points_are_held_under_the_effective_maximum() -> None:
    barbarian = _raging(11)
    hp = barbarian.stored.state.hit_points
    assert hp is not None
    reduced = _with_state(
        barbarian,
        hit_points=hp.model_copy(update={"maximum_reduction": 70, "current": 10}),
    )
    taken = _drop(reduced, _Decider("relentless_rage", 18))
    assert taken.relentless["hit_points"] == 10
    assert "rule:play.damage_and_healing" in taken.relentless["authorities"]
    # Without the typed ceiling, the cap is refused before any die.
    healing = c19_index().component("play.damage_and_healing", "receiving_healing")
    assert healing is not None
    no_ceiling = _with_facts(
        {
            ("play.damage_and_healing", "receiving_healing"): tuple(
                f.fact for f in healing.facts
            )
        },
        selected_index(),
    )
    bare = dataclasses.replace(reduced, index=no_ceiling)
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(bare, DamageType.FIRE, relentless=True)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


def test_an_override_on_the_feature_is_reported_as_one() -> None:
    touched = dataclasses.replace(selected_index(), overridden=frozenset({RELENTLESS}))
    barbarian = dataclasses.replace(_raging(11), index=touched)
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(barbarian, DamageType.FIRE, relentless=True)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert f"an override changed {RELENTLESS}" in caught.value.detail


def test_legacy_state_an_absent_counter_is_unused_a_foreign_one_refuses() -> None:
    barbarian = _raging(11)
    assert _own(barbarian, rage.RELENTLESS_COUNTER) == 0
    assert rage.relentless_save(barbarian).dc == 10
    foreign = _with_counter(barbarian, _counter(rage.RELENTLESS_COUNTER, 1, maximum=3))
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.relentless_save(foreign)
    assert caught.value.kind is RefusalKind.MISSING_STATE


# The real incoming routes ----------------------------------------------------


@lru_cache(maxsize=1)
def _wolf() -> Any:
    """One wolf: a replayed instruction names the same roller."""
    return _creature(hp=40)


def _bitten(barbarian: TurnCharacter, dice: Any, hidden: bool = False) -> Any:
    wolf = _wolf()
    proposal = _bite(wolf, barbarian)
    if hidden:
        proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
    subjects = {("creature", str(wolf.subject_id)): wolf}
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, barbarian, subjects)
    return adapter.resolve_roll(proposal, barbarian, None, dice, False, subjects)


def test_a_wolf_bite_offers_the_save_after_its_dice() -> None:
    """The Bite (1d6 + 2 piercing, halved by Rage) drops a holder at 3 Hit
    Points to 0: the player is asked, the save made, the Rage kept."""
    barbarian = _raging(11, current=3)
    dice = _Dice(19, (4,), choice="relentless_rage", saves=(18,))
    record = _bitten(barbarian, dice)
    assert dice.events[-2:] == ["decide:relentless_rage", "1d20"]
    p = json.loads(record.modifiers_json)
    [hit] = p["damage"]
    assert hit["relentless_rage"]["result"] == "succeeded"
    after = _applied(barbarian, record)
    assert _hp(after) == 22 and rage.active(after) is not None


def test_a_hidden_bite_asks_at_once_naming_nothing_hidden() -> None:
    """Owner ruling A: the question names the drop and the character's own
    save, never the attacker, the attack, its roll or its damage."""
    barbarian = _raging(11, current=3)
    dice = _Dice(19, (4,), choice="relentless_rage", saves=(18,))
    record = _bitten(barbarian, dice, hidden=True)
    assert dice.events[-2:] == ["decide:relentless_rage", "1d20"]
    assert record.visibility is RollVisibility.HIDDEN
    [hit] = json.loads(record.modifiers_json)["damage"]
    assert hit["relentless_rage"]["result"] == "succeeded"
    assert _hp(_applied(barbarian, record)) == 22


def _private(text: str) -> None:
    """Nothing of the hidden bite: its attacker, attack, roll or damage."""
    lowered = text.lower()
    for leak in ("wolf", "bite", "attack", "piercing", "19", "damage", "+"):
        assert leak not in lowered, leak


def test_a_hidden_trample_asks_it_too() -> None:
    """Owner ruling A on the save-effect route: a hidden Trampling Charge."""
    from afterworlds.models.rpg import CreatureSaveEffectSelection
    from tests.pipeline.rpg.test_rage_combat import _ref

    barbarian = _raging(11, current=3)
    key = "monsters.centaur.centaur_trooper"
    centaur = _creature(key, hp=45)
    proposal = RollProposal(
        check_label="Trampling Charge",
        subsystem_tag="trample",
        visibility=RollVisibility.HIDDEN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(centaur),
            entry="Trampling Charge",
            targets=(_ref(barbarian),),
            follows_move=True,
        ),
    )
    subjects = {("creature", str(centaur.subject_id)): centaur}
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, barbarian, subjects)
    dice = _Dice(2, (3,), choice="relentless_rage", saves=(18,))
    record = adapter.resolve_roll(proposal, barbarian, None, dice, False, subjects)
    assert "decide:relentless_rage" in dice.events
    [target] = json.loads(record.modifiers_json)["targets"]
    assert target["damage"]["relentless_rage"]["result"] == "succeeded"
    assert record.visibility is RollVisibility.HIDDEN


@pytest.mark.parametrize(
    ("choice", "result"),
    [(None, "not_asked"), ("drop_to_0", "declined"), ("relentless_rage", "succeeded")],
)
def test_a_trample_save_effect_offers_it_too(choice: str | None, result: str) -> None:
    """The Trampling Charge asks the raging holder's player: a success holds
    it at twice its level with the Rage standing; declining, or no answer,
    lets the drop stand with no save rolled."""
    barbarian = _raging(11, current=3)
    dice = _Dice(2, (3,), choice=choice, saves=(18,))
    record = _trampled(barbarian, dice)
    assert "decide:relentless_rage" in dice.events
    [target] = json.loads(record.modifiers_json)["targets"]
    relentless = target["damage"]["relentless_rage"]
    assert relentless["result"] == result
    after = _applied(barbarian, record)
    if result == "succeeded":
        assert relentless["hit_points"] == 22 and relentless["uses_after"] == 1
        assert _hp(after) == 22 and rage.active(after) is not None
    else:
        assert "save" not in relentless
        assert rage.active(after) is None


def test_a_trample_with_no_decision_source_lets_the_drop_stand() -> None:
    barbarian = _raging(11, current=3)
    record = _trampled(barbarian)  # rolls, but has no decision source
    [target] = json.loads(record.modifiers_json)["targets"]
    relentless = target["damage"]["relentless_rage"]
    assert relentless["result"] == "not_asked" and "save" not in relentless
    assert rage.active(_applied(barbarian, record)) is None


_SEQUENCE = UUID("00000000-0000-0000-0000-0000000c2011")


def test_the_question_pauses_after_the_dice_and_resumes_on_the_same_rolls() -> None:
    barbarian = _raging(11, current=3)
    actor = ("character", str(barbarian.subject_id))

    def dice(backend: _Backend, **kw: Any) -> SequenceDice:
        return SequenceDice(
            backend=backend,
            sequence_id=_SEQUENCE,
            actor=actor,
            player_rolls=False,
            holders={},  # no reroll holder (CRD Issue 15d)
            **kw,
        )

    def run(**kw: Any) -> tuple[Any, SequenceDice]:
        # A backend that would miss (d20 2, damage 1): the attack and damage
        # dice are served from the store; only the save after the answer is
        # new, and it fails on this backend's 2.
        source = dice(_Backend(attack=2, damage=1), **kw)
        with source.operation(0, hidden=False):
            return _bitten(barbarian, source), source

    first = dice(_Backend(attack=19, damage=4))
    with first.operation(0, hidden=False), pytest.raises(PlayerInputRequired) as paused:
        _bitten(barbarian, first)
    assert paused.value.decision is not None
    snapshot, op, index = paused.value.decision
    assert [o.option_id for o in snapshot.options] == ["relentless_rage", "drop_to_0"]
    # The attack and damage dice were rolled before the question.
    rolled = [s.roll for s in first.new_steps if s.roll is not None]
    assert len(rolled) == 2
    accept = AcceptedDecision(snapshot, "relentless_rage", op, index)
    record, resumed = run(rolls={0: rolled}, accept=accept)
    assert resumed.accept is None
    [hit] = json.loads(record.modifiers_json)["damage"]
    assert hit["rolled"] == 6  # the stored 1d6 (4) + 2, not the backend's 1
    assert hit["relentless_rage"]["result"] == "failed"
    assert hit["relentless_rage"]["save"]["raw_rolls"] == [2]
    assert [s.roll.snapshot.die_index for s in resumed.new_steps if s.roll] == [2]
    replay, _ = run(
        rolls={0: [*rolled, *(s.roll for s in resumed.new_steps if s.roll)]},
        decisions={op: [accept]},
    )
    assert replay.modifiers_json == record.modifiers_json
    assert replay.sheet_effects == record.sheet_effects


def test_a_characters_rerolls_follow_its_flag_species_and_typing() -> None:
    """CRD Issue 15d: Heroic Inspiration only while held, Luck only for a
    Halfling, each as the selected C23 types it, with the standing
    hidden-roll preference read from the sheet."""
    from afterworlds.pipeline.rpg import rerolls

    barbarian = _raging(5)

    def typed(holder: Any, ability: str) -> tuple[Any, ...]:
        source = holder.source(ability)
        assert source is not None and source.digest
        return source.ability, source.d20_test_only, source.on_face

    assert rerolls.holder_of(barbarian) is None  # neither held nor a Halfling
    species = barbarian.stored.state.species
    assert species is not None and species.record_key != "character_origins.halfling"
    inspired = _with_state(
        barbarian,
        heroic_inspiration=True,
        heroic_inspiration_hidden_reroll="reroll_natural_1",
    )
    holder = rerolls.holder_of(inspired)
    assert holder is not None and holder.luck is None
    assert typed(holder, rerolls.HEROIC) == (rerolls.HEROIC, False, None)
    assert holder.hidden_heroic == "reroll_natural_1"
    halfling = _with_state(
        barbarian,
        species=species.model_copy(update={"record_key": "character_origins.halfling"}),
    )
    holder = rerolls.holder_of(halfling)
    assert holder is not None and holder.heroic is None
    assert typed(holder, rerolls.LUCK) == (rerolls.LUCK, True, 1)


def test_a_halflings_save_refuses_luck_until_it_executes() -> None:
    """CRD Issue 15d: on the historical C22 (untyped), Luck is a contributor
    the Relentless save cannot apply, so its guard refuses (the operation
    there refuses its release first); on the selected C23 (typed) the dice
    path applies it and the save resolves."""
    from afterworlds.ingestion.mechanical.representation import AbilityScore
    from afterworlds.pipeline.rpg import saves
    from tests.services.dnd5e_state.test_trait_legality import c22_index

    raging = _raging(11, current=3)
    species = raging.stored.state.species
    assert species is not None
    halfling = _with_state(
        raging,
        species=species.model_copy(update={"record_key": "character_origins.halfling"}),
    )
    untyped = dataclasses.replace(halfling, index=c22_index())
    with pytest.raises(AdjudicationRefusal) as refused:
        saves.prepare(untyped, AbilityScore.CONSTITUTION, 10, "relentless_rage")
    assert "character_origins.halfling/luck" in refused.value.detail
    actor = ("character", str(halfling.subject_id))

    def run(*faces: int, **kw: Any) -> Any:
        source = SequenceDice(
            backend=_Backend(attack=faces[0], damage=faces[1]),
            sequence_id=_SEQUENCE,
            actor=actor,
            player_rolls=False,
            holders={},
            **kw,
        )
        with source.operation(0, hidden=False):
            return _bitten(halfling, source), source

    def resumed() -> Any:
        with pytest.raises(PlayerInputRequired) as paused:
            run(19, 4)
        snapshot, op, index = paused.value.decision
        first = SequenceDice(
            backend=_Backend(attack=19, damage=4),
            sequence_id=_SEQUENCE,
            actor=actor,
            player_rolls=False,
            holders={},
        )
        with first.operation(0, hidden=False), pytest.raises(PlayerInputRequired):
            _bitten(halfling, first)
        rolled = [s.roll for s in first.new_steps if s.roll is not None]
        accept = AcceptedDecision(snapshot, "relentless_rage", op, index)
        return run(18, 4, rolls={0: rolled}, accept=accept)[0]

    record = resumed()
    [hit] = json.loads(record.modifiers_json)["damage"]
    assert hit["relentless_rage"]["result"] == "succeeded"


@pytest.mark.parametrize("hidden", [True, False])
def test_luck_rerolls_the_relentless_save_after_the_question(hidden: bool) -> None:
    """CRD Issue 15d: the Relentless save is a D20 Test of the holder's. A
    hidden 1 takes Luck without asking; a shown 1 asks as the operation's
    next question. Either way the save stands on the reroll."""
    from afterworlds.models.rpg import DiceResult
    from afterworlds.pipeline.rpg import rerolls

    barbarian = _raging(11, current=3)
    actor = ("character", str(barbarian.subject_id))
    luck = rerolls.Source(rerolls.LUCK, True, 1, "digest")
    lucky = {actor: rerolls.Holder(subject=actor, luck=luck)}

    class Faces:
        def __init__(self, *faces: int) -> None:
            self.faces = list(faces)

        def roll(self, expression: str) -> DiceResult:
            face = self.faces.pop(0)
            return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    def dice(*faces: int, **kw: Any) -> SequenceDice:
        return SequenceDice(
            backend=Faces(*faces),
            sequence_id=_SEQUENCE,
            actor=actor,
            player_rolls=False,
            holders=lucky,
            **kw,
        )

    def bite(source: SequenceDice) -> Any:
        with source.operation(0, hidden=hidden):
            return _bitten(barbarian, source, hidden=hidden)

    first = dice(19, 4)
    with pytest.raises(PlayerInputRequired) as paused:
        bite(first)
    snapshot, op, index = paused.value.decision
    rolled = [s.roll for s in first.new_steps if s.roll is not None]
    relentless = AcceptedDecision(snapshot, "relentless_rage", op, index)
    resumed = dice(1, 18, rolls={0: rolled}, accept=relentless)
    if not hidden:
        with pytest.raises(PlayerInputRequired) as asked:
            bite(resumed)
        question, op, index = asked.value.decision
        assert index == 1
        assert [o.option_id for o in question.options] == ["luck:0", "keep"]
        rolled += [s.roll for s in resumed.new_steps if s.roll is not None]
        resumed = dice(
            18,
            rolls={0: rolled},
            decisions={0: [relentless]},
            accept=AcceptedDecision(question, "luck:0", op, index),
        )
    record = bite(resumed)
    [hit] = json.loads(record.modifiers_json)["damage"]
    assert hit["relentless_rage"]["result"] == "succeeded"
    assert hit["relentless_rage"]["save"]["raw_rolls"] == [18]
    reroll = [s.roll for s in resumed.new_steps if s.roll is not None][-1]
    assert reroll.snapshot.reroll is not None and reroll.result.raw_rolls == (18,)
    assert not resumed.spent_effects  # Luck is free


# ---------------------------------------------------------------------------
# Persistent Rage
# ---------------------------------------------------------------------------


def test_entering_records_no_turn_edge_and_no_election() -> None:
    barbarian = _barbarian(level=15, index=selected_index(), items=(CLUB,))
    record = _resolve(barbarian, _rage(), _coordination(barbarian, 1))
    after = _applied(barbarian, record)
    standing = rage.active(after)
    assert standing is not None and standing.ends is not None
    assert standing.ends.turn is None and standing.selections is None
    assert _rages(after).expended == 1
    for mode in ("extend", "elect"):
        with pytest.raises(AdjudicationRefusal) as caught:
            _resolve(after, _rage(mode), _coordination(after, 2))
        assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_a_turn_bound_rage_stored_for_a_holder_is_not_read_as_standing() -> None:
    legacy = _barbarian(level=15, index=selected_index(), raging=True)
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.active(legacy)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "Persistent Rage span" in caught.value.detail


def test_only_unconscious_or_heavy_armor_ends_it_early() -> None:
    holder = _raging(15)
    assert rage.kept_through(holder, frozenset({ConditionKind.STUNNED}))
    assert rage.kept_through(holder, frozenset({ConditionKind.INCAPACITATED}))
    assert not rage.kept_through(holder, frozenset({ConditionKind.UNCONSCIOUS}))
    assert not rage.kept_through(_raging(11), frozenset({ConditionKind.STUNNED}))
    armored = _raging(15, items=(PLATE,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(armored, _rage(seconds=60), TurnCoordination())
    assert "plate_armor is worn" in caught.value.detail


def test_it_lasts_10_minutes_of_attested_time() -> None:
    holder = _raging(15)
    kept = _applied(holder, _resolve(holder, _rage(seconds=599), TurnCoordination()))
    assert rage.active(kept) is not None
    ended = _resolve(kept, _rage(seconds=600), TurnCoordination())
    assert json.loads(ended.modifiers_json)["result"] == "ended"
    assert rage.active(_applied(kept, ended)) is None


def _initiative(hidden: bool = False) -> RollProposal:
    return RollProposal(
        check_label="Initiative",
        subsystem_tag="combat",
        visibility=RollVisibility.HIDDEN if hidden else RollVisibility.SHOWN,
        operation="initiative",
    )


def test_feral_instinct_gives_advantage_on_initiative() -> None:
    barbarian = _barbarian(level=7, index=selected_index())
    dice = _Decider(None, 12)
    record = _resolve(barbarian, _initiative(), dice=dice)
    assert dice.rolled == ["2d20kh1"]
    p = json.loads(record.modifiers_json)
    assert p["advantage_sources"] == [f"{FERAL}/feral_instinct"]
    assert f"feature:{FERAL}" in p["authorities"]
    # Below level 7 it is not held.
    young = _Decider(None, 12)
    _resolve(_barbarian(level=6, index=selected_index()), _initiative(), dice=young)
    assert young.rolled == ["1d20"]


def test_feral_instinct_is_cancelled_by_surprise_in_an_encounter() -> None:
    from tests.pipeline.rpg.test_encounters import _start as _start_encounter

    barbarian, wolf = _barbarian(level=7, index=selected_index()), _wolf()
    subjects = {("creature", str(wolf.subject_id)): wolf}
    adapter = D20RulesSystemAdapter()
    for surprised, expression in (([], "2d20kh1"), ([barbarian], "1d20")):
        proposal = _start_encounter([barbarian, wolf], surprised=surprised)
        adapter.require_supported(proposal, barbarian, subjects)
        record = adapter.resolve_roll(
            proposal, barbarian, None, _Deciding(None, 12), False, subjects
        )
        [mine] = [
            r
            for r in json.loads(record.modifiers_json)["rolls"]
            if r["members"][0]["kind"] == "character"
        ]
        assert mine["advantage_sources"] == [f"{FERAL}/feral_instinct"]
        assert bool(mine["disadvantage_sources"]) is bool(surprised)
        assert mine["expression"].startswith(expression), mine["expression"]


def test_feral_instinct_refuses_when_overridden_or_untyped() -> None:
    touched = dataclasses.replace(selected_index(), overridden=frozenset({FERAL}))
    overridden = dataclasses.replace(_barbarian(level=7), index=touched)
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(_initiative(), overridden, {})
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    # A story still bound to the superseded C19 (which does not type it)
    # is refused at the release.
    legacy = _barbarian(level=7, index=c19_index())
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(_initiative(), legacy, {})
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert f"projection {C19_PROJECTION}" in caught.value.detail
    assert checks.FERAL_INSTINCT in checks.INITIATIVE_CONTRIBUTORS


def test_rolling_initiative_offers_the_regain_once_until_a_long_rest() -> None:
    holder = _barbarian(level=15, index=selected_index(), expended=2)
    dice = _Decider("regain_rage", 12)
    record = _resolve(holder, _initiative(), dice=dice)
    assert [o.option_id for o in dice.asked[0].options] == [
        "regain_rage",
        "keep_persistent_rage",
    ]
    assert json.loads(record.modifiers_json)["persistent_rage"]["result"] == "regained"
    after = _applied(holder, record)
    assert _rages(after).expended == 0 and _own(after, rage.PERSISTENT_COUNTER) == 1
    # Spent: a later Initiative with uses expended asks nothing.
    spent = _barbarian(level=15, index=selected_index(), expended=1)
    spent = _with_counter(spent, _counter(rage.PERSISTENT_COUNTER, 1, maximum=1))
    later = _Decider("regain_rage", 12)
    assert "persistent_rage" not in json.loads(
        _resolve(spent, _initiative(), dice=later).modifiers_json
    )
    assert later.asked == []
    # A Short Rest does not return it; a Long Rest does.
    rested = _with_counter(
        _barb(level=15, index=selected_index(), expended=1),
        _counter(rage.PERSISTENT_COUNTER, 1, maximum=1),
    )
    short, _ = _run(_start(rested), _short_finish())
    assert _own(short, rage.PERSISTENT_COUNTER) == 1
    long, _ = _run(_start(rested, "long"), _long_finish())
    assert _own(long, rage.PERSISTENT_COUNTER) == 0


@pytest.mark.parametrize(
    ("answer", "result"), [("keep_persistent_rage", "declined"), (None, "not_asked")]
)
def test_declining_or_no_decision_source_spends_nothing(
    answer: str | None, result: str
) -> None:
    holder = _barbarian(level=15, index=selected_index(), expended=2)
    record = _resolve(holder, _initiative(), dice=_Decider(answer, 12))
    assert json.loads(record.modifiers_json)["persistent_rage"]["result"] == result
    assert record.sheet_effects == ()
    # Nothing expended: nothing offered.
    full = _barbarian(level=15, index=selected_index())
    dice = _Decider("regain_rage", 12)
    _resolve(full, _initiative(), dice=dice)
    assert dice.asked == []


REGAIN = {"persistent_rage_hidden_initiative": "regain_expended_uses"}


def _holder(expended: int = 2, **state: Any) -> TurnCharacter:
    """A Barbarian 15 (a High Elf: no Halfling Luck on Initiative)."""
    holder = _barbarian(level=15, index=selected_index(), expended=expended)
    return _with_state(holder, **state) if state else holder


@pytest.mark.parametrize(
    ("preference", "result", "expended"),
    [({}, "saved_for_later", 2), (REGAIN, "regained", 0)],
    ids=["absent-saves", "regain"],
)
def test_a_hidden_initiative_never_asks_the_standing_preference_decides(
    preference: dict[str, Any], result: str, expended: int
) -> None:
    """#231 Owner decision of 12 December 2026: a hidden Initiative never
    interrupts; absent (every earlier sheet) saves the regain for later."""
    holder = _holder(**preference)
    D20RulesSystemAdapter().require_supported(_initiative(hidden=True), holder, {})
    dice = _Decider("regain_rage", 12)
    record = _resolve(holder, _initiative(hidden=True), dice=dice)
    assert dice.asked == []
    p = json.loads(record.modifiers_json)["persistent_rage"]
    assert (p["result"], p["chosen_by"]) == (result, "standing_preference")
    after = _applied(holder, record)
    assert _rages(after).expended == expended
    assert _own(after, rage.PERSISTENT_COUNTER) == (1 if expended == 0 else 0)
    assert record.visibility is RollVisibility.HIDDEN
    view = D20RulesSystemAdapter().to_writer_view(record)
    assert (view.check_label, view.player_facing_summary) == (
        "",
        "The scene continues.",
    )


def test_a_shown_initiative_still_asks_whatever_is_stored() -> None:
    dice = _Decider("keep_persistent_rage", 12)
    record = _resolve(_holder(**REGAIN), _initiative(), dice=dice)
    assert len(dice.asked) == 1
    assert json.loads(record.modifiers_json)["persistent_rage"]["result"] == "declined"


def test_the_preference_is_validated_and_survives_a_reload() -> None:
    from afterworlds.models.dnd5e_state import Dnd5eCharacterState
    from afterworlds.services.dnd5e_state.validation import validate_character

    state = _holder(**REGAIN).stored.state
    reloaded = Dnd5eCharacterState.model_validate_json(state.model_dump_json())
    assert reloaded.persistent_rage_hidden_initiative == "regain_expended_uses"
    assert validate_character(selected_index(), reloaded) == ()
    legacy = Dnd5eCharacterState.model_validate_json(
        _holder().stored.state.model_dump_json(
            exclude={"persistent_rage_hidden_initiative"}
        )
    )
    assert legacy.persistent_rage_hidden_initiative is None
    early = _with_state(_barbarian(level=11, index=selected_index()), **REGAIN)
    failures = validate_character(selected_index(), early.stored.state)
    assert [f.path for f in failures] == ["persistent_rage_hidden_initiative"]
    assert validate_character(selected_index(), _barbarian(level=11).stored.state) == ()


def _resting(expended: int, kind: str = "long", **state: Any) -> TurnCharacter:
    """A Barbarian 15 resting."""
    return _start(_holder(expended, **state), kind)


def _stopped(expended: int, hidden: bool = False, **state: Any) -> TurnCharacter:
    """Initiative rolled over a running Long Rest, the regain waiting."""
    resting = _resting(expended, **state)
    record = _resolve(resting, _initiative(hidden=hidden), dice=_Decider(None, 12))
    return _applied(resting, record)


def _episode_of(character: TurnCharacter) -> Any:
    anchors = character.stored.state.rest_anchors
    assert anchors is not None
    return anchors.episode


def test_initiative_over_a_running_rest_waits_for_its_settlement() -> None:
    resting = _resting(2)
    dice = _Decider("regain_rage", 12)
    record = _resolve(resting, _initiative(), dice=dice)
    assert dice.asked == []
    p = json.loads(record.modifiers_json)["persistent_rage"]
    assert p["result"] == "after_rest_settlement"
    after = _applied(resting, record)
    episode = _episode_of(after)
    assert episode.stopped_by == "rolling_initiative"
    assert episode.regain_waits == "ask"
    assert _rages(after).expended == 2 and _own(after, rage.PERSISTENT_COUNTER) == 0


def test_a_credited_interruption_gives_its_use_first_then_offers_the_rest() -> None:
    """70 minutes of a Long Rest, then Initiative: the Short Rest's benefits
    give one use back, then the regain is offered for the one still spent."""
    stopped = _stopped(2)
    dice = _Decider("regain_rage")
    after, record = _settle(
        stopped, _step("interrupt", "rest-1.1", 70 * 60, **DECLINE), dice
    )
    [asked] = dice.asked
    assert "1 use(s) of Rage are still expended" in asked.prompt
    p = json.loads(record.modifiers_json)
    assert p["credited"] is True
    assert {u["counter"]: u["expended_after"] for u in p["uses"]}[
        _rages(stopped).counter_id
    ] == 1
    assert p["persistent_rage"]["result"] == "regained"
    assert p["persistent_rage"]["expended_before"] == 1
    assert _rages(after).expended == 0 and _own(after, rage.PERSISTENT_COUNTER) == 1
    episode = _episode_of(after)
    assert episode.status == "interrupted" and episode.regain_waits is None


def test_an_uncredited_interruption_offers_every_spent_use() -> None:
    """10 fresh minutes earn nothing: the regain is offered for both uses."""
    stopped = _stopped(2)
    dice = _Decider("keep_persistent_rage")
    after, record = _settle(stopped, _step("interrupt", "rest-1.1", 600), dice)
    p = json.loads(record.modifiers_json)
    assert p["credited"] is False
    assert p["persistent_rage"]["result"] == "declined"
    assert p["persistent_rage"]["expended_before"] == 2
    assert _rages(after).expended == 2 and _own(after, rage.PERSISTENT_COUNTER) == 0


def test_with_nothing_left_after_the_credit_nothing_is_offered_or_spent() -> None:
    stopped = _stopped(1)
    dice = _Decider("regain_rage")
    after, record = _settle(
        stopped, _step("interrupt", "rest-1.1", 70 * 60, **DECLINE), dice
    )
    assert dice.asked == []
    p = json.loads(record.modifiers_json)
    assert p["persistent_rage"]["result"] == "nothing_to_regain"
    assert _rages(after).expended == 0 and _own(after, rage.PERSISTENT_COUNTER) == 0


def test_damage_then_initiative_still_waits_and_a_short_rest_settles_it() -> None:
    """The rest already stopped by damage: Initiative marks the regain as
    waiting without replacing the first interruption; an interrupted Short
    Rest ends, and the regain is offered as it does."""
    from afterworlds.pipeline.rpg import rest_marks

    resting = _resting(2, "short")
    [mark] = rest_marks.stopped(resting, "taking_damage")
    hurt = with_effects(resting, [mark])
    stopped = _applied(hurt, _resolve(hurt, _initiative(), dice=_Decider(None, 12)))
    episode = _episode_of(stopped)
    assert episode.stopped_by == "taking_damage" and episode.regain_waits == "ask"
    dice = _Decider("regain_rage")
    after, record = _settle(stopped, _step("interrupt", "rest-1.1", 600), dice)
    assert json.loads(record.modifiers_json)["persistent_rage"]["result"] == "regained"
    assert _episode_of(after) is None and _rages(after).expended == 0


def test_a_hidden_initiative_over_a_rest_keeps_its_choice_and_never_asks() -> None:
    """The preference as of the hidden roll waits on the settlement, which
    applies it after the credit without a question, even if the stored
    preference has changed since."""
    stopped = _stopped(2, hidden=True, **REGAIN)
    episode = _episode_of(stopped)
    assert episode.regain_waits == "regain_expended_uses"
    changed = _with_state(stopped, persistent_rage_hidden_initiative=None)
    dice = _Decider("keep_persistent_rage")
    after, record = _settle(
        changed, _step("interrupt", "rest-1.1", 70 * 60, **DECLINE), dice
    )
    assert dice.asked == []
    p = json.loads(record.modifiers_json)["persistent_rage"]
    assert (p["result"], p["chosen_by"]) == ("regained", "standing_preference")
    assert p["expended_before"] == 1  # the credit came first
    assert _rages(after).expended == 0 and _own(after, rage.PERSISTENT_COUNTER) == 1
    # The rest step's public label names no Initiative.
    label = D20RulesSystemAdapter().to_writer_view(record).player_facing_summary
    assert label == "Long Rest interrupted"


def test_a_hidden_initiative_saving_it_leaves_nothing_waiting() -> None:
    stopped = _stopped(2, hidden=True)
    assert _episode_of(stopped).regain_waits is None
    after, record = _settle(
        stopped, _step("interrupt", "rest-1.1", 600), _Decider("regain_rage")
    )
    assert "persistent_rage" not in json.loads(record.modifiers_json)
    assert _rages(after).expended == 2 and _own(after, rage.PERSISTENT_COUNTER) == 0


def test_the_players_waiting_choice_comes_before_any_later_result() -> None:
    """While the question waits (a shown Initiative over a running rest),
    the character's own later actions and Initiative are refused before any
    die, in the same Turn and after a reload, until the rest step settles
    it; a creature's attack on the character, and the settlement, still
    run. A hidden roll's stored choice waits on nothing the player sees."""
    athletics = _check("athletics", "strength")
    resting = _resting(2)
    for later in (athletics, _initiative()):
        with pytest.raises(AdjudicationRefusal) as caught:
            _turn(resting, _initiative(), later)
        assert "choice waits on it" in caught.value.detail
    stopped = _stopped(2)
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(stopped, athletics)
    assert "choice waits on it" in caught.value.detail
    wolf = _wolf()
    D20RulesSystemAdapter().require_supported(
        _bite(wolf, stopped), stopped, {("creature", str(wolf.subject_id)): wolf}
    )
    settled, _ = _settle(
        stopped, _step("interrupt", "rest-1.1", 600), _Decider("keep_persistent_rage")
    )
    _resolve(settled, athletics, dice=_Decider(None, 12))
    hidden = _stopped(2, hidden=True, **REGAIN)
    _resolve(hidden, athletics, dice=_Decider(None, 12))


@pytest.mark.parametrize(("hidden", "expended"), [(False, 1), (True, 1), (True, 0)])
def test_no_rage_is_spent_before_the_interruption_is_settled(
    hidden: bool, expended: int
) -> None:
    """Codex: what the interruption earned and a waiting regain count the
    uses spent before it. Entering Rage first (a later Turn, or the same
    Turn as the Initiative) is refused until the rest step settles it; then
    entry is legal again."""
    stopped = _stopped(expended, hidden=hidden, **REGAIN)
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(stopped, _rage(), _coordination(stopped, 1))
    assert "settle it first" in caught.value.detail
    resting = _resting(expended, **REGAIN)
    with pytest.raises(AdjudicationRefusal) as caught:
        _turn(resting, _initiative(hidden=hidden), _rage())
    # #231 AC6: beside a hidden Initiative the player is told the refusal's
    # kind alone; the backend keeps the refusal itself as its chained cause.
    cause = caught.value.__cause__ if hidden else caught.value
    assert isinstance(cause, AdjudicationRefusal)
    assert "settle it first" in cause.detail
    assert caught.value.kind is cause.kind is RefusalKind.INVALID_SELECTION
    if hidden:
        told = str(caught.value).lower()
        for private in ("settle", "rest", "rage", "initiative", "interrupt"):
            assert private not in told, private
    settled, _ = _settle(
        stopped, _step("interrupt", "rest-1.1", 600), _Decider("keep_persistent_rage")
    )
    entered = _applied(settled, _resolve(settled, _rage(), _coordination(settled, 1)))
    assert rage.active(entered) is not None


def _settle(
    character: TurnCharacter, proposal: RollProposal, dice: Any
) -> tuple[TurnCharacter, Any]:
    record = _resolve(character, proposal, dice=dice)
    return _applied(character, record), record


def test_the_new_counters_survive_a_reload_and_validate() -> None:
    from afterworlds.models.dnd5e_state import Dnd5eCharacterState
    from afterworlds.services.dnd5e_state.validation import validate_character

    holder = _with_counter(
        _with_counter(
            _barbarian(level=15, index=selected_index()),
            _counter(rage.PERSISTENT_COUNTER, 1, maximum=1),
        ),
        _counter(rage.RELENTLESS_COUNTER, 2),
    )
    state = Dnd5eCharacterState.model_validate_json(
        holder.stored.state.model_dump_json()
    )
    assert state == holder.stored.state
    assert validate_character(selected_index(), state) == ()


def test_an_override_on_persistent_rage_is_reported_as_one() -> None:
    touched = dataclasses.replace(selected_index(), overridden=frozenset({PERSISTENT}))
    holder = dataclasses.replace(_raging(15), index=touched)
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.active(holder)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert f"an override changed {PERSISTENT}" in caught.value.detail


# Real turn routes ---------------------------------------------------------------


def _end_turn(character: TurnCharacter) -> RollProposal:
    return RollProposal(
        check_label="Turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation="end_turn",
        subject=SubjectRef(kind="character", subject_id=character.subject_id),
    )


def test_the_holders_rage_outlasts_its_turn_ends_with_no_extension() -> None:
    """Through the pass service: the turn's end leaves a holder's Rage
    standing and a Strength check after it keeps Rage's Advantage; a
    Barbarian 11's Rage from an earlier turn lapses at the same edge."""
    holder = _raging(15)
    dice = _Deciding(None, 6, 14)
    result = _turn(
        holder,
        _check("athletics", "strength"),
        _end_turn(holder),
        _check("athletics", "strength"),
        dice=dice,
        instance=9,
    )
    _, edge, after = result.proposals
    assert edge.sheet_effects == ()
    assert f"{rage.RAGE}/strength_advantage" in (
        json.loads(after.modifiers_json)["advantage_sources"]
    )
    lapsing = _raging(11)  # entered in turn 1
    edge = _turn(lapsing, _end_turn(lapsing), instance=9).proposals[0]
    assert [e.operation for e in edge.sheet_effects] == ["end_effect"]


def test_the_holders_own_attack_adds_rage_damage_and_asks_nothing() -> None:
    holder = _raging(15)
    dice = _Dice(15, choice="extend_rage")
    record = _attack(holder, dice, _turn_of(holder))
    assert not [e for e in dice.events if e.startswith("decide:")]
    assert _rage_effects(record) == []
    assert json.loads(record.modifiers_json)["rage"]["damage_bonus"] == 3


@pytest.mark.parametrize("hidden", [False, True])
def test_an_encounter_start_offers_the_regain_to_the_acting_character(
    hidden: bool,
) -> None:
    from tests.pipeline.rpg.test_encounters import _start as _start_encounter

    holder = _barbarian(level=15, index=selected_index(), expended=2)
    wolf = _wolf()
    subjects = {("creature", str(wolf.subject_id)): wolf}
    proposal = _start_encounter([holder, wolf])
    if hidden:
        proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, holder, subjects)
    dice = _Deciding("regain_rage", 12)
    record = adapter.resolve_roll(proposal, holder, None, dice, False, subjects)
    p = json.loads(record.modifiers_json)["persistent_rage"]
    if hidden:  # never asked; absent preference: saved for later
        assert dice.asked == [] and p["result"] == "saved_for_later"
        assert _rages(_applied(holder, record)).expended == 2
        return
    assert p["result"] == "regained"
    assert _rages(_applied(holder, record)).expended == 0
    [asked] = dice.asked
    assert "wolf" not in asked.prompt.lower()


def test_an_encounter_start_over_a_running_rest_waits() -> None:
    """A character's own join is refused before this runtime (prerequisite:
    ``encounters`` does not execute a character joining a fight under way);
    a creature's join rolls no character Initiative."""
    from tests.pipeline.rpg.test_encounters import _join
    from tests.pipeline.rpg.test_encounters import _start as _start_encounter

    wolf = _wolf()
    subjects = {("creature", str(wolf.subject_id)): wolf}
    adapter = D20RulesSystemAdapter()
    resting = _resting(2)
    proposal = _start_encounter([resting, wolf])
    adapter.require_supported(proposal, resting, subjects)
    dice = _Deciding("regain_rage", 12)
    record = adapter.resolve_roll(proposal, resting, None, dice, False, subjects)
    assert dice.asked == []
    p = json.loads(record.modifiers_json)["persistent_rage"]
    assert p["result"] == "after_rest_settlement"
    episode = _episode_of(_applied(resting, record))
    assert episode.stopped_by == "rolling_initiative" and episode.regain_waits
    with pytest.raises(AdjudicationRefusal) as caught:
        adapter.require_supported(_join([resting], [wolf, resting]), resting, subjects)
    assert "a character joining" in caught.value.detail


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
def test_a_turn_with_a_sequence_pauses_for_relentless_after_the_bites_dice(
    visibility: str,
) -> None:
    """Through the pass service with an action-resolution sequence, on the
    wolf's turn: the bite's attack and damage dice are recorded steps, then
    the Turn pauses for the player's answer; nothing is applied yet. Hidden
    (Owner ruling A), the player's view of the question is the same and
    names nothing of the bite."""
    from uuid import uuid4

    from afterworlds.models.dnd5e_state import (
        ActiveTurn,
        Encounter,
        InitiativeEntry,
        ReactionSpent,
        SubjectReference,
        TurnBoundEnd,
    )
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.rpg import mastery
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.pipeline.rpg.steps import decision_view
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )

    barbarian, wolf = _raging(11, current=3), _wolf()
    wolf_ref = SubjectReference(kind="creature", subject_id=wolf.subject_id)
    # A Barbarian 11 records its subclass (#231 AC2), whose Retaliation can
    # answer the bite with a Reaction: in an encounter where that Reaction is
    # already spent this round, nothing but Relentless Rage is asked.
    me = mastery.reference(barbarian)
    order = tuple(
        InitiativeEntry(subject=s, total=t) for s, t in ((wolf_ref, 20), (me, 10))
    )
    spent = ReactionSpent(subject=me, ends=TurnBoundEnd(boundary="start", of=me))
    document = TurnCoordination(
        active=ActiveTurn(subject=wolf_ref, instance=5),
        next_instance=6,
        encounter=Encounter(
            encounter_id=uuid4(), order=order, reactions_spent=(spent,)
        ),
    )
    bite = _bite(wolf, barbarian).model_dump(mode="json", exclude_none=True)
    bite["visibility"] = visibility
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: (
            wolf if ref.subject_id == wolf.subject_id else None
        ),
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, document),
        bounded_loader=lambda _story, _ref: [],
        # Relentless Rage's save is checked against the story's auras.
        aura_loader=lambda _story: [],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        barbarian,
        _Backend(attack=19, damage=4),
        provider=_FakeProvider([bite]),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    start = result.sequence
    assert start is not None and result.proposals == ()
    snapshot, operation, _ = start.pause.decision
    assert operation == 0
    assert [o.option_id for o in snapshot.options] == ["relentless_rage", "drop_to_0"]
    assert len([s for s in start.steps if s.roll is not None]) == 2
    view = decision_view(snapshot)
    shown = " ".join([view.prompt, *(o.player_visible_label for o in view.options)])
    _private(shown)
    assert "DC 10 Constitution saving throw" in shown and "become 22" in shown
    whole = view.model_dump_json().lower()
    assert "wolf" not in whole and "bite" not in whole and "pierc" not in whole


class _Twelves:
    """Backend dice: every die a 12."""

    def roll(self, expression: str) -> Any:
        from afterworlds.models.rpg import DiceResult

        count = int(expression.split("d")[0] or 1)
        return DiceResult(expression=expression, raw_rolls=(12,) * count, chosen=12)


def _sequenced(character: TurnCharacter, *proposals: RollProposal) -> Any:
    """The acting character's Turn through the pass service with an
    action-resolution sequence, as production wires it."""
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

    return RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: None,
        coordination_loader=lambda _story: StoredCoordination(
            _STORY_ID, 1, TurnCoordination()
        ),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],  # as production wires it
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        character,
        _Twelves(),
        provider=_FakeProvider(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )


@pytest.mark.parametrize("hidden", [False, True])
def test_the_initiative_regain_pauses_the_sequenced_turn(hidden: bool) -> None:
    """Shown, the Turn pauses for the question; hidden, it never pauses (the
    preference decides) and completes, whatever is stored."""
    for state in ({}, REGAIN):
        holder = _holder(**state)
        result = _sequenced(holder, _initiative(hidden=hidden))
        if hidden:
            assert result.sequence is None
            [record] = result.proposals
            p = json.loads(record.modifiers_json)["persistent_rage"]
            assert p["chosen_by"] == "standing_preference"
            continue
        start = result.sequence
        assert start is not None
        _paused_for_the_regain(start)


def _paused_for_the_regain(start: Any) -> None:
    snapshot, operation, _ = start.pause.decision
    assert operation == 0
    assert [o.option_id for o in snapshot.options] == [
        "regain_rage",
        "keep_persistent_rage",
    ]
    assert len([s for s in start.steps if s.roll is not None]) == 1


def test_the_settlement_regain_pauses_the_sequenced_rest_step() -> None:
    """The deferred regain is a real question on the production rail: the
    rest step (no dice) pauses for it rather than recording ``not_asked``."""
    from afterworlds.pipeline.rpg.steps import decision_view

    stopped = _stopped(2)
    start = _sequenced(
        stopped, _step("interrupt", "rest-1.1", 70 * 60, **DECLINE)
    ).sequence
    assert start is not None
    snapshot, operation, _ = start.pause.decision
    assert operation == 0
    assert [o.option_id for o in snapshot.options] == [
        "regain_rage",
        "keep_persistent_rage",
    ]
    assert "1 use(s) of Rage are still expended" in decision_view(snapshot).prompt


def test_a_hidden_rolls_waiting_regain_settles_on_the_rail_without_a_pause() -> None:
    stopped = _stopped(2, hidden=True, **REGAIN)
    result = _sequenced(stopped, _step("interrupt", "rest-1.1", 70 * 60, **DECLINE))
    assert result.sequence is None
    [record] = result.proposals
    assert json.loads(record.modifiers_json)["persistent_rage"]["result"] == "regained"


def test_the_turn_preview_of_a_waiting_settlement_asks_nothing() -> None:
    """The preview has no decision source: it shows the credit and the
    settled episode, never the regain (the player's later answer)."""
    stopped = _stopped(2)
    effects = D20RulesSystemAdapter().preview_effects(
        _step("interrupt", "rest-1.1", 70 * 60, **DECLINE), stopped, {}, None
    )
    after = with_effects(stopped, list(effects))
    assert _rages(after).expended == 1 and _own(after, rage.PERSISTENT_COUNTER) == 0


def test_a_relentless_question_before_a_later_creature_move_refuses_before_dice() -> (
    None
):
    """The Turn can pause only after a creature's last move. Relentless asks
    whatever the dice handling, so the order is checked before any die even
    when the backend rolls everything."""
    from afterworlds.pipeline.rpg import service
    from afterworlds.pipeline.rpg.service import PreparedTurn

    wolf = _wolf()
    subjects = {("creature", str(wolf.subject_id)): wolf}

    def check(barbarian: TurnCharacter) -> None:
        bite = _bite(wolf, barbarian)
        prepared = PreparedTurn(
            proposals=[bite, bite],
            sheet=barbarian,
            subjects=subjects,
            coordination=None,
            discovery=None,
            openers={},
            moves={1: None},  # type: ignore[dict-item]
        )
        service._moves_alone(prepared, D20RulesSystemAdapter(), False, ())

    with pytest.raises(AdjudicationRefusal) as caught:
        check(_raging(11, current=3))
    assert "Relentless Rage choice before a creature's move" in caught.value.detail
    check(_barbarian(level=11, index=selected_index()))  # calm: nothing to ask
    check(_raging(5))  # no Relentless Rage


def test_a_shown_reroll_before_a_later_creature_move_refuses_before_dice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CRD Issue 15d: a reroll holder's shown die asks once it is rolled,
    whoever rolls it, so like a player-rolled die it is refused before a
    later creature move."""
    from afterworlds.pipeline.rpg import rerolls, service
    from afterworlds.pipeline.rpg.service import PreparedTurn

    wolf = _wolf()
    barbarian = _barbarian(level=11, index=selected_index())
    actor = ("character", str(barbarian.subject_id))
    bite = _bite(wolf, barbarian)
    prepared = PreparedTurn(
        proposals=[bite, bite],
        sheet=barbarian,
        subjects={("creature", str(wolf.subject_id)): wolf},
        coordination=None,
        discovery=None,
        openers={},
        moves={1: None},  # type: ignore[dict-item]
    )

    class Saving(D20RulesSystemAdapter):
        def savers(self, *_: Any) -> Any:
            return {actor}

    service._moves_alone(prepared, Saving(), False, ())  # no holder: nothing asks
    monkeypatch.setattr(rerolls, "holders", lambda *_: {actor: object()})
    with pytest.raises(AdjudicationRefusal) as caught:
        service._moves_alone(prepared, Saving(), False, ())
    assert "whether to reroll one" in caught.value.detail
