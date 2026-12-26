"""CRD Issue 15d (#231 M1): post-roll Reaction choices in the shared dice
path (:mod:`afterworlds.pipeline.rpg.reaction_choices`, ``SequenceDice``).

A responder answers a check or save once the die shows. Its chooser takes
or declines: the Sojourner for their own familiar (an ordinary pending
decision), the GameMaster otherwise (asked in the same adjudication, then
resolved again with every die served from the run). A take adds to the
total, never to the die, and its spend rides the operation's record.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    CreatureHitArmorClassReactionFact,
    CreatureRollBonusReactionFact,
    EntrySection,
    RangeClass,
    RollContext,
)
from afterworlds.models.enums import RollPurpose
from afterworlds.models.rpg import (
    DiceResult,
    ResolvedAdjudicationRecord,
    RollVisibility,
    SheetEffect,
)
from afterworlds.pipeline.rpg import reaction_choices
from afterworlds.pipeline.rpg.dice import RollRequest
from afterworlds.pipeline.rpg.models import (
    ActionSequenceIntegrityError,
    GameMasterDecisionRequired,
    PlayerInputRequired,
    PreflightGapError,
)
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice

ACTOR = str(uuid4())
SPHINX = str(uuid4())
SEQUENCE = uuid4()
SPHINX_OF_WONDER = "monsters.sphinxes.sphinx_of_wonder"
KNIGHT = "monsters.knight.knight"
BURST = reaction_choices.Response(
    SPHINX_OF_WONDER, "Burst of Ingenuity", 2, within_ft=30
)


# ---------------------------------------------------------------------------
# Controlled edits of the holder's own selected (C27) bound index: each
# negative changes exactly one thing about the recorded typed fact.
# ---------------------------------------------------------------------------

_REACTION_FACTS = (CreatureRollBonusReactionFact, CreatureHitArmorClassReactionFact)


def edited(
    holder: Any,
    *,
    fact: dict[str, Any] | None = None,
    held: dict[str, Any] | None = None,
    move_to: str | None = None,
    drop: bool = False,
    duplicate: bool = False,
    overridden: bool = False,
) -> Any:
    """*holder* with its template's recorded Reaction fact changed in its own
    bound index: *fact* fields replaced, *held* (its ``EffectiveFact``
    provenance) replaced, moved to component *move_to*, dropped (a release
    without the family), duplicated, or the template marked *overridden*."""
    index = holder.index
    key = holder.stored.state.template_record_key
    record = index.record(key)
    [(home, original)] = [
        (c.semantic_key, f)
        for c in record.components
        for f in c.facts
        if isinstance(f.fact, _REACTION_FACTS)
    ]
    changed = dataclasses.replace(
        original,
        fact=dataclasses.replace(original.fact, **(fact or {})),
        **(held or {}),
    )
    target = move_to or home
    components = []
    for c in record.components:
        facts = tuple(f for f in c.facts if f is not original)
        if c.semantic_key == target and not drop:
            facts = (*facts, changed, *((changed,) if duplicate else ()))
        components.append(dataclasses.replace(c, facts=facts))
    replaced = dataclasses.replace(
        index,
        records={
            **index.records,
            key: dataclasses.replace(record, components=tuple(components)),
        },
        overridden=index.overridden | ({key} if overridden else set()),
    )
    return dataclasses.replace(holder, index=replaced)


SPEND = SheetEffect(
    target="usage_counter",
    operation="set",
    value_json="{}",
    subject_kind="creature",
    subject_id=UUID(SPHINX),
)


class _Backend:
    def __init__(self, face: int) -> None:
        self.face, self.calls = face, 0

    def roll(self, expression: str) -> DiceResult:
        self.calls += 1
        return DiceResult(
            expression=expression, raw_rolls=(self.face,), chosen=self.face
        )


def _responder(chooser: tuple[str, str] | None) -> reaction_choices.Responder:
    return reaction_choices.Responder(
        holder=("creature", SPHINX),
        name="Quill",
        response=BURST,
        rollers=frozenset({("character", ACTOR)}),
        chooser=chooser,
        left=2,
        spend=(SPEND,),
    )


def _dice(
    face: int = 12, chooser: tuple[str, str] | None = ("character", ACTOR), **kw: object
) -> SequenceDice:
    dice = SequenceDice(
        backend=_Backend(face),
        sequence_id=SEQUENCE,
        actor=("character", ACTOR),
        player_rolls=False,
        **kw,  # type: ignore[arg-type]
    )
    dice.holders = {}
    dice.responders = (_responder(chooser),)
    return dice


CHECK = RollRequest(
    purpose=RollPurpose.SKILL_CHECK,
    roller=("character", ACTOR),
    label="Athletics Check",
    modifiers=(("Strength", 3, None),),
    dc=17,
)


def _roll(
    dice: SequenceDice, hidden: bool = False, request: RollRequest = CHECK
) -> DiceResult:
    with dice.operation(0, hidden):
        return dice.roll_described("1d20", request)


def _record() -> ResolvedAdjudicationRecord:
    return ResolvedAdjudicationRecord(
        check_label="Athletics Check",
        visibility=RollVisibility.SHOWN,
        expression="1d20",
        raw_rolls=(12,),
        modifiers_json="{}",
        total=15,
        outcome="failure",
        sheet_effects=(),
        source="ai",
        gm_cheating_at_roll=False,
    )


def test_the_sojourner_is_asked_with_faces_and_label_only() -> None:
    dice = _dice()
    with pytest.raises(PlayerInputRequired) as paused:
        _roll(dice)
    assert not isinstance(paused.value, GameMasterDecisionRequired)
    snapshot, op, index = paused.value.decision
    assert snapshot.chooser == "sojourner" and (op, index) == (0, 0)
    assert "12" in snapshot.prompt and "Athletics Check" in snapshot.prompt
    # No DC, total or modifier reaches the Sojourner's question.
    for hidden in ("17", "15", "DC", "total"):
        assert hidden not in snapshot.prompt, snapshot.prompt
    assert [o.option_id for o in snapshot.options] == [
        f"take:{SPHINX}",
        reaction_choices.DECLINE,
    ]


@pytest.mark.parametrize(
    ("option", "bonus"), [pytest.param(f"take:{SPHINX}", 2, id="take"), ("decline", 0)]
)
def test_a_take_adds_to_the_total_and_a_decline_spends_nothing(
    option: str, bonus: int
) -> None:
    asked = _dice()
    with pytest.raises(PlayerInputRequired) as paused:
        _roll(asked)
    snapshot, op, index = paused.value.decision
    # The answer arrives on resume: the die is served from the ledger.
    resumed = _dice(
        rolls={0: [asked.new_steps[0].roll]},  # type: ignore[list-item]
        accept=AcceptedDecision(snapshot, option, op, index),
    )
    result = _roll(resumed)
    assert resumed.backend.calls == 0  # type: ignore[attr-defined] - no double roll
    assert (result.chosen, result.bonus) == (12, bonus)
    assert "bonus" not in result.model_dump()  # never persisted with the die
    record = resumed.claim_reactions(_record(), 0)
    if bonus:
        assert record.sheet_effects == (SPEND,)
        assert [str(r.subject_id) for r in record.reactions_taken] == [SPHINX]
        [taken] = json.loads(record.modifiers_json)["reactions"]
        assert taken["added"] == 2 and taken["chooser"] == "player"
    else:  # the decline is recorded; nothing is spent or added
        assert record.sheet_effects == () and record.reactions_taken == ()
        assert "reactions" not in json.loads(record.modifiers_json)
    resumed.unclaimed()


def test_an_unclaimed_take_fails_the_run() -> None:
    asked = _dice()
    with pytest.raises(PlayerInputRequired) as paused:
        _roll(asked)
    snapshot, op, index = paused.value.decision
    resumed = _dice(
        rolls={0: [asked.new_steps[0].roll]},  # type: ignore[list-item]
        accept=AcceptedDecision(snapshot, f"take:{SPHINX}", op, index),
    )
    _roll(resumed)
    resumed._operation = 1  # noqa: SLF001 - the operation closed unclaimed
    with pytest.raises(ActionSequenceIntegrityError):
        resumed.unclaimed()


def test_a_hidden_roll_never_asks_the_sojourner() -> None:
    dice = _dice()
    result = _roll(dice, hidden=True)
    assert result.bonus == 0 and not dice.taken
    assert all(s.decision is None for s in dice.new_steps)


def test_an_attack_roll_is_not_answered() -> None:
    dice = _dice()
    attack = RollRequest(
        purpose=RollPurpose.ATTACK, roller=("character", ACTOR), label="Club"
    )
    assert _roll(dice, request=attack).bonus == 0


def test_another_rollers_die_is_not_answered() -> None:
    dice = _dice()
    other = RollRequest(
        purpose=RollPurpose.SAVING_THROW, roller=("creature", str(uuid4())), label="x"
    )
    assert _roll(dice, request=other).bonus == 0


@pytest.mark.parametrize(("answer", "bonus"), [("take", 2), ("decline", 0)])
def test_the_gamemaster_is_asked_then_the_run_resolves_again(
    answer: str, bonus: int
) -> None:
    dice = _dice(face=14, chooser=None, gamemaster=True)
    with pytest.raises(GameMasterDecisionRequired) as needed:
        _roll(dice)
    snapshot, op, index = needed.value.decision
    assert snapshot.chooser == "gamemaster"
    # The GameMaster sees what decides it; the Sojourner never does.
    assert needed.value.question is not None
    roll = needed.value.question["roll"]
    assert roll["total"] == 17 and roll["against"] == 17
    assert roll["total_if_taken"] == 19
    option = f"take:{SPHINX}" if answer == "take" else reaction_choices.DECLINE
    again = dice.restarted(AcceptedDecision(snapshot, option, op, index))
    again.responders = dice.responders
    again.holders = {}
    result = _roll(again)
    assert dice.backend.calls == 1  # type: ignore[attr-defined] - drawn once
    assert (result.chosen, result.bonus) == (14, bonus)
    kinds = ["roll" if s.roll else "decision" for s in again.new_steps]
    assert kinds == ["roll", "decision"]  # both persisted, in order
    assert again.accept is None


def test_a_gamemaster_question_where_none_can_be_asked_fails_closed() -> None:
    dice = _dice(chooser=None)  # advancement: no provider (15b-20)
    with pytest.raises(PreflightGapError):
        _roll(dice)


def test_one_reaction_per_holder_across_the_run() -> None:
    asked = _dice()
    with pytest.raises(PlayerInputRequired) as paused:
        _roll(asked)
    snapshot, op, index = paused.value.decision
    resumed = _dice(
        rolls={0: [asked.new_steps[0].roll]},  # type: ignore[list-item]
        accept=AcceptedDecision(snapshot, f"take:{SPHINX}", op, index),
    )
    with resumed.operation(0, False):
        first = resumed.roll_described("1d20", CHECK)
        second = resumed.roll_described("1d20", CHECK)  # no second question
    assert (first.bonus, second.bonus) == (2, 0)


def _pass(sheet: Any, proposals: list[Any], stored: tuple[Any, ...]) -> Any:
    """The adjudication pass with sequences, as production wires it."""
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )
    from tests.pipeline.rpg.test_prose_holds import _low_dice
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    by_id = {str(s.subject_id): s for s in (sheet, *stored)}
    dice = _low_dice()
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=actor_turn(sheet),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
        template_loader=lambda _story, keys: [
            s for s in stored if s.stored.state.template_record_key in keys
        ],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        dice,
        provider=_FakeProvider(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    return result, dice


def _familiar_climb(
    hidden: bool = False, release: bool = True
) -> tuple[Any, Any, list[Any]]:
    """The Fighter's climb beside their own present familiar Sphinx of
    Wonder, named in range. *release*: its bound release types Burst (the
    selected C27); ``False`` drops the family (as recorded C26)."""
    from afterworlds.models.dnd5e_state import CreaturePresence
    from tests.pipeline.rpg.test_burst_of_ingenuity import CLIMB, _familiar
    from tests.pipeline.rpg.test_prose_holds import _stating
    from tests.pipeline.rpg.test_shared_damage import _fighter

    fighter = _fighter()
    familiar = _familiar(fighter, CreaturePresence.PRESENT)
    if not release:
        familiar = edited(familiar, drop=True)
    climb = _stating(CLIMB, familiar)
    if hidden:
        climb = climb.model_copy(update={"visibility": RollVisibility.HIDDEN})
    return fighter, familiar, [climb]


def test_the_sojourners_familiar_pauses_the_turn_for_their_choice() -> None:
    fighter, familiar, proposals = _familiar_climb()
    result, dice = _pass(fighter, proposals, (familiar,))
    assert dice.roll.call_count == 1  # the d20, before the question
    start = result.sequence
    assert start is not None and not result.proposals  # nothing applied yet
    snapshot = start.pause.decision[0]
    assert snapshot.chooser == "sojourner"
    assert f"take:{familiar.subject_id}" in [o.option_id for o in snapshot.options]
    assert "add 2 to the roll" in snapshot.prompt  # the bound amount
    assert "DC" not in snapshot.prompt and "total" not in snapshot.prompt


def test_a_hidden_check_beside_the_familiar_keeps_the_use_unasked() -> None:
    fighter, familiar, proposals = _familiar_climb(hidden=True)
    result, dice = _pass(fighter, proposals, (familiar,))
    assert result.sequence is None and dice.roll.call_count == 1
    [record] = result.proposals
    assert not record.reactions_taken and "reactions" not in record.modifiers_json


def test_without_the_family_the_familiar_still_holds_the_check() -> None:
    from afterworlds.pipeline.rpg import burst
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    fighter, familiar, proposals = _familiar_climb(release=False)
    with pytest.raises(AdjudicationRefusal) as refused:
        _pass(fighter, proposals, (familiar,))
    assert refused.value.detail == burst._HELD  # noqa: SLF001


# ---------------------------------------------------------------------------
# Authority: only the holder's own bound, certified typed fact executes
# ---------------------------------------------------------------------------


def _sphinx(spent: int = 0) -> Any:
    from tests.pipeline.rpg.test_burst_of_ingenuity import _sphinx

    return _sphinx(spent=spent)


def _mob(template: str) -> Any:
    from tests.pipeline.rpg.test_prose_holds import _mob

    return _mob(template)


def _knight() -> Any:
    return _mob(KNIGHT)


def _refusal(call: Any, kind: Any) -> Any:
    from afterworlds.pipeline.rpg.capability import AdjudicationRefusal

    with pytest.raises(AdjudicationRefusal) as refused:
        call()
    assert refused.value.kind is kind, refused.value
    return refused.value


#: A contest's check (``CONTESTED``) is an ability check too.
_EVERY_ROLL = frozenset(
    {
        RollPurpose.ABILITY_CHECK,
        RollPurpose.SKILL_CHECK,
        RollPurpose.CONTESTED,
        RollPurpose.SAVING_THROW,
    }
)
#: The printed Parry bonuses (``monsters-A-Z.md`` :1091, :5882, :7171,
#: :10280, :11165, :12409, :17976).
PARRY = {
    "monsters.bandits.bandit_captain": 2,
    "monsters.erinyes.erinyes": 4,
    "monsters.gladiator.gladiator": 3,
    KNIGHT: 2,
    "monsters.marilith.marilith": 5,
    "monsters.noble.noble": 2,
    "monsters.warriors.veteran_warrior": 2,
}


def test_the_selected_release_binds_burst_from_its_typed_fact() -> None:
    """The selected C27 binding, read through the holder: :15976's +2 on
    ability checks and saves, "another creature within 30 feet"."""
    response = reaction_choices.executable(_sphinx(), "roll_bonus")
    assert response == reaction_choices.Response(
        SPHINX_OF_WONDER,
        "Burst of Ingenuity",
        2,
        kind="roll_bonus",
        purposes=_EVERY_ROLL,
        within_ft=30,
    )
    assert response.source_ref == f"{SPHINX_OF_WONDER}/Burst of Ingenuity"
    # burst's discovery constants agree with the bound fact.
    from afterworlds.pipeline.rpg import burst

    assert (response.entry, response.within_ft) == (burst.ENTRY, burst.RANGE_FT)
    # The kinds never cross, and the kind need not be named.
    assert reaction_choices.executable(_sphinx(), "ac_bonus") is None
    assert reaction_choices.executable(_sphinx()) == response


@pytest.mark.parametrize(("template", "printed"), sorted(PARRY.items()))
def test_the_selected_release_binds_each_parry(template: str, printed: int) -> None:
    holder = _mob(template)
    response = reaction_choices.executable(holder, "ac_bonus")
    assert response is not None
    assert (response.kind, response.entry, response.amount) == (
        "ac_bonus",
        "Parry",
        printed,
    )
    assert response.range_class is RangeClass.MELEE
    assert response.requires_holding_weapon is True
    assert reaction_choices.executable(holder, "roll_bonus") is None
    # An AC bonus never answers a roll in the shared dice path.
    responder = dataclasses.replace(_responder(None), response=response)
    assert not responder.answers(RollPurpose.SAVING_THROW, ("character", ACTOR))


def test_the_bound_families_sit_on_exactly_the_sourced_templates() -> None:
    """Membership: the records of the selected binding typing a Reaction
    response are exactly Burst's (:data:`.burst.TEMPLATES`, the discovery
    key) and the seven Parry templates."""
    from afterworlds.pipeline.rpg import burst
    from afterworlds.pipeline.rpg.defense import facts_of
    from tests.pipeline.rpg.test_rage import selected_index

    index = selected_index()
    found: dict[str, set[str]] = {"roll_bonus": set(), "ac_bonus": set()}
    for key in index.records:
        for fact in facts_of(index, key):
            if isinstance(fact, CreatureRollBonusReactionFact):
                found["roll_bonus"].add(key)
            elif isinstance(fact, CreatureHitArmorClassReactionFact):
                found["ac_bonus"].add(key)
    assert found == {"roll_bonus": set(burst.TEMPLATES), "ac_bonus": set(PARRY)}


def test_a_release_without_the_family_executes_nothing() -> None:
    # As recorded C26: the template key and its prose alone never execute.
    for holder in (_sphinx(), _knight()):
        assert reaction_choices.executable(edited(holder, drop=True)) is None


def test_a_holder_with_no_bound_authority_executes_nothing() -> None:
    unbound = dataclasses.replace(_sphinx(), index=None)
    assert reaction_choices.executable(unbound, "roll_bonus") is None


def test_saves_only_answer_no_check() -> None:
    sphinx = edited(_sphinx(), fact={"rolls": (RollContext.SAVING_THROW,)})
    response = reaction_choices.executable(sphinx, "roll_bonus")
    assert response is not None
    assert response.purposes == {RollPurpose.SAVING_THROW}
    holder = ("creature", SPHINX)
    responder = dataclasses.replace(_responder(None), response=response)
    assert responder.answers(RollPurpose.SAVING_THROW, ("character", ACTOR))
    assert not responder.answers(RollPurpose.SKILL_CHECK, ("character", ACTOR))
    # Without a stated range only the holder's own roll is answered.
    own = dataclasses.replace(
        responder,
        response=dataclasses.replace(response, within_ft=None),
        rollers=frozenset({holder, ("character", ACTOR)}),
    )
    assert own.answers(RollPurpose.SAVING_THROW, holder)
    assert not own.answers(RollPurpose.SAVING_THROW, ("character", ACTOR))


def test_an_override_on_the_template_refuses() -> None:
    from afterworlds.pipeline.rpg.capability import RefusalKind

    for holder in (_sphinx(), _knight()):
        touched = edited(holder, overridden=True)
        _refusal(
            lambda t=touched: reaction_choices.executable(t),
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
        )
        supplied = edited(
            holder, held={"supplied_by_override_id": "house-rule-1", "span_ids": ()}
        )
        _refusal(
            lambda s=supplied: reaction_choices.executable(s),
            RefusalKind.INCOMPATIBLE_CERTIFICATION,
        )


@pytest.mark.parametrize(
    "change",
    [
        {"held": {"span_ids": ()}},  # not from the source
        {"held": {"option_key": "some-option"}},  # inside a choice, not stated
        {"fact": {"section": EntrySection.TRAIT}},
        {"fact": {"bonus": 0}},
        {"fact": {"bonus": True}},
        {"fact": {"rolls": ()}},
        {"fact": {"rolls": ("ability_check",)}},
        {"fact": {"also_others_within_ft": 0}},
        {"fact": {"entry": ""}},
        {"move_to": "traits"},  # away from its 2/Day usage
        {"duplicate": True},
    ],
    ids=str,
)
def test_a_malformed_or_misplaced_burst_fact_refuses(change: dict[str, Any]) -> None:
    from afterworlds.pipeline.rpg.capability import RefusalKind

    sphinx = edited(_sphinx(), **change)
    _refusal(
        lambda: reaction_choices.executable(sphinx, "roll_bonus"),
        RefusalKind.MISSING_AUTHORITY,
    )


@pytest.mark.parametrize(
    "fact",
    [
        {"armor_class_bonus": 0},
        {"range_class": "melee"},
        {"requires_holding_weapon": None},
        {"section": EntrySection.ACTION},
    ],
    ids=str,
)
def test_a_malformed_parry_fact_refuses(fact: dict[str, Any]) -> None:
    from afterworlds.pipeline.rpg.capability import RefusalKind

    knight = edited(_knight(), fact=fact)
    _refusal(
        lambda: reaction_choices.executable(knight, "ac_bonus"),
        RefusalKind.MISSING_AUTHORITY,
    )


def test_a_holder_stating_both_kinds_must_name_one() -> None:
    from afterworlds.pipeline.rpg.capability import RefusalKind

    # The knight's recorded Parry, copied beside the sphinx's recorded Burst.
    knight, sphinx = _knight(), _sphinx()
    [parry] = [
        f
        for c in knight.index.record(KNIGHT).components
        for f in c.facts
        if isinstance(f.fact, CreatureHitArmorClassReactionFact)
    ]
    record = sphinx.index.record(SPHINX_OF_WONDER)
    both = dataclasses.replace(
        sphinx,
        index=dataclasses.replace(
            sphinx.index,
            records={
                **sphinx.index.records,
                SPHINX_OF_WONDER: dataclasses.replace(
                    record,
                    components=tuple(
                        (
                            dataclasses.replace(c, facts=(*c.facts, parry))
                            if c.semantic_key == "reactions"
                            else c
                        )
                        for c in record.components
                    ),
                ),
            },
        ),
    )
    refusal = _refusal(
        lambda: reaction_choices.executable(both), RefusalKind.MISSING_AUTHORITY
    )
    assert "name the kind" in refusal.detail
    assert reaction_choices.executable(both, "ac_bonus") is not None
    assert reaction_choices.executable(both, "roll_bonus") is not None


# ---------------------------------------------------------------------------
# The responder: read again when the operation resolves
# ---------------------------------------------------------------------------


def _plan(holder: Any, chooser: tuple[str, str] | None = None, **kw: Any) -> Any:
    return reaction_choices.Answering(
        ("creature", str(holder.subject_id)),
        frozenset({("character", ACTOR)}),
        chooser,
        **kw,
    )


def test_the_responder_reads_uses_and_spend_now() -> None:
    sphinx = _sphinx(spent=1)
    bound = reaction_choices.responder(sphinx, _plan(sphinx))
    assert bound.response.amount == 2 and bound.left == 1 and bound.chooser is None
    [effect] = bound.spend
    assert (
        effect.target == "usage_counter"
        and json.loads(effect.value_json)["expended"] == 2
    )


def test_spent_uses_refuse() -> None:
    from afterworlds.pipeline.rpg.capability import RefusalKind

    sphinx = _sphinx(spent=2)
    _refusal(
        lambda: reaction_choices.responder(sphinx, _plan(sphinx)),
        RefusalKind.INVALID_SELECTION,
    )


def test_a_range_stated_once_for_several_other_rollers_refuses() -> None:
    """``auras_in_range`` names the sphinx when it meets any test of the
    operation, its own roll included, so it says which other roller is in
    range only when that roller is the operation's one roller. Its own roll
    alone, or one other roller alone, is answered; so is each roller of a
    plan stated per roller (``reaction_coverage``), its own save beside."""
    from afterworlds.pipeline.rpg.capability import RefusalKind

    sphinx = _sphinx()
    me = ("creature", str(sphinx.subject_id))
    you = ("character", ACTOR)
    for ambiguous in (
        frozenset({("creature", str(uuid4())), ("creature", str(uuid4()))}),
        frozenset({me, you}),  # named for its own save, the other unsaid
    ):
        _refusal(
            lambda a=ambiguous: reaction_choices.responder(
                sphinx, reaction_choices.Answering(me, a, None)
            ),
            RefusalKind.UNSUPPORTED_CAPABILITY,
        )
        stated = reaction_choices.responder(
            sphinx, reaction_choices.Answering(me, ambiguous, None, per_roller=True)
        )
        assert all(stated.answers(RollPurpose.SAVING_THROW, r) for r in ambiguous)
    for plain in (frozenset({me}), frozenset({you})):
        bound = reaction_choices.responder(
            sphinx, reaction_choices.Answering(me, plain, None)
        )
        [roller] = plain
        assert bound.answers(RollPurpose.SAVING_THROW, roller)


def test_a_stale_plan_refuses() -> None:
    from afterworlds.pipeline.rpg.capability import RefusalKind

    sphinx = _sphinx()
    plain = edited(sphinx, drop=True)
    other = _sphinx()
    # Bound to another holder.
    _refusal(
        lambda: reaction_choices.responder(other, _plan(sphinx)),
        RefusalKind.INVALID_SELECTION,
    )
    # The holder's release no longer states it (bound on C27, resolved on C26).
    _refusal(
        lambda: reaction_choices.responder(plain, _plan(sphinx)),
        RefusalKind.MISSING_AUTHORITY,
    )
    # Another kind than the one bound.
    _refusal(
        lambda: reaction_choices.responder(sphinx, _plan(sphinx, kind="ac_bonus")),
        RefusalKind.MISSING_AUTHORITY,
    )
    # Bound as the GameMaster's, now the Sojourner's (and the reverse).
    familiar = _summoned(_sphinx(), summoner=UUID(ACTOR))
    _refusal(
        lambda: reaction_choices.responder(familiar, _plan(familiar)),
        RefusalKind.INVALID_SELECTION,
    )
    _refusal(
        lambda: reaction_choices.responder(sphinx, _plan(sphinx, ("character", ACTOR))),
        RefusalKind.INVALID_SELECTION,
    )
    assert reaction_choices.responder(
        familiar, _plan(familiar, ("character", ACTOR))
    ).chooser == ("character", ACTOR)


# ---------------------------------------------------------------------------
# Who chooses
# ---------------------------------------------------------------------------


def _summoned(
    holder: Any,
    *,
    source: str = "spells.find_familiar",
    summoner: UUID | None = None,
    controller: UUID | None = None,
) -> Any:
    from afterworlds.models.dnd5e_state import GrantSource, SummonOrigin

    state = holder.stored.state.model_copy(
        update={
            "summon": SummonOrigin(
                source=GrantSource(record_key=source),
                summoner_subject=summoner,
                controller_subject=controller,
            )
        }
    )
    held = dataclasses.replace(
        holder, stored=dataclasses.replace(holder.stored, state=state)
    )
    return held


def test_an_unsummoned_creature_is_the_gamemasters() -> None:
    assert reaction_choices.controller(_sphinx(), UUID(ACTOR)) is None


def test_a_summoners_control_is_assumed_for_a_familiar_only() -> None:
    from afterworlds.pipeline.rpg.capability import RefusalKind

    me = UUID(ACTOR)
    familiar = _summoned(_sphinx(), summoner=me)
    assert reaction_choices.controller(familiar, me) == ("character", ACTOR)
    summon = _summoned(_sphinx(), source="spells.summon_fey", summoner=me)
    _refusal(
        lambda: reaction_choices.controller(summon, me),
        RefusalKind.UNSUPPORTED_CAPABILITY,
    )


@pytest.mark.parametrize("source", ["spells.find_familiar", "spells.summon_fey"])
def test_the_acting_characters_summon_is_theirs(source: str) -> None:
    me = UUID(ACTOR)
    for owned in (
        _summoned(_sphinx(), source=source, controller=me),
        # An explicit controller wins over the summoner.
        _summoned(_sphinx(), source=source, summoner=uuid4(), controller=me),
    ):
        assert reaction_choices.controller(owned, me) == ("character", ACTOR)


@pytest.mark.parametrize(
    "owners",
    [
        {"summoner": None, "controller": None},  # no one recorded
        {"summoner": "other"},  # another character's or a creature's
        {"summoner": "me", "controller": "other"},  # control passed on
    ],
)
def test_a_summon_controlled_by_another_is_not_guessed(owners: dict[str, Any]) -> None:
    from afterworlds.pipeline.rpg.capability import RefusalKind

    me, other = UUID(ACTOR), uuid4()
    named = {k: {"me": me, "other": other}.get(v) for k, v in owners.items()}
    for source in ("spells.find_familiar", "spells.summon_fey"):
        summon = _summoned(_sphinx(), source=source, **named)
        _refusal(
            lambda summon=summon: reaction_choices.controller(summon, me),
            RefusalKind.UNSUPPORTED_CAPABILITY,
        )
