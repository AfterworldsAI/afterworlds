"""CRD Issue 15d (#231) M2: Savage Attacker (feats.md:49).

"Once per turn when you hit a target with a weapon, you can roll the
weapon's damage dice twice and use either roll against the target."

Positive cases run on the selected release's recorded ``feat_rule`` (the
C28 candidate's, checked equal); on a binding that types none (C27, in
memory) the feat stays a held contributor and refuses before any die.
Nothing here is acceptance.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.models.dnd5e_state import (
    FeatSelection,
    GrantSource,
    SubjectReference,
    TurnUse,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.pipeline.rpg import riders
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.c28_pending import (
    CANDIDATE,
    require_recorded,
    without_families,
)
from tests.pipeline.rpg.test_m2_martial import (
    Script,
    _keys,
    _on,
    _refusal,
    _resolve,
    _swing,
    _turn,
    _wolf,
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker, _proposal

pytestmark = pytest.mark.skipif(
    not CANDIDATE.exists(), reason="the C28 candidate (review lane) is not here"
)

SAVAGE = riders.SAVAGE_ATTACKER
FEAT = FeatSelection(
    feat_record_key=SAVAGE,
    source=GrantSource(record_key="character_origins.soldier", component_key="feat"),
)


@pytest.fixture(scope="module")
def pending() -> Any:
    """The selected release, which must record the feat's rule itself."""
    return require_recorded(selected_index(), (SAVAGE, "savage_attacker"))


def _c27() -> Any:
    """A binding that types no feat rule (as C27 did)."""
    return without_families(selected_index(), "feat_rule")


def _savage(index: Any, **state: Any) -> TurnCharacter:
    """A Wizard 3 (Strength 8) holding a Club (1d4), with Savage Attacker."""
    return _on(_attacker(CLUB, feats=(FEAT,), **state), index)


def _riders(record: Any) -> dict[str, Any]:
    return dict(json.loads(record.modifiers_json)["riders"]["savage_attacker"])


def _dealt(record: Any, before: int = 60) -> int:
    (hp,) = [e for e in record.sheet_effects if e.target == "current_hp"]
    return before - int(json.loads(hp.value_json))


def test_the_row_is_the_candidates_one_feat_rule(pending: Any) -> None:
    assert riders.savage_typed(pending)
    assert not riders.savage_typed(_c27())
    state = _savage(pending).stored.state
    assert riders.savage_attacker(pending, state) is not None
    without = state.model_copy(update={"feats": ()})
    assert riders.savage_attacker(pending, without) is None


def test_on_c27_it_stays_a_held_contributor_before_any_die() -> None:
    wizard, wolf = _savage(_c27()), _wolf()
    refused = _refusal(lambda: _resolve(wizard, wolf, _swing(wizard, wolf), Script([])))
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert SAVAGE in refused.detail


@pytest.mark.parametrize(("keep", "dealt"), [("first_roll", 1), ("second_roll", 3)])
def test_the_hero_rolls_twice_and_uses_either_roll(
    pending: Any, keep: str, dealt: int
) -> None:
    """Club 1d4, Strength -1: first roll 2, second 4 — either may be used,
    even the lower; the use is taken once."""
    wizard, wolf = _savage(pending), _wolf()
    dice = Script([15, 2, 4], ["savage_attacker", keep])
    record = _resolve(wizard, wolf, _swing(wizard, wolf), dice)
    assert dice.calls == ["1d20", "1d4", "1d4"]
    first, second = dice.asked
    assert "Savage Attacker" in first.prompt
    assert [o.option_id for o in second.options] == ["first_roll", "second_roll"]
    assert _dealt(record) == dealt
    assert _keys(record).count(riders.SAVAGE_USE) == 1
    assert _riders(record) == {
        "offered": True,
        "used": True,
        "by": "asked",
        "rolls": [[2], [4]],
        "kept": keep,
    }


def test_declined_it_rolls_once_and_keeps_the_use(pending: Any) -> None:
    wizard, wolf = _savage(pending), _wolf()
    dice = Script([15, 2], ["no_savage_attacker"])
    record = _resolve(wizard, wolf, _swing(wizard, wolf), dice)
    assert dice.calls == ["1d20", "1d4"]
    assert riders.SAVAGE_USE not in _keys(record)
    assert _riders(record) == {"offered": True, "used": False, "by": "asked"}


def test_a_miss_offers_nothing(pending: Any) -> None:
    wizard, wolf = _savage(pending), _wolf()
    dice = Script([2])
    record = _resolve(wizard, wolf, _swing(wizard, wolf), dice)
    assert dice.asked == [] and not record.turn_uses


def test_it_is_once_per_turn_on_any_turn(pending: Any) -> None:
    wizard, wolf = _savage(pending), _wolf()
    me = SubjectReference(kind="character", subject_id=wizard.subject_id)
    used = _turn(wizard, (TurnUse(instance=1, subject=me, key=riders.SAVAGE_USE),))
    dice = Script([15, 2], ["savage_attacker"])
    record = _resolve(wizard, wolf, _swing(wizard, wolf), dice, used)
    assert dice.calls == ["1d20", "1d4"] and dice.asked == []
    assert "riders" not in json.loads(record.modifiers_json)
    # On the wolf's turn (an Opportunity Attack's), its own use is unspent.
    dice = Script([15, 2, 4], ["savage_attacker", "second_roll"])
    record = _resolve(wizard, wolf, _swing(wizard, wolf), dice, _turn(wolf))
    assert riders.SAVAGE_USE in _keys(record)


def test_the_turn_record_takes_its_use_on_another_creatures_turn() -> None:
    from afterworlds.services.dnd5e_state import coordination
    from afterworlds.services.dnd5e_state.coordination import EdgeRefused

    wizard = SubjectReference(
        kind="character", subject_id=_savage(selected_index()).subject_id
    )
    document = _turn(_wolf())
    after = coordination.take_use(document, wizard, riders.SAVAGE_USE)
    assert after.uses[-1].instance == 1
    with pytest.raises(EdgeRefused):
        coordination.take_use(after, wizard, riders.SAVAGE_USE)


def test_two_hits_in_one_delivery_use_it_once(pending: Any) -> None:
    """Through the service: the first hit's use is taken on the turn before
    the second (Light's extra attack) resolves, so the second rolls once."""
    from tests.pipeline.rpg.test_m2_martial import _service
    from tests.pipeline.rpg.test_weapon_attacks import hands_for

    rogue = _on(
        _attacker(
            *_daggers(),
            feats=(FEAT,),
            savage_attacker_hidden_hit="use",
        ),
        pending,
    )
    wolf = _wolf()
    main, off = rogue.items[:2]
    hands = hands_for(main, off)
    swings = [
        _proposal(wolf, main, ability="dexterity", hands=hands),
        _proposal(wolf, off, ability="dexterity", hands=hands, extra="light"),
    ]
    hidden = [
        p.model_copy(update={"visibility": RollVisibility.HIDDEN}) for p in swings
    ]
    first, second = _service(rogue, [wolf], *hidden).proposals
    assert riders.SAVAGE_USE in _keys(first)
    assert riders.SAVAGE_USE not in _keys(second)
    assert "riders" not in json.loads(second.modifiers_json)


def _daggers() -> tuple[Any, Any]:
    from tests.pipeline.rpg.test_rage_combat import DAGGER

    return DAGGER, dataclasses.replace(DAGGER, item_id=uuid4())


def test_no_turn_record_refuses_before_any_die(pending: Any) -> None:
    from unittest.mock import MagicMock

    from afterworlds.pipeline.rpg import attacks
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    wizard, wolf = _savage(pending), _wolf()
    dice = MagicMock()
    refused = _refusal(
        lambda: D20RulesSystemAdapter().resolve_roll(
            _swing(wizard, wolf),
            wizard,
            None,
            dice,
            gm_cheating=False,
            subjects={attacks.subject_key(wolf): wolf},
        )
    )
    dice.roll.assert_not_called()
    assert "once per turn" in refused.detail and SAVAGE in refused.detail


def test_a_critical_hit_rolls_both_sets_doubled_weapon_dice_only(
    pending: Any,
) -> None:
    """A natural 20: 2d4 each time; the Strength modifier is added once,
    after the chosen roll, and no other die is rolled twice."""
    wizard, wolf = _savage(pending), _wolf()
    dice = Script([20, 1, 1, 4, 3], ["savage_attacker", "second_roll"])
    record = _resolve(wizard, wolf, _swing(wizard, wolf), dice)
    assert dice.calls == ["1d20", "2d4", "2d4"]
    assert _dealt(record) == 7 - 1
    assert _riders(record)["rolls"] == [[1, 1], [4, 3]]


@pytest.mark.parametrize(
    ("preference", "calls", "dealt"),
    [("use", ["1d20", "1d4", "1d4"], 3), (None, ["1d20", "1d4"], 1)],
)
def test_a_hidden_heros_hit_follows_the_standing_preference(
    pending: Any, preference: str | None, calls: list[str], dealt: int
) -> None:
    """Nothing is asked after a hidden die: with ``use`` both rolls are made
    and the higher used; absent, it is not used and the use is kept."""
    wizard = _savage(pending, savage_attacker_hidden_hit=preference)
    wolf = _wolf()
    hidden = _swing(wizard, wolf).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    dice = Script([15, 2, 4])
    record = _resolve(wizard, wolf, hidden, dice)
    assert dice.asked == []
    assert dice.calls == calls
    assert _dealt(record) == dealt
    assert (riders.SAVAGE_USE in _keys(record)) is (preference == "use")
    assert _riders(record)["by"] == "preference"


def test_a_hidden_companions_choice_is_the_gamemasters(pending: Any) -> None:
    from afterworlds.services.companions import treatment_of

    wizard = dataclasses.replace(
        _savage(pending), zero_hit_point_treatment=treatment_of("character")
    )
    wolf = _wolf()
    hidden = _swing(wizard, wolf).model_copy(
        update={"visibility": RollVisibility.HIDDEN}
    )
    dice = Script([15, 4, 2], ["savage_attacker", "first_roll"])
    record = _resolve(wizard, wolf, hidden, dice)
    assert len(dice.asked) == 2
    assert _dealt(record) == 3
    assert _riders(record)["by"] == "asked"


def test_an_unarmed_strike_is_not_a_weapon(pending: Any) -> None:
    wizard, wolf = _savage(pending), _wolf()
    punch = _proposal(wolf, CLUB)
    sel = punch.weapon_attack
    assert sel is not None
    sel = sel.model_copy(
        update={"weapon_item_id": None, "unarmed_strike": "damage_option"}
    )
    punch = punch.model_copy(update={"weapon_attack": sel})
    dice = Script([15, 1, 1])
    record = _resolve(wizard, wolf, punch, dice)
    assert dice.asked == []
    assert "riders" not in json.loads(record.modifiers_json)


@pytest.mark.parametrize(("on_pending", "ok"), [(True, True), (False, False)])
def test_the_preference_is_set_only_with_the_feat_typed(
    pending: Any, on_pending: bool, ok: bool
) -> None:
    index = pending if on_pending else _c27()
    state = _savage(index).stored.state.model_copy(
        update={"savage_attacker_hidden_hit": "use"}
    )
    problems = [
        p
        for p in validation.validate_character(index, state)
        if "savage_attacker_hidden_hit" in str(p)
    ]
    assert (not problems) is ok
    without = state.model_copy(update={"feats": ()})
    assert any(
        "savage_attacker_hidden_hit" in str(p)
        for p in validation.validate_character(index, without)
    )
