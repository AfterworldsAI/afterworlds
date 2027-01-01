"""#231 M2 (PR #268 Codex P2): one attack's sight governs every reader of
"the target can see the attacker".

The attack's sight both ways (:func:`.vision.attack_sight`: computed from
light, senses and conditions, or the GameMaster's statement where the engine
has no answer) sets the unseen attacker's Advantage. Uncanny Dodge ("an
attacker that you can see", ``classes.md``:7012), Dodge's Disadvantage ("if
you can see the attacker", ``rules-glossary.md``:754) and Redirect Attack ("a
creature the goblin can see", ``monsters-A-Z.md``:7487) read that same
answer: a ``hit_defense.sees_attacker`` contradicting it is refused before
any die, and Redirect is ruled out exactly where the goblin can't see. A
defense that needs no sight (Deflect Attacks) is never blocked by it.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import GrantSource, SenseGrant
from afterworlds.pipeline.rpg import dodge, vision
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.rpg.test_m2_hit_defense import UD, _attack, _monk, _rogue, _Table
from tests.pipeline.rpg.test_retaliation import _play, _refusal
from tests.pipeline.rpg.test_weapon_attacks import _creature

DARK = {"attacker_light": "darkness", "distance_ft": 5}


def _senses(hero: TurnCharacter, *grants: tuple[str, int]) -> Any:
    senses = tuple(
        SenseGrant(sense_record_key=k, range_feet=r, source=GrantSource(record_key=k))
        for k, r in grants
    )
    state = hero.stored.state.model_copy(update={"senses": senses})
    return dataclasses.replace(
        hero, stored=dataclasses.replace(hero.stored, state=state)
    )


def _invisible(subject: Any) -> Any:
    from tests.pipeline.rpg.test_prose_holds import _cond, _set

    return _set(subject, conditions=(_cond(ConditionKind.INVISIBLE),))


def _contradiction(refusal: AdjudicationRefusal) -> None:
    assert refusal.kind is RefusalKind.INVALID_SELECTION, refusal
    assert "sees_attacker" in refusal.detail, refusal.detail


# --- Uncanny Dodge, through the delivered Turn ------------------------------


def test_codex_darkness_with_no_sense_offers_no_uncanny_dodge() -> None:
    """The review's case: a sightless Rogue bitten from Darkness. The roll's
    sight says unseen; a statement that it sees is refused before any die,
    and the true statement plays the full hit with nothing offered."""
    hero, wolf = _senses(_rogue()), _creature()
    _contradiction(_refusal(hero, [_attack(wolf, hero, sees=True, **DARK)], wolf))
    table = _Table((), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero, sees=False, **DARK)], table, wolf)
    assert table.asked == []
    played = json.loads(record.modifiers_json)
    assert "play.combat/unseen_attacker" in played["advantage_sources"]


@pytest.mark.parametrize(
    ("grants", "facts"),
    [
        (((vision.DARKVISION, 60),), DARK),  # Darkvision in Darkness
        (((vision.BLINDSIGHT, 10),), {"distance_ft": 5}),  # an Invisible wolf
        (((vision.TRUESIGHT, 30),), {"distance_ft": 5}),
    ],
)
def test_a_special_sense_that_sees_keeps_uncanny_dodge(
    grants: tuple[tuple[str, int], ...], facts: dict[str, Any]
) -> None:
    hero = _senses(_rogue(), *grants)
    wolf = _creature() if "attacker_light" in facts else _invisible(_creature())
    table = _Table((f"take:{UD}",), (19,), damage=5)
    _play(hero, [_attack(wolf, hero, sees=True, **facts)], table, wolf)
    assert len(table.asked) == 1
    _contradiction(_refusal(hero, [_attack(wolf, hero, sees=False, **facts)], wolf))


def test_an_invisible_attacker_unseen_by_darkvision_is_refused_as_seen() -> None:
    hero, wolf = _senses(_rogue(), (vision.DARKVISION, 60)), _invisible(_creature())
    _contradiction(
        _refusal(hero, [_attack(wolf, hero, sees=True, distance_ft=5)], wolf)
    )


def test_the_gamemasters_occlusion_governs_where_the_engine_has_no_answer() -> None:
    """Through a Heavily Obscured space the sight is the GameMaster's
    (target_sees_attacker): Uncanny Dodge follows that statement."""
    hero, wolf = _senses(_rogue(), (vision.DARKVISION, 60)), _creature()
    fog = {"through_heavily_obscured": True, "distance_ft": 5}
    occluded = {**fog, "target_sees_attacker": False, "attacker_sees_target": True}
    _contradiction(_refusal(hero, [_attack(wolf, hero, sees=True, **occluded)], wolf))
    seen = {**fog, "target_sees_attacker": True, "attacker_sees_target": True}
    table = _Table((f"take:{UD}",), (19,), damage=5)
    _play(hero, [_attack(wolf, hero, sees=True, **seen)], table, wolf)
    assert len(table.asked) == 1


def test_a_sight_independent_defense_is_not_blocked() -> None:
    """Deflect Attacks reads no sight: a sightless Monk in Darkness is still
    offered it, whatever sees_attacker says."""
    for sees in (False, True):
        hero, wolf = _senses(_monk()), _creature()
        table = _Table(("decline",), (19,), damage=5)
        _play(hero, [_attack(wolf, hero, sees=sees, **DARK)], table, wolf)
        assert len(table.asked) == 1


# --- Dodge ----------------------------------------------------------------


def _dodger(*grants: tuple[str, int]) -> Any:
    from tests.pipeline.rpg.test_m2_dodge import _dodging

    hero, _ = _dodging()
    return _senses(hero, *grants)


def _bitten(hero: Any, sees: bool, **facts: Any) -> Any:
    from afterworlds.models.rpg import HitDefense
    from afterworlds.pipeline.rpg import creature_attacks
    from tests.pipeline.rpg.test_creature_attacks import _bite
    from tests.pipeline.rpg.test_m2_dodge import _ref

    wolf = _creature(hp=40)
    proposal = _bite(wolf, _ref(hero), **facts).model_copy(
        update={"hit_defense": HitDefense(sees_attacker=sees)}
    )
    return creature_attacks.prepare(
        proposal, hero, {("creature", str(wolf.subject_id)): wolf}
    )


def test_dodge_reads_the_attacks_sight() -> None:
    blind = _dodger()
    with pytest.raises(AdjudicationRefusal) as caught:
        _bitten(blind, True, **DARK)
    _contradiction(caught.value)
    assert dodge.SOURCE not in _bitten(blind, False, **DARK).disadvantage_sources
    seer = _dodger((vision.DARKVISION, 60))
    assert dodge.SOURCE in _bitten(seer, True, **DARK).disadvantage_sources
    with pytest.raises(AdjudicationRefusal) as caught:
        _bitten(seer, False, **DARK)
    _contradiction(caught.value)


def test_a_dodger_with_blindsight_sees_an_invisible_attacker() -> None:
    """The recorded-Invisible shortcut no longer denies a sense that sees it;
    without the sense, a claim to see it is still refused."""
    from afterworlds.models.rpg import HitDefense
    from afterworlds.pipeline.rpg import creature_attacks
    from tests.pipeline.rpg.test_creature_attacks import _bite
    from tests.pipeline.rpg.test_m2_dodge import _ref

    for grants, sees in ((((vision.BLINDSIGHT, 10),), True), ((), False)):
        hero, wolf = _dodger(*grants), _invisible(_creature(hp=40))
        proposal = _bite(wolf, _ref(hero), distance_ft=5).model_copy(
            update={"hit_defense": HitDefense(sees_attacker=sees)}
        )
        found = creature_attacks.prepare(
            proposal, hero, {("creature", str(wolf.subject_id)): wolf}
        )
        assert (dodge.SOURCE in found.disadvantage_sources) is sees


# --- Redirect Attack ----------------------------------------------------------


def test_redirect_attack_follows_the_goblins_computed_sight() -> None:
    """Magical Darkness the Goblin Boss's Darkvision can't pierce: it can't
    see the attacker, so Redirect is ruled out and the attack plays; within
    its Darkvision, or stated seen where the engine has no answer, it holds."""
    from tests.pipeline.rpg.test_m1_hit_reactions import (
        CLUB,
        GOBLIN_BOSS,
        _attacker,
        _dice,
        _foe,
        _named,
        _proposal,
        _refused,
        _run,
    )

    goblin, wizard = _foe(GOBLIN_BOSS), _attacker(CLUB)
    magical = _proposal(goblin, CLUB, attacker_light="magical_darkness", distance_ft=5)
    played = json.loads(
        _run(wizard, goblin, magical, _dice((19, 19), (3,))).modifiers_json
    )
    assert "play.combat/unseen_attacker" in played["advantage_sources"]
    for facts in (
        {"attacker_light": "darkness", "distance_ft": 5},
        {
            "through_heavily_obscured": True,
            "distance_ft": 5,
            "target_sees_attacker": True,
            "attacker_sees_target": True,
        },
    ):
        refusal = _refused(
            RefusalKind.UNSUPPORTED_CAPABILITY,
            wizard,
            goblin,
            _proposal(goblin, CLUB, **facts),
        )
        _named(refusal, "Redirect Attack")
    occluded = _proposal(
        goblin,
        CLUB,
        through_heavily_obscured=True,
        distance_ft=5,
        target_sees_attacker=False,
        attacker_sees_target=True,
    )
    assert _run(wizard, goblin, occluded, _dice((19, 19), (3,))).total is not None
