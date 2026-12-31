"""CRD Issue 15d (#231 M1), C24: the Champion's Remarkable Athlete, Heroic
Warrior and Heroic Rally, and the Thaumaturge and Magician check bonus.

Authority: the recorded, selected C24 (``c24_index`` asserts the recorded
facts these tests assume). The historical C23 behaviour is checked on the
selected release with the five components as superseded C23 recorded them
(``c23_index``, from the pinned C23 file): untyped, each keeps its refusal
before any die.
"""

from __future__ import annotations

import dataclasses
import json
from functools import cache
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityCheckBonusFact,
    AbilityScore,
    AdvantageFact,
    HeroicInspirationTurnGainFact,
    RollContext,
    Skill,
    TurnStartHitPointRegainFact,
)
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    ConditionKind,
    Encounter,
    GrantSource,
    HitPointGain,
    InitiativeEntry,
    SpellAccess,
    TurnCoordination,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import DiceResult, RollProposal
from afterworlds.pipeline.rpg import attacks, champion, checks, mastery, saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
    certify_template,
)
from afterworlds.pipeline.rpg.grants import ability_score
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter
from afterworlds.services.rules_authority.application import EffectiveFact
from tests.pipeline.rpg.test_bounded_checks import _op
from tests.pipeline.rpg.test_falls_c24 import as_c23, dropping, recorded
from tests.pipeline.rpg.test_order_check_bonus import _legal
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import (
    complete_character,
    legal_character,
    with_totals,
)

CHAMPION = "classes.fighter.champion"
ATHLETE = ("classes.fighter.champion.remarkable_athlete", "remarkable_athlete")
WARRIOR = ("classes.fighter.champion.heroic_warrior", "heroic_warrior")
RALLY = ("classes.fighter.champion.survivor", "heroic_rally")
THAUM = ("classes.cleric.divine_order", "thaumaturge")
MAGI = ("classes.druid.primal_order", "magician")


# -- Recorded C24 facts, and the historical C23 components ----------------------

TURN_GAIN, REGAIN, BONUS = (
    "heroic_inspiration_turn_gain",
    "turn_start_hit_point_regain",
    "ability_check_bonus",
)
#: The family each component's C24 fact has (Remarkable Athlete: two).
C24_FAMILIES = {
    ATHLETE: "advantage",
    WARRIOR: TURN_GAIN,
    RALLY: REGAIN,
    THAUM: BONUS,
    MAGI: BONUS,
}


def _athlete_facts() -> list[Any]:
    component = selected_index().component(*ATHLETE)
    assert component is not None
    return [ef for ef in component.facts if isinstance(ef.fact, AdvantageFact)]


def _adding(
    facts: dict[tuple[str, str], tuple[object, ...]], base: AuthorityIndex
) -> AuthorityIndex:
    """*base* with *facts* appended to each named component, in memory (its
    accepted facts, progression entries included, kept)."""
    records = dict(base.records)
    for (record_key, component), added in facts.items():
        record = records[record_key]
        components = []
        for c in record.components:
            if c.semantic_key == component:
                extra = tuple(
                    EffectiveFact(fact_key=f"c24:{component}:{i}", fact=f)  # type: ignore[arg-type]
                    for i, f in enumerate(added)
                )
                c = dataclasses.replace(c, facts=(*c.facts, *extra))
            components.append(c)
        records[record_key] = dataclasses.replace(record, components=tuple(components))
    return dataclasses.replace(base, records=records)


@cache
def c24_index() -> AuthorityIndex:
    """The selected release, recording C24's Champion and Order facts as
    these tests assume (nothing injected; gain levels from its progression)."""
    index = selected_index()
    assert {
        (ef.fact.roll.context, ef.fact.roll.ability, ef.fact.roll.skill)
        for ef in _athlete_facts()
    } == {
        (RollContext.INITIATIVE, None, None),
        (RollContext.ABILITY_CHECK, AbilityScore.STRENGTH, Skill.ATHLETICS),
    }
    assert recorded(WARRIOR, TURN_GAIN).fact == HeroicInspirationTurnGainFact(
        during_combat=True
    )
    assert recorded(RALLY, REGAIN).fact == TurnStartHitPointRegainFact(
        base=5,
        adds_modifier=AbilityScore.CONSTITUTION,
        while_bloodied=True,
        minimum_hit_points=1,
    )
    for part, own in ((THAUM, Skill.RELIGION), (MAGI, Skill.NATURE)):
        assert recorded(part, BONUS).fact == AbilityCheckBonusFact(
            ability=AbilityScore.INTELLIGENCE,
            skills=(Skill.ARCANA, own),
            modifier=AbilityScore.WISDOM,
            minimum=1,
        )
    levels = {
        feature: [e.level for e in index.progression(feature)]
        for feature in (ATHLETE[0], WARRIOR[0], RALLY[0])
    }
    assert levels == {ATHLETE[0]: [3], WARRIOR[0]: [10], RALLY[0]: [18]}
    return index


@cache
def c23_index() -> AuthorityIndex:
    """The selected release with the five components as superseded C23
    recorded them: none typed (Remarkable Athlete's progression kept)."""
    index = as_c23(*C24_FAMILIES)
    for part, family in C24_FAMILIES.items():
        component = index.component(*part)
        assert component is not None
        assert family not in {ef.fact.FAMILY.value for ef in component.facts}
    return index


# -- Subjects ----------------------------------------------------------------


def _with(character: TurnCharacter, **update: Any) -> TurnCharacter:
    state = character.stored.state.model_copy(update=update)
    return srd_character(state, items=character.items, index=character.index)


def _champion(
    level: int,
    index: AuthorityIndex | None = None,
    *,
    hp: int | None = None,
    maximum: int | None = None,
    inspired: bool = False,
) -> TurnCharacter:
    index = index or c24_index()
    state = legal_character(index, "classes.fighter", level, subclass=CHAMPION)
    hit_points = state.hit_points
    assert hit_points is not None
    points = {k: v for k, v in (("current", hp), ("maximum", maximum)) if v is not None}
    state = state.model_copy(
        update={
            "hit_points": hit_points.model_copy(update=points),
            "heroic_inspiration": inspired,
        }
    )
    return srd_character(state, index=index)


def _early_subclass(level: int) -> TurnCharacter:
    """A Fighter below 3 recorded with the Champion subclass: ownership alone
    must not grant a feature its record gains later."""
    character = _champion(3)
    state = character.stored.state
    assert state.classes is not None
    [fighter] = state.classes
    return _with(character, classes=(fighter.model_copy(update={"level": level}),))


def _fight(character: TurnCharacter) -> TurnCoordination:
    entry = InitiativeEntry(subject=mastery.reference(character), total=20)
    return TurnCoordination(encounter=Encounter(encounter_id=uuid4(), order=(entry,)))


def _edge(character: TurnCharacter, hidden: bool = False) -> RollProposal:
    return RollProposal(
        check_label="begin_turn",
        subsystem_tag="turn",
        visibility=RollVisibility.HIDDEN if hidden else RollVisibility.SHOWN,
        operation="begin_turn",
        subject={"kind": "character", "subject_id": character.subject_id},  # type: ignore[arg-type]
    )


class _Deciding:
    """Backend dice that answer the turn's decision with *answer*."""

    def __init__(self, answer: str | None, *faces: int) -> None:
        self.answer, self.faces = answer, list(faces)
        self.asked: list[Any] = []

    def roll(self, expression: str) -> DiceResult:
        face = self.faces.pop(0)
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)

    def decide(self, request: Any) -> str | None:
        self.asked.append(request)
        return self.answer


def _begin(
    character: TurnCharacter,
    dice: Any,
    coordination: TurnCoordination | None = None,
    hidden: bool = False,
) -> tuple[dict[str, Any], list[tuple[str, str]]]:
    """Preflight, then resolve, the character's own begin_turn."""
    adapter = D20RulesSystemAdapter()
    proposal = _edge(character, hidden)
    adapter.require_supported(proposal, character, {}, coordination)
    record = adapter.resolve_roll(
        proposal, character, None, dice, False, {}, coordination
    )
    effects = [(e.target, e.value_json) for e in record.sheet_effects]
    return json.loads(record.modifiers_json), effects


def _refused_turn(
    kind: RefusalKind,
    character: TurnCharacter,
    coordination: TurnCoordination | None = None,
    hidden: bool = False,
) -> AdjudicationRefusal:
    dice = MagicMock()
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(
            _edge(character, hidden), character, {}, coordination
        )
    assert caught.value.kind is kind, caught.value
    with pytest.raises(AdjudicationRefusal):
        D20RulesSystemAdapter().resolve_roll(
            _edge(character, hidden), character, None, dice, False, {}, coordination
        )
    dice.roll.assert_not_called()
    return caught.value


# ---------------------------------------------------------------------------
# Remarkable Athlete (classes.md:4797)
# ---------------------------------------------------------------------------


def _initiative(character: TurnCharacter) -> checks.PreparedCheck:
    assert character.index is not None
    return checks.initiative_check(
        character, certify(Operation.INITIATIVE, character.index)
    )


def test_a_champion_3_rolls_initiative_with_advantage() -> None:
    prepared = _initiative(_champion(3))
    assert prepared.expression == "2d20kh1"
    assert prepared.advantage_sources == ("/".join(ATHLETE),)
    assert prepared.authorities[f"feature:{ATHLETE[0]}"] == certify_template(
        c24_index(), ATHLETE[0]
    )


TACTICAL_MIND = "classes.fighter.tactical_mind"


def _check(ability: str, skill: str) -> RollProposal:
    return _op("difficulty_check", ability=ability, skill=skill, difficulty="easy")


def test_a_champion_3_ordinary_check_is_still_masked_by_tactical_mind() -> None:
    """Linked proof ID kept (#231). Untyped (a binding without its failed-
    check bonus, as before #231 M2), every Fighter 2+ check still refuses on
    Tactical Mind (a failed check's Second Wind rider: classes.md:4741),
    Athletics included. The selected release types it (offered after a failed
    die, test_m2_tactical_mind.py), so it no longer masks: Remarkable
    Athlete's Athletics Advantage shows on the check itself."""
    from tests.pipeline.rpg.c28_pending import without_families

    untyped = without_families(c24_index(), "failed_check_bonus")
    with pytest.raises(AdjudicationRefusal) as caught:
        checks.prepare(_check("strength", "athletics"), _champion(3, untyped))
    assert TACTICAL_MIND in caught.value.detail
    prepared = checks.prepare(_check("strength", "athletics"), _champion(3))
    assert prepared.advantage_sources == ("/".join(ATHLETE),)


def test_beneath_tactical_mind_athletics_has_advantage_and_acrobatics_not(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        checks,
        "CHECK_CONTRIBUTING_FEATURES",
        checks.CHECK_CONTRIBUTING_FEATURES - {TACTICAL_MIND},
    )
    champion3 = _champion(3)
    athletics = checks.prepare(_check("strength", "athletics"), champion3)
    assert athletics.expression == "2d20kh1"
    assert athletics.advantage_sources == ("/".join(ATHLETE),)
    acrobatics = checks.prepare(_check("dexterity", "acrobatics"), champion3)
    assert acrobatics.expression == "1d20"
    assert f"feature:{ATHLETE[0]}" not in acrobatics.authorities


@pytest.mark.parametrize("level", [1, 2])
def test_a_fighter_below_3_recorded_as_champion_gains_nothing_early(level: int) -> None:
    prepared = _initiative(_early_subclass(level))
    assert prepared.expression == "1d20" and prepared.advantage_sources == ()


def test_untyped_the_champion_3_initiative_still_refuses() -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _initiative(_champion(3, c23_index()))
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert ATHLETE[0] in caught.value.detail


def test_a_partial_typing_of_remarkable_athlete_refuses() -> None:
    """Either recorded Advantage alone, or one typed twice."""
    for kept in _athlete_facts():
        others = [ef.fact_key for ef in _athlete_facts() if ef is not kept]
        for index in (
            dropping(c24_index(), ATHLETE, *others),
            _adding({ATHLETE: (kept.fact,)}, c24_index()),
        ):
            with pytest.raises(AdjudicationRefusal) as caught:
                _initiative(_champion(3, index))
            assert "typed in a shape" in caught.value.detail
            assert ATHLETE[0] in caught.value.detail


def test_bypassing_the_typed_advantage_shows_the_omission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: with the executor answering "not typed" and the
    contributor dropped from the guard, the Initiative rolls flat."""
    monkeypatch.setattr(checks, "_remarkable_athlete", lambda *_a: None)
    monkeypatch.setattr(
        checks,
        "INITIATIVE_CONTRIBUTORS",
        checks.INITIATIVE_CONTRIBUTORS - {ATHLETE[0]},
    )
    monkeypatch.setattr(
        checks,
        "CHECK_CONTRIBUTING_FEATURES",
        checks.CHECK_CONTRIBUTING_FEATURES - {ATHLETE[0]},
    )
    assert _initiative(_champion(3)).expression == "1d20"


def test_the_critical_hit_move_stays_masked_by_improved_critical() -> None:
    """Improved Critical stays an attack contributor that a Champion 3 holds.
    So on a release that does not type it, every such attack still refuses
    before a die, and no Critical Hit reaches Remarkable Athlete's move. The
    name is historical: on the selected C29 both are typed and execute
    (``attacks``' lowered threshold; the move in ``athlete``, proved in
    ``test_m2_remarkable_athlete``)."""
    champion3 = _champion(3)
    assert champion3.index is not None
    improved = "classes.fighter.champion.improved_critical"
    assert improved in attacks.ATTACK_CONTRIBUTORS
    assert improved in attacks._held(champion3.index, champion3.stored.state)


# ---------------------------------------------------------------------------
# Thaumaturge and Magician (classes.md:2176, :3450)
# ---------------------------------------------------------------------------

ORDERS = {
    "thaumaturge": ("classes.cleric", THAUM, "religion", "protector"),
    "magician": ("classes.druid", MAGI, "nature", "warden"),
}


def _order_member(role: str, *, wisdom: int | None = None, cantrip: bool = True):
    cls, (feature, key), _, _ = ORDERS[role]
    index = c24_index()
    state = complete_character(index, cls, 1)
    update: dict[str, Any] = {}
    if cantrip:
        access = SpellAccess(
            pool_id=f"{key}-cantrip",
            spell_record_key="spells.guidance",
            mode="cantrip_known",
            source=GrantSource(record_key=feature, component_key=key),
        )
        update["spell_access"] = (*(state.spell_access or ()), access)
    if wisdom is not None:
        state = with_totals(state, wisdom=wisdom)
    return srd_character(state.model_copy(update=update), index=index)


def _int_check(skill: str) -> RollProposal:
    return _op(
        "difficulty_check", ability="intelligence", skill=skill, difficulty="easy"
    )


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
@pytest.mark.parametrize("skill", ["arcana", "own"])
def test_a_recorded_role_adds_the_wisdom_modifier(role: str, skill: str) -> None:
    character = _order_member(role, wisdom=16)
    own = ORDERS[role][2]
    prepared = checks.prepare(_int_check(own if skill == "own" else skill), character)
    assert prepared.breakdown[role] == 3
    assert prepared.bonus == 3
    assert prepared.modifier == (prepared.ability_modifier + prepared.proficiency + 3)


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_a_low_wisdom_still_gives_plus_1(role: str) -> None:
    prepared = checks.prepare(
        _int_check(ORDERS[role][2]), _order_member(role, wisdom=8)
    )
    assert prepared.breakdown[role] == 1


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_an_unrelated_skill_takes_no_bonus(role: str) -> None:
    prepared = checks.prepare(_int_check("investigation"), _order_member(role))
    assert role not in prepared.breakdown and prepared.bonus == 0


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_a_delivered_check_totals_the_bonus(role: str) -> None:
    record = D20RulesSystemAdapter().resolve_roll(
        _int_check(ORDERS[role][2]),
        _order_member(role, wisdom=16),
        None,
        _Deciding(None, 10),
        False,
    )
    provenance = json.loads(record.modifiers_json)
    assert provenance["breakdown"][role] == 3
    assert record.total == 10 + sum(provenance["breakdown"].values())


@pytest.mark.parametrize("alternative", ["protector", "warden"])
def test_a_proven_alternative_role_takes_no_bonus(alternative: str) -> None:
    character = srd_character(_legal(alternative), index=c24_index())
    role = "thaumaturge" if alternative == "protector" else "magician"
    prepared = checks.prepare(_int_check(ORDERS[role][2]), character)
    assert role not in prepared.breakdown


@pytest.mark.parametrize("role", ["thaumaturge", "magician"])
def test_a_record_proving_neither_role_is_asked_for(role: str) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        checks.prepare(_int_check(ORDERS[role][2]), _order_member(role, cantrip=False))
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "records neither" in caught.value.detail


def test_a_record_proving_both_roles_refuses() -> None:
    both = _legal("protector")
    access = SpellAccess(
        pool_id="thaumaturge-cantrip",
        spell_record_key="spells.guidance",
        mode="cantrip_known",
        source=GrantSource(record_key=THAUM[0], component_key=THAUM[1]),
    )
    both = both.model_copy(
        update={"spell_access": (*(both.spell_access or ()), access)}
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        checks.prepare(_int_check("religion"), srd_character(both, index=c24_index()))
    assert caught.value.kind is RefusalKind.INVALID_SELECTION


def test_bypassing_the_order_table_shows_the_omitted_bonus(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(checks, "ORDER_CHECK_BONUSES", ())
    prepared = checks.prepare(_int_check("religion"), _order_member("thaumaturge"))
    assert "thaumaturge" not in prepared.breakdown


def test_the_wisdom_modifier_is_the_bonus_source() -> None:
    character = _order_member("thaumaturge", wisdom=20)
    assert character.index is not None
    score, _ = ability_score(
        character.index, character.stored.state, AbilityScore.WISDOM
    )
    prepared = checks.prepare(_int_check("religion"), character)
    assert prepared.breakdown["thaumaturge"] == (score - 10) // 2 == 5


# ---------------------------------------------------------------------------
# Heroic Rally (classes.md:4819)
# ---------------------------------------------------------------------------


def _con(character: TurnCharacter) -> int:
    assert character.index is not None
    score, _ = ability_score(
        character.index, character.stored.state, AbilityScore.CONSTITUTION
    )
    return (score - 10) // 2


def test_a_bloodied_champion_18_regains_5_plus_constitution() -> None:
    champion18 = _champion(18, hp=10, maximum=100, inspired=True)
    provenance, effects = _begin(champion18, MagicMock())
    after = 10 + 5 + _con(champion18)
    assert ("current_hp", json.dumps(after)) in effects
    assert provenance["heroic_rally"]["before"] == 10
    assert provenance["heroic_rally"]["after"] == after


def test_the_regain_stops_at_the_maximum() -> None:
    champion18 = _champion(18, hp=3, maximum=6, inspired=True)
    _, effects = _begin(champion18, MagicMock())
    assert ("current_hp", "6") in effects


def test_preview_carries_the_regain() -> None:
    champion18 = _champion(18, hp=10, maximum=100, inspired=True)
    effects = D20RulesSystemAdapter().preview_effects(
        _edge(champion18), champion18, {}, None
    )
    assert [e.target for e in effects] == ["current_hp"]


@pytest.mark.parametrize(
    ("level", "hp"),
    [(18, 60), (17, 10)],
    ids=["not-bloodied", "champion-17"],
)
def test_no_regain_when_it_does_not_apply(level: int, hp: int) -> None:
    character = _champion(level, hp=hp, maximum=100, inspired=True)
    provenance, effects = _begin(character, MagicMock())
    assert "heroic_rally" not in provenance
    assert not any(t == "current_hp" for t, _ in effects)


def test_untyped_a_bloodied_champion_18_still_refuses() -> None:
    character = _champion(18, c23_index(), hp=10, maximum=100, inspired=True)
    refusal = _refused_turn(RefusalKind.UNSUPPORTED_CAPABILITY, character)
    assert "heroic_rally" in refusal.detail


@pytest.mark.parametrize("part", [RALLY, WARRIOR], ids=["rally", "warrior"])
def test_a_turn_start_fact_typed_twice_refuses_before_any_die(
    part: tuple[str, str],
) -> None:
    twice = _adding({part: (recorded(part, C24_FAMILIES[part]).fact,)}, c24_index())
    character = _champion(18, twice, hp=10, maximum=100)
    refusal = _refused_turn(
        RefusalKind.UNSUPPORTED_CAPABILITY, character, _fight(character)
    )
    assert part[1] in refusal.detail and "shape" in refusal.detail


# ---------------------------------------------------------------------------
# Heroic Warrior (classes.md:4807)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "result", "gained"),
    [
        ("heroic_warrior", "gained", True),
        ("decline", "declined", False),
        (None, "not_asked", False),
    ],
)
def test_heroic_warrior_is_the_players_to_take(
    answer: str | None, result: str, gained: bool
) -> None:
    champion10 = _champion(10)
    dice = _Deciding(answer)
    provenance, effects = _begin(champion10, dice, _fight(champion10))
    assert provenance["heroic_warrior"]["result"] == result
    assert (("heroic_inspiration", "true") in effects) is gained
    [asked] = dice.asked
    assert [o.option_id for o in asked.options] == ["heroic_warrior", "decline"]
    assert asked.decider == ("character", str(champion10.subject_id))


@pytest.mark.parametrize(
    "case",
    ["holds-one", "out-of-combat", "champion-9", "multiclass-fighter-9"],
)
def test_heroic_warrior_offers_nothing_when_it_does_not_apply(case: str) -> None:
    character = _champion(9 if case.startswith(("champion-9", "multi")) else 10)
    if case == "holds-one":
        character = _with(character, heroic_inspiration=True)
    if case == "multiclass-fighter-9":
        state = character.stored.state
        assert state.classes is not None
        [fighter] = state.classes
        wizard = fighter.model_copy(
            update={
                "class_record_key": "classes.wizard",
                "level": 1,
                "subclass_record_key": None,
            }
        )
        # A legal sheet: the Wizard level is in its history and Hit Point
        # evidence too (the state revalidates when the turn writes to it).
        gains = state.hit_point_gains
        character = _with(
            character,
            classes=(fighter, wizard),
            level_history=(*(state.level_history or ()), "classes.wizard"),
            hit_point_gains=(
                None if gains is None else (*gains, HitPointGain(method="fixed"))
            ),
        )
    dice = _Deciding("heroic_warrior")
    coordination = None if case == "out-of-combat" else _fight(character)
    provenance, effects = _begin(character, dice, coordination)
    assert dice.asked == [] and "heroic_warrior" not in provenance
    assert ("heroic_inspiration", "true") not in effects


def test_a_hidden_begin_turn_refuses_rather_than_reveal_the_offer() -> None:
    """Linked proof ID kept (#231). Owner guidance since: a hidden edge never
    reveals the offer by asking; the standing preference decides, absent
    gaining the free Inspiration (the refusal it once named is gone)."""
    champion10 = _champion(10)
    dice = _Deciding("decline")
    provenance, effects = _begin(champion10, dice, _fight(champion10), hidden=True)
    assert dice.asked == []
    assert provenance["heroic_warrior"]["result"] == "gained"
    assert provenance["heroic_warrior"]["chosen_by"] == "standing_preference"
    assert ("heroic_inspiration", "true") in effects


def test_a_hidden_begin_turn_with_nothing_to_offer_plays() -> None:
    champion10 = _champion(10, inspired=True)
    _begin(champion10, MagicMock(), _fight(champion10), hidden=True)


def test_untyped_heroic_warrior_in_combat_refuses() -> None:
    champion10 = _champion(10, c23_index())
    refusal = _refused_turn(
        RefusalKind.UNSUPPORTED_CAPABILITY, champion10, _fight(champion10)
    )
    assert "heroic_warrior" in refusal.detail


INDOMITABLE = "classes.fighter.indomitable"


def _dying_champion_10() -> TurnCharacter:
    down = ConditionInstance(
        instance_id="down",
        condition=ConditionKind.UNCONSCIOUS,
        visibility="visible",  # type: ignore[arg-type]
    )
    return _with(_champion(10, hp=0), conditions=(down,))


def test_a_dying_champion_10s_death_save_refuses_before_any_question() -> None:
    """Indomitable (Fighter 9) holds every save, death saves included, so the
    death save refuses first: the player is never asked about Heroic
    Inspiration for a turn that cannot begin."""
    champion10 = _dying_champion_10()
    dice = _Deciding("heroic_warrior", 12)
    for call in (
        lambda: D20RulesSystemAdapter().require_supported(
            _edge(champion10), champion10, {}, _fight(champion10)
        ),
        lambda: D20RulesSystemAdapter().resolve_roll(
            _edge(champion10), champion10, None, dice, False, {}, _fight(champion10)
        ),
    ):
        with pytest.raises(AdjudicationRefusal) as caught:
            call()
        assert INDOMITABLE in caught.value.detail
    assert dice.asked == [] and dice.faces == [12]


def test_beneath_indomitable_heroic_inspiration_comes_before_the_death_save(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The player orders simultaneous turn-start effects: Heroic Inspiration
    taken first is bound for the death save's reroll."""
    monkeypatch.setattr(
        saves,
        "SAVE_CONTRIBUTORS",
        {k: v for k, v in saves.SAVE_CONTRIBUTORS.items() if k != INDOMITABLE},
    )
    champion10 = _dying_champion_10()
    dice = _Deciding("heroic_warrior", 12)
    dice.spent_effects = {}  # type: ignore[attr-defined]  # a sequence's
    provenance, effects = _begin(champion10, dice, _fight(champion10))
    assert provenance["heroic_warrior"]["result"] == "gained"
    assert effects[0] == ("heroic_inspiration", "true")
    holder = dice.holders[("character", str(champion10.subject_id))]  # type: ignore[attr-defined]
    assert holder.heroic is not None


def test_bypassing_the_turn_start_shows_the_omissions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: without the executor, a Bloodied Champion 18 in
    combat without Heroic Inspiration begins its turn unchanged."""
    monkeypatch.setattr(champion, "begin", lambda *_a: ((), {}))
    champion18 = _champion(18, hp=10, maximum=100)
    provenance, effects = _begin(
        champion18, _Deciding("heroic_warrior"), _fight(champion18)
    )
    assert "heroic_rally" not in provenance and "heroic_warrior" not in provenance
    assert effects == []
