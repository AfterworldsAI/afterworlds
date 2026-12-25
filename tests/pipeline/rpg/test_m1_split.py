"""#231 M1: Split (Black Pudding, Ochre Jelly) and Relentless Endurance's
Temporary Hit Points in a Turn's summed bounds.

Split (``monsters-A-Z.md``:1936, :12494) is not executed: damage its
Reaction could answer refuses before any die; damage it cannot answer plays.
"""

from __future__ import annotations

import dataclasses
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    HitPoints,
    InitiativeEntry,
    SubjectReference,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import DiceResult
from afterworlds.pipeline.rpg import creature_rewards, damage, split
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.creature_attacks import _attack_fact
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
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
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_m1_playability import _reaction_taken
from tests.pipeline.rpg.test_masteries import _actor_turn_service
from tests.pipeline.rpg.test_masteries import _fighter as _mastery_fighter
from tests.pipeline.rpg.test_relentless_endurance_c24 import _orc
from tests.pipeline.rpg.test_weapon_attacks import (
    _attacker,
    _creature,
    _dice,
    _proposal,
    _refused,
    _run,
)
from tests.rpg_characters import item
from tests.services.dnd5e_state.builders import real_index

PUDDING = "monsters.black_pudding.black_pudding"
JELLY = "monsters.ochre_jelly.ochre_jelly"
HELD = "the target's Split can answer this damage with a Reaction"
CLUB = dataclasses.replace(item("equipment.weapons.club"), equipped=True)
HANDAXE = dataclasses.replace(item("equipment.weapons.handaxe"), equipped=True)


def _ooze(
    current: int,
    maximum: int = 52,
    template: str = JELLY,
    temporary: int = 0,
    **state: Any,
) -> Any:
    foe = _creature(template, hp=current)
    hp = HitPoints(current=current, maximum=maximum, temporary=temporary)
    new = foe.stored.state.model_copy(update={"hit_points": hp, **state})
    return dataclasses.replace(foe, stored=dataclasses.replace(foe.stored, state=new))


def _held(refusal: AdjudicationRefusal) -> None:
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert refusal.detail.startswith(HELD)
    # Nothing hidden: no template, Hit Points or bound.
    assert "jelly" not in refusal.detail and "pudding" not in refusal.detail
    assert not any(ch.isdigit() for ch in refusal.detail)


def _modifiers(record: Any) -> dict[str, Any]:
    return json.loads(record.modifiers_json)  # type: ignore[no-any-return]


# ---------------------------------------------------------------------------
# Authority
# ---------------------------------------------------------------------------


def test_the_holders_are_the_bound_placement_and_the_terms_the_source() -> None:
    """The two C26 templates typing ``inherits_creator_count`` hold it; the
    reviewed 10 Hit Points, sizes and types are the pinned source's, and
    Lightning and Slashing are both Immunities ("subjected to" holds at 0)."""
    index = real_index()
    holders = {
        k
        for k in index.records
        if k.startswith("monsters.")
        and split.holds(_creature(k, hp=50))  # template read only
    }
    assert holders == {PUDDING, JELLY} == set(split.TERMS)
    root = Path(__file__).resolve().parents[3] / "docs/sources/community"
    lines = (
        (root / "dnd-5e-srd-markdown/monsters-A-Z.md")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    for line, name in ((1936, "pudding"), (12494, "jelly")):
        text = lines[line - 1]
        assert text.startswith("**_Split._** _Trigger:_ While the " + name)
        assert "is Large or Medium and has 10+ Hit Points" in text
        assert "becomes Bloodied or is subjected to Lightning or Slashing" in text
        assert "acts on its Initiative" in text
    assert (
        "Lightning, Slashing;" in lines[1909] and "Lightning, Slashing;" in lines[12470]
    )
    terms = split.TERMS[JELLY]
    assert terms.minimum_hit_points == 10
    assert {t.value for t in terms.damage_types} == {"lightning", "slashing"}
    assert {s.value for s in terms.sizes} == {"large", "medium"}


# ---------------------------------------------------------------------------
# The weapon route: Slashing, and its inapplicable controls
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("current", [52, 10])
def test_a_slashing_attack_refuses_before_any_die(current: int) -> None:
    """A thrown Handaxe on the jelly, at full and at exactly 10 Hit Points
    ("has 10+"; 9 plays below). (Any weapon hit on the pudding is held
    earlier by its Corrosive Form: :func:`test_lightning_on_the_pudding`.)"""
    foe = _ooze(current)
    thrown = _proposal(
        foe,
        HANDAXE,
        range="within_normal_range",
        thrown=True,
        hostiles_within_5_feet=(),
    )
    _held(_refused(RefusalKind.UNSUPPORTED_CAPABILITY, _attacker(HANDAXE), foe, thrown))


def _breath_on(foe: TurnCreature) -> tuple[Any, dict[tuple[str, str], Any]]:
    from afterworlds.models.enums import RollVisibility
    from afterworlds.models.rpg import CreatureSaveEffectSelection, RollProposal
    from tests.pipeline.rpg.test_creature_attacks import _ref

    wyrmling = _creature("monsters.blue_dragons.blue_dragon_wyrmling", hp=65)
    state = wyrmling.stored.state.model_copy(update={"usage_counters": ()})
    wyrmling = dataclasses.replace(
        wyrmling, stored=dataclasses.replace(wyrmling.stored, state=state)
    )
    breath = RollProposal(
        check_label="Lightning Breath",
        subsystem_tag="save_effect",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(wyrmling), entry="Lightning Breath", targets=(_ref(foe),)
        ),
    )
    return breath, {("creature", str(c.subject_id)): c for c in (wyrmling, foe)}


def test_lightning_on_the_pudding() -> None:
    """Lightning Breath on an unhurt pudding refuses before any die; with its
    Reaction taken it is checked as any save effect."""
    foe = _ooze(68, 68, PUDDING)
    breath, subjects = _breath_on(foe)
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(breath, _attacker(), subjects)
    _held(caught.value)
    wyrmling = next(s for s in subjects.values() if s is not foe)
    taken = _reaction_taken(wyrmling, foe)
    D20RulesSystemAdapter().require_supported(breath, _attacker(), subjects, taken)


def test_slashing_plays_where_split_cannot_answer() -> None:
    """9 Hit Points; the Reaction taken; Incapacitated: the hit lands and the
    Immunity takes it all."""
    attacker = _attacker(HANDAXE)
    down = ConditionInstance(
        instance_id="split-down",
        condition=ConditionKind.INCAPACITATED,
        visibility="visible",  # type: ignore[arg-type]
    )
    spent = _ooze(52)
    for foe, document in (
        (_ooze(9), None),
        (spent, _reaction_taken(attacker, spent)),
        (_ooze(52, conditions=(down,)), None),
    ):
        record = D20RulesSystemAdapter().resolve_roll(
            _proposal(foe, HANDAXE),
            attacker,
            None,
            _dice((15,), (3,)),
            gm_cheating=False,
            subjects={("creature", str(foe.subject_id)): foe},
            coordination=document,
        )
        assert record.outcome in ("success", "critical_success")
        assert _modifiers(record)["damage"]["taken"] == 0


def test_bludgeoning_on_a_bloodied_jelly_deals_its_damage() -> None:
    """Already Bloodied (20 of 52) it cannot become so: a Club hit plays."""
    foe = _ooze(20)
    record = _run(_attacker(CLUB), foe, _proposal(foe, CLUB), _dice((15,), (3,)))
    assert _modifiers(record)["damage"]["taken"] > 0


@pytest.mark.parametrize(
    ("current", "temporary", "spent", "held"),
    [
        (52, 0, False, False),  # unhurt
        (35, 0, False, False),  # earlier damage: 35 - 8 = 27, above 26
        (34, 0, False, True),  # 34 - 8 = 26: it can be Bloodied
        (34, 1, False, False),  # 1 Temporary HP absorbs: 34 - 7 = 27
        (34, 0, True, False),  # its Reaction already taken
    ],
)
def test_a_bounded_club_hit_holds_only_where_it_can_bloody(
    current: int, temporary: int, spent: bool, held: bool
) -> None:
    """The weapon route now bounds a Split holder (``attacks._most``): Wizard
    3, Str 8, Club 1d4, at most 8 (both dice of a Critical Hit, a negative
    modifier never added to the bound). Half of 52 is 26."""
    attacker = _attacker(CLUB)
    foe = _ooze(current, temporary=temporary)
    proposal = _proposal(foe, CLUB)
    if held:
        _held(_refused(RefusalKind.UNSUPPORTED_CAPABILITY, attacker, foe, proposal))
        return
    record = D20RulesSystemAdapter().resolve_roll(
        proposal,
        attacker,
        None,
        _dice((19,), (4,)),  # a hit, the die's top face
        gm_cheating=False,
        subjects={("creature", str(foe.subject_id)): foe},
        coordination=_reaction_taken(attacker, foe) if spent else None,
    )
    assert _modifiers(record)["damage"]["taken"] > 0


def test_graze_is_slashing_and_follows_the_reaction() -> None:
    """Graze (Greatsword or Glaive, both Slashing) deals damage on a miss:
    with the jelly's Reaction available the attack refuses before any die;
    with it taken, the miss grazes and the Immunity takes it all."""
    from tests.pipeline.rpg.test_masteries import GREATSWORD

    fighter = _mastery_fighter("greatsword", items=(GREATSWORD,))
    foe = _ooze(52)
    proposal = _proposal(foe, GREATSWORD, mastery=True)
    _held(_refused(RefusalKind.UNSUPPORTED_CAPABILITY, fighter, foe, proposal))
    record = D20RulesSystemAdapter().resolve_roll(
        proposal,
        fighter,
        None,
        _dice((2,)),
        gm_cheating=False,
        subjects={("creature", str(foe.subject_id)): foe},
        coordination=_reaction_taken(fighter, foe),
    )
    mastery = _modifiers(record)["mastery"]
    assert record.outcome == "failure" and mastery["mastery"] == "graze"
    assert mastery["damage"]["taken"] == 0


def _light_pair(foe: TurnCreature) -> tuple[Any, int]:
    """A Fighter's Club then Light extra Dagger on *foe* in one Turn, and
    each one's bound: 8 (two d4 faces) plus a positive Strength modifier."""
    from afterworlds.ingestion.mechanical.representation import AbilityScore
    from afterworlds.pipeline.rpg.attacks import ability_score
    from tests.pipeline.rpg.test_masteries import DAGGER
    from tests.pipeline.rpg.test_weapon_attacks import hands_for

    fighter = _mastery_fighter("dagger", items=(CLUB, DAGGER))
    assert fighter.index is not None
    score, _ = ability_score(fighter.index, fighter.stored.state, AbilityScore.STRENGTH)
    hands = hands_for(CLUB, DAGGER)
    turn = (
        fighter,
        [foe],
        _proposal(foe, CLUB, hands=hands),
        _proposal(foe, DAGGER, extra="light", ability="strength", hands=hands),
    )
    return turn, 8 + max(0, (score - 10) // 2)


def test_a_light_extra_attack_is_judged_on_the_turns_summed_bounds() -> None:
    """The secondary attack: on 26 + 2 bounds of 52 the Club passes alone
    and the Dagger, judged on what the Club can leave, refuses before any
    die; one more Hit Point and both roll and deal damage."""
    _, bound = _light_pair(_ooze(52))
    turn, _ = _light_pair(_ooze(26 + 2 * bound))
    with pytest.raises(AdjudicationRefusal) as caught:
        _actor_turn_service(*turn)
    _held(caught.value)
    turn, _ = _light_pair(_ooze(27 + 2 * bound))
    result, dice = _actor_turn_service(*turn)
    assert dice.roll.call_args_list
    assert all(_modifiers(p)["damage"]["taken"] > 0 for p in result.proposals)


# ---------------------------------------------------------------------------
# A bounded route: the creature attack, and the Bloodied boundary
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("charged", "held"), [(False, False), (True, True)])
def test_an_unreachable_charge_term_does_not_count(charged: bool, held: bool) -> None:
    """The Rhinoceros's Gore adds Piercing damage only after a 20-foot charge
    (stated before any die). Without one the term can't be dealt, so the
    bound is the Gore's alone; with one, the jelly can be Bloodied."""
    rhino = _creature("animals.rhinoceros", hp=45)
    fact = _attack_fact(rhino, "Gore")
    assert fact.hit_effect is not None and fact.hit_effect.conditional_damage
    extra = fact.hit_effect.conditional_damage.term
    alone = damage.most_damage(fact.hit_damage)
    both = damage.most_damage([*fact.hit_damage, extra])
    assert alone is not None and both is not None and alone < both
    # Unhurt at twice the charged bound: with the charge it reaches half
    # exactly; without, it stays above.
    current = maximum = 2 * both
    assert 2 * (current - both) <= maximum < 2 * (current - alone)
    foe = _ooze(current, maximum)
    subjects = {("creature", str(c.subject_id)): c for c in (rhino, foe)}
    gore = _bite(rhino, foe, entry="Gore", moved_straight_toward_target=charged)
    if held:
        with pytest.raises(AdjudicationRefusal) as caught:
            D20RulesSystemAdapter().require_supported(gore, _attacker(), subjects)
        _held(caught.value)
    else:
        D20RulesSystemAdapter().require_supported(gore, _attacker(), subjects)


def _rat_bound() -> int:
    rat = _creature("animals.giant_rat", hp=7)
    found = damage.most_damage(_attack_fact(rat, "Bite").hit_damage)
    assert found == 11  # 1d4 + 3, its die doubled for a Critical Hit
    return found


@pytest.mark.parametrize(("current", "held"), [(52, False), (38, False), (37, True)])
def test_a_bite_holds_only_where_it_can_bloody(current: int, held: bool) -> None:
    """Half of 52 is 26: from 37 the bite's 11 can reach it, from 38 not."""
    assert 2 * (37 - _rat_bound()) <= 52 < 2 * (38 - _rat_bound())
    rat, foe = _creature("animals.giant_rat", hp=7), _ooze(current)
    subjects = {("creature", str(c.subject_id)): c for c in (rat, foe)}
    call = (_bite(rat, foe), _attacker(), subjects)
    if held:
        with pytest.raises(AdjudicationRefusal) as caught:
            D20RulesSystemAdapter().require_supported(*call)
        _held(caught.value)
    else:
        D20RulesSystemAdapter().require_supported(*call)


def test_a_played_bite_leaves_no_death_and_no_reward() -> None:
    """XP boundary: the refusal comes before any die, so nothing is recorded
    to pay; a played bite damages without a death. Both templates stay off
    the reward roster (``unexecuted_hit_point_change``) until Split runs."""
    assert not {PUDDING, JELLY} & creature_rewards.REVIEWED_TEMPLATES
    rat, foe = _creature("animals.giant_rat", hp=7), _ooze(52)
    subjects = {("creature", str(c.subject_id)): c for c in (rat, foe)}
    dice = _dice((15,), (3,))
    record = D20RulesSystemAdapter().resolve_roll(
        _bite(rat, foe), _attacker(), None, dice, False, subjects
    )
    targets = {e.target for e in record.sheet_effects}
    assert "current_hp" in targets and "death_state" not in targets


# ---------------------------------------------------------------------------
# A Turn's summed bounds (turn preflight boundary)
# ---------------------------------------------------------------------------


def _ape_on(foe: TurnCreature) -> MagicMock:
    """An Ape's Multiattack (two Fists, 11 each at most) on *foe*."""
    ape = _creature("animals.ape", hp=19)
    actor = _attacker()
    by_id = {str(s.subject_id): s for s in (ape, foe)}
    refs = [
        SubjectReference(kind=k, subject_id=s.subject_id)  # type: ignore[arg-type]
        for k, s in (("creature", ape), ("character", actor), ("creature", foe))
    ]
    order = tuple(InitiativeEntry(subject=r, total=20 - i) for i, r in enumerate(refs))
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(doc, "begin", refs[0], begun_this_turn=False)
    proposals = [
        _bite(ape, foe, entry="Fist", multiattack=True).model_dump(
            mode="json", exclude_none=True
        )
        for _ in range(2)
    ]
    dice = MagicMock()
    dice.roll.side_effect = lambda expression: DiceResult(
        expression=expression, raw_rolls=(2,), chosen=2
    )
    RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(_STORY_ID, 1, doc),
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        actor,
        dice,
        provider=_FakeProvider(proposals),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    return dice


def test_two_fists_that_together_cannot_bloody_both_roll() -> None:
    """45: 45 - 22 = 23 is above half (22)."""
    assert _ape_on(_ooze(45, 45)).roll.call_args_list


def test_the_second_fist_refuses_where_together_they_could_bloody() -> None:
    """44: either alone leaves 33, together 22, which is half: the second is
    judged on the first's bound and refuses before any die."""
    with pytest.raises(AdjudicationRefusal) as caught:
        _ape_on(_ooze(44, 44))
    _held(caught.value)


def test_bypassing_the_summed_bound_misses_the_second_fist() -> None:
    """Negative control: judged without the earlier bound, the same Turn
    rolls, so the summation is what catches it."""
    real = split.judging

    @contextmanager
    def forgetting(earlier: Any) -> Any:
        del earlier
        with real({}) as found:
            yield found

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(split, "judging", forgetting)
        assert _ape_on(_ooze(44, 44)).roll.call_args_list


# ---------------------------------------------------------------------------
# The ordinary delivered Turn
# ---------------------------------------------------------------------------


def test_an_ordinary_turn_refuses_slashing_and_plays_on_a_bloodied_jelly() -> None:
    fighter = _mastery_fighter("handaxe", items=(HANDAXE, CLUB))
    healthy = _ooze(52)
    with pytest.raises(AdjudicationRefusal) as caught:
        _actor_turn_service(fighter, [healthy], _proposal(healthy, HANDAXE))
    _held(caught.value)
    bloodied = _ooze(20)
    result, dice = _actor_turn_service(fighter, [bloodied], _proposal(bloodied, CLUB))
    assert dice.roll.call_args_list and result.proposals


# ---------------------------------------------------------------------------
# Relentless Endurance: Temporary Hit Points in the summed bound
# ---------------------------------------------------------------------------


def _bear_on(ally: TurnCharacter) -> MagicMock:
    from tests.pipeline.rpg.test_m1_playability import _bear_on as bear

    return bear(ally)


def _orc_with(current: int, temporary: int) -> TurnCharacter:
    hp = HitPoints(current=current, maximum=max(current, 40), temporary=temporary)
    return _orc(current, index=real_index(), hit_points=hp)


@pytest.mark.parametrize(
    ("current", "temporary", "rolls"),
    [
        (15, 20, True),  # 30 - 20 = 10 < 15 (formerly refused: 19 >= 15)
        (11, 20, True),  # 10 < 11
        (10, 20, False),  # 10 >= 10: the Claw could drop it
        (26, 5, True),  # 25 < 26
        (25, 5, False),  # 25 >= 25
    ],
)
def test_temporary_hit_points_absorb_the_summed_bound(
    current: int, temporary: int, rolls: bool
) -> None:
    """A Brown Bear's Bite (19) then Claw (11) on a non-acting Orc."""
    if rolls:
        assert _bear_on(_orc_with(current, temporary)).roll.call_args_list
    else:
        with pytest.raises(AdjudicationRefusal) as caught:
            _bear_on(_orc_with(current, temporary))
        assert "relentless_endurance can answer" in caught.value.detail
