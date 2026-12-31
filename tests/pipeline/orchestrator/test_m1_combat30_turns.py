"""CRD Issue 15d (#231 M1, combat30): the 23 December residual combat holds
on ordinary delivered Turns, through the orchestrator and the real
adjudication pass on the selected release (C29).

Each held case fails the Turn closed before any die, with nothing written,
beside a control that plays the same route:

* Improved Critical (``classes.md``:4793): typed on C29, a Champion 3's
  Club attack plays with Critical Hits from 19; held where untyped (C27).
  A Fighter 2's plays.
* The Invisible Stalker's standing Invisible (``monsters-A-Z.md``:10103):
  with sight typed (``vision.typed``), a Club on it plays at Disadvantage;
  held where it is untyped (C27). The Club on a goblin plays.
* The Rakshasa's qualified Piercing Vulnerability (:13787, qualifiers
  unread): a Dagger on it; a Club on it plays.
* Legendary Resistance (``monsters-A-Z.md``:75; its post-die GameMaster
  choice has no route): a Topple the Unicorn can fail; a goblin's plays.
* Exhaustion's D20 Test reduction (``rules-glossary.md``:780) executes on a
  delivered attack: audited at -2 per level, absent unexhausted.
* An unmade Weapon Mastery pick that could cover the weapon of an offered
  Opportunity Attack or Retaliation: refused before the move is staged or
  spent (Opportunity Attack) and before the triggering Bite's die
  (Retaliation); a covered weapon plays.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from afterworlds.mapper import fixture
from afterworlds.models.dnd5e_state import RecordChoice
from afterworlds.models.enums import RollVisibility
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import martial, vision
from afterworlds.pipeline.rpg.hide import INVISIBLE_ATTACKS
from tests.pipeline.orchestrator import test_character_reaction_turn as oa
from tests.pipeline.orchestrator import test_retaliation_turn as rt
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_creature_move_turn import _move
from tests.pipeline.orchestrator.test_m1_contributor_turns import (
    _club_attack,
    _faces,
    _me,
    _read,
    _story,
)
from tests.pipeline.orchestrator.test_rage_turn import _edge
from tests.pipeline.orchestrator.test_relentless_fall_turn import _stored
from tests.pipeline.orchestrator.test_retaliation_turn import (  # noqa: F401
    rolled,
    world,
)
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_weapon_attacks import CLUB, DAGGER, _creature, _wielded

STALKER = "monsters.invisible_stalker.invisible_stalker"
RAKSHASA = "monsters.rakshasa.rakshasa"
FIGHTER_2 = {"cls": "classes.fighter", "level": 2}
CHAMPION_3 = {"cls": "classes.fighter", "level": 3, "sub": "classes.fighter.champion"}


def _attack_turn(rig: spatial._Rig, adjudication: Any, foe: Any) -> Any:
    swing = _club_attack(foe)
    # #231 M2 AC3: on the map a Champion's attack names Remarkable Athlete's
    # move or declines it in advance; these Turns decline it (a non-holder's
    # decline is ignored).
    swing = {
        **swing,
        "weapon_attack": {**swing["weapon_attack"], "athlete_move": False},
    }
    adjudication.rolls = [_edge("begin_turn", _me(rig)), swing]
    adjudication.raised.clear()
    return rig.turn("I swing my club.")


def _untyped(monkeypatch: pytest.MonkeyPatch, names: str) -> None:
    """A release that leaves the case's rule untyped: Improved Critical's
    lowered threshold, or light, obscurement and the senses (C27)."""
    if names == "improved_critical":
        monkeypatch.setattr(martial, "improved_critical_typed", lambda index: False)
    elif names == "invisible":
        monkeypatch.setattr(vision, "typed", lambda index: False)


@pytest.mark.parametrize(
    ("spec", "foe", "critical_from", "invisible"),
    [
        pytest.param(CHAMPION_3, None, 19, False, id="improved-critical"),
        pytest.param(FIGHTER_2, STALKER, None, True, id="invisible-stalker"),
    ],
)
def test_a_typed_case_plays_on_the_selected_release(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    spec: dict[str, Any],
    foe: str | None,
    critical_from: int | None,
    invisible: bool,
) -> None:
    """On the selected release (C29) a Champion 3's Club scores a Critical Hit
    from 19 (Improved Critical, ``classes.md``:4793), and the Invisible
    Stalker's standing Invisible gives a Fighter who can't see it
    Disadvantage (``glossary.invisible``). A miss on 2s, so nothing unstored
    is written; the held negatives are below."""
    _faces(monkeypatch, {"d20": 2})
    target = None if foe is None else _creature(foe, hp=104)
    rig, adjudication, goblin = _story(session_factory, monkeypatch, spec, target)
    try:
        result = _attack_turn(rig, adjudication, goblin)
        assert adjudication.raised == [], result.pipeline_error_summary
        assert result.disposition is PipelineDisposition.DELIVERED
        [attack] = [
            json.loads(r.modifiers_json)
            for r in spatial._audit_rows(rig)
            if json.loads(r.modifiers_json).get("operation") == "weapon_attack"
        ]
        assert attack["hit"] is False
        assert attack.get("critical_from") == critical_from
        assert (INVISIBLE_ATTACKS in attack["disadvantage_sources"]) is invisible
    finally:
        rig.orch.close()


@pytest.mark.parametrize(
    ("spec", "foe", "weapon", "names"),
    [
        # Typed on the selected release (above); held where untyped.
        pytest.param(
            CHAMPION_3, None, CLUB, "improved_critical", id="improved-critical"
        ),
        pytest.param(FIGHTER_2, STALKER, CLUB, "invisible", id="invisible-stalker"),
        # Its Piercing Vulnerability's typed qualifiers (a weapon wielded under
        # Bless, monsters-A-Z.md:13787) are unread: an over-hold, still held.
        pytest.param(
            FIGHTER_2, RAKSHASA, DAGGER, "conditional defense", id="rakshasa-piercing"
        ),
    ],
)
def test_a_held_attack_fails_the_turn_closed_before_any_die(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    spec: dict[str, Any],
    foe: str | None,
    weapon: Any,
    names: str,
) -> None:
    """Shown, the player is told what holds it (redacted where it would name
    a stat block); hidden, only the refusal's kind (#231 AC6). No die, sheet
    revision, audit row or encounter. Improved Critical and the stalker's
    Invisible are held only where the release leaves them untyped."""
    _untyped(monkeypatch, names)
    target = None if foe is None else _creature(foe, hp=104)
    rig, adjudication, goblin = _story(session_factory, monkeypatch, spec, target)
    adjudication.items = (weapon,)
    try:
        before = _stored(rig).stored.revision
        told: dict[RollVisibility, str] = {}
        for visibility in (RollVisibility.SHOWN, RollVisibility.HIDDEN):
            adjudication.rolls = [
                _edge("begin_turn", _me(rig)),
                _club_attack(goblin, weapon) | {"visibility": visibility.value},
            ]
            adjudication.raised.clear()
            result = rig.turn("I swing my club.")
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            told[visibility] = str(result.pipeline_error_summary)
            [exc] = adjudication.raised
            assert names in str(exc.__cause__ or exc)
            assert adjudication.dice is not None
            assert adjudication.dice.roll.call_args_list == []
            assert _stored(rig).stored.revision == before
            assert spatial._audit_rows(rig) == []
            assert _read(rig.session_factory, rig.story_id).document.encounter is None
        if foe == RAKSHASA:
            # A detail naming a creature's stat block is redacted for the
            # party even when shown (``disclosure``); the cause keeps it.
            assert "can't be resolved here yet" in told[RollVisibility.SHOWN]
        else:
            assert names in told[RollVisibility.SHOWN]
        assert names not in told[RollVisibility.HIDDEN]
    finally:
        rig.orch.close()


@pytest.mark.parametrize("foe", [None, RAKSHASA], ids=["goblin", "rakshasa"])
def test_a_fighter_2_club_rolls(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, foe: str | None
) -> None:
    """Controls: below the subclass, against a seen target, the same
    delivered Club rolls (a miss, so nothing unstored is committed); on the
    Rakshasa, Bludgeoning, which its Vulnerability cannot cover."""
    _faces(monkeypatch, {"d20": 2})
    target = None if foe is None else _creature(foe, hp=221)
    rig, adjudication, goblin = _story(session_factory, monkeypatch, FIGHTER_2, target)
    try:
        result = _attack_turn(rig, adjudication, goblin)
        assert adjudication.raised == [], result.pipeline_error_summary
        assert result.disposition is PipelineDisposition.DELIVERED
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list != []
    finally:
        rig.orch.close()


@pytest.mark.parametrize("level", [0, 1, 2])
def test_exhaustion_reduces_a_delivered_attack_roll(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, level: int
) -> None:
    """The same natural 2, audited with -2 per Exhaustion level; unexhausted,
    no exhaustion term at all."""
    _faces(monkeypatch, {"d20": 2})
    spec = dict(FIGHTER_2)
    if level:
        spec["conditions"] = [["exhaustion", level]]
    rig, adjudication, goblin = _story(session_factory, monkeypatch, spec)
    try:
        result = _attack_turn(rig, adjudication, goblin)
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        [attack] = [
            json.loads(r.modifiers_json)
            for r in spatial._audit_rows(rig)
            if json.loads(r.modifiers_json).get("operation") == "weapon_attack"
        ]
        breakdown = attack["breakdown"]
        if level:
            assert breakdown["exhaustion"] == -2 * level
        else:
            assert "exhaustion" not in breakdown
    finally:
        rig.orch.close()


def _fighter_1(*masteries: str) -> dict[str, Any]:
    """Fighter 1 choosing exactly *masteries* of its 3 kinds."""
    return {
        "cls": "classes.fighter",
        "level": 1,
        "masteries": [f"equipment.weapons.{k}" for k in masteries],
    }


STAFF = _wielded("equipment.weapons.quarterstaff")


@pytest.mark.parametrize(
    ("template", "held"),
    [
        # Con save +2: a die can fail any Topple DC (8 + Str + 2 >= 4).
        pytest.param("monsters.unicorn.unicorn", True, id="legendary-resistance"),
        pytest.param("monsters.goblins.goblin_warrior", False, id="non-holder"),
    ],
)
def test_a_delivered_topple_and_legendary_resistance(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, template: str, held: bool
) -> None:
    """A Quarterstaff Topple (its mastery chosen) on a Legendary Resistance
    holder a die can make fail fails the Turn closed before any die, naming
    it; on a goblin the same Turn rolls (a miss: nothing unstored commits)."""
    _faces(monkeypatch, {"d20": 2})
    foe = _creature(template, hp=67)
    rig, adjudication, _ = _story(
        session_factory, monkeypatch, _fighter_1("quarterstaff"), foe
    )
    adjudication.items = (STAFF,)
    try:
        topple = _club_attack(foe, STAFF)
        topple["weapon_attack"]["mastery"] = True
        adjudication.rolls = [_edge("begin_turn", _me(rig)), topple]
        result = rig.turn("I sweep its legs.")
        if not held:
            assert adjudication.raised == [], result.pipeline_error_summary
            assert adjudication.dice is not None
            assert adjudication.dice.roll.call_args_list != []
            return
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        [exc] = adjudication.raised
        assert "Legendary Resistance" in str(exc.__cause__ or exc)
        assert adjudication.dice is not None
        assert adjudication.dice.roll.call_args_list == []
        assert spatial._audit_rows(rig) == []
    finally:
        rig.orch.close()


# ---------------------------------------------------------------------------
# An offered Reaction attack with a weapon an unmade pick could cover
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("masteries", "plays"),
    [
        pytest.param(("dagger",), False, id="club-uncovered"),
        pytest.param(("club",), True, id="club-covered"),
    ],
)
def test_an_opportunity_attack_with_an_uncovered_weapon(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    masteries: tuple[str, ...],
    plays: bool,
) -> None:
    """The goblin walks out of the Fighter's reach and the GameMaster offers
    the Club Opportunity Attack. An unmade pick that could take the Club
    refuses the announce Turn before the move is staged or spent; chosen,
    the Turn delivers its question."""
    fighter = _character(_fighter_1(*masteries))
    monkeypatch.setattr(oa, "srd_character", lambda: fighter)
    rig, adjudication, sequences, goblin = oa._setup(session_factory, monkeypatch)
    try:
        maps, spent = rig.revisions(), oa._spent(rig, goblin)
        adjudication.rolls = [
            _move(
                goblin, *oa.PAST_KAEL, aware_of=[fixture.HERO], after_hit="keep_going"
            ),
            oa._offer(rig, goblin),
        ]
        result = rig.turn("I watch the goblin, club raised.")
        if plays:
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            assert sequences.started is not None  # the player's question
            return
        assert result.disposition is PipelineDisposition.PIPELINE_ERROR
        summary = str(result.pipeline_error_summary)
        assert "has not chosen" in summary and "equipment.weapons.club" in summary
        assert sequences.started is None and sequences.checkpoints == []
        assert rig.revisions() == maps
        assert oa._spent(rig, goblin) == spent
        assert spatial._audit_rows(rig) == []
    finally:
        rig.orch.close()


@pytest.fixture()
def uncovered(monkeypatch: pytest.MonkeyPatch) -> None:
    """The Berserker records one Weapon Mastery kind (Greataxe), leaving
    picks unmade that could take its Club. Requested before ``world``."""
    real = rt.legal_character

    def partial(*args: Any, **kwargs: Any) -> Any:
        state = real(*args, **kwargs)
        greataxe = (RecordChoice(record_key="equipment.weapons.greataxe"),)
        choices = tuple(
            (
                c.model_copy(update={"selected": greataxe})
                if c.source.record_key.endswith(".weapon_mastery")
                else c
            )
            for c in state.choices or ()
        )
        return state.model_copy(update={"choices": choices})

    monkeypatch.setattr(rt, "legal_character", partial)


def test_a_retaliation_with_an_uncovered_weapon_refuses_before_the_bite(
    uncovered: None,
    world: rt._World,  # noqa: F811
    rolled: list[str],  # noqa: F811
) -> None:
    """The wolf's Bite and the offered Club Retaliation: the unmade pick
    refuses the Turn before the Bite's die, nothing landing or spent. The
    covered Club's Turn is ``test_retaliation_turn``'s."""
    before = world.hp()
    world.adjudication.rolls = [
        rt._edge("begin_turn", world.wolf),
        rt._bite(world, "shown"),
        *rt._offers(world),
        rt._edge("end_turn", world.wolf),
    ]
    result = world.rig.turn("I brace as the wolf lunges.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    summary = str(result.pipeline_error_summary)
    assert "has not chosen" in summary and "equipment.weapons.club" in summary
    assert rolled == []
    assert world.hp() == before and world.wolf_hp() == 40
    assert world.spent() is False
    assert spatial._audit_rows(world.rig) == []
