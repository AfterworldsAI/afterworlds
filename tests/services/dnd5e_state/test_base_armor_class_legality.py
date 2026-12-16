"""CRD Issue 15d, AC2 -- the recorded base Armor Class is one the character has.

The sheet stores no AC number, only the base calculation chosen (``playing-
the-game.md`` "Only One Base AC"). CRD Issue 2b checks only that a cited source
exists, so a Wizard citing Barbarian Unarmored Defense was accepted at setup,
every attack against it then refused, and the base AC request offered it no
way out. ``armor_class_legality`` judges the choice: the ordinary base or a
typed alternative the character has gained is legal; a gained feature whose
base AC the binding does not type cannot be judged; anything else is
invented. Setup names the fault; a revision may not add one; a sheet stored
with one still gains levels and is repaired by the player choosing the
ordinary base through the sheet's own request.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgBaseArmorClassRequest
from afterworlds.models.dnd5e_state import (
    BaseArmorClass,
    Dnd5eCharacterState,
    GrantSource,
)
from afterworlds.models.enums import RpgSetupPhase
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.pipeline.rpg import armor_class_legality as acl
from afterworlds.pipeline.rpg import defense
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.services import rpg_setup, rpg_sheet
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from afterworlds.services.dnd5e_state.holdings import ItemInstance
from afterworlds.services.dnd5e_state.store import get_character
from afterworlds.services.dnd5e_state.turn import load_turn_character
from tests.pipeline.rpg.test_rage import selected_index
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_base_armor_class_choice import (
    _disabled,
    _untyped,
)
from tests.services.dnd5e_state.test_primal_knowledge_exchange import human_barbarian
from tests.services.dnd5e_state.test_setup_acquisition_preferences import (
    _accept,
    _barbarian,
    _candidate,
    _refused,
    _stored,
)
from tests.services.dnd5e_state.test_sheet_advancement import advance, with_xp
from tests.services.dnd5e_state.test_sheet_proficiencies import _propose, _setup_story
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded, review
from tests.services.dnd5e_state.test_sheet_revision import (
    LEVEL_1,
    candidate_problems,
    fighter,
    refused,
    revise,
    seeded,
    stored,
)
from tests.services.dnd5e_state.test_trait_legality import c21_index, c22_index

Seeder = Callable[..., None]
CLASSES = [
    "barbarian",
    "bard",
    "cleric",
    "druid",
    "fighter",
    "monk",
    "paladin",
    "ranger",
    "rogue",
    "sorcerer",
    "warlock",
    "wizard",
]
BARBARIAN_UD = GrantSource(
    record_key="classes.barbarian.unarmored_defense", component_key="unarmored_defense"
)
MONK_UD = GrantSource(
    record_key="classes.monk.unarmored_defense", component_key="unarmored_defense"
)
DRACONIC = "classes.sorcerer.draconic_sorcery"
RESILIENCE = GrantSource(
    record_key=f"{DRACONIC}.draconic_resilience", component_key="draconic_resilience"
)


def _based(state: Dnd5eCharacterState, source: GrantSource) -> Dnd5eCharacterState:
    return state.model_copy(update={"base_armor_class": BaseArmorClass(source=source)})


def _wizard_as_barbarian() -> Dnd5eCharacterState:
    """A Wizard 1 recording Barbarian Unarmored Defense: invented."""
    return _based(legal_character(real_index(), "classes.wizard", 1), BARBARIAN_UD)


def _fighter_as_barbarian() -> Dnd5eCharacterState:
    """A legal Fighter 1 (300 XP, so it may gain level 2) recording
    Barbarian Unarmored Defense, as a sheet stored before this check."""
    return _based(with_xp(fighter((LEVEL_1,), 11), 300), BARBARIAN_UD)


def _codes(state: Dnd5eCharacterState, index: object = None) -> list[FailureCode]:
    return [f.code for f in acl.failures(index or selected_index(), state)]  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# The judge, on the recorded, selected release
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("level", [1, 3, 5])
@pytest.mark.parametrize("name", CLASSES)
def test_every_class_with_the_ordinary_base_or_none_is_legal(
    name: str, level: int
) -> None:
    state = legal_character(selected_index(), f"classes.{name}", level)
    assert state.base_armor_class == BaseArmorClass()
    assert _codes(state) == []
    assert _codes(state.model_copy(update={"base_armor_class": None})) == []


def test_a_typed_alternative_the_character_has_gained_is_legal() -> None:
    index = selected_index()
    barbarian = _based(human_barbarian(), BARBARIAN_UD)
    assert _codes(barbarian) == []
    assert acl.choices(index, barbarian) == ("default", "unarmored_defense")


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(_wizard_as_barbarian, id="feature-of-a-class-not-held"),
        pytest.param(
            lambda: _based(
                legal_character(real_index(), "classes.fighter", 1),
                GrantSource(record_key="feats.defense"),
            ),
            id="a-feat-is-no-base",
        ),
        pytest.param(
            lambda: _based(
                legal_character(real_index(), "classes.wizard", 1),
                GrantSource(record_key="spells.mage_armor"),
            ),
            id="a-spell-is-no-standing-base",
        ),
        pytest.param(
            lambda: _based(
                human_barbarian(),
                BARBARIAN_UD.model_copy(update={"component_key": "rage"}),
            ),
            id="held-feature-wrong-component",
        ),
        pytest.param(
            lambda: _based(
                legal_character(real_index(), "classes.sorcerer", 3), RESILIENCE
            ),
            id="subclass-feature-without-the-subclass",
        ),
    ],
)
def test_an_invented_base_is_named_and_the_ordinary_base_offered(
    state: Callable[[], Dnd5eCharacterState],
) -> None:
    built = state()
    (failure,) = acl.failures(selected_index(), built)
    assert (failure.code, failure.path) == (
        FailureCode.INCONSISTENT,
        "base_armor_class",
    )
    assert "is not a base Armor Class this character has" in failure.detail
    assert acl.choices(selected_index(), built)[0] == "default"


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(
            lambda: _based(legal_character(real_index(), "classes.monk", 1), MONK_UD),
            id="monk-unarmored-defense",
        ),
        pytest.param(
            lambda: _based(
                legal_character(real_index(), "classes.sorcerer", 3, subclass=DRACONIC),
                RESILIENCE,
            ),
            id="draconic-resilience",
        ),
    ],
)
def test_a_gained_but_untyped_base_cannot_be_judged(
    state: Callable[[], Dnd5eCharacterState],
) -> None:
    """Gained, but C21 types no base AC for it: refused by name (never taken
    as permission, never called invented); the ordinary base is its repair."""
    built = state()
    (failure,) = acl.failures(c21_index(), built)
    assert failure.code is FailureCode.MISSING_AUTHORITY
    assert "types no base Armor Class" in failure.detail
    assert "override" not in failure.detail
    assert acl.choices(c21_index(), built) == ("default",)


def test_an_untyped_or_overridden_barbarian_base_cannot_be_judged() -> None:
    barbarian = _based(human_barbarian(), BARBARIAN_UD)
    untyped = _untyped(selected_index())
    assert _codes(barbarian, untyped) == [FailureCode.MISSING_AUTHORITY]
    # Typed, but ended by a Shield: still a base the character has. Whether
    # an attack executes it is the runtime's question, not the sheet's.
    assert _codes(barbarian, _disabled(selected_index())) == []
    assert acl.choices(untyped, barbarian) == ("default",)
    overridden = dataclasses.replace(
        untyped, overridden=frozenset({BARBARIAN_UD.record_key})
    )
    (failure,) = acl.failures(overridden, barbarian)
    assert "(an applied override changed it)" in failure.detail
    # The ordinary base stays legal whatever the authority says.
    default = barbarian.model_copy(update={"base_armor_class": BaseArmorClass()})
    assert acl.failures(overridden, default) == ()


def test_a_level_that_changes_why_an_unchanged_base_fails_adds_nothing() -> None:
    """A Sorcerer 2 recording Draconic Resilience (not held: invented) gains
    level 3 in Draconic Sorcery (held, untyped): the reason changes, the
    recorded choice does not, so the level is not refused for it."""
    index = c21_index()
    before = _based(legal_character(index, "classes.sorcerer", 2), RESILIENCE)
    after = _based(
        legal_character(index, "classes.sorcerer", 3, subclass=DRACONIC), RESILIENCE
    )
    assert _codes(before, index) == [FailureCode.INCONSISTENT]
    assert _codes(after, index) == [FailureCode.MISSING_AUTHORITY]
    assert acl.revision_failures(index, before, after) == ()
    # Recording it newly is judged.
    plain = after.model_copy(update={"base_armor_class": BaseArmorClass()})
    assert [f.code for f in acl.revision_failures(index, plain, after)] == [
        FailureCode.MISSING_AUTHORITY
    ]


# ---------------------------------------------------------------------------
# Setup, revision, advancement and the player's repair
# ---------------------------------------------------------------------------


def test_accept_refuses_an_invented_base_and_stores_the_corrected_one(
    table: Table, srd_content: Seeder
) -> None:
    """Creation end to end: the GM's candidate citing Barbarian Unarmored
    Defense for a Fighter shows the fault and Accept stores nothing; the
    corrected candidate is accepted, and the ordinary base survives reload."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    legal = fighter((LEVEL_1,), 11)
    bad = _propose(table, story, node, _based(legal, BARBARIAN_UD))
    assert [p.split(":")[0] for p in bad.problems] == [
        "inconsistent at base_armor_class"
    ]
    with pytest.raises(rpg_setup.SetupInvalidError), table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, bad.revision, now=NOW)
    with table.factory() as s:
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None
        assert rpg.setup_phase is RpgSetupPhase.CHARACTER_CREATION
        sheet = rpg.character_sheet_id
        assert get_character(s, sheet) is None
    good = _propose(table, story, node, legal)
    assert good.problems == []
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, good.revision, now=NOW)
    revision, state = reloaded(table, sheet)
    assert (revision, state.base_armor_class) == (1, BaseArmorClass())


def test_setup_names_an_invented_base_and_accepts_a_gained_one(
    table: Table, srd_content: Seeder
) -> None:
    """On the seeded release (recorded C22, which types the Monk's base): a
    Fighter's Monk base is invented, the Monk's own is legal."""
    seeded(table, srd_content)
    legal = fighter((LEVEL_1,), 11)
    assert candidate_problems(table, legal) == []
    (problem,) = candidate_problems(table, _based(legal, BARBARIAN_UD))
    assert problem.startswith("inconsistent at base_armor_class: ")
    (not_held,) = candidate_problems(table, _based(legal, MONK_UD))
    assert not_held.startswith("inconsistent at base_armor_class: classes.monk")
    monk = _based(legal_character(real_index(), "classes.monk", 1), MONK_UD)
    assert [p for p in candidate_problems(table, monk) if "base_armor" in p] == []
    wrong = MONK_UD.model_copy(update={"component_key": "martial_arts"})
    found = candidate_problems(table, _based(monk, wrong))
    assert any(
        p.startswith("inconsistent at base_armor_class: classes.monk") for p in found
    ), found


@pytest.mark.parametrize(
    ("build", "choice", "source"),
    [
        pytest.param(
            lambda: legal_character(real_index(), "classes.monk", 1),
            "monk_unarmored_defense",
            MONK_UD,
            id="monk",
        ),
        pytest.param(
            lambda: _barbarian(1), "unarmored_defense", BARBARIAN_UD, id="barbarian"
        ),
    ],
)
def test_accept_offers_and_stores_each_typed_alternative(
    table: Table,
    srd_content: Seeder,
    build: Callable[[], Dnd5eCharacterState],
    choice: str,
    source: GrantSource,
) -> None:
    """Each gained alternative is offered by its own name (the Monk's is not
    the Barbarian's, though both are "Unarmored Defense"), and the player's
    choice is stored with its component."""
    story, shown = _candidate(table, srd_content, build())
    assert shown.base_armor_class_options == ["default", choice]
    other = (
        "unarmored_defense" if choice != "unarmored_defense" else "draconic_resilience"
    )
    revision = {"expected_candidate_revision": shown.revision}
    offered = _refused(table, story, {**revision, "base_armor_class": other})
    assert "is not a base Armor Class choice offered" in offered.error.message
    _accept(table, story, {**revision, "base_armor_class": choice})
    accepted = _stored(table, story)
    assert accepted is not None
    assert accepted.base_armor_class == BaseArmorClass(source=source)


def test_a_draconic_sorcerer_chooses_on_the_sheet_where_setup_had_no_choice(
    table: Table, srd_content: Seeder
) -> None:
    """Charisma 10 adds nothing, so at setup both bases give 12: nothing to
    choose on Accept. The sheet still offers Draconic Resilience by name."""
    sorcerer = legal_character(real_index(), "classes.sorcerer", 3, subclass=DRACONIC)
    story, shown = _candidate(table, srd_content, sorcerer)
    assert shown.base_armor_class_options == []
    story, sheet = in_story(table, srd_content, sorcerer)
    view = seam.read_sheet_view(table.factory, story)
    assert view.base_armor_class_options == ["default", "draconic_resilience"]
    done = seam.run_base_armor_class(
        table.factory,
        story,
        RpgBaseArmorClassRequest(
            expected_sheet_revision=1, base_armor_class="draconic_resilience"
        ),
    )
    assert done.base_armor_class == "draconic_resilience"
    assert reloaded(table, sheet)[1].base_armor_class == BaseArmorClass(
        source=RESILIENCE
    )


def test_a_revision_may_not_add_an_invented_base(
    table: Table, srd_content: Seeder
) -> None:
    sheet = stored(table, srd_content, legal := fighter((LEVEL_1,), 11))
    caught = refused(table, sheet, _based(legal, BARBARIAN_UD))
    assert [f.path for f in caught.failures] == ["base_armor_class"]
    assert reloaded(table, sheet) == (1, legal)


def test_a_stored_invented_base_gains_a_level_and_is_repaired_by_the_player(
    table: Table, srd_content: Seeder
) -> None:
    """Stored before this check: the review names the fault and offers the
    ordinary base; a level still lands (a sheet is never refused for what
    it was); attacks refuse until the player chooses
    the ordinary base through the sheet's request; after a reload the choice
    stands, the fault is gone and an attack reads the ordinary AC."""
    story, sheet = in_story(table, srd_content, old := _fighter_as_barbarian())
    view = seam.read_sheet_view(table.factory, story)
    assert view.base_armor_class_options == ["default"]
    assert [p.path for p in view.grant_problems] == ["base_armor_class"]
    with table.factory() as s, pytest.raises(AdjudicationRefusal):
        defense.armor_class(load_turn_character(s, sheet, now=NOW))
    advance(table, story)
    revision, after = reloaded(table, sheet)
    assert (revision, after.base_armor_class) == (2, old.base_armor_class)
    assert len(after.level_history or ()) == 2
    done = seam.run_base_armor_class(
        table.factory,
        story,
        RpgBaseArmorClassRequest(expected_sheet_revision=2, base_armor_class="default"),
    )
    assert (done.sheet_revision, done.base_armor_class) == (3, "default")
    assert done.grant_problems == [] and done.base_armor_class_options == []
    revision, repaired = reloaded(table, sheet)
    assert (revision, repaired.base_armor_class) == (3, BaseArmorClass())
    assert repaired.model_copy(update={"base_armor_class": None}) == after.model_copy(
        update={"base_armor_class": None}
    )
    assert review(table, story).grant_problems == ()
    with table.factory() as s:
        ac = defense.armor_class(load_turn_character(s, sheet, now=NOW))
    assert ac.source == "play.d20_tests/base_ac"


def test_the_repair_is_offered_only_where_the_choice_fails(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, legal := fighter((LEVEL_1,), 11))
    with pytest.raises(InvalidStateError), table.factory() as s, s.begin():
        rpg_sheet.set_base_armor_class(
            s, story, "default", expected_revision=1, now=NOW
        )
    assert reloaded(table, sheet) == (1, legal)


def test_the_player_chooses_the_base_on_accept_where_the_bases_differ(
    table: Table, srd_content: Seeder
) -> None:
    """Setup offers the choice only where the calculations give different
    results; Accept then requires it, refuses one not offered, and stores the
    player's choice over whatever the GM's candidate recorded."""
    story, shown = _candidate(table, srd_content, _barbarian(1))
    assert shown.base_armor_class_options == ["default", "unarmored_defense"]
    revision = {"expected_candidate_revision": shown.revision}
    missing = _refused(table, story, revision)
    assert missing.status_code == 422
    assert "Choose this character's base Armor Class" in missing.error.message
    assert _stored(table, story) is None
    _accept(table, story, {**revision, "base_armor_class": "unarmored_defense"})
    accepted = _stored(table, story)
    assert accepted is not None
    assert accepted.base_armor_class == BaseArmorClass(source=BARBARIAN_UD)


def test_the_players_choice_replaces_the_gms(table: Table, srd_content: Seeder) -> None:
    story, shown = _candidate(table, srd_content, _based(_barbarian(1), BARBARIAN_UD))
    _accept(
        table,
        story,
        {"expected_candidate_revision": shown.revision, "base_armor_class": "default"},
    )
    replaced = _stored(table, story)
    assert replaced is not None and replaced.base_armor_class == BaseArmorClass()


def test_no_choice_is_offered_or_taken_where_there_is_one_base(
    table: Table, srd_content: Seeder
) -> None:
    story, shown = _candidate(
        table, srd_content, legal_character(real_index(), "classes.fighter", 1)
    )
    assert shown.base_armor_class_options == []
    offered = _refused(
        table,
        story,
        {
            "expected_candidate_revision": shown.revision,
            "base_armor_class": "unarmored_defense",
        },
    )
    assert "is not a base Armor Class choice offered" in offered.error.message
    assert _stored(table, story) is None
    _accept(table, story, {"expected_candidate_revision": shown.revision})
    accepted = _stored(table, story)
    assert accepted is not None and accepted.base_armor_class == BaseArmorClass()


def test_c22_types_the_monk_and_draconic_bases() -> None:
    """On recorded C22 both bases refused as unjudged on C21 are legal and
    offered by name; one not gained is still invented."""
    index = c22_index()
    monk = _based(legal_character(real_index(), "classes.monk", 1), MONK_UD)
    draconic = _based(
        legal_character(real_index(), "classes.sorcerer", 3, subclass=DRACONIC),
        RESILIENCE,
    )
    assert (_codes(monk, index), _codes(draconic, index)) == ([], [])
    assert acl.choices(index, monk) == ("default", "monk_unarmored_defense")
    assert acl.choices(index, draconic) == ("default", "draconic_resilience")
    assert _codes(_based(fighter((LEVEL_1,), 11), MONK_UD), index) == [
        FailureCode.INCONSISTENT
    ]


# ---------------------------------------------------------------------------
# Play: the recorded alternative is the Armor Class an attack reads
# ---------------------------------------------------------------------------


def _ac(state: Dnd5eCharacterState, *items: ItemInstance) -> defense.ArmorClass:
    return defense.armor_class(srd_character(state, items=items, index=c22_index()))


def _shield() -> ItemInstance:
    return dataclasses.replace(item("equipment.armor.shield"), equipped=True)


def test_play_reads_the_monks_and_the_sorcerers_recorded_base() -> None:
    """Monk 1 (Dexterity 14, Wisdom 12): 10 + 2 + 1. Draconic Sorcerer 3
    (Charisma 10): 10 + 2, from Draconic Resilience. Each names its own
    feature and component."""
    monk = _based(legal_character(real_index(), "classes.monk", 1), MONK_UD)
    ac = _ac(monk)
    assert (ac.value, ac.source) == (13, MONK_UD.record_key)
    assert ac.breakdown == {
        "unarmored_defense_base": 10,
        "dexterity_modifier": 2,
        "wisdom_modifier": 1,
    }
    assert f"source:{MONK_UD.record_key}" in ac.authorities
    sorcerer = _based(
        legal_character(real_index(), "classes.sorcerer", 3, subclass=DRACONIC),
        RESILIENCE,
    )
    ac = _ac(sorcerer)
    assert (ac.value, ac.source) == (12, RESILIENCE.record_key)
    assert ac.breakdown == {"draconic_resilience_base": 10, "dexterity_modifier": 2}


def test_a_shield_makes_the_monks_base_inert_but_not_the_sorcerers() -> None:
    """ "While you aren't wearing armor or wielding a Shield" (Monk; C22 types
    ``shield_allowed`` false); Draconic Resilience allows one."""
    monk = _based(legal_character(real_index(), "classes.monk", 1), MONK_UD)
    assert _ac(monk, _shield()).source == "play.d20_tests/base_ac"
    sorcerer = _based(
        legal_character(real_index(), "classes.sorcerer", 3, subclass=DRACONIC),
        RESILIENCE,
    )
    assert _ac(sorcerer, _shield()).source == RESILIENCE.record_key


def test_an_unrecorded_choice_between_differing_bases_refuses_in_play() -> None:
    """A legacy Monk sheet with no choice: the bases differ (13 against 12),
    so play never picks for the player; the ordinary base recorded is read."""
    monk = legal_character(real_index(), "classes.monk", 1)
    with pytest.raises(AdjudicationRefusal) as caught:
        _ac(monk.model_copy(update={"base_armor_class": None}))
    assert MONK_UD.record_key in caught.value.detail
    assert "records no choice" in caught.value.detail
    assert _ac(monk).value == 12


def test_an_unrelated_revision_of_a_stored_faulty_sheet_lands(
    table: Table, srd_content: Seeder
) -> None:
    sheet = stored(table, srd_content, old := _fighter_as_barbarian())
    revise(table, sheet, old.model_copy(update={"heroic_inspiration": True}))
    assert reloaded(table, sheet)[0] == 2
