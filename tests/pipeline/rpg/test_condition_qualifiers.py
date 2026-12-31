"""CRD Issue 15d (#231) M2: Grappled and Frightened through the live attack,
check and Initiative paths, with the C28 preview's typed qualifiers.

Owner decision A (30 Dec 2026, ``review-15d-m2/grapple/decision.md``): each
active grapple imposes Disadvantage against anyone other than its own
grappler, and the roll has it once. Frightened's Disadvantage holds while
the GameMaster states its source within the roller's line of sight.

The qualifiers are the preview's own payloads (native-c28 ``c28.json``
``fact_qualifiers``), attached in memory. Typing them changes governing
components, so these runs certify as the recertified C28 adapter would
(:func:`recertified`). C28 now records these qualifiers, so ``preview()``
re-attaches the same ones; with them stripped it still refuses, below.
"""

from __future__ import annotations

import dataclasses
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import ConditionInstance, SubjectReference
from afterworlds.models.enums import ConditionVisibility, RollVisibility
from afterworlds.models.rpg import ConditionSourceSight, RollProposal, SubjectRef
from afterworlds.pipeline.rpg import capability, condition_qualifiers, encounters
from afterworlds.pipeline.rpg import grapple as grapple_kernel
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.effects import apply_effects
from afterworlds.services.rules_authority.application import (
    EffectiveFact,
    EffectiveFactQualifier,
)
from tests.pipeline.rpg import test_creature_attacks as creature_t
from tests.pipeline.rpg import test_weapon_attacks as attacks_t
from tests.pipeline.rpg.test_grapple import c28 as grapple_preview
from tests.pipeline.rpg.test_m1_protection_reach import _placed
from tests.services.dnd5e_state.builders import real_index

CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m2/native-c28/candidate/c28.json"
)
GRAPPLED = "glossary.grappled/attacks_affected"
FRIGHTENED = "glossary.frightened/ability_checks_and_attacks_affected"


@dataclasses.dataclass(frozen=True)
class _Applies:
    """The preview's ``applies_when`` with its schema 40 fields, by value."""

    kind: str
    negated: bool
    target_role: str | None
    perception: str | None


def _rows() -> list[dict[str, Any]]:
    rows = json.loads(CANDIDATE.read_text(encoding="utf-8"))["fact_qualifiers"]
    keys = {tuple(k.split("/")) for k in (GRAPPLED, FRIGHTENED)}
    found = [r for r in rows if (r["record_key"], r["component_key"]) in keys]
    assert len(found) == 2, found
    return found


def _same(fact: object, payload: dict[str, Any]) -> bool:
    roll = getattr(fact, "roll", None)
    return (
        payload["family"] == "advantage"
        and roll is not None
        and roll.actor.value == payload["roll"]["actor"]
        and roll.context.value == payload["roll"]["context"]
        and fact.state.value == payload["state"]  # type: ignore[attr-defined]
    )


@lru_cache(maxsize=1)
def preview() -> AuthorityIndex:
    """C27 with the preview's Grappled and Frightened fact qualifiers."""
    index = real_index()
    records = dict(index.records)
    for row in _rows():
        a = row["applies_when"]
        q = EffectiveFactQualifier(
            applies_when=_Applies(  # type: ignore[arg-type]
                a["kind"], a["negated"], a.get("target_role"), a.get("perception")
            )
        )
        record = records[row["record_key"]]

        def qualified(
            ef: EffectiveFact,
            payloads: list[Any] = row["facts"],
            q: EffectiveFactQualifier = q,
        ) -> Any:
            hit = any(_same(ef.fact, p) for p in payloads)
            return dataclasses.replace(ef, qualifier=q) if hit else ef

        records[row["record_key"]] = dataclasses.replace(
            record,
            components=tuple(
                (
                    dataclasses.replace(c, facts=tuple(qualified(f) for f in c.facts))
                    if c.semantic_key == row["component_key"]
                    else c
                )
                for c in record.components
            ),
        )
    out = dataclasses.replace(index, records=records)
    for key in (GRAPPLED, FRIGHTENED):
        component = out.component(*key.split("/"))
        assert component is not None
        assert all(condition_qualifiers.executable(f) for f in component.facts), key
    return out


@pytest.fixture
def recertified(monkeypatch: pytest.MonkeyPatch) -> None:
    original = capability.governing_fingerprint
    monkeypatch.setattr(
        capability,
        "governing_fingerprint",
        lambda _index, operation: original(real_index(), operation),
    )


def _ref(subject: Any) -> SubjectReference:
    kind = "creature" if subject.__class__.__name__ == "TurnCreature" else "character"
    return SubjectReference(kind=kind, subject_id=subject.subject_id)


def _sref(subject: Any) -> SubjectRef:
    r = _ref(subject)
    return SubjectRef(kind=r.kind, subject_id=r.subject_id)


def _cond(kind: ConditionKind, source: Any, n: int = 0) -> ConditionInstance:
    return ConditionInstance(
        instance_id=f"q-{kind.value}-{n}",
        condition=kind,
        visibility=ConditionVisibility.VISIBLE,
        referent=_ref(source) if source is not None else None,
        escape_dc=9 if kind is ConditionKind.GRAPPLED else None,
    )


def _held(*grapplers: Any, index: AuthorityIndex | None = None) -> Any:
    attacker = attacks_t._attacker(
        attacks_t.CLUB,
        conditions=tuple(
            _cond(ConditionKind.GRAPPLED, g, n) for n, g in enumerate(grapplers)
        ),
    )
    return dataclasses.replace(attacker, index=index or preview())


def _attack(attacker: Any, target: Any, **facts: Any) -> tuple[str, list[str]]:
    """The attack roll's expression and Disadvantage sources."""
    dice = attacks_t._dice((15, 4), (3,))
    record = attacks_t._run(
        attacker, target, attacks_t._proposal(target, **facts), dice
    )
    sources: list[str] = json.loads(record.modifiers_json)["disadvantage_sources"]
    return dice.calls[0], sources


def _wolf() -> Any:
    return attacks_t._creature(hp=60)


# ---------------------------------------------------------------------------
# Grappled: Owner decision A on the weapon attack path
# ---------------------------------------------------------------------------

pytestmark = pytest.mark.usefixtures("recertified")


def test_attacking_its_own_grappler_has_no_disadvantage() -> None:
    a = _wolf()
    assert _attack(_held(a), a) == ("1d20", [])


def test_attacking_an_unrelated_party_has_it() -> None:
    a, c = _wolf(), _wolf()
    assert _attack(_held(a), c) == ("2d20kl1", [GRAPPLED])


@pytest.mark.parametrize("target_is", ["first", "second", "neither"])
def test_two_grapplers_interfere_and_impose_it_once(target_is: str) -> None:
    a, b, c = _wolf(), _wolf(), _wolf()
    target = {"first": a, "second": b, "neither": c}[target_is]
    assert _attack(_held(a, b), target) == ("2d20kl1", [GRAPPLED])


def test_the_same_source_twice_is_still_its_own_grappler() -> None:
    a, c = _wolf(), _wolf()
    assert _attack(_held(a, a), a) == ("1d20", [])
    assert _attack(_held(a, a), c) == ("2d20kl1", [GRAPPLED])


def test_releasing_one_grapple_lifts_its_interference() -> None:
    """The kernel's release, applied to the state as persisted, leaves only
    A's grapple: attacking A is then plain."""
    a, b = _wolf(), _wolf()
    attacker = _held(a, b)
    assert _attack(attacker, a) == ("2d20kl1", [GRAPPLED])
    # The release rule is the preview's typed grapple_escape (test_grapple).
    effects = grapple_kernel.release(
        dataclasses.replace(attacker, index=grapple_preview()), _ref(b)
    )
    state = apply_effects(attacker.stored.state, tuple(effects))
    left = [c.referent for c in state.conditions or ()]
    assert left == [_ref(a)]
    released = dataclasses.replace(
        attacker, stored=dataclasses.replace(attacker.stored, state=state)
    )
    assert _attack(released, a) == ("1d20", [])


def test_reversed_identities_each_attack_their_own_grappler_plainly() -> None:
    """X is grappled by wolf W and W is grappled by X."""
    w = _wolf()
    x = _held(w)
    state = w.stored.state.model_copy(
        update={"conditions": (_cond(ConditionKind.GRAPPLED, x),)}
    )
    w = dataclasses.replace(
        w, stored=dataclasses.replace(w.stored, state=state), index=preview()
    )
    # X's other hand holds the grapple: it is not free (#231 M2 P1-04).
    club_only = attacks_t.hands_for(attacks_t.CLUB).model_copy(update={"free_hands": 0})
    assert _attack(x, w, hands=club_only) == ("1d20", [])
    dice = attacks_t._dice((15, 4), (3,))
    record = creature_t._resolve(
        creature_t._bite(w, x), x, creature_t._subjects(w), dice
    )
    assert dice.calls[0] == "1d20"
    assert GRAPPLED not in json.loads(record.modifiers_json)["disadvantage_sources"]


def test_a_grappled_creature_biting_another_has_it_on_the_creature_path() -> None:
    x, other = _held(), attacks_t._attacker(attacks_t.CLUB)
    other = dataclasses.replace(other, index=preview())
    w = _wolf()
    state = w.stored.state.model_copy(
        update={"conditions": (_cond(ConditionKind.GRAPPLED, x),)}
    )
    w = dataclasses.replace(
        w, stored=dataclasses.replace(w.stored, state=state), index=preview()
    )
    dice = attacks_t._dice((15, 4), (3,))
    record = creature_t._resolve(
        creature_t._bite(w, other), other, creature_t._subjects(w), dice
    )
    assert dice.calls[0] == "2d20kl1"
    assert json.loads(record.modifiers_json)["disadvantage_sources"] == [GRAPPLED]


def test_advantage_cancels_it_to_a_plain_roll() -> None:
    """A Prone target within 5 feet gives Advantage: one each, a plain d20."""
    a, c = _wolf(), attacks_t._afflicted(_wolf(), "prone")
    dice = attacks_t._dice((15, 4), (3,))
    record = attacks_t._run(_held(a), c, attacks_t._proposal(c), dice)
    provenance = json.loads(record.modifiers_json)
    assert dice.calls[0] == "1d20"
    assert provenance["disadvantage_sources"] == [GRAPPLED]
    assert "glossary.prone/attacks_against_affected" in provenance["advantage_sources"]


def test_an_unrecorded_grappler_refuses_before_any_die() -> None:
    attacker = dataclasses.replace(
        attacks_t._attacker(
            attacks_t.CLUB, conditions=(_cond(ConditionKind.GRAPPLED, None),)
        ),
        index=preview(),
    )
    c = _wolf()
    attacks_t._refused(RefusalKind.MISSING_STATE, attacker, c, attacks_t._proposal(c))


def test_without_its_qualifier_it_still_refuses_with_no_fallback() -> None:
    """The no-fallback control (as C27 held it): the recorded release with
    only Grappled's qualifier stripped refuses; nothing stands in."""
    from tests.pipeline.rpg.test_grapple import untyped

    a = _wolf()
    bare = untyped(tuple(GRAPPLED.split("/")), qualifiers_only=True)  # type: ignore[arg-type]
    refusal = attacks_t._refused(
        RefusalKind.UNSUPPORTED_CAPABILITY,
        _held(a, index=bare),
        a,
        attacks_t._proposal(a),
    )
    assert GRAPPLED in refusal.detail


# ---------------------------------------------------------------------------
# Frightened: attacks, checks and Initiative, by the stated line of sight
# ---------------------------------------------------------------------------


def _sight(subject: Any, source: Any, seen: bool) -> ConditionSourceSight:
    return ConditionSourceSight(
        subject=_sref(subject), source=_sref(source), in_line_of_sight=seen
    )


def _afraid_attacker(source: Any, index: AuthorityIndex | None = None) -> Any:
    attacker = attacks_t._attacker(
        attacks_t.CLUB, conditions=(_cond(ConditionKind.FRIGHTENED, source),)
    )
    return dataclasses.replace(attacker, index=index or preview())


@pytest.mark.parametrize(("seen", "expected"), [(True, [FRIGHTENED]), (False, [])])
def test_a_frightened_attack_follows_the_stated_sight(
    seen: bool, expected: list[str]
) -> None:
    source = _wolf()
    me = _afraid_attacker(source)
    proposal = attacks_t._proposal(source).model_copy(
        update={"source_sight": (_sight(me, source, seen),)}
    )
    dice = attacks_t._dice((15, 4), (3,))
    record = attacks_t._run(me, source, proposal, dice)
    assert json.loads(record.modifiers_json)["disadvantage_sources"] == expected


def test_a_frightened_attack_without_the_sight_stated_refuses() -> None:
    source = _wolf()
    refusal = attacks_t._refused(
        RefusalKind.MISSING_STATE,
        _afraid_attacker(source),
        source,
        attacks_t._proposal(source),
    )
    assert "line of sight" in refusal.detail


def _check(seen: bool | None) -> Any:
    """A Frightened wizard's Athletics check to climb (a fixed-DC check)."""
    source = _wolf()
    me = _afraid_attacker(source)
    return me, RollProposal(
        check_label="Athletics Check",
        subsystem_tag="climb",
        visibility=RollVisibility.SHOWN,
        operation="fixed_dc_check",
        check_identity="glossary.climbing/difficult_climb",
        source_sight=() if seen is None else (_sight(me, source, seen),),
    )


@pytest.mark.parametrize(("seen", "expression"), [(True, "2d20kl1"), (False, "1d20")])
def test_a_frightened_check_follows_the_stated_sight(
    seen: bool, expression: str
) -> None:
    me, proposal = _check(seen)
    dice = attacks_t._dice((18, 4))
    record = D20RulesSystemAdapter().resolve_roll(
        proposal, me, None, dice, gm_cheating=False
    )
    assert dice.calls == [expression]
    sources = json.loads(record.modifiers_json)["disadvantage_sources"]
    assert sources == ([FRIGHTENED] if seen else [])


@pytest.mark.parametrize(("seen", "expression"), [(True, "2d20kl1"), (False, "1d20")])
def test_a_frightened_contestant_follows_the_stated_sight(
    seen: bool, expression: str
) -> None:
    """#231 M2 P1-04 sibling: a contest participant's (and a grapple
    escape's) check carries the stated sight. Certified as a check: this
    binding has no contest supplement (S1)."""
    from afterworlds.models.rpg import ContestParticipant
    from afterworlds.pipeline.rpg import contests
    from afterworlds.pipeline.rpg.capability import Operation

    source = _wolf()
    me = _afraid_attacker(source)
    part = contests._participant(  # noqa: SLF001
        ContestParticipant(subject=_sref(me), ability="strength", skill="athletics"),
        me,
        {("creature", str(source.subject_id)): source},
        Operation.FIXED_DC_CHECK,
        (_sight(me, source, seen),),
    )
    assert part.expression == expression


def test_a_frightened_check_without_the_sight_stated_refuses() -> None:
    me, proposal = _check(None)
    dice = attacks_t._dice((18, 4))
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().resolve_roll(
            proposal, me, None, dice, gm_cheating=False
        )
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert dice.calls == []


@pytest.mark.parametrize("seen", [True, False])
def test_frightened_initiative_follows_the_start_proposals_sight(seen: bool) -> None:
    source = _wolf()
    me = _afraid_attacker(source)
    start = RollProposal.model_validate(
        {
            "check_label": "Combat",
            "subsystem_tag": "encounter",
            "visibility": RollVisibility.SHOWN.value,
            "operation": "start_encounter",
            "encounter": {
                "combatants": [_sref(me).model_dump(mode="json")],
                "surprised": [],
                "tie_order": [_sref(me).model_dump(mode="json")],
            },
            "source_sight": [_sight(me, source, seen).model_dump(mode="json")],
        }
    )
    prepared = encounters.prepare_start(start, me, {})
    (group,) = prepared.groups
    assert (FRIGHTENED in group.disadvantage_sources) is seen


# ---------------------------------------------------------------------------
# The #211 map refuses a statement its geometry contradicts
# ---------------------------------------------------------------------------


def test_the_map_refuses_a_contradicted_sight_and_admits_a_consistent_one() -> None:
    me, source = _afraid_attacker(_wolf()), _wolf()
    open_floor = _placed((me, (1, 1)), (source, (6, 1)))
    walled = _placed((me, (1, 1)), (source, (6, 1)), wall=4)
    condition_qualifiers.check_map(open_floor, [_sight(me, source, True)], [me, source])
    condition_qualifiers.check_map(walled, [_sight(me, source, False)], [me, source])
    for placement, seen in ((open_floor, False), (walled, True)):
        with pytest.raises(AdjudicationRefusal) as caught:
            condition_qualifiers.check_map(
                placement, [_sight(me, source, seen)], [me, source]
            )
        assert caught.value.kind is RefusalKind.INVALID_SELECTION
    # No token for one of them: the statement stands.
    condition_qualifiers.check_map(
        _placed((me, (1, 1))), [_sight(me, source, False)], [me, source]
    )
