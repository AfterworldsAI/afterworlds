"""Issue #211 M2, ADR-015b 15b-48 — starting, ending and leaving a tracked
encounter in play.

``start_encounter`` rolls every combatant's Initiative on the dice rails
(one roll for identical creatures, Disadvantage for the surprised) and
records the order, ties settled by the GameMaster's tie order. Everything is
checked before any die.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4, uuid5

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    ConditionInstance,
    Encounter,
    GrantSource,
    InitiativeEntry,
    SubjectReference,
    SummonOrigin,
    TurnCoordination,
)
from afterworlds.models.enums import ConditionVisibility, DiceHandling, RollVisibility
from afterworlds.models.rpg import (
    DiceResult,
    EncounterEvent,
    EncounterSelection,
    NewCombatant,
    RollProposal,
    SubjectRef,
    TokenBinding,
)
from afterworlds.pipeline.rpg import encounters, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state.coordination import (
    StoredCoordination,
    start_encounter,
)
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature

WOLF, GOBLIN, ABOLETH = (
    "animals.wolf",
    "monsters.goblins.goblin_warrior",
    "monsters.aboleth.aboleth",
)


def _ref(subject: Any) -> dict[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return {"kind": kind, "subject_id": str(subject.subject_id)}


def _key(subject: Any) -> tuple[str, str]:
    ref = _ref(subject)
    return ref["kind"], ref["subject_id"]


def _start(
    combatants: list[Any],
    *,
    surprised: list[Any] = (),  # type: ignore[assignment]
    tie_order: list[Any] | None = None,
) -> RollProposal:
    return RollProposal.model_validate(
        {
            "check_label": "Combat",
            "subsystem_tag": "encounter",
            "visibility": RollVisibility.SHOWN.value,
            "operation": "start_encounter",
            "encounter": {
                "combatants": [_ref(c) for c in combatants],
                "surprised": [_ref(c) for c in surprised],
                "tie_order": [
                    _ref(c) for c in (combatants if tie_order is None else tie_order)
                ],
            },
        }
    )


def _plain(operation: str, subject: Any = None) -> RollProposal:
    return RollProposal.model_validate(
        {
            "check_label": operation,
            "subsystem_tag": "encounter",
            "visibility": RollVisibility.SHOWN.value,
            "operation": operation,
            "subject": _ref(subject) if subject is not None else None,
        }
    )


def _dice(*faces: int) -> MagicMock:
    """One face per roll: a 2d20 roll shows the face twice."""
    queue = list(faces)
    dice = MagicMock()
    calls: list[str] = []

    def roll(expression: str) -> DiceResult:
        calls.append(expression)
        face = queue.pop(0)
        raw = (face, face) if expression.startswith("2d20") else (face,)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=face)

    dice.roll.side_effect = roll
    dice.calls = calls
    return dice


def _subjects(*others: Any) -> dict[tuple[str, str], Any]:
    return {_key(o): o for o in others}


def _resolve(
    actor: TurnCharacter, proposal: RollProposal, dice: MagicMock, *others: Any
) -> Any:
    return D20RulesSystemAdapter().resolve_roll(
        proposal, actor, None, dice, False, _subjects(*others)
    )


def _refused(
    kind: RefusalKind, actor: TurnCharacter, proposal: RollProposal, *others: Any
) -> str:
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(actor, proposal, dice, *others)
    dice.roll.assert_not_called()
    assert caught.value.kind is kind, caught.value
    return caught.value.detail


def _order(record: Any) -> list[tuple[str, int]]:
    event = record.encounter_event
    assert isinstance(event, EncounterEvent) and event.kind == "start"
    return [(str(p.subject.subject_id), p.total) for p in event.order]


# ---------------------------------------------------------------------------
# Rolling the order
# ---------------------------------------------------------------------------


def test_initiative_is_rolled_for_every_combatant_and_the_order_recorded() -> None:
    wizard = _attacker()  # Dexterity 14: +2
    goblin = _creature(GOBLIN)  # Dexterity 15: +2
    wolf = _creature(WOLF)  # Dexterity 15: +2
    dice = _dice(7, 15, 12)
    record = _resolve(wizard, _start([wizard, goblin, wolf]), dice, goblin, wolf)
    assert dice.calls == ["1d20", "1d20", "1d20"]
    assert _order(record) == [
        (str(goblin.subject_id), 17),
        (str(wolf.subject_id), 14),
        (str(wizard.subject_id), 9),
    ]
    assert record.raw_rolls == (7, 15, 12)
    assert record.outcome == "undetermined" and record.sheet_effects == ()
    provenance = json.loads(record.modifiers_json)
    assert provenance["operation"] == "start_encounter"
    assert [r["modifier"] for r in provenance["rolls"]] == [2, 2, 2]
    assert provenance["rolls"][1]["templates"]  # the goblin's certified digest
    # The Writer gets the shown rolls and the acting order (#231 M1 gap 3);
    # stored creatures entered under no name in this record.
    view = D20RulesSystemAdapter().to_writer_view(record)
    assert view.player_facing_summary == (
        "Combat begins. Initiative: you 9, another creature 17, another "
        "creature 14. Acting order: another creature (17), another creature "
        "(14), you (9)."
    )
    assert view.total is None


def test_identical_creatures_share_one_roll() -> None:
    wizard = _attacker()
    wolves = [_creature(WOLF) for _ in range(3)]
    dice = _dice(10, 4)
    record = _resolve(wizard, _start([wizard, *wolves]), dice, *wolves)
    assert dice.calls == ["1d20", "1d20"]
    provenance = json.loads(record.modifiers_json)
    assert [len(r["members"]) for r in provenance["rolls"]] == [1, 3]
    assert {total for _, total in _order(record)[:1]} == {12}
    assert [total for _, total in _order(record)[1:]] == [6, 6, 6]


def test_surprise_gives_disadvantage_and_splits_identical_creatures() -> None:
    wizard = _attacker()
    alert, caught = _creature(WOLF), _creature(WOLF)
    dice = _dice(10, 10, 3)
    record = _resolve(
        wizard, _start([wizard, alert, caught], surprised=[caught]), dice, alert, caught
    )
    assert dice.calls == ["1d20", "1d20", "2d20kl1"]
    rolls = json.loads(record.modifiers_json)["rolls"]
    assert rolls[2]["surprised"] and rolls[2]["disadvantage_sources"] == [
        "surprise/surprised"
    ]
    assert not rolls[1]["surprised"]


def test_a_surprised_character_rolls_with_disadvantage() -> None:
    wizard, wolf = _attacker(), _creature(WOLF)
    dice = _dice(10, 10)
    record = _resolve(wizard, _start([wizard, wolf], surprised=[wizard]), dice, wolf)
    assert dice.calls == ["2d20kl1", "1d20"]
    rolls = json.loads(record.modifiers_json)["rolls"]
    assert "surprise/surprised" in rolls[0]["disadvantage_sources"]


@pytest.mark.parametrize("first", ["goblin", "wizard"])
def test_ties_follow_the_gamemasters_tie_order(first: str) -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    order = [goblin, wizard] if first == "goblin" else [wizard, goblin]
    record = _resolve(
        wizard,
        _start([wizard, goblin], tie_order=order),
        _dice(10, 10),
        goblin,
    )
    assert [s for s, _ in _order(record)] == [str(s.subject_id) for s in order]
    tie = json.loads(record.modifiers_json)["tie_order"]
    assert [t["subject_id"] for t in tie] == [str(s.subject_id) for s in order]


def test_an_encounter_of_creatures_alone_needs_no_character() -> None:
    wizard = _attacker()
    goblin, wolf = _creature(GOBLIN), _creature(WOLF)
    record = _resolve(wizard, _start([goblin, wolf]), _dice(3, 3), goblin, wolf)
    assert len(_order(record)) == 2


# ---------------------------------------------------------------------------
# Refusals before any die
# ---------------------------------------------------------------------------


def test_a_stat_block_that_prints_no_initiative_entry_refuses() -> None:
    """The Aboleth's printed +7 is not its Dexterity (-1) and rolls as
    printed (``test_printed_initiative.py``); a spell's creature prints no
    Initiative at all, and no roll is invented for it."""
    wizard, aboleth = _attacker(), _creature(ABOLETH)
    record = _resolve(wizard, _start([aboleth]), _dice(10), aboleth)
    assert _order(record) == [(str(aboleth.subject_id), 17)]
    insect = _creature("spells.giant_insect.giant_insect")
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, wizard, _start([wizard, insect]), insect
    )
    assert "prints no Initiative entry" in detail


def test_a_second_character_outside_the_party_refuses() -> None:
    """#231 M2 (A-11, A-12): a character beside the hero must be an open
    classed companion (``zero_hit_point_treatment`` set by the loader)."""
    wizard, rival = _attacker(), _attacker()
    detail = _refused(
        RefusalKind.INVALID_SELECTION, wizard, _start([wizard, rival]), rival
    )
    assert "a companion in the party" in detail


def test_an_open_companion_rolls_its_own_initiative() -> None:
    from dataclasses import replace

    from afterworlds.services.companions import treatment_of

    wizard = _attacker()
    companion = replace(_attacker(), zero_hit_point_treatment=treatment_of("character"))
    record = _resolve(wizard, _start([wizard, companion]), _dice(10, 4), companion)
    assert {s for s, _ in _order(record)} == {
        str(wizard.subject_id),
        str(companion.subject_id),
    }


def test_the_character_must_be_the_acting_one() -> None:
    wizard, rival, wolf = _attacker(), _attacker(), _creature(WOLF)
    _refused(RefusalKind.INVALID_SELECTION, wizard, _start([rival, wolf]), rival, wolf)


@pytest.mark.parametrize("case", ["twice", "tie_order", "surprised", "missing"])
def test_an_ill_formed_selection_refuses(case: str) -> None:
    wizard, wolf, goblin = _attacker(), _creature(WOLF), _creature(GOBLIN)
    proposal = {
        "twice": _start([wizard, wolf, wolf]),
        "tie_order": _start([wizard, wolf], tie_order=[wolf]),
        "surprised": _start([wizard, wolf], surprised=[goblin]),
        "missing": _plain("start_encounter"),
    }[case]
    _refused(RefusalKind.INVALID_SELECTION, wizard, proposal, wolf, goblin)


def test_a_condition_on_a_creature_changes_its_roll_and_its_group() -> None:
    """Conditions run through the check procedure: a Poisoned wolf has
    Disadvantage, so it rolls apart from a healthy one."""
    wizard = _attacker()
    poisoned = _creature(WOLF)
    state = poisoned.stored.state.model_copy(
        update={
            "conditions": (
                ConditionInstance(
                    instance_id=str(uuid4()),
                    condition=ConditionKind.POISONED,
                    visibility=ConditionVisibility.VISIBLE,
                ),
            )
        }
    )
    poisoned = TurnCreature(
        dataclasses.replace(poisoned.stored, state=state), (), (), poisoned.index
    )
    healthy = _creature(WOLF)
    dice = _dice(10, 10, 10)
    record = _resolve(
        wizard, _start([wizard, healthy, poisoned]), dice, healthy, poisoned
    )
    assert dice.calls == ["1d20", "1d20", "2d20kl1"]
    assert len(json.loads(record.modifiers_json)["rolls"]) == 3


# ---------------------------------------------------------------------------
# End and leave: no die
# ---------------------------------------------------------------------------


def test_end_and_leave_roll_nothing_and_carry_their_event() -> None:
    wizard, wolf = _attacker(), _creature(WOLF)
    dice = MagicMock()
    ended = _resolve(wizard, _plain("end_encounter"), dice)
    left = _resolve(wizard, _plain("leave_encounter", wolf), dice, wolf)
    dice.roll.assert_not_called()
    assert ended.encounter_event == EncounterEvent(kind="end")
    assert left.encounter_event is not None
    assert left.encounter_event.kind == "leave"
    assert left.encounter_event.subject is not None
    assert left.encounter_event.subject.subject_id == wolf.subject_id
    adapter = D20RulesSystemAdapter()
    assert adapter.to_writer_view(ended).player_facing_summary == "Combat ends"
    assert adapter.to_writer_view(left).player_facing_summary == "Leaves combat"
    _refused(RefusalKind.INVALID_SELECTION, wizard, _plain("leave_encounter"))
    _refused(RefusalKind.INVALID_SELECTION, wizard, _plain("end_encounter", wolf))


# ---------------------------------------------------------------------------
# The service: legality against the tracked encounter, before any die
# ---------------------------------------------------------------------------


def _service(
    document: TurnCoordination, others: list[Any], proposals: list[RollProposal]
) -> tuple[Any, MagicMock]:
    read = StoredCoordination(_STORY_ID, 2, document)
    by_key = _subjects(*others)
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_key[(ref.kind, str(ref.subject_id))],
        coordination_loader=lambda _story: read,
        bounded_loader=lambda _story, _ref: [],
    )
    dice = _dice(10, 10, 10)
    result = service.adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        _ACTOR,
        dice,
        provider=_FakeProvider(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return result, dice


_ACTOR = _attacker()


def _tracked(*subjects: Any) -> TurnCoordination:
    return TurnCoordination(
        encounter=Encounter(
            encounter_id=uuid4(),
            order=tuple(
                InitiativeEntry(
                    subject=SubjectReference(kind=k, subject_id=i), total=10 - n
                )
                for n, (k, i) in enumerate(_key(s) for s in subjects)
            ),
        )
    )


def test_the_service_starts_combat_and_hands_the_event_to_the_commit() -> None:
    wolf = _creature(WOLF)
    result, dice = _service(TurnCoordination(), [wolf], [_start([_ACTOR, wolf])])
    assert dice.calls == ["1d20", "1d20"]
    (record,) = result.proposals
    assert record.encounter_event is not None
    assert result.coordination.revision == 2
    applied, event = encounters.apply(
        result.coordination.document, record.encounter_event
    )
    assert event.kind == "start_encounter" and applied.encounter is not None


@pytest.mark.parametrize(
    "case",
    ["already", "active", "begin_after_start", "end_untracked", "leave_untracked"],
)
def test_an_illegal_encounter_event_refuses_before_any_die(case: str) -> None:
    wolf = _creature(WOLF)
    active = TurnCoordination(
        active=ActiveTurn(
            subject=SubjectReference(kind="creature", subject_id=wolf.subject_id),
            instance=1,
        ),
        next_instance=2,
    )
    document, proposals = {
        "already": (_tracked(wolf, _ACTOR), [_start([_ACTOR, wolf])]),
        "active": (active, [_start([_ACTOR, wolf])]),
        "begin_after_start": (
            TurnCoordination(),
            [_start([_ACTOR, wolf]), _plain("begin_turn", wolf)],
        ),
        "end_untracked": (TurnCoordination(), [_plain("end_encounter")]),
        "leave_untracked": (TurnCoordination(), [_plain("leave_encounter", wolf)]),
    }[case]
    with pytest.raises(AdjudicationRefusal) as caught:
        _service(document, [wolf], proposals)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_during_an_encounter_only_the_next_combatants_turn_begins() -> None:
    wolf = _creature(WOLF)
    with pytest.raises(AdjudicationRefusal) as caught:
        _service(_tracked(wolf, _ACTOR), [wolf], [_plain("begin_turn", _ACTOR)])
    assert "next in the Initiative order" in caught.value.detail
    result, _ = _service(_tracked(wolf, _ACTOR), [wolf], [_plain("begin_turn", wolf)])
    assert result.proposals[0].turn_edge.kind == "begin"


def test_the_scene_shows_the_order_the_round_and_whose_turn_is_next() -> None:
    wolf = _creature(WOLF)
    rendered = scene.render(_ACTOR, [wolf], _tracked(wolf, _ACTOR))
    shown = json.loads(rendered.split("\n", 1)[1])["encounter"]
    assert shown["round"] == 1
    assert shown["next"] == _ref(wolf)
    assert [e["initiative"] for e in shown["order"]] == [10, 9]
    assert (
        json.loads(scene.render(_ACTOR, [], None).split("\n", 1)[1])["encounter"]
        is None
    )


# ---------------------------------------------------------------------------
# Combat entry (CRD Issue 15d, Owner decisions of 2026-12-06)
# ---------------------------------------------------------------------------


def _join(
    arriving: list[Any], tie_order: list[Any], *, unaware: list[Any] = ()  # type: ignore[assignment]
) -> RollProposal:
    start = _start(arriving, surprised=unaware, tie_order=tie_order)
    return start.model_copy(update={"operation": "join_encounter"})


def _fight(*combatants: tuple[Any, int]) -> TurnCoordination:
    order = tuple(
        InitiativeEntry(subject=SubjectReference.model_validate(_ref(c)), total=total)
        for c, total in combatants
    )
    document, _ = start_encounter(TurnCoordination(), order, encounter_id=uuid4())
    return document


def _newcomer(template: str = GOBLIN, **over: Any) -> NewCombatant:
    return NewCombatant.model_validate(
        {
            "subject": {"kind": "creature", "subject_id": str(uuid4())},
            "name": "Grik",
            "template": template,
            **over,
        }
    )


def test_a_newcomer_is_read_from_its_stat_block_and_not_stored_yet() -> None:
    made = encounters.newcomer(_STORY_ID, _newcomer(), _ACTOR)
    state = made.stored.state
    assert (made.stored.revision, made.stored.display_name) == (0, "Grik")
    assert made.stored.binding == _ACTOR.stored.binding
    assert state.template_record_key == GOBLIN
    assert state.hit_points is not None
    assert (state.hit_points.current, state.hit_points.maximum) == (10, 10)
    assert (state.conditions, state.active_effects, state.hazards) == ((), (), ())
    assert state.usage_counters == ()  # recorded, none spent (#231)
    assert state.zero_hit_point_treatment is not None
    assert not state.zero_hit_point_treatment.as_character
    spared = encounters.newcomer(_STORY_ID, _newcomer(treat_as_character=True), _ACTOR)
    assert spared.stored.state.zero_hit_point_treatment is not None
    assert spared.stored.state.zero_hit_point_treatment.as_character
    for template in ("monsters.no_such_block", "spells.fireball"):
        with pytest.raises(AdjudicationRefusal) as caught:
            encounters.newcomer(_STORY_ID, _newcomer(template), _ACTOR)
        assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_placeholders_become_code_minted_ids_and_never_shadow_an_instance() -> None:
    new = _newcomer()
    proposal = _start([_ACTOR]).model_copy(
        update={
            "encounter": EncounterSelection(
                combatants=(SubjectRef.model_validate(_ref(_ACTOR)), new.subject),
                tie_order=(new.subject, SubjectRef.model_validate(_ref(_ACTOR))),
                surprised=(new.subject,),
                newcomers=(new,),
            )
        }
    )
    (minted,) = encounters.mint([proposal], _TURN_ID, lambda _ref: False)
    assert minted.encounter is not None
    (made,) = minted.encounter.newcomers
    assert made.subject.subject_id != new.subject.subject_id
    assert minted.encounter.combatants[1] == made.subject
    assert minted.encounter.tie_order[0] == made.subject
    assert minted.encounter.surprised == (made.subject,)
    # The same Turn mints the same id; another Turn another.
    assert encounters.mint([proposal], _TURN_ID, lambda _ref: False) == [minted]
    assert encounters.mint([proposal], uuid4(), lambda _ref: False) != [minted]
    with pytest.raises(AdjudicationRefusal, match="already has a mechanical"):
        encounters.mint([proposal], _TURN_ID, lambda _ref: True)


def test_only_subject_references_are_renamed_across_the_whole_turn() -> None:
    """The placeholder is replaced where it names the newcomer, in every
    operation of the Turn, and nowhere else: text that quotes it, an item
    with the same id and a character with the same id are left as they are."""
    new = _newcomer()
    placeholder = new.subject.subject_id
    new = new.model_copy(update={"name": f"Grik {placeholder}"})
    hero = SubjectRef.model_validate(_ref(_ACTOR))
    start = _start([_ACTOR]).model_copy(
        update={
            "check_label": f"Initiative for {placeholder}",
            "encounter": EncounterSelection(
                combatants=(hero, new.subject),
                tie_order=(hero, new.subject),
                newcomers=(new,),
            ),
        }
    )
    namesake = SubjectRef(kind="character", subject_id=placeholder)
    attack = RollProposal.model_validate(
        {
            "check_label": "Club",
            "subsystem_tag": "attack",
            "visibility": RollVisibility.SHOWN.value,
            "operation": "weapon_attack",
            "subject": namesake.model_dump(mode="json"),
            "weapon_attack": {
                "weapon_item_id": str(placeholder),
                "target": new.subject.model_dump(mode="json"),
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "hands": {
                    "held": [{"item_id": str(placeholder), "hands": 1}],
                    "free_hands": 1,
                },
            },
        }
    )
    untouched = _plain("end_turn", _ACTOR)
    # An operation before the entry names the newcomer too: one id for all.
    first, entry, last = encounters.mint(
        [attack, start, untouched], _TURN_ID, lambda _ref: False
    )
    minted = SubjectRef(kind="creature", subject_id=uuid5(_TURN_ID, str(placeholder)))
    assert entry.encounter is not None and first.weapon_attack is not None
    assert entry.encounter.combatants == (hero, minted)
    assert entry.encounter.tie_order == (hero, minted)
    assert entry.encounter.newcomers[0].subject == minted
    assert entry.encounter.newcomers[0].name == f"Grik {placeholder}"
    assert entry.check_label == f"Initiative for {placeholder}"
    assert first.weapon_attack.target == minted
    assert first.weapon_attack.weapon_item_id == placeholder
    assert first.weapon_attack.hands.held[0].item_id == placeholder
    assert first.subject == namesake
    assert last is untouched
    assert RollProposal.model_validate(entry.model_dump()) == entry


def _mapped(new: NewCombatant, *tokens: tuple[SubjectRef, str]) -> RollProposal:
    hero = SubjectRef.model_validate(_ref(_ACTOR))
    return _start([_ACTOR]).model_copy(
        update={
            "encounter": EncounterSelection(
                combatants=(hero, new.subject),
                tie_order=(hero, new.subject),
                newcomers=(new,),
                tokens=tuple(
                    # A map id the model wrote is never trusted.
                    TokenBinding(subject=s, token=t, map_id=uuid4())
                    for s, t in tokens
                ),
            )
        }
    )


def test_a_token_binding_is_checked_and_tied_to_the_map_shown() -> None:
    new = _newcomer()
    stored = SubjectRef(kind="creature", subject_id=uuid4())
    shown = encounters.MapTokens(
        uuid4(),
        {
            "goblin": "story:goblin",
            "goblin-2": "story:goblin-2",
            "wolf": f"creature:{stored.subject_id}",
            "odd": "story:someone-else",
        },
    )

    def mint(*tokens: tuple[SubjectRef, str], on: Any = shown) -> RollProposal:
        (out,) = encounters.mint(
            [_mapped(new, *tokens)], _TURN_ID, lambda _r: False, on
        )
        return out

    bound = mint((new.subject, "goblin-2")).encounter
    assert bound is not None
    assert bound.tokens == (
        TokenBinding(
            subject=bound.newcomers[0].subject, token="goblin-2", map_id=shown.map_id
        ),
    )
    for tokens, why in (
        (((new.subject, "ogre"),), "the map has no token ogre"),
        (((new.subject, "wolf"),), "already stands for creature:"),
        (((new.subject, "odd"),), "already stands for story:someone-else"),
        (((new.subject, "goblin"), (new.subject, "goblin-2")), "named twice"),
        (((stored, "goblin"),), "among the combatants"),
        (
            ((SubjectRef.model_validate(_ref(_ACTOR)), "goblin"),),
            "among the combatants",
        ),
    ):
        with pytest.raises(AdjudicationRefusal, match=why):
            mint(*tokens)
    with pytest.raises(AdjudicationRefusal, match="no map is read this Turn"):
        mint((new.subject, "goblin"), on=None)
    # Without a binding no map is asked for.
    assert mint(on=None).encounter is not None


def test_an_arrival_is_ranked_among_standing_totals_alert_or_unaware() -> None:
    wolf, goblin = _creature(WOLF), _creature(GOBLIN)
    document = _fight((_ACTOR, 15), (wolf, 9))
    adapter = D20RulesSystemAdapter()
    dice = _dice(11)  # +2: 13, between the two
    record = adapter.resolve_roll(
        _join([goblin], [_ACTOR, goblin, wolf]),
        _ACTOR,
        None,
        dice,
        False,
        _subjects(wolf, goblin),
        document,
    )
    assert dice.calls == ["1d20"]
    event = record.encounter_event
    assert event is not None and event.kind == "join"
    assert [(str(p.subject.subject_id), p.total) for p in event.order] == [
        (str(_ACTOR.subject_id), 15),
        (str(goblin.subject_id), 13),
        (str(wolf.subject_id), 9),
    ]
    after, _ = encounters.apply(document, event)
    assert after.encounter is not None and document.encounter is not None
    assert after.encounter.encounter_id == document.encounter.encounter_id
    # A join shows its own rolls only: the order's earlier combatants carry no
    # seen-or-unseen standing in this record.
    assert adapter.to_writer_view(record).player_facing_summary == (
        "Joins combat. Initiative: another creature 13."
    )
    # Unaware of the fight: Disadvantage, by the typed surprise rule.
    dice = _dice(4)
    record = adapter.resolve_roll(
        _join([goblin], [_ACTOR, wolf, goblin], unaware=[goblin]),
        _ACTOR,
        None,
        dice,
        False,
        _subjects(wolf, goblin),
        document,
    )
    assert dice.calls == ["2d20kl1"]
    provenance = json.loads(record.modifiers_json)
    assert provenance["operation"] == "join_encounter"
    assert provenance["rolls"][0]["disadvantage_sources"] == ["surprise/surprised"]


def test_a_join_is_checked_against_the_tracked_order_before_any_die() -> None:
    wolf, goblin = _creature(WOLF), _creature(GOBLIN)
    fight = _fight((_ACTOR, 15), (wolf, 9))
    for document, proposal, why in (
        (TurnCoordination(), _join([goblin], [_ACTOR, wolf, goblin]), "no encounter"),
        (fight, _join([wolf], [_ACTOR, wolf]), "already in the Initiative"),
        (fight, _join([goblin], [wolf, _ACTOR, goblin]), "tie order"),
        (fight, _join([goblin], [_ACTOR, goblin]), "tie order"),
    ):
        with pytest.raises(AdjudicationRefusal, match=why):
            _service(document, [wolf, goblin], [proposal])
    # A character joining a fight under way is not executed yet.
    with pytest.raises(AdjudicationRefusal, match="character joining"):
        _service(_fight((wolf, 9)), [wolf], [_join([_ACTOR], [wolf, _ACTOR])])
    # Nothing else in the Turn follows a join: its order is the dice's.
    with pytest.raises(AdjudicationRefusal, match="later Turn"):
        _service(
            fight,
            [wolf, goblin],
            [_join([goblin], [_ACTOR, wolf, goblin]), _plain("begin_turn", _ACTOR)],
        )


def test_a_newcomer_cannot_be_named_by_another_operation_of_its_entry_turn() -> None:
    new = _newcomer()
    start = _start([_ACTOR]).model_copy(
        update={
            "encounter": EncounterSelection(
                combatants=(SubjectRef.model_validate(_ref(_ACTOR)), new.subject),
                tie_order=(SubjectRef.model_validate(_ref(_ACTOR)), new.subject),
                newcomers=(new,),
            )
        }
    )
    minted = uuid5(_TURN_ID, str(new.subject.subject_id))
    species = _plain("creature_species").model_copy(
        update={"subject": SubjectRef(kind="creature", subject_id=minted)}
    )
    with pytest.raises(AdjudicationRefusal, match="enters combat in this Turn"):
        _service(TurnCoordination(), [], [species, start])
    # Alone, it enters: the Turn's subjects carry the unstored instance.
    result, _ = _service(TurnCoordination(), [], [start])
    (made,) = result.subjects
    assert (made.subject_id, made.stored.revision) == (minted, 0)
    (record,) = result.proposals
    assert json.loads(record.modifiers_json)["admitted"][0]["subject_id"] == str(minted)
    # A newcomer who is not a combatant needs no instance.
    idle = start.model_copy(
        update={
            "encounter": EncounterSelection(
                combatants=(SubjectRef.model_validate(_ref(_ACTOR)),),
                newcomers=(new,),
            )
        }
    )
    with pytest.raises(AdjudicationRefusal, match="needs no mechanical instance"):
        _service(TurnCoordination(), [], [idle])


def test_a_created_creature_keeps_the_turn_its_effect_prints() -> None:
    """Specific beats general: a creature whose recorded creating effect
    places its turn is never rolled in as an ordinary combatant; one that
    "rolls its own Initiative" is."""

    def summoned(record: str, component: str) -> TurnCreature:
        wolf = _creature(WOLF)
        state = wolf.stored.state.model_copy(
            update={
                "summon": SummonOrigin(
                    source=GrantSource(record_key=record, component_key=component)
                )
            }
        )
        return dataclasses.replace(
            wolf, stored=dataclasses.replace(wolf.stored, state=state)
        )

    insect = summoned("spells.giant_insect", "effect")  # after_creator
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, _ACTOR, _start([_ACTOR, insect]), insect
    )
    assert "after_creator" in detail
    bound = summoned("spells.find_familiar", "effect")  # own_roll
    record = _resolve(_ACTOR, _start([_ACTOR, bound]), _dice(10, 10), bound)
    assert record.encounter_event is not None
