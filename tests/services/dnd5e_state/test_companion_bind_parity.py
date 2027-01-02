"""#231 M2 (OD-M2-1; classes lane F1, F2): a companion's bind does what hero
Accept does, and the GameMaster completes an already-bound companion's
stored sheet without replacing it.

* F2, Only One Base AC (``playing-the-game.md``): where a companion's base
  AC calculations differ, the GameMaster picks one at bind, the ordinary
  base among the options, whatever the proposed sheet records; the stored
  choice is the AC an attack reads.
* F1, Lay on Hands (``classes.md`` "Level 1: Lay On Hands"): a new Paladin
  companion's pool is recorded full from its typed rule, at any level.
* Completion (``companion_advance`` with ``completion``): a base AC, a
  missing fixed grant (Thieves' Cant) or an open choice (a class language),
  on the stored sheet, by compare-and-swap; nothing else moves, no pool is
  invented, and a stale, repeated or blocked request writes nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa

from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    HitPointGain,
    HitPoints,
)
from afterworlds.models.rpg import (
    CompanionAdvanceProposal,
    CompanionBindProposal,
    SubjectRef,
)
from afterworlds.persistence.orm.dnd5e_state import RpgCompanionCompletionORM
from afterworlds.pipeline.rpg import (
    armor_class_legality,
    defense,
    feature_options,
    fighting_style,
    grants,
    mastery_legality,
    proficiency_legality,
    recovery,
    sheet_legality,
)
from afterworlds.services import companions
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state.errors import (
    AffectedEventsPendingError,
    InvalidStateError,
    StaleRevisionError,
)
from afterworlds.services.dnd5e_state.holdings import (
    Holder,
    HolderKind,
    items_held_by,
)
from afterworlds.services.dnd5e_state.turn import load_turn_character
from tests.ingestion.mechanical import m2_owner_play as route
from tests.ingestion.mechanical import m2_owner_sheets as cast
from tests.services.dnd5e_state.builders import (
    legal_character,
    real_index,
    with_legal_grants,
)
from tests.services.dnd5e_state.conftest import (
    NOW,
    Table,
    add_unresolved_sequence,
    complete_sequence,
)
from tests.services.dnd5e_state.test_companion_bind import (
    _bind,
    _counts,
    _proposal,
    _story,
)
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1

Seeder = Callable[..., None]
BARBARIAN = "base_armor_class:unarmored_defense"
MONK = "base_armor_class:monk_unarmored_defense"
DEFAULT = "base_armor_class:default"


def sheet_of(cls: str, die: DieSize, level: int = 1) -> Dnd5eCharacterState:
    """A legal *cls* sheet at *level* (fixed Hit Points after level 1) with
    no spell entitlement recorded open (casting is M3)."""
    index = real_index()
    state = with_legal_grants(index, legal_character(index, cls, level, hit_die=die))
    gains = (LEVEL_1, *(HitPointGain(method="fixed"),) * (level - 1))
    state = state.model_copy(
        update={
            "hit_point_gains": gains,
            "spell_access": (),
            "experience_points": (0, 300)[level - 1],  # the level's minimum
        }
    )
    maximum, failures = sheet_legality.stated_maximum(index, state)
    assert maximum is not None, failures
    hp = HitPoints(current=maximum, maximum=maximum, temporary=0)
    return state.model_copy(update={"hit_points": hp})


def picks_for(state: Dnd5eCharacterState, *extra: str) -> tuple[str, ...]:
    """The GameMaster's first offered key for each open build choice, then
    *extra* (a base AC, chosen deliberately, never by list order)."""
    index = real_index()
    return (
        *(
            o.key
            for module in (mastery_legality, fighting_style, feature_options)
            for c in module.choices(index, state)
            if "only with" not in c.kind  # a Blessed Warrior's cantrips
            for o in c.options[: c.remaining]
        ),
        *extra,
    )


def _ac(table: Table, sheet: UUID) -> int:
    with table.factory() as s:
        return defense.armor_class(load_turn_character(s, sheet, now=NOW)).value


def _stored(table: Table, sheet: UUID) -> Any:
    with table.factory() as s:
        return character_service.read_character(s, sheet)


def _oska(table: Table, story: UUID, *picks: str) -> UUID:
    """The owner route's Oska (Orc Soldier Barbarian 1) bound by the route's
    own proposal with *picks*."""
    bind = route._bind(real_index(), "Oska", "B", ("greataxe",))["companion_bind"]
    proposal = CompanionBindProposal.model_validate({**bind, "picks": list(picks)})
    return _bind(table, story, proposal)


# ---------------------------------------------------------------------------
# F2: Only One Base AC at bind
# ---------------------------------------------------------------------------


def test_the_route_oska_is_asked_the_base_ac_and_reads_the_planned_13(
    table: Table, srd_content: Seeder
) -> None:
    """The sheet records the ordinary base (as Oska's did on the route), yet
    the bind asks, listing the ordinary base too; unasked nothing is
    written. The route's pick (the vector's Unarmored Defense) reads 13, the
    vector's planned AC; the GameMaster's ordinary base is legal and reads 11."""
    story, _ = _story(table, srd_content)
    assert cast.sheet("B").base_armor_class is not None  # recorded "default"
    before = _counts(table, story)
    with pytest.raises(companions.CompanionRefused) as refused:
        _oska(table, story)
    (asked,) = [p for p in refused.value.problems if "Only One Base AC" in p]
    assert asked.endswith(f"from: {DEFAULT}; {BARBARIAN}"), asked
    assert _counts(table, story) == before
    assert cast.bind_picks("B") == (BARBARIAN,)
    planned = cast.vector("B")["levels"][0]["expect"]["ac"]
    assert _ac(table, _oska(table, story, *cast.bind_picks("B"))) == planned == 13


def test_the_ordinary_base_is_a_legal_gamemaster_choice(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = _story(table, srd_content)
    assert _ac(table, _oska(table, story, DEFAULT)) == 11


@pytest.mark.parametrize(
    ("picks", "why"),
    [
        ((MONK,), "is not a base Armor Class choice offered"),
        ((BARBARIAN, DEFAULT), "pick one base Armor Class"),
        (("base_armor_class:plate",), "is not a base Armor Class choice offered"),
    ],
    ids=["another_class", "two", "unknown"],
)
def test_a_base_ac_pick_nothing_offers_is_refused(
    table: Table, srd_content: Seeder, picks: tuple[str, ...], why: str
) -> None:
    story, _ = _story(table, srd_content)
    before = _counts(table, story)
    with pytest.raises(companions.CompanionRefused, match=why):
        _oska(table, story, *picks)
    assert _counts(table, story) == before


def test_a_monk_reads_its_unarmored_defense_once_chosen(
    table: Table, srd_content: Seeder
) -> None:
    """10 + Dexterity + Wisdom modifiers, above the ordinary 10 + Dexterity."""
    story, _ = _story(table, srd_content)
    state = sheet_of("classes.monk", DieSize.D8)
    with pytest.raises(companions.CompanionRefused, match="Only One Base AC"):
        _bind(table, story, _proposal(sheet=state.model_dump(mode="json")))
    sheet = _bind(
        table,
        story,
        _proposal(sheet=state.model_dump(mode="json"), picks=picks_for(state, MONK)),
    )
    dex, wis = (
        (grants.ability_score(real_index(), state, a)[0] - 10) // 2
        for a in (AbilityScore.DEXTERITY, AbilityScore.WISDOM)
    )
    assert wis > 0 and _ac(table, sheet) == 10 + dex + wis


def test_an_armored_fighter_is_asked_nothing_and_a_base_pick_is_refused(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = _story(table, srd_content)
    with pytest.raises(companions.CompanionRefused, match="not a base Armor Class"):
        _bind(table, story, _proposal(picks=(*_proposal().picks, DEFAULT)))
    _bind(table, story, _proposal())


# ---------------------------------------------------------------------------
# F1: a new Paladin companion's Lay on Hands pool
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("level", [1, 2])
def test_a_new_paladin_companion_holds_a_full_pool(
    table: Table, srd_content: Seeder, level: int
) -> None:
    """Recorded from the typed rule (5 x Paladin level), nothing drawn,
    whatever level the companion is created at (creation is its
    provenance); the proposed sheet recorded none."""
    story, _ = _story(table, srd_content)
    state = sheet_of("classes.paladin", DieSize.D10, level)
    assert not any(
        c.counter_id == recovery.LAY_ON_HANDS_COUNTER for c in state.usage_counters
    )
    sheet = _bind(
        table,
        story,
        _proposal(sheet=state.model_dump(mode="json"), picks=picks_for(state)),
    )
    (pool,) = [
        c
        for c in _stored(table, sheet).state.usage_counters
        if c.counter_id == recovery.LAY_ON_HANDS_COUNTER
    ]
    assert (pool.maximum, pool.expended) == (5 * level, 0)


# ---------------------------------------------------------------------------
# Completing an already-bound companion's stored sheet
# ---------------------------------------------------------------------------


def _completion(sheet: UUID, *picks: str) -> CompanionAdvanceProposal:
    return CompanionAdvanceProposal(
        subject=SubjectRef(kind="character", subject_id=sheet),
        completion=True,
        picks=picks,
        reason="the sheet's open choices",
    )


def _complete(
    table: Table, story: UUID, proposal: Any, revision: int, turn: UUID | None = None
) -> Any:
    with table.factory() as s, s.begin():
        return companions.advance(
            s,
            story,
            proposal,
            expected_revision=revision,
            turn_id=turn or uuid4(),
            dice=None,
            now=NOW,
        )


def completions(table: Table, story: UUID) -> list[RpgCompanionCompletionORM]:
    """The story's completion evidence rows, in order (detached copies)."""
    with table.factory() as s:
        rows = s.scalars(
            sa.select(RpgCompanionCompletionORM)
            .where(RpgCompanionCompletionORM.story_id == str(story))
            .order_by(RpgCompanionCompletionORM.sequence)
        ).all()
        s.expunge_all()
    return list(rows)


def reconstructs(row: RpgCompanionCompletionORM, before: Any, after: Any) -> bool:
    """Whether *row*'s ``after`` over *before* gives *after*, and its
    ``before`` is what *before* held: the change is reconstructable."""
    was, now = before.model_dump(mode="json"), after.model_dump(mode="json")
    payload = row.payload
    return (
        all(was.get(k) == v for k, v in payload["before"].items())
        and {**was, **payload["after"]} == now
    )


def _legacy(table: Table, sheet: UUID, **update: Any) -> None:
    """The sheet as a bind before this fix stored it (the store, directly)."""
    with table.factory() as s, s.begin():
        stored = character_service.read_character(s, sheet)
        character_service.update_character(
            s,
            sheet,
            stored.state.model_copy(update=update),
            expected_revision=stored.revision,
            now=NOW,
        )


def _untouched(state: Any, *named: str) -> dict[str, Any]:
    """The whole state except the *named* fields a completion may change."""
    return state.model_dump(exclude=set(named))


def test_the_gamemaster_completes_a_bound_oskas_base_ac(
    table: Table, srd_content: Seeder
) -> None:
    """Oska bound on the ordinary base (as on the route before F2): the
    GameMaster's completion records Unarmored Defense on the same sheet, one
    revision on, with its resources, Hit Points, XP, holdings and
    registration untouched. The same completion again changes nothing and
    is refused; a stale revision and an unresolved roll write nothing."""
    story, _ = _story(table, srd_content)
    sheet = _oska(table, story, DEFAULT)
    _legacy(table, sheet, experience_points=120)
    before = _stored(table, sheet)
    with table.factory() as s:
        held = items_held_by(s, Holder(HolderKind.CHARACTER, sheet))
        offered = companions.completion_offers(real_index(), before.state)
    assert offered == {}  # a recorded choice is not open; the route may change it
    counts = _counts(table, story)
    with pytest.raises(StaleRevisionError):
        _complete(table, story, _completion(sheet, BARBARIAN), before.revision - 1)
    with table.factory() as s, s.begin():
        waiting = add_unresolved_sequence(s, story, sheet)
    with pytest.raises(AffectedEventsPendingError):
        _complete(table, story, _completion(sheet, BARBARIAN), before.revision)
    assert _stored(table, sheet) == before
    with table.factory() as s, s.begin():
        complete_sequence(s, waiting)
    assert completions(table, story) == []  # refusals leave no evidence
    turn = uuid4()
    lines = _complete(
        table, story, _completion(sheet, BARBARIAN), before.revision, turn
    )
    assert lines == ("base Armor Class: default -> unarmored_defense",)
    after = _stored(table, sheet)
    assert after.sheet_id == sheet and after.revision == before.revision + 1
    named = ("base_armor_class",)
    assert _untouched(after.state, *named) == _untouched(before.state, *named)
    assert _ac(table, sheet) == 13
    # No sheet, item, registration or level event added; one completion row.
    assert _counts(table, story) == counts
    with table.factory() as s:
        assert items_held_by(s, Holder(HolderKind.CHARACTER, sheet)) == held
    (row,) = completions(table, story)
    assert (row.story_id, row.sheet_id, row.turn_id, row.sheet_revision) == (
        str(story),
        str(sheet),
        str(turn),
        before.revision,
    )
    assert row.payload["picks"] == [BARBARIAN]
    assert row.payload["changes"] == list(lines)
    assert set(row.payload["after"]) == {"base_armor_class"}
    assert reconstructs(row, before.state, after.state)
    with pytest.raises(InvalidStateError, match="change nothing"):
        _complete(table, story, _completion(sheet, BARBARIAN), after.revision)
    assert _stored(table, sheet) == after
    assert len(completions(table, story)) == 1


def test_a_second_completion_in_the_same_turn_writes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    """One completion per companion per Turn: a second on the next revision
    in the same Turn is stale, and its transaction keeps neither the
    evidence nor the sheet change."""
    story, _ = _story(table, srd_content)
    sheet = _oska(table, story, DEFAULT)
    turn = uuid4()
    first = _stored(table, sheet)
    _complete(table, story, _completion(sheet, BARBARIAN), first.revision, turn)
    done = _stored(table, sheet)
    with pytest.raises(StaleRevisionError):
        _complete(table, story, _completion(sheet, DEFAULT), done.revision, turn)
    assert _stored(table, sheet) == done
    assert len(completions(table, story)) == 1


def test_a_recorded_base_ac_is_shown_as_optional_not_missing(
    table: Table, srd_content: Seeder
) -> None:
    """The GameMaster's private scene shows a recorded legal base AC with its
    legal alternatives, apart from what is missing; honored as recorded
    (the attack reads 11) until the GameMaster changes it. An unrecorded one
    is missing instead, never both."""
    story, _ = _story(table, srd_content)
    sheet = _oska(table, story, DEFAULT)
    state = _stored(table, sheet).state
    index = real_index()
    assert companions.completion_offers(index, state) == {}
    assert companions.recorded_choices(index, state) == {
        "base_armor_class": {"recorded": DEFAULT, "legal": [DEFAULT, BARBARIAN]}
    }
    assert _ac(table, sheet) == 11
    _legacy(table, sheet, base_armor_class=None)
    unrecorded = _stored(table, sheet).state
    assert companions.recorded_choices(index, unrecorded) == {}
    assert "base_armor_class" in companions.completion_offers(index, unrecorded)


def test_an_unchosen_base_ac_is_listed_for_the_gamemaster(
    table: Table, srd_content: Seeder
) -> None:
    """A stored sheet recording no choice, where the calculations differ,
    lists it (an attack would refuse); completed, it is no longer listed."""
    story, _ = _story(table, srd_content)
    sheet = _oska(table, story, DEFAULT)
    _legacy(table, sheet, base_armor_class=None)
    state = _stored(table, sheet).state
    offered = companions.completion_offers(real_index(), state)
    assert offered == {"base_armor_class": [DEFAULT, BARBARIAN]}
    _complete(
        table, story, _completion(sheet, BARBARIAN), _stored(table, sheet).revision
    )
    done = _stored(table, sheet).state
    assert companions.completion_offers(real_index(), done) == {}
    assert armor_class_legality.failures(real_index(), done) == ()


@pytest.mark.parametrize(
    ("picks", "why"),
    [
        ((MONK,), "not a base Armor Class choice offered"),
        ((BARBARIAN, DEFAULT), "pick one base Armor Class"),
        ((BARBARIAN, BARBARIAN), "named twice"),
        (("anything:else",), ""),
    ],
    ids=["another_class", "two", "repeated", "unknown"],
)
def test_a_completion_nothing_offers_is_refused(
    table: Table, srd_content: Seeder, picks: tuple[str, ...], why: str
) -> None:
    story, _ = _story(table, srd_content)
    sheet = _oska(table, story, DEFAULT)
    before = _stored(table, sheet)
    with table.factory() as s:
        problems = companions.advance_problems(
            s, story, _completion(sheet, *picks), now=NOW
        )
    assert problems and why in " ".join(problems), problems
    assert _stored(table, sheet) == before


def test_the_hero_is_not_completed_by_the_companion_route(
    table: Table, srd_content: Seeder
) -> None:
    story, hero = _story(table, srd_content)
    with table.factory() as s:
        problems = companions.advance_problems(
            s, story, _completion(hero, DEFAULT), now=NOW
        )
    assert problems == [companions.NOT_A_COMPANION]


def test_a_completion_is_not_a_level() -> None:
    subject = SubjectRef(kind="character", subject_id=UUID(int=2))
    with pytest.raises(ValueError, match="gains no level"):
        CompanionAdvanceProposal(
            subject=subject,
            completion=True,
            class_record_key="classes.barbarian",
            picks=(BARBARIAN,),
            reason="r",
        )
    with pytest.raises(ValueError, match="names what it completes"):
        CompanionAdvanceProposal(subject=subject, completion=True, reason="r")
    with pytest.raises(ValueError, match="names class_record_key"):
        CompanionAdvanceProposal(subject=subject, reason="r")


def test_a_legacy_paladin_pool_is_never_invented(
    table: Table, srd_content: Seeder
) -> None:
    """A Paladin bound before F1 has no recorded pool and an unknown spend:
    nothing offers one to complete, so it stays unrecorded (a Long Rest
    records it, ``recovery.unrecorded_pool``)."""
    story, _ = _story(table, srd_content)
    state = sheet_of("classes.paladin", DieSize.D10)
    sheet = _bind(
        table,
        story,
        _proposal(sheet=state.model_dump(mode="json"), picks=picks_for(state)),
    )
    bound = _stored(table, sheet).state
    _legacy(
        table,
        sheet,
        usage_counters=tuple(
            c
            for c in bound.usage_counters
            if c.counter_id != recovery.LAY_ON_HANDS_COUNTER
        ),
    )
    legacy = _stored(table, sheet)
    assert companions.completion_offers(real_index(), legacy.state) == {}
    with table.factory() as s:
        problems = companions.advance_problems(
            s, story, _completion(sheet, DEFAULT), now=NOW
        )
    assert problems
    assert _stored(table, sheet) == legacy


@pytest.mark.parametrize(
    ("cls", "level", "source"),
    [
        ("classes.rogue", 1, "classes.rogue.thieves_cant"),
        ("classes.ranger", 2, "classes.ranger.deft_explorer"),
    ],
)
def test_a_legacy_companion_completes_its_class_languages(
    table: Table, srd_content: Seeder, cls: str, level: int, source: str
) -> None:
    """A companion bound before its binding's class languages were judged
    (Thieves' Cant and its pick; Deft Explorer's two) lists them; the
    GameMaster's completion records exactly those, sourced to the feature,
    on the same sheet, with nothing replayed or reset."""
    story, _ = _story(table, srd_content)
    state = sheet_of(cls, DieSize.D8 if cls == "classes.rogue" else DieSize.D10, level)
    sheet = _bind(
        table,
        story,
        _proposal(sheet=state.model_dump(mode="json"), picks=picks_for(state)),
    )
    bound = _stored(table, sheet).state
    languages = tuple(bound.languages or ())
    assert any(g.source.record_key == source for g in languages)
    _legacy(
        table,
        sheet,
        languages=tuple(g for g in languages if g.source.record_key != source),
    )
    legacy = _stored(table, sheet)
    index = real_index()
    offered = companions.completion_offers(index, legacy.state)
    fixed = offered.get("missing_grants", [])
    chosen = [
        c["options"][: c["remaining"]]
        for c in offered.get("choices", [])
        if c["choice"] == source
    ]
    assert chosen, offered
    picks = (*fixed, *(k for keys in chosen for k in keys))
    lines = _complete(table, story, _completion(sheet, *picks), legacy.revision)
    assert lines and all("language" in line for line in lines), lines
    after = _stored(table, sheet)
    assert after.revision == legacy.revision + 1
    named = ("languages",)
    assert _untouched(after.state, *named) == _untouched(legacy.state, *named)
    assert proficiency_legality.open_choices(index, after.state) == ()
    assert proficiency_legality.grant_failures(index, after.state) == ()
    assert companions.completion_offers(index, after.state) == {}
