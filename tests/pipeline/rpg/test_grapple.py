"""CRD Issue 15d (#231) M2 P1-04: the Grapple/Shove and escape kernel.

On C27 every rule refuses as untyped. On the C28 preview the kernel runs.
The preview's facts are built from native-c28 ``candidate/c28.json``, its
payloads exactly, into in-memory stand-ins of the schema 40 classes, and
each fact's quote is checked against the source line it cites.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any, ClassVar
from unittest.mock import MagicMock

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ActionCost,
    ComponentReference,
    ConditionKind,
    CreatureSize,
    RollActor,
    RollContext,
    RollSpec,
    Skill,
)
from afterworlds.models.dnd5e_state import ConditionInstance, SubjectReference
from afterworlds.models.enums import ConditionVisibility
from afterworlds.models.rpg import DiceResult, HandFacts
from afterworlds.pipeline.rpg import grapple
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from afterworlds.services.rules_authority.application import EffectiveFact
from tests.pipeline.rpg.test_weapon_attacks import _afflicted, _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import complete_character, real_index

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE = ROOT / "review-15d-m2/native-c28/candidate/c28.json"
#: Digest of the preview rows this kernel consumes (the four facts and their
#: handling moves), as built and shape-checked against the schema 40 classes
#: (``.claude-pr/m2-grapple/sandbox_shape_check.py``). Other preview edits
#: leave it alone; a change to these rows re-checks.
CONSUMED_SHA256 = "7aa0b8e5ddd37292be005e013b232ab63000ae6e04b2884c38edfc45dea72d0f"
SOURCES = ROOT / "docs/sources/community/dnd-5e-srd-markdown"
KEYS = {
    (grapple.UNARMED_STRIKE, grapple.GRAPPLE),
    (grapple.UNARMED_STRIKE, grapple.SHOVE),
    (grapple.GRAPPLING, grapple.ENDING_A_GRAPPLE),
    (grapple.MARTIAL_ARTS, grapple.DEXTEROUS_ATTACKS),
    (grapple.GRAPPLING, grapple.ONE_GRAPPLE_PER_HAND),
}


class _Family(StrEnum):
    UNARMED_STRIKE_OPTION = "unarmed_strike_option"
    GRAPPLE_ESCAPE = "grapple_escape"
    ABILITY_SUBSTITUTION = "ability_substitution"
    GRAPPLE_RULE = "grapple_rule"


@dataclasses.dataclass(frozen=True, kw_only=True)
class _Rule:
    FAMILY: ClassVar[_Family] = _Family.GRAPPLE_RULE
    rule: str


@dataclasses.dataclass(frozen=True, kw_only=True)
class _SaveDc:
    base: int
    ability: AbilityScore
    plus_proficiency_bonus: bool


@dataclasses.dataclass(frozen=True, kw_only=True)
class _Option:
    FAMILY: ClassVar[_Family] = _Family.UNARMED_STRIKE_OPTION
    save_abilities: tuple[AbilityScore, ...]
    target_chooses_ability: bool
    dc: _SaveDc
    target_max_sizes_larger: int
    requires_free_hand: bool
    dc_is_escape_dc: bool
    shove_outcomes: tuple[str, ...]
    push_ft: int | None


@dataclasses.dataclass(frozen=True, kw_only=True)
class _Escape:
    FAMILY: ClassVar[_Family] = _Family.GRAPPLE_ESCAPE
    cost: ActionCost
    checks: tuple[RollSpec, ...]
    escape_dc_of: ComponentReference
    ends_if_grappler_incapacitated: bool
    ends_beyond_range: bool
    grappler_can_release_freely: bool


@dataclasses.dataclass(frozen=True, kw_only=True)
class _Substitution:
    FAMILY: ClassVar[_Family] = _Family.ABILITY_SUBSTITUTION
    from_ability: AbilityScore
    to_ability: AbilityScore
    rolls: tuple[str, ...]
    optional: bool
    while_gate: ComponentReference | None


def _ref(p: dict[str, str] | None) -> ComponentReference | None:
    return ComponentReference(**p) if p else None


def _built(p: dict[str, Any]) -> object:
    family = p["family"]
    if family == "unarmed_strike_option":
        return _Option(
            save_abilities=tuple(AbilityScore(a) for a in p["save_abilities"]),
            target_chooses_ability=p["target_chooses_ability"],
            dc=_SaveDc(
                base=p["dc"]["base"],
                ability=AbilityScore(p["dc"]["ability"]),
                plus_proficiency_bonus=p["dc"]["plus_proficiency_bonus"],
            ),
            target_max_sizes_larger=p["target_max_sizes_larger"],
            requires_free_hand=p["requires_free_hand"],
            dc_is_escape_dc=p["dc_is_escape_dc"],
            shove_outcomes=tuple(p["shove_outcomes"]),
            push_ft=p["push_ft"],
        )
    if family == "grapple_escape":
        return _Escape(
            cost=ActionCost(p["cost"]),
            checks=tuple(
                RollSpec(
                    actor=RollActor(c["actor"]),
                    context=RollContext(c["context"]),
                    ability=AbilityScore(c["ability"]),
                    skill=Skill(c["skill"]),
                )
                for c in p["checks"]
            ),
            escape_dc_of=ComponentReference(**p["escape_dc_of"]),
            ends_if_grappler_incapacitated=p["ends_if_grappler_incapacitated"],
            ends_beyond_range=p["ends_beyond_range"],
            grappler_can_release_freely=p["grappler_can_release_freely"],
        )
    if family == "grapple_rule":
        return _Rule(rule=p["rule"])
    assert family == "ability_substitution", family
    return _Substitution(
        from_ability=AbilityScore(p["from_ability"]),
        to_ability=AbilityScore(p["to_ability"]),
        rolls=tuple(p["rolls"]),
        optional=p["optional"],
        while_gate=_ref(p["while_gate"]),
    )


@lru_cache(maxsize=1)
def _candidate() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(CANDIDATE.read_text(encoding="utf-8"))
    return loaded


def _key(row: dict[str, Any]) -> tuple[str, str]:
    return row["record_key"], row["component_key"]


def _preview() -> list[dict[str, Any]]:
    return sorted((f for f in _candidate()["facts"] if _key(f) in KEYS), key=_key)


def _move_rows() -> list[dict[str, Any]]:
    moves = _candidate()["handling_moves"]
    return sorted((m for m in moves if _key(m) in KEYS), key=_key)


def _moves() -> dict[tuple[str, str], ComponentHandling]:
    return {_key(m): ComponentHandling(m["to"]) for m in _move_rows()}


def test_the_consumed_preview_rows_are_the_ones_shape_checked() -> None:
    encoded = json.dumps([_preview(), _move_rows()], sort_keys=True).encode()
    assert hashlib.sha256(encoded).hexdigest() == CONSUMED_SHA256, (
        "the C28 preview rows this kernel reads changed: re-run "
        "sandbox_shape_check.py and re-pin"
    )


@lru_cache(maxsize=1)
def c28() -> AuthorityIndex:
    """The recorded release with the C28 preview's grapple facts and handling
    moves. C28 is recorded (oracles README, projection ``23788f18``): a row
    the release already types is skipped, so each fact is there once and is
    the recorded one; the stand-ins fill in only on an older release."""
    index = real_index()
    records = dict(index.records)
    for row in _preview():
        record = records[row["record_key"]]
        # A component's several grapple_rule facts each keep their own key.
        rule = row["fact"].get("rule")
        held = index.component(*_key(row))
        if held is not None and any(
            getattr(type(f.fact), "FAMILY", None) == row["fact"]["family"]
            and str(getattr(f.fact, "rule", None) or "") == str(rule or "")
            for f in held.facts
        ):
            continue
        extra = EffectiveFact(
            fact_key=f"c28-preview:{row['component_key']}"
            + (f":{rule}" if rule else ""),
            fact=_built(row["fact"]),
        )
        records[row["record_key"]] = dataclasses.replace(
            record,
            components=tuple(
                (
                    dataclasses.replace(
                        c,
                        facts=(*c.facts, extra),
                        handling=_moves().get(
                            (row["record_key"], c.semantic_key), c.handling
                        ),
                    )
                    if c.semantic_key == row["component_key"]
                    else c
                )
                for c in record.components
            ),
        )
    return dataclasses.replace(index, records=records)


def untyped(
    *keys: tuple[str, str],
    base: AuthorityIndex | None = None,
    qualifiers_only: bool = False,
) -> AuthorityIndex:
    """*base* (the recorded release) with the facts of *keys* (default:
    every grapple row) removed, or with *qualifiers_only* just their
    qualifiers: the untyped control C27 was, now that C28 types them.
    Nothing stands in for what is removed."""
    index = base or real_index()
    drop = set(keys or KEYS)
    records = dict(index.records)

    def emptied(c: Any) -> Any:
        if not qualifiers_only:
            return dataclasses.replace(c, facts=())
        bare = tuple(dataclasses.replace(f, qualifier=None) for f in c.facts)
        return dataclasses.replace(c, facts=bare)

    for record_key, component in drop:
        record = records[record_key]
        records[record_key] = dataclasses.replace(
            record,
            components=tuple(
                emptied(c) if c.semantic_key == component else c
                for c in record.components
            ),
        )
    return dataclasses.replace(index, records=records)


def _on(subject: Any, index: AuthorityIndex) -> Any:
    return dataclasses.replace(subject, index=index)


def _character(
    class_key: str = "classes.wizard", level: int = 3, **state: Any
) -> TurnCharacter:
    base = complete_character(real_index(), class_key, level)
    return _on(srd_character(base.model_copy(update=state)), c28())


def _ref_of(subject: Any) -> SubjectReference:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return SubjectReference(kind=kind, subject_id=subject.subject_id)


def _grappled(grapplers: tuple[Any, ...], escape_dc: int | None = 9) -> list[Any]:
    return [
        ConditionInstance(
            instance_id=f"g-{n}",
            condition=ConditionKind.GRAPPLED,
            visibility=ConditionVisibility.VISIBLE,
            referent=_ref_of(g),
            escape_dc=escape_dc,
        )
        for n, g in enumerate(grapplers)
    ]


def _dice(face: int) -> MagicMock:
    dice = MagicMock()
    dice.roll.side_effect = lambda e: DiceResult(
        expression=e, raw_rolls=(face,), chosen=face
    )
    return dice


HANDS = HandFacts(held=(), free_hands=2)


def _prepare(actor: Any, target: Any, option: str = grapple.GRAPPLE, **kw: Any) -> Any:
    args: dict[str, Any] = {
        "save_ability": AbilityScore.STRENGTH,
        "within_reach": True,
        "hands": HANDS,
        "subjects": (target,),
    }
    args.update(kw)
    return grapple.prepare_option(actor, target, option, **args)


def _refused(kind: RefusalKind, call: Any) -> AdjudicationRefusal:
    with pytest.raises(AdjudicationRefusal) as caught:
        call()
    assert caught.value.kind is kind, caught.value
    return caught.value


# ---------------------------------------------------------------------------
# Source binding
# ---------------------------------------------------------------------------


def test_each_preview_fact_quotes_its_cited_source_line() -> None:
    rows = _preview()
    assert {(r["record_key"], r["component_key"]) for r in rows} == KEYS
    # Prose in C27, moved to mixed by the preview (grapple_option already was).
    assert set(_moves()) == KEYS - {(grapple.UNARMED_STRIKE, grapple.GRAPPLE)}
    for row in rows:
        for src in (row["source"], *row.get("more_sources", ())):
            lines = (SOURCES / src["file"]).read_text(encoding="utf-8").splitlines()
            assert lines[src["line"] - 1] == src["quote"], src
            assert src["clause"] in src["quote"]


def test_untyped_every_rule_refuses_and_damage_stays_with_attacks() -> None:
    """The no-fallback control: with the rows untyped (as C27 held them),
    every rule refuses; nothing stands in."""
    index = untyped()
    for option in (grapple.GRAPPLE, grapple.SHOVE):
        _refused(
            RefusalKind.MISSING_AUTHORITY,
            lambda o=option: grapple.option_rule(index, o),
        )
    _refused(RefusalKind.MISSING_AUTHORITY, lambda: grapple.escape_rule(index))
    _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: grapple.option_rule(c28(), "damage_option"),
    )
    _refused(RefusalKind.INVALID_SELECTION, lambda: grapple.option_rule(c28(), "kick"))


# ---------------------------------------------------------------------------
# Grapple
# ---------------------------------------------------------------------------


def test_a_failed_save_grapples_with_the_dc_as_escape_dc() -> None:
    """Wizard 3: Str 8 (-1), Proficiency Bonus 2: DC 8 - 1 + 2 = 9."""
    actor, wolf = _character(), _creature()
    prepared = _prepare(actor, wolf)
    assert prepared.dc == 9
    assert prepared.breakdown == {
        "base": 8,
        "strength_modifier": -1,
        "proficiency_bonus": 2,
    }
    assert prepared.save.ability is AbilityScore.STRENGTH
    effects, out = grapple.resolve_option(prepared, actor, wolf, _dice(1))
    assert out["result"] == "grappled"
    (effect,) = effects
    value = json.loads(effect.value_json)
    ConditionInstance.model_validate(value)  # admissible as recorded state
    assert effect.operation == "apply_condition"
    assert effect.subject_id == wolf.subject_id
    assert value["condition"] == "grappled"
    assert value["escape_dc"] == 9
    assert value["referent"]["subject_id"] == str(actor.subject_id)


def test_a_successful_save_resists() -> None:
    actor, wolf = _character(), _creature()
    effects, out = grapple.resolve_option(
        _prepare(actor, wolf, save_ability=AbilityScore.DEXTERITY),
        actor,
        wolf,
        _dice(20),
    )
    assert (effects, out["result"]) == ([], "resisted")


@pytest.mark.parametrize(
    ("kind", "kw", "detail"),
    [
        (RefusalKind.MISSING_STATE, {"within_reach": None}, "within 5 feet"),
        (RefusalKind.INVALID_SELECTION, {"within_reach": False}, "within 5 feet"),
        (RefusalKind.MISSING_STATE, {"hands": None}, "hand facts"),
        (
            RefusalKind.INVALID_SELECTION,
            {"hands": HandFacts(held=(), free_hands=0)},
            "free hand",
        ),
        (RefusalKind.MISSING_STATE, {"save_ability": None}, "chooses"),
        (
            RefusalKind.INVALID_SELECTION,
            {"save_ability": AbilityScore.WISDOM},
            "one of",
        ),
        (RefusalKind.INVALID_SELECTION, {"shove_outcome": "push"}, "only a Shove"),
    ],
)
def test_grapple_refuses_before_any_die(
    kind: RefusalKind, kw: dict[str, Any], detail: str
) -> None:
    actor, wolf = _character(), _creature()
    refusal = _refused(kind, lambda: _prepare(actor, wolf, **kw))
    assert detail in refusal.detail


def test_a_target_two_sizes_larger_is_refused_one_larger_is_not() -> None:
    wolf = _creature()  # Medium
    _prepare(_character(size=CreatureSize.SMALL), wolf)
    refusal = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _prepare(_character(size=CreatureSize.TINY), wolf),
    )
    assert "no more than 1 size" in refusal.detail


def _held(subject: Any, *instances: Any) -> Any:
    state = subject.stored.state.model_copy(update={"conditions": tuple(instances)})
    return dataclasses.replace(
        subject, stored=dataclasses.replace(subject.stored, state=state)
    )


def test_a_second_grapple_takes_another_free_hand_once_one_grapple_per_hand_is_typed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """:840: each hand holds one creature, so a second grapple (another
    creature, or the same one with the other hand) needs a free hand.
    Untyped, the second refuses by name."""
    actor, first, second = _character(), _creature(), _creature()
    held = _held(_afflicted(first), *_grappled((actor,)))
    assert grapple.part_rules(actor.index) >= {
        "requires_free_hand",
        "one_creature_per_part",
        "part_cant_target_others",
    }
    one = HandFacts(held=(), free_hands=1)
    assert _prepare(actor, second, hands=one, subjects=(held, second)).dc > 0
    assert _prepare(actor, held, hands=one, subjects=(held, second)).dc > 0
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _prepare(
            actor, second, hands=HandFacts(held=(), free_hands=0), subjects=(held,)
        ),
    )
    monkeypatch.setattr(grapple, "part_rules", lambda _ix: frozenset())
    refusal = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        lambda: _prepare(actor, second, subjects=(held, second)),
    )
    assert "one_grapple_per_hand" in refusal.detail
    assert grapple.grapples_held(actor, (held, second)) == 1


def test_a_creature_held_twice_escapes_one_grapple_and_is_released_from_both() -> None:
    actor = _character()
    twice = _grappled((actor, actor))
    held = _on(_held(_afflicted(_creature()), *twice), c28())
    check = grapple.prepare_escape(
        held, _ref_of(actor), AbilityScore.STRENGTH, Skill.ATHLETICS
    )
    assert check.instance.instance_id == "g-0"
    effects, out = grapple.escape_outcome(held, check, 99)
    assert [json.loads(e.value_json) for e in effects] == [{"instance_id": "g-0"}]
    released = grapple.release(held, _ref_of(actor))
    assert [json.loads(e.value_json)["instance_id"] for e in released] == [
        "g-0",
        "g-1",
    ]
    uneven = _on(
        _held(
            _afflicted(_creature()),
            twice[0],
            twice[1].model_copy(update={"escape_dc": 12}),
        ),
        c28(),
    )
    refusal = _refused(
        RefusalKind.MISSING_STATE,
        lambda: grapple.prepare_escape(
            uneven, _ref_of(actor), AbilityScore.STRENGTH, Skill.ATHLETICS
        ),
    )
    assert "different escape DCs" in refusal.detail


def test_the_grappler_cannot_target_itself() -> None:
    actor = _character()
    _refused(RefusalKind.INVALID_SELECTION, lambda: _prepare(actor, actor))


# ---------------------------------------------------------------------------
# Monk: Dexterous Attacks
# ---------------------------------------------------------------------------


def test_a_monk_may_use_dexterity_for_the_dc_while_martial_arts_applies() -> None:
    """Monk 3: Dex 14 (+2), Proficiency Bonus 2: DC 8 + 2 + 2 = 12."""
    monk, wolf = _character("classes.monk"), _creature()
    assert _prepare(monk, wolf).dc == 9  # Strength unless chosen
    prepared = _prepare(monk, wolf, dexterous=True, martial_arts_gate=True)
    assert prepared.dc == 12
    assert prepared.breakdown["dexterity_modifier"] == 2
    assert prepared.dc_source == "classes.monk.martial_arts/dexterous_attacks"
    for gate, kind in (
        (None, RefusalKind.MISSING_STATE),
        (False, RefusalKind.INVALID_SELECTION),
    ):
        _refused(
            kind,
            lambda g=gate: _prepare(monk, wolf, dexterous=True, martial_arts_gate=g),
        )


def test_dexterous_attacks_needs_the_feature() -> None:
    refusal = _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _prepare(
            _character(), _creature(), dexterous=True, martial_arts_gate=True
        ),
    )
    assert grapple.MARTIAL_ARTS in refusal.detail


# ---------------------------------------------------------------------------
# Shove
# ---------------------------------------------------------------------------


def test_a_shove_pushes_the_typed_distance_or_knocks_prone() -> None:
    actor, wolf = _character(), _creature()
    pushed = _prepare(actor, wolf, grapple.SHOVE, shove_outcome="push", hands=None)
    effects, out = grapple.resolve_option(pushed, actor, wolf, _dice(1))
    assert (effects, out["result"], out["feet"]) == ([], "pushed", 5)
    prone = _prepare(actor, wolf, grapple.SHOVE, shove_outcome="prone")
    effects, out = grapple.resolve_option(prone, actor, wolf, _dice(1))
    assert out["result"] == "prone"
    prone_value = ConditionInstance.model_validate(json.loads(effects[0].value_json))
    assert prone_value.condition is ConditionKind.PRONE
    already = _afflicted(_creature(), "prone")
    effects, out = grapple.resolve_option(
        _prepare(actor, already, grapple.SHOVE, shove_outcome="prone"),
        actor,
        already,
        _dice(1),
    )
    assert (effects, out["result"]) == ([], "already_prone")


@pytest.mark.parametrize("outcome", [None, "drag"])
def test_a_shove_names_a_typed_outcome(outcome: str | None) -> None:
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: _prepare(
            _character(), _creature(), grapple.SHOVE, shove_outcome=outcome
        ),
    )


# ---------------------------------------------------------------------------
# Ending a grapple
# ---------------------------------------------------------------------------


def _held_by(*grapplers: Any, escape_dc: int | None = 9, **state: Any) -> Any:
    return _character(conditions=tuple(_grappled(grapplers, escape_dc)), **state)


def test_an_escape_meets_the_escape_dc_with_a_typed_check() -> None:
    wolf = _creature()
    me = _held_by(wolf)
    check = grapple.prepare_escape(
        me, _ref_of(wolf), AbilityScore.STRENGTH, Skill.ATHLETICS
    )
    assert (check.dc, check.cost) == (9, ActionCost.ACTION)
    effects, out = grapple.escape_outcome(me, check, 9)
    assert out["result"] == "escaped"
    assert effects[0].operation == "clear_condition"
    assert json.loads(effects[0].value_json) == {"instance_id": "g-0"}
    assert grapple.escape_outcome(me, check, 8)[0] == []
    acrobatics = grapple.prepare_escape(
        me, _ref_of(wolf), AbilityScore.DEXTERITY, Skill.ACROBATICS
    )
    assert acrobatics.skill is Skill.ACROBATICS


def test_escape_refusals() -> None:
    wolf, other = _creature(), _creature()
    me = _held_by(wolf)
    for kind, call in (
        (
            RefusalKind.INVALID_SELECTION,
            lambda: grapple.prepare_escape(
                me, _ref_of(wolf), AbilityScore.STRENGTH, Skill.ACROBATICS
            ),
        ),
        (
            RefusalKind.INVALID_SELECTION,
            lambda: grapple.prepare_escape(
                me, _ref_of(other), AbilityScore.STRENGTH, Skill.ATHLETICS
            ),
        ),
        (
            RefusalKind.MISSING_STATE,
            lambda: grapple.prepare_escape(
                _held_by(wolf, escape_dc=None),
                _ref_of(wolf),
                AbilityScore.STRENGTH,
                Skill.ATHLETICS,
            ),
        ),
    ):
        _refused(kind, call)


def test_a_stunned_grappled_subject_cannot_spend_its_action_to_escape() -> None:
    wolf = _creature()
    stunned = ConditionInstance(
        instance_id="s",
        condition=ConditionKind.STUNNED,
        visibility=ConditionVisibility.VISIBLE,
    )
    me = _character(conditions=(*_grappled((wolf,)), stunned))
    _refused(
        RefusalKind.INVALID_SELECTION,
        lambda: grapple.prepare_escape(
            me, _ref_of(wolf), AbilityScore.STRENGTH, Skill.ATHLETICS
        ),
    )


def test_two_grapplers_each_end_on_their_own() -> None:
    first, second = _creature(), _creature()
    me = _held_by(first, second)
    check = grapple.prepare_escape(
        me, _ref_of(second), AbilityScore.STRENGTH, Skill.ATHLETICS
    )
    assert json.loads(grapple.escape_outcome(me, check, 20)[0][0].value_json) == {
        "instance_id": "g-1"
    }
    (released,) = grapple.release(me, _ref_of(first))
    assert json.loads(released.value_json) == {"instance_id": "g-0"}


def test_a_grapple_ends_when_its_grappler_is_incapacitated_or_out_of_range() -> None:
    wolf = _creature()
    me = _held_by(wolf)
    stunned = _afflicted(wolf, "stunned")
    assert len(grapple.automatic_ends(me, (stunned,), {})) == 1
    key = str(wolf.subject_id)
    assert grapple.automatic_ends(me, (wolf,), {key: False}) == []
    assert len(grapple.automatic_ends(me, (wolf,), {key: True})) == 1
    _refused(RefusalKind.MISSING_STATE, lambda: grapple.automatic_ends(me, (wolf,), {}))
    _refused(RefusalKind.MISSING_STATE, lambda: grapple.automatic_ends(me, (), {}))
