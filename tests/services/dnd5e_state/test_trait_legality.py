"""CRD Issue 15d AC2 -- recorded Speeds and damage responses.

What the sheet's records and the bound authority settle without a value
table (``trait_legality``): an entry citing a source the character does not
hold; a standing entry from an effect that only applies while active (Rage's
resistances, typed with a duration: Owner ruling Q1); two different Speeds
of one movement mode (Q2). Setup shows them, a revision may not add them, a
sheet stored with them still gains a level, and only the player removes them
through the sheet's repair -- nothing is deleted for them (Q4: an entry may
lack only its evidence).

Values and omissions read C22's typed grants, proved on recorded C22 pinned
by file (:func:`c22_index`) and through the store on the seeded release; C21
types none (values and omissions unjudged, as pinned here).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from functools import lru_cache

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.representation import (
    DamageResponseKind,
    DamageType,
    MovementMode,
)
from afterworlds.models.dnd5e_state import (
    DamageResponseGrant,
    Dnd5eCharacterState,
    GrantSource,
    OriginSelection,
    SpeedGrant,
    VocabularyChoice,
)
from afterworlds.pipeline.rpg import trait_legality as tl
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import (
    index_for,
    legal_character,
    with_legal_grants,
)
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_primal_knowledge_exchange import human_barbarian
from tests.services.dnd5e_state.test_sheet_advancement import advance, with_xp
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import (
    LEVEL_1,
    candidate_problems,
    fighter,
    refused,
    revise,
    seeded,
    stored,
)

Seeder = Callable[..., None]
RAGE = GrantSource(
    record_key="classes.barbarian.rage", component_key="damage_resistance"
)
DWARF = GrantSource(record_key="character_origins.dwarf", component_key="speed")
HUMAN = GrantSource(record_key="character_origins.human", component_key="speed")
RAGING = DamageResponseGrant(
    damage_type=DamageType.BLUDGEONING,
    response=DamageResponseKind.RESISTANCE,
    source=RAGE,
)
DWARF_WALK = SpeedGrant(mode=MovementMode.WALK, feet=30, source=DWARF)


def _with(
    state: Dnd5eCharacterState, **extra: tuple[object, ...]
) -> Dnd5eCharacterState:
    return state.model_copy(
        update={k: (*(getattr(state, k) or ()), *v) for k, v in extra.items()}
    )


def _paths(state: Dnd5eCharacterState) -> list[str]:
    return [f.path for f in tl.failures(selected_index(), state)]


@pytest.mark.parametrize("level", [1, 3])
@pytest.mark.parametrize(
    "name",
    ["barbarian", "druid", "fighter", "monk", "ranger", "rogue", "wizard"],
)
def test_the_builders_characters_record_nothing_wrong(name: str, level: int) -> None:
    assert _paths(legal_character(selected_index(), f"classes.{name}", level)) == []


def test_a_source_not_held_is_named() -> None:
    (failure,) = tl.failures(
        selected_index(), _with(human_barbarian(), speeds=(DWARF_WALK,))
    )
    assert (failure.code, failure.path) == (FailureCode.INCONSISTENT, "speeds")
    assert "cites character_origins.dwarf/speed, which this character" in failure.detail
    # A Fighter holds no Rage at all.
    assert _paths(_with(fighter((LEVEL_1,), 11), damage_responses=(RAGING,))) == [
        "damage_responses"
    ]


def test_a_rage_resistance_is_never_standing() -> None:
    """Held, but Rage types its duration: play applies it while raging."""
    (failure,) = tl.failures(
        selected_index(), _with(human_barbarian(), damage_responses=(RAGING,))
    )
    assert failure.path == "damage_responses"
    assert "applies only while that effect is active" in failure.detail


def test_one_speed_per_mode() -> None:
    """On C21, which types no Speed value, so only the conflict speaks."""
    index = c21_index()
    faster = SpeedGrant(mode=MovementMode.WALK, feet=35, source=HUMAN)
    conflicting = _with(human_barbarian(), speeds=(faster,))
    (failure,) = tl.failures(index, conflicting)
    assert "different walk Speeds" in failure.detail
    # Both entries are offered; the player says which stands.
    assert [f.grant.feet for f in tl.findings(index, conflicting)] == [30, 35]
    # The same Speed twice is no conflict, nor is another mode.
    same = SpeedGrant(mode=MovementMode.WALK, feet=30, source=HUMAN)
    climb = SpeedGrant(mode=MovementMode.CLIMB, feet=35, source=HUMAN)
    assert tl.failures(index, _with(human_barbarian(), speeds=(same, climb))) == ()
    # C22 types the Human's 30 feet: the 35 is also invented, named once.
    details = [f.detail for f in tl.failures(c22_index(), conflicting)]
    assert len(details) == 2 and "is not the walk Speed this source" in details[0]
    assert [f.grant.feet for f in tl.findings(c22_index(), conflicting)] == [35, 30]


def test_the_players_removal_is_checked() -> None:
    index = selected_index()
    faulty = _with(human_barbarian(), speeds=(DWARF_WALK,), damage_responses=(RAGING,))
    keys = [tl.key(f.grant) for f in tl.findings(index, faulty)]
    assert len(keys) == 2
    kept, changes = tl.edited(index, faulty, (keys[0],))
    assert len(changes) == 1 and len(tl.findings(index, kept)) == 1
    (legal_walk,) = human_barbarian().speeds or ()
    for bad in ((keys[0], keys[0]), ("speeds:{}",), (tl.key(legal_walk),)):
        with pytest.raises(InvalidStateError):
            tl.edited(index, faulty, bad)


def test_only_new_faults_refuse_a_revision() -> None:
    index = selected_index()
    old = _with(human_barbarian(), damage_responses=(RAGING,))
    assert tl.revision_failures(index, old, old.model_copy()) == ()
    worse = _with(old, speeds=(DWARF_WALK,))
    assert [f.path for f in tl.revision_failures(index, old, worse)] == ["speeds"]


# ---------------------------------------------------------------------------
# Setup, revision, advancement and the player's repair, on a real database
# ---------------------------------------------------------------------------


def test_setup_names_the_faults(table: Table, srd_content: Seeder) -> None:
    seeded(table, srd_content)
    legal = fighter((LEVEL_1,), 11)
    assert candidate_problems(table, legal) == []
    found = candidate_problems(
        table, _with(legal, speeds=(DWARF_WALK,), damage_responses=(RAGING,))
    )
    assert [p.split(":")[0] for p in found] == [
        "inconsistent at speeds",
        "inconsistent at damage_responses",
    ]


def test_a_revision_may_not_add_a_fault_but_an_old_one_stays(
    table: Table, srd_content: Seeder
) -> None:
    sheet = stored(table, srd_content, legal := fighter((LEVEL_1,), 11))
    caught = refused(table, sheet, _with(legal, damage_responses=(RAGING,)))
    assert [f.path for f in caught.failures] == ["damage_responses"]
    assert reloaded(table, sheet) == (1, legal)
    old_sheet = stored(table, srd_content, old := _with(legal, speeds=(DWARF_WALK,)))
    revise(table, old_sheet, old.model_copy(update={"heroic_inspiration": True}))
    assert reloaded(table, old_sheet)[1].speeds == old.speeds


def test_a_stored_fault_gains_a_level_and_the_player_removes_it(
    table: Table, srd_content: Seeder
) -> None:
    old = with_xp(
        _with(
            fighter((LEVEL_1,), 11), speeds=(DWARF_WALK,), damage_responses=(RAGING,)
        ),
        300,
    )
    story, sheet = in_story(table, srd_content, old)
    advance(table, story)
    revision, after = reloaded(table, sheet)
    assert revision == 2
    assert (after.speeds, after.damage_responses) == (old.speeds, old.damage_responses)

    view = seam.read_sheet_view(table.factory, story)
    assert [p.path for p in view.grant_problems] == ["speeds", "damage_responses"]
    findings = {f.label: f for f in view.grant_findings}
    walk = findings["walk Speed 30 ft. from character_origins.dwarf/speed"]
    rage = findings[
        "resistance to bludgeoning damage from "
        "classes.barbarian.rage/damage_resistance"
    ]
    assert walk.removable and rage.removable

    def request(confirm: bool, remove: list[str]) -> RpgSheetRepairRequest:
        return RpgSheetRepairRequest(
            expected_sheet_revision=2, remove=remove, confirm=confirm
        )

    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_repair(table.factory, story, request(True, ["speeds:{}"]))
    assert caught.value.status_code == 422
    preview = seam.run_sheet_repair(table.factory, story, request(False, [walk.key]))
    assert preview.proposal is not None
    assert preview.proposal.grants == [
        "walk Speed 30 ft. from character_origins.dwarf/speed removed"
    ]
    assert reloaded(table, sheet) == (2, after)
    # The player keeps the Rage entry for now: it is not removed for them.
    done = seam.run_sheet_repair(table.factory, story, request(True, [walk.key]))
    assert done.sheet_revision == 3
    assert [p.path for p in done.grant_problems] == ["damage_responses"]
    _, repaired = reloaded(table, sheet)
    assert repaired.speeds == tuple(s for s in old.speeds or () if s != DWARF_WALK)
    assert repaired.damage_responses == (RAGING,)


# ---------------------------------------------------------------------------
# Values and omissions, on C22's candidate facts (in memory)
# ---------------------------------------------------------------------------

C21_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c21.json"
C22_FILE = "srd-5-2-1-corpus-8781d4e0-a3b-c22.json"
DRAGONBORN = "character_origins.dragonborn"
ELF = "character_origins.elf"
WOOD_ELF = ("elven_lineage", "elven_lineage", "wood_elf")


@lru_cache(maxsize=1)
def c21_index() -> AuthorityIndex:
    """C21, pinned (whatever the selected release becomes): it types none of
    C22's sheet grants."""
    return index_for(load_accepted_inputs(COMMITTED_ORACLE_DIR / C21_FILE))


@lru_cache(maxsize=1)
def c22_index() -> AuthorityIndex:
    """C22 as recorded, pinned: the first release typing the sheet grants."""
    return index_for(load_accepted_inputs(COMMITTED_ORACLE_DIR / C22_FILE))


def _as(
    state: Dnd5eCharacterState,
    species: str,
    *,
    walk: int | None = 30,
    choice: tuple[str, str, str] | None = None,
) -> Dnd5eCharacterState:
    """*state* re-speciesed: its walk Speed cited to the species, and the
    origin choice (component, vocabulary, value) its grants key on."""
    template = (legal_character(selected_index(), "classes.wizard", 1).choices or ())[0]
    choices = ()
    if choice is not None:
        component, vocabulary, value = choice
        choices = (
            template.model_copy(
                update={
                    "source": GrantSource(record_key=species, component_key=component),
                    "selected": (VocabularyChoice(vocabulary=vocabulary, value=value),),
                }
            ),
        )
    source = GrantSource(record_key=species, component_key="speed")
    return state.model_copy(
        update={
            "species": OriginSelection(record_key=species),
            "choices": choices,
            "speeds": (
                ()
                if walk is None
                else (SpeedGrant(mode=MovementMode.WALK, feet=walk, source=source),)
            ),
            "damage_responses": (),
        }
    )


def _dwarf(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """*state* (an Elf of the builders) as a real Dwarf: nothing of the Elf's
    kept, and the proficiency cohort its sources then state."""
    dwarf = _as(state, "character_origins.dwarf").model_copy(
        update={
            "senses": (),
            "languages": tuple(
                g for g in state.languages or () if g.source.record_key != ELF
            ),
        }
    )
    return with_legal_grants(c22_index(), dwarf)


def _details(state: Dnd5eCharacterState) -> list[str]:
    return [f.detail for f in tl.failures(c22_index(), state)]


def _response(kind: DamageType, record: str, component: str) -> DamageResponseGrant:
    return DamageResponseGrant(
        damage_type=kind,
        response=DamageResponseKind.RESISTANCE,
        source=GrantSource(record_key=record, component_key=component),
    )


@pytest.mark.parametrize("level", [1, 3, 6, 11])
@pytest.mark.parametrize(
    ("name", "subclass"),
    [
        ("barbarian", None),
        ("monk", None),
        ("ranger", None),
        ("rogue", "classes.rogue.thief"),
        ("sorcerer", "classes.sorcerer.draconic_sorcery"),
        ("warlock", "classes.warlock.fiend_patron"),
        ("druid", "classes.druid.circle_of_the_land"),
        ("wizard", None),
    ],
)
def test_the_builders_characters_are_legal_under_c22(
    name: str, subclass: str | None, level: int
) -> None:
    """Conditional increases, relational Speeds, rest selections and
    class-side options no sheet records are never required."""
    state = legal_character(
        selected_index(),
        f"classes.{name}",
        level,
        subclass=subclass if level >= 3 else None,
    )
    assert _details(state) == []


def test_an_omitted_standing_grant_is_named_and_the_repair_adds_it() -> None:
    index = c22_index()
    dwarf = _as(human_barbarian(), "character_origins.dwarf")
    (failure,) = tl.failures(index, dwarf)
    assert (failure.code, failure.path) == (
        FailureCode.MISSING_STATE,
        "damage_responses",
    )
    assert failure.detail == (
        "character_origins.dwarf/dwarven_resilience grants resistance to poison "
        "damage, which is not recorded"
    )
    assert tl.findings(index, dwarf) == ()  # nothing recorded to remove
    fixed, changes = tl.repaired(index, dwarf)
    assert changes == (
        "resistance to poison damage from "
        "character_origins.dwarf/dwarven_resilience added",
    )
    assert fixed.damage_responses == (
        _response(DamageType.POISON, "character_origins.dwarf", "dwarven_resilience"),
    )
    assert tl.failures(index, fixed) == ()
    # A Speed omitted too; the recorded release judges neither.
    walkless = dwarf.model_copy(update={"speeds": ()})
    assert [f.path for f in tl.failures(index, walkless)] == [
        "damage_responses",
        "speeds",
    ]
    assert tl.failures(c21_index(), walkless) == ()


def test_an_invented_value_is_named_for_removal() -> None:
    human = human_barbarian()
    (speed,) = human.speeds or ()
    for wrong, said in (
        (speed.model_copy(update={"feet": 35}), "is not the walk Speed this source"),
        (
            speed.model_copy(update={"mode": MovementMode.CLIMB}),
            "is not a Speed this source grants this character: it grants walk 30",
        ),
    ):
        state = human.model_copy(update={"speeds": (wrong,)})
        assert any(said in d for d in _details(state)), _details(state)
        assert [f.grant for f in tl.findings(c22_index(), state)] == [wrong]
        assert tl.failures(c21_index(), state) == ()  # C21: unjudged


def test_a_choice_keyed_grant_follows_the_sheets_choice() -> None:
    index = c22_index()
    red = _as(
        human_barbarian(),
        DRAGONBORN,
        choice=("draconic_ancestry", "draconic_ancestor", "red"),
    )
    fire = _response(DamageType.FIRE, DRAGONBORN, "damage_resistance")
    cold = _response(DamageType.COLD, DRAGONBORN, "damage_resistance")
    assert _details(red) == [
        "character_origins.dragonborn/damage_resistance grants resistance to fire "
        "damage, which is not recorded"
    ]
    assert tl.repaired(index, red)[0].damage_responses == (fire,)
    assert _details(_with(red, damage_responses=(fire,))) == []
    wrong = _with(red, damage_responses=(fire, cold))
    (detail,) = _details(wrong)
    assert "is not a damage response this source grants" in detail
    assert [f.grant for f in tl.findings(index, wrong)] == [cold]


def test_a_wood_elf_walks_35_feet_only() -> None:
    """ "Your Speed increases to 35 feet": the grant keyed to the chosen
    lineage replaces the Elf's general 30 (C22 ``reviewed.json``). The 35
    from the lineage stands; the 30 is replaced; with neither, the repair
    adds the 35."""
    index = c22_index()
    lineage = GrantSource(record_key=ELF, component_key="elven_lineage")
    elf = _as(human_barbarian(), ELF, walk=None, choice=WOOD_ELF)
    wood = SpeedGrant(mode=MovementMode.WALK, feet=35, source=lineage)
    assert _details(_with(elf, speeds=(wood,))) == []
    old = _as(human_barbarian(), ELF, walk=30, choice=WOOD_ELF)
    (detail,) = _details(old)
    assert "is replaced for this character's choices" in detail
    assert detail.endswith("walk Speed is walk 35 ft.")
    assert [f.grant for f in tl.findings(index, old)] == list(old.speeds or ())
    (detail,) = _details(elf)
    assert detail == (
        "character_origins.elf/elven_lineage grants walk Speed 35 ft., which is "
        "not recorded"
    )
    assert tl.repaired(index, elf)[0].speeds == (wood,)
    # A High Elf keeps the Elf's 30, and holds no lineage Speed.
    high = ("elven_lineage", "elven_lineage", "high_elf")
    assert _details(_as(human_barbarian(), ELF, walk=30, choice=high)) == []
    assert any(
        "is not the walk Speed" in d
        for d in _details(_as(human_barbarian(), ELF, walk=35, choice=high))
    )
    high_elf = _as(human_barbarian(), ELF, walk=None, choice=high)
    assert _details(_with(high_elf, speeds=(wood,)))


def test_a_legacy_wood_elf_is_repaired_to_35_feet_in_one_request() -> None:
    """A sheet stored with the Elf's 30: the player removes it, and the same
    repair adds the lineage's 35 (``rpg_sheet._full_repair``)."""
    index = c22_index()
    old = _as(human_barbarian(), ELF, walk=30, choice=WOOD_ELF)
    (finding,) = tl.findings(index, old)
    state, held, changes, _ = rpg_sheet._full_repair(
        index, old, None, remove=(tl.key(finding.grant),)
    )
    assert not held
    assert changes[:2] == (
        "walk Speed 30 ft. from character_origins.elf/speed removed",
        "walk Speed 35 ft. from character_origins.elf/elven_lineage added",
    )
    lineage = GrantSource(record_key=ELF, component_key="elven_lineage")
    assert state.speeds == (
        SpeedGrant(mode=MovementMode.WALK, feet=35, source=lineage),
    )
    assert tl.failures(index, state) == ()


def test_a_grant_cited_to_the_wrong_component_is_named() -> None:
    """The value is right, the component is not the one typing it."""
    dwarf = _as(human_barbarian(), "character_origins.dwarf")
    poison = _response(DamageType.POISON, "character_origins.dwarf", "speed")
    details = _details(_with(dwarf, damage_responses=(poison,)))
    assert any(
        "cites component speed, which grants no damage response; this source "
        "grants it on dwarven_resilience" in d
        for d in details
    ), details
    human = human_barbarian()
    (speed,) = human.speeds or ()
    elsewhere = speed.model_copy(
        update={"source": speed.source.model_copy(update={"component_key": "size"})}
    )
    (detail,) = _details(human.model_copy(update={"speeds": (elsewhere,)}))
    assert "cites component size, which grants no Speed" in detail


def test_a_conditional_increase_is_never_standing() -> None:
    barbarian = legal_character(selected_index(), "classes.barbarian", 5)
    faster = SpeedGrant(
        mode=MovementMode.WALK,
        feet=40,
        source=GrantSource(
            record_key="classes.barbarian.fast_movement", component_key="fast_movement"
        ),
    )
    details = _details(_with(barbarian, speeds=(faster,)))
    assert any("depends on what the character wears" in d for d in details)
    # Roving types its +10 beside its relational Climb and Swim Speeds.
    ranger = legal_character(selected_index(), "classes.ranger", 6)
    roving = faster.model_copy(
        update={
            "source": GrantSource(
                record_key="classes.ranger.roving", component_key="roving"
            )
        }
    )
    details = _details(_with(ranger, speeds=(roving,)))
    assert any("depends on what the character wears" in d for d in details), details


def test_a_rest_selection_is_not_judged_and_a_relational_speed_is_no_number() -> None:
    fiend = legal_character(
        selected_index(), "classes.warlock", 10, subclass="classes.warlock.fiend_patron"
    )
    # Gained at Warlock 10: a level earlier it is not held.
    early = fiend.model_copy(
        update={
            "classes": tuple(
                c.model_copy(update={"level": 9}) for c in fiend.classes or ()
            )
        }
    )
    chosen = _response(
        DamageType.FIRE,
        "classes.warlock.fiend_patron.fiendish_resilience",
        "fiendish_resilience",
    )
    assert _details(_with(fiend, damage_responses=(chosen,))) == []
    (not_held,) = _details(_with(early, damage_responses=(chosen,)))
    assert not_held.endswith("which this character does not hold")
    thief = legal_character(
        selected_index(), "classes.rogue", 3, subclass="classes.rogue.thief"
    )
    climb = SpeedGrant(
        mode=MovementMode.CLIMB,
        feet=30,
        source=GrantSource(
            record_key="classes.rogue.thief.second_story_work",
            component_key="climber",
        ),
    )
    # Second-Story Work's Climb Speed equals Speed as it stands in play (a
    # Roving or Fast Movement increase included): never a recorded number.
    assert _details(thief) == []
    (detail,) = _details(_with(thief, speeds=(climb,)))
    assert "equals the character's Speed as it stands" in detail
    (finding,) = tl.findings(c22_index(), _with(thief, speeds=(climb,)))
    assert finding.grant == climb


def test_a_class_side_choice_is_checked_against_its_options_only() -> None:
    """No sheet records the Elemental Affinity type yet: any of its options
    may be recorded and none is required; a type it does not offer is not."""
    sorcerer = legal_character(
        selected_index(),
        "classes.sorcerer",
        6,
        subclass="classes.sorcerer.draconic_sorcery",
    )
    affinity = "classes.sorcerer.draconic_sorcery.elemental_affinity"

    def recording(kind: DamageType) -> list[str]:
        response = _response(kind, affinity, "elemental_affinity")
        return _details(_with(sorcerer, damage_responses=(response,)))

    assert _details(sorcerer) == [] and recording(DamageType.FIRE) == []
    (detail,) = recording(DamageType.FORCE)
    assert "is not a damage response this source grants" in detail


def test_the_sheet_repair_applies_removals_and_determined_additions() -> None:
    """The service's repair step (``rpg_sheet._full_repair``) on C22: the
    player's removal and the omitted Dwarven Resilience in one request."""
    index = c22_index()
    dwarf = _as(human_barbarian(), "character_origins.dwarf")
    wrong = _response(DamageType.FIRE, "character_origins.dwarf", "speed")
    faulty = _with(dwarf, damage_responses=(wrong,))
    (finding,) = tl.findings(index, faulty)
    state, held, changes, _ = rpg_sheet._full_repair(
        index, faulty, None, remove=(tl.key(finding.grant),)
    )
    assert not held
    assert changes[:2] == (
        "resistance to fire damage from character_origins.dwarf/speed removed",
        "resistance to poison damage from "
        "character_origins.dwarf/dwarven_resilience added",
    )
    assert state.damage_responses == (
        _response(DamageType.POISON, "character_origins.dwarf", "dwarven_resilience"),
    )
    assert tl.failures(index, state) == ()


def test_an_omission_only_sheet_offers_and_applies_its_repair(
    table: Table, srd_content: Seeder
) -> None:
    """Through the API on the stored binding (recorded C22): a Dwarf without
    Dwarven Resilience is shown the omission and the repair that adds it,
    with nothing to remove, and confirming it stores the grant."""
    dwarf = _dwarf(fighter((LEVEL_1,), 11))
    assert [f.path for f in validation.validate_character(c22_index(), dwarf)] == []
    story, sheet = in_story(table, srd_content, dwarf)
    view = seam.read_sheet_view(table.factory, story)
    assert [p.path for p in view.grant_problems] == ["damage_responses"]
    assert view.grant_findings == []
    added = (
        "resistance to poison damage from "
        "character_origins.dwarf/dwarven_resilience added"
    )
    assert view.proposal is not None and added in view.proposal.grants
    done = seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(expected_sheet_revision=1, confirm=True),
    )
    assert done.sheet_revision == 2 and done.grant_problems == []
    assert reloaded(table, sheet)[1].damage_responses == (
        _response(DamageType.POISON, "character_origins.dwarf", "dwarven_resilience"),
    )


def test_a_level_that_changes_why_an_entry_fails_adds_nothing() -> None:
    """A Fighter's stored Rage resistance (not held) becomes active-only once
    the character holds Rage: the same entry, so the revision is not refused
    for it; a new faulty entry still is."""
    index = selected_index()
    fighter_1 = legal_character(index, "classes.fighter", 1)
    before = _with(fighter_1, damage_responses=(RAGING,))
    after = _with(human_barbarian(), damage_responses=(RAGING,))
    assert tl.failures(index, before) != tl.failures(index, after)
    assert tl.revision_failures(index, before, after) == ()
    worse = _with(after, speeds=(DWARF_WALK,))
    assert [f.path for f in tl.revision_failures(index, before, worse)] == ["speeds"]


def test_an_override_is_named() -> None:
    index = dataclasses.replace(
        c22_index(), overridden=frozenset({"character_origins.human"})
    )
    (speed,) = human_barbarian().speeds or ()
    state = human_barbarian().model_copy(
        update={"speeds": (speed.model_copy(update={"feet": 35}),)}
    )
    assert any(
        "(an applied override changed it)" in f.detail
        for f in tl.failures(index, state)
    )
