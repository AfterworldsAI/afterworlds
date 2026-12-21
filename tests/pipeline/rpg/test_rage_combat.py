"""CRD Issue 15d (#231): Rage in combat. Rage Damage, Damage Resistance,
the end on falling Unconscious, and the extension by an attack roll against
an enemy.

Every run reads the recorded, selected release (``test_rage.selected_index``),
whose three Rage benefit facts and Barbarian Unarmored Defense are checked
equal to the candidate's payloads below. The Rage Damage column on the fact
is the SRD Barbarian Features table (``classes.md``:66-232: +2 at levels 1-8,
+3 at 9-15, +4 at 16-20).

The superseded C18, loaded from its pinned file, is the historical witness:
it types neither, and a story still bound to it is refused at the release.
The readers' own no-fact branches run on the in-memory variants
:func:`untyped_benefits` and :func:`untyped_unarmored` (the selected release with
those components as C18 recorded them; each is a template, certified per
subject, so the binding still certifies). :func:`c19_variant` (C19's facts
injected over ``real_index``) is kept, temporarily, for importers outside
this module until the behaviour matrix is proved on the recorded C19.
"""

from __future__ import annotations

import dataclasses
import json
from functools import lru_cache
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    ConditionKind,
    DamageType,
    EffectExtensionMeans,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    BaseArmorClass,
    GrantSource,
    RecordChoice,
    TurnCoordination,
    VocabularyChoice,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.models.rpg import (
    CreatureSaveEffectSelection,
    DiceResult,
    RollProposal,
    SubjectRef,
)
from afterworlds.pipeline.orchestrator.service import _with_fall
from afterworlds.pipeline.rpg import attacks, damage, defense, economy, rage
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.models import AdjudicationPassResult, PlayerInputRequired
from afterworlds.pipeline.rpg.steps import AcceptedDecision, SequenceDice
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, with_effects
from afterworlds.services.rules_authority.application import EffectiveFact
from tests.pipeline.rpg.test_creature_attacks import _bite, _ref
from tests.pipeline.rpg.test_creature_effects import _breath
from tests.pipeline.rpg.test_creature_effects import _dice as _creature_dice
from tests.pipeline.rpg.test_falls import _moved
from tests.pipeline.rpg.test_rage import (
    BENEFIT_COMPONENTS,
    C18_PROJECTION,
    C19_PROJECTION,
    _applied,
    _barbarian,
    _coordination,
    _me,
    _rage,
    _resolve,
    _with_state,
    c18_index,
    c19_index,
    reverted_to_c18,
    selected_index,
    untyped_benefits,
)
from tests.pipeline.rpg.test_weapon_attacks import _creature, _proposal
from tests.rpg_characters import item
from tests.services.dnd5e_state.builders import choice, real_index

RAGE = rage.RAGE


def _rage_damage(level: int) -> int:
    """The SRD Barbarian Features table's Rage Damage column."""
    return 2 if level <= 8 else 3 if level <= 15 else 4


#: C19's proposed payloads for Rage's three benefits (schema 31 as of
#: ``38017ca8``: the column rides on the fact).
_BENEFITS: dict[str, list[dict[str, Any]]] = {
    "rage_damage": [
        {
            "family": "attack_damage_bonus",
            "ability": "strength",
            "made_with": ["weapon", "unarmed_strike"],
            "bonus_by_level": [
                {"level": n, "bonus": _rage_damage(n)} for n in range(1, 21)
            ],
        }
    ],
    "damage_resistance": [
        {
            "family": "damage_response",
            "response": "resistance",
            "scope": "specific",
            "damage_type": kind,
            "except_types": [],
        }
        for kind in ("bludgeoning", "piercing", "slashing")
    ],
    "no_concentration_or_spells": [
        {
            "family": "effect_prohibition",
            "cannot": ["maintain_concentration", "cast_spells"],
        }
    ],
}


def _replaced(record: Any, component: str, facts: list[Any]) -> Any:
    def one(c: Any) -> Any:
        if c.semantic_key != component:
            return c
        return dataclasses.replace(
            c,
            handling=ComponentHandling.MIXED,
            facts=tuple(
                EffectiveFact(fact_key=f"c19-variant:{component}:{i}", fact=f)
                for i, f in enumerate(facts)
            ),
        )

    return dataclasses.replace(
        record, components=tuple(one(c) for c in record.components)
    )


UNARMORED = defense.BARBARIAN_UNARMORED
#: C19's proposed Unarmored Defense payload (schema 31, ``f1dacc0``).
_UNARMORED_DEFENSE: dict[str, Any] = {
    "family": "unarmored_armor_class",
    "base": 10,
    "adds_modifiers": ["dexterity", "constitution"],
    "shield_allowed": True,
}


@lru_cache(maxsize=1)
def c19_variant() -> AuthorityIndex:
    """``real_index`` with C19's three Rage benefits and Barbarian Unarmored
    Defense typed, in memory. Temporary: kept for importers outside this
    module; this module reads the recorded C19."""
    index = real_index()
    records = dict(index.records)
    for component, payloads in _BENEFITS.items():
        records[RAGE] = _replaced(
            records[RAGE], component, [fact_from_payload(p) for p in payloads]
        )
    records[UNARMORED] = _replaced(
        records[UNARMORED],
        "unarmored_defense",
        [fact_from_payload(_UNARMORED_DEFENSE)],
    )
    return dataclasses.replace(index, records=records)


@lru_cache(maxsize=1)
def untyped_unarmored() -> AuthorityIndex:
    """In-memory variant: the selected release with Barbarian Unarmored Defense
    as the superseded C18 recorded it (typing no formula)."""
    return reverted_to_c18((UNARMORED, "unarmored_defense"))


CLUB = dataclasses.replace(item("equipment.weapons.club"), equipped=True)
DAGGER = dataclasses.replace(item("equipment.weapons.dagger"), equipped=True)


STAFF = dataclasses.replace(item("equipment.weapons.quarterstaff"), equipped=True)


def _raging(index: AuthorityIndex | None = None, **kw: Any) -> TurnCharacter:
    """A raging Barbarian 3 (Strength 16) entered in turn 1, holding a Club
    and a Dagger."""
    kw.setdefault("items", (CLUB, DAGGER))
    return _barbarian(raging=True, index=index or selected_index(), **kw)


def _toppler() -> TurnCharacter:
    """A raging Barbarian 3 holding a Quarterstaff, its Weapon Mastery
    (Topple) chosen."""
    barbarian = _raging(items=(STAFF,))
    mastery = choice(
        real_index(),
        "wm",
        "classes.barbarian.weapon_mastery",
        "weapon_mastery",
        RecordChoice(record_key="equipment.weapons.quarterstaff"),
        RecordChoice(record_key="equipment.weapons.club"),
    )
    state = barbarian.stored.state
    # Replaces the legal builder's own Barbarian choice: one record per source.
    at = mastery.source.record_key
    kept = tuple(c for c in state.choices or () if c.source.record_key != at)
    return _with_state(barbarian, choices=(*kept, mastery))


def _turn_of(character: TurnCharacter, instance: int = 2) -> TurnCoordination:
    return TurnCoordination(
        active=ActiveTurn(subject=_me(character), instance=instance),
        next_instance=instance + 1,
    )


class _Dice:
    """Records, in order, each decision asked and each roll requested."""

    def __init__(
        self,
        attack: int,
        damage: tuple[int, ...] = (4,),
        choice: str | None = None,
        saves: tuple[int, ...] = (),
    ) -> None:
        self.d20s = [attack, *saves]
        self.damage, self.choice = damage, choice
        self.events: list[str] = []
        self.requests: list[Any] = []

    def roll_described(self, expression: str, request: Any) -> DiceResult:
        self.events.append(expression)
        self.requests.append(request)
        if "d20" in expression:
            face = self.d20s.pop(0)
            return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)
        count = int(expression.split("d")[0])
        rolls = (self.damage * count)[:count]
        return DiceResult(expression=expression, raw_rolls=rolls, chosen=sum(rolls))

    def roll(self, expression: str) -> DiceResult:  # pragma: no cover - unused
        raise AssertionError("described rolls only")

    def decide(self, request: Any) -> str | None:
        self.events.append(f"decide:{request.options[0].option_id}")
        self.requests.append(request)
        return self.choice


def _attack(
    attacker: TurnCharacter,
    dice: Any,
    coordination: TurnCoordination | None = None,
    weapon: Any = CLUB,
    wolf: Any = None,
    hidden: bool = False,
    **facts: Any,
) -> Any:
    wolf = wolf or _creature(hp=40)
    facts.setdefault("target_is_enemy", True)
    proposal = _proposal(wolf, weapon, **facts)
    if hidden:
        proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
    subjects = {attacks.subject_key(wolf): wolf}
    adapter = D20RulesSystemAdapter()
    adapter.require_supported(proposal, attacker, subjects)
    return adapter.resolve_roll(
        proposal,
        attacker,
        None,
        dice,
        gm_cheating=False,
        subjects=subjects,
        coordination=coordination,
    )


def _provenance(record: Any) -> dict[str, Any]:
    found: dict[str, Any] = json.loads(record.modifiers_json)
    return found


def _rage_effects(record: Any) -> list[Any]:
    return [e for e in record.sheet_effects if e.target == "rage"]


# ---------------------------------------------------------------------------
# The superseded C18 (historical witness) and untyped-benefit controls
# ---------------------------------------------------------------------------


def test_the_superseded_c18_types_neither_and_is_refused_at_the_release() -> None:
    """On the pinned C18 file no Rage benefit or Unarmored Defense is typed;
    the recorded C19 (its pinned file) adds exactly the candidate's payloads
    beside C18's own facts there, and the selected release carries them
    unchanged. A raging attack on a story still bound to C18 is refused at
    the release before any die."""
    before, recorded = c18_index(), c19_index()
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.benefits(before)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    assert set(_BENEFITS) == set(BENEFIT_COMPONENTS)
    added = {(RAGE, c): p for c, p in _BENEFITS.items()}
    added[(UNARMORED, "unarmored_defense")] = [_UNARMORED_DEFENSE]
    for (record, component), payloads in added.items():
        prior = before.component(record, component)
        found = recorded.component(record, component)
        assert prior is not None and found is not None
        assert found.applies_when is None
        assert sorted(map(repr, (f.fact for f in found.facts))) == sorted(
            map(
                repr,
                (*(f.fact for f in prior.facts), *map(fact_from_payload, payloads)),
            )
        )
        now = selected_index().component(record, component)
        assert now is not None
        assert sorted(map(repr, (f.fact for f in now.facts))) == sorted(
            map(repr, (f.fact for f in found.facts))
        )
    barbarian = _raging(before)
    dice = _Dice(15)
    with pytest.raises(AdjudicationRefusal) as caught:
        _attack(barbarian, dice, _turn_of(barbarian))
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert f"projection {C18_PROJECTION}" in caught.value.detail
    assert dice.events == []


def test_untyped_benefits_so_a_raging_attack_still_refuses() -> None:
    barbarian = _raging(untyped_benefits())
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.benefits(untyped_benefits())
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    assert rage.executed(barbarian) == frozenset()
    dice = _Dice(15)
    with pytest.raises(AdjudicationRefusal) as caught:
        _attack(barbarian, dice, _turn_of(barbarian))
    assert f"active effect {RAGE}" in caught.value.detail
    assert dice.events == []


def test_untyped_benefits_refuse_damage_rather_than_take_it_whole() -> None:
    """A fall calls ``take_damage`` with no preflight: on C18 it used to take
    full damage silently while raging; with the Resistance untyped it
    refuses."""
    barbarian = _raging(untyped_benefits())
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.take_damage(barbarian, 8, DamageType.BLUDGEONING, critical=False)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY
    with pytest.raises(AdjudicationRefusal):
        damage.preflight(barbarian, DamageType.SLASHING)


# ---------------------------------------------------------------------------
# Rage Damage (the selected release)
# ---------------------------------------------------------------------------


def test_a_strength_hit_adds_rage_damage_as_a_shown_modifier() -> None:
    barbarian = _raging()
    dice = _Dice(15, (4,), choice="keep_rage")
    record = _attack(barbarian, dice, _turn_of(barbarian))
    p = _provenance(record)
    assert p["hit"] is True
    # 1d4 Club 4 + Strength 3 + Rage Damage 2 (Barbarian 3).
    assert p["damage"]["rolled"] == 9
    damage_request = dice.requests[-1]
    assert ("Rage Damage", 2, f"{RAGE}/rage_damage") in damage_request.modifiers
    shown = sum(m[1] for m in damage_request.modifiers)
    assert 4 + shown == p["damage"]["rolled"]  # dice + shown modifiers = total
    assert p["rage"]["damage_bonus"] == 2
    assert f"feature:{RAGE}" in p["templates"]
    assert "source:classes.barbarian" in p["templates"]


@pytest.mark.parametrize(("level", "bonus"), [(1, 2), (8, 2), (9, 3), (14, 3)])
def test_rage_damage_is_the_column_at_the_barbarian_level(
    level: int, bonus: int
) -> None:
    barbarian = _barbarian(
        level=level, raging=True, index=selected_index(), items=(CLUB,)
    )
    wolf = _creature(hp=40)
    prepared = attacks.prepare(
        _proposal(wolf, CLUB, target_is_enemy=True),
        barbarian,
        {attacks.subject_key(wolf): wolf},
    )
    assert prepared.raging is not None
    assert prepared.raging.damage_bonus == bonus


def test_a_critical_hit_doubles_the_dice_not_rage_damage() -> None:
    barbarian = _raging()
    dice = _Dice(20, (4,), choice="keep_rage")
    p = _provenance(_attack(barbarian, dice, _turn_of(barbarian)))
    assert p["critical"] is True
    assert dice.events[-1] == "2d4"
    assert p["damage"]["rolled"] == 4 + 4 + 3 + 2


def test_a_dexterity_finesse_attack_gets_no_rage_damage() -> None:
    barbarian = _raging()
    dice = _Dice(15, (3,), choice="keep_rage")
    p = _provenance(
        _attack(barbarian, dice, _turn_of(barbarian), DAGGER, ability="dexterity")
    )
    assert p["rage"]["damage_bonus"] == 0
    assert all(m[0] != "Rage Damage" for m in dice.requests[-1].modifiers)


def test_a_strength_finesse_attack_gets_rage_damage() -> None:
    barbarian = _raging()
    dice = _Dice(15, (3,), choice="keep_rage")
    p = _provenance(
        _attack(barbarian, dice, _turn_of(barbarian), DAGGER, ability="strength")
    )
    assert p["rage"]["damage_bonus"] == 2


def test_a_rage_that_ended_unrecorded_refuses_the_attack() -> None:
    barbarian = _raging(elapsed=600)
    dice = _Dice(15)
    with pytest.raises(AdjudicationRefusal) as caught:
        _attack(barbarian, dice, _turn_of(barbarian))
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert dice.events == []


# ---------------------------------------------------------------------------
# Extension by an attack roll against an enemy
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("face", [1, 5, 15, 20], ids=["nat-1", "miss", "hit", "crit"])
def test_the_players_choice_extends_the_rage_hit_or_miss(face: int) -> None:
    barbarian = _raging()
    dice = _Dice(face, choice="extend_rage")
    record = _attack(barbarian, dice, _turn_of(barbarian, 2))
    assert dice.events[0] == "decide:extend_rage"  # asked before any die
    end, renewed = _rage_effects(record)
    assert end.operation == "end_effect" and renewed.operation == "apply_effect"
    after = rage.active(_applied(barbarian, record))
    assert after is not None and after.ends is not None and after.ends.turn
    assert after.ends.turn.created_in_turn == 2
    assert after.instance_id == "rage-1" and after.elapsed_seconds == 0
    assert record.turn_uses == ()  # no Bonus Action
    assert _provenance(record)["rage"]["intent"] == "extend_rage"
    assert _provenance(record)["rage"]["extended"] is True


def test_the_player_may_decline_and_no_decision_source_never_extends() -> None:
    barbarian = _raging()
    declined = _attack(barbarian, _Dice(15, choice="keep_rage"), _turn_of(barbarian))
    assert _rage_effects(declined) == []
    assert _provenance(declined)["rage"]["intent"] == "keep_rage"
    assert _provenance(declined)["rage"]["extended"] is False
    silent = _attack(barbarian, _Dice(15, choice=None), _turn_of(barbarian))
    assert _rage_effects(silent) == []
    assert _provenance(silent)["rage"]["intent"] is None
    assert _provenance(silent)["rage"]["extended"] is False


def _asked(dice: _Dice) -> list[Any]:
    return [r for r in dice.requests if hasattr(r, "options") and hasattr(r, "prompt")]


def test_the_question_does_not_reveal_whether_the_target_is_an_enemy() -> None:
    """The intent is asked the same way for any target in the window; the
    GameMaster's identification is checked privately afterwards. Choosing
    to extend against a non-enemy changes nothing."""
    barbarian = _raging()
    seen = []
    for enemy in (True, False):
        dice = _Dice(15, choice="extend_rage")
        record = _attack(barbarian, dice, _turn_of(barbarian), target_is_enemy=enemy)
        (question,) = _asked(dice)
        seen.append((question.prompt, [o.option_id for o in question.options]))
        assert "enemy" not in question.prompt.lower()
        assert bool(_rage_effects(record)) is enemy
        assert _provenance(record)["rage"]["extended"] is enemy
    assert seen[0] == seen[1]
    assert seen[0][1] == ["extend_rage", "keep_rage"]  # a Club: no Topple option


@pytest.mark.parametrize("coordination", ["entry_turn", "other_subject", "no_turn"])
def test_no_question_or_extension_off_turn_or_on_the_entry_turn(
    coordination: str,
) -> None:
    """A Reaction or another subject's turn never extends (``classes.md``:250
    "on your next turn"); Rage Damage still applies."""
    barbarian = _raging()
    turn = {
        "entry_turn": _turn_of(barbarian, 1),
        "other_subject": TurnCoordination(
            active=ActiveTurn(
                subject=_me(_barbarian(index=selected_index())), instance=2
            ),
            next_instance=3,
        ),
        "no_turn": None,
    }[coordination]
    dice = _Dice(15, choice="extend_rage")
    record = _attack(barbarian, dice, turn)
    assert not any(e.startswith("decide") for e in dice.events)
    assert _rage_effects(record) == []
    p = _provenance(record)
    assert p["rage"]["intent"] is None and p["rage"]["extended"] is False
    assert p["rage"]["damage_bonus"] == 2


def test_a_hidden_attack_without_an_election_never_asks_or_extends() -> None:
    barbarian = _raging()
    dice = _Dice(15, choice="extend_rage")
    record = _attack(barbarian, dice, _turn_of(barbarian), hidden=True)
    assert not any(e.startswith("decide") for e in dice.events)
    assert _rage_effects(record) == []


# ---------------------------------------------------------------------------
# The player's standing election, made on entering the Rage
# ---------------------------------------------------------------------------

_ATTACK_ROLL = EffectExtensionMeans.ATTACK_ROLL_AGAINST_ENEMY
_FORCED = EffectExtensionMeans.FORCE_ENEMY_SAVING_THROW


def _elected(barbarian: TurnCharacter, *means: EffectExtensionMeans) -> TurnCharacter:
    """*barbarian* whose standing Rage records the player's election."""
    picks = tuple(
        VocabularyChoice(vocabulary=rage.ELECTION, value=m.value) for m in means
    )
    effects = tuple(
        e.model_copy(update={"selections": picks}) if e.source.record_key == RAGE else e
        for e in barbarian.stored.state.active_effects or ()
    )
    return _with_state(barbarian, active_effects=effects)


@pytest.mark.parametrize(
    ("choice", "means"),
    [
        ("extend_rage", {_ATTACK_ROLL, _FORCED}),
        ("extend_rage_if_save", {_FORCED}),
        ("keep_rage", set()),
        (None, None),
    ],
)
def test_entering_asks_the_standing_election_once(
    choice: str | None, means: set[EffectExtensionMeans] | None
) -> None:
    entering = _barbarian(index=selected_index())
    dice = _Dice(10, choice=choice)
    record = _resolve(entering, _rage(), _coordination(entering, 1), dice)
    assert [e for e in dice.events if e.startswith("decide")] == ["decide:extend_rage"]
    (question,) = _asked(dice)
    assert "secret" in question.prompt and "enemy" not in question.prompt.lower()
    elected = rage.election(_applied(entering, record))
    assert elected == (None if means is None else frozenset(means))


def _elect() -> RollProposal:
    return _rage("elect")


@pytest.mark.parametrize(
    ("before", "choice", "after"),
    [
        ((_ATTACK_ROLL, _FORCED), "keep_rage", set()),
        ((), "extend_rage", {_ATTACK_ROLL, _FORCED}),
        ((_ATTACK_ROLL, _FORCED), "extend_rage_if_save", {_FORCED}),
    ],
    ids=["revoke", "grant", "narrow"],
)
def test_elect_changes_the_standing_election_on_the_same_rage(
    before: tuple[Any, ...], choice: str, after: set[Any]
) -> None:
    barbarian = _elected(_raging(), *before)
    standing = rage.active(barbarian)
    assert standing is not None
    dice = _Dice(10, choice=choice)
    # Any turn, the entry turn included, or none: it is no action.
    for turn in (_turn_of(barbarian, 1), None):
        record = _resolve(barbarian, _elect(), turn, dice)
        changed = _applied(barbarian, record)
        assert rage.election(changed) == frozenset(after)
        kept = rage.active(changed)
        assert kept is not None
        assert kept.model_dump(exclude={"selections"}) == standing.model_dump(
            exclude={"selections"}
        )
        p = _provenance(record)
        assert p["extension_election_before"] == sorted(m.value for m in before)
        assert p["extension_election"] == sorted(m.value for m in after)
    assert economy.costs(_elect(), barbarian, {}, _turn_of(barbarian, 1)) == []


def test_a_revoked_election_stops_a_later_hidden_attack_extending() -> None:
    barbarian = _elected(_raging(), _ATTACK_ROLL, _FORCED)
    revoked = _applied(
        barbarian, _resolve(barbarian, _elect(), None, _Dice(10, choice="keep_rage"))
    )
    dice = _Dice(15)
    record = _attack(revoked, dice, _turn_of(revoked), hidden=True)
    assert not any(e.startswith("decide") for e in dice.events)
    assert _rage_effects(record) == []
    assert _provenance(record)["rage"]["intent"] == "keep_rage"
    # And granted again, the next hidden attack extends.
    granted = _applied(
        revoked, _resolve(revoked, _elect(), None, _Dice(10, choice="extend_rage"))
    )
    assert _rage_effects(_attack(granted, _Dice(15), _turn_of(granted), hidden=True))


@pytest.mark.parametrize(
    "index", [selected_index, untyped_benefits], ids=["selected", "untyped"]
)
def test_a_hidden_entry_is_refused_before_anything_is_asked_or_spent(
    index: Any,
) -> None:
    """Its election question would reveal a hidden proposal."""
    entering = _barbarian(index=index())
    hidden = _rage().model_copy(update={"visibility": RollVisibility.HIDDEN})
    dice = _Dice(10, choice="extend_rage")
    with pytest.raises(AdjudicationRefusal) as caught:
        _resolve(entering, hidden, _coordination(entering, 1), dice)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert dice.events == []
    with pytest.raises(AdjudicationRefusal):  # the preflight's check
        D20RulesSystemAdapter().require_supported(hidden, entering, {})
    # A sequence pauses for nothing either.
    with pytest.raises(AdjudicationRefusal):
        _resolve(entering, hidden, _coordination(entering, 1), _sequence_dice(entering))


def test_elect_refuses_hidden_not_raging_or_untyped() -> None:
    from tests.pipeline.rpg.test_rage import _refused

    raging = _raging()
    hidden = _elect().model_copy(update={"visibility": RollVisibility.HIDDEN})
    _refused(RefusalKind.INVALID_SELECTION, raging, hidden)
    _refused(
        RefusalKind.INVALID_SELECTION, _barbarian(index=selected_index()), _elect()
    )
    _refused(RefusalKind.MISSING_AUTHORITY, _raging(untyped_benefits()), _elect())


def test_elect_without_a_decision_source_records_nothing() -> None:
    """Nothing is chosen for the player, and nothing refuses after the Turn's
    earlier operations (a refusal there is a preflight gap)."""
    barbarian = _elected(_raging(), _ATTACK_ROLL)
    record = _resolve(barbarian, _elect(), None, _Dice(10, choice=None))
    assert record.sheet_effects == ()
    assert _provenance(record)["result"] == "not_asked"
    assert D20RulesSystemAdapter().preview_effects(_elect(), barbarian, {}, None) == ()


def test_entering_with_untyped_benefits_asks_nothing() -> None:
    entering = _barbarian(index=untyped_benefits())
    dice = _Dice(10, choice="extend_rage")
    record = _resolve(entering, _rage(), _coordination(entering, 1), dice)
    assert dice.events == []
    assert rage.election(_applied(entering, record)) is None


@pytest.mark.parametrize("hidden", [False, True], ids=["shown", "hidden"])
@pytest.mark.parametrize(
    ("means", "enemy", "extended"),
    [
        ((_ATTACK_ROLL, _FORCED), True, True),
        ((_ATTACK_ROLL, _FORCED), False, False),  # the non-enemy path
        ((), True, False),  # declined at entry
    ],
    ids=["elected", "non-enemy", "declined"],
)
def test_the_election_applies_alike_to_shown_and_hidden_attacks(
    hidden: bool,
    means: tuple[EffectExtensionMeans, ...],
    enemy: bool,
    extended: bool,
) -> None:
    barbarian = _elected(_raging(), *means)
    dice = _Dice(5, choice="keep_rage")  # a miss: the roll alone extends
    record = _attack(
        barbarian, dice, _turn_of(barbarian), hidden=hidden, target_is_enemy=enemy
    )
    assert not any(e.startswith("decide") for e in dice.events)  # never asked
    assert bool(_rage_effects(record)) is extended
    assert _provenance(record)["rage"]["standing_election"] is True


@pytest.mark.parametrize(
    ("face", "extended"), [(15, True), (5, False)], ids=["hit", "missed-topple"]
)
def test_a_hidden_topple_extends_by_its_save_only_when_forced(
    face: int, extended: bool
) -> None:
    barbarian = _elected(_toppler(), _FORCED)
    dice = _Dice(face, (3,), saves=(2,))
    record = _attack(
        barbarian, dice, _turn_of(barbarian), STAFF, hidden=True, mastery=True
    )
    assert not any(e.startswith("decide") for e in dice.events)
    assert _provenance(record)["rage"]["intent"] == "extend_rage_if_save"
    assert bool(_rage_effects(record)) is extended


def test_an_election_carries_over_an_extension() -> None:
    barbarian = _elected(_raging(), _ATTACK_ROLL, _FORCED)
    first = _attack(barbarian, _Dice(15), _turn_of(barbarian), hidden=True)
    assert rage.election(_applied(barbarian, first)) == {_ATTACK_ROLL, _FORCED}


@pytest.mark.parametrize("means", [(), (_ATTACK_ROLL, _FORCED)], ids=["no", "yes"])
@pytest.mark.parametrize("hidden", [False, True], ids=["shown", "hidden"])
def test_the_enemy_fact_is_named_whatever_the_election(
    means: tuple[Any, ...], hidden: bool
) -> None:
    """A ``rage: elect`` earlier in the same Turn can change the election
    after this preflight, so the fact is required whatever it now says."""
    wolf = _creature(hp=40)
    proposal = _proposal(wolf, CLUB)
    if hidden:
        proposal = proposal.model_copy(update={"visibility": RollVisibility.HIDDEN})
    subjects = {attacks.subject_key(wolf): wolf}
    barbarian = _elected(_raging(), *means)
    with pytest.raises(AdjudicationRefusal) as caught:
        economy.costs(proposal, barbarian, subjects, _turn_of(barbarian, 2))
    assert "target_is_enemy" in caught.value.detail


def _costs(barbarian: TurnCharacter, turn: TurnCoordination, enemy: bool | None) -> Any:
    wolf = _creature(hp=40)
    return economy.costs(
        _proposal(wolf, CLUB, target_is_enemy=enemy),
        barbarian,
        {attacks.subject_key(wolf): wolf},
        turn,
    )


def test_the_enemy_fact_is_required_in_preflight_only_inside_the_window() -> None:
    barbarian = _raging()
    with pytest.raises(AdjudicationRefusal) as caught:
        _costs(barbarian, _turn_of(barbarian, 2), None)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "target_is_enemy" in caught.value.detail
    assert _costs(barbarian, _turn_of(barbarian, 2), False)
    # The entry turn is not in the window: nothing is asked of the GameMaster.
    assert _costs(barbarian, _turn_of(barbarian, 1), None)
    # Not raging, or raging with untyped benefits (refused on the Rage itself
    # later).
    assert _costs(
        _barbarian(index=selected_index(), items=(CLUB,)), _turn_of(barbarian), None
    )
    assert _costs(_raging(untyped_benefits()), _turn_of(barbarian, 2), None)


def test_a_second_attack_in_the_turn_is_not_offered_again() -> None:
    barbarian = _raging()
    first = _attack(barbarian, _Dice(15, choice="extend_rage"), _turn_of(barbarian))
    after = _applied(barbarian, first)
    dice = _Dice(15, choice="extend_rage")
    second = _attack(after, dice, _turn_of(barbarian))
    assert not any(e.startswith("decide") for e in dice.events)
    assert _rage_effects(second) == []


# ---------------------------------------------------------------------------
# Extension by a saving throw the attack forces (Topple)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("face", "save", "extended"),
    [(15, 2, True), (15, 20, True), (5, 2, False)],
    ids=["hit-failed-save", "hit-made-save", "miss-no-save"],
)
def test_a_topple_save_extends_only_when_it_is_actually_forced(
    face: int, save: int, extended: bool
) -> None:
    """The intent "only if it forces a saving throw" extends when Topple's
    save is rolled (on a hit, whatever its result), never on a miss."""
    barbarian = _toppler()
    dice = _Dice(face, (3,), choice="extend_rage_if_save", saves=(save,))
    record = _attack(barbarian, dice, _turn_of(barbarian), STAFF, mastery=True)
    (question,) = _asked(dice)
    assert [o.option_id for o in question.options] == [
        "extend_rage",
        "extend_rage_if_save",
        "keep_rage",
    ]
    assert dice.events[0].startswith("decide")  # before any die
    p = _provenance(record)
    assert ("save" in p["mastery"]) is (face == 15)
    assert p["rage"]["extended"] is extended
    assert bool(_rage_effects(record)) is extended


def test_a_forced_save_on_a_non_enemy_does_not_extend() -> None:
    barbarian = _toppler()
    dice = _Dice(15, (3,), choice="extend_rage_if_save", saves=(2,))
    record = _attack(
        barbarian, dice, _turn_of(barbarian), STAFF, mastery=True, target_is_enemy=False
    )
    assert "save" in _provenance(record)["mastery"]
    assert _rage_effects(record) == []


# ---------------------------------------------------------------------------
# Higher-level Rage features: refused where the binding or route lacks them
# ---------------------------------------------------------------------------


def test_the_superseded_c19_types_neither_higher_level_feature() -> None:
    """On the pinned C19 file Relentless Rage's save is not typed: its
    reader refuses by name. A story still bound to C19 is refused at the
    release before any die, entering a Persistent Rage or attacking while
    raging (their execution on the selected release:
    ``test_relentless_persistent_rage``)."""
    from tests.pipeline.rpg.test_rage import _refused

    before = c19_index()
    with pytest.raises(AdjudicationRefusal) as caught:
        rage.relentless_save(_raging(before, level=11))
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "not typed under this binding" in caught.value.detail
    entering = _barbarian(level=15, index=before, items=(CLUB,))
    refused = _refused(RefusalKind.INCOMPATIBLE_CERTIFICATION, entering, _rage())
    assert f"projection {C19_PROJECTION}" in refused.detail
    raging = _raging(before, level=15)
    dice = _Dice(15, choice="keep_rage")
    with pytest.raises(AdjudicationRefusal) as caught:
        _attack(raging, dice, _turn_of(raging))
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert f"projection {C19_PROJECTION}" in caught.value.detail
    assert dice.events == []


def test_relentless_rage_refuses_a_drop_to_0_on_a_route_not_offering_it() -> None:
    barbarian = _raging(level=11)
    hp = barbarian.stored.state.hit_points
    assert hp is not None
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.take_damage(barbarian, hp.current + 1, DamageType.FIRE, critical=False)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert rage.RELENTLESS_RAGE in caught.value.detail
    # Damage that leaves the holder standing is taken as usual.
    kept = damage.take_damage(barbarian, 2, DamageType.SLASHING, critical=False)
    assert kept.taken == 1


# ---------------------------------------------------------------------------
# Damage Resistance and the end on falling Unconscious
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "taken"),
    [
        (DamageType.BLUDGEONING, 4),
        (DamageType.PIERCING, 4),
        (DamageType.SLASHING, 4),
        (DamageType.FIRE, 9),
    ],
)
def test_physical_damage_is_halved_once(kind: DamageType, taken: int) -> None:
    barbarian = _raging()
    damage.preflight(barbarian, kind)
    result = damage.take_damage(barbarian, 9, kind, critical=False)
    assert result.taken == taken
    assert result.responses == (("resistance",) if taken == 4 else ())


def test_damage_dropping_a_raging_character_to_0_ends_the_rage_with_it() -> None:
    barbarian = _raging()
    hp = barbarian.stored.state.hit_points
    assert hp is not None
    result = damage.take_damage(
        barbarian, hp.current + 1, DamageType.FIRE, critical=False
    )
    assert result.outcome == "unconscious_and_dying"
    ends = [e for e in result.effects if e.target == "rage"]
    assert [e.operation for e in ends] == ["end_effect"]
    assert rage.active(with_effects(barbarian, list(result.effects))) is None


def test_damage_that_leaves_the_character_conscious_keeps_the_rage() -> None:
    barbarian = _raging()
    result = damage.take_damage(barbarian, 2, DamageType.SLASHING, critical=False)
    assert all(e.target != "rage" for e in result.effects)
    assert rage.active(with_effects(barbarian, list(result.effects))) is not None


SCALE = dataclasses.replace(item("equipment.armor.scale_mail"), equipped=True)
SHIELD = dataclasses.replace(item("equipment.armor.shield"), equipped=True)


UD_CHOSEN = BaseArmorClass(
    source=GrantSource(record_key=UNARMORED, component_key="unarmored_defense")
)


def _scored(
    character: TurnCharacter,
    dexterity: int,
    constitution: int,
    base: BaseArmorClass | None = UD_CHOSEN,
) -> Any:
    """*character* with those scores and *base* as its recorded Only One Base
    AC choice (``None``: none recorded)."""
    scores = character.stored.state.ability_scores
    assert scores is not None
    return _with_state(
        character,
        ability_scores=scores.model_copy(
            update={"dexterity": dexterity, "constitution": constitution}
        ),
        base_armor_class=base,
    )


def _mod(character: TurnCharacter, ability: str) -> int:
    from afterworlds.ingestion.mechanical.representation import AbilityScore
    from afterworlds.pipeline.rpg.grants import ability_score

    assert character.index is not None
    state = character.stored.state
    return (ability_score(character.index, state, AbilityScore(ability))[0] - 10) // 2


def test_untyped_unarmored_defense_still_refuses_every_barbarian() -> None:
    """With the component as C18 recorded it nothing types it: armored or
    not, refused."""
    for items in ((), (SCALE,)):
        with pytest.raises(AdjudicationRefusal) as caught:
            defense.armor_class(_barbarian(index=untyped_unarmored(), items=items))
        assert UNARMORED in caught.value.detail


def test_a_recorded_unarmored_defense_is_ten_plus_dexterity_and_constitution() -> None:
    barbarian = _scored(_raging(items=(CLUB,)), 14, 16, base=UD_CHOSEN)
    dex, con = _mod(barbarian, "dexterity"), _mod(barbarian, "constitution")
    ac = defense.armor_class(barbarian)
    assert (ac.source, ac.value) == (UNARMORED, 10 + dex + con)
    assert ac.breakdown == {
        "unarmored_defense_base": 10,
        "dexterity_modifier": dex,
        "constitution_modifier": con,
    }
    assert set(ac.authorities) == {f"source:{UNARMORED}"}


def test_a_recorded_default_base_is_respected_though_lower() -> None:
    """Only One Base AC is the bearer's choice, never optimized for them."""
    barbarian = _scored(_raging(items=(CLUB,)), 14, 16, base=BaseArmorClass())
    ac = defense.armor_class(barbarian)
    assert ac.source == "play.d20_tests/base_ac"
    assert ac.value == 10 + _mod(barbarian, "dexterity")
    assert f"source:{UNARMORED}" in ac.authorities


@pytest.mark.parametrize("hidden", [False, True], ids=["shown", "hidden"])
def test_with_no_recorded_choice_differing_bases_refuse_before_any_die(
    hidden: bool,
) -> None:
    barbarian = _scored(_raging(items=(CLUB,)), 14, 16, base=None)
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(barbarian)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert "base_armor_class" in caught.value.detail
    wolf = _creature(hp=40)
    bite = _bite(wolf, barbarian)
    if hidden:
        bite = bite.model_copy(update={"visibility": RollVisibility.HIDDEN})
    dice = _Dice(10)
    with pytest.raises(AdjudicationRefusal):
        D20RulesSystemAdapter().resolve_roll(
            bite, barbarian, None, dice, False, {attacks.subject_key(wolf): wolf}
        )
    assert dice.events == []


def test_with_no_recorded_choice_equal_bases_need_none() -> None:
    """Constitution modifier 0: both calculations give the same AC."""
    barbarian = _scored(_raging(items=(CLUB,)), 14, 10, base=None)
    assert _mod(barbarian, "constitution") == 0
    assert defense.armor_class(barbarian).value == 10 + _mod(barbarian, "dexterity")


@pytest.mark.parametrize(
    ("base", "hit"),
    [(BaseArmorClass(), True), (UD_CHOSEN, False)],
    ids=["default", "ud"],
)
def test_the_recorded_choice_decides_a_real_hit(base: Any, hit: bool) -> None:
    """Dexterity +2, Constitution +3: AC 12 by the default, 15 by Unarmored
    Defense. A Wolf's Bite totalling 14 hits the one and misses the other."""
    barbarian = _scored(_raging(items=(CLUB,)), 14, 16, base=base)
    assert (_mod(barbarian, "dexterity"), _mod(barbarian, "constitution")) == (2, 3)
    wolf = _creature(hp=40)
    record = D20RulesSystemAdapter().resolve_roll(
        _bite(wolf, barbarian),
        barbarian,
        None,
        _Dice(10, (4,)),  # 10 + the Bite's +4 = 14
        False,
        {attacks.subject_key(wolf): wolf},
    )
    p = json.loads(record.modifiers_json)
    assert record.total == 14
    assert p["target_ac"] == (15 if base is UD_CHOSEN else 12)
    assert p["hit"] is hit


def test_a_shield_keeps_unarmored_defense() -> None:
    barbarian = _scored(_raging(items=(SHIELD,)), 14, 16, base=UD_CHOSEN)
    ac = defense.armor_class(barbarian)
    dex, con = _mod(barbarian, "dexterity"), _mod(barbarian, "constitution")
    assert (ac.source, ac.value) == (UNARMORED, 10 + dex + con + 2)
    assert ac.breakdown["shield"] == 2
    assert f"source:{UNARMORED}" in ac.authorities
    assert "source:classes.barbarian" in ac.authorities  # the Shield training


@pytest.mark.parametrize(
    "base", [UD_CHOSEN, BaseArmorClass(), None], ids=["ud", "default", "none"]
)
def test_armor_worn_makes_unarmored_defense_inert_whatever_the_choice(
    base: Any,
) -> None:
    barbarian = _scored(_raging(items=(SCALE,)), 14, 16, base=base)
    ac = defense.armor_class(barbarian)
    # Scale Mail: 14 + Dexterity (max 2).
    assert ac.source == "equipment.armor.scale_mail"
    assert ac.value == 14 + min(_mod(barbarian, "dexterity"), 2)
    assert "constitution_modifier" not in ac.breakdown
    assert f"source:{UNARMORED}" in ac.authorities


def test_a_recorded_unarmored_defense_choice_on_untyped_authority_refuses() -> None:
    barbarian = _scored(
        _barbarian(index=untyped_unarmored(), items=(CLUB,)), 14, 16, base=UD_CHOSEN
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        defense.armor_class(barbarian)
    assert UNARMORED in caught.value.detail


def test_a_shield_that_ends_unarmored_defense_makes_it_inert() -> None:
    """In-memory variant (no recorded release types a Shield ending the
    Barbarian's): executed as the Monk's is. Without a Shield the recorded
    choice stands; behind one, the ordinary base."""
    from tests.pipeline.rpg.test_weapon_attacks import SHIELD

    no_shield = dataclasses.replace(
        selected_index(),
        records={
            **selected_index().records,
            UNARMORED: _replaced(
                selected_index().records[UNARMORED],
                "unarmored_defense",
                [fact_from_payload({**_UNARMORED_DEFENSE, "shield_allowed": False})],
            ),
        },
    )
    assert defense.armor_class(_scored(_barbarian(index=no_shield), 14, 16)).source == (
        UNARMORED
    )
    shielded = _scored(_barbarian(index=no_shield, items=(SHIELD,)), 14, 16)
    assert defense.armor_class(shielded).source == "play.d20_tests/base_ac"


def test_monk_unarmored_defense_is_executed() -> None:
    """Recorded C22 types the Monk's own base (10 + Dexterity + Wisdom)."""
    from tests.rpg_characters import srd_character
    from tests.services.dnd5e_state.builders import legal_character

    state = legal_character(real_index(), "classes.monk", 1).model_copy(
        update={
            "base_armor_class": BaseArmorClass(
                source=GrantSource(
                    record_key="classes.monk.unarmored_defense",
                    component_key="unarmored_defense",
                )
            )
        }
    )
    monk = srd_character(state, index=selected_index())
    ac = defense.armor_class(monk)
    assert (ac.value, ac.source) == (
        10 + _mod(monk, "dexterity") + _mod(monk, "wisdom"),
        "classes.monk.unarmored_defense",
    )


def test_monk_unarmored_defense_is_inert_behind_a_shield() -> None:
    """#231 M1: "While you aren't wearing armor or wielding a Shield"
    (classes.md:5072), so a Monk wielding a Shield gets the default 10 +
    Dexterity, not a refusal (untrained, the Shield adds nothing)."""
    from tests.pipeline.rpg.test_weapon_attacks import SHIELD
    from tests.rpg_characters import srd_character
    from tests.services.dnd5e_state.builders import legal_character

    state = legal_character(real_index(), "classes.monk", 1)
    monk = srd_character(state, items=(SHIELD,), index=selected_index())
    assert defense.armor_class(monk).value == 10 + _mod(monk, "dexterity")
    # In Leather Armor: the armor is evaluated (11 + Dexterity).
    leather = dataclasses.replace(item("equipment.armor.leather_armor"), equipped=True)
    armored = srd_character(state, items=(leather,), index=selected_index())
    ac = defense.armor_class(armored)
    assert (ac.value, ac.source) == (
        11 + _mod(armored, "dexterity"),
        "equipment.armor.leather_armor",
    )


def test_concentrating_still_refuses_entry() -> None:
    """No cast path or intentional end of Concentration exists, so the entry
    bar on a character recording its own Concentration stands."""
    from afterworlds.models.dnd5e_state import ActiveEffect, GrantSource

    barbarian = _barbarian(index=selected_index())
    held = ActiveEffect(
        instance_id=str(uuid4()),
        source=GrantSource(record_key="spells.bless", component_key="effect"),
        concentration=True,
        caster=_me(barbarian),
    )
    state = barbarian.stored.state.model_copy(update={"active_effects": (held,)})
    concentrating = dataclasses.replace(
        barbarian, stored=dataclasses.replace(barbarian.stored, state=state)
    )
    from tests.pipeline.rpg.test_rage import _rage

    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            _rage(),
            concentrating,
            None,
            _Dice(10),
            gm_cheating=False,
            coordination=_turn_of(concentrating),
        )
    assert "Concentration" in caught.value.detail
    assert rage.benefits(selected_index()).cannot  # read, nothing to bind


# ---------------------------------------------------------------------------
# Real incoming routes: creature attacks, creature save effects, falls
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("items", [(CLUB,), (SCALE,)], ids=["unarmored", "armored"])
def test_a_wolf_bite_on_a_raging_barbarian_is_resisted(items: Any) -> None:
    """The real incoming attack: Unarmored Defense or the worn armor sets the
    AC, the Bite's piercing damage is halved by Rage (rounded down), and its
    Prone rider leaves the Rage standing."""
    barbarian = _scored(_raging(items=items), dexterity=14, constitution=16)
    wolf = _creature(hp=40)
    record = D20RulesSystemAdapter().resolve_roll(
        _bite(wolf, barbarian),
        barbarian,
        None,
        _Dice(19, (4,)),
        False,
        {attacks.subject_key(wolf): wolf},
    )
    p = json.loads(record.modifiers_json)
    assert p["hit"] is True and p["critical"] is False
    expected_ac = defense.armor_class(barbarian)
    assert p["target_ac"] == expected_ac.value
    assert p["ac_breakdown"] == expected_ac.breakdown
    [hit] = p["damage"]
    assert hit["rolled"] == 4 + 2  # 1d6 (4) + 2, the printed Bite
    assert (hit["taken"], hit["responses"]) == (3, ["resistance"])
    assert f"target_source:{UNARMORED}" in p["templates"]
    assert p["rider"]["condition"] == "prone"
    after = with_effects(barbarian, list(record.sheet_effects))
    assert rage.active(after) is not None
    hp = barbarian.stored.state.hit_points
    assert hp is not None
    assert after.stored.state.hit_points.current == hp.current - 3  # type: ignore[union-attr]


def test_a_hit_that_paralyzes_a_raging_barbarian_refuses_before_dice() -> None:
    """A Lich's Paralyzing Touch applies Paralyzed on a hit, with no save:
    Paralyzed brings Incapacitated, which ends Rage, and applying a condition
    records no end. Refused before any die; not raging, the guard is silent."""
    lich = _creature("monsters.lich.lich", hp=315)
    subjects = {attacks.subject_key(lich): lich}
    barbarian = _raging(items=(CLUB,))
    touch = _bite(lich, barbarian, entry="Paralyzing Touch")
    dice = _Dice(19)
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            touch, barbarian, None, dice, False, subjects
        )
    assert "ends the target's Rage" in caught.value.detail
    assert dice.events == []
    calm = _barbarian(index=selected_index(), items=(CLUB,))
    D20RulesSystemAdapter().require_supported(
        _bite(lich, calm, entry="Paralyzing Touch"), calm, subjects
    )


def test_a_breath_on_a_raging_barbarian_reads_rage_and_takes_acid_whole() -> None:
    """A creature save effect is a real incoming route: Rage resists no acid,
    so the failed save takes the whole roll."""
    from tests.pipeline.rpg.test_creature_effects import _wyrmling

    barbarian, dragon = _raging(level=1), _wyrmling()
    record = D20RulesSystemAdapter().resolve_roll(
        _breath(dragon, barbarian),
        barbarian,
        None,
        _creature_dice([2]),
        False,
        {("creature", str(dragon.subject_id)): dragon},
    )
    [target] = json.loads(record.modifiers_json)["targets"]
    assert target["damage"]["taken"] == 20
    assert rage.active(with_effects(barbarian, list(record.sheet_effects)))


def _trampled(barbarian: TurnCharacter, dice: Any = None) -> Any:
    """A Centaur's Trampling Charge on *barbarian*, which fails the Strength
    save (both d20s 2): 7 bludgeoning damage and Prone. The default *dice*
    roll but have no decision source: nobody is asked anything."""
    from afterworlds.models.dnd5e_state import GrantSource, UsageCounter

    centaur_key = "monsters.centaur.centaur_trooper"
    centaur = _creature(centaur_key, hp=45)
    spent = UsageCounter(
        counter_id=f"{centaur_key}/Trampling Charge",
        source=GrantSource(record_key=centaur_key),
        maximum=1,
        expended=1,
    )
    state = centaur.stored.state.model_copy(update={"usage_counters": (spent,)})
    centaur = dataclasses.replace(
        centaur, stored=dataclasses.replace(centaur.stored, state=state)
    )
    proposal = RollProposal(
        check_label="Trampling Charge",
        subsystem_tag="trample",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(centaur),
            entry="Trampling Charge",
            targets=(_ref(barbarian),),
            follows_move=True,
        ),
    )
    return D20RulesSystemAdapter().resolve_roll(
        proposal,
        barbarian,
        None,
        dice or _creature_dice([2, 2], d6=3),
        False,
        {("creature", str(centaur.subject_id)): centaur},
    )


def test_a_trample_on_a_raging_barbarian() -> None:
    """A creature save effect dealing bludgeoning damage and Prone."""
    barbarian = _raging(level=1)
    record = _trampled(barbarian)
    [target] = json.loads(record.modifiers_json)["targets"]
    assert target["damage"]["taken"] == 3  # 7 bludgeoning, halved
    after = with_effects(barbarian, list(record.sheet_effects))
    assert rage.active(after) is not None  # Prone does not end it
    assert ConditionKind.PRONE in {
        c.condition for c in after.stored.state.conditions or ()
    }


@pytest.mark.parametrize(
    ("imposes", "kept"),
    [
        ((ConditionKind.PRONE,), True),
        ((ConditionKind.GRAPPLED, ConditionKind.FRIGHTENED), True),
        ((ConditionKind.INCAPACITATED,), False),
        ((ConditionKind.STUNNED,), False),  # brings Incapacitated
        ((ConditionKind.UNCONSCIOUS,), False),
        ((ConditionKind.PRONE, ConditionKind.PARALYZED), False),
    ],
)
def test_a_save_imposing_a_condition_that_ends_the_rage_keeps_it_refused(
    imposes: tuple[ConditionKind, ...], kept: bool
) -> None:
    assert rage.kept_through(_raging(), frozenset(imposes)) is kept


def test_a_raging_fall_is_halved_through_the_turn() -> None:
    barbarian = _raging()
    merged = _with_fall(
        AdjudicationPassResult(proposals=(), writer_views=()),
        _moved(),
        ("character", str(barbarian.sheet_id)),
        barbarian,
        gm_cheating=False,
        player_rolls=False,
        backend=SystemRandomDiceService(7),
        auras=lambda _mover: None,  # no aura holder in the story
    )
    assert isinstance(merged, AdjudicationPassResult)
    [record] = merged.proposals
    assert json.loads(record.modifiers_json)["damage"]["taken"] == 2  # 4, halved


def test_a_fall_beside_a_rage_change_in_the_same_turn_is_refused() -> None:
    barbarian = _barbarian(index=selected_index())
    entered = _resolve(barbarian, _rage(), _coordination(barbarian, 1))
    assert any(e.target == "rage" for e in entered.sheet_effects)
    refused = _with_fall(
        AdjudicationPassResult(proposals=(entered,), writer_views=()),
        _moved(),
        ("character", str(barbarian.sheet_id)),
        barbarian,
        gm_cheating=False,
        player_rolls=False,
        backend=SystemRandomDiceService(7),
        auras=lambda _mover: None,  # no aura holder in the story
    )
    assert isinstance(refused, str) and "enter or end the mover's Rage" in refused


def test_a_fall_beside_a_rage_extension_is_ordered_either_way() -> None:
    """An extension (end and re-apply of the same Rage) leaves it standing
    before and after, so the fall is added, its damage halved."""
    barbarian = _raging()
    extended = _attack(barbarian, _Dice(15, choice="extend_rage"), _turn_of(barbarian))
    assert _rage_effects(extended)
    merged = _with_fall(
        AdjudicationPassResult(proposals=(extended,), writer_views=()),
        _moved(),
        ("character", str(barbarian.sheet_id)),
        barbarian,
        gm_cheating=False,
        player_rolls=False,
        backend=SystemRandomDiceService(7),
        auras=lambda _mover: None,  # no aura holder in the story
    )
    assert isinstance(merged, AdjudicationPassResult)
    assert json.loads(merged.proposals[-1].modifiers_json)["damage"]["taken"] == 2


# ---------------------------------------------------------------------------
# The real decision source: an action-resolution sequence's dice
# ---------------------------------------------------------------------------


class _Backend:
    """The backend dice: the attack's d20, then each damage die."""

    def __init__(self, attack: int = 15, damage: int = 4) -> None:
        self.attack, self.damage = attack, damage

    def roll(self, expression: str) -> DiceResult:
        face = self.attack if "d20" in expression else self.damage
        return DiceResult(expression=expression, raw_rolls=(face,), chosen=face)


_SEQUENCE = UUID("00000000-0000-0000-0000-00000000a7a9")


def _in_sequence(
    barbarian: TurnCharacter, dice: SequenceDice, enemy: bool | None = True
) -> Any:
    with dice.operation(0, hidden=False):
        return _attack(barbarian, dice, _turn_of(barbarian), target_is_enemy=enemy)


def _sequence_dice(barbarian: TurnCharacter, **kw: Any) -> SequenceDice:
    return SequenceDice(
        backend=_Backend(),
        sequence_id=_SEQUENCE,
        actor=("character", str(barbarian.subject_id)),
        player_rolls=False,
        holders={},  # no reroll holder (CRD Issue 15d)
        **kw,
    )


def _paused(barbarian: TurnCharacter, enemy: bool | None = True) -> Any:
    dice = _sequence_dice(barbarian)
    with pytest.raises(PlayerInputRequired) as paused:
        _in_sequence(barbarian, dice, enemy)
    assert paused.value.decision is not None
    assert dice.new_steps == []  # the question comes before any die
    return paused.value.decision


@pytest.mark.parametrize(
    ("option", "extended"), [("extend_rage", True), ("keep_rage", False)]
)
def test_a_sequence_pauses_for_the_question_and_resumes_with_the_answer(
    option: str, extended: bool
) -> None:
    barbarian = _raging()
    snapshot, op, index = _paused(barbarian)
    assert [o.option_id for o in snapshot.options] == ["extend_rage", "keep_rage"]
    accept = AcceptedDecision(snapshot, option, op, index)
    dice = _sequence_dice(barbarian, accept=accept)
    record = _in_sequence(barbarian, dice)
    assert dice.accept is None  # consumed, asked once
    assert bool(_rage_effects(record)) is extended
    # Replayed from the stored decision: the same answer, no new question.
    replay = _sequence_dice(barbarian, decisions={op: [accept]})
    again = _in_sequence(barbarian, replay)
    assert _provenance(again)["rage"] == _provenance(record)["rage"]


def _elect_in_sequence(barbarian: TurnCharacter, dice: SequenceDice) -> Any:
    with dice.operation(0, hidden=False):
        return _resolve(barbarian, _elect(), None, dice)


def test_elect_pauses_resumes_and_replays_on_the_sequence_rail() -> None:
    """``rage: elect`` asks through the sequence's decision source before any
    die; the answer resumes it; a replay from the stored decision reproduces
    it with no new question; the next hidden attack applies it."""
    barbarian = _elected(_raging(), _ATTACK_ROLL, _FORCED)
    asking = _sequence_dice(barbarian)
    with pytest.raises(PlayerInputRequired) as paused:
        _elect_in_sequence(barbarian, asking)
    assert asking.new_steps == []
    decision = paused.value.decision
    assert decision is not None
    snapshot, op, index = decision
    assert [o.option_id for o in snapshot.options] == [
        "extend_rage",
        "extend_rage_if_save",
        "keep_rage",
    ]
    accept = AcceptedDecision(snapshot, "keep_rage", op, index)
    answered = _sequence_dice(barbarian, accept=accept)
    record = _elect_in_sequence(barbarian, answered)
    assert answered.accept is None  # consumed, asked once
    replayed = _elect_in_sequence(
        barbarian, _sequence_dice(barbarian, decisions={op: [accept]})
    )
    assert _provenance(replayed) == _provenance(record)
    assert replayed.sheet_effects == record.sheet_effects
    revoked = _applied(barbarian, record)
    assert rage.election(revoked) == frozenset()
    later = _attack(revoked, _Dice(15), _turn_of(revoked), hidden=True)
    assert _rage_effects(later) == []


def test_a_stale_elect_answer_after_the_rage_ended_refuses() -> None:
    barbarian = _elected(_raging(), _ATTACK_ROLL)
    with pytest.raises(PlayerInputRequired) as paused:
        _elect_in_sequence(barbarian, _sequence_dice(barbarian))
    assert paused.value.decision is not None
    snapshot, op, index = paused.value.decision
    calm = _barbarian(index=selected_index())
    with pytest.raises(AdjudicationRefusal):
        _elect_in_sequence(
            calm,
            _sequence_dice(
                calm, accept=AcceptedDecision(snapshot, "keep_rage", op, index)
            ),
        )


def test_the_stored_question_is_the_same_whatever_the_target() -> None:
    barbarian = _raging()
    for_enemy, _, _ = _paused(barbarian, True)
    for_other, _, _ = _paused(barbarian, False)
    assert for_enemy == for_other


def test_a_stale_answer_after_the_window_closed_is_not_reached() -> None:
    """The Rage was extended in the meantime: the question is no longer
    asked, so the pending answer is unreached and the sequence engine
    refuses it ("the submission was not reached")."""
    barbarian = _raging()
    snapshot, op, index = _paused(barbarian)
    first = _attack(barbarian, _Dice(15, choice="extend_rage"), _turn_of(barbarian))
    moved_on = _applied(barbarian, first)
    dice = _sequence_dice(
        moved_on, accept=AcceptedDecision(snapshot, "extend_rage", op, index)
    )
    record = _in_sequence(moved_on, dice)
    assert dice.accept is not None
    assert _rage_effects(record) == []


def test_the_damage_shows_rage_damage_and_the_view_hides_the_enemy_fact() -> None:
    barbarian = _raging()
    snapshot, op, index = _paused(barbarian)
    dice = _sequence_dice(
        barbarian, accept=AcceptedDecision(snapshot, "keep_rage", op, index)
    )
    record = _in_sequence(barbarian, dice)
    rolls = [s.roll for s in dice.new_steps if s.roll is not None]
    damage_roll = rolls[-1]
    shown = {m.label: m.value for m in damage_roll.snapshot.modifier_components}
    assert shown["Rage Damage"] == 2
    assert all(
        m.visibility.value == "player_visible"
        for m in damage_roll.snapshot.modifier_components
    )
    assert damage_roll.result.chosen + sum(shown.values()) == (
        _provenance(record)["damage"]["rolled"]
    )
    view = D20RulesSystemAdapter().to_writer_view(record)
    assert "enemy" not in view.model_dump_json().lower()


def test_relentless_rage_refuses_damage_on_a_route_not_offering_it() -> None:
    """Any damage might drop a raging Barbarian 11+ to 0 Hit Points, where
    the optional save applies: a route that does not offer it refuses in
    the damage preflight, before any die (a refusal after the dice is a
    preflight gap); a Trampling Charge offers it (its answers:
    ``test_relentless_persistent_rage``). Not raging, the trample is taken
    with no question. (A Dexterity save effect on a Barbarian 2+ has Danger
    Sense's Advantage: ``test_danger_sense``.)"""

    def berserker(character: TurnCharacter) -> TurnCharacter:
        # A Barbarian 11 records its subclass (#231 AC2).
        return _with_state(
            character,
            classes=tuple(
                c.model_copy(
                    update={
                        "subclass_record_key": "classes.barbarian.path_of_the_berserker"
                    }
                )
                for c in character.stored.state.classes or ()
            ),
        )

    with pytest.raises(AdjudicationRefusal) as caught:
        damage.preflight(berserker(_raging(level=11)), DamageType.BLUDGEONING)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert rage.RELENTLESS_RAGE in caught.value.detail
    # Not a creature's damage roll, so no Reaction (Retaliation) answers it.
    damage.preflight(
        berserker(_raging(level=11)),
        DamageType.BLUDGEONING,
        relentless=True,
        creature=False,
    )
    calm = berserker(_barbarian(level=11, index=selected_index()))
    [target] = json.loads(_trampled(calm).modifiers_json)["targets"]
    assert target["damage"]["taken"] == 7
    assert "relentless_rage" not in target["damage"]
    # The take_damage backstop still refuses a drop to 0 with no preflight.
    raging = berserker(_raging(level=11))
    hp = raging.stored.state.hit_points
    assert hp is not None
    low = _with_state(raging, hit_points=hp.model_copy(update={"current": 3}))
    with pytest.raises(AdjudicationRefusal) as caught:
        damage.take_damage(low, 7, DamageType.BLUDGEONING, critical=False)
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert rage.RELENTLESS_RAGE in caught.value.detail


def test_subject_ref_shape_unchanged() -> None:
    """The new selection field is optional and defaults to null."""
    wolf = _creature()
    sel = _proposal(wolf, CLUB).weapon_attack
    assert sel is not None and sel.target_is_enemy is None
    assert sel.target == SubjectRef(kind="creature", subject_id=wolf.subject_id)
