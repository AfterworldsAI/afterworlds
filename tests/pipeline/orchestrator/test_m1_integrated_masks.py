"""#231 M1 masked contributors: the behaviour beneath each outer refusal
(CRD Issue 15d, issue line 97: "If an earlier refusal currently hides a
defect, exercise the underlying seam and require an ordinary-turn regression
when that refusal is lifted").

Each test first shows the ordinary guarded outcome with production
untouched, then removes exactly one outer guard as an explicit diagnostic
control and shows what runs beneath it. A diagnostic result is not a
playable claim: the outer feature is still unexecuted. When a guard is
lifted for real, the guarded assertion here fails, which is the prompt to
add the ordinary-turn regression named in
``review-15d-m1/m1-integrated-masks/README.md``.

Remarkable Athlete's Athletics beneath Tactical Mind is already exercised in
``tests/pipeline/rpg/test_champion_c24.py`` and is not repeated here.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.pipeline.rpg import checks, defense, hit_defense, steps
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    certify,
)
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator.test_m1_contributor_turns import (
    _faces,
    _refused_before_any_die,
)
from tests.pipeline.orchestrator.test_m1_priority_defenses import (
    LEATHER,
    SHIELD,
    _delivered,
    _foes_turn,
    _hit,
    _night_spirit,
    _rig,
)
from tests.pipeline.orchestrator.test_relentless_fall_turn import _stored
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.test_ac1_contributor_comparison import _character
from tests.pipeline.rpg.test_bounded_checks import _op
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character

DEFLECT = "classes.monk.deflect_attacks"
MONK_UNARMORED = "classes.monk.unarmored_defense"
THIEFS_REFLEXES = "classes.rogue.thief.thiefs_reflexes"
STROKE_OF_LUCK = "classes.rogue.stroke_of_luck"


# -- Monk 3+ Unarmored Defense beneath Deflect Attacks (classes.md:5072, 5105)
#
# Lifted for real (#231 M2): where the binding types Deflect Attacks (C28+)
# it is a Reaction answered after the hit (:mod:`.hit_defense`), no longer an
# Armor Class hold; an untyped binding keeps the hold. The delivered take and
# redirect are ``test_m2_hit_defense_turn``'s.


def _monk(
    level: int, items: tuple[Any, ...] = (), *, deflect_typed: bool = True
) -> TurnCharacter:
    """A Warrior of the Open Hand (Dexterity 14, Wisdom 16) recording
    Unarmored Defense as its base, as the Monk 2 witness does. Not
    *deflect_typed*: the selected release with Deflect Attacks explicitly
    untyped (``c28_martial.untyped``)."""
    base = _character(
        {
            "cls": "classes.monk",
            "sub": "classes.monk.warrior_of_the_open_hand",
            "level": level,
            "species": "human",
        }
    )
    state = base.stored.state
    assert state.ability_scores is not None
    return srd_character(
        state.model_copy(
            update={
                "ability_scores": state.ability_scores.model_copy(
                    update={"dexterity": 14, "wisdom": 16}
                ),
                "base_armor_class": validation.base_armor_class_of(
                    "monk_unarmored_defense"
                ),
            }
        ),
        items=items,
        index=(
            base.index
            if deflect_typed
            else c28_martial.untyped(base.index, (DEFLECT, "deflect_attacks"))
        ),
    )


def _lift_post_roll_hold(monkeypatch: pytest.MonkeyPatch) -> None:
    """Diagnostic control: this rig has no decision sequence, so a Reaction
    asked after the die holds before it; as if it could be asked."""
    monkeypatch.setattr(steps, "can_decide", lambda: True)


# Monk 19 is the highest level before Body and Mind (Monk 20) changes the
# scores this rule reads; that increase is the ability-score path's.
@pytest.mark.parametrize("level", [3, 19])
@pytest.mark.parametrize(
    ("items", "ac", "source"),
    [
        pytest.param((), 15, MONK_UNARMORED, id="unarmored"),  # 10 + 2 + 3
        # Inert behind a Shield; no Shield training, so no +2.
        pytest.param((SHIELD,), 12, "play.d20_tests/base_ac", id="shield"),
        pytest.param((LEATHER,), 13, "equipment.armor.leather_armor", id="leather"),
    ],
)
def test_beneath_deflect_attacks_a_monks_armor_class_reads_unarmored_defense(
    level: int,
    items: tuple[Any, ...],
    ac: int,
    source: str,
) -> None:
    """Typed, Deflect Attacks is answered after the hit and the Armor Class
    is read; untyped, the same monk's Armor Class still refuses naming it."""
    monk = _monk(level, items)
    assert DEFLECT in hit_defense.executable_features(monk)
    read = defense.armor_class(monk)
    assert (read.value, read.source) == (ac, source), read
    untyped = _monk(level, items, deflect_typed=False)
    assert hit_defense.executable_features(untyped) == frozenset()
    with pytest.raises(AdjudicationRefusal, match=DEFLECT):
        defense.armor_class(untyped)


def test_lifting_deflect_attacks_a_monk_3_turn_reads_unarmored_defense(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The goblin's Scimitar (a 10: 14 total) against an unarmored Monk 3.
    This rig cannot ask a question after the die, so typed Deflect Attacks
    still refuses before any die, nothing written. With that hold alone
    lifted, the GameMaster's facts are required before any die; stated, the
    Turn is delivered against AC 15 and misses, so nothing is asked."""
    _faces(monkeypatch, {"d20": 10, "d6": 3})
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    rig, adjudication = _rig(session_factory, monkeypatch, _monk(3), goblin, ())
    try:
        _refused_before_any_die(
            rig,
            adjudication,
            _foes_turn(rig, goblin, "Scimitar"),
            f"{DEFLECT} can change attacks against it and is not executable here",
        )
        _lift_post_roll_hold(monkeypatch)
        _refused_before_any_die(
            rig,
            adjudication,
            _foes_turn(rig, goblin, "Scimitar"),
            "Deflect Attacks can answer this attack: state hit_defense",
        )
        stated = _foes_turn(rig, goblin, "Scimitar")
        stated[1]["hit_defense"] = {"sees_attacker": True, "redirect_within": []}
        audited = _delivered(rig, adjudication, stated)
        [attack] = [p for p in audited if "target_ac" in p]
        assert (attack["target_ac"], attack["hit"]) == (15, False), attack
    finally:
        rig.orch.close()


# -- Shadowy Form in Darkness beneath the sight guard (feats.md) ------------


@pytest.mark.parametrize(
    ("creature", "entry", "dealt", "taken", "ranged_sense"),
    [
        # Mace: 1d6 + 2 Bludgeoning (3) plus 1d4 Radiant (2). C29 prints the
        # Priest Acolyte no sense: its sight into Darkness needs no range.
        pytest.param("priests.priest_acolyte", "Mace", 5, 3, False, id="mace-radiant"),
        # Bone Cudgel: 1d6 + 3 Bludgeoning (4) plus 1d4 Psychic (2). The
        # Grimlock's printed Blindsight 30 decides by range.
        pytest.param(
            "grimlock.grimlock", "Bone Cudgel", 6, 4, True, id="cudgel-psychic"
        ),
    ],
)
def test_lifting_the_sight_guard_shadowy_form_resists_in_darkness(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    creature: str,
    entry: str,
    dealt: int,
    taken: int,
    ranged_sense: bool,
) -> None:
    """In Darkness each side's sight is judged on its senses (vision typed,
    C28+): where a printed sense's range decides, the distance unstated
    refuses before any die. Stated (melee, 5 ft), the delivered Turn carries
    the light into damage: the Bludgeoning part is halved and the Radiant or
    Psychic part stays whole, and the sheet loses exactly that."""
    _faces(monkeypatch, {"d20": 15, "d6": 1, "d4": 2})
    foe = _creature(f"monsters.{creature}", hp=30)
    rig, adjudication = _rig(session_factory, monkeypatch, _night_spirit(), foe)
    try:
        if ranged_sense:
            _refused_before_any_die(
                rig,
                adjudication,
                _foes_turn(rig, foe, entry, target_light="darkness"),
                "distance",
            )
        before = _stored(rig).stored.state.hit_points
        assert before is not None
        audited = _delivered(
            rig,
            adjudication,
            _foes_turn(rig, foe, entry, target_light="darkness", distance_ft=5),
        )
        hit = _hit(audited)
        assert (hit["rolled"], hit["taken"]) == (dealt, taken), hit
        after = _stored(rig).stored.state.hit_points
        assert after is not None and after.current == before.current - taken
    finally:
        rig.orch.close()


# -- Stroke of Luck on Initiative beneath Thief's Reflexes (classes.md:7050,
#    7094; playing-the-game.md:190, 891) --------------------------------------


def test_beneath_thiefs_reflexes_a_rogue_20s_initiative_rolls_without_stroke_of_luck(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stroke of Luck turns a *failed* D20 Test into a 20; a D20 Test fails
    only against a target number, and Initiative is a Dexterity check with
    none, so it cannot reach Initiative. Beneath Thief's Reflexes the Rogue
    20's Initiative rolls flat, while a check against a DC still refuses
    naming Stroke of Luck. Bypassing the deliberate exclusion shows the
    guard would otherwise catch it."""
    rogue = _character(
        {
            "cls": "classes.rogue",
            "sub": "classes.rogue.thief",
            "level": 20,
            "species": "human",
        }
    )
    assert rogue.index is not None
    certificate = certify(Operation.INITIATIVE, rogue.index)
    with pytest.raises(AdjudicationRefusal, match=THIEFS_REFLEXES):
        checks.initiative_check(rogue, certificate)

    monkeypatch.setattr(
        checks,
        "INITIATIVE_CONTRIBUTORS",
        checks.INITIATIVE_CONTRIBUTORS - {THIEFS_REFLEXES},
    )
    prepared = checks.initiative_check(rogue, certificate)
    assert prepared.expression == "1d20"
    assert prepared.advantage_sources == ()
    assert prepared.breakdown == {"dexterity_modifier": 2}
    assert not any(STROKE_OF_LUCK in key for key in prepared.authorities)

    strength = _op("difficulty_check", ability="strength", difficulty="easy")
    with pytest.raises(AdjudicationRefusal, match=STROKE_OF_LUCK):
        checks.prepare(strength, rogue)

    beyond = checks._beyond
    monkeypatch.setattr(checks, "_beyond", lambda *a: beyond(*a) - {STROKE_OF_LUCK})
    with pytest.raises(AdjudicationRefusal, match=STROKE_OF_LUCK):
        checks.initiative_check(rogue, certificate)
