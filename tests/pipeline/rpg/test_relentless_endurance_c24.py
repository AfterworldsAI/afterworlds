"""CRD Issue 15d (#231 M1), C24: Orc Relentless Endurance executes.

``character-origins.md``:323: *"When you are reduced to 0 Hit Points but not
killed outright, you can drop to 1 Hit Point instead. Once you use this
trait, you can't do so again until you finish a Long Rest."*

Authority: the recorded, selected C24 (``c24`` asserts the two recorded
facts these tests assume). The historical C23 behaviour is checked on the
selected release with the trait's component as superseded C23 recorded it
(``c23``, from the pinned C23 file): untyped, every earlier refusal stands.
"""

from __future__ import annotations

import dataclasses
import json
from functools import cache
from typing import Any
from uuid import UUID

import pytest

from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    DamageType,
    RestKind,
    UsesUntilRestFact,
    ZeroHitPointAlternativeFact,
)
from afterworlds.models.dnd5e_state import GrantSource, HitPoints, UsageCounter
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import damage, orc, rage
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.models import (
    ActionSequenceIntegrityError,
    PlayerInputRequired,
)
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from tests.pipeline.rpg.test_c22_grant_runtime import _bear_turn, _sheet
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_falls_c24 import adding, as_c23, dropping, recorded
from tests.pipeline.rpg.test_rage import _applied, _with_state, selected_index
from tests.pipeline.rpg.test_rage_combat import _Backend
from tests.pipeline.rpg.test_relentless_persistent_rage import _raging, _wolf
from tests.pipeline.rpg.test_rest import (
    DECLINE,
    _exertion,
    _long_finish,
    _run,
    _short_finish,
    _start,
    _step,
)
from tests.rpg_characters import srd_character

PART = ("character_origins.orc", "relentless_endurance")


# -- Recorded C24 facts, and the historical C23 component -----------------------

ALTERNATIVE, USES = "zero_hit_point_alternative", "uses_until_rest"


@cache
def c24() -> AuthorityIndex:
    """The selected release, recording the trait as these tests assume
    (nothing injected)."""
    assert recorded(PART, ALTERNATIVE).fact == ZeroHitPointAlternativeFact(hit_points=1)
    assert recorded(PART, USES).fact == UsesUntilRestFact(
        uses=1, regained_on_finishing=(RestKind.LONG_REST,)
    )
    return selected_index()


@cache
def c23() -> AuthorityIndex:
    """The selected release with the trait as superseded C23 recorded it."""
    index = as_c23(PART)
    component = index.component(*PART)
    assert component is not None
    assert not {ALTERNATIVE, USES} & {ef.fact.FAMILY.value for ef in component.facts}
    return index


# -- Subjects and dice ---------------------------------------------------------


def _orc(
    current: int = 4,
    *,
    temporary: int = 0,
    expended: int | None = None,
    index: AuthorityIndex | None = None,
    **update: Any,
) -> TurnCharacter:
    """An Orc Wizard 3 at *current* Hit Points under the C24 index; with
    *expended*, its use's counter is recorded."""
    base = _sheet("classes.wizard", 3, species="orc").stored.state
    hp = base.hit_points
    assert hp is not None
    counters = tuple(base.usage_counters or ())
    if expended is not None:
        counters += (_counter(expended),)
    state = base.model_copy(
        update={
            "hit_points": hp.model_copy(
                update={"current": current, "temporary": temporary}
            ),
            "usage_counters": counters,
            **update,
        }
    )
    return srd_character(state, index=index or c24())


def _counter(expended: int, maximum: int = 1) -> UsageCounter:
    return UsageCounter(
        counter_id=orc.RELENTLESS_ENDURANCE,
        source=GrantSource(record_key=PART[0], component_key=PART[1]),
        maximum=maximum,
        expended=expended,
    )


def _used(character: TurnCharacter) -> int:
    found = [
        c
        for c in character.stored.state.usage_counters or ()
        if c.counter_id == orc.RELENTLESS_ENDURANCE
    ]
    return found[0].expended if found else 0


def _hp(character: TurnCharacter) -> int:
    hp = character.stored.state.hit_points
    assert hp is not None
    return hp.current


def _unconscious(character: TurnCharacter) -> bool:
    return any(
        c.condition is ConditionKind.UNCONSCIOUS
        for c in character.stored.state.conditions or ()
    )


class _Answers:
    """A decision source answering each question in turn; each d20 face."""

    def __init__(self, *answers: str | None, d20s: tuple[int, ...] = ()) -> None:
        self.answers, self.d20s = list(answers), list(d20s)
        self.asked: list[Any] = []

    def roll_described(self, expression: str, request: Any) -> DiceResult:
        face = self.d20s.pop(0)
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    def roll(self, expression: str) -> DiceResult:  # pragma: no cover - unused
        raise AssertionError("described rolls only")

    def decide(self, request: Any) -> str | None:
        self.asked.append(request)
        return self.answers.pop(0)


class _HiddenAnswers(_Answers):
    """The same, resolving a hidden operation (``SequenceDice``'s flag)."""

    operation_hidden = True


def _drop(
    character: TurnCharacter, dice: Any, amount: int | None = None, **kw: Any
) -> damage.DamageTaken:
    """Fire damage one past its Hit Points (or *amount*), on a route that
    offers the drop's choices; not a creature's damage roll (so no Reaction
    such as Retaliation answers it)."""
    damage.preflight(character, DamageType.FIRE, relentless=True, creature=False)
    taken = damage.take_damage(
        character,
        _hp(character) + 1 if amount is None else amount,
        DamageType.FIRE,
        critical=False,
        relentless=True,
        **kw,
    )
    return damage.with_relentless_rage(character, taken, dice)


# -- The choice ----------------------------------------------------------------


def test_used_it_drops_to_1_hit_point_instead_and_spends_the_use() -> None:
    hero = _orc(4)
    dice = _Answers(orc.USE)
    taken = _drop(hero, dice)
    [question] = dice.asked
    assert [o.option_id for o in question.options] == [orc.USE, orc.DROP]
    assert question.source_refs == (orc.RELENTLESS_ENDURANCE,)
    assert "Relentless Endurance" in question.prompt
    assert taken.outcome == "relentless_endurance"
    record = taken.provenance()["relentless_endurance"]
    assert record["result"] == "used" and record["hit_points"] == 1  # type: ignore[index]
    assert record["uses_after"] == 1  # type: ignore[index]
    after = with_effects(hero, list(taken.effects))
    assert _hp(after) == 1 and not _unconscious(after)
    assert after.stored.state.death_state == hero.stored.state.death_state
    assert _used(after) == 1


@pytest.mark.parametrize(
    ("answer", "result"), [(orc.DROP, "declined"), (None, "not_asked")]
)
def test_declined_or_unasked_the_drop_stands_and_nothing_is_spent(
    answer: str | None, result: str
) -> None:
    dice: Any = _Answers(answer) if answer else object()
    taken = _drop(_orc(4), dice)
    assert taken.outcome == "unconscious_and_dying"
    assert taken.endurance is not None and taken.endurance["result"] == result
    after = with_effects(_orc(4), list(taken.effects))
    assert _hp(after) == 0 and _unconscious(after) and _used(after) == 0


def test_an_answer_that_is_no_option_refuses() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _drop(_orc(4), _Answers("both"))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_spent_it_is_never_asked_and_the_drop_is_an_ordinary_one() -> None:
    """The legal spent case: no question, no refusal on any route, even one
    that could not ask (a character's own weapon attack's preflight)."""
    hero = _orc(4, expended=1)
    dice = _Answers()
    taken = _drop(hero, dice)
    assert dice.asked == [] and taken.outcome == "unconscious_and_dying"
    assert taken.endurance is not None and taken.endurance["result"] == "spent"
    damage.preflight(hero, DamageType.FIRE)  # not offered: nothing to hold
    damage.take_damage(hero, 10, DamageType.FIRE, critical=False)


def test_killed_outright_or_already_at_0_is_never_offered() -> None:
    """Massive damage (the remainder at least the maximum), an attack whose
    clause kills at 0, and damage while at 0 are no "reduced to 0 Hit Points
    but not killed outright"."""
    hero = _orc(4)
    hp = hero.stored.state.hit_points
    assert hp is not None
    dice = _Answers()
    massive = _drop(hero, dice, amount=4 + hp.maximum)
    assert massive.outcome == "died_massive_damage" and massive.endurance is None
    bitten = _drop(hero, dice, dies_at_zero=True)
    assert bitten.outcome == "died_by_attack" and bitten.endurance is None
    down = _orc(0)
    at_zero = _drop(down, dice, amount=3)
    assert at_zero.outcome == "death_save_failure" and at_zero.endurance is None
    assert dice.asked == []


def test_temporary_hit_points_absorb_first() -> None:
    """4 Hit Points and 3 temporary: 6 leaves 1 (no question), 7 drops it
    and, used, keeps the temporary loss and sets 1 Hit Point."""
    hero = _orc(4, temporary=3)
    dice = _Answers(orc.USE)
    assert _drop(hero, dice, amount=6).outcome == "damaged"
    assert dice.asked == []
    taken = _drop(hero, dice, amount=7)
    after = with_effects(hero, list(taken.effects))
    assert _hp(after) == 1
    assert after.stored.state.hit_points.temporary == 0  # type: ignore[union-attr]


def test_a_hidden_drop_never_asks_absent_a_preference_it_is_saved() -> None:
    """The standing hidden-roll guidance (#231 plan, as Persistent Rage's):
    absent, as on every sheet today, the drop stands with the use saved."""
    hero = _orc(4)
    dice = _HiddenAnswers()
    taken = _drop(hero, dice)
    assert dice.asked == [] and taken.outcome == "unconscious_and_dying"
    assert taken.endurance is not None
    assert taken.endurance["result"] == "saved_for_later"
    assert taken.endurance["chosen_by"] == "standing_preference"
    assert _used(with_effects(hero, list(taken.effects))) == 0


def test_a_hidden_drop_with_the_preference_set_uses_it_without_asking() -> None:
    """The preference as setup stores it (``relentless_endurance_hidden_drop``)."""
    hero = _orc(4)
    hero = dataclasses.replace(
        hero,
        stored=dataclasses.replace(
            hero.stored,
            state=hero.stored.state.model_copy(update={orc.HIDDEN_PREFERENCE: "use"}),
        ),
    )
    dice = _HiddenAnswers()
    taken = _drop(hero, dice)
    assert dice.asked == [] and taken.outcome == "relentless_endurance"
    assert taken.endurance is not None and taken.endurance["result"] == "used"
    assert _hp(with_effects(hero, list(taken.effects))) == 1


# -- Stacked with Relentless Rage ------------------------------------------------


def _raging_orc(level: int = 11, current: int = 3) -> TurnCharacter:
    """A raging Barbarian *level* (80 maximum) who is an Orc, under C24."""
    from afterworlds.models.dnd5e_state import OriginSelection

    barbarian = _raging(level, current=current)
    orc_ = _with_state(barbarian, species=OriginSelection(record_key=PART[0]))
    return dataclasses.replace(orc_, index=c24())  # the same subject: its Rage


def test_relentless_rage_succeeding_leaves_no_endurance_question() -> None:
    hero = _raging_orc()
    dice = _Answers("relentless_rage", d20s=(18,))
    taken = _drop(hero, dice)
    assert taken.outcome == "relentless_rage" and taken.endurance is None
    assert [q.options[0].option_id for q in dice.asked] == ["relentless_rage"]


@pytest.mark.parametrize(
    ("rage_answer", "d20s"), [("relentless_rage", (1,)), ("drop_to_0", ())]
)
def test_after_rage_fails_or_is_declined_endurance_is_offered(
    rage_answer: str, d20s: tuple[int, ...]
) -> None:
    """Every outcome of either order stays reachable: on Rage's failure or
    decline the Orc may still drop to 1, and the Rage the drop's Unconscious
    would have ended stands."""
    hero = _raging_orc()
    dice = _Answers(rage_answer, orc.USE, d20s=d20s)
    taken = _drop(hero, dice)
    assert [q.options[0].option_id for q in dice.asked] == [
        "relentless_rage",
        orc.USE,
    ]
    assert taken.outcome == "relentless_endurance"
    assert taken.relentless is not None and taken.endurance is not None
    after = with_effects(hero, list(taken.effects))
    assert _hp(after) == 1 and not _unconscious(after)
    assert rage.active(after) is not None
    assert _used(after) == 1
    rage_uses = [
        c.expended
        for c in after.stored.state.usage_counters or ()
        if c.counter_id == rage.RELENTLESS_COUNTER
    ]
    assert rage_uses == ([1] if rage_answer == "relentless_rage" else [])


def test_a_raging_orc_without_relentless_rage_keeps_its_rage_on_endurance() -> None:
    hero = _raging_orc(level=5, current=3)
    dice = _Answers(orc.USE)
    after = with_effects(hero, list(_drop(hero, dice).effects))
    assert len(dice.asked) == 1 and _hp(after) == 1 and rage.active(after) is not None


def test_hidden_rage_asks_then_endurance_follows_the_preference() -> None:
    """Where the two policies meet: Relentless Rage asks under Owner ruling
    A; Relentless Endurance, hidden, follows the absent preference (saved)."""
    hero = _raging_orc()
    dice = _HiddenAnswers("drop_to_0")
    taken = _drop(hero, dice)
    assert len(dice.asked) == 1 and taken.outcome == "unconscious_and_dying"
    assert taken.endurance is not None
    assert taken.endurance["result"] == "saved_for_later"


# -- Preflight and the seam ------------------------------------------------------


def test_offered_nothing_turns_on_the_hit_points() -> None:
    """Typed, a route that asks needs no bound on the damage; one that can't
    ask keeps the bound (spent: nothing is held, test above)."""
    hero = _orc(4)
    damage.preflight(hero, DamageType.FIRE, relentless=True)
    damage.preflight(hero, DamageType.FIRE, most=3)  # can never reach 0
    with pytest.raises(AdjudicationRefusal, match="relentless_endurance"):
        damage.preflight(hero, DamageType.FIRE, most=4)
    with pytest.raises(AdjudicationRefusal, match="relentless_endurance"):
        damage.take_damage(hero, 5, DamageType.FIRE, critical=False)
    damage.take_damage(hero, 5, DamageType.FIRE, critical=False, relentless=True)


def test_shapes_overrides_and_stored_counters_refuse_before_any_die() -> None:
    twice = adding({PART: (recorded(PART, ALTERNATIVE).fact,)}, c24())
    with pytest.raises(AdjudicationRefusal, match="shape") as caught:
        damage.preflight(_orc(4, index=twice), DamageType.FIRE, relentless=True)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert PART[1] in caught.value.detail
    for family in (ALTERNATIVE, USES):  # either recorded fact alone
        half = dropping(c24(), PART, recorded(PART, family).fact_key)
        with pytest.raises(AdjudicationRefusal, match="shape") as caught:
            damage.preflight(_orc(4, index=half), DamageType.FIRE, relentless=True)
        assert PART[1] in caught.value.detail
    touched = dataclasses.replace(c24(), overridden=frozenset({PART[0]}))
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(_orc(4, index=touched), DamageType.FIRE, relentless=True)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    foreign = _orc(4, expended=0)
    foreign = dataclasses.replace(
        foreign,
        stored=dataclasses.replace(
            foreign.stored,
            state=foreign.stored.state.model_copy(
                update={"usage_counters": (_counter(0, maximum=3),)}
            ),
        ),
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(foreign, DamageType.FIRE, relentless=True)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(_orc(4, usage_counters=None), DamageType.FIRE, relentless=True)
    assert caught.value.kind is RefusalKind.MISSING_STATE


def test_bypassing_the_offer_is_caught_at_the_seam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: with the trait's preflight bypassed, a route that
    does not offer it still cannot record a silent drop."""
    monkeypatch.setattr(orc, "before_damage", lambda *_a, **_k: None)
    hero = _orc(4)
    damage.preflight(hero, DamageType.FIRE, most=10)
    with pytest.raises(AdjudicationRefusal, match="relentless_endurance"):
        damage.take_damage(hero, 10, DamageType.FIRE, critical=False)


# -- Rests -----------------------------------------------------------------------


def test_a_finished_long_rest_restores_it_a_short_rest_does_not() -> None:
    spent = _orc(5, expended=1)
    # The Wizard's Arcane Recovery is the player's: declined.
    short = _short_finish().model_copy(update={"rest_options": "decline"})
    after, _ = _run(_start(spent, "short"), short)
    assert _used(after) == 1
    after, record = _run(_start(spent, "long"), _long_finish())
    assert _used(after) == 0
    assert "species:character_origins.orc" in json.dumps(
        json.loads(record.modifiers_json)
    )


def test_a_credited_interruption_is_a_short_rest_and_keeps_it_spent() -> None:
    resting = _start(_orc(5, expended=1), "long")
    resting, record = _run(
        resting,
        _step(
            "interrupt",
            "rest-1.1",
            70 * 60,
            rest_options="decline",
            **_exertion(),
            **DECLINE,
        ),
    )
    assert json.loads(record.modifiers_json)["credited"] is True
    assert _used(resting) == 1


def test_untyped_an_expended_use_is_refused_by_the_rest() -> None:
    untyped = _orc(5, expended=1, index=c23())
    with pytest.raises(AdjudicationRefusal, match="relentless_endurance"):
        _run(_start(untyped, "long"), _long_finish())


# -- The creature routes ---------------------------------------------------------


def _bitten(hero: TurnCharacter, dice: Any, hidden: bool = False) -> Any:
    wolf = _wolf()
    proposal = _bite(wolf, hero)
    if hidden:
        proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
    subjects = {("creature", str(wolf.subject_id)): wolf}
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, hero, subjects)
    return adapter.resolve_roll(proposal, hero, None, dice, False, subjects)


class _Bite(_Answers):
    """A hit (d20 19) and each damage die a 4."""

    def roll_described(self, expression: str, request: Any) -> DiceResult:
        face = 19 if "d20" in expression else 4
        count = int(expression.split("d")[0] or 1)
        return DiceResult(
            expression=expression, raw_rolls=(face,) * count, chosen=face * count
        )


def test_a_wolf_bite_on_the_acting_orc_asks_after_its_dice() -> None:
    """The Bite (1d6 + 2: 6) drops the Orc at 3 Hit Points; used, it stands
    at 1 and the record carries the answer."""
    hero = _orc(3)
    dice = _Bite(orc.USE)
    record = _bitten(hero, dice)
    [hit] = json.loads(record.modifiers_json)["damage"]
    assert hit["outcome"] == "relentless_endurance"
    assert hit["relentless_endurance"]["result"] == "used"
    after = _applied(hero, record)
    assert _hp(after) == 1 and _used(after) == 1


def test_the_question_pauses_after_the_dice_and_resumes_and_replays() -> None:
    """Through the sequence rail: the bite's dice are recorded, the Turn
    pauses, the answer resumes on the same dice; a replay reproduces the
    record; an answer to a different question is refused."""
    hero = _orc(3)
    actor = ("character", str(hero.subject_id))
    sequence = UUID("00000000-0000-0000-0000-0000000c24e1")

    def dice(backend: Any, **kw: Any) -> SequenceDice:
        return SequenceDice(
            backend=backend,
            sequence_id=sequence,
            actor=actor,
            player_rolls=False,
            holders={},
            **kw,
        )

    first = dice(_Backend(attack=19, damage=4))
    with first.operation(0, hidden=False), pytest.raises(PlayerInputRequired) as paused:
        _bitten(hero, first)
    assert paused.value.decision is not None
    snapshot, op, index = paused.value.decision
    assert [o.option_id for o in snapshot.options] == [orc.USE, orc.DROP]
    rolled = [s.roll for s in first.new_steps if s.roll is not None]
    assert len(rolled) == 2
    # Nothing was applied: the record is never built before the answer.

    def run(**kw: Any) -> Any:
        source = dice(_Backend(attack=2, damage=1), **kw)  # would miss
        with source.operation(0, hidden=False):
            return _bitten(hero, source)

    accept = AcceptedDecision(snapshot, orc.USE, op, index)
    record = run(rolls={0: rolled}, accept=accept)
    [hit] = json.loads(record.modifiers_json)["damage"]
    assert hit["rolled"] == 6 and hit["relentless_endurance"]["result"] == "used"
    replay = run(rolls={0: rolled}, decisions={op: [accept]})
    assert replay.modifiers_json == record.modifiers_json
    assert replay.sheet_effects == record.sheet_effects
    # Replayed against a state where the use is already spent (a stale
    # answer), nothing is asked, so the answer is never taken or applied.
    spent = _orc(3, expended=1)
    source = dice(_Backend(attack=2, damage=1), rolls={0: rolled}, accept=accept)
    with source.operation(0, hidden=False):
        found = _bitten(spent, source)
    [hit] = json.loads(found.modifiers_json)["damage"]
    assert hit["relentless_endurance"]["result"] == "spent"
    assert source.new_steps == []  # the stale answer was never recorded
    # A different question's answer is refused by the snapshot check.
    other = snapshot.model_copy(update={"prompt": "another question"})
    source = dice(
        _Backend(),
        rolls={0: rolled},
        accept=AcceptedDecision(other, orc.USE, op, index),
    )
    with source.operation(0, hidden=False), pytest.raises(ActionSequenceIntegrityError):
        _bitten(hero, source)


def test_a_hidden_bite_through_the_sequence_never_pauses() -> None:
    hero = _orc(3)
    source = SequenceDice(
        backend=_Backend(attack=19, damage=4),
        sequence_id=UUID("00000000-0000-0000-0000-0000000c24e2"),
        actor=("character", str(hero.subject_id)),
        player_rolls=False,
        holders={},
    )
    with source.operation(0, hidden=True):
        record = _bitten(hero, source, hidden=True)
    [hit] = json.loads(record.modifiers_json)["damage"]
    assert hit["relentless_endurance"]["result"] == "saved_for_later"
    assert record.visibility is RollVisibility.HIDDEN
    assert _hp(_applied(hero, record)) == 0


def test_a_multiattack_uses_it_once_then_the_second_drop_stands() -> None:
    """Bite then Claw in one Turn, each as the Turn leaves the Orc: the first
    drop is answered (1 Hit Point), the second finds it spent, unasked."""
    hero = _orc(3)
    dice = _Bite(orc.USE)
    first = _bitten(hero, dice)
    hero = _applied(hero, first)
    assert _hp(hero) == 1
    second = _bitten(hero, dice)
    [hit] = json.loads(second.modifiers_json)["damage"]
    assert hit["relentless_endurance"]["result"] == "spent"
    assert hit["outcome"] == "unconscious_and_dying" and len(dice.asked) == 1


def test_the_turn_no_longer_refuses_the_second_hit_on_the_acting_orc() -> None:
    """``test_c22_grant_runtime`` keeps the untyped Orc's same-Turn refusal;
    typed, the acting Orc's Multiattack reaches its dice."""
    hp = HitPoints(current=40, maximum=40, temporary=0)
    hero = _orc(40, hit_points=hp)
    assert _bear_turn(hero).roll.call_args_list != []


def test_the_turn_guard_names_only_orcs_judged_on_hit_points() -> None:
    from tests.pipeline.rpg.test_weapon_attacks import _creature

    bear = _creature("animals.brown_bear", hp=34)
    subjects = {("creature", str(bear.subject_id)): bear}
    adapter = D20RulesSystemAdapter()
    for hero, named in (
        (_orc(5), False),  # typed, the acting Orc: offered
        (_orc(5, index=c23()), True),  # untyped (C23)
    ):
        found = adapter.relentless_targets(_bite(bear, hero), hero, subjects)
        assert bool(found) is named


def test_the_question_counts_as_asked_after_dice_only_when_shown() -> None:
    adapter = D20RulesSystemAdapter()
    wolf = _wolf()
    for hero, hidden, asks in (
        (_orc(3), False, True),
        (_orc(3), True, False),  # the preference decides, no question
        (_orc(3, expended=1), False, False),
        (_orc(3, index=c23()), False, False),
    ):
        proposal = _bite(wolf, hero)
        if hidden:
            proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
        assert adapter.may_ask_after_dice(proposal, hero) is asks
