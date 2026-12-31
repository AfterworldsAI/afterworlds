"""#231 M2 S6 (party contract K-06, K-08, A-15 to A-17, A-44): a classed
companion on the map, through the real adjudication pass and the real
``creature_move`` planner on the mill-yard fixture.

* The companion's own move: a ``creature_move`` naming it as mover and actor,
  priced on its own sheet, its Dash or Disengage paid with its action (or its
  Bonus Action through a typed grant). A foe's Opportunity Attack on it is
  refused by name; the hero never reacts to it (same side).
* Its Opportunity Attack, split at the exit (Owner, 30 December 2026): a
  creature's move leaving its reach is refused by name unless the GameMaster
  answers for it right before the leg that leaves (a ``weapon_attack`` or a
  ``decline_reaction`` naming the companion as actor). A hit the GameMaster
  said stops the mover lapses that leg: nothing moves, nothing is staged.
* K-06: a companion's operations before a creature's move are admitted, and
  the hero's own Opportunity Attack still pauses the Turn after them.
"""

from __future__ import annotations

import dataclasses
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.mapper import coords, fixture
from afterworlds.mapper.models import MapRecord, Revision, Snapshot, Token
from afterworlds.mapper.views import player_snapshot
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import DiceHandling, RollVisibility
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import reactions
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.pipeline.rpg.economy import ACTION, DISENGAGED
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.pipeline.rpg.spatial_turn import SceneTurn, SpatialTurnService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_reactions import GOBLIN_TEMPLATE
from tests.pipeline.rpg.test_weapon_attacks import (
    CLUB,
    _attacker,
    _creature,
    hands_for,
)

COMPANION = ZeroHitPointTreatment(subject="character")


def _companion() -> TurnCharacter:
    return dataclasses.replace(_attacker(CLUB), zero_hit_point_treatment=COMPANION)


class _Faces:
    """Backend dice: each d20 and damage die from *faces*, in order."""

    def __init__(self, *faces: int) -> None:
        self.faces = list(faces)
        self.rolled: list[str] = []

    def roll(self, expression: str) -> DiceResult:
        self.rolled.append(expression)
        face = self.faces.pop(0)
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    def decide(self, request: Any) -> str | None:
        return None


@dataclasses.dataclass
class _Yard:
    hero: TurnCharacter
    goblin: TurnCreature
    wren: TurnCharacter
    ash: TurnCharacter
    snap: Snapshot

    def ref(self, subject: Any) -> SubjectReference:
        kind = "creature" if isinstance(subject, TurnCreature) else "character"
        return SubjectReference(kind=kind, subject_id=subject.subject_id)  # type: ignore[arg-type]

    def load(self, _story: UUID, ref: Any) -> Any:
        for s in (self.hero, self.goblin, self.wren, self.ash):
            if s.subject_id == ref.subject_id:
                return s
        raise LookupError(ref)


def _yard(
    *, hero_at: str = "B5", ash_at: str | None = None, goblin_hp: int = 10
) -> _Yard:
    """The mill yard: the goblin at G8, the companion Wren at H8 beside it,
    the hero at *hero_at*, and a second companion Ash at *ash_at*."""
    hero, wren, ash = _attacker(CLUB), _companion(), _companion()
    goblin = _creature(GOBLIN_TEMPLATE, hp=goblin_hp)
    snap = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{hero.subject_id}",
            goblin_ref=f"creature:{goblin.subject_id}",
        ),
        with_hidden=False,
    )
    tokens = [
        (
            t.model_copy(update={"square": coords.parse(hero_at)})
            if t.token_id == fixture.HERO
            else t
        )
        for t in snap.tokens
    ]
    for token_id, subject, at in (("wren", wren, "H8"), ("ash", ash, ash_at)):
        if at is not None:
            tokens.append(
                Token(
                    token_id=token_id,
                    glyph=token_id[0].upper(),
                    ref=f"character:{subject.subject_id}",
                    side="party",
                    label=token_id.title(),
                    square=coords.parse(at),
                )
            )
    return _Yard(
        hero, goblin, wren, ash, snap.model_copy(update={"tokens": tuple(tokens)})
    )


def _combat(yard: _Yard, first: Any, *rest: Any) -> TurnCoordination:
    """Combat in the order given, *first*'s turn begun."""
    order = tuple(
        InitiativeEntry(subject=yard.ref(s), total=30 - 5 * i)
        for i, s in enumerate((first, *rest))
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(
        doc, "begin", yard.ref(first), begun_this_turn=False
    )
    return doc


def _planner(yard: _Yard) -> Any:
    record = MapRecord(
        map_id=uuid4(),
        story_id=_STORY_ID,
        place_key="mill",
        label="the mill yard",
        seed=fixture.SEED,
        generator_version="test",
        revision=1,
    )
    revision = Revision(
        map_id=record.map_id,
        revision=1,
        parent_revision=0,
        turn_id=None,
        snapshot=yard.snap,
        content_hash="test",
    )
    base = SceneTurn(
        record=record,
        revision=revision,
        player=player_snapshot(yard.snap),
        scene_text="",
        mover=None,
        intent=None,
    )
    spatial = SpatialTurnService(
        None,  # type: ignore[arg-type]
        lambda *_: None,  # type: ignore[arg-type,return-value]
        subject_loader=yard.load,
    )
    return spatial.creature_planner(base)


def _adjudicate(
    yard: _Yard,
    document: TurnCoordination,
    rolls: list[dict[str, Any]],
    *faces: int,
    **extra: Any,
) -> Any:
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=yard.load,
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 2, document),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
    )
    return service.adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        yard.hero,
        _Faces(*faces),
        provider=_FakeProvider(rolls),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
        creature_moves=_planner(yard),
        gamemaster_map="[GameMaster map]",
        **extra,
    )


def _refused(yard: _Yard, document: TurnCoordination, rolls: list[Any]) -> str:
    with pytest.raises(AdjudicationRefusal) as caught:
        _adjudicate(yard, document, rolls, 18, 3, 18, 3)
    return caught.value.detail


def _sref(subject: Any) -> dict[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return {"kind": kind, "subject_id": str(subject.subject_id)}


def _move(mover: Any, *route: str, **over: Any) -> dict[str, Any]:
    roll: dict[str, Any] = {
        "check_label": "The goblin moves",
        "subsystem_tag": "movement",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_move",
        "creature_move": {"mover": _sref(mover), "route": list(route), **over},
    }
    if isinstance(mover, TurnCharacter):
        roll["actor"] = _sref(mover)
        roll["check_label"] = "The companion moves"
    return roll


def _club(attacker: TurnCharacter, target: Any, **over: Any) -> dict[str, Any]:
    return {
        "check_label": "Club attack",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "weapon_attack",
        "actor": _sref(attacker),
        "weapon_attack": {
            "weapon_item_id": str(CLUB.item_id),
            "target": _sref(target),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "hands": hands_for(CLUB).model_dump(mode="json"),
        },
        **over,
    }


def _answer(yard: _Yard, who: TurnCharacter) -> dict[str, Any]:
    return _club(who, yard.goblin, reaction_to=reactions.offer_for(fixture.GOBLIN))


def _decline(who: TurnCharacter) -> dict[str, Any]:
    return {
        "check_label": "Holds back",
        "subsystem_tag": "reaction",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "decline_reaction",
        "actor": _sref(who),
        "subject": _sref(who),
        "reaction_to": reactions.offer_for(fixture.GOBLIN),
    }


# -- the companion's Opportunity Attack, split at the exit --------------------


def test_a_move_leaving_a_companion_s_reach_needs_its_answer() -> None:
    yard = _yard()
    document = _combat(yard, yard.goblin, yard.hero, yard.wren)
    detail = _refused(yard, document, [_move(yard.goblin, "E8")])
    assert "wren" in detail and "end this creature_move" in detail
    assert reactions.offer_for(fixture.GOBLIN) in detail


def test_the_companion_s_hit_and_the_rest_of_the_move() -> None:
    """Taken and hit, the goblin keeps going (after_hit): the attack spends
    Wren's Reaction, the goblin's hit points drop once, and the leg walks."""
    yard = _yard()
    document = _combat(yard, yard.goblin, yard.hero, yard.wren)
    result = _adjudicate(
        yard,
        document,
        [_answer(yard, yard.wren), _move(yard.goblin, "E8", after_hit="keep_going")],
        18,
        3,
    )
    attack, moved = result.proposals
    assert attack.reaction is not None
    assert attack.reaction.taken and attack.reaction.move_goes_on is True
    assert attack.reaction.reactor.subject_id == yard.wren.subject_id
    assert moved.creature_move is not None
    assert moved.creature_move.travelled[-1] == "E8"
    [plan] = result.creature_moves
    assert plan.exits == (yard.ref(yard.wren),)


def test_a_hit_the_gamemaster_said_stops_it_lapses_the_leg() -> None:
    yard = _yard()
    document = _combat(yard, yard.goblin, yard.hero, yard.wren)
    result = _adjudicate(
        yard,
        document,
        [_answer(yard, yard.wren), _move(yard.goblin, "E8", after_hit="stop")],
        18,
        3,
    )
    attack, lapsed = result.proposals
    assert attack.reaction is not None and attack.reaction.move_goes_on is False
    assert lapsed.creature_move is None
    assert '"lapsed"' in lapsed.modifiers_json
    # Nothing to stage: the goblin stays where it was hit.
    assert result.creature_moves == ()


def test_a_miss_or_a_declined_answer_lets_it_go() -> None:
    yard = _yard()
    document = _combat(yard, yard.goblin, yard.hero, yard.wren)
    missed = _adjudicate(
        yard,
        document,
        [_answer(yard, yard.wren), _move(yard.goblin, "E8", after_hit="stop")],
        1,
    )
    assert missed.proposals[1].creature_move is not None
    declined = _adjudicate(
        yard, document, [_decline(yard.wren), _move(yard.goblin, "E8")]
    )
    held, moved = declined.proposals
    assert held.reaction is not None and held.reaction.taken is False
    assert held.raw_rolls == ()
    assert moved.creature_move is not None


def test_two_companions_provoked_by_one_exit_each_answer() -> None:
    yard = _yard(ash_at="H7")
    document = _combat(yard, yard.goblin, yard.hero, yard.wren, yard.ash)
    detail = _refused(
        yard,
        document,
        [_answer(yard, yard.wren), _move(yard.goblin, "E8", after_hit="keep_going")],
    )
    assert "ash" in detail
    result = _adjudicate(
        yard,
        document,
        [
            _answer(yard, yard.wren),
            _decline(yard.ash),
            _move(yard.goblin, "E8", after_hit="keep_going"),
        ],
        18,
        3,
    )
    assert result.proposals[2].creature_move is not None
    [plan] = result.creature_moves
    assert set(plan.exits) == {yard.ref(yard.wren), yard.ref(yard.ash)}


@pytest.mark.parametrize(
    ("rolls", "words"),
    [
        # No leg follows the answer.
        (lambda y: [_answer(y, y.wren)], "comes right before the leg"),
        # A second answer by the same companion.
        (
            lambda y: [
                _answer(y, y.wren),
                _decline(y.wren),
                _move(y.goblin, "E8", after_hit="keep_going"),
            ],
            "once",
        ),
        # A taken answer with no after_hit on the leg.
        (lambda y: [_answer(y, y.wren), _move(y.goblin, "E8")], "after_hit"),
        # An answer before a leg that never leaves its reach.
        (
            lambda y: [_answer(y, y.wren), _move(y.goblin, "G9", after_hit="stop")],
            "first step",
        ),
    ],
)
def test_an_answer_out_of_place_is_refused_before_any_die(
    rolls: Any, words: str
) -> None:
    yard = _yard()
    document = _combat(yard, yard.goblin, yard.hero, yard.wren)
    assert words in _refused(yard, document, rolls(yard))


def test_after_a_taken_answer_the_mover_acts_in_a_later_turn() -> None:
    yard = _yard()
    document = _combat(yard, yard.goblin, yard.hero, yard.wren)
    scimitar = {
        "check_label": "The goblin slashes",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": _sref(yard.goblin),
            "entry": "Scimitar",
            "target": _sref(yard.hero),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
        },
    }
    detail = _refused(
        yard,
        document,
        [
            _answer(yard, yard.wren),
            _move(yard.goblin, "E8", after_hit="keep_going"),
            scimitar,
        ],
    )
    assert "later Turn" in detail


# -- the companion's own move ------------------------------------------------


def test_a_companion_moves_on_its_own_sheet() -> None:
    yard = _yard()
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    result = _adjudicate(yard, document, [_move(yard.wren, "H9")])
    [moved] = result.proposals
    assert moved.creature_move is not None
    assert moved.creature_move.mover.kind == "character"
    assert moved.creature_move.mover.subject_id == yard.wren.subject_id
    assert moved.creature_move.travelled == ("H8", "H9")
    assert moved.turn_uses == ()


def _foe(yard: _Yard, *, take: bool = True) -> dict[str, Any]:
    """The goblin's answer to Wren's move leaving its reach."""
    if not take:
        return {
            "check_label": "The goblin lets it go",
            "subsystem_tag": "reaction",
            "visibility": RollVisibility.SHOWN.value,
            "operation": "decline_reaction",
            "subject": _sref(yard.goblin),
            "reaction_to": reactions.offer_for("wren"),
        }
    return {
        "check_label": "The goblin's Opportunity Attack",
        "subsystem_tag": "attack",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "creature_attack",
        "reaction_to": reactions.offer_for("wren"),
        "creature_attack": {
            "attacker": _sref(yard.goblin),
            "entry": "Scimitar",
            "target": _sref(yard.wren),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
        },
    }


def test_a_foe_s_opportunity_attack_on_a_companion_splits_its_move() -> None:
    """Leaving the goblin's reach (H8 by H9 to H10) needs the goblin's answer
    at the edge, named; Disengage takes Wren's action and goes."""
    yard = _yard()
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    detail = _refused(yard, document, [_move(yard.wren, "H9", "H10")])
    assert fixture.GOBLIN in detail and "end this creature_move at H9" in detail
    assert reactions.offer_for("wren") in detail
    result = _adjudicate(
        yard, document, [_move(yard.wren, "H9", "H10", disengage=True)]
    )
    [moved] = result.proposals
    assert [u.key for u in moved.turn_uses] == [ACTION, DISENGAGED]
    assert {u.by.subject_id for u in moved.turn_uses} == {yard.wren.subject_id}


def test_the_foe_s_hit_on_a_companion_and_the_rest_of_its_move() -> None:
    """The goblin's attack resolves once on the GameMaster's dice, spends
    its Reaction, and Wren keeps going (after_hit)."""
    yard = _yard()
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    result = _adjudicate(
        yard,
        document,
        [
            _move(yard.wren, "H9"),
            _foe(yard),
            _move(yard.wren, "H10", after_hit="keep_going"),
        ],
        18,
        3,
    )
    first, struck, rest = result.proposals
    assert struck.reaction is not None and struck.reaction.taken
    assert struck.reaction.reactor.subject_id == yard.goblin.subject_id
    assert struck.reaction.move_goes_on is True
    assert struck.raw_rolls and any(
        e.subject_id == yard.wren.subject_id for e in struck.sheet_effects
    )
    assert rest.creature_move is not None
    assert rest.creature_move.travelled == ("H9", "H10")
    assert result.creature_moves[-1].exits == (yard.ref(yard.goblin),)
    # Its Reaction is spent: it can't answer again in the Turn.
    detail = _refused(
        yard,
        document,
        [
            _move(yard.wren, "H9"),
            _foe(yard),
            _foe(yard),
            _move(yard.wren, "H10", after_hit="keep_going"),
        ],
    )
    assert "Reaction spent" in detail or "once" in detail


def test_a_foe_s_hit_that_stops_the_companion_lapses_its_leg() -> None:
    yard = _yard()
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    result = _adjudicate(
        yard,
        document,
        [
            _move(yard.wren, "H9"),
            _foe(yard),
            _move(yard.wren, "H10", after_hit="stop"),
        ],
        18,
        3,
    )
    _, struck, lapsed = result.proposals
    assert struck.reaction is not None and struck.reaction.move_goes_on is False
    assert lapsed.creature_move is None and '"lapsed"' in lapsed.modifiers_json
    [walked] = result.creature_moves
    assert walked.outcome.travelled[-1] == coords.parse("H9")


def test_a_foe_s_declined_answer_lets_the_companion_go() -> None:
    yard = _yard()
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    result = _adjudicate(
        yard,
        document,
        [_move(yard.wren, "H9"), _foe(yard, take=False), _move(yard.wren, "H10")],
    )
    _, held, moved = result.proposals
    assert held.reaction is not None and held.reaction.taken is False
    assert held.raw_rolls == ()
    assert moved.creature_move is not None


def test_a_bonus_action_disengage_needs_a_typed_grant() -> None:
    """Under C27 no feature types Cunning Action's grant (everyday lane):
    a Bonus Action Dash or Disengage is refused by name."""
    yard = _yard()
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    detail = _refused(
        yard,
        document,
        [_move(yard.wren, "H9", "H10", disengage=True, bonus_action=True)],
    )
    assert "Bonus Action" in detail


def test_a_companion_moves_only_itself_and_names_itself_as_actor() -> None:
    yard = _yard()
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    unnamed = _move(yard.wren, "H9")
    del unnamed["actor"]
    assert _refused(yard, document, [unnamed])
    other = _move(yard.wren, "H9")
    other["creature_move"]["mover"] = _sref(yard.hero)
    assert "moves only itself" in _refused(yard, document, [other])


# -- K-06: the hero's Reaction pauses after the companion's operations -------


def test_the_hero_s_opportunity_attack_pauses_after_the_companion_s_turn() -> None:
    """Wren climbs and ends its turn (an attack on the goblin would leave
    its move to a later Turn); the goblin's turn begins and its move
    leaves the hero's reach at G7 (to H9, still beside Wren). Wren's check
    resolves once, before the pause, and the Sojourner is asked; nothing
    after the move rolls."""
    yard = _yard(hero_at="G7")
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    offer = _club(
        yard.hero, yard.goblin, reaction_to=reactions.offer_for(fixture.GOBLIN)
    )
    del offer["actor"]
    result = _adjudicate(
        yard,
        document,
        [
            {
                "check_label": "Wren climbs the mill wall",
                "subsystem_tag": "climb",
                "visibility": RollVisibility.SHOWN.value,
                "operation": "fixed_dc_check",
                "check_identity": "glossary.climbing/difficult_climb",
                "actor": _sref(yard.wren),
            },
            *_hand_over(yard),
            _move(yard.goblin, "H9", aware_of=[fixture.HERO], after_hit="keep_going"),
            offer,
        ],
        15,
        3,
    )
    start = result.sequence
    assert start is not None
    assert start.pause.decision is not None
    struck, *_ = start.records
    assert struck.raw_rolls
    assert all(not r.raw_rolls for r in start.records[1:])


def _hero_offer(yard: _Yard) -> dict[str, Any]:
    offer = _club(
        yard.hero, yard.goblin, reaction_to=reactions.offer_for(fixture.GOBLIN)
    )
    del offer["actor"]
    return offer


@pytest.mark.parametrize("wren_hits", [True, False])
def test_one_exit_from_the_hero_and_a_companion_answers_each_once(
    wren_hits: bool,
) -> None:
    """The goblin steps G8 to F8, leaving the hero (H7) and Wren (H8) at
    once. The GameMaster answers for Wren before the leg; then the hero is
    asked. A hit the GameMaster said stops the goblin lapses the leg, so the
    hero is never asked; a miss keeps the leg and the hero's pause."""
    yard = _yard(hero_at="H7")
    document = _combat(yard, yard.goblin, yard.hero, yard.wren)
    result = _adjudicate(
        yard,
        document,
        [
            _answer(yard, yard.wren),
            _move(yard.goblin, "F8", aware_of=[fixture.HERO], after_hit="stop"),
            _hero_offer(yard),
        ],
        *((18, 3) if wren_hits else (2,)),
    )
    struck = result.proposals[0]
    assert struck.reaction is not None and struck.reaction.taken
    assert struck.reaction.reactor.subject_id == yard.wren.subject_id
    if wren_hits:
        assert result.sequence is None or result.sequence.pause.decision is None
        assert result.creature_moves == ()
        offered = result.proposals[2]
        assert '"lapsed"' in offered.modifiers_json and offered.raw_rolls == ()
        assert offered.reaction is None or not offered.reaction.taken
    else:
        start = result.sequence
        assert start is not None and start.pause.decision is not None
        assert start.records[0].raw_rolls  # Wren's die, rolled once, before
        assert all(not r.raw_rolls for r in start.records[2:])


def test_a_mover_the_companion_s_turn_can_change_moves_in_a_later_turn() -> None:
    """Wren's own attack on the goblin (no answer to a move) keeps the guard:
    the goblin's move in the same Turn was priced before it, so it is refused
    before any die rather than walked on a stale price."""
    yard = _yard(hero_at="G7")
    document = _combat(yard, yard.wren, yard.goblin, yard.hero)
    offer = _club(
        yard.hero, yard.goblin, reaction_to=reactions.offer_for(fixture.GOBLIN)
    )
    del offer["actor"]
    detail = _refused(
        yard,
        document,
        [
            _club(yard.wren, yard.goblin),
            *_hand_over(yard),
            _move(yard.goblin, "H9", aware_of=[fixture.HERO], after_hit="keep_going"),
            offer,
        ],
    )
    assert "earlier operation of this turn can change" in detail


def _hand_over(yard: _Yard) -> list[dict[str, Any]]:
    """Wren's turn ends and the goblin's begins."""
    end = {
        "check_label": "Wren's turn ends",
        "subsystem_tag": "turn",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "end_turn",
        "actor": _sref(yard.wren),
        "subject": _sref(yard.wren),
    }
    begin = {
        "check_label": "The goblin's turn",
        "subsystem_tag": "turn",
        "visibility": RollVisibility.SHOWN.value,
        "operation": "begin_turn",
        "subject": _sref(yard.goblin),
    }
    return [end, begin]
