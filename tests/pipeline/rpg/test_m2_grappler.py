"""CRD Issue 15d (#231) M2: the Grappler feat (feats.md:69-81), gained at a
Fighter's level 4 or 5 Ability Score Improvement and played.

* Punch and Grab (:77): on an Unarmed Strike's Damage hit, as part of the
  Attack action on the Grappler's turn, the Grapple option too, once per turn.
* Attack Advantage (:79): Advantage on attack rolls against a creature
  Grappled by you (Owner decision A's Disadvantage still cancels it).
* Fast Wrestler (:81): no extra movement to drag a creature your size or
  smaller (:mod:`.grapple_moves`, ``drag_surcharge``).

Positive cases run on the selected release (C28) as recorded and certified:
nothing injected, no certificate stand-in. The negative cases strip
Grappler's three ``feat_rule`` facts from it explicitly (:func:`_untyped`):
the feat then stays a held contributor and refuses before any die. Nothing
here is acceptance.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest
from pydantic import ValidationError

from afterworlds.ingestion.mechanical.representation import ConditionKind, CreatureSize
from afterworlds.mapper import coords
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    ConditionVisibility,
    SubjectReference,
    TurnUse,
)
from afterworlds.models.rpg import HandFacts, HeldItem, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import (
    attacks,
    feat_legality,
    grapple,
    grapple_moves,
    martial,
    riders,
)
from afterworlds.pipeline.rpg.capability import RefusalKind
from tests.pipeline.rpg import test_weapon_attacks as attacks_t
from tests.pipeline.rpg.test_m2_martial import Script, _keys, _on, _refusal, _turn
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

GRAPPLER = riders.GRAPPLER
_COMPONENTS = ("punch_and_grab", "attack_advantage", "fast_wrestler")
HANDS = HandFacts(held=(), free_hands=2)


@pytest.fixture(scope="module")
def typed() -> Any:
    """The selected release, which types Grappler's three ``feat_rule`` rows
    and every rule a Fighter 4-5 attack reads (Improved Critical among them),
    as the caller (attacks.prepare) reads them."""
    index = selected_index()
    assert riders.grappler_typed(index) and martial.improved_critical_typed(index)
    return index


def _untyped(index: Any) -> Any:
    """Explicit mutation: *index* with Grappler's three ``feat_rule`` facts
    removed (the components stay, typing nothing)."""
    record = index.records[GRAPPLER]
    stripped = dataclasses.replace(
        record,
        components=tuple(
            dataclasses.replace(c, facts=()) if c.semantic_key in _COMPONENTS else c
            for c in record.components
        ),
    )
    out = dataclasses.replace(index, records={**index.records, GRAPPLER: stripped})
    assert not riders.grappler_typed(out)
    return out


def _gained(level: int, index: Any = None) -> Any:
    """A legal Fighter (Champion) that took Grappler at its Ability Score
    Improvement and its +1 Strength, through the sheet's own pick path."""
    base = selected_index()
    state = legal_character(
        base, "classes.fighter", level, subclass=("classes.fighter.champion")
    )
    take = [
        o.key
        for c in feat_legality.choices(base, state)
        for o in c.options
        if o.key.endswith(":feats.grappler")
    ]
    state, _ = feat_legality.edited(base, state, (take[0],), ())
    raise_str = [
        o.key
        for c in feat_legality.choices(base, state)
        for o in c.options
        if o.key.startswith("feat_legality:raise:feats.grappler")
        and "strength" in o.key
    ]
    state, _ = feat_legality.edited(base, state, (raise_str[0],), ())
    assert feat_legality.failures(base, state) == ()
    return _on(srd_character(state), index or base)


def _wolf(index: Any, *conditions: ConditionInstance) -> Any:
    wolf = _on(attacks_t._creature(hp=40), index)  # type: ignore[arg-type]
    state = wolf.stored.state.model_copy(update={"conditions": conditions})
    return dataclasses.replace(
        wolf, stored=dataclasses.replace(wolf.stored, state=state)
    )


def _held_by(who: Any, n: int = 0) -> ConditionInstance:
    kind = "creature" if not hasattr(who, "zero_hit_point_treatment") else "character"
    return ConditionInstance(
        instance_id=f"held-{n}",
        condition=ConditionKind.GRAPPLED,
        visibility=ConditionVisibility.VISIBLE,
        referent=SubjectReference(kind=kind, subject_id=who.subject_id),
        escape_dc=12,
    )


def _without_grappler(fighter: Any) -> Any:
    """*fighter* without the feat and the +1 it gave."""
    state = fighter.stored.state
    state = state.model_copy(
        update={
            "feats": tuple(
                f for f in state.feats or () if f.feat_record_key != GRAPPLER
            ),
            "ability_adjustments": tuple(
                a
                for a in state.ability_adjustments or ()
                if a.source.record_key != GRAPPLER
            ),
        }
    )
    return dataclasses.replace(
        fighter, stored=dataclasses.replace(fighter.stored, state=state)
    )


def _punch(target: Any, **facts: Any) -> RollProposal:
    selection: dict[str, Any] = {
        "weapon_item_id": None,
        "unarmed_strike": "damage_option",
        "target": SubjectRef(kind="creature", subject_id=target.subject_id),
        "range": "within_reach",
        "cover": "none",
        "attacker_light": "bright",
        "target_light": "bright",
        "hands": HANDS,
        "punch_and_grab": True,
        "save_ability": "strength",
        **facts,
    }
    return RollProposal.model_validate(
        {
            "check_label": "Unarmed Strike",
            "subsystem_tag": "combat",
            "visibility": "shown",
            "operation": "weapon_attack",
            "weapon_attack": selection,
        }
    )


def _resolve(actor: Any, target: Any, proposal: Any, dice: Any, doc: Any = None) -> Any:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    return D20RulesSystemAdapter().resolve_roll(
        proposal,
        actor,
        None,
        dice,
        gm_cheating=False,
        subjects={attacks.subject_key(target): target},
        coordination=doc if doc is not None else _turn(actor),
    )


def _provenance(record: Any) -> dict[str, Any]:
    return dict(json.loads(record.modifiers_json))


# ---------------------------------------------------------------------------
# Gain
# ---------------------------------------------------------------------------


def test_the_selected_release_types_the_three_feat_rules(typed: Any) -> None:
    assert riders.grappler_typed(typed)
    assert not riders.grappler_typed(_untyped(typed))


@pytest.mark.parametrize("level", [4, 5])
def test_a_fighter_gains_grappler_at_its_ability_score_improvement(
    level: int,
) -> None:
    fighter = _gained(level)
    assert riders.holds_grappler(fighter)
    # Not before level 4: a Fighter 3 has no Ability Score Improvement.
    early = legal_character(
        selected_index(), "classes.fighter", 3, subclass="classes.fighter.champion"
    )
    assert not any(
        o.key.endswith(":feats.grappler")
        for c in feat_legality.choices(selected_index(), early)
        for o in c.options
    )


def test_untyped_it_stays_a_held_contributor_before_any_die(typed: Any) -> None:
    untyped = _untyped(typed)
    fighter = _gained(4, untyped)
    wolf = _wolf(untyped)
    proposal = _punch(wolf, punch_and_grab=False, save_ability=None)
    dice = Script([])
    refused = _refusal(lambda: _resolve(fighter, wolf, proposal, dice))
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert GRAPPLER in refused.detail and dice.calls == []


# ---------------------------------------------------------------------------
# Punch and Grab
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("level", [4, 5])
def test_punch_and_grab_damages_and_grapples_on_a_hit(typed: Any, level: int) -> None:
    fighter, wolf = _gained(level, typed), _wolf(typed)
    dice = Script([15, 2])  # the hit; the wolf's failed Strength save
    record = _resolve(fighter, wolf, _punch(wolf), dice)
    assert dice.calls == ["1d20", "1d20"]  # Unarmed damage is fixed
    grab = _provenance(record)["riders"]["punch_and_grab"]
    assert grab["result"] == "grappled" and grab["save_chosen_by"] == "gamemaster"
    [held] = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.operation == "apply_condition" and e.target == "grappled"
    ]
    assert held["referent"] == {
        "kind": "character",
        "subject_id": str(fighter.subject_id),
    }
    assert held["escape_dc"] == grab["dc"]
    assert _provenance(record)["hit"] is True
    assert _keys(record).count(riders.PUNCH_AND_GRAB) == 1


def test_a_resisted_grab_still_spends_the_use_and_a_miss_does_not(typed: Any) -> None:
    fighter, wolf = _gained(4, typed), _wolf(typed)
    resisted = _resolve(fighter, wolf, _punch(wolf), Script([15, 19]))
    assert _provenance(resisted)["riders"]["punch_and_grab"]["result"] == "resisted"
    assert riders.PUNCH_AND_GRAB in _keys(resisted)
    dice = Script([2])
    missed = _resolve(fighter, wolf, _punch(wolf), dice)
    assert dice.calls == ["1d20"]  # no save on a miss
    assert riders.PUNCH_AND_GRAB not in _keys(missed)


def test_punch_and_grab_is_once_per_turn(typed: Any) -> None:
    fighter, wolf = _gained(4, typed), _wolf(typed)
    me = SubjectReference(kind="character", subject_id=fighter.subject_id)
    used = _turn(fighter, (TurnUse(instance=1, subject=me, key=riders.PUNCH_AND_GRAB),))
    dice = Script([15])
    record = _resolve(fighter, wolf, _punch(wolf), dice, used)
    assert dice.calls == ["1d20"]  # the hit's damage only; no Grapple save
    assert _provenance(record)["riders"]["punch_and_grab"] == {
        "result": "not_used",
        "reason": "used_this_turn",
    }
    assert riders.PUNCH_AND_GRAB not in _keys(record)


@pytest.mark.parametrize(
    ("case", "kind", "words"),
    [
        ("off_turn", RefusalKind.INVALID_SELECTION, "own turn"),
        ("no_hand", RefusalKind.INVALID_SELECTION, "free hand"),
        ("no_save", RefusalKind.MISSING_STATE, "chooses its save"),
        ("no_feat", RefusalKind.INVALID_SELECTION, "needs the Grappler feat"),
    ],
)
def test_punch_and_grab_refuses_before_any_die(
    typed: Any, case: str, kind: RefusalKind, words: str
) -> None:
    fighter, wolf = _gained(4, typed), _wolf(typed)
    facts: dict[str, Any] = {}
    doc = None
    if case == "off_turn":
        doc = _turn(wolf)
    if case == "no_hand":
        facts["hands"] = HandFacts(held=(), free_hands=0)
    if case == "no_save":
        facts["save_ability"] = None
    if case == "no_feat":
        fighter = _without_grappler(fighter)
    dice = Script([])
    refused = _refusal(
        lambda: _resolve(fighter, wolf, _punch(wolf, **facts), dice, doc)
    )
    assert refused.kind is kind and words in refused.detail, refused.detail
    assert dice.calls == []


def test_punch_and_grab_rides_the_damage_option_only() -> None:
    wolf = attacks_t._creature()
    with pytest.raises(ValidationError, match="Damage option"):
        _punch(wolf, unarmed_strike="grapple_option")


# ---------------------------------------------------------------------------
# Attack Advantage (and Owner decision A)
# ---------------------------------------------------------------------------


def test_advantage_against_a_creature_the_grappler_holds(typed: Any) -> None:
    fighter = _gained(4, typed)
    # Held twice by the Fighter: one Advantage.
    wolf = _wolf(typed, _held_by(fighter, 0), _held_by(fighter, 1))
    proposal = _punch(wolf, punch_and_grab=False, save_ability=None)
    dice = Script([3, 15])
    record = _resolve(fighter, wolf, proposal, dice)
    assert dice.calls[0] == "2d20kh1"
    sources = _provenance(record)["advantage_sources"]
    assert sources.count(riders.GRAPPLER_ADVANTAGE) == 1


@pytest.mark.parametrize("held", [True, False])
def test_a_weapon_attack_has_the_advantage_too(typed: Any, held: bool) -> None:
    """The feat's Advantage is on any attack roll against the held creature,
    a Club's as well as the Unarmed Strike's (#231 M2)."""
    fighter = _gained(4, typed)
    fighter = _on(srd_character(fighter.stored.state, items=(attacks_t.CLUB,)), typed)
    wolf = _wolf(typed, *([_held_by(fighter)] if held else []))
    dice = Script([3, 15, 4])
    # The grapple holds the other hand (grapple_ops.check_hands).
    hands = HandFacts(
        held=(HeldItem(item_id=attacks_t.CLUB.item_id, hands=1),), free_hands=0
    )
    record = _resolve(fighter, wolf, attacks_t._proposal(wolf, hands=hands), dice)
    assert dice.calls[0] == ("2d20kh1" if held else "1d20")
    sources = _provenance(record)["advantage_sources"]
    assert (riders.GRAPPLER_ADVANTAGE in sources) is held


def test_no_advantage_against_another_grapplers_creature(typed: Any) -> None:
    fighter = _gained(4, typed)
    other = _wolf(typed)
    wolf = _wolf(typed, _held_by(other))
    dice = Script([15])
    record = _resolve(
        fighter, wolf, _punch(wolf, punch_and_grab=False, save_ability=None), dice
    )
    assert dice.calls[0] == "1d20"
    assert riders.GRAPPLER_ADVANTAGE not in _provenance(record)["advantage_sources"]


def test_mutual_grapple_keeps_the_advantage(typed: Any) -> None:
    """Owner decision A's row "A grapples B, B grapples A": no Disadvantage
    for either, so the Grappler's Advantage stands. Genuine C28
    certification: no stand-in, nothing injected."""
    fighter = _gained(4, typed)
    wolf = _wolf(typed, _held_by(fighter))
    state = fighter.stored.state.model_copy(update={"conditions": (_held_by(wolf),)})
    fighter = dataclasses.replace(
        fighter, stored=dataclasses.replace(fighter.stored, state=state)
    )
    dice = Script([3, 15])
    _resolve(fighter, wolf, _punch(wolf, punch_and_grab=False, save_ability=None), dice)
    assert dice.calls[0] == "2d20kh1"


def test_a_third_grapple_on_the_grappler_cancels_the_advantage(typed: Any) -> None:
    """Grappled by a third creature, the Grappler has Disadvantage against
    the wolf it holds (Owner decision A); with Attack Advantage, a plain d20.
    Genuine C28 certification: no stand-in, nothing injected."""
    fighter = _gained(4, typed)
    third = _wolf(typed)
    wolf = _wolf(typed, _held_by(fighter))
    state = fighter.stored.state.model_copy(update={"conditions": (_held_by(third),)})
    fighter = dataclasses.replace(
        fighter, stored=dataclasses.replace(fighter.stored, state=state)
    )
    dice = Script([15])
    record = _resolve(
        fighter, wolf, _punch(wolf, punch_and_grab=False, save_ability=None), dice
    )
    assert dice.calls[0] == "1d20"
    provenance = _provenance(record)
    assert riders.GRAPPLER_ADVANTAGE in provenance["advantage_sources"]
    assert provenance["disadvantage_sources"]


# ---------------------------------------------------------------------------
# Fast Wrestler
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("held", "mover", "extra"),
    [
        (CreatureSize.MEDIUM, CreatureSize.MEDIUM, 0),  # your size: waived
        (CreatureSize.SMALL, CreatureSize.MEDIUM, 0),  # smaller: waived
        (CreatureSize.LARGE, CreatureSize.MEDIUM, 1),  # larger: Movable's cost
    ],
)
def test_fast_wrestler_waives_the_drag_surcharge(
    typed: Any, monkeypatch: pytest.MonkeyPatch, held: Any, mover: Any, extra: int
) -> None:
    fighter = _gained(4, typed)
    wolf = _wolf(typed, _held_by(fighter))
    sizes = {id(wolf): held, id(fighter): mover}
    monkeypatch.setattr(grapple, "_size", lambda s, _who: sizes[id(s)])
    assert grapple_moves.drag_surcharge(fighter, wolf) == extra


def test_an_untyped_grappler_refuses_the_drag(
    typed: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Movable typed, Grappler not: the drag refuses rather than charge a
    cost the feat may waive. A grappler without the feat pays it."""
    untyped = _untyped(typed)
    fighter = _gained(4, untyped)
    wolf = _wolf(untyped, _held_by(fighter))
    monkeypatch.setattr(grapple, "_size", lambda _s, _who: CreatureSize.MEDIUM)
    refused = _refusal(lambda: grapple_moves.drag_surcharge(fighter, wolf))
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "fast_wrestler" in refused.detail
    plain = _without_grappler(fighter)
    assert grapple_moves.drag_surcharge(plain, wolf) == 1


@pytest.mark.parametrize(("feat", "spent"), [(True, 10), (False, 20)])
def test_a_fast_wrestlers_drag_on_the_yard_costs_no_extra_movement(
    typed: Any, feat: bool, spent: int
) -> None:
    """Delivered through the real creature planner and adjudication pass on
    the selected release: the companion Wren (H8, Medium) holds the goblin
    (G8, Small) and drags it to H10. With Grappler each square costs 5 feet;
    without, Movable's 10 (``test_grapple_drag``'s case)."""
    from tests.pipeline.rpg import test_companion_moves as yard_t
    from tests.pipeline.rpg.test_grapple_moves import _held

    yard = yard_t._yard(hero_at="B5")  # noqa: SLF001
    state = yard.wren.stored.state
    if feat:
        [grappler] = [
            f
            for f in _gained(4).stored.state.feats or ()
            if f.feat_record_key == GRAPPLER
        ]
        state = state.model_copy(update={"feats": (*(state.feats or ()), grappler)})
    yard.wren = dataclasses.replace(
        yard.wren,
        index=typed,
        stored=dataclasses.replace(yard.wren.stored, state=state),
    )
    assert riders.holds_grappler(yard.wren) is feat
    yard.goblin = _held(yard.goblin, yard.ref(yard.wren), "by-wren")
    doc = yard_t._combat(yard, yard.wren, yard.goblin, yard.hero)  # noqa: SLF001
    move = yard_t._move(  # noqa: SLF001
        yard.wren,
        "H9",
        "H10",
        disengage=True,
        drag=yard_t._sref(yard.goblin),  # noqa: SLF001
    )
    [plan] = yard_t._adjudicate(yard, doc, [move]).creature_moves  # noqa: SLF001
    goblin = plan.after.truth.token_by_ref(f"creature:{yard.goblin.subject_id}")
    assert coords.label(plan.outcome.final_square) == "H10"
    assert coords.label(goblin.square) == "H9"
    assert plan.outcome.movement_spent_ft == spent
