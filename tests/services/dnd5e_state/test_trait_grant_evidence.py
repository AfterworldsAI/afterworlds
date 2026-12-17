"""CRD Issue 15d AC2 -- the evidence behind a recorded Speed or resistance.

Three gaps closed on the selected binding (C24):

* *Invented from a held source that types none.* C22 typed every standing
  Speed and Resistance a species, class feature or feat gives, so on a
  binding that types the family a recorded entry citing a held source with
  none is invented -- also where an applied override stripped the source's
  grant. C21 and earlier type none at all and stay unjudged.
* *An unmade origin choice.* Draconic Ancestry, Elven Lineage and Fiendish
  Legacy decide the species' typed resistance or Speed. A sheet recording
  none is named (setup refused, review shown, play held) and the player
  picks a value through the sheet's repair; the grants it determines are
  added and an entry only the pick makes wrong is removed, both previewed.
* *A level previewed against the whole revision gate*, before any die or
  stored request, so a gain is never refused after its die is cast.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import (
    DamageResponseGrantFact,
    DamageResponseKind,
    DamageType,
    MovementMode,
    SpeedGrantFact,
)
from afterworlds.models.dnd5e_state import (
    DamageResponseGrant,
    Dnd5eCharacterState,
    GrantSource,
    SpeedGrant,
    VocabularyChoice,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.rpg import defense, spatial_turn
from afterworlds.pipeline.rpg import trait_legality as tl
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import (
    FailureCode,
    InvalidStateError,
    StateFailure,
)
from tests.pipeline.rpg.test_c22_grant_runtime import _sheet
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import with_legal_grants
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_primal_knowledge_exchange import human_barbarian
from tests.services.dnd5e_state.test_sheet_advancement import (
    advance,
    events,
    set_dice,
    with_xp,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import (
    LEVEL_1,
    candidate_problems,
    fighter,
    refused,
    seeded,
    stored,
)
from tests.services.dnd5e_state.test_trait_legality import _as, _with, c21_index

Seeder = Callable[..., None]
DRAGONBORN = "character_origins.dragonborn"
ELF = "character_origins.elf"
TIEFLING = "character_origins.tiefling"
#: Each origin choice a typed species grant keys on: species, vocabulary.
ORIGINS = {
    DRAGONBORN: "draconic_ancestor",
    ELF: "elven_lineage",
    TIEFLING: "fiendish_legacy",
}


def _index() -> AuthorityIndex:
    return selected_index()


def _fire(record: str, component: str | None) -> DamageResponseGrant:
    return DamageResponseGrant(
        damage_type=DamageType.FIRE,
        response=DamageResponseKind.RESISTANCE,
        source=GrantSource(record_key=record, component_key=component),
    )


def _unchosen(species: str) -> Dnd5eCharacterState:
    """A Barbarian of *species* that records its walk Speed (30, cited to
    the species) and no origin choice."""
    return _as(human_barbarian(), species)


def _determined(species: str, value: str) -> list[DamageResponseGrant | SpeedGrant]:
    """What the species' typed grants keyed to *value* give, read from the
    bound package (the alternatives are the package's, not this test's)."""
    out: list[DamageResponseGrant | SpeedGrant] = []
    record = _index().record(species)
    assert record is not None
    for c in record.components:
        for f in c.facts:
            fact = f.fact
            chosen = getattr(fact, "chosen", None)
            if chosen is None or chosen.option != value:
                continue
            source = GrantSource(record_key=species, component_key=c.semantic_key)
            if isinstance(fact, DamageResponseGrantFact):
                assert fact.damage_type is not None
                out.append(
                    DamageResponseGrant(
                        damage_type=fact.damage_type,
                        response=fact.response,
                        source=source,
                    )
                )
            elif isinstance(fact, SpeedGrantFact):
                assert fact.feet is not None
                out.append(SpeedGrant(mode=fact.mode, feet=fact.feet, source=source))
    return out


# ---------------------------------------------------------------------------
# Invented: a held source that types none of the kind
# ---------------------------------------------------------------------------


def test_a_held_source_typing_no_grant_of_the_kind_is_invented() -> None:
    index = _index()
    human = human_barbarian()
    for source in (("character_origins.human", "speed"), ("classes.barbarian", None)):
        entry = _fire(*source)
        state = _with(human, damage_responses=(entry,))
        (failure,) = tl.failures(index, state)
        assert (failure.code, failure.path) == (
            FailureCode.INCONSISTENT,
            "damage_responses",
        )
        assert failure.detail.endswith("it grants none under this binding")
        assert [f.grant for f in tl.findings(index, state)] == [entry]
        assert tl.failures(c21_index(), state) == ()  # C21 types none: unjudged
    (walk,) = human.speeds or ()
    swim = SpeedGrant(
        mode=MovementMode.SWIM,
        feet=30,
        source=GrantSource(record_key="classes.barbarian", component_key=None),
    )
    (failure,) = tl.failures(index, _with(human, speeds=(swim,)))
    assert failure.detail.startswith("swim Speed 30 ft. from classes.barbarian/-")
    assert failure.detail.endswith("it grants none under this binding")
    # Its legal alternative, the species' own walk Speed, stands.
    assert tl.failures(index, human) == () and walk.source.record_key.endswith("human")


def test_the_invented_check_is_what_finds_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """Controlled negative: with the check bypassed the entry passes."""
    state = _with(
        human_barbarian(), damage_responses=(_fire("classes.barbarian", None),)
    )
    assert tl.failures(_index(), state)
    monkeypatch.setattr(tl, "_types_none", lambda *_: None)
    assert tl.failures(_index(), state) == ()


def _stripped(index: AuthorityIndex, record: str) -> AuthorityIndex:
    """*index* as an applied override would leave it with *record*'s typed
    damage response grants removed."""
    found = index.records[record]
    components = tuple(
        dataclasses.replace(
            c,
            facts=tuple(
                f for f in c.facts if not isinstance(f.fact, DamageResponseGrantFact)
            ),
        )
        for c in found.components
    )
    return dataclasses.replace(
        index,
        records={
            **index.records,
            record: dataclasses.replace(found, components=components),
        },
        overridden=index.overridden | {record},
    )


def test_an_override_stripping_a_grant_leaves_the_recorded_entry_invented() -> None:
    """The effective authority grants the Dwarf no Poison Resistance: the
    recorded entry is named (the override said so), and nothing is owed."""
    index = _index()
    poison = DamageResponseGrant(
        damage_type=DamageType.POISON,
        response=DamageResponseKind.RESISTANCE,
        source=GrantSource(
            record_key="character_origins.dwarf", component_key="dwarven_resilience"
        ),
    )
    dwarf = _as(human_barbarian(), "character_origins.dwarf")
    recorded = _with(dwarf, damage_responses=(poison,))
    assert tl.failures(index, recorded) == ()  # as accepted, it stands
    stripped = _stripped(index, "character_origins.dwarf")
    (failure,) = tl.failures(stripped, recorded)
    assert failure.detail.endswith(
        "it grants none under this binding (an applied override changed it)"
    )
    assert tl.failures(stripped, dwarf) == ()  # not owed either


# ---------------------------------------------------------------------------
# An unmade origin choice
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("species", sorted(ORIGINS))
def test_an_unmade_origin_choice_is_named_on_the_field_it_decides(
    species: str,
) -> None:
    index = _index()
    state = _unchosen(species)
    (failure,) = tl.failures(index, state)
    field = "speeds" if species == ELF else "damage_responses"
    assert (failure.code, failure.path) == (FailureCode.MISSING_STATE, field)
    assert "choice that decides this character's" in failure.detail
    (offer,) = tl.origin_choices(index, state)
    assert offer.vocabulary == ORIGINS[species]
    assert offer.source.record_key == species
    assert len(offer.values) >= 3
    # A sheet that has made it is not asked again.
    for value in offer.values:
        made, _ = tl.repaired(
            index, tl.chosen(index, state, (_key(species, value),))[0]
        )
        assert tl.origin_choices(index, made) == ()


def test_species_with_no_choice_keyed_grant_are_not_asked() -> None:
    """Gnomish Lineage and Giant Ancestry decide no typed Speed or
    resistance: nothing is owed for them here."""
    for species in ("character_origins.gnome", "character_origins.goliath"):
        state = _unchosen(species)
        assert tl.origin_choices(_index(), state) == ()
        assert all(
            f.code is not FailureCode.MISSING_STATE
            for f in tl.failures(_index(), state)
        )


def _key(species: str, value: str) -> str:
    return tl.choice_key(ORIGINS[species], value)


def _alternatives() -> list[tuple[str, str]]:
    from afterworlds.models.dnd5e_state import VOCABULARIES

    return [(s, v.value) for s, name in ORIGINS.items() for v in VOCABULARIES[name]]


@pytest.mark.parametrize(("species", "value"), _alternatives())
def test_every_alternative_is_accepted_and_a_siblings_grant_replaced(
    species: str, value: str
) -> None:
    """Each value the vocabulary admits: picking it records the choice, adds
    exactly the grants the package keys to it, and removes a recorded grant
    another value would have given (listed). The result is legal."""
    index = _index()
    state = _unchosen(species)
    others = [
        g
        for v in tl.origin_choices(index, state)[0].values
        if v != value
        for g in _determined(species, v)
        if g not in _determined(species, value)
    ]
    sibling = others[0] if others else None
    if isinstance(sibling, DamageResponseGrant):
        state = _with(state, damage_responses=(sibling,))
    elif isinstance(sibling, SpeedGrant):
        state = state.model_copy(update={"speeds": (sibling,)})
    picked, changes = tl.chosen(index, state, (_key(species, value),))
    after, added = tl.repaired(index, picked)
    assert tl.failures(index, after) == ()
    recorded = [*(after.speeds or ()), *(after.damage_responses or ())]
    for grant in _determined(species, value):
        assert grant in recorded
    assert sibling is None or sibling not in recorded
    if sibling is not None:
        assert any(c.endswith("removed: the choice replaces it") for c in changes)
    assert any(
        isinstance(s, VocabularyChoice) and s.value == value
        for c in after.choices or ()
        for s in c.selected
    )
    assert all(a.endswith(" added") for a in added)


def test_a_pick_not_offered_or_two_picks_for_one_choice_are_refused() -> None:
    index = _index()
    state = _unchosen(DRAGONBORN)
    for keys in (
        (tl.choice_key("draconic_ancestor", "purple"),),
        (tl.choice_key("elven_lineage", "wood_elf"),),  # not this species'
        (_key(DRAGONBORN, "red"), _key(DRAGONBORN, "blue")),
    ):
        with pytest.raises(InvalidStateError):
            tl.chosen(index, state, keys)
    made = tl.chosen(index, state, (_key(DRAGONBORN, "red"),))[0]
    with pytest.raises(InvalidStateError):  # nothing left to choose
        tl.chosen(index, made, (_key(DRAGONBORN, "blue"),))


def test_the_unmade_choice_check_is_what_finds_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: bypassed, a Dragonborn recording any resistance
    with no ancestry passes unnamed."""
    state = _with(
        _unchosen(DRAGONBORN),
        damage_responses=(_fire(DRAGONBORN, "damage_resistance"),),
    )
    assert tl.failures(_index(), state)
    monkeypatch.setattr(tl, "_unchosen_faults", lambda *_: [])
    assert tl.failures(_index(), state) == ()


# ---------------------------------------------------------------------------
# Play: held before the pick, executed after it
# ---------------------------------------------------------------------------


def _picked(character_state: Dnd5eCharacterState, key: str) -> Dnd5eCharacterState:
    state, _, changes, _ = rpg_sheet._full_repair(
        _index(), character_state, None, choose=(key,)
    )
    assert changes
    return state


def _without_lineage(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """The builders' Elf with its Elven Lineage value dropped (its other pick,
    the spellcasting ability, kept)."""
    return state.model_copy(
        update={
            "choices": tuple(
                c.model_copy(
                    update={
                        "selected": tuple(
                            s
                            for s in c.selected
                            if not (
                                isinstance(s, VocabularyChoice)
                                and s.vocabulary == "elven_lineage"
                            )
                        )
                    }
                )
                for c in state.choices or ()
            )
        }
    )


def test_an_elf_with_no_lineage_cannot_move_until_it_picks_one() -> None:
    elf = _sheet("classes.wizard", 3)
    unpicked = _without_lineage(elf.stored.state)
    held = srd_character(unpicked, index=_index())
    priced = spatial_turn.price_character(held)
    assert priced is not None and priced[0].held == spatial_turn.SPEED_UNVALIDATED
    wood = _picked(unpicked, tl.choice_key("elven_lineage", "wood_elf"))
    assert [s.feet for s in wood.speeds or ()] == [35]
    priced = spatial_turn.price_character(srd_character(wood, index=_index()))
    assert priced is not None and priced[0].held is None
    assert priced[0].walk_ft == 35


def test_a_dragonborn_resists_fire_only_once_its_ancestry_is_recorded() -> None:
    unpicked = _sheet("classes.wizard", 3, species="dragonborn", choices=())
    with pytest.raises(AdjudicationRefusal, match="records no choice"):
        defense.damage_responses(unpicked, DamageType.FIRE)
    red = _picked(unpicked.stored.state, _key(DRAGONBORN, "red"))
    picked = srd_character(red, index=_index())
    assert defense.damage_responses(picked, DamageType.FIRE) == (
        DamageResponseKind.RESISTANCE,
    )
    assert defense.damage_responses(picked, DamageType.COLD) == ()


# ---------------------------------------------------------------------------
# Through setup and the sheet's own repair route (real database)
# ---------------------------------------------------------------------------


def _as_species(state: Dnd5eCharacterState, species: str) -> Dnd5eCharacterState:
    """*state* (an Elf of the builders) as *species*: nothing of the Elf's
    kept, no origin choice, and the proficiency cohort its sources state."""
    moved = _as(state, species).model_copy(
        update={
            "senses": (),
            "languages": tuple(
                g for g in state.languages or () if g.source.record_key != ELF
            ),
        }
    )
    return with_legal_grants(_index(), moved)


def test_setup_refuses_an_unmade_ancestry_and_accepts_each_made_one(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    unpicked = _as_species(fighter((LEVEL_1,), 11), DRAGONBORN)
    (problem,) = candidate_problems(table, unpicked)
    assert problem.startswith("missing_state at damage_responses")
    for value in ("red", "silver"):
        made, _ = tl.repaired(
            _index(), tl.chosen(_index(), unpicked, (_key(DRAGONBORN, value),))[0]
        )
        assert candidate_problems(table, made) == []
    invented = _with(
        tl.repaired(
            _index(), tl.chosen(_index(), unpicked, (_key(DRAGONBORN, "red"),))[0]
        )[0],
        damage_responses=(_fire("classes.fighter", None),),
    )
    (problem,) = candidate_problems(table, invented)
    assert problem.startswith("inconsistent at damage_responses")


def _request(revision: int, confirm: bool, choose: list[str]) -> RpgSheetRepairRequest:
    return RpgSheetRepairRequest(
        expected_sheet_revision=revision, choose=choose, confirm=confirm
    )


def test_an_existing_dragonborn_picks_its_ancestry_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    """Shown the problem and the choice; a preview and every refusal write
    nothing; the confirmed pick stores the choice and the resistance it
    determines, reloads, and leaves nothing to repair."""
    unpicked = _as_species(fighter((LEVEL_1,), 11), DRAGONBORN)
    story, sheet = in_story(table, srd_content, unpicked)
    stored = reloaded(table, sheet)
    view = seam.read_sheet_view(table.factory, story)
    assert [(p.code, p.path) for p in view.grant_problems] == [
        ("missing_state", "damage_responses")
    ]
    (offer,) = [c for c in view.grant_choices if c.kind == "draconic ancestor"]
    assert offer.remaining == 1 and offer.source == f"{DRAGONBORN}/draconic_ancestry"
    keys = {o.key for o in offer.options}
    red = _key(DRAGONBORN, "red")
    assert red in keys and len(keys) == 10

    preview = seam.run_sheet_repair(table.factory, story, _request(1, False, [red]))
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        f"draconic ancestor red chosen at {DRAGONBORN}/draconic_ancestry",
        f"resistance to fire damage from {DRAGONBORN}/damage_resistance added",
    ]
    assert reloaded(table, sheet) == stored
    for bad in (
        [tl.choice_key("draconic_ancestor", "purple")],
        [red, _key(DRAGONBORN, "blue")],
    ):
        with pytest.raises(ApiErrorResponse) as caught:
            seam.run_sheet_repair(table.factory, story, _request(1, True, bad))
        assert caught.value.status_code == 422
        assert reloaded(table, sheet) == stored
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_repair(table.factory, story, _request(7, True, [red]))
    assert caught.value.status_code == 409
    assert reloaded(table, sheet) == stored

    done = seam.run_sheet_repair(table.factory, story, _request(1, True, [red]))
    assert done.sheet_revision == 2 and done.grant_problems == []
    assert not [c for c in done.grant_choices if c.kind == "draconic ancestor"]
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert after.damage_responses == (_fire(DRAGONBORN, "damage_resistance"),)
    assert tl.failures(_index(), after) == ()
    # The same request again is stale, and applies nothing twice.
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_repair(table.factory, story, _request(1, True, [red]))
    assert caught.value.status_code == 409
    assert reloaded(table, sheet) == (2, after)


def test_a_recorded_resistance_the_pick_replaces_is_removed_in_the_same_repair(
    table: Table, srd_content: Seeder
) -> None:
    """A stored Dragonborn recording Cold Resistance and no ancestry picks
    Red: the preview lists the removal and the addition, and confirming
    writes exactly those (with the choice) and nothing else."""
    cold = _fire(DRAGONBORN, "damage_resistance").model_copy(
        update={"damage_type": DamageType.COLD}
    )
    unpicked = _with(
        _as_species(fighter((LEVEL_1,), 11), DRAGONBORN), damage_responses=(cold,)
    )
    story, sheet = in_story(table, srd_content, unpicked)
    red = _key(DRAGONBORN, "red")
    preview = seam.run_sheet_repair(table.factory, story, _request(1, False, [red]))
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        f"draconic ancestor red chosen at {DRAGONBORN}/draconic_ancestry",
        f"resistance to cold damage from {DRAGONBORN}/damage_resistance removed: "
        "the choice replaces it",
        f"resistance to fire damage from {DRAGONBORN}/damage_resistance added",
    ]
    assert reloaded(table, sheet) == (1, unpicked)
    seam.run_sheet_repair(table.factory, story, _request(1, True, [red]))
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert after.damage_responses == (_fire(DRAGONBORN, "damage_resistance"),)
    changed = {
        k
        for k in Dnd5eCharacterState.model_fields
        if getattr(after, k) != getattr(unpicked, k)
    }
    assert changed == {"choices", "damage_responses"}


def test_a_revision_adding_either_new_fault_is_refused_unwritten(
    table: Table, srd_content: Seeder
) -> None:
    """The gate every write path uses (an XP award, a level, a repair):
    adding an invented entry, or dropping a recorded lineage, is refused and
    the stored sheet is unchanged."""
    legal = fighter((LEVEL_1,), 11)
    sheet = stored(table, srd_content, legal)
    for proposed in (
        _with(legal, damage_responses=(_fire("classes.fighter", None),)),
        _without_lineage(legal),
    ):
        caught = refused(table, sheet, proposed)
        assert [f.path for f in caught.failures] in (
            ["damage_responses"],
            ["speeds"],
        )
        assert reloaded(table, sheet) == (1, legal)


def test_an_existing_elf_without_a_lineage_still_gains_a_level(
    table: Table, srd_content: Seeder
) -> None:
    """A sheet stored before the check is never refused for what it was:
    the unmade choice stays named, and nothing is chosen for the player."""
    unpicked = with_xp(_without_lineage(fighter((LEVEL_1,), 11)), 300)
    story, sheet = in_story(table, srd_content, unpicked)
    advance(table, story)
    revision, after = reloaded(table, sheet)
    assert revision == 2 and after.choices == unpicked.choices
    view = seam.read_sheet_view(table.factory, story)
    assert ("missing_state", "speeds") in [
        (p.code, p.path) for p in view.grant_problems
    ]


# ---------------------------------------------------------------------------
# A level is judged by the whole revision gate before any die
# ---------------------------------------------------------------------------


def test_a_level_the_gate_refuses_is_refused_before_any_die_or_request(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Controlled: a trait fault the gain itself would add (the trait half,
    which the preview used to skip). The fixed preview, a server die and a
    player's die request are all refused with nothing written; unpatched,
    the same story gains the level."""
    legal = with_xp(fighter((LEVEL_1,), 11), 300)
    story, sheet = in_story(table, srd_content, legal)
    fault = StateFailure(FailureCode.INCONSISTENT, "speeds", "a gained fault")

    def gained_fault(
        index: AuthorityIndex,
        stored: Dnd5eCharacterState,
        proposed: Dnd5eCharacterState,
    ) -> tuple[StateFailure, ...]:
        more = len(proposed.level_history or ()) > len(stored.level_history or ())
        return (fault,) if more else ()

    monkeypatch.setattr(tl, "revision_failures", gained_fault)
    for method, confirm in (("fixed", False), ("rolled", False), ("rolled", True)):
        with pytest.raises(InvalidStateError) as caught:
            advance(table, story, method=method, confirm=confirm)
        assert caught.value.failures == (fault,)
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    with pytest.raises(InvalidStateError):
        advance(table, story, method="rolled", confirm=True)
    assert events(table, story) == []
    assert reloaded(table, sheet) == (1, legal)
    monkeypatch.undo()
    set_dice(table, story, DiceHandling.AI_ROLLS)
    advance(table, story)
    assert reloaded(table, sheet)[0] == 2
