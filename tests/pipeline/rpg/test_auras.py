"""Paladin auras and Mindless Rage on recorded C25 — CRD Issue 15d (#231) M1.

C25 (schema 37) is recorded and selected in this worktree
(``review-15d-m1/recording-c25/``: Codex-approved under the Owner's standing
delegation; nothing published or activated). Its facts are read by payload
(:func:`.auras.payload`), so :func:`c25_index` can swap a component's facts in
memory for the malformed and partly-typed variants. Every positive case is
paired with a control on superseded C24 (``C24``: the same subject still
refuses, as before C25) or an inapplicable case.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    AuraSaveBonusFact,
    ConditionKind,
    FeatureAuraFact,
    ProgressionEntryFact,
)
from afterworlds.models.dnd5e_state import (
    ConditionInstance,
    ConditionVisibility,
    EffectEnd,
    OriginSelection,
    SubjectReference,
    TurnBoundEnd,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import (
    CreatureSaveEffectSelection,
    DiceResult,
    RollProposal,
)
from afterworlds.pipeline.rpg import auras, bystanders, lifecycle, rage, saves
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.conditions import effective
from afterworlds.pipeline.rpg.defense import condition_immune
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_certification import _superseded_c24_index
from tests.pipeline.rpg.test_creature_attacks import _ref
from tests.pipeline.rpg.test_rage import _with_state
from tests.pipeline.rpg.test_relentless_persistent_rage import berserker
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

PALADIN, BARBARIAN = "classes.paladin", "classes.barbarian"
WIZARD = "classes.wizard"
DEVOTION_OATH = "classes.paladin.oath_of_devotion"
BERSERKER = "classes.barbarian.path_of_the_berserker"


# ---------------------------------------------------------------------------
# Recorded C25, and in-memory variants of it
# ---------------------------------------------------------------------------


C25 = real_index()
C24 = _superseded_c24_index()


def _recorded(key: str) -> tuple[str, tuple[object, ...]]:
    component, _ = auras.SHAPES[key]
    found = C25.component(key, component)
    assert found is not None
    return component, tuple(
        f.fact for f in found.facts if not isinstance(f.fact, ProgressionEntryFact)
    )


def c25_index(replaced: dict[str, tuple[object, ...]]) -> AuthorityIndex:
    """Recorded C25 with each named feature's typed facts **replaced** by
    *replaced*'s (its progression entry kept), in memory; ``()`` leaves it
    untyped."""
    records = dict(C25.records)
    for key, facts in replaced.items():
        component, _ = auras.SHAPES[key]
        record = records[key]
        records[key] = dataclasses.replace(
            record,
            components=tuple(
                (
                    dataclasses.replace(
                        c,
                        facts=(
                            *(
                                f
                                for f in c.facts
                                if isinstance(f.fact, ProgressionEntryFact)
                            ),
                            *(
                                dataclasses.replace(
                                    next(
                                        f
                                        for f in c.facts
                                        if not isinstance(f.fact, ProgressionEntryFact)
                                    ),
                                    fact_key=f"variant:{key}:{i}",
                                    fact=fact,
                                )
                                for i, fact in enumerate(facts)
                            ),
                        ),
                    )
                    if c.semantic_key == component
                    else c
                )
                for c in record.components
            ),
        )
    return dataclasses.replace(C25, records=records)


# ---------------------------------------------------------------------------
# Subjects
# ---------------------------------------------------------------------------


def _pc(
    cls: str,
    level: int,
    sub: str | None = None,
    index: AuthorityIndex | None = None,
    charisma: int | None = None,
    conditions: tuple[ConditionKind, ...] = (),
) -> TurnCharacter:
    """A legal *cls* *level*; Human (no species trait touches its saves)."""
    index = index or C25
    state = legal_character(index, cls, level, subclass=sub)
    update: dict[str, Any] = {
        "species": OriginSelection(record_key="character_origins.human")
    }
    if charisma is not None:
        assert state.ability_scores is not None
        update["ability_scores"] = state.ability_scores.model_copy(
            update={"charisma": charisma}
        )
    if conditions:
        update["conditions"] = tuple(
            ConditionInstance(
                instance_id=f"aura-{c.value}",
                condition=c,
                visibility=ConditionVisibility.VISIBLE,
            )
            for c in conditions
        )
    return srd_character(state.model_copy(update=update), index=index)


def _cha_mod(pc: TurnCharacter) -> int:
    from afterworlds.pipeline.rpg.grants import ability_score

    assert pc.index is not None
    score, _ = ability_score(pc.index, pc.stored.state, AbilityScore.CHARISMA)
    return (score - 10) // 2


def _covered(subject: Any, *holders: TurnCharacter) -> Any:
    return dataclasses.replace(subject, aura_cover=holders)


def _refusal(call: Any) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    return caught.value


def _berserker_6(index: AuthorityIndex, raging: bool, **kw: Any) -> TurnCharacter:
    from tests.pipeline.rpg.test_rage import _barbarian

    found = _barbarian(level=6, raging=raging, index=index)
    # Human: an Elf's Fey Ancestry would hold the Charmed save first.
    found = _with_state(
        found,
        classes=berserker(found),
        species=OriginSelection(record_key="character_origins.human"),
    )
    if kw.get("conditions"):
        found = _with_state(
            found,
            conditions=tuple(
                ConditionInstance(
                    instance_id=f"aura-{c.value}",
                    condition=c,
                    visibility=ConditionVisibility.VISIBLE,
                )
                for c in kw["conditions"]
            ),
        )
    return found


# ---------------------------------------------------------------------------
# 1. The strict payload read
# ---------------------------------------------------------------------------


def test_superseded_c24_is_untyped_and_recorded_c25_is_read_exactly() -> None:
    """The real schema-37 classes read as the shapes :data:`.auras.SHAPES`
    executes (the coordination note's payloads, unchanged)."""
    for key in auras.SHAPES:
        assert not auras.typed(C24, key), key
        assert auras.typed(C25, key), key


@pytest.mark.parametrize(
    "bad",
    [
        AuraSaveBonusFact(modifier=AbilityScore.CHARISMA, minimum=2),
        AuraSaveBonusFact(modifier=AbilityScore.WISDOM, minimum=1),
        FeatureAuraFact(
            emanation_ft=15, inactive_while_holder_has=ConditionKind.INCAPACITATED
        ),
    ],
    ids=["minimum-2", "wisdom", "15-feet"],
)
def test_any_other_shape_refuses_by_name(bad: object) -> None:
    """Malformed variants: one fact of Protection's three changed."""
    _, facts = _recorded(auras.PROTECTION)
    swapped = tuple(bad if type(f) is type(bad) else f for f in facts)  # noqa: E721
    assert swapped != facts
    index = c25_index({auras.PROTECTION: swapped})
    refusal = _refusal(lambda: auras.typed(index, auras.PROTECTION))
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "aura_of_protection" in refusal.detail
    paladin = _pc(PALADIN, 6, index=index)
    refusal = _refusal(lambda: saves.prepare(paladin, AbilityScore.WISDOM, 15, "t"))
    assert "typed in a shape" in refusal.detail


def test_a_missing_fact_of_the_three_refuses() -> None:
    _, facts = _recorded(auras.PROTECTION)
    index = c25_index({auras.PROTECTION: facts[:2]})
    assert (
        "aura_of_protection"
        in _refusal(lambda: auras.typed(index, auras.PROTECTION)).detail
    )


# ---------------------------------------------------------------------------
# 2. The holder's own saves
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("charisma", "bonus"), [(16, 3), (12, 1), (8, 1), (20, 5)])
def test_a_paladin_6_adds_its_charisma_modifier_minimum_1(
    charisma: int, bonus: int
) -> None:
    paladin = _pc(PALADIN, 6, charisma=charisma)
    assert max(1, _cha_mod(paladin)) == bonus
    plain = saves.prepare(
        _pc("classes.fighter", 6, index=C25), AbilityScore.CHARISMA, 15, "t"
    )
    prepared = saves.prepare(paladin, AbilityScore.WISDOM, 15, "t")
    assert prepared.breakdown["aura_of_protection"] == bonus
    assert prepared.modifier == sum(prepared.breakdown.values())
    assert f"feature:{auras.PROTECTION}" in prepared.authorities
    assert "aura_of_protection" not in plain.breakdown


def test_c24_control_the_same_paladin_still_refuses() -> None:
    paladin = _pc(PALADIN, 6, index=C24)
    assert (
        "aura_of_protection"
        in _refusal(lambda: saves.prepare(paladin, AbilityScore.WISDOM, 15, "t")).detail
    )


def test_a_paladin_5_has_no_aura() -> None:
    prepared = saves.prepare(_pc(PALADIN, 5, charisma=16), AbilityScore.WISDOM, 15, "t")
    assert "aura_of_protection" not in prepared.breakdown


def test_an_incapacitated_holder_gets_nothing_from_its_own_aura() -> None:
    """*"The aura is inactive while you have the Incapacitated condition"*: a
    Stunned (timed or not) holder's Wisdom save has no bonus."""
    stunned = _pc(PALADIN, 6, charisma=16, conditions=(ConditionKind.STUNNED,))
    prepared = saves.prepare(stunned, AbilityScore.WISDOM, 15, "t")
    assert "aura_of_protection" not in prepared.breakdown


def test_a_devotion_paladin_7_saves_against_charmed_and_is_immune() -> None:
    paladin = _pc(PALADIN, 7, DEVOTION_OATH, charisma=16)
    prepared = saves.prepare(
        paladin, AbilityScore.WISDOM, 15, "t", frozenset({ConditionKind.CHARMED})
    )
    assert prepared.breakdown["aura_of_protection"] == 3
    assert condition_immune(paladin, ConditionKind.CHARMED)
    assert not condition_immune(paladin, ConditionKind.FRIGHTENED)  # Courage is 10
    # Incapacitated, the aura (and its Immunity) is off.
    stunned = _pc(PALADIN, 7, DEVOTION_OATH, conditions=(ConditionKind.STUNNED,))
    assert not condition_immune(stunned, ConditionKind.CHARMED)


def test_a_paladin_10_is_immune_to_frightened_and_c24_still_refuses() -> None:
    assert condition_immune(_pc(PALADIN, 10), ConditionKind.FRIGHTENED)
    c24 = _pc(PALADIN, 10, index=C24)
    assert (
        "aura_of_courage"
        in _refusal(lambda: condition_immune(c24, ConditionKind.FRIGHTENED)).detail
    )


def test_paladin_18_needs_aura_expansion_typed_too() -> None:
    """Protection's reach changes at 18: with Expansion untyped the aura is not
    executed (its reach is unknown), so the hold stands."""
    assert auras.reach(_pc(PALADIN, 18)) == 30
    assert auras.reach(_pc(PALADIN, 17)) == 10
    assert auras.PROTECTION in auras.executable(_pc(PALADIN, 18))
    partial = c25_index({auras.EXPANSION: ()})
    untyped = _pc(PALADIN, 18, index=partial)
    assert auras.PROTECTION not in auras.executable(untyped)
    assert auras.PROTECTION in auras.executable(_pc(PALADIN, 17, index=partial))


def test_devotion_without_protection_typed_is_not_executed() -> None:
    partial = c25_index({auras.PROTECTION: ()})
    paladin = _pc(PALADIN, 7, DEVOTION_OATH, index=partial)
    assert auras.executable(paladin) == frozenset()


# ---------------------------------------------------------------------------
# 3. An ally's saves: one aura at a time, the highest; minimum; no stacking
# ---------------------------------------------------------------------------


def test_a_covered_ally_takes_the_highest_bonus_never_the_sum() -> None:
    weak, strong = _pc(PALADIN, 6, charisma=10), _pc(PALADIN, 6, charisma=18)
    wizard = _pc("classes.wizard", 3)
    one = saves.prepare(_covered(wizard, weak), AbilityScore.WISDOM, 15, "t")
    both = saves.prepare(_covered(wizard, weak, strong), AbilityScore.WISDOM, 15, "t")
    alone = saves.prepare(wizard, AbilityScore.WISDOM, 15, "t")
    assert one.breakdown["aura_of_protection"] == 1  # minimum +1 on a +0
    assert both.breakdown["aura_of_protection"] == 4
    assert both.modifier == alone.modifier + 4
    assert f"character:{strong.subject_id}/{auras.PROTECTION}" in both.authorities


def test_a_holder_covered_by_a_stronger_paladin_takes_that_one() -> None:
    own, other = _pc(PALADIN, 6, charisma=12), _pc(PALADIN, 6, charisma=18)
    prepared = saves.prepare(_covered(own, other), AbilityScore.WISDOM, 15, "t")
    assert prepared.breakdown["aura_of_protection"] == 4


def test_an_incapacitated_covering_holder_gives_nothing() -> None:
    down = _pc(PALADIN, 6, charisma=18, conditions=(ConditionKind.UNCONSCIOUS,))
    wizard = _pc("classes.wizard", 3)
    prepared = saves.prepare(_covered(wizard, down), AbilityScore.WISDOM, 15, "t")
    assert "aura_of_protection" not in prepared.breakdown


def test_a_covered_creature_ally_saves_with_the_bonus() -> None:
    wolf = _creature()
    paladin = _pc(PALADIN, 6, charisma=16)
    base = saves.prepare(wolf, AbilityScore.WISDOM, 15, "t")
    covered = saves.prepare(_covered(wolf, paladin), AbilityScore.WISDOM, 15, "t")
    assert covered.modifier == base.modifier + 3


def test_a_covered_allys_immunity_and_existing_condition() -> None:
    """Devotion covers a Charmed ally's new Charm (Immunity) and leaves an
    existing Charmed with no effect while covered: it stays recorded, so it
    is back when the cover ends; never cleared here."""
    paladin = _pc(PALADIN, 7, DEVOTION_OATH)
    charmed = _pc("classes.wizard", 3, conditions=(ConditionKind.CHARMED,))
    assert charmed.index is not None
    assert condition_immune(_covered(charmed, paladin), ConditionKind.CHARMED)
    assert not condition_immune(charmed, ConditionKind.CHARMED)
    covered = _covered(charmed, paladin)
    assert ConditionKind.CHARMED not in {e.condition for e in effective(covered, C25)}
    assert ConditionKind.CHARMED in {e.condition for e in effective(charmed, C25)}
    assert [c.condition for c in covered.stored.state.conditions or ()] == [
        ConditionKind.CHARMED
    ]
    # The aura holder Incapacitated: the condition has its effect again.
    off = _pc(PALADIN, 7, DEVOTION_OATH, conditions=(ConditionKind.STUNNED,))
    assert ConditionKind.CHARMED in {
        e.condition for e in effective(_covered(charmed, off), C25)
    }


def test_a_frightened_allys_disadvantage_goes_while_courage_covers_it() -> None:
    from afterworlds.pipeline.rpg.saves import condition_modifiers

    paladin = _pc(PALADIN, 10)
    scared = _pc("classes.fighter", 3, conditions=(ConditionKind.FRIGHTENED,))
    assert scared.index is not None
    assert {e.condition for e in effective(scared, C25)} == {ConditionKind.FRIGHTENED}
    assert effective(_covered(scared, paladin), C25) == ()
    # A new Frightened: the covered ally is immune, an uncovered one is not.
    calm = _pc("classes.fighter", 3)
    assert condition_immune(_covered(calm, paladin), ConditionKind.FRIGHTENED)
    assert not condition_immune(calm, ConditionKind.FRIGHTENED)
    assert not condition_immune(
        _covered(calm, _pc(PALADIN, 9)), ConditionKind.FRIGHTENED
    )
    # (Frightened touches no save: the ability-check path reads the same list.)
    assert condition_modifiers(_covered(scared, paladin), C25, None) == ([], [], [], 0)


# ---------------------------------------------------------------------------
# 4. The service's aura check (who covers whom)
# ---------------------------------------------------------------------------


def _key(subject: Any) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def test_a_named_typed_aura_no_longer_refuses_one_saver() -> None:
    paladin, wizard = _pc(PALADIN, 6), _pc("classes.wizard", 3)
    bystanders.check_auras([paladin], [_key(wizard)], (_ref(paladin),))
    c24 = _pc(PALADIN, 6, index=C24)
    refusal = _refusal(
        lambda: bystanders.check_auras([c24], [_key(wizard)], (_ref(c24),))
    )
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_the_question_states_each_holders_reach() -> None:
    near, far = _pc(PALADIN, 6), _pc(PALADIN, 18)
    wizard = _pc("classes.wizard", 3)
    detail = _refusal(
        lambda: bystanders.check_auras([near, far], [_key(wizard)], None)
    ).detail
    assert f"{near.subject_id} (10-foot aura)" in detail
    assert f"{far.subject_id} (30-foot aura)" in detail


def test_one_list_cannot_cover_two_savers() -> None:
    paladin = _pc(PALADIN, 6)
    a, b = _pc("classes.wizard", 3), _pc("classes.fighter", 3)
    detail = _refusal(
        lambda: bystanders.check_auras([paladin], [_key(a), _key(b)], (_ref(paladin),))
    ).detail
    assert "2 other savers" in detail
    # The holder itself among the savers is not ambiguous: its aura is its own.
    bystanders.check_auras([paladin], [_key(paladin), _key(a)], (_ref(paladin),))
    # Named out of range (an empty list), two savers are no question.
    bystanders.check_auras([paladin], [_key(a), _key(b)], ())


def test_a_holder_the_turn_could_change_still_refuses() -> None:
    paladin, wizard = _pc(PALADIN, 6), _pc("classes.wizard", 3)
    refusal = _refusal(
        lambda: bystanders.check_auras(
            [paladin],
            [_key(wizard)],
            (_ref(paladin),),
            unsettled=frozenset({str(paladin.subject_id)}),
        )
    )
    assert "aura_of_protection" in refusal.detail


def test_a_holder_incapacitated_by_a_timed_condition_still_refuses() -> None:
    """Whether a timed Stunned lapses before the save (an earlier edge) is
    unknown, so its aura is neither applied nor skipped."""
    paladin = _pc(PALADIN, 6)
    stunned = dataclasses.replace(
        paladin,
        stored=dataclasses.replace(
            paladin.stored,
            state=paladin.stored.state.model_copy(
                update={
                    "conditions": (
                        ConditionInstance(
                            instance_id="timed",
                            condition=ConditionKind.STUNNED,
                            visibility=ConditionVisibility.VISIBLE,
                            ends=EffectEnd(
                                kind="special",  # type: ignore[arg-type]
                                turn=TurnBoundEnd(
                                    boundary="end",  # type: ignore[arg-type]
                                    of=SubjectReference(
                                        kind="character",
                                        subject_id=paladin.subject_id,
                                    ),
                                ),
                            ),
                        ),
                    )
                }
            ),
        ),
    )
    wizard = _pc("classes.wizard", 3)
    assert not bystanders.settled_incapacitated(stunned)
    assert (
        "aura_of_protection"
        in _refusal(
            lambda: bystanders.check_auras([stunned], [_key(wizard)], (_ref(stunned),))
        ).detail
    )


def test_an_ally_already_frightened_is_asked_about() -> None:
    """The roller's condition: a Frightened wizard attacking, with a Paladin 10
    in the story, needs the GameMaster's answer; the Paladin's own
    Frightened needs none (its own Courage, typed, executes)."""
    paladin, wolf = _pc(PALADIN, 10), _creature()
    scared = _pc("classes.wizard", 3, conditions=(ConditionKind.FRIGHTENED,))
    attack = RollProposal(
        check_label="Attack",
        subsystem_tag="attack",
        visibility="shown",  # type: ignore[arg-type]
        operation="fixed_dc_check",
    )
    rollers, relevant = bystanders.conditioned(attack, scared, {_key(wolf): wolf}, [])
    assert rollers == [_key(scared)] and relevant == {auras.COURAGE}
    assert (
        "this roller's condition"
        in _refusal(
            lambda: bystanders.check_auras(
                [paladin], rollers, None, relevant, what="this roller's condition"
            )
        ).detail
    )
    bystanders.check_auras(
        [paladin], rollers, (_ref(paladin),), relevant, what="this roller's condition"
    )
    own = _pc(PALADIN, 10, conditions=(ConditionKind.FRIGHTENED,))
    assert bystanders.conditioned(attack, own, {}, []) == ([_key(own)], relevant)
    # Untyped on C24, the Paladin's own Courage refuses rather than ignore it.
    c24 = _pc(PALADIN, 10, index=C24, conditions=(ConditionKind.FRIGHTENED,))
    assert (
        "aura_of_courage"
        in _refusal(lambda: bystanders.conditioned(attack, c24, {}, [])).detail
    )


# ---------------------------------------------------------------------------
# 5. Death saves through the service (the start-turn save an aura covers)
# ---------------------------------------------------------------------------


def _dying(character: TurnCharacter) -> TurnCharacter:
    state = character.stored.state
    assert state.hit_points is not None
    down = ConditionInstance(
        instance_id="down",
        condition=ConditionKind.UNCONSCIOUS,
        visibility=ConditionVisibility.VISIBLE,
    )
    return srd_character(
        state.model_copy(
            update={
                "hit_points": state.hit_points.model_copy(update={"current": 0}),
                "conditions": (down,),
            }
        ),
        items=character.items,
        index=character.index,
    )


def _edge(subject: Any, **kw: Any) -> RollProposal:
    return RollProposal(
        check_label="Turn",
        subsystem_tag="turn",
        visibility="shown",  # type: ignore[arg-type]
        operation="begin_turn",
        subject=_ref(subject),
        **kw,
    )


def _death_turn(
    down: TurnCharacter, holders: list[TurnCharacter], face: int, **kw: Any
) -> dict[str, Any]:
    record = _death_record(down, holders, face, **kw)
    return dict(json.loads(record.modifiers_json))


def _death_record(
    down: TurnCharacter,
    holders: list[TurnCharacter],
    face: int,
    visibility: str = "shown",
    **kw: Any,
) -> Any:
    dice = MagicMock()
    dice.roll.side_effect = lambda e: DiceResult(
        expression=e, raw_rolls=(face,), chosen=face
    )
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: down,
        coordination_loader=lambda _story: StoredCoordination(
            _STORY_ID, 1, TurnCoordination()
        ),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: holders,
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        down,
        dice,
        provider=_FakeProvider(
            [
                _edge(down, **kw).model_dump(mode="json", exclude_none=True)
                | {"visibility": visibility}
            ]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    [record] = result.proposals
    return record


@pytest.mark.parametrize(
    ("named", "face", "result"),
    [
        (True, 8, "success"),  # 8 + 3 reaches 10
        (False, 8, "failure"),  # out of range: the face alone
        (True, 1, "failure"),  # a natural 1 stays the face's (two failures)
        (True, 6, "failure"),  # 6 + 3 is 9
    ],
)
def test_an_allys_death_save_covered_by_an_aura(
    named: bool, face: int, result: str
) -> None:
    paladin = _pc(PALADIN, 6, charisma=16)
    down = _dying(_pc("classes.wizard", 3))
    rolled = _death_turn(
        down, [paladin], face, auras_in_range=(_ref(paladin),) if named else ()
    )
    assert rolled["result"] == result, rolled
    assert ("aura_of_protection" in rolled) is named
    if named:
        assert rolled["aura_of_protection"] == 3
        assert rolled["total"] == face + 3
        assert rolled["aura_holder"] == str(paladin.subject_id)


@pytest.mark.parametrize(
    ("named", "face", "total", "outcome"),
    [
        (True, 8, 11, "success"),  # PR #255 review: the record said 8
        (False, 8, 8, "failure"),  # uncovered: the face is the total
        (True, 1, 4, "critical_failure"),  # the natural 1 stays the face's
        (True, 20, 23, "critical_success"),  # so does the natural 20
    ],
)
def test_a_covered_death_saves_record_total_is_face_plus_bonus(
    named: bool, face: int, total: int, outcome: str
) -> None:
    """The record (the audit row's and the Writer's source) carries the total
    compared against 10, while the raw roll keeps the natural face."""
    paladin = _pc(PALADIN, 6, charisma=16)
    down = _dying(_pc("classes.wizard", 3))
    in_range = (_ref(paladin),) if named else ()
    record = _death_record(down, [paladin], face, auras_in_range=in_range)
    assert record.raw_rolls == (face,)
    assert (record.total, record.outcome, record.dc) == (total, outcome, 10)
    shown = D20RulesSystemAdapter().to_writer_view(record)
    assert (shown.total, shown.dc, shown.outcome) == (total, 10, outcome)
    assert f"rolled {total}," in shown.player_facing_summary
    hidden = _death_record(
        down, [paladin], face, visibility="hidden", auras_in_range=in_range
    )
    assert (hidden.total, hidden.raw_rolls) == (total, (face,))
    told = D20RulesSystemAdapter().to_writer_view(hidden)
    assert (told.total, told.dc, told.outcome) == (None, None, None)


def test_an_allys_death_save_c24_control_refuses_before_any_die() -> None:
    paladin = _pc(PALADIN, 6, index=C24)
    down = _dying(_pc("classes.wizard", 3, index=C24))
    refusal = _refusal(
        lambda: _death_turn(down, [paladin], 8, auras_in_range=(_ref(paladin),))
    )
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def test_a_dying_paladins_own_death_save_has_no_bonus() -> None:
    down = _dying(_pc(PALADIN, 6, charisma=20))
    prepared = lifecycle.prepare(down)
    assert prepared.aura is None


# ---------------------------------------------------------------------------
# 6. Mindless Rage
# ---------------------------------------------------------------------------


def test_a_raging_berserker_is_immune_and_a_calm_one_is_not() -> None:
    raging = _berserker_6(C25, raging=True)
    calm = _berserker_6(C25, raging=False)
    for kind in (ConditionKind.CHARMED, ConditionKind.FRIGHTENED):
        assert condition_immune(raging, kind)
        assert not condition_immune(calm, kind)
    assert not condition_immune(raging, ConditionKind.POISONED)
    # Its Charmed save rolls (it was refused, naming Mindless Rage).
    saves.prepare(
        raging, AbilityScore.WISDOM, 15, "t", frozenset({ConditionKind.CHARMED})
    )
    c24 = _berserker_6(C24, raging=True)
    assert (
        "mindless_rage"
        in _refusal(
            lambda: saves.prepare(
                c24, AbilityScore.WISDOM, 15, "t", frozenset({ConditionKind.CHARMED})
            )
        ).detail
    )


def test_entering_rage_ends_charmed_and_frightened() -> None:
    from afterworlds.pipeline.rpg.auras import mindless_entry

    both = (ConditionKind.CHARMED, ConditionKind.FRIGHTENED)
    charmed = _berserker_6(C25, raging=False, conditions=both)
    ended = mindless_entry(charmed)
    assert sorted(e.target for e in ended) == ["charmed", "frightened"]
    assert {e.operation for e in ended} == {"clear_condition"}
    assert mindless_entry(_berserker_6(C25, raging=False)) == ()
    # Untyped (C24), entering while Charmed refuses before any effect.
    c24 = _berserker_6(C24, raging=False, conditions=both)
    assert "mindless_rage" in _refusal(lambda: mindless_entry(c24)).detail
    # Not a Berserker 6: nothing to end, nothing refused.
    plain = _with_state(
        _berserker_6(C24, raging=False, conditions=both),
        classes=tuple(
            c.model_copy(update={"level": 5})
            for c in _berserker_6(C24, raging=False).stored.state.classes or ()
        ),
    )
    assert mindless_entry(plain) == ()


def test_rage_entry_resolves_with_the_end() -> None:
    both = (ConditionKind.CHARMED,)
    charmed = _berserker_6(C25, raging=False, conditions=both)
    proposal = RollProposal(
        check_label="Rage",
        subsystem_tag="rage",
        visibility="shown",  # type: ignore[arg-type]
        operation="rage",
        rage="enter",
    )
    prepared = rage.prepare(proposal, charmed)
    effects, provenance = rage.resolve(prepared, None, instance_id="preview")
    assert [e.target for e in effects if e.operation == "clear_condition"] == [
        "charmed"
    ]
    recorded = json.loads(provenance)
    assert recorded[auras.MINDLESS_RAGE] == ["charmed"]
    assert f"feature:{auras.MINDLESS_RAGE}" in recorded["authorities"]
    # Applied, the Charmed leaves the sheet and the Rage stands.
    from afterworlds.services.dnd5e_state.turn import with_effects

    after = with_effects(charmed, list(effects))
    assert ConditionKind.CHARMED not in {
        c.condition for c in after.stored.state.conditions or ()
    }
    assert rage.active(after) is not None


# ---------------------------------------------------------------------------
# 7. A list reaches only what it was asked about
# ---------------------------------------------------------------------------


def test_cover_reaches_only_the_asked_subjects() -> None:
    """A Courage Paladin named for a wizard's save never reaches a Frightened
    goblin in the same operation: the aura covers allies, and the list was
    not asked about the goblin."""
    paladin = _pc(PALADIN, 10, charisma=16)
    wizard = _pc("classes.wizard", 3)
    goblin = _creature()
    proposal = _edge(wizard, auras_in_range=(_ref(paladin),))
    subjects: dict[tuple[str, str], Any] = {
        _key(wizard): wizard,
        _key(goblin): goblin,
        _key(paladin): paladin,
    }
    sheet, out = auras.cover(proposal, paladin, subjects, frozenset({_key(wizard)}))
    assert out[_key(wizard)].aura_cover == (paladin,)
    assert out[_key(goblin)].aura_cover == ()
    assert sheet.aura_cover == ()  # its own aura is its own
    assert saves.prepare(out[_key(goblin)], AbilityScore.WISDOM, 15, "t").breakdown == (
        saves.prepare(goblin, AbilityScore.WISDOM, 15, "t").breakdown
    )


def test_one_list_asked_about_two_subjects_across_questions_refuses() -> None:
    """The same list answers the save and the roller's condition: named for
    an operation asking about two subjects (a wizard's save and a Frightened
    attacker), it cannot say which it covers."""
    paladin, wizard, goblin = _pc(PALADIN, 6), _pc("classes.wizard", 3), _creature()
    detail = _refusal(
        lambda: bystanders.check_auras(
            [paladin],
            [_key(wizard)],
            (_ref(paladin),),
            among=[_key(wizard), _key(goblin)],
        )
    ).detail
    assert "2 other savers" in detail
    bystanders.check_auras(
        [paladin], [_key(wizard)], (_ref(paladin),), among=[_key(wizard)]
    )


# ---------------------------------------------------------------------------
# 8. Relentless Rage's save
# ---------------------------------------------------------------------------


def test_relentless_rages_save_takes_a_covering_aura() -> None:
    from tests.pipeline.rpg.test_relentless_persistent_rage import (
        _Decider,
        _drop,
        _raging,
    )

    paladin = _pc(PALADIN, 6, charisma=16)
    barbarian = _raging(11)
    plain = _drop(barbarian, _Decider("relentless_rage", 5))
    covered = _drop(_covered(barbarian, paladin), _Decider("relentless_rage", 5))
    assert "aura_of_protection" not in json.dumps(plain.relentless["save"])
    save = covered.relentless["save"]
    assert "aura_of_protection" in json.dumps(save), save


def test_relentless_rages_save_with_a_named_c25_holder_plays(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The C24 control (``test_save_contributor_discovery``) refuses this
    bite before any die; on C25 the service covers the dropped Barbarian
    with the named Paladin's aura and its Relentless save carries it."""
    from tests.pipeline.rpg import test_save_contributor_discovery as discovery
    from tests.pipeline.rpg.test_creature_attacks import _bite
    from tests.pipeline.rpg.test_save_contributor_discovery import (
        _barbarian_11,
        _reaction_spent,
        _turn,
    )

    class _Asks:
        """Every die a 12; the player makes the save (looked up on the type)."""

        def __init__(self) -> None:
            self.roll = MagicMock(side_effect=self._face)

        @staticmethod
        def _face(expression: str, *_: Any) -> DiceResult:
            return DiceResult(expression=expression, raw_rolls=(12,), chosen=12)

        def roll_described(self, expression: str, _request: Any) -> DiceResult:
            return self.roll(expression)  # type: ignore[no-any-return]

        def decide(self, _request: Any) -> str:
            return "relentless_rage"

    monkeypatch.setattr(discovery, "_death_dice", _Asks)
    paladin, wolf = _pc(PALADIN, 6, charisma=16), _creature()
    raging = _barbarian_11(raging=True)
    hp = raging.stored.state.hit_points
    assert hp is not None
    raging = _with_state(raging, hit_points=hp.model_copy(update={"current": 1}))
    result, dice = _turn(
        raging,
        _bite(wolf, raging, auras_in_range=(_ref(paladin),)),
        [paladin],
        document=_reaction_spent(wolf, raging),
        subjects=(wolf, raging),
    )
    assert dice.roll.called
    [record] = result.proposals
    [hit] = json.loads(record.modifiers_json)["damage"]
    relentless = hit["relentless_rage"]
    assert "aura_of_protection" in json.dumps(relentless.get("save")), relentless


# ---------------------------------------------------------------------------
# 8b. An area effect's per-target coverage (``aura_coverage``)
# ---------------------------------------------------------------------------


def _area(dragon: Any, *targets: Any, **selection: Any) -> RollProposal:
    from tests.pipeline.rpg.test_creature_effects import _breath

    breath = _breath(dragon, *targets)
    assert breath.creature_save_effect is not None
    return breath.model_copy(
        update={
            "creature_save_effect": breath.creature_save_effect.model_validate(
                breath.creature_save_effect.model_dump(mode="json") | selection
            )
        }
    )


def _coverage(holder: Any, *covered: Any) -> dict[str, Any]:
    return {
        "holder": _ref(holder).model_dump(mode="json"),
        "covers": [_ref(c).model_dump(mode="json") for c in covered],
    }


def _breath_turn(
    wizard: TurnCharacter,
    wolf: Any,
    paladin: TurnCharacter,
    targets: tuple[Any, ...] = (),
    **selection: Any,
) -> dict[str, dict[str, Any]]:
    """A wyrmling's Acid Breath on the wizard (the sheet) and a wolf (or on
    *targets*, in that order) through the service, the Paladin a story aura
    holder; each target's save by subject id."""
    from tests.pipeline.rpg.test_creature_effects import _dice, _wyrmling
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    dragon = _wyrmling()
    targets = targets or (wizard, wolf)
    by_id = {str(s.subject_id): s for s in (dragon, wolf, wizard, paladin, *targets)}
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=actor_turn(dragon),
        aura_loader=lambda _story: [paladin, wizard],
    )
    breath = _area(dragon, *targets, **selection)
    result = service.adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        wizard,
        _dice([8] * (len(targets) + 2)),  # spare d20s for a zero-HP save
        provider=_FakeProvider([breath.model_dump(mode="json", exclude_none=True)]),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    [record] = result.proposals
    _LAST[:] = [json.loads(record.modifiers_json)]
    return {t["subject"]["subject_id"]: t["save"] for t in _LAST[0]["targets"]}


_LAST: list[dict[str, Any]] = []


def _last_breath_record() -> dict[str, Any]:
    return _LAST[0]


def test_aura_coverage_covers_only_the_named_target_of_an_area() -> None:
    """The Paladin's aura covers the wizard in the breath and not the wolf
    beside it: one save carries the bonus and its authority, the other is
    the wolf's own. The bare list naming it for both still refuses, now
    pointing at ``aura_coverage``."""
    paladin, wizard, wolf = _pc(PALADIN, 6, charisma=16), _pc(WIZARD, 3), _creature()
    saves_by = _breath_turn(
        wizard, wolf, paladin, aura_coverage=[_coverage(paladin, wizard)]
    )
    mine, its = saves_by[str(wizard.subject_id)], saves_by[str(wolf.subject_id)]
    assert "aura_of_protection" in json.dumps(mine), mine
    assert f"character:{paladin.subject_id}/{auras.PROTECTION}" in json.dumps(mine)
    assert "aura_of_protection" not in json.dumps(its), its
    # Covering the wolf instead moves the bonus with it.
    swapped = _breath_turn(
        wizard, wolf, paladin, aura_coverage=[_coverage(paladin, wolf)]
    )
    assert "aura_of_protection" in json.dumps(swapped[str(wolf.subject_id)])
    assert "aura_of_protection" not in json.dumps(swapped[str(wizard.subject_id)])
    refusal = _refusal(
        lambda: _breath_turn(
            wizard, wolf, paladin, auras_in_range=[_ref(paladin).model_dump()]
        )
    )
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "2 other savers" in refusal.detail and "aura_coverage" in refusal.detail


@pytest.mark.parametrize("paladin_first", [True, False], ids=["first", "last"])
def test_a_paladin_inside_the_breath_covers_its_named_ally(
    paladin_first: bool,
) -> None:
    """Paladin, wizard and wolf in one breath (``playing-the-game.md``:1168:
    each saves against the one effect at once). The aura read at the time of
    the effect covers the Paladin's own save and the wizard's, never the
    wolf's, whichever order the targets resolve in: the breath's damage to
    the Paladin cannot reach back into these saves. Unanswered, the Turn is
    asked before any die (before, the Paladin among the savers was dropped
    from the question and the wizard's save silently went without it)."""
    paladin, wizard, wolf = _pc(PALADIN, 6, charisma=16), _pc(WIZARD, 3), _creature()
    order = (paladin, wizard, wolf) if paladin_first else (wizard, wolf, paladin)
    asked = _refusal(lambda: _breath_turn(wizard, wolf, paladin, order))
    assert asked.kind is RefusalKind.MISSING_STATE
    for named in (
        {"aura_coverage": [_coverage(paladin, wizard)]},
        {"auras_in_range": [], "aura_coverage": [_coverage(paladin, wizard)]},
    ):
        saves_by = _breath_turn(wizard, wolf, paladin, order, **named)
        own = json.dumps(saves_by[str(paladin.subject_id)])
        ally = json.dumps(saves_by[str(wizard.subject_id)])
        assert f"feature:{auras.PROTECTION}" in own, own
        assert f"character:{paladin.subject_id}/{auras.PROTECTION}" in ally, ally
        assert '"aura_of_protection": 3' in ally, ally
        assert "aura_of_protection" not in json.dumps(saves_by[str(wolf.subject_id)])
    # Named for no one, only its own save takes it.
    saves_by = _breath_turn(wizard, wolf, paladin, order, auras_in_range=[])
    assert "aura_of_protection" in json.dumps(saves_by[str(paladin.subject_id)])
    assert "aura_of_protection" not in json.dumps(saves_by[str(wizard.subject_id)])


def test_an_earlier_attack_on_the_paladin_still_unsettles_the_breath() -> None:
    """A prior operation of the Turn (an attack on the Paladin) could drop it
    before the breath: the aura check refuses its coverage by name, as
    before. The breath alone, or first, plays. (The aura check is called
    directly: the wyrmling's one Action cannot carry both in a real Turn.)"""
    from tests.pipeline.rpg.test_creature_attacks import _bite
    from tests.pipeline.rpg.test_creature_effects import _wyrmling

    paladin, wizard = _pc(PALADIN, 6, charisma=16), _pc(WIZARD, 3)
    dragon = _wyrmling()
    rend = _bite(dragon, paladin, entry="Rend", target_within_5_feet=True)
    breath = _area(dragon, paladin, wizard, aura_coverage=[_coverage(paladin, wizard)])
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(), aura_loader=lambda _story: [paladin, wizard]
    )

    def check(*proposals: RollProposal) -> None:
        subjects = {_key(dragon): dragon, _key(paladin): paladin}
        service._auras(_STORY_ID, wizard, list(proposals), subjects)

    refusal = _refusal(lambda: check(rend, breath))
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY, refusal
    assert auras.PROTECTION in refusal.detail
    check(breath)
    check(breath, rend)


def test_a_zero_hp_save_after_the_breath_keeps_the_narrow_refusal() -> None:
    """A zombie in the same breath may then make Undead Fortitude's save
    after the damage, by which time the breath may have dropped the Paladin:
    covering it still refuses by name before any die. Covering only the
    wizard plays, and the zombie's save takes no aura."""
    paladin, wizard, wolf = _pc(PALADIN, 6, charisma=16), _pc(WIZARD, 3), _creature()
    barbarian = _creature("monsters.zombies.zombie", hp=15)
    order = (paladin, wizard, barbarian)
    refused = _refusal(
        lambda: _breath_turn(
            wizard,
            wolf,
            paladin,
            order,
            aura_coverage=[_coverage(paladin, wizard, barbarian)],
        )
    )
    assert refused.kind is RefusalKind.UNSUPPORTED_CAPABILITY, refused
    assert auras.PROTECTION in refused.detail
    saves_by = _breath_turn(
        wizard, wolf, paladin, order, aura_coverage=[_coverage(paladin, wizard)]
    )
    assert "aura_of_protection" in json.dumps(saves_by[str(wizard.subject_id)])
    assert "aura_of_protection" not in json.dumps(saves_by[str(barbarian.subject_id)])
    # The zombie's Undead Fortitude save (after the damage) takes none either.
    assert "aura_of_protection" not in json.dumps(_last_breath_record()["targets"][2])


def test_aura_coverage_is_validated_before_any_die() -> None:
    paladin, wizard, wolf = _pc(PALADIN, 6), _pc(WIZARD, 3), _creature()
    stranger = _creature()
    savers = [_key(wizard), _key(wolf)]
    in_range = (_ref(paladin),)
    pid = str(paladin.subject_id)
    # Named for one of two savers: no question left.
    named = {pid: frozenset({_key(wizard)})}
    bystanders.check_auras([paladin], savers, (), per_target=named)
    bystanders.check_auras([paladin], savers, None, per_target=named)
    for per_target, words in (
        ({pid: frozenset({_key(stranger)})}, "does not ask about"),
        ({str(wolf.subject_id): frozenset({_key(wizard)})}, "holds no such aura"),
    ):
        refusal = _refusal(
            lambda p=per_target: bystanders.check_auras(
                [paladin], savers, (), per_target=p
            )
        )
        assert refusal.kind is RefusalKind.INVALID_SELECTION
        assert words in refusal.detail
    both = _refusal(
        lambda: bystanders.check_auras(
            [paladin], savers, in_range, per_target={pid: frozenset({_key(wizard)})}
        )
    )
    assert "both auras_in_range and aura_coverage" in both.detail
    # A creature or a repeated holder entry is refused, not dropped.
    dragon = _creature()
    for entries in (
        [_coverage(wolf, wizard)],
        [_coverage(paladin, wizard), _coverage(paladin, wolf)],
    ):
        bad = _refusal(
            lambda e=entries: auras.coverage(
                _area(dragon, wizard, wolf, aura_coverage=e)
            )
        )
        assert bad.kind is RefusalKind.INVALID_SELECTION
    # Unexecuted (C24), the named holder still refuses by name.
    c24 = _pc(PALADIN, 6, index=C24)
    old = _refusal(
        lambda: bystanders.check_auras(
            [c24],
            savers,
            (),
            per_target={str(c24.subject_id): frozenset({_key(wizard)})},
        )
    )
    assert old.kind is RefusalKind.UNSUPPORTED_CAPABILITY


def _roar(target: Any, named: tuple[Any, ...]) -> dict[str, Any]:
    """A lion's Roar (Frightened on a failed Wisdom save; one target) on
    *target*, failed, through the service, a Paladin 10 of Devotion (Aura of
    Courage) in the story named in ``auras_in_range`` by *named*."""
    from tests.pipeline.rpg.test_before_dice import _changed
    from tests.pipeline.rpg.test_creature_effects import _dice
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    lion = _changed(_creature("animals.lion", hp=60), usage_counters=())
    sheet = target if isinstance(target, TurnCharacter) else _pc(WIZARD, 3)
    by_id = {str(s.subject_id): s for s in (lion, target, sheet, *named)}
    roar = RollProposal(
        check_label="Roar",
        subsystem_tag="save",
        visibility="shown",  # type: ignore[arg-type]
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(lion),
            entry="Roar",
            targets=(_ref(target),),
            auras_in_range=tuple(_ref(h) for h in named),
        ),
    )
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=actor_turn(lion),
        aura_loader=lambda _story: [*named, sheet],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        _dice([2]),
        provider=_FakeProvider([roar.model_dump(mode="json", exclude_none=True)]),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    [record] = result.proposals
    return {
        "provenance": json.loads(record.modifiers_json),
        "applied": [
            e.subject_id
            for e in record.sheet_effects
            if e.operation == "apply_condition"
        ],
    }


def test_courage_leaves_its_ally_unfrightened_with_its_digest_on_the_record() -> None:
    """Through the service: the covered wizard fails the Roar and is not
    Frightened; the record names Courage's certified digest. The same Roar on
    a wolf the Paladin is not named for frightens it and records nothing."""
    paladin = _pc(PALADIN, 10, DEVOTION_OATH, charisma=10)
    wizard = _pc(WIZARD, 3)
    covered = _roar(wizard, (paladin,))
    [target] = covered["provenance"]["targets"]
    assert target.get("condition") == "immune", target
    assert covered["applied"] == []
    entry = covered["provenance"]["aura_immunities"][f"character:{wizard.subject_id}"]
    assert entry["frightened"]["suppressed"] is False
    assert entry["frightened"]["authorities"] == {
        f"character:{paladin.subject_id}/{auras.COURAGE}": auras.certify_template(
            C25, auras.COURAGE
        )
    }
    wolf = _creature()
    uncovered = _roar(wolf, ())
    [target] = uncovered["provenance"]["targets"]
    assert target.get("condition") == "frightened", target
    assert uncovered["applied"] == [wolf.subject_id]
    assert "aura_immunities" not in uncovered["provenance"]


def test_a_holder_inside_the_area_is_still_asked_about_the_others() -> None:
    """The Paladin is in the breath too: its own save is its own, but its
    aura may cover the other savers, so the question stands (before, the
    holder among the savers was dropped and the others' saves silently went
    without it)."""
    paladin, a, b = _pc(PALADIN, 6), _pc(WIZARD, 3), _creature()
    savers = [_key(paladin), _key(a), _key(b)]
    asked = _refusal(lambda: bystanders.check_auras([paladin], savers, None))
    assert asked.kind is RefusalKind.MISSING_STATE
    both = _refusal(lambda: bystanders.check_auras([paladin], savers, (_ref(paladin),)))
    assert "2 other savers" in both.detail
    stranger = _creature()
    stray = _refusal(
        lambda: bystanders.check_auras(
            [paladin],
            savers,
            (),
            per_target={str(paladin.subject_id): frozenset({_key(stranger)})},
        )
    )
    assert stray.kind is RefusalKind.INVALID_SELECTION
    bystanders.check_auras(
        [paladin],
        savers,
        (),
        per_target={str(paladin.subject_id): frozenset({_key(a)})},
    )
    # Alone in the area, its own save asks nothing.
    bystanders.check_auras([paladin], [_key(paladin)], None)


def test_per_target_immunity_never_crosses_to_an_uncovered_target() -> None:
    """A Devotion 7's Immunity to Charmed reaches the ally its entry names,
    not the other target; the record's provenance names the granting
    feature's digest for the covered one only, and for a suppressed Charmed
    says so."""
    devotion = _pc(PALADIN, 7, DEVOTION_OATH)
    ally = _pc(WIZARD, 3, conditions=(ConditionKind.CHARMED,))
    other = _pc("classes.fighter", 3)
    dragon = _creature()
    proposal = _area(dragon, ally, other, aura_coverage=[_coverage(devotion, ally)])
    subjects: dict[tuple[str, str], Any] = {
        _key(other): other,
        _key(devotion): devotion,
        _key(dragon): dragon,
    }
    sheet, out = auras.cover(
        proposal, ally, subjects, frozenset({_key(ally), _key(other)})
    )
    assert sheet.aura_cover == (devotion,) and out[_key(other)].aura_cover == ()
    assert condition_immune(sheet, ConditionKind.CHARMED)
    assert not condition_immune(out[_key(other)], ConditionKind.CHARMED)
    assert effective(sheet, C25) == ()  # the recorded Charmed has no effect
    found = auras.immunities(
        [sheet, out[_key(other)]],
        {_key(other): frozenset({ConditionKind.CHARMED})},
    )
    assert list(found) == [f"character:{ally.subject_id}"]
    charmed = found[f"character:{ally.subject_id}"]["charmed"]
    assert charmed["holder"] == str(devotion.subject_id)  # type: ignore[index]
    assert charmed["suppressed"] is True  # type: ignore[index]
    assert charmed["authorities"] == {  # type: ignore[index]
        f"character:{devotion.subject_id}/{auras.DEVOTION}": (
            auras.certify_template(C25, auras.DEVOTION)
        )
    }
    # A raging Berserker's own Mindless Rage is its own feature's digest.
    raging = _berserker_6(C25, raging=True)
    own = auras.immunities(
        [raging], {_key(raging): frozenset({ConditionKind.FRIGHTENED})}
    )
    assert own[f"character:{raging.subject_id}"]["frightened"][  # type: ignore[index]
        "authorities"
    ] == {
        f"feature:{auras.MINDLESS_RAGE}": auras.certify_template(
            C25, auras.MINDLESS_RAGE
        )
    }


# ---------------------------------------------------------------------------
# 9. A sheet leaving the subclass unchosen (#231 AC2): its own feature
# ---------------------------------------------------------------------------


def _unchosen(character: TurnCharacter) -> TurnCharacter:
    return _with_state(
        character,
        classes=tuple(
            c.model_copy(update={"subclass_record_key": None})
            for c in character.stored.state.classes or ()
        ),
    )


_CHECK = RollProposal(
    check_label="Check",
    subsystem_tag="check",
    visibility="shown",  # type: ignore[arg-type]
    operation="fixed_dc_check",
)


def test_an_unchosen_paladin_7_already_charmed_is_asked_for_its_repair() -> None:
    """Its own Aura of Devotion would leave the Charmed with no effect, and
    whether it holds it is unknown: as the roller it refuses, pointing at the
    sheet's repair, rather than play the Charmed. Chosen, the Immunity
    executes and nothing is asked; below 7, there is nothing to ask."""
    charmed = (ConditionKind.CHARMED,)
    unchosen = _unchosen(_pc(PALADIN, 7, DEVOTION_OATH, conditions=charmed))
    refusal = _refusal(lambda: bystanders.conditioned(_CHECK, unchosen, {}, []))
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert auras.DEVOTION in refusal.detail
    chosen = _pc(PALADIN, 7, DEVOTION_OATH, conditions=charmed)
    bystanders.conditioned(_CHECK, chosen, {}, [])
    assert effective(chosen, C25) == ()
    sixth = _unchosen(_pc(PALADIN, 6, DEVOTION_OATH, conditions=charmed))
    bystanders.conditioned(_CHECK, sixth, {}, [])


def test_an_unchosen_raging_barbarian_6_already_frightened_is_asked() -> None:
    frightened = (ConditionKind.FRIGHTENED,)
    unchosen = _unchosen(_berserker_6(C25, raging=True, conditions=frightened))
    refusal = _refusal(lambda: bystanders.conditioned(_CHECK, unchosen, {}, []))
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert auras.MINDLESS_RAGE in refusal.detail
    # Not raging, Mindless Rage cannot bear on it: nothing to ask.
    calm = _unchosen(_berserker_6(C25, raging=False, conditions=frightened))
    bystanders.conditioned(_CHECK, calm, {}, [])
    chosen = _berserker_6(C25, raging=True, conditions=frightened)
    bystanders.conditioned(_CHECK, chosen, {}, [])
    assert effective(chosen, C25) == ()


def test_an_unchosen_barbarian_6_entering_rage_charmed_refuses() -> None:
    """Whether entering ends its Charmed is unknown: refused, not kept."""
    charmed = (ConditionKind.CHARMED,)
    unchosen = _unchosen(_berserker_6(C25, raging=False, conditions=charmed))
    refusal = _refusal(lambda: auras.mindless_entry(unchosen))
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert auras.MINDLESS_RAGE in refusal.detail
    assert auras.mindless_entry(_unchosen(_berserker_6(C25, raging=False))) == ()
