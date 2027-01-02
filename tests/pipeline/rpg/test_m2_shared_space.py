"""#231 M2: ending a turn in another creature's space (``playing-the-game.md``
:1015, ``play.combat › ending_in_occupied_space``), :mod:`.rpg.shared_space`.

The typed rule is C31's (schema 43): the component's ``applies_when`` is
``ends_turn_in_occupied_space`` and the Prone fact's qualifier is Grappled's
negated size comparison with a "larger, at least 1" arm. Unit tests build
that shape on a synthetic index; real-state tests read the selected,
certified C31 as recorded, and the historical C30 file (its component
untyped, ``applies_when`` null and no qualifier), which is refused on its
superseded projection.

Sizes are each creature's own (``grapple.sizes_of``, patched); occupancy is
the mapper's (``heights.sharing_space``) on real snapshots.
"""

from __future__ import annotations

import dataclasses
import json
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.ingestion.mechanical.models import ComponentHandling
from afterworlds.ingestion.mechanical.representation import (
    Applicability,
    ApplicabilityKind,
    ConditionEffectFact,
    ConditionEffectKind,
    ConditionKind,
    CreatureSize,
    ParticipantRole,
    RecordKind,
    SizeComparison,
    SizeRelation,
    fact_key,
)
from afterworlds.mapper import fixture
from afterworlds.mapper.models import AddLevel, Level, Token
from afterworlds.mapper.updates import apply_all
from afterworlds.models.rpg import SheetEffect
from afterworlds.models.rules_package import RulesPackageBinding
from afterworlds.pipeline.rpg import (
    conditions,
    defense,
    grapple,
    shared_space,
    spatial_turn,
)
from afterworlds.pipeline.rpg.capability import (
    CERTIFIED_RELEASE,
    AdjudicationRefusal,
    RefusalKind,
)
from afterworlds.services.dnd5e_state.authority import (
    AuthorityIndex,
    component_schema_id,
)
from afterworlds.services.rules_authority.application import (
    EffectiveComponent,
    EffectiveFact,
    EffectiveFactQualifier,
    EffectiveRecord,
)
from afterworlds.services.rules_authority.override_set import EMPTY_OVERRIDE_SET_UUID

T, S, M, L = (
    CreatureSize.TINY,
    CreatureSize.SMALL,
    CreatureSize.MEDIUM,
    CreatureSize.LARGE,
)
HERE = (2, 4)
PRONE = ConditionEffectFact(
    condition=ConditionKind.PRONE, effect=ConditionEffectKind.APPLIES
)
#: "unless you are Tiny or are of a larger size than the other creature"
EXCEPTION = Applicability(
    kind=ApplicabilityKind.SIZE_COMPARISON,
    negated=True,
    any_of=(
        SizeComparison(measured=ParticipantRole.SUBJECT, category=CreatureSize.TINY),
        SizeComparison(
            measured=ParticipantRole.SUBJECT,
            relation=SizeRelation.LARGER,
            at_least=1,
            reference=ParticipantRole.COUNTERPART,
        ),
    ),
)
TRIGGER = Applicability(kind=ApplicabilityKind.ENDS_TURN_IN_OCCUPIED_SPACE)
#: A stand-in index's binding: the certified release (read() checks it).
CERTIFIED = RulesPackageBinding(
    package_uuid=CERTIFIED_RELEASE[0],
    release_version=CERTIFIED_RELEASE[1],
    mechanical_projection_uuid=CERTIFIED_RELEASE[2],
    override_set_uuid=UUID(EMPTY_OVERRIDE_SET_UUID),
)


def _index(*, candidate: bool = True, qualifier: bool = True) -> AuthorityIndex:
    """The play.combat record with the component as C31 proposes it
    (*candidate*) or as C30 records it."""
    typed = candidate and qualifier
    component = EffectiveComponent(
        record_key="play.combat",
        semantic_key="ending_in_occupied_space",
        handling=ComponentHandling.MIXED,
        irreducibility_reason_code=None,
        prose_retention_reason_code="no_identified_structured_use",
        facts=(
            EffectiveFact(
                fact_key=fact_key(PRONE),
                fact=PRONE,
                qualifier=EffectiveFactQualifier(EXCEPTION) if typed else None,
            ),
        ),
        applies_when=TRIGGER if candidate else None,
    )
    record = EffectiveRecord(
        semantic_key="play.combat",
        kind=RecordKind.GENERAL_RULE,
        parent_key=None,
        components=(component,),
    )
    return AuthorityIndex(binding=CERTIFIED, records={"play.combat": record})


def test_a_binding_on_another_release_is_refused() -> None:
    """The component is checked on the subject's own binding, as a pinned
    set is: another projection is not the certified release."""
    other = dataclasses.replace(
        _index(),
        binding=CERTIFIED.model_copy(update={"mechanical_projection_uuid": uuid4()}),
    )
    with pytest.raises(AdjudicationRefusal) as caught:
        shared_space.read(other)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_the_certificate_carries_the_subject_s_binding() -> None:
    entry = shared_space.read(_index())
    assert entry["projection_uuid"] == str(CERTIFIED_RELEASE[2])
    assert entry["override_set_uuid"] == EMPTY_OVERRIDE_SET_UUID


def _changed(
    base: AuthorityIndex | None = None,
    *,
    component: dict[str, Any] | None = None,
    fact: dict[str, Any] | None = None,
    qualifier: dict[str, Any] | None = None,
    when: dict[str, Any] | None = None,
) -> AuthorityIndex:
    """*base* (the candidate) with the component, its one fact, that fact's
    qualifier or the qualifier's ``applies_when`` changed as given."""
    index = base or _index()
    record = index.records["play.combat"]
    found = index.component("play.combat", "ending_in_occupied_space")
    assert found is not None
    (f,) = found.facts
    q = f.qualifier
    assert q is not None
    if when:
        q = dataclasses.replace(
            q, applies_when=dataclasses.replace(q.applies_when, **when)
        )
    q = dataclasses.replace(q, **(qualifier or {}))
    f = dataclasses.replace(f, **{"qualifier": q, **(fact or {})})
    c = dataclasses.replace(found, **{"facts": (f,), **(component or {})})
    components = tuple(
        c if x.semantic_key == "ending_in_occupied_space" else x
        for x in record.components
    )
    changed = dataclasses.replace(record, components=components)
    return dataclasses.replace(index, records={**index.records, "play.combat": changed})


@pytest.fixture()
def world(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Sizes, recorded conditions, Prone immunity and death by subject name
    (stand-ins; the real readers are exercised at the end of this file)."""
    state: dict[str, Any] = {
        "sizes": {},
        "prone": set(),
        "immune": set(),
        "dead": set(),
    }
    monkeypatch.setattr(
        spatial_turn,
        "body_state",
        lambda s: "dead" if s.name in state["dead"] else None,
    )
    monkeypatch.setattr(grapple, "sizes_of", lambda s: state["sizes"][s.name])
    monkeypatch.setattr(
        conditions,
        "effective",
        lambda s, _i: (
            (SimpleNamespace(condition=ConditionKind.PRONE),)
            if s.name in state["prone"]
            else ()
        ),
    )
    monkeypatch.setattr(
        defense, "condition_immune", lambda s, c: s.name in state["immune"]
    )
    return state


def _who(name: str, index: AuthorityIndex | None = None) -> Any:
    return SimpleNamespace(
        name=name, subject_id=uuid4(), index=index if index is not None else _index()
    )


def _token(token_id: str, square: Any = HERE, **kw: Any) -> Token:
    side = kw.pop("side", "hostile")
    return Token(
        token_id=token_id, glyph="x", ref=token_id, side=side, square=square, **kw
    )


def _map(*tokens: Token, balcony: bool = False) -> Any:
    snap = fixture.build()
    if balcony:
        level = Level(
            level_id="balcony",
            squares=((2, 4), (3, 4)),
            height_ft=15,
            kind="balcony",
            underside_ft=10,
        )
        snap = apply_all(
            snap,
            [AddLevel(base_revision=0, level=level)],
            current_revision=0,
            seed=fixture.SEED,
        )
    return snap.model_copy(update={"tokens": tokens})


def _end(
    world: dict[str, Any],
    sizes: dict[str, tuple[CreatureSize, ...]],
    snap: Any,
    *,
    index: AuthorityIndex | None = None,
    unread: tuple[str, ...] = (),
    **kw: Any,
) -> shared_space.TurnEndSharing:
    world["sizes"].update(sizes)
    subject = _who("hero", index)
    others = {
        t.token_id: _who(t.token_id) for t in snap.tokens if t.token_id not in unread
    }
    return shared_space.at_turn_end(
        subject, "hero", snap, others, new_id=lambda: "prone-1", **kw
    )


# -- the size exception, read from true sizes ---------------------------------


@pytest.mark.parametrize(
    ("mine", "theirs", "footprint", "status"),
    [
        pytest.param(M, M, 1, "owed", id="equal-size-is-prone"),
        pytest.param(S, M, 1, "owed", id="smaller-is-prone"),
        pytest.param(M, S, 1, "exempt", id="medium-over-small-one-square"),
        pytest.param(M, T, 1, "exempt", id="medium-over-tiny-one-square"),
        pytest.param(S, T, 1, "exempt", id="small-over-tiny"),
        pytest.param(T, M, 1, "exempt", id="tiny-is-never-prone"),
        pytest.param(T, T, 1, "exempt", id="tiny-with-tiny"),
        pytest.param(L, M, 1, "exempt", id="large-over-medium"),
        pytest.param(M, L, 2, "owed", id="under-a-large-creature"),
    ],
)
def test_the_exception_reads_each_creatures_true_size(
    world: dict[str, Any],
    mine: CreatureSize,
    theirs: CreatureSize,
    footprint: int,
    status: str,
) -> None:
    square = (1, 3) if footprint == 2 else HERE  # a Large one covers HERE
    snap = _map(
        _token("hero", side="party"), _token("ogre", square, footprint=footprint)
    )
    got = _end(world, {"hero": (mine,), "ogre": (theirs,)}, snap)
    assert got.status == status
    assert got.sharers == ("ogre",)
    assert bool(got.effects) is (status == "owed")


def test_prone_owed_is_applied_by_code_with_its_source(world: dict[str, Any]) -> None:
    snap = _map(_token("hero", side="party"), _token("orc"))
    got = _end(world, {"hero": (M,), "orc": (M,)}, snap)
    assert (got.status, got.prone) == ("owed", "applied")
    (effect,) = got.effects
    assert effect.operation == "apply_condition" and effect.subject_kind == "character"
    assert json.loads(effect.value_json) == {
        "instance_id": "prone-1",
        "condition": "prone",
        "visibility": "visible",
        "source": {
            "record_key": "play.combat",
            "component_key": "ending_in_occupied_space",
        },
    }


def test_already_prone_or_immune_adds_nothing(world: dict[str, Any]) -> None:
    snap = _map(_token("hero", side="party"), _token("orc"))
    world["prone"].add("hero")
    got = _end(world, {"hero": (M,), "orc": (M,)}, snap)
    assert (got.status, got.prone, got.effects) == ("owed", "already_prone", ())
    world["prone"].clear()
    world["immune"].add("hero")
    got = _end(world, {}, snap)
    assert (got.status, got.prone, got.effects) == ("owed", "immune", ())


@pytest.mark.parametrize("why", ["prone", "immune"])
def test_an_uncertain_size_doesnt_hold_a_subject_nothing_can_change(
    world: dict[str, Any], why: str
) -> None:
    # A printed Medium-or-Small creature decides a Medium hero's Prone, but
    # the hero is already Prone or immune: nothing either way, so no hold.
    snap = _map(_token("hero", side="party"), _token("cultist"))
    world[why].add("hero")
    got = _end(world, {"hero": (M,), "cultist": (M, S)}, snap)
    moot = "already_prone" if why == "prone" else "immune"
    assert (got.status, got.prone, got.effects) == ("unsettled", moot, ())
    assert got.record()["status"] == "unsettled"  # not claimed as owed


def test_a_dead_subject_isnt_held_by_an_uncertain_size(world: dict[str, Any]) -> None:
    snap = _map(_token("hero", side="party"), _token("cultist"))
    world["dead"].add("hero")
    got = _end(world, {"cultist": (M, S)}, snap, index=_index(candidate=False))
    assert got.status == "dead" and got.record() == {
        "source_refs": ["play.combat › ending_in_occupied_space"],
        "status": "dead",
    }


def test_the_record_certifies_only_a_rule_it_read(world: dict[str, Any]) -> None:
    index = _index()
    key = "rule:play.combat/ending_in_occupied_space"
    snap = _map(_token("hero", side="party"), _token("orc"))
    owed = _end(world, {"hero": (M,), "orc": (M,)}, snap, index=index)
    assert owed.record()["certificate"] == shared_space.read(index)
    assert key in owed.record()["certificate"]
    exempt = _end(world, {"hero": (L,)}, snap, index=index)
    assert key in exempt.record()["certificate"]
    alone = _end(world, {}, _map(_token("hero", side="party")), index=index)
    assert "certificate" not in alone.record()


# -- the state the turn's end leaves (edge_end) ---------------------------------


def _ending(world: dict[str, Any], effects: list[SheetEffect], **ids: Any) -> Any:
    """edge_end with *effects* already ended by the edge; patched with_effects
    marks whom each one reached."""
    hero, orc = _who("hero"), _who("orc")
    for who, sid in ids.items():
        {"hero": hero, "orc": orc}[who].subject_id = sid
    snap = _map(_token("hero", side="party"), _token("orc"))
    return shared_space.edge_end(
        hero, effects, "hero", snap, {"orc": orc}, acting_id=ids.get("hero")
    )


def test_the_end_is_judged_after_what_that_end_expires(
    world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    hero_id, orc_id = uuid4(), uuid4()
    reached: list[tuple[str, int]] = []

    def applied(subject: Any, effects: list[SheetEffect]) -> Any:
        reached.append((subject.name, len(effects)))
        world["sizes"][subject.name] = (M,)  # stand-in: the Large Form it ends
        return subject

    monkeypatch.setattr(shared_space, "with_effects", applied)
    world["sizes"].update(hero=(L,), orc=(M,))
    ends = SheetEffect(
        target="active_effects",
        operation="end_effect",
        value_json="{}",
        subject_kind="character",
        subject_id=hero_id,
    )
    got = _ending(world, [ends], hero=hero_id, orc=orc_id)
    # Large before the edge's effects, Medium after: judged after, so owed.
    assert got.status == "owed" and reached == [("hero", 1)]


def test_another_subjects_effect_doesnt_reach_this_one(
    world: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    hero_id, orc_id = uuid4(), uuid4()
    reached: list[str] = []
    monkeypatch.setattr(
        shared_space, "with_effects", lambda s, e: reached.append(s.name) or s
    )
    world["sizes"].update(hero=(M,), orc=(M,))
    on_orc = SheetEffect(
        target="x",
        operation="set",
        value_json="0",
        subject_kind="character",
        subject_id=orc_id,
    )
    unnamed = on_orc.model_copy(update={"subject_kind": None, "subject_id": None})
    # The orc is a stand-in character here: its effect reaches only it; the
    # unnamed one is the acting character's (the hero's).
    _ending(world, [on_orc, unnamed], hero=hero_id, orc=orc_id)
    assert sorted(reached) == ["hero", "orc"]
    reached.clear()
    _ending(world, [unnamed], orc=orc_id)  # hero not the acting character
    assert reached == []


# -- who shares the space ------------------------------------------------------


def test_several_creatures_each_judged_any_one_gives_prone(
    world: dict[str, Any],
) -> None:
    two_small = _map(_token("hero", side="party"), _token("a"), _token("b"))
    got = _end(world, {"hero": (M,), "a": (S,), "b": (S,)}, two_small)
    assert got.status == "exempt" and set(got.sharers) == {"a", "b"}
    got = _end(world, {"hero": (M,), "a": (S,), "b": (M,)}, two_small)
    assert got.status == "owed"


def test_a_body_holds_no_space_and_a_dead_subject_owes_nothing(
    world: dict[str, Any],
) -> None:
    snap = _map(_token("hero", side="party"), _token("corpse"))
    world["dead"].add("corpse")
    assert _end(world, {"hero": (M,), "corpse": (L,)}, snap).status == "alone"
    world["dead"] = {"hero"}
    assert _end(world, {}, snap).status == "dead"


def test_a_rider_is_not_excepted_from_its_mounts_space(world: dict[str, Any]) -> None:
    # No rider/mount pair is bound in state (SteedRiding names only the
    # steed), so a Large horse is any other creature here.
    snap = _map(_token("hero", side="party"), _token("horse", (1, 3), footprint=2))
    assert _end(world, {"hero": (M,), "horse": (L,)}, snap).status == "owed"


def test_a_token_with_no_square_shares_nothing(world: dict[str, Any]) -> None:
    # heights.span_ft is None only for a token with no square, and
    # token_squares gives it none, so it never reaches the overlap test.
    snap = _map(_token("hero", side="party"), _token("orc", None))
    assert _end(world, {"hero": (M,), "orc": (M,)}, snap).status == "alone"


def test_allies_count_as_any_creature(world: dict[str, Any]) -> None:
    snap = _map(_token("hero", side="party"), _token("wren", side="party"))
    assert _end(world, {"hero": (M,), "wren": (M,)}, snap).status == "owed"


def test_judged_where_the_turn_ends_not_where_it_landed(
    world: dict[str, Any],
) -> None:
    # Landed on the orc, then moved clear before the turn ended.
    moved_clear = _map(_token("hero", (3, 4), side="party"), _token("orc"))
    assert _end(world, {"hero": (M,), "orc": (M,)}, moved_clear).status == "alone"
    # Alone on landing; another creature joined it before the turn ended.
    joined = _map(_token("hero", side="party"), _token("orc"))
    assert _end(world, {}, joined).status == "owed"


def test_only_real_vertical_overlap_shares(world: dict[str, Any]) -> None:
    world["sizes"].update(hero=(M,), orc=(M,))
    # On the balcony above a creature on the floor beneath it.
    above = _map(_token("hero", side="party"), _token("orc", z_ft=0), balcony=True)
    assert _end(world, {}, above).status == "alone"
    # Aloft, just touching the top of its space (5 ft up), then inside it.
    touching = _map(_token("hero", side="party", z_ft=5), _token("orc"))
    assert _end(world, {}, touching).status == "alone"
    inside = _map(_token("hero", side="party", z_ft=3), _token("orc"))
    assert _end(world, {}, inside).status == "owed"


def test_off_the_map_the_rule_is_not_read(world: dict[str, Any]) -> None:
    snap = _map(_token("hero", None, side="party"), _token("orc"))
    assert _end(world, {}, snap, index=_index(candidate=False)).status == "unplaced"


# -- hidden creatures ----------------------------------------------------------


def test_an_unseen_creature_counts_and_is_never_named(world: dict[str, Any]) -> None:
    snap = _map(_token("hero", side="party"), _token("lurker", hidden=True))
    got = _end(world, {"hero": (M,), "lurker": (M,)}, snap)
    assert got.status == "owed" and got.sharers == ("lurker",)
    told = json.dumps(got.record()) + "".join(e.value_json for e in got.effects)
    assert "lurker" not in told


# -- no bypass -----------------------------------------------------------------


def test_untyped_trigger_refuses_when_shared_never_skips(
    world: dict[str, Any],
) -> None:
    snap = _map(_token("hero", side="party"), _token("lurker", hidden=True))
    with pytest.raises(AdjudicationRefusal) as caught:
        _end(world, {"hero": (M,), "lurker": (M,)}, snap, index=_index(candidate=False))
    assert caught.value.kind is RefusalKind.UNSUPPORTED_CAPABILITY
    assert "lurker" not in str(caught.value)


def test_untyped_trigger_alone_needs_no_rule(world: dict[str, Any]) -> None:
    snap = _map(_token("hero", side="party"), _token("orc", (3, 4)))
    got = _end(world, {}, snap, index=_index(candidate=False))
    assert got.status == "alone"


def test_a_trigger_without_the_size_exception_refuses(world: dict[str, Any]) -> None:
    snap = _map(_token("hero", side="party"), _token("orc"))
    with pytest.raises(AdjudicationRefusal) as caught:
        _end(world, {"hero": (L,), "orc": (M,)}, snap, index=_index(qualifier=False))
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


_BIGGER = dataclasses.replace(EXCEPTION.any_of[1], at_least=2)


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param(
            {"component": {"applies_when": dataclasses.replace(TRIGGER, negated=True)}},
            id="negated-trigger",
        ),
        pytest.param(
            {
                "component": {
                    "applies_when": dataclasses.replace(
                        TRIGGER, condition=ConditionKind.PRONE
                    )
                }
            },
            id="trigger-with-a-field",
        ),
        pytest.param(
            {
                "component": {
                    "applies_when": Applicability(kind=ApplicabilityKind.PHASE)
                }
            },
            id="another-trigger",
        ),
        pytest.param({"component": {"options": ("x",)}}, id="options"),
        pytest.param({"component": {"recurs": "each_turn"}}, id="recurs"),
        pytest.param(
            {
                "fact": {
                    "fact": dataclasses.replace(
                        PRONE, effect=ConditionEffectKind.IMMUNITY
                    )
                }
            },
            id="prone-immunity",
        ),
        pytest.param(
            {
                "fact": {
                    "fact": dataclasses.replace(
                        PRONE, condition=ConditionKind.RESTRAINED
                    )
                }
            },
            id="other-condition",
        ),
        pytest.param({"fact": {"option_key": "arm"}}, id="in-an-option"),
        pytest.param({"when": {"negated": False}}, id="exception-not-negated"),
        pytest.param({"when": {"any_of": EXCEPTION.any_of[:1]}}, id="tiny-only"),
        pytest.param({"when": {"any_of": EXCEPTION.any_of[1:]}}, id="larger-only"),
        pytest.param(
            {"when": {"any_of": (EXCEPTION.any_of[0], _BIGGER)}}, id="two-sizes-larger"
        ),
        pytest.param(
            {
                "when": {
                    "any_of": (
                        EXCEPTION.any_of[0],
                        dataclasses.replace(
                            EXCEPTION.any_of[1], relation=SizeRelation.SMALLER
                        ),
                    )
                }
            },
            id="smaller",
        ),
        pytest.param(
            {
                "when": {
                    "any_of": (
                        EXCEPTION.any_of[0],
                        dataclasses.replace(
                            EXCEPTION.any_of[1],
                            measured=ParticipantRole.COUNTERPART,
                            reference=ParticipantRole.SUBJECT,
                        ),
                    )
                }
            },
            id="operands-reversed",
        ),
        pytest.param(
            {"when": {"any_of": (*EXCEPTION.any_of, _BIGGER)}}, id="a-third-arm"
        ),
        pytest.param(
            {"when": {"kind": ApplicabilityKind.ANY_OF}}, id="not-a-size-comparison"
        ),
        pytest.param(
            {"when": {"condition": ConditionKind.PRONE}}, id="exception-with-a-field"
        ),
    ],
)
def test_any_other_clause_is_refused_as_incompatible(
    world: dict[str, Any], changes: dict[str, Any]
) -> None:
    snap = _map(_token("hero", side="party"), _token("orc"))
    with pytest.raises(AdjudicationRefusal) as caught:
        _end(world, {"hero": (M,), "orc": (M,)}, snap, index=_changed(**changes))
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert "orc" not in str(caught.value)


def test_the_two_arms_in_either_order_are_the_clause(world: dict[str, Any]) -> None:
    reordered = _changed(when={"any_of": EXCEPTION.any_of[::-1]})
    assert shared_space.read(reordered) == shared_space.read(_index())
    snap = _map(_token("hero", side="party"), _token("orc"))
    assert (
        _end(world, {"hero": (M,), "orc": (M,)}, snap, index=reordered).status == "owed"
    )


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param(
            {"component": {"supplied_by_override_id": "house"}}, id="component"
        ),
        pytest.param({"fact": {"supplied_by_override_id": "house"}}, id="fact"),
        pytest.param(
            {"qualifier": {"supplied_by_override_id": "house"}}, id="qualifier"
        ),
    ],
)
def test_an_override_is_refused_even_when_it_restates_the_clause(
    world: dict[str, Any], changes: dict[str, Any]
) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        shared_space.read(_changed(**changes))
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert "override" in str(caught.value)


def test_a_suppressed_fact_fails_the_clause(world: dict[str, Any]) -> None:
    # A suppression leaves no override marker; the exact clause catches it.
    suppressed = _changed(component={"facts": ()})
    with pytest.raises(AdjudicationRefusal) as caught:
        shared_space.read(suppressed)
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION


def test_no_component_at_all_refuses(world: dict[str, Any]) -> None:
    snap = _map(_token("hero", side="party"), _token("orc"))
    empty = AuthorityIndex(binding=None, records={})  # type: ignore[arg-type]
    with pytest.raises(AdjudicationRefusal) as caught:
        _end(world, {"hero": (M,), "orc": (M,)}, snap, index=empty)
    assert caught.value.kind is RefusalKind.MISSING_AUTHORITY


# -- several creatures, some not known: the answer never depends on order ------


_MIXED = {"hero": (M,), "cultist": (M, S), "orc": (M,), "imp": (T,)}


def _judge(world: dict[str, Any], *names: str, unread: tuple[str, ...] = ()) -> Any:
    snap = _map(_token("hero", side="party"), *(_token(n) for n in names))
    return _end(world, _MIXED, snap, unread=unread)


@pytest.mark.parametrize(
    "names",
    [("cultist", "orc"), ("orc", "cultist")],
    ids=["variable-first", "decisive-first"],
)
def test_a_decisive_creature_settles_prone_whatever_the_order(
    world: dict[str, Any], names: tuple[str, ...]
) -> None:
    got = _judge(world, *names)
    assert (got.status, got.prone) == ("owed", "applied")
    assert set(got.sharers) == {"cultist", "orc"}


@pytest.mark.parametrize(
    "names",
    [("lurker", "orc"), ("orc", "lurker")],
    ids=["unread-first", "decisive-first"],
)
def test_an_unread_creature_doesnt_stop_a_settled_prone(
    world: dict[str, Any], names: tuple[str, ...]
) -> None:
    got = _judge(world, *names, unread=("lurker",))
    assert got.status == "owed"


@pytest.mark.parametrize(
    ("names", "unread"),
    [
        pytest.param(("cultist",), (), id="variable-size-only"),
        pytest.param(("lurker",), ("lurker",), id="unread-only"),
        pytest.param(("cultist", "imp"), (), id="variable-then-exempt"),
        pytest.param(("imp", "cultist"), (), id="exempt-then-variable"),
        pytest.param(("imp", "lurker"), ("lurker",), id="exempt-and-unread"),
    ],
)
def test_uncertain_only_refuses_naming_no_creature(
    world: dict[str, Any], names: tuple[str, ...], unread: tuple[str, ...]
) -> None:
    with pytest.raises(AdjudicationRefusal) as caught:
        _judge(world, *names, unread=unread)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    assert not any(n in str(caught.value) for n in names)


def test_what_isnt_known_is_immaterial_where_it_cant_change_the_answer(
    world: dict[str, Any],
) -> None:
    # A Tiny subject is exempt against anyone, read or not.
    snap = _map(_token("hero", side="party"), _token("lurker"), _token("cultist"))
    got = _end(world, {"hero": (T,), "cultist": (M, S)}, snap, unread=("lurker",))
    assert got.status == "exempt"
    # A Large subject is larger than either printed size...
    cultist = _map(_token("hero", side="party"), _token("cultist"))
    assert _end(world, {"hero": (L,)}, cultist).status == "exempt"
    # ...but not than an unread creature, which may be Huge.
    with pytest.raises(AdjudicationRefusal):
        _end(world, {}, snap, unread=("lurker",))
    # An unknown subject size against a Medium creature: Tiny or Large is
    # exempt, Small or Medium is not, so it refuses.
    world["sizes"]["hero"] = ()
    with pytest.raises(AdjudicationRefusal):
        _end(world, {"lurker": (M,)}, snap)


# -- real state on the recorded releases --------------------------------------
#
# C30 is the explicit historical oracle file (negative control); C31 is the
# release real resolution selects and ``CERTIFIED_RELEASE`` names, as
# recorded, nothing altered in memory.

C30_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c30.json"


def c30_index() -> AuthorityIndex:
    from afterworlds.ingestion.mechanical.oracle import (
        COMMITTED_ORACLE_DIR,
        load_accepted_inputs,
    )
    from tests.services.dnd5e_state.builders import index_for

    return index_for(load_accepted_inputs(COMMITTED_ORACLE_DIR / C30_FILE))


def c31_index() -> AuthorityIndex:
    """The selected release: C31, the certified one."""
    from tests.services.dnd5e_state.builders import real_index

    selected = real_index()
    found = selected.component("play.combat", shared_space.COMPONENT)
    assert found is not None and found.applies_when == TRIGGER
    assert selected.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    return selected


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return {"c30": c30_index()}


@pytest.fixture(scope="module")
def c31() -> AuthorityIndex:
    return c31_index()


def _fighter(index: AuthorityIndex, **state: Any) -> Any:
    from tests.pipeline.rpg.test_ac1_contributor_comparison import _character

    made = _character({"cls": "classes.fighter", "level": 5, "species": "human"})
    updated = made.stored.state.model_copy(update=state)
    stored = dataclasses.replace(made.stored, state=updated)
    return dataclasses.replace(made, stored=stored, index=index)


def _beast(index: AuthorityIndex, template: str, hp: int = 11) -> Any:
    from tests.pipeline.rpg.test_weapon_attacks import _creature

    return dataclasses.replace(_creature(template, hp=hp), index=index)


def _real_end(subject: Any, *others: Any) -> shared_space.TurnEndSharing:
    names = [f"o{i}" for i in range(len(others))]
    snap = _map(_token("hero", side="party"), *(_token(n) for n in names))
    return shared_space.at_turn_end(
        subject, "hero", snap, dict(zip(names, others, strict=True))
    )


def test_real_c30_refuses(real: dict[str, Any]) -> None:
    c30 = real["c30"]
    found = c30.component("play.combat", "ending_in_occupied_space")
    assert found is not None and found.applies_when is None
    assert found.facts[0].qualifier is None
    # Superseded: a story still bound to C30 is refused on its projection,
    # before the untyped clause is reached.
    assert c30.binding.mechanical_projection_uuid != CERTIFIED_RELEASE[2]
    with pytest.raises(AdjudicationRefusal) as caught:
        _real_end(_fighter(c30), _beast(c30, "animals.wolf"))
    assert caught.value.kind is RefusalKind.INCOMPATIBLE_CERTIFICATION
    assert "47a65e5a" in caught.value.detail


def test_real_c31_reads_the_recorded_component(c31: AuthorityIndex) -> None:
    real_component = c31.component("play.combat", "ending_in_occupied_space")
    assert real_component is not None
    assert real_component.applies_when == TRIGGER
    binding = c31.binding
    assert shared_space.read(c31) == {
        "rule:play.combat/ending_in_occupied_space": component_schema_id(
            real_component
        ),
        "package_uuid": str(binding.package_uuid),
        "release_version": binding.release_version,
        "projection_uuid": str(binding.mechanical_projection_uuid),
        "override_set_uuid": str(binding.override_set_uuid),
    }


@pytest.mark.parametrize(
    ("size", "template", "status"),
    [
        pytest.param("medium", "animals.wolf", "owed", id="medium-hero-medium-wolf"),
        pytest.param("small", "animals.wolf", "owed", id="small-hero-medium-wolf"),
        pytest.param("medium", "animals.baboon", "exempt", id="medium-over-small"),
        pytest.param("small", "animals.baboon", "owed", id="small-with-small"),
        pytest.param("small", "animals.badger", "exempt", id="small-over-tiny"),
        pytest.param("tiny", "animals.allosaurus", "exempt", id="tiny-hero"),
        pytest.param("medium", "animals.allosaurus", "owed", id="under-large"),
    ],
)
def test_real_recorded_sizes(
    c31: AuthorityIndex, size: str, template: str, status: str
) -> None:
    hero = _fighter(c31, size=size)
    assert grapple.sizes_of(hero) == (CreatureSize(size),)
    got = _real_end(hero, _beast(c31, template))
    assert got.status == status
    if status == "owed":
        assert got.prone == "applied"
        assert got.effects[0].subject_id == hero.subject_id


def test_real_printed_medium_or_small_is_material_only_where_it_decides(
    c31: AuthorityIndex,
) -> None:
    assassin = _beast(c31, "monsters.assassin.assassin")
    assert set(grapple.sizes_of(assassin)) == {M, S}
    with pytest.raises(AdjudicationRefusal) as caught:
        _real_end(_fighter(c31), assassin)
    assert caught.value.kind is RefusalKind.MISSING_STATE
    # Beside a Medium wolf, in either order, Prone is settled.
    wolf = _beast(c31, "animals.wolf")
    assert _real_end(_fighter(c31), assassin, wolf).status == "owed"
    assert _real_end(_fighter(c31), wolf, assassin).status == "owed"


def test_real_dead_creature_and_dead_hero(c31: AuthorityIndex) -> None:
    corpse = _beast(c31, "animals.wolf", hp=0)  # a monster at 0 dies
    assert spatial_turn.body_state(corpse) == "dead"
    assert _real_end(_fighter(c31), corpse).status == "alone"
    death = _fighter(c31).stored.state.death_state
    dead = _fighter(c31, death_state=death.model_copy(update={"dead": True}))
    assert _real_end(dead, _beast(c31, "animals.wolf")).status == "dead"


def test_real_prone_immune_swarm_and_already_prone_hero(c31: AuthorityIndex) -> None:
    from afterworlds.models.dnd5e_state import ConditionInstance

    swarm = _beast(c31, "animals.swarm_of_rats")
    # The swarm ends its turn in a Medium hero's space: owed, but immune.
    snap = _map(_token("hero"), _token("o0", side="party"))
    got = shared_space.at_turn_end(swarm, "hero", snap, {"o0": _fighter(c31)})
    assert (got.status, got.prone, got.effects) == ("owed", "immune", ())
    prone = ConditionInstance(
        instance_id="p",
        condition=ConditionKind.PRONE,
        visibility="visible",  # type: ignore[arg-type]
    )
    hero = _fighter(c31, conditions=(prone,))
    got = _real_end(hero, _beast(c31, "animals.wolf"))
    assert (got.status, got.prone, got.effects) == ("owed", "already_prone", ())


def test_real_large_form_goliath_is_larger_than_a_medium_creature(
    c31: AuthorityIndex,
) -> None:
    from tests.pipeline.rpg.c28_pending import CANDIDATE

    if not CANDIDATE.exists():
        pytest.skip("the C28 candidate (review lane) is not here")
    from tests.pipeline.rpg.test_m2_species_active import _after, _resolve, _trait
    from tests.pipeline.rpg.test_m2_species_map import _large_goliath

    goliath = dataclasses.replace(_large_goliath(c31), index=c31)
    assert grapple.sizes_of(goliath) == (M,)
    assert _real_end(goliath, _beast(c31, "animals.wolf")).status == "owed"
    grow = _trait("large_form", space_for_size=True)
    grown = _after(goliath, _resolve(goliath, grow))
    assert grapple.sizes_of(grown) == (L,)
    assert _real_end(grown, _beast(c31, "animals.wolf")).status == "exempt"
    assert _real_end(grown, _beast(c31, "animals.allosaurus")).status == "owed"
    # Large Form ended by this same end: judged on what the end leaves.
    ended = _resolve(grown, _trait("large_form", "end")).sheet_effects
    assert species_size(_after(grown, type("R", (), {"sheet_effects": ended})))
    snap = _map(_token("hero", side="party"), _token("o0"))
    wolf = {"o0": _beast(c31, "animals.wolf")}
    got = shared_space.edge_end(
        grown, list(ended), "hero", snap, wolf, acting_id=grown.subject_id
    )
    assert got.status == "owed" and got.prone == "applied"
    assert shared_space.edge_end(grown, [], "hero", snap, wolf).status == "exempt"


def species_size(subject: Any) -> bool:
    from afterworlds.pipeline.rpg import species_traits

    return species_traits.size(subject) is None


def test_real_sharing_permission_is_not_prone_immunity(c31: AuthorityIndex) -> None:
    # Swarm: "can occupy another creature's space and vice versa". A Medium
    # hero in a Medium swarm's space: the general rule applies.
    swarm = _beast(c31, "animals.swarm_of_rats")
    assert grapple.sizes_of(swarm) == (M,)
    got = _real_end(_fighter(c31), swarm)
    assert (got.status, got.prone) == ("owed", "applied")


def test_real_already_prone_hero_isnt_held_by_a_printed_size(
    c31: AuthorityIndex,
) -> None:
    from afterworlds.models.dnd5e_state import ConditionInstance

    prone = ConditionInstance(
        instance_id="p",
        condition=ConditionKind.PRONE,
        visibility="visible",  # type: ignore[arg-type]
    )
    hero = _fighter(c31, conditions=(prone,))
    got = _real_end(hero, _beast(c31, "monsters.assassin.assassin"))
    assert (got.status, got.prone, got.effects) == ("unsettled", "already_prone", ())
