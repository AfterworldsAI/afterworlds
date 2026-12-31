"""CRD Issue 15d (#231 M2 AC3): Remarkable Athlete's move after a Critical
Hit (``classes.md``:4799), reachable now that Improved Critical's 19 scores
one: "immediately after you score a Critical Hit, you can move up to half
your Speed without provoking Opportunity Attacks".

The attack side: a Champion 3's weapon or Unarmed Strike Critical Hit (a 19
or a natural 20) offers the stated move and records the choice; an 18, a
miss and a non-holder offer nothing; with nothing stated the record still
names the move as not offered. Every misuse refuses before any die. The
mapped move's planning (:mod:`.withdraw`) is checked here on a stand-in
planner; the delivered Turns are ``test_m2_remarkable_athlete_turn``.

Positive cases run on the selected release (C29) as recorded; the untyped
case strips the move's fact explicitly. Nothing here is acceptance.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from afterworlds.models.dnd5e_state import ConditionInstance
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import (
    HandFacts,
    RollProposal,
    SubjectRef,
    WeaponAttackSelection,
)
from afterworlds.pipeline.rpg import athlete, withdraw
from afterworlds.pipeline.rpg.capability import RefusalKind
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_m2_martial import (
    Script,
    _fighter,
    _on,
    _refusal,
    _resolve,
    _swing,
    _turn,
    _wolf,
)
from tests.pipeline.rpg.test_rage import selected_index

ATHLETE = (athlete.REMARKABLE_ATHLETE, "remarkable_athlete")


@pytest.fixture(scope="module")
def selected() -> Any:
    return selected_index()


def _moveless(index: Any) -> Any:
    """Explicit mutation for the negative case: *index* with only the move's
    ``half_speed_unprovoked_move`` fact removed; its gain and its Advantage
    facts stay, so the Champion still holds the feature."""
    import dataclasses

    from afterworlds.ingestion.mechanical.representation import (
        HalfSpeedUnprovokedMoveFact,
    )

    records = dict(index.records)
    record = records[ATHLETE[0]]
    records[ATHLETE[0]] = dataclasses.replace(
        record,
        components=tuple(
            dataclasses.replace(
                c,
                facts=tuple(
                    f
                    for f in c.facts
                    if not isinstance(f.fact, HalfSpeedUnprovokedMoveFact)
                ),
            )
            for c in record.components
        ),
    )
    return dataclasses.replace(index, records=records)


def _taken(record: Any) -> Any:
    return json.loads(record.modifiers_json).get(athlete.KEY)


def _punch(attacker: Any, target: Any, **facts: Any) -> RollProposal:
    """An Unarmed Strike's Damage option at *target* within reach."""
    return RollProposal(
        check_label="Unarmed Strike",
        subsystem_tag="attack",
        visibility=RollVisibility.SHOWN,
        operation="weapon_attack",
        weapon_attack=WeaponAttackSelection(
            weapon_item_id=None,
            unarmed_strike="damage_option",
            target=SubjectRef(kind="creature", subject_id=target.subject_id),
            range="within_reach",
            cover="none",
            attacker_light="bright",
            target_light="bright",
            hands=HandFacts(held=(), free_hands=2),
            **facts,
        ),
    )


def _no_die(call: Any) -> Any:
    dice = MagicMock()
    refused = _refusal(lambda: call(dice))
    dice.roll.assert_not_called()
    return refused


def _with(proposal: RollProposal, **update: Any) -> RollProposal:
    assert proposal.weapon_attack is not None
    sel = proposal.weapon_attack.model_copy(update=update)
    return proposal.model_copy(update={"weapon_attack": sel})


def test_the_move_is_typed_after_a_critical_hit_on_the_selected_release(
    selected: Any,
) -> None:
    authority = athlete.typed(selected)
    assert authority is not None
    assert list(authority) == [f"feature:{athlete.REMARKABLE_ATHLETE}"]
    assert athlete.typed(_moveless(selected)) is None


# -- a Critical Hit offers it; the choice is the attacker's ------------------


@pytest.mark.parametrize("answer", [athlete.MOVE, athlete.STAY])
@pytest.mark.parametrize(
    ("made_with", "faces"),
    [
        # Improved Critical's 19 with a weapon: the Club's die doubled.
        ("weapon", [19, 2, 3]),
        ("weapon", [20, 2, 3]),  # a natural 20 is one too
        # The Unarmed Strike's 19: a flat amount, no die to double.
        ("unarmed_strike", [19]),
    ],
)
def test_a_critical_hit_offers_the_stated_move_and_records_the_choice(
    selected: Any, made_with: str, faces: list[int], answer: str
) -> None:
    champion, wolf = _fighter(3, selected), _wolf()
    route = {"athlete_route": ("B4",)}
    swing = (
        _swing(champion, wolf, **route)
        if made_with == "weapon"
        else _punch(champion, wolf, **route)
    )
    dice = Script(faces, [answer])
    record = _resolve(champion, wolf, swing, dice)
    assert record.outcome == "critical_success"
    [asked] = dice.asked
    assert asked.decider == ("character", str(champion.subject_id))
    assert [o.option_id for o in asked.options] == [athlete.MOVE, athlete.STAY]
    assert asked.source_refs == (athlete.WHERE,) and "to B4" in asked.prompt
    moved = answer == athlete.MOVE
    assert _taken(record) == {
        "offered": True,
        "result": "moved" if moved else "stayed",
        "by": "asked",
        "to": "B4",
    }
    assert withdraw.withdrew(record) is moved  # staged only when it moved
    assert json.loads(record.modifiers_json)["critical_from"] == 19


@pytest.mark.parametrize("faces", [[18, 2], [2]])
def test_an_ordinary_hit_or_a_miss_offers_nothing(
    selected: Any, faces: list[int]
) -> None:
    champion, wolf = _fighter(3, selected), _wolf()
    dice = Script(faces, [athlete.MOVE])
    record = _resolve(
        champion, wolf, _swing(champion, wolf, athlete_route=("B4",)), dice
    )
    assert record.outcome in ("success", "failure")
    assert dice.asked == [] and _taken(record) is None
    assert not withdraw.withdrew(record)


@pytest.mark.parametrize("answer", [athlete.MOVE, athlete.STAY])
def test_off_the_map_an_unstated_move_is_still_offered_at_the_critical_hit(
    selected: Any, answer: str
) -> None:
    """A provider that leaves the move out loses nothing: off the map the
    Critical Hit offers it all the same, and the player chooses then."""
    champion, wolf = _legal_champion(selected), _wolf()
    dice = Script([19, 2, 3], [answer])
    record = _resolve(champion, wolf, _swing(champion, wolf), dice)
    [asked] = dice.asked
    assert [o.option_id for o in asked.options] == [athlete.MOVE, athlete.STAY]
    assert _taken(record) == {
        "offered": True,
        "result": "moved" if answer == athlete.MOVE else "stayed",
        "by": "asked",
        "off_map": True,
        "up_to_ft": _half_walk(champion),
        "stated": False,
    }
    assert not withdraw.withdrew(record)


def test_a_move_declined_in_advance_is_not_asked_and_named(selected: Any) -> None:
    champion, wolf = _legal_champion(selected), _wolf()
    dice = Script([19, 2, 3], [athlete.MOVE])
    record = _resolve(champion, wolf, _swing(champion, wolf, athlete_move=False), dice)
    assert dice.asked == []
    assert _taken(record) == {"offered": False, "reason": "declined"}


@pytest.mark.parametrize(
    ("hidden", "reason"), [(False, "no_half_speed"), (True, "hidden")]
)
def test_an_unstated_move_that_cant_be_offered_names_why(
    selected: Any, hidden: bool, reason: str
) -> None:
    """``_fighter``'s Speed is unvalidated (no half Speed to price), and a
    hidden attack's move would reveal it: each recorded by name."""
    champion = _fighter(3, selected) if not hidden else _legal_champion(selected)
    wolf = _wolf()
    swing = _swing(champion, wolf)
    if hidden:
        swing = swing.model_copy(update={"visibility": RollVisibility.HIDDEN})
    dice = Script([19, 2, 3], [athlete.MOVE])
    record = _resolve(champion, wolf, swing, dice)
    assert dice.asked == []
    assert _taken(record) == {"offered": False, "reason": reason}


def test_with_no_answer_nothing_is_forced(selected: Any) -> None:
    champion, wolf = _fighter(3, selected), _wolf()
    dice = Script([19, 2, 3])  # its decision source answers nothing
    record = _resolve(
        champion, wolf, _swing(champion, wolf, athlete_route=("B4",)), dice
    )
    assert _taken(record) == {
        "offered": True,
        "result": "stayed",
        "by": "not_asked",
        "to": "B4",
    }
    assert not withdraw.withdrew(record)


def _legal_champion(index: Any) -> Any:
    """A legal Champion 3 as built, its species and Speed its own (the
    ``_fighter`` helper's species override leaves its Speed unvalidated)."""
    return _on(
        _character(
            {
                "cls": "classes.fighter",
                "level": 3,
                "sub": "classes.fighter.champion",
                "items": ["equipment.weapons.club"],
            }
        ),
        index,
    )


def _half_walk(character: Any) -> int:
    [walk] = [
        s.feet
        for s in character.stored.state.speeds
        if getattr(s.mode, "value", s.mode) == "walk"
    ]
    return int(walk) // 2


def test_off_the_map_the_move_is_half_the_sheets_speed_and_stages_nothing(
    selected: Any,
) -> None:
    """Up to half the sheet's Speed, where to narrated by the GameMaster."""
    champion, wolf = _legal_champion(selected), _wolf()
    half = _half_walk(champion)
    assert half > 0
    dice = Script([19, 2, 3], [athlete.MOVE])
    record = _resolve(champion, wolf, _swing(champion, wolf, athlete_move=True), dice)
    [asked] = dice.asked
    assert f"up to {half} feet" in asked.prompt
    assert _taken(record) == {
        "offered": True,
        "result": "moved",
        "by": "asked",
        "off_map": True,
        "up_to_ft": half,
    }
    assert not withdraw.withdrew(record)  # no token to move


def test_a_speed_the_sheet_cannot_validate_refuses_the_off_map_move(
    selected: Any,
) -> None:
    """``_fighter`` records Human over the built species: a Speed the move
    can't price from the sheet is not guessed; refused before any die."""
    champion, wolf = _fighter(3, selected), _wolf()
    refused = _no_die(
        lambda dice: _resolve(
            champion, wolf, _swing(champion, wolf, athlete_move=True), dice
        )
    )
    assert refused.kind is RefusalKind.MISSING_STATE


def test_a_non_champion_gains_nothing_and_its_record_is_unchanged(
    selected: Any,
) -> None:
    fighter, wolf = _fighter(2, selected), _wolf()
    record = _resolve(fighter, wolf, _swing(fighter, wolf), Script([20, 2, 3]))
    assert record.outcome == "critical_success" and _taken(record) is None


# -- refused before any die ---------------------------------------------------


def test_a_non_holders_statement_is_refused_before_any_die(selected: Any) -> None:
    fighter, wolf = _fighter(2, selected), _wolf()
    refused = _no_die(
        lambda dice: _resolve(
            fighter, wolf, _swing(fighter, wolf, athlete_route=("B4",)), dice
        )
    )
    assert refused.kind is RefusalKind.INVALID_SELECTION
    assert "this one has not" in refused.detail


def test_an_untyped_move_holds_every_champion_attack_before_any_die(
    selected: Any,
) -> None:
    """Any attack could score a Critical Hit: untyped, the move would be
    omitted silently, so the attack is held (Improved Critical's old hold)."""
    champion, wolf = _fighter(3, _moveless(selected)), _wolf()
    refused = _no_die(
        lambda dice: _resolve(champion, wolf, _swing(champion, wolf), dice)
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert athlete.WHERE in refused.detail


def test_a_hidden_attacks_statement_is_refused_before_any_die(selected: Any) -> None:
    champion, wolf = _fighter(3, selected), _wolf()
    hidden = _swing(champion, wolf, athlete_move=True).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    refused = _no_die(lambda dice: _resolve(champion, wolf, hidden, dice))
    assert "reveal" in refused.detail


@pytest.mark.parametrize(
    ("update", "found"),
    [
        ({"reaction_to": "offer:x"}, "Reaction"),
        ({"unarmed": "grapple_option"}, "Grapple or Shove"),
        ({"unarmed": "shove_option"}, "Grapple or Shove"),
        ({"withdraw_route": ("C4",)}, "not both"),
    ],
)
def test_misuses_are_refused_by_name(
    selected: Any, update: dict[str, Any], found: str
) -> None:
    champion, wolf = _fighter(3, selected), _wolf()
    proposal = _swing(champion, wolf, athlete_route=("B4",))
    if "reaction_to" in update:
        proposal = proposal.model_copy(update=update)
    elif "unarmed" in update:
        proposal = _with(
            _punch(champion, wolf, athlete_route=("B4",)),
            unarmed_strike=update["unarmed"],
        )
    else:
        proposal = _with(proposal, **update)
    refused = _refusal(lambda: athlete.prepare(proposal, champion))
    assert found in refused.detail


def test_a_reactions_critical_hit_names_why_it_is_not_offered(selected: Any) -> None:
    champion, wolf = _fighter(3, selected), _wolf()
    reacting = _swing(champion, wolf).model_copy(update={"reaction_to": "offer:x"})
    plan = athlete.prepare(reacting, champion)
    assert athlete.outcome(plan, Script([]), champion) == {
        "offered": False,
        "reason": "reaction",
    }


def test_both_statements_at_once_are_invalid() -> None:
    with pytest.raises(ValidationError, match="not both"):
        WeaponAttackSelection.model_validate(
            {
                "weapon_item_id": None,
                "unarmed_strike": "damage_option",
                "target": {"kind": "creature", "subject_id": str(_wolf().subject_id)},
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "athlete_route": ["B4"],
                "athlete_move": True,
            }
        )


def test_a_restrained_champion_has_no_half_speed_to_move_off_the_map(
    selected: Any,
) -> None:
    from dataclasses import replace

    champion, wolf = _legal_champion(selected), _wolf()
    held = ConditionInstance(
        instance_id="r1", condition="restrained", visibility=ConditionVisibility.VISIBLE
    )
    state = champion.stored.state.model_copy(update={"conditions": (held,)})
    restrained = replace(champion, stored=replace(champion.stored, state=state))
    refused = _refusal(
        lambda: athlete.prepare(_swing(restrained, wolf, athlete_move=True), restrained)
    )
    assert "Speed is 0" in refused.detail


# -- the mapped move's plan (:mod:`.withdraw`) --------------------------------


@dataclass(frozen=True)
class _Outcome:
    source: str


@dataclass(frozen=True)
class _Planned:
    outcome: _Outcome
    pause: Any = None
    exits: tuple[Any, ...] = ()
    triggers: tuple[Any, ...] = ()


@dataclass
class _Planner:
    """The Turn's creature planner, as :func:`.withdraw.plan` calls it."""

    base: Any = "scene"
    calls: list[dict[str, Any]] = field(default_factory=list)

    def __call__(
        self, selection: Any, mover: Any, spent: int, *a: Any, **kw: Any
    ) -> Any:
        self.calls.append({"route": selection.route, "spent": spent, **kw})
        return _Planned(_Outcome("withdraw"))


def _plan_turn(proposal: RollProposal, mover: Any, planner: Any) -> Any:
    return withdraw.plan_turn(
        [proposal],
        0,
        {0: mover},
        planner,
        {},
        _turn(mover),
        hero_paused=False,
        pushes=False,
    )


def test_a_stated_route_is_planned_as_the_half_speed_unprovoked_move(
    selected: Any,
) -> None:
    champion, wolf = _fighter(3, selected), _wolf()
    planner = _Planner()
    planned = _plan_turn(
        _swing(champion, wolf, athlete_route=("B4",)), champion, planner
    )
    # Withdraw's budget: half Speed, none of the turn's movement, no
    # Opportunity Attack; the Writer's fact names the feature.
    assert planner.calls == [{"route": ("B4",), "spent": 0, "withdraw": True}]
    assert planned[0].outcome.source == withdraw.ATHLETE_SOURCE


def test_the_map_decides_which_statement_is_right(selected: Any) -> None:
    champion, wolf = _fighter(3, selected), _wolf()
    off_map = _swing(champion, wolf, athlete_move=True)
    refused = _refusal(lambda: _plan_turn(off_map, champion, _Planner()))
    assert "athlete_route" in refused.detail
    assert _plan_turn(off_map, champion, None) == {}  # no map: narrated
    routed = _swing(champion, wolf, athlete_route=("B4",))
    refused = _refusal(lambda: _plan_turn(routed, champion, None))
    assert "Remarkable Athlete's move" in refused.detail and "no map" in refused.detail


def _plan_all(proposals: list[RollProposal], mover: Any, planner: Any) -> Any:
    return withdraw.plan_turn(
        proposals,
        0,
        dict.fromkeys(range(len(proposals)), mover),
        planner,
        {},
        _turn(mover),
        hero_paused=False,
        pushes=False,
    )


def test_on_a_map_an_unnamed_move_is_refused_and_a_decline_is_not(
    selected: Any,
) -> None:
    """The provider's omission on a map would lose the move (its squares
    can't be named after the die): refused before any die, naming both ways
    out. A declined move, or a holder with no half Speed, plans nothing."""
    champion, wolf = _legal_champion(selected), _wolf()
    refused = _refusal(lambda: _plan_turn(_swing(champion, wolf), champion, _Planner()))
    assert refused.kind is RefusalKind.INVALID_SELECTION
    assert "athlete_route" in refused.detail and "athlete_move false" in refused.detail
    declined = _swing(champion, wolf, athlete_move=False)
    assert _plan_turn(declined, champion, _Planner()) == {}
    unpriced = _fighter(3, selected)  # no half Speed to offer
    assert _plan_turn(_swing(unpriced, wolf), unpriced, _Planner()) == {}
    assert _plan_turn(_swing(champion, wolf), champion, None) == {}  # no map


def test_extra_attack_splits_so_only_the_last_attack_names_squares(
    selected: Any,
) -> None:
    """Fighter 5's two attacks: the earlier one declines (or goes alone in its
    own Turn) and the last names the squares; squares on the earlier one, or
    an unnamed earlier one, are refused before any die, saying so."""
    champion, wolf = _legal_champion(selected), _wolf()
    routed = _swing(champion, wolf, athlete_route=("B4",))
    planner = _Planner()
    planned = _plan_all(
        [_swing(champion, wolf, athlete_move=False), routed], champion, planner
    )
    assert list(planned) == [1] and planner.calls[0]["route"] == ("B4",)
    first = _refusal(lambda: _plan_all([routed, routed], champion, _Planner()))
    assert "Extra Attack's next attack, in the next Turn" in first.detail
    unnamed = _refusal(
        lambda: _plan_all([_swing(champion, wolf), routed], champion, _Planner())
    )
    assert "moves to the next Turn" in unnamed.detail


# -- Tactical Shift: the same move after Second Wind (classes.md:4757) --------


def _shifter(index: Any, level: int = 5) -> Any:
    """A Fighter *level* (Tactical Shift from 5), hurt, Speed its own."""
    from afterworlds.ingestion.mechanical.representation import DieSize
    from tests.rpg_characters import srd_character
    from tests.services.dnd5e_state.builders import legal_character, real_index

    state = legal_character(
        real_index(),
        "classes.fighter",
        level,
        subclass="classes.fighter.champion",
        hit_die=DieSize.D10,
    )
    hp = state.hit_points
    assert hp is not None
    state = state.model_copy(
        update={"hit_points": hp.model_copy(update={"current": 3, "maximum": 40})}
    )
    return srd_character(state, index=index)


def _wind(**fields: Any) -> RollProposal:
    return RollProposal(
        check_label="Second Wind",
        subsystem_tag="healing",
        visibility=fields.pop("visibility", RollVisibility.SHOWN),
        operation="second_wind",
        **fields,
    )


def _shift(record_json: str) -> Any:
    return json.loads(record_json).get(athlete.TACTICAL_SHIFT.key)


def test_tactical_shift_is_typed_after_second_wind_on_the_selected_release(
    selected: Any,
) -> None:
    authority = athlete.typed(selected, athlete.TACTICAL_SHIFT)
    assert list(authority or ()) == [f"feature:{athlete.TACTICAL_SHIFT.record}"]


@pytest.mark.parametrize("answer", ["tactical_move", "tactical_stay"])
def test_second_wind_offers_tactical_shift_after_the_healing(
    selected: Any, answer: str
) -> None:
    """Off the map, stated or not: asked after the healing roll, the player's
    choice recorded; nothing is staged without a token."""
    from afterworlds.pipeline.rpg import recovery

    fighter = _shifter(selected)
    half = _half_walk(fighter)
    for proposal, stated in ((_wind(), False), (_wind(tactical_move=True), True)):
        dice = Script([6], [answer])
        _, provenance, rolled = recovery.resolve(proposal, fighter, {}, dice)
        assert rolled == (6,)
        [asked] = dice.asked
        assert asked.prompt.startswith("Second Wind: Tactical Shift lets you move")
        assert asked.source_refs == (athlete.TACTICAL_SHIFT.where,)
        expected = {
            "offered": True,
            "result": "moved" if answer == "tactical_move" else "stayed",
            "by": "asked",
            "off_map": True,
            "up_to_ft": half,
        }
        assert _shift(provenance) == (
            expected if stated else {**expected, "stated": False}
        )
        assert (
            f"feature:{athlete.TACTICAL_SHIFT.record}"
            in json.loads(provenance)["authorities"]
        )


def test_a_declined_or_companions_hidden_tactical_shift_is_named_not_asked(
    selected: Any,
) -> None:
    """A decline is the player's; a companion's hidden Second Wind is the
    GameMaster's to hide, its move then withheld by name, nothing asked."""
    from afterworlds.pipeline.rpg import recovery

    fighter = _shifter(selected)
    companion = SubjectRef(kind="character", subject_id=fighter.subject_id)
    for proposal, reason in (
        (_wind(tactical_move=False), "declined"),
        (_wind(visibility=RollVisibility.HIDDEN, actor=companion), "hidden"),
    ):
        dice = Script([6], ["tactical_move"])
        _, provenance, _ = recovery.resolve(proposal, fighter, {}, dice)
        assert dice.asked == []
        assert _shift(provenance) == {"offered": False, "reason": reason}


@pytest.mark.parametrize("stated", [{}, {"tactical_move": False}])
def test_the_heros_own_second_wind_is_never_hidden(
    selected: Any, stated: dict[str, Any]
) -> None:
    """Taken knowingly, so a hidden one would silently withhold Tactical
    Shift: refused before any use or die, telling the GameMaster to show it."""
    from afterworlds.pipeline.rpg import recovery

    fighter = _shifter(selected)
    hidden = _wind(visibility=RollVisibility.HIDDEN, **stated)
    refused = _refusal(lambda: recovery.prepare(hidden, fighter, {}))
    assert refused.kind is RefusalKind.INVALID_SELECTION
    assert "propose it shown" in refused.detail
    _no_die(lambda d: recovery.resolve(hidden, fighter, {}, d))


def _thrown_dagger(champion: Any, wolf: Any) -> RollProposal:
    """A hidden Dagger thrown at normal range: a shot the GameMaster judges
    beyond the character's notice."""
    from tests.pipeline.rpg.test_weapon_attacks import _proposal

    [dagger] = [i for i in champion.items if i.record_key.endswith(".dagger")]
    shot = _proposal(
        wolf,
        dagger,
        range="within_normal_range",
        thrown=True,
        ability="dexterity",
        hostiles_within_5_feet=(),
    )
    return shot.model_copy(update={"visibility": RollVisibility.HIDDEN})


def test_only_a_genuinely_unobservable_ranged_attack_may_hide_the_move(
    selected: Any,
) -> None:
    """The hero's hidden melee attack is refused before any die, naming the
    move; a hidden thrown Dagger (a shot the character can't follow) passes
    the guard, and its Critical Hit offers nothing and asks nothing, so the
    hidden hit is never betrayed."""
    from afterworlds.pipeline.rpg.service import _decisions_offered

    champion = _on(
        _character(
            {
                "cls": "classes.fighter",
                "level": 3,
                "sub": "classes.fighter.champion",
                "items": ["equipment.weapons.club", "equipment.weapons.dagger"],
            }
        ),
        selected,
    )
    wolf = _wolf()
    melee = _swing(champion, wolf).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    refused = _refusal(lambda: _decisions_offered([melee]))
    assert "Remarkable Athlete's move" in refused.detail
    assert "propose it shown" in refused.detail
    shot = _thrown_dagger(champion, wolf)
    _decisions_offered([shot])  # not refused: the GameMaster's judgment
    dice = Script([20, 2, 2], [athlete.MOVE])
    record = _resolve(champion, wolf, shot, dice)
    assert record.outcome == "critical_success"
    assert dice.asked == []
    assert _taken(record) == {"offered": False, "reason": "hidden"}


def test_below_level_5_second_wind_is_unchanged_and_a_statement_refused(
    selected: Any,
) -> None:
    from afterworlds.pipeline.rpg import recovery

    fighter = _shifter(selected, 4)
    dice = Script([6], ["tactical_move"])
    _, provenance, _ = recovery.resolve(_wind(), fighter, {}, dice)
    assert dice.asked == [] and _shift(provenance) is None
    refused = _no_die(
        lambda d: recovery.resolve(_wind(tactical_move=True), fighter, {}, d)
    )
    assert "this one has not" in refused.detail


def test_an_untyped_tactical_shift_holds_second_wind_before_any_die(
    selected: Any,
) -> None:
    from afterworlds.ingestion.mechanical.representation import (
        HalfSpeedUnprovokedMoveFact,
    )
    from afterworlds.pipeline.rpg import recovery
    from tests.pipeline.rpg.c28_selected import without

    untyped = without(
        selected,
        athlete.TACTICAL_SHIFT.record,
        athlete.TACTICAL_SHIFT.component,
        HalfSpeedUnprovokedMoveFact,
    )
    fighter = _shifter(untyped)
    refused = _no_die(lambda d: recovery.resolve(_wind(), fighter, {}, d))
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert athlete.TACTICAL_SHIFT.where in refused.detail


def test_tactical_fields_belong_to_second_wind_alone() -> None:
    with pytest.raises(ValidationError, match="second_wind only"):
        RollProposal(
            check_label="Rage",
            subsystem_tag="healing",
            visibility=RollVisibility.SHOWN,
            operation="rage",
            tactical_move=True,
        )
    with pytest.raises(ValidationError, match="not both"):
        _wind(tactical_route=("B4",), tactical_move=True)


def test_tactical_shift_on_a_map_names_squares_planned_as_its_own_move(
    selected: Any,
) -> None:
    fighter = _shifter(selected)
    refused = _refusal(lambda: _plan_turn(_wind(), fighter, _Planner()))
    assert (
        "tactical_route" in refused.detail and "tactical_move false" in refused.detail
    )
    assert _plan_turn(_wind(tactical_move=False), fighter, _Planner()) == {}
    planner = _Planner()
    planned = _plan_turn(_wind(tactical_route=("B4",)), fighter, planner)
    assert planner.calls == [{"route": ("B4",), "spent": 0, "withdraw": True}]
    assert planned[0].outcome.source == "tactical_shift"
    off_map = _refusal(
        lambda: _plan_turn(_wind(tactical_move=True), fighter, _Planner())
    )
    assert "Tactical Shift's move" in off_map.detail
