"""#231 M1 AC2 (CRD Issue 15d): an open increase that may raise Dexterity
blocks only an Armor Class that adds Dexterity.

Heavy armor sets AC without Dexterity (``equipment.md``: Chain Mail, "16");
Medium and Light armor and the unarmored base add it. A legal Fighter 1 with
the Soldier's increase (Strength, Dexterity, Constitution) unrecorded: in Chain
Mail a Goblin Warrior's Scimitar is resolved against AC 16 on a delivered Turn;
in Scale Mail, or unarmored, the same Turn fails closed before any die naming
the Soldier, nothing written. Seam tests show the same through
``defense.armor_class`` and the adapter.

Likewise an unchosen base is read only to settle an unmade Only One Base AC
choice: an unarmored Barbarian 1 with the Sage's increase (Constitution,
Intelligence, Wisdom) unrecorded that records the ordinary base plays (10 +
Dex) without reading Unarmored Defense's Constitution; recording Unarmored
Defense, or nothing, refuses before any die naming the Sage.

Each character stores the level-1 maximum its class and recorded Constitution
state (``character-creation.md``: the Hit Die's maximum plus the
Constitution modifier), not the builder's 7. That is the least maximum the
open increase allows. The Soldier Fighter has base Constitution 14 (a legal
base, 3 to 18), giving d10 + 2 = 12; the Sage Barbarian has 13, giving
d12 + 1 = 13. The Goblin Warrior's Scimitar at its most is a Critical with
Advantage: 2d6 + 2 + 2d4 = 22 (``monsters-A-Z.md``:7394). That cannot pass
0 by either maximum, so no outcome here turns on the unmade choice. At
base Constitution 12 (11 HP) it could; that refusal of an understated
maximum is ``test_m1_open_maximum_turn``'s.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, HitPointGain, HitPoints
from afterworlds.pipeline.rpg import defense, grants, sheet_legality
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from tests.pipeline.orchestrator.test_m1_contributor_turns import (
    _faces,
    _refused_before_any_die,
)
from tests.pipeline.orchestrator.test_m1_priority_defenses import (
    _delivered,
    _foes_turn,
    _rig,
)
from tests.pipeline.orchestrator.test_relentless_fall_turn import (
    rolled,  # noqa: F401 (the backend-dice fixture)
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_rage_combat import _Dice
from tests.pipeline.rpg.test_rage_target_provenance import _bitten
from tests.pipeline.rpg.test_weapon_attacks import _creature, _wielded
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character, rebackgrounded

SOLDIER = "character_origins.soldier"
SAGE = "character_origins.sage"
CHAIN = _wielded("equipment.armor.chain_mail")  # Heavy: 16, no Dexterity
SCALE = _wielded("equipment.armor.scale_mail")  # Medium: 14 + Dex (max 2)
#: The Hit Die's maximum at level 1 (``classes.md``, each class's Core Traits).
LEVEL_1 = {"classes.fighter": 10, "classes.barbarian": 12}
#: The Scimitar's most: 1d6 + 2, plus 1d4 with Advantage, the dice doubled
#: on a Critical Hit (``monsters-A-Z.md``:7394).
SCIMITAR_MOST = 2 * 6 + 2 + 2 * 4


def _at_full(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """*state* at the full level-1 maximum its build states from its class
    and recorded Constitution (the open increase unchosen), checked against
    the Hit Die's maximum plus the Constitution modifier."""
    (cls,) = state.classes or ()
    index = selected_index()
    state = state.model_copy(
        update={"hit_point_gains": (HitPointGain(method="level_1"),)}
    )
    maximum, why = sheet_legality.stated_maximum(index, state)
    constitution = grants.ability_score(index, state, AbilityScore.CONSTITUTION)[0]
    assert maximum == LEVEL_1[cls.class_record_key] + (constitution - 10) // 2, why
    # The open increase only raises it, so no Scimitar hit can reach it.
    assert SCIMITAR_MOST - maximum < maximum
    return state.model_copy(
        update={"hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0)}
    )


def _soldier(*items: Any, increase: bool = False) -> TurnCharacter:
    """A legal Soldier Fighter 1 wearing *items*; its background increase
    recorded only when *increase*."""
    index = selected_index()
    state = rebackgrounded(
        index,
        legal_character(index, "classes.fighter", 1, hit_die=DieSize.D10),
        SOLDIER,
    )
    if not increase:
        kept = tuple(
            a for a in state.ability_adjustments or () if a.source.record_key != SOLDIER
        )
        state = state.model_copy(update={"ability_adjustments": kept})
    scores = state.ability_scores
    assert scores is not None
    state = state.model_copy(
        update={"ability_scores": scores.model_copy(update={"constitution": 14})}
    )
    return srd_character(_at_full(state), items=items, index=index)


def test_heavy_armor_reads_no_dexterity_an_open_increase_may_raise() -> None:
    ac = defense.armor_class(_soldier(CHAIN))
    assert (ac.value, ac.source) == (16, "equipment.armor.chain_mail")
    assert "dexterity_modifier" not in ac.breakdown


@pytest.mark.parametrize(
    "items", [pytest.param((SCALE,), id="medium"), pytest.param((), id="unarmored")]
)
def test_an_armor_class_adding_dexterity_still_refuses(items: tuple[Any, ...]) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(_soldier(*items))
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert SOLDIER in caught.value.detail and "dexterity" in caught.value.detail


def test_the_adapter_resolves_against_heavy_armor_and_refuses_medium_first() -> None:
    """Seam: the bite hits AC 16 in Chain Mail; in Scale Mail it refuses
    before any die."""
    assert _bitten(_soldier(CHAIN), 19)["hit"] is True
    dice = _Dice(19, (4,))
    with pytest.raises(AdjudicationRefusal) as caught:
        _bitten(_soldier(SCALE), 19, dice)
    assert SOLDIER in caught.value.detail
    assert dice.events == []


@pytest.mark.parametrize(
    ("items", "increase", "ac"),
    [
        pytest.param((CHAIN,), False, 16, id="heavy-open"),
        pytest.param((SCALE,), False, None, id="medium-open"),
        pytest.param((), False, None, id="unarmored-open"),
        # Control: recorded, the Dexterity-bearing armor plays as usual.
        pytest.param((SCALE,), True, "dex", id="medium-recorded"),
    ],
)
def test_a_scimitar_against_a_soldier_with_an_open_increase(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    items: tuple[Any, ...],
    increase: bool,
    ac: int | str | None,
) -> None:
    """The Goblin Warrior's Scimitar (15 + 4 = 19) on a delivered Turn."""
    _faces(monkeypatch, {"d20": 15, "d6": 3})
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    soldier = _soldier(*items, increase=increase)
    rig, adjudication = _rig(session_factory, monkeypatch, soldier, goblin, items)
    try:
        proposals = _foes_turn(rig, goblin, "Scimitar")
        if ac is None:
            _refused_before_any_die(rig, adjudication, proposals, SOLDIER)
            return
        audited = _delivered(rig, adjudication, proposals)
        [attack] = [p for p in audited if "target_ac" in p]
        expected = defense.armor_class(soldier).value if ac == "dex" else ac
        assert attack["target_ac"] == expected, attack
        assert attack["hit"] is (expected <= 19)
    finally:
        rig.orch.close()


def _barbarian(choice: str | None) -> TurnCharacter:
    """A legal unarmored Sage Barbarian 1, the Sage's increase unrecorded;
    *choice* its recorded base AC (``None``: none recorded)."""
    index = selected_index()
    state = legal_character(
        index, "classes.barbarian", 1, hit_die=DieSize.D12
    ).model_copy(
        update={
            "ability_adjustments": (),
            "base_armor_class": (
                None if choice is None else validation.base_armor_class_of(choice)
            ),
        }
    )
    return srd_character(_at_full(state), index=index)


def test_a_recorded_ordinary_base_reads_no_unchosen_alternative() -> None:
    target = _barbarian("default")
    ac = defense.armor_class(target)
    assert ac.source == "/".join(defense._BASE_AC)
    assert set(ac.breakdown) <= {"base", "dexterity_modifier"}
    scores = target.stored.state.ability_scores
    assert scores is not None
    assert ac.value == 10 + (scores.dexterity - 10) // 2


@pytest.mark.parametrize(
    "choice",
    [
        pytest.param("unarmored_defense", id="chosen-alternative"),
        pytest.param(None, id="unmade-choice"),
    ],
)
def test_a_base_reading_constitution_still_refuses(choice: str | None) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(_barbarian(choice))
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert SAGE in caught.value.detail and "constitution" in caught.value.detail


@pytest.mark.parametrize(
    "choice",
    [
        pytest.param("default", id="ordinary-plays"),
        pytest.param("unarmored_defense", id="alternative-refuses"),
    ],
)
def test_a_scimitar_against_a_barbarian_with_an_open_sage_increase(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, choice: str
) -> None:
    _faces(monkeypatch, {"d20": 15, "d6": 3})
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    barbarian = _barbarian(choice)
    rig, adjudication = _rig(session_factory, monkeypatch, barbarian, goblin, ())
    try:
        proposals = _foes_turn(rig, goblin, "Scimitar")
        if choice != "default":
            _refused_before_any_die(rig, adjudication, proposals, SAGE)
            return
        audited = _delivered(rig, adjudication, proposals)
        [attack] = [p for p in audited if "target_ac" in p]
        assert attack["target_ac"] == defense.armor_class(barbarian).value, attack
    finally:
        rig.orch.close()
