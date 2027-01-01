"""CRD Issue 15d (#231 M2): Uncanny Dodge and Deflect Attacks, a character's
Reaction to a hit (``classes.md``:7012, :5103-5105).

Through the service (``prepare_turn`` then ``resolve_turn``) on the selected
release (C28) as recorded and certified, nothing injected: the
defender's question after the damage dice, a take and a decline, the halving
and the rolled reduction applied before responses, the redirect's Focus,
save and damage, what rules the offer out (sight, a spent Reaction, one take
per run), the GameMaster's required facts, a hidden attack's question, and
the hold before any die with both features stripped explicitly.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore, DamageType
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import DiceResult, HitDefense, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import hit_defense
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.rpg import c28_martial
from tests.pipeline.rpg.test_creature_attacks import _bite
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_retaliation import _encounter, _play, _refusal
from tests.pipeline.rpg.test_weapon_attacks import _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

UD, DA = hit_defense.UNCANNY_DODGE, hit_defense.DEFLECT_ATTACKS
FOCUS = "classes.monk:focus_points"


@lru_cache(maxsize=1)
def candidate() -> AuthorityIndex:
    """The selected release, which types both Reactions (kept by this name:
    other suites import it)."""
    index = selected_index()
    for where in (_UD_ROW, _DA_ROW):
        component = index.component(*where)
        assert component is not None and component.facts, where
    return index


_UD_ROW = ("classes.rogue.uncanny_dodge", "uncanny_dodge")
_DA_ROW = ("classes.monk.deflect_attacks", "deflect_attacks")


def _hero(
    class_key: str, level: int, subclass: str, index: AuthorityIndex | None = None
) -> TurnCharacter:
    index = index or candidate()
    state = legal_character(index, class_key, level, subclass=subclass)
    hp = state.hit_points
    assert hp is not None
    fresh = hp.model_copy(update={"current": 60, "maximum": 60})
    return srd_character(state.model_copy(update={"hit_points": fresh}), index=index)


def _rogue(index: AuthorityIndex | None = None) -> TurnCharacter:
    return _hero("classes.rogue", 5, "classes.rogue.thief", index)


def _monk(index: AuthorityIndex | None = None) -> TurnCharacter:
    return _hero("classes.monk", 3, "classes.monk.warrior_of_the_open_hand", index)


def DEX(hero: TurnCharacter) -> int:  # noqa: N802
    return hit_defense._modifier(hero, AbilityScore.DEXTERITY)  # noqa: SLF001


def WIS(hero: TurnCharacter) -> int:  # noqa: N802
    return hit_defense._modifier(hero, AbilityScore.WISDOM)  # noqa: SLF001


def _with_state(subject: Any, **update: Any) -> Any:
    from dataclasses import replace

    state = subject.stored.state.model_copy(update=update)
    return replace(subject, stored=replace(subject.stored, state=state))


def _subjects(*creatures: TurnCreature) -> dict[tuple[str, str], Any]:
    return {("creature", str(c.subject_id)): c for c in creatures}


def _ref(subject: Any) -> SubjectRef:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectRef(kind=kind, subject_id=subject.subject_id)


def _attack(
    wolf: TurnCreature,
    hero: TurnCharacter,
    *,
    sees: bool | None = True,
    redirect: tuple[Any, ...] = (),
    hidden: bool = False,
    **facts: Any,
) -> RollProposal:
    proposal = _bite(wolf, _ref(hero), **facts)
    return proposal.model_copy(
        update={
            "visibility": RollVisibility.HIDDEN if hidden else RollVisibility.SHOWN,
            "hit_defense": (
                None
                if sees is None
                else HitDefense(
                    sees_attacker=sees, redirect_within=tuple(map(_ref, redirect))
                )
            ),
        }
    )


class _Table:
    """Answers the defensive questions in turn (any other: ``None``); each d20
    face in turn; every other die shows *damage*."""

    def __init__(
        self,
        answers: tuple[str, ...],
        d20s: tuple[int, ...],
        damage: int,
        faces: dict[str, int] | None = None,
    ):
        self.answers, self.d20s, self.damage = list(answers), list(d20s), damage
        self.faces = faces or {}
        self.asked: list[Any] = []
        self.rolled: list[str] = []

    @contextmanager
    def operation(self, index: int, hidden: bool) -> Iterator[None]:
        yield

    def decide(self, request: Any) -> str | None:
        if not set(request.source_refs) <= {UD, DA}:
            return None
        self.asked.append(request)
        return self.answers.pop(0)

    def roll_described(self, expression: str, request: Any) -> DiceResult:
        return self.roll(expression)

    def roll(self, expression: str) -> DiceResult:
        self.rolled.append(expression)
        face = (
            self.d20s.pop(0)
            if "d20" in expression
            else self.faces.get(expression, self.damage)
        )
        faces = (face, face) if expression.startswith("2d20") else (face,)
        return DiceResult(expression=expression, raw_rolls=faces, chosen=face)


def _hp(record: Any, hero: TurnCharacter) -> int | None:
    found = [
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.subject_id == hero.subject_id and e.target == "current_hp"
    ]
    return found[-1] if found else None


def _counter(record: Any, counter_id: str) -> Any:
    return next(
        json.loads(e.value_json)
        for e in record.sheet_effects
        if e.target == "usage_counter"
        and json.loads(e.value_json)["counter_id"] == counter_id
    )


# ---------------------------------------------------------------------------
# Untyped, the hold stands
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("build", [_rogue, _monk])
def test_untyped_the_hold_stands_before_any_die(build: Any) -> None:
    # Explicit mutation: the selected release with both Reactions untyped.
    hero = build(c28_martial.untyped(selected_index(), _UD_ROW, _DA_ROW))
    wolf = _creature()
    refusal = _refusal(hero, [_attack(wolf, hero)], wolf)
    assert refusal.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    feature = UD if build is _rogue else DA
    assert feature in str(refusal)


def test_the_gamemasters_facts_are_required_before_any_die() -> None:
    hero, wolf = _rogue(), _creature()
    refusal = _refusal(hero, [_attack(wolf, hero, sees=None)], wolf)
    assert refusal.kind is RefusalKind.MISSING_STATE
    assert "hit_defense" in str(refusal)


def test_a_redirect_needs_a_reaction_that_redirects() -> None:
    hero, wolf = _rogue(), _creature()
    refusal = _refusal(hero, [_attack(wolf, hero, redirect=(wolf,))], wolf)
    assert refusal.kind is RefusalKind.INVALID_SELECTION
    assert "redirect" in str(refusal)


def test_hit_defense_is_refused_on_a_creature_target() -> None:
    wolf, other = _creature(), _creature()
    proposal = _bite(wolf, _ref(other)).model_copy(
        update={"hit_defense": HitDefense(sees_attacker=True)}
    )
    with pytest.raises(AdjudicationRefusal, match="only for a character target"):
        hit_defense.plan(
            proposal,
            other,
            {},
            melee=True,
            reaction_spent=False,
            damage_types=[DamageType.PIERCING],
        )


# ---------------------------------------------------------------------------
# Uncanny Dodge
# ---------------------------------------------------------------------------


def test_uncanny_dodge_halves_the_hit_when_the_player_takes_it() -> None:
    hero, wolf = _rogue(), _creature()
    table = _Table((f"take:{UD}",), (19,), damage=5)  # 5 + 2 = 7
    [record] = _play(hero, [_attack(wolf, hero)], table, wolf)
    assert len(table.asked) == 1
    asked = table.asked[0]
    assert asked.decider == ("character", str(hero.subject_id))
    assert "7 damage" in asked.prompt  # shown: the player sees the amount
    assert _hp(record, hero) == 60 - 3  # 7 halved, rounded down
    defense = json.loads(record.modifiers_json)["hit_defense"]
    assert (defense["before"], defense["reduction"], defense["after"]) == (7, 4, 3)
    assert record.reactions_taken == (_ref(hero),)


def test_a_decline_spends_nothing_and_the_hit_lands_whole() -> None:
    hero, wolf = _rogue(), _creature()
    table = _Table((hit_defense.DECLINE,), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero)], table, wolf)
    assert _hp(record, hero) == 60 - 7
    assert record.reactions_taken == ()
    assert json.loads(record.modifiers_json)["hit_defense"]["decision"] == "decline"


def test_unseen_attacker_rules_uncanny_dodge_out_unasked() -> None:
    """PR #268: the attacker is really unseen (magical Darkness, which the
    Rogue's Darkvision can't pierce); the attack's own sight governs, so a
    contrary sees_attacker is refused (test_m2_attack_sight_readers.py)."""
    hero, wolf = _rogue(), _creature()
    table = _Table((), (19,), damage=5)
    dark = {"attacker_light": "magical_darkness", "distance_ft": 5}
    [record] = _play(hero, [_attack(wolf, hero, sees=False, **dark)], table, wolf)
    assert table.asked == [] and _hp(record, hero) == 60 - 7


def test_a_spent_reaction_rules_it_out_unasked() -> None:
    hero, wolf = _rogue(), _creature()
    table = _Table((), (19,), damage=5)
    document = _encounter(hero, wolf, spent=True)
    [record] = _play(hero, [_attack(wolf, hero)], table, wolf, document=document)
    assert table.asked == [] and _hp(record, hero) == 60 - 7


def test_one_take_per_reaction_across_a_multiattack() -> None:
    hero, bear = _rogue(), _creature("animals.brown_bear", hp=34)
    table = _Table((f"take:{UD}",), (19, 19), damage=5)
    bite, claw = (
        _attack(bear, hero, entry=e, multiattack=True) for e in ("Bite", "Claw")
    )
    first, second = _play(hero, [bite, claw], table, bear)
    assert len(table.asked) == 1
    assert first.reactions_taken == (_ref(hero),) and second.reactions_taken == ()
    taken = json.loads(first.modifiers_json)["hit_defense"]
    assert _hp(first, hero) == 60 - taken["after"]


def test_a_hidden_attacks_question_names_no_number() -> None:
    hero, wolf = _rogue(), _creature()
    table = _Table((f"take:{UD}",), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero, hidden=True)], table, wolf)
    prompt = table.asked[0].prompt
    assert not any(ch.isdigit() for ch in prompt), prompt
    assert _hp(record, hero) == 60 - 3


def test_a_miss_asks_nothing() -> None:
    hero, wolf = _rogue(), _creature()
    table = _Table((), (2,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero)], table, wolf)
    assert table.asked == [] and record.reactions_taken == ()


def test_a_companion_defender_is_asked_by_name_with_the_numbers() -> None:
    """A GameMaster-run companion's choice is the GameMaster's (``SequenceDice``
    routes a non-hero decider there), so even a hidden hit is put in numbers."""
    from dataclasses import replace

    from afterworlds.models.dnd5e_state import ZeroHitPointTreatment

    hero = _rogue()
    ally = replace(
        _rogue(), zero_hit_point_treatment=ZeroHitPointTreatment(subject="character")
    )
    wolf = _creature()
    table = _Table((f"take:{UD}",), (19,), damage=5)
    proposal = _attack(wolf, ally, hidden=True)
    service_subjects = (wolf, ally)
    [record] = _play(hero, [proposal], table, *service_subjects)
    asked = table.asked[0]
    assert asked.decider == ("character", str(ally.subject_id))
    assert "7 damage" in asked.prompt
    assert _hp(record, ally) == 60 - 3


def test_an_incapacitated_defender_is_not_asked() -> None:
    from dataclasses import replace

    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from afterworlds.models.dnd5e_state import ConditionInstance, GrantSource
    from afterworlds.models.enums import ConditionVisibility

    hero, wolf = _rogue(), _creature()
    stunned = ConditionInstance(
        instance_id="stun",
        condition=ConditionKind.INCAPACITATED,
        visibility=ConditionVisibility.VISIBLE,
        source=GrantSource(record_key="rules_glossary.incapacitated"),
    )
    state = hero.stored.state.model_copy(update={"conditions": (stunned,)})
    hero = replace(hero, stored=replace(hero.stored, state=state))
    table = _Table((), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero)], table, wolf)
    assert table.asked == [] and record.reactions_taken == ()


def test_a_weapon_attack_against_a_character_is_answered() -> None:
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
    from tests.pipeline.rpg.test_weapon_attacks import CLUB, _attacker, _proposal

    attacker, hero = _attacker(CLUB), _rogue()
    proposal = _proposal(hero).model_copy(
        update={"hit_defense": HitDefense(sees_attacker=True)}
    )
    table = _Table((f"take:{UD}",), (19,), damage=4)
    result = D20RulesSystemAdapter().resolve_roll(
        proposal,
        attacker,
        None,
        table,
        False,
        {("character", str(hero.subject_id)): hero},
    )
    assert len(table.asked) == 1
    defense = json.loads(result.modifiers_json)["hit_defense"]
    assert defense["after"] == defense["before"] // 2
    assert result.reactions_taken == (_ref(hero),)


# ---------------------------------------------------------------------------
# Deflect Attacks
# ---------------------------------------------------------------------------


def test_deflect_attacks_rolls_its_reduction_and_redirects_on_zero() -> None:
    hero, wolf = _monk(), _creature(hp=30)
    other = _creature(hp=30)
    # Bite 5 + 2 = 7; reduction 1d10 (5) + Dexterity + Monk 3 covers it.
    table = _Table((f"take:{DA}", "redirect:0"), (19, 2), damage=5)
    proposal = _attack(wolf, hero, redirect=(other,))
    [record] = _play(hero, [proposal], table, wolf, other)
    assert _hp(record, hero) in (None, 60)  # reduced to 0: no Hit Points lost
    defense = json.loads(record.modifiers_json)["hit_defense"]
    assert defense["after"] == 0 and defense["redirect"]["decision"] == "redirect"
    # The reduction rolled (5 + Dex + 3) covers the 7, capped at it.
    assert 5 + DEX(hero) + 3 >= 7 and defense["reduction"] == 7
    redirect = defense["redirect"]
    assert redirect["save"]["outcome"] == "failure"
    assert redirect["save"]["dc"] == 8 + 2 + WIS(hero)  # Monk's Focus save DC
    assert (redirect["focus_before"], redirect["focus_after"]) == (3, 2)
    assert _counter(record, FOCUS)["expended"] == 1
    # Two Martial Arts dice (d6 at Monk 3, the table's 5) plus Dexterity.
    assert "2d6" in table.rolled and "1d10" in table.rolled
    assert _hp(record, other) == 30 - (5 + DEX(hero))
    assert record.reactions_taken == (_ref(hero),)


def test_a_redirect_saved_against_deals_nothing_but_spends_focus() -> None:
    hero, wolf = _monk(), _creature()
    other = _creature(hp=30)
    table = _Table((f"take:{DA}", "redirect:0"), (19, 20), damage=5)
    [record] = _play(hero, [_attack(wolf, hero, redirect=(other,))], table, wolf, other)
    redirect = json.loads(record.modifiers_json)["hit_defense"]["redirect"]
    assert redirect["save"]["outcome"] in ("success", "critical_success")
    assert _hp(record, other) is None and "2d6" not in table.rolled
    assert _counter(record, FOCUS)["expended"] == 1


def test_no_focus_left_offers_no_redirect() -> None:
    hero, wolf = _monk(), _creature()
    spent = tuple(
        c.model_copy(update={"expended": c.maximum}) if c.counter_id == FOCUS else c
        for c in hero.stored.state.usage_counters or ()
    )
    hero = _with_state(hero, usage_counters=spent)
    table = _Table((f"take:{DA}",), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero, redirect=(wolf,))], table, wolf)
    defense = json.loads(record.modifiers_json)["hit_defense"]
    assert len(table.asked) == 1 and defense["after"] == 0
    assert defense["redirect"] == {"offered": False, "focus_left": 0}


def test_deflect_attacks_is_not_offered_against_other_damage_types() -> None:
    hero, wolf = _monk(), _creature()
    proposal = _attack(wolf, hero)
    for kinds, offered in (([DamageType.FIRE], False), ([DamageType.PIERCING], True)):
        found = hit_defense.plan(
            proposal,
            hero,
            {},
            melee=True,
            reaction_spent=False,
            damage_types=kinds,
            attacker=wolf,
        )
        assert (found is not None) is offered, kinds


def test_the_reduction_falls_first_where_it_saves_the_defender_most(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Resistant to poison: the reduction is taken from the piercing first."""
    from afterworlds.ingestion.mechanical.representation import DamageResponseKind
    from afterworlds.pipeline.rpg import defense

    monkeypatch.setattr(
        defense,
        "damage_responses",
        lambda _t, kind, _l=None: (
            (DamageResponseKind.RESISTANCE,) if kind is DamageType.POISON else ()
        ),
    )
    parts = [(6, DamageType.POISON), (4, DamageType.PIERCING)]
    spread = hit_defense._spread(_rogue(), parts, 5, None)  # noqa: SLF001
    assert spread == ((5, DamageType.POISON), (0, DamageType.PIERCING))


@pytest.mark.parametrize("who", ["defender", "attacker", "redirect"])
def test_a_sight_statement_the_record_contradicts_is_refused(who: str) -> None:
    from afterworlds.ingestion.mechanical.representation import ConditionKind
    from afterworlds.models.dnd5e_state import ConditionInstance, GrantSource
    from afterworlds.models.enums import ConditionVisibility

    def unseen(kind: ConditionKind) -> Any:
        return ConditionInstance(
            instance_id="sight",
            condition=kind,
            visibility=ConditionVisibility.VISIBLE,
            source=GrantSource(record_key="rules_glossary.condition"),
        )

    hero, wolf, other = _monk(), _creature(), _creature()
    if who == "defender":
        hero = _with_state(hero, conditions=(unseen(ConditionKind.BLINDED),))
    else:
        marked = _with_state(
            wolf if who == "attacker" else other,
            conditions=(unseen(ConditionKind.INVISIBLE),),
        )
        wolf, other = (marked, other) if who == "attacker" else (wolf, marked)
    proposal = _attack(wolf, hero, redirect=(other,) if who == "redirect" else ())
    with pytest.raises(AdjudicationRefusal, match="Blinded or"):
        hit_defense.plan(
            proposal,
            hero,
            _subjects(other),
            melee=True,
            reaction_spent=False,
            damage_types=[DamageType.PIERCING],
            attacker=wolf,
        )


def test_no_redirect_spends_no_focus() -> None:
    hero, wolf = _monk(), _creature()
    table = _Table((f"take:{DA}", hit_defense.NO_REDIRECT), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero, redirect=(wolf,))], table, wolf)
    assert not any(e.target == "usage_counter" for e in record.sheet_effects)
    assert json.loads(record.modifiers_json)["hit_defense"]["redirect"]["decision"] == (
        "no_redirect"
    )


def test_a_reduction_short_of_zero_offers_no_redirect() -> None:
    hero, wolf = _monk(), _creature()
    # Bite 12 + 2 = 14; the reduction die shows 1: 1 + Dexterity + 3 < 14.
    table = _Table((f"take:{DA}",), (19,), damage=12, faces={"1d10": 1})
    [record] = _play(hero, [_attack(wolf, hero, redirect=(wolf,))], table, wolf)
    defense = json.loads(record.modifiers_json)["hit_defense"]
    assert len(table.asked) == 1  # no redirect question
    assert defense["after"] > 0 and "redirect" not in defense
    assert _hp(record, hero) == 60 - defense["after"]
    assert not any(e.target == "usage_counter" for e in record.sheet_effects)


def _companion(hero: TurnCharacter) -> TurnCharacter:
    from dataclasses import replace

    from afterworlds.models.dnd5e_state import ZeroHitPointTreatment

    return replace(
        hero, zero_hit_point_treatment=ZeroHitPointTreatment(subject="character")
    )


def test_a_redirect_onto_a_companion_is_its_save_and_damage() -> None:
    """A character is a creature: the companion within range makes the
    Dexterity save and takes the redirected damage on its own row."""
    hero, wolf = _monk(), _creature(hp=30)
    ally = _companion(_hero("classes.fighter", 3, "classes.fighter.champion"))
    table = _Table((f"take:{DA}", "redirect:0"), (19, 2), damage=5)
    proposal = _attack(wolf, hero, redirect=(ally,))
    assert ("character", str(ally.subject_id)) in D20RulesSystemAdapter().savers(
        proposal, hero, _subjects(wolf)
    )
    [record] = _play(
        hero, [proposal], table, wolf, ally, document=_encounter(hero, wolf)
    )
    redirect = json.loads(record.modifiers_json)["hit_defense"]["redirect"]
    assert redirect["creature"] == {
        "kind": "character",
        "subject_id": str(ally.subject_id),
    }
    assert redirect["save"]["outcome"] == "failure"
    assert _hp(record, ally) == 60 - (5 + DEX(hero))
    assert _counter(record, FOCUS)["expended"] == 1


def test_a_companions_redirect_onto_the_hero() -> None:
    """The GameMaster's companion Monk redirects onto the Turn's own hero,
    read from the Turn's sheet (no subject loads it twice)."""
    sheet = _hero("classes.fighter", 3, "classes.fighter.champion")
    monk, wolf = _companion(_monk()), _creature(hp=30)
    table = _Table((f"take:{DA}", "redirect:0"), (19, 2), damage=5)
    proposal = _attack(wolf, monk, redirect=(sheet,))
    [record] = _play(
        sheet, [proposal], table, wolf, monk, document=_encounter(sheet, wolf)
    )
    redirect = json.loads(record.modifiers_json)["hit_defense"]["redirect"]
    assert redirect["creature"]["subject_id"] == str(sheet.subject_id)
    assert _hp(record, sheet) == 60 - (5 + DEX(monk))
    assert table.asked[0].decider == ("character", str(monk.subject_id))


def test_an_unsettled_rest_offers_no_redirect_and_spends_no_focus() -> None:
    """While a stopped rest's interruption is unsettled no Focus Point is
    spent (its credit and a waiting Uncanny Metabolism count them); the
    reduction itself, which costs none, still answers."""
    from afterworlds.pipeline.rpg import rest_marks
    from afterworlds.services.dnd5e_state.turn import with_effects
    from tests.pipeline.rpg.test_rest import _start

    resting = _start(_monk(), "short")
    [mark] = rest_marks.stopped(resting, "taking_damage")
    hero, wolf = with_effects(resting, [mark]), _creature()
    table = _Table((f"take:{DA}",), (19,), damage=5)
    [record] = _play(hero, [_attack(wolf, hero, redirect=(wolf,))], table, wolf)
    defense = json.loads(record.modifiers_json)["hit_defense"]
    assert defense["after"] == 0 and len(table.asked) == 1
    assert defense["redirect"] == {
        "offered": False,
        "focus_left": 3,
        "rest_unsettled": True,
    }
    assert not any(e.target == "usage_counter" for e in record.sheet_effects)


def test_flurry_then_a_redirect_in_one_turn_spend_both_focus_points() -> None:
    """Focus is conserved across operations: the Monk's Flurry spends one
    Point, the wolf's turn follows in the same Turn, and the redirect reads
    the counter as the Flurry left it (2 left), writing 2 expended, not 1."""
    from uuid import uuid4

    from afterworlds.models.dnd5e_state import InitiativeEntry, TurnCoordination
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state import coordination
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from afterworlds.services.dnd5e_state.turn import advanced
    from tests.pipeline.rpg.test_m2_martial_arts import _punch
    from tests.pipeline.rpg.test_retaliation import STORY
    from tests.pipeline.rpg.test_retaliation import _ref as _sref

    index = selected_index()
    hero, wolf, other = _monk(index), _creature(hp=40), _creature(hp=40)
    order = (
        InitiativeEntry(subject=_sref(hero), total=20),
        InitiativeEntry(subject=_sref(wolf), total=10),
        InitiativeEntry(subject=_sref(other), total=5),
    )
    doc, _ = coordination.start_encounter(
        TurnCoordination(), order, encounter_id=uuid4()
    )
    doc, _ = coordination.apply_edge(doc, "begin", _sref(hero), begun_this_turn=False)

    def edge(operation: str, who: Any) -> RollProposal:
        return RollProposal(
            check_label="Turn",
            subsystem_tag="turn",
            visibility=RollVisibility.SHOWN,
            operation=operation,
            subject=_ref(who),
        )

    proposals = [
        # Another wolf: a punch could leave its target unable to act.
        _punch(hero, other, extra="flurry_of_blows"),
        edge("end_turn", hero),
        edge("begin_turn", wolf),
        _attack(wolf, hero, redirect=(wolf,)),
    ]
    # The punch misses (2); the Bite hits (19); the redirect save fails (2).
    table = _Table((f"take:{DA}", "redirect:0"), (2, 19, 2), damage=5)
    service = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: {
            str(c.subject_id): c for c in (wolf, other)
        }[str(ref.subject_id)],
        coordination_loader=lambda _story: StoredCoordination(STORY, 1, doc),
        aura_loader=lambda _story: [],
        bounded_loader=lambda _story, _ref: [],
    )
    records: list[Any] = []
    prepared = service.prepare_turn(STORY, hero, proposals, decisions=True)
    service.resolve_turn(prepared, False, table, records)
    writes = [
        _counter(r, FOCUS)["expended"]
        for r in records
        if any(e.target == "usage_counter" for e in r.sheet_effects)
    ]
    assert writes == [1, 2]
    redirect = json.loads(records[-1].modifiers_json)["hit_defense"]["redirect"]
    assert (redirect["focus_before"], redirect["focus_after"]) == (2, 1)
    after, _ = advanced(
        hero, _subjects(wolf, other), tuple(e for r in records for e in r.sheet_effects)
    )
    [focus] = [
        c for c in after.stored.state.usage_counters or () if c.counter_id == FOCUS
    ]
    assert focus.expended == 2


SNAKE, RATS = "animals.venomous_snake", "animals.swarm_of_rats"


def _snake_bite_redirected(hidden: bool, answer: str) -> tuple[Any, Any, Any, Any]:
    """The Venomous Snake's Bite (Piercing plus Poison) on a Monk 3, deflected
    to 0 (the d10 shows 10) and redirected onto a Swarm of Rats, which
    resists Piercing and not Poison; the rats' save fails (2)."""
    hero, snake, rats = _monk(), _creature(SNAKE, hp=30), _creature(RATS, hp=40)
    table = _Table(
        (f"take:{DA}", answer), (19, 2), damage=5, faces={"1d10": 10}
    )  # every other die 5
    proposal = _attack(snake, hero, redirect=(rats,), hidden=hidden)
    [record] = _play(hero, [proposal], table, snake, rats)
    return hero, rats, table, record


def test_a_hidden_multi_type_redirect_takes_the_type_that_deals_most() -> None:
    """Hidden, the questions name no damage type (Owner ruling A): one option
    per creature. The redirect then takes the attack's type that deals the
    rats most, Poison (whole), not the first in order, Piercing (halved)."""
    hero, rats, table, record = _snake_bite_redirected(True, "redirect:0")
    told = json.dumps(
        [(a.prompt, [o.label for o in a.options]) for a in table.asked]
    ).lower()
    for secret in ("piercing", "poison"):
        assert secret not in told, told
    assert [o.option_id for o in table.asked[1].options] == [
        "redirect:0",
        hit_defense.NO_REDIRECT,
    ]
    redirect = json.loads(record.modifiers_json)["hit_defense"]["redirect"]
    assert (redirect["damage_type"], redirect["damage_type_chosen_by"]) == (
        "poison",
        "most_damage",
    )
    assert _hp(record, rats) == 40 - (5 + DEX(hero))  # Poison: not resisted


def test_a_shown_multi_type_redirect_is_the_players_type() -> None:
    """Shown, the player is offered each type and their pick stands, even
    the one the rats resist: Piercing, halved."""
    hero, rats, table, record = _snake_bite_redirected(False, "redirect:0")
    labels = [o.label for o in table.asked[1].options]
    name = rats.stored.display_name
    assert labels == [
        f"Redirect onto {name} (piercing)",
        f"Redirect onto {name} (poison)",
        "Don't redirect",
    ], labels
    redirect = json.loads(record.modifiers_json)["hit_defense"]["redirect"]
    assert redirect["damage_type"] == "piercing"
    assert "damage_type_chosen_by" not in redirect
    assert _hp(record, rats) == 40 - (5 + DEX(hero)) // 2


def test_deflect_attacks_at_monk_5_adds_its_level_and_redirects_two_d8() -> None:
    """Monk 5: the reduction is 1d10 + Dexterity + 5, and the redirect rolls
    two Martial Arts dice, d8 at Monk 5 (classes.md:5105, 5064)."""
    hero = _hero("classes.monk", 5, "classes.monk.warrior_of_the_open_hand")
    wolf, other = _creature(hp=30), _creature(hp=30)
    # The Bite 12 + 2 = 14; the d10 shows 1: short of it by 13 - Dex - 5.
    short = _Table((f"take:{DA}",), (19,), damage=12, faces={"1d10": 1})
    [record] = _play(hero, [_attack(wolf, hero)], short, wolf)
    defense = json.loads(record.modifiers_json)["hit_defense"]
    assert defense["reduction"] == 1 + DEX(hero) + 5
    assert _hp(record, hero) == 60 - (14 - defense["reduction"])
    # Covered (5 + 2 = 7), the redirect: two d8 (the table shows 5) + Dex.
    full = _Table((f"take:{DA}", "redirect:0"), (19, 2), damage=5)
    [record] = _play(hero, [_attack(wolf, hero, redirect=(other,))], full, wolf, other)
    assert "2d8" in full.rolled and "2d6" not in full.rolled
    assert _hp(record, other) == 30 - (5 + DEX(hero))


def _shot(archer: TurnCreature, hero: TurnCharacter, **facts: Any) -> RollProposal:
    return _attack(
        archer,
        hero,
        entry="Shortbow",
        range="within_normal_range",
        target_within_5_feet=False,
        hostiles_within_5_feet=(),
        **facts,
    )


def test_a_ranged_hit_is_deflected_and_redirected_within_60_feet() -> None:
    """A goblin's Shortbow (Piercing) hits the Monk: deflected to 0 and
    redirected onto another goblin 30 feet away, which a ranged attack's
    60 feet reaches and a melee attack's 5 would not (map); played, the
    second goblin takes the redirect."""
    from tests.pipeline.rpg.test_m1_protection_reach import _placement, _snap, _token

    goblin = "monsters.goblins.goblin_warrior"
    hero, archer, other = _monk(), _creature(goblin, hp=30), _creature(goblin, hp=30)
    shot = _shot(archer, hero, redirect=(other,))
    placed = _placement(
        _snap(_token(hero, (0, 0)), _token(archer, (8, 0)), _token(other, (6, 0)))
    )
    hit_defense.check_map(shot, (hero, archer, other), placed)  # 30 <= 60
    melee = _attack(archer, hero, redirect=(other,))
    with pytest.raises(Exception, match="the redirect reaches 5"):
        hit_defense.check_map(melee, (hero, archer, other), placed)
    table = _Table((f"take:{DA}", "redirect:0"), (19, 2), damage=3)
    [record] = _play(hero, [shot], table, archer, other)
    defense = json.loads(record.modifiers_json)["hit_defense"]
    assert defense["after"] == 0 and defense["redirect"]["decision"] == "redirect"
    assert defense["redirect"]["damage_type"] == "piercing"
    assert _hp(record, other) == 30 - (3 + DEX(hero))


# ---------------------------------------------------------------------------
# The map (#211) and the plan's role marker
# ---------------------------------------------------------------------------


def test_the_map_refuses_a_redirect_creature_out_of_range() -> None:
    from tests.pipeline.rpg.test_m1_protection_reach import _placement, _snap, _token

    hero, wolf = _monk(), _creature()
    proposal = _attack(wolf, hero, redirect=(wolf,))
    near = _placement(_snap(_token(hero, (0, 0)), _token(wolf, (1, 0))))
    hit_defense.check_map(proposal, (hero, wolf), near)
    far = _placement(_snap(_token(hero, (0, 0)), _token(wolf, (2, 0))))
    with pytest.raises(Exception, match="10 feet"):
        hit_defense.check_map(proposal, (hero, wolf), far)
    hidden = _placement(_snap(_token(hero, (0, 0)), _token(wolf, (2, 0), hidden=True)))
    with pytest.raises(Exception, match="can't be resolved here yet"):
        hit_defense.check_map(proposal, (hero, wolf), hidden)
