"""#231 M2: starting equipment and funds at creation (``character-creation.md``
:179; ``classes.md``:35, :4536, :4857, :5247, :6026, :6802;
``character-origins.md``:39, :47, :55, :63).

The C28 candidate types each package (``starting_equipment``), the
Adventuring Gear, weapon, armor and tool prices (``gear_catalogue``), Coin
Values (``coin_values``), pack contents (``pack_contents``) and the don/doff
rule; the selected C28 release records them, equal to the candidate's
schema-40 facts (checked, nothing added: ``c28_pending.recorded``). An
untyped binding (C27) strips their families; a negative control adds a
real schema-40 fact. The oracle for gold and items is the M2 build vectors
(``review-15d-m2/preparation/builds/vectors.json``), not the candidate.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
import sqlalchemy as sa

from afterworlds.ingestion.mechanical.representation import (
    GearCatalogueFact,
    ToolVariant,
    fact_from_payload,
)
from afterworlds.models.dnd5e_state import (
    Currency,
    Dnd5eCharacterState,
    GrantSource,
    OriginSelection,
    ToolGrant,
)
from afterworlds.models.enums import RpgSetupPhase
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.persistence.orm.dnd5e_state import RpgCompanionEventORM
from afterworlds.pipeline.rpg import starting_equipment
from afterworlds.pipeline.rpg.defense import _worn_armor
from afterworlds.services import companions, rpg_setup
from afterworlds.services.dnd5e_state import adoption as adoption_module
from afterworlds.services.dnd5e_state import authority as authority_module
from afterworlds.services.dnd5e_state import holdings as holdings_module
from afterworlds.services.dnd5e_state import service as service_module
from afterworlds.services.dnd5e_state import store as character_store
from afterworlds.services.dnd5e_state import turn as turn_module
from afterworlds.services.dnd5e_state.authority import AuthorityIndex
from afterworlds.services.dnd5e_state.holdings import Holder, HolderKind, items_held_by
from afterworlds.services.dnd5e_state.turn import load_turn_character
from tests.pipeline.rpg.c28_pending import (
    _entries,
    recorded,
    with_pending,
    without_families,
)
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_companion_bind import Seeder, _proposal, _story
from tests.services.dnd5e_state.test_score_method import BUILDERS, _envelope, _with
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter

VECTORS = Path(__file__).parents[3] / "review-15d-m2/preparation/builds/vectors.json"
FAMILIES = (
    "starting_equipment",
    "gear_catalogue",
    "coin_values",
    "pack_contents",
    "armor_don_doff",
)
SAGE = "character_origins.sage"
CHAIN = "equipment.armor.chain_mail"
#: The Dungeoneer's Pack contents typed on the Adventuring Gear record itself
#: (2 flasks of Oil, Tinderbox, Waterskin; equipment.md:1437).
DUNGEONEERS_LOOSE = [
    ("equipment.adventuring_gear", "oil", 2),
    ("equipment.adventuring_gear", "tinderbox", 1),
    ("equipment.adventuring_gear", "waterskin", 1),
]


_CLASSES = ("barbarian", "fighter", "monk", "paladin", "ranger", "rogue")
_BACKGROUNDS = ("acolyte", "criminal", "sage", "soldier")


def gear_index(index: AuthorityIndex) -> AuthorityIndex:
    """*index* with the candidate's gear: packages, prices, coins, pack
    contents and the don/doff rule."""
    found: dict[tuple[str, str], list[object]] = {}
    for e in _entries():
        if e["fact"]["family"] in FAMILIES:
            found.setdefault((e["record_key"], e["component_key"]), []).append(
                fact_from_payload(e["fact"])
            )
    # 6 classes, 4 backgrounds; gear, ammunition, weapon, armor and tool
    # prices; coins; 7 packs; the don/doff rule: exactly these locations.
    packs = ("burglars", "dungeoneers", "entertainers", "explorers", "priests")
    assert set(found) == {
        *((f"classes.{c}", "core_traits") for c in _CLASSES),
        *((f"character_origins.{b}", "equipment") for b in _BACKGROUNDS),
        ("equipment.adventuring_gear", "adventuring_gear_table"),
        ("equipment.adventuring_gear", "ammunition"),
        ("equipment.weapons", "weapons_table"),
        ("equipment.armor", "armor_table"),
        ("equipment.tools", "tools"),
        ("equipment.coins", "coin_values"),
        ("equipment.adventuring_gear", "diplomats_pack"),
        *((f"equipment.adventuring_gear.{p}_pack", f"{p}_pack") for p in packs),
        ("equipment.adventuring_gear.scholars_pack", "scholars_pack"),
        ("equipment.armor.category", "category"),
    }, sorted(found)
    # A seeded test package holds only some records; each it holds records
    # the gear itself (nothing is added).
    return recorded(index, {k: v for k, v in found.items() if index.record(k[0])})


def _vectors() -> list[dict[str, Any]]:
    return json.loads(VECTORS.read_text(encoding="utf-8"))["vectors"]  # type: ignore[no-any-return]


def _tool(record: str, variant: str | None, source: str) -> ToolGrant:
    return ToolGrant(
        record_key=record,
        expertise=False,
        source=GrantSource(record_key=source),
        variant=ToolVariant(variant) if variant else None,
    )


def _vector_state(v: dict[str, Any], gp: int) -> Dnd5eCharacterState:
    """The builders' legal sheet with only what this judge reads swapped in:
    the vector's class, background, tool grants and coins."""
    base = legal_character(real_index(), v["class_key"], 1)
    background = v["background"]["key"]
    tools = []
    for t in v["levels"][0]["expect"]["tools"]:
        record, _, variant = t.partition(":")
        # Only the Monk's instrument is the class's; the rest the background's.
        source = v["class_key"] if record.endswith("musical_instrument") else background
        tools.append(_tool(record, variant or None, source))
    return base.model_copy(
        update={
            "background": OriginSelection(record_key=background),
            "tool_proficiencies": tuple(tools),
            "currency": {Currency.GP: gp},
        }
    )


@pytest.mark.parametrize("vector", _vectors(), ids=lambda v: v["id"])
def test_each_vector_s_packages_give_its_items_and_gold(vector: dict[str, Any]) -> None:
    index = gear_index(real_index())
    gp = vector["levels"][0]["expect"]["gp"]
    state = _vector_state(vector, gp)
    worn = [r for r in (vector["armor"],) if r] + (
        ["equipment.armor.shield"] if vector["shield"] else []
    )
    judged = starting_equipment.judge(
        index,
        state,
        {
            "options": {
                vector["class_key"]: vector["class_equipment"],
                vector["background"]["key"]: vector["background"]["equipment"],
            },
            "equipped": [{"record_key": r} for r in worn],
        },
        ask=True,
    )
    assert judged.problems == ()
    assert judged.funds_gp == gp
    held = {g.record_key for g in judged.grants}
    assert set(vector["items"]) <= held
    assert {g.record_key for g in judged.grants if g.equipped} == set(worn)
    # A tool given "as chosen for the proficiency" is the sheet's own kind.
    for g in judged.grants:
        if g.record_key in (
            "equipment.tools.gaming_set",
            "equipment.tools.musical_instrument",
        ):
            assert g.tool_variant is not None


def test_fighter_a_with_sage_a_is_exactly_the_printed_lists() -> None:
    """classes.md:4536 (A) and character-origins.md:55 (A), read here from
    the SRD text, not from the candidate. The Dungeoneer's Pack is held as
    its printed contents (equipment.md:1437), not as a pack."""
    judged = starting_equipment.judge(
        gear_index(real_index()),
        _fighter_sage(12),
        {"options": {"classes.fighter": "A", SAGE: "A"}},
        ask=True,
    )
    assert judged.problems == ()
    assert sorted(
        (g.record_key, g.component_key, g.quantity) for g in judged.grants
    ) == [
        *DUNGEONEERS_LOOSE,
        ("equipment.adventuring_gear.backpack", None, 1),
        ("equipment.adventuring_gear.book", None, 1),
        ("equipment.adventuring_gear.caltrops", None, 1),
        ("equipment.adventuring_gear.crowbar", None, 1),
        ("equipment.adventuring_gear.parchment", None, 8),
        ("equipment.adventuring_gear.rations", None, 10),
        ("equipment.adventuring_gear.robe", None, 1),
        ("equipment.adventuring_gear.rope", None, 1),
        ("equipment.adventuring_gear.torch", None, 10),
        (CHAIN, None, 1),
        ("equipment.tools.calligraphers_supplies", None, 1),
        ("equipment.weapons.flail", None, 1),
        ("equipment.weapons.greatsword", None, 1),
        *(("equipment.weapons.javelin", None, 1),) * 8,  # each its own item
        ("equipment.weapons.quarterstaff", None, 1),
    ]
    assert judged.funds_gp == 12


def _fighter_sage(gp: int, **currency: int) -> Dnd5eCharacterState:
    return legal_character(real_index(), "classes.fighter", 1).model_copy(
        update={
            "currency": {Currency(k): v for k, v in ({"gp": gp} | currency).items()}
        }
    )


def _problems(
    recorded: dict[str, Any] | None, state: Dnd5eCharacterState, *, ask: bool = True
) -> list[str]:
    return list(
        starting_equipment.judge(
            gear_index(real_index()), state, recorded, ask=ask
        ).problems
    )


def test_purchases_are_priced_at_coin_values_and_leave_exact_change() -> None:
    """Fighter C (155 GP) + Sage B (50 GP) = 205 GP. An Explorer's Pack
    (10 GP), 10 Torches (1 CP each) and 4 Rations (5 SP each) cost 12.1 GP,
    leaving 192.9 GP in any coins of that worth."""
    recorded = {
        "options": {"classes.fighter": "C", SAGE: "B"},
        "purchases": [
            {"record_key": "equipment.adventuring_gear.explorers_pack"},
            {"record_key": "equipment.adventuring_gear.torch", "quantity": 10},
            {"record_key": "equipment.adventuring_gear.rations", "quantity": 4},
        ],
    }
    state = _fighter_sage(192, sp=9)
    judged = starting_equipment.judge(
        gear_index(real_index()), state, recorded, ask=True
    )
    assert judged.problems == ()
    assert judged.funds_gp == Fraction(1929, 10)
    # What they become: test_a_typed_pack_is_held_as_its_contents_never_twice.
    # The same worth in other coins is the same funds; a copper short is not.
    assert _problems(recorded, _fighter_sage(190, sp=29)) == []
    (short,) = _problems(recorded, _fighter_sage(192, sp=8, cp=9))
    assert short.startswith("currency: worth 192.89 GP") and "leaves 192.9 GP" in short


@pytest.mark.parametrize(
    ("recorded", "named"),
    [
        # An item no typed table prices (a magic item): never bought.
        (
            {
                "options": {"classes.fighter": "C", SAGE: "B"},
                "purchases": [{"record_key": "magic_items.bag_of_holding"}],
            },
            "magic_items.bag_of_holding has no fixed price",
        ),
        # A varying-cost row is not a price either.
        (
            {
                "options": {"classes.fighter": "C", SAGE: "B"},
                "purchases": [{"record_key": "equipment.adventuring_gear.holy_symbol"}],
            },
            "holy_symbol has no fixed price",
        ),
        (
            {
                "options": {"classes.fighter": "A", SAGE: "A"},
                "purchases": [
                    {"record_key": "equipment.adventuring_gear.potion_of_healing"}
                ],
            },
            "the purchases cost 50 GP, more than the 12 GP",
        ),
        (
            {"options": {"classes.fighter": "D", SAGE: "A"}},
            "classes.fighter has no option 'D'",
        ),
        (
            {"options": {"classes.fighter": "A"}},
            "choose character_origins.sage's option (A, B)",
        ),
        (
            {"options": {"classes.fighter": "A", SAGE: "A", "classes.rogue": "A"}},
            "classes.rogue is not a source of this character's",
        ),
        (
            {
                "options": {"classes.fighter": "C", SAGE: "B"},
                "equipped": [{"record_key": CHAIN}],
            },
            "chain_mail is equipped but not among the starting holdings",
        ),
        (
            {"options": {"classes.fighter": "A"}, "extra": 1},
            "invalid at starting_equipment.extra",
        ),
    ],
)
def test_an_illegal_choice_is_refused_by_name(
    recorded: dict[str, Any], named: str
) -> None:
    problems = _problems(recorded, _fighter_sage(205))
    assert any(named in p for p in problems), problems


def test_one_suit_of_armor_and_one_shield_are_worn_together() -> None:
    """Paladin A (classes.md:5247) worn as printed: Chain Mail and a Shield
    (equipment.md:602). No package or priced purchase gives a second suit."""
    state = legal_character(real_index(), "classes.paladin", 1).model_copy(
        update={"currency": {Currency.GP: 17}}
    )
    recorded = {
        "options": {"classes.paladin": "A", SAGE: "A"},
        "equipped": [{"record_key": CHAIN}, {"record_key": "equipment.armor.shield"}],
    }
    assert _problems(recorded, state) == []


def test_the_monk_s_tool_is_the_one_chosen_for_its_proficiency() -> None:
    """classes.md:4857: "Artisan's Tools or Musical Instrument chosen for the
    tool proficiency above". The item is the sheet's own grant; with none,
    or two, nothing is guessed."""
    base = legal_character(real_index(), "classes.monk", 1).model_copy(
        update={"currency": {Currency.GP: 19}}
    )
    recorded = {"options": {"classes.monk": "A", SAGE: "A"}}
    flute = base.model_copy(
        update={
            "tool_proficiencies": (
                _tool("equipment.tools.musical_instrument", "flute", "classes.monk"),
            )
        }
    )
    judged = starting_equipment.judge(
        gear_index(real_index()), flute, recorded, ask=True
    )
    assert judged.problems == ()
    (tool,) = [g for g in judged.grants if g.record_key.startswith("equipment.tools.m")]
    assert tool.tool_variant is ToolVariant.FLUTE
    (missing,) = _problems(recorded, base.model_copy(update={"tool_proficiencies": ()}))
    assert "the tool chosen for its proficiency" in missing and "records 0" in missing


def test_c27_types_none_and_refuses_one_stated() -> None:
    """An untyped binding (as C27): nothing asked, nothing judged, unless
    stated."""
    state = _fighter_sage(12)
    untyped = without_families(real_index(), *FAMILIES)
    assert starting_equipment.typed(untyped, state) == {}
    assert list(starting_equipment.judge(untyped, state, None, ask=True).problems) == []
    (refused,) = starting_equipment.judge(
        untyped, state, {"options": {"classes.fighter": "A"}}, ask=True
    ).problems
    assert "does not type the starting equipment" in refused and "leave it out" in (
        refused
    )


def test_one_typed_source_is_never_judged_as_the_whole() -> None:
    """Under C28 a Wizard's package is untyped and the Sage's typed: the
    funds and holdings are the sum of both, so neither is asked nor judged
    (hero or companion), and a stated choice is refused."""
    index = gear_index(real_index())
    wizard = legal_character(real_index(), "classes.wizard", 1)
    assert starting_equipment.typed(index, wizard) == {}
    assert starting_equipment.judge(index, wizard, None, ask=True).problems == ()
    stated = {"options": {SAGE: "A"}}
    (refused,) = starting_equipment.judge(index, wizard, stated, ask=True).problems
    assert "does not type the starting equipment of both" in refused
    bound = _proposal(sheet=wizard.model_dump(mode="json"))
    assert companions.starting_problems(index, wizard, bound) == []
    with_choice = _proposal(
        sheet=wizard.model_dump(mode="json"), starting_equipment=stated
    )
    assert companions.starting_problems(index, wizard, with_choice) == [refused]


def test_a_chosen_kind_and_weapons_compare_as_the_gamemaster_states_them() -> None:
    """Soldier A's Gaming Set carries its kind on its own component; the
    GameMaster states the record alone, or with that component, and either
    matches. Rogue A + Criminal A's four Daggers are four items, which the
    GameMaster may state as one count of 4."""
    from afterworlds.models.rpg import CompanionItem

    index = gear_index(real_index())
    (barbarian,) = [v for v in _vectors() if v["class_key"] == "classes.barbarian"]
    judged = starting_equipment.judge(
        index,
        _vector_state(barbarian, 29),
        {"options": {"classes.barbarian": "A", "character_origins.soldier": "A"}},
        ask=True,
    )
    assert judged.problems == ()
    (dice,) = [g for g in judged.grants if g.tool_variant is not None]
    assert (dice.component_key, dice.tool_variant) == ("gaming_set", ToolVariant.DICE)
    # The kind's component left out; any other component (a pack's Oil on
    # the Adventuring Gear record) stated as it is held.
    stated = [
        CompanionItem(
            record_key=g.record_key,
            component_key=None if g.tool_variant else g.component_key,
            quantity=g.quantity,
        )
        for g in judged.grants
    ]
    assert starting_equipment.holdings_problems(judged.grants, stated) == []
    (rogue,) = [v for v in _vectors() if v["class_key"] == "classes.rogue"]
    daggers = [
        g
        for g in starting_equipment.judge(
            index,
            _vector_state(rogue, 24),
            {"options": {"classes.rogue": "A", "character_origins.criminal": "A"}},
            ask=True,
        ).grants
        if g.record_key == "equipment.weapons.dagger"
    ]
    assert [g.quantity for g in daggers] == [1, 1, 1, 1]
    four = [CompanionItem(record_key="equipment.weapons.dagger", quantity=4)]
    assert starting_equipment.holdings_problems(tuple(daggers), four) == []


# ---------------------------------------------------------------------------
# Hero setup: ask, judge, Accept creates the holdings, reload, retry
# ---------------------------------------------------------------------------


@pytest.fixture
def c28_gear(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """The live routes read the candidate's gear facts (tests only)."""
    real = authority_module.authority_index

    def injected(*args: Any, **kwargs: Any) -> AuthorityIndex:
        return gear_index(real(*args, **kwargs))

    monkeypatch.setattr(authority_module, "authority_index", injected)
    monkeypatch.setattr(rpg_setup, "authority_index", injected)
    yield


# Every module binding ``authority_index`` by name at import (a patch on
# ``authority`` alone never reaches them).
READERS = (
    authority_module,
    rpg_setup,
    turn_module,
    holdings_module,
    service_module,
    adoption_module,
)


@pytest.fixture
def untyped_gear(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """The live routes read a binding typing none of the gear (as C27 did),
    now that the selected C28 release records it. Yields the unpatched reader."""
    real = authority_module.authority_index

    def stripped(*args: Any, **kwargs: Any) -> AuthorityIndex:
        return without_families(real(*args, **kwargs), *FAMILIES)

    for module in READERS:
        monkeypatch.setattr(module, "authority_index", stripped)
    yield real


def _setup(table: Table, srd_content: Seeder) -> tuple[UUID, UUID]:
    from tests.services.dnd5e_state.test_sheet_proficiencies import _setup_story
    from tests.services.dnd5e_state.test_sheet_revision import seeded

    seeded(table, srd_content)
    return _setup_story(table)


def _propose(
    table: Table,
    story: UUID,
    node: UUID,
    state: Dnd5eCharacterState,
    equipment: dict[str, Any] | None,
    path: str = "gm_led",
    grants: list[Any] | None = None,
) -> Any:
    envelope: Any = _envelope(path, state)
    envelope = envelope.model_copy(
        update={
            "result": envelope.result.model_copy(
                update={"starting_equipment": equipment, "gamemaster_grants": grants}
            )
        }
    )
    with table.factory() as s, s.begin():
        rpg_setup.apply_envelope(
            s, story, node, RpgSetupPhase.CHARACTER_CREATION, uuid4(), envelope, now=NOW
        )
    with table.factory() as s:
        return rpg_setup.load_setup(s, node).candidate


def _items(table: Table, sheet: UUID) -> list[tuple[str, str | None, int, bool]]:
    with table.factory() as s:
        return sorted(
            (i.record_key, i.component_key, i.quantity, i.equipped)
            for i in items_held_by(s, Holder(HolderKind.CHARACTER, sheet))
        )


def _hero_sheet(table: Table, story: UUID) -> UUID:
    with table.factory() as s:
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None
        return rpg.character_sheet_id


FIGHTER_A_SAGE_A = {
    "options": {"classes.fighter": "A", SAGE: "A"},
    "purchases": [{"record_key": "equipment.adventuring_gear.torch", "quantity": 2}],
    "equipped": [{"record_key": CHAIN}, {"record_key": "equipment.weapons.greatsword"}],
}


def test_a_gm_led_hero_is_asked_then_accepted_with_its_holdings_and_coins(
    table: Table, srd_content: Seeder, c28_gear: None
) -> None:
    story, node = _setup(table, srd_content)
    # 4 GP + 8 GP - 2 CP = 11 GP 9 SP 8 CP.
    state = _with(fighter((LEVEL_1,), 11), "rolled", BUILDERS).model_copy(
        update={"currency": {Currency.GP: 11, Currency.SP: 9, Currency.CP: 8}}
    )
    asked = _propose(table, story, node, state, None)
    (ask,) = [p for p in asked.problems if p.startswith("starting_equipment:")]
    assert "ask the Sojourner" in ask and "classes.fighter: A: 1 x Chain Mail" in ask
    with table.factory() as s:
        _, block = rpg_setup.render_setup_block(s, story, node, now=NOW)
    assert "starting_equipment_options: classes.fighter: A:" in block
    assert f"starting_equipment_options: {SAGE}: A:" in block
    with pytest.raises(rpg_setup.SetupInvalidError), table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, asked.revision, now=NOW)
    with table.factory() as s:
        assert character_store.get_character(s, _hero_sheet(table, story)) is None

    candidate = _propose(table, story, node, state, FIGHTER_A_SAGE_A)
    assert candidate.problems == [], candidate.problems
    with table.factory() as s:
        _, block = rpg_setup.render_setup_block(s, story, node, now=NOW)
    assert 'candidate_starting_equipment: {"equipped":' in block
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    sheet = _hero_sheet(table, story)
    # The Dungeoneer's Pack as its contents; its 10 Torches and the 2 bought
    # are one holding of 12.
    expected = [
        *((r, c, n, False) for r, c, n in DUNGEONEERS_LOOSE),
        ("equipment.adventuring_gear.backpack", None, 1, False),
        ("equipment.adventuring_gear.book", None, 1, False),
        ("equipment.adventuring_gear.caltrops", None, 1, False),
        ("equipment.adventuring_gear.crowbar", None, 1, False),
        ("equipment.adventuring_gear.parchment", None, 8, False),
        ("equipment.adventuring_gear.rations", None, 10, False),
        ("equipment.adventuring_gear.robe", None, 1, False),
        ("equipment.adventuring_gear.rope", None, 1, False),
        ("equipment.adventuring_gear.torch", None, 12, False),
        (CHAIN, None, 1, True),
        ("equipment.tools.calligraphers_supplies", None, 1, False),
        ("equipment.weapons.flail", None, 1, False),
        ("equipment.weapons.greatsword", None, 1, True),
        *(("equipment.weapons.javelin", None, 1, False),) * 8,
        ("equipment.weapons.quarterstaff", None, 1, False),
    ]
    assert _items(table, sheet) == expected
    # Reload: the turn character holds them, wears the Chain Mail, keeps the coins.
    with table.factory() as s:
        loaded = load_turn_character(s, sheet, now=NOW)
    assert loaded.stored.state.currency == {
        Currency.GP: 11,
        Currency.SP: 9,
        Currency.CP: 8,
    }
    assert loaded.index is not None
    assert [r for r, _ in _worn_armor(loaded, loaded.index)] == [CHAIN]
    # A retried Accept changes nothing: no second set of holdings.
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    assert _items(table, sheet) == expected


def test_wrong_coins_block_accept_and_write_nothing(
    table: Table, srd_content: Seeder, c28_gear: None
) -> None:
    story, node = _setup(table, srd_content)
    state = _with(fighter((LEVEL_1,), 11), "rolled", BUILDERS)  # the builders' 15 GP
    candidate = _propose(table, story, node, state, FIGHTER_A_SAGE_A)
    (wrong,) = [p for p in candidate.problems if p.startswith("currency:")]
    assert "worth 15 GP" in wrong and "leaves 11.98 GP" in wrong
    with pytest.raises(rpg_setup.SetupInvalidError), table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    assert _items(table, _hero_sheet(table, story)) == []


def test_a_completed_sheet_is_not_asked_and_keeps_no_holdings(
    table: Table, srd_content: Seeder, c28_gear: None
) -> None:
    """Earlier behaviour kept: a completed sheet stating none is accepted as
    before, with no holdings invented."""
    story, node = _setup(table, srd_content)
    candidate = _propose(
        table, story, node, fighter((LEVEL_1,), 11), None, path="completed_sheet"
    )
    assert candidate.problems == [], candidate.problems
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    assert _items(table, _hero_sheet(table, story)) == []


def test_c27_setup_is_unchanged_and_refuses_a_stated_choice(
    table: Table, srd_content: Seeder, untyped_gear: Any
) -> None:
    story, node = _setup(table, srd_content)
    state = _with(fighter((LEVEL_1,), 11), "rolled", BUILDERS)
    assert _propose(table, story, node, state, None).problems == []
    stated = _propose(table, story, node, state, FIGHTER_A_SAGE_A)
    assert any("does not type the starting equipment" in p for p in stated.problems)


def test_the_setup_screen_shows_the_starting_equipment() -> None:
    from afterworlds.api.rpg_setup import _sheet_rows

    rows = _sheet_rows({"currency": {"gp": 1}, "starting_equipment": FIGHTER_A_SAGE_A})
    labels = [r.label for r in rows]
    assert labels == ["Starting equipment", "Currency"]


# ---------------------------------------------------------------------------
# Companion bind: the GameMaster's picks, holdings exactly what they give
# ---------------------------------------------------------------------------


def _companion(table: Table, story: UUID, **updates: object) -> tuple[Any, list[str]]:
    """No starting-equipment choice unless *updates* states one: these
    tests judge what the gate asks for an unstated or stated choice."""
    proposal = _proposal(**{"starting_equipment": None, **updates})
    with table.factory() as s:
        return companions.judge(s, story, table.package, proposal, now=NOW)


COMPANION_FIGHTER_C_SAGE_B = {
    "options": {"classes.fighter": "C", SAGE: "B"},
    "purchases": [{"record_key": "equipment.adventuring_gear.rope"}],
}


def _companion_sheet(gp: int) -> dict[str, Any]:
    return (
        fighter((LEVEL_1,), 11)
        .model_copy(update={"currency": {Currency.GP: gp}})
        .model_dump(mode="json")
    )


def test_a_companion_binds_with_exactly_its_starting_holdings(
    table: Table, srd_content: Seeder, c28_gear: None
) -> None:
    from afterworlds.models.rpg import CompanionItem

    story, _ = _story(table, srd_content)
    # The builders' default holdings (a Longsword) are not its equipment.
    _, missing = _companion(table, story, sheet=_companion_sheet(204))
    assert any("starting_equipment: choose the companion's" in p for p in missing)
    assert not any("Sojourner" in p for p in missing if "starting_equipment" in p)
    _, wrong = _companion(
        table,
        story,
        sheet=_companion_sheet(204),
        starting_equipment=COMPANION_FIGHTER_C_SAGE_B,
    )
    (holdings,) = [p for p in wrong if p.startswith("holdings:")]
    assert "equipment.weapons.longsword (equipped): stated 1, expected 0" in holdings
    assert "equipment.adventuring_gear.rope: stated 0, expected 1" in holdings
    rope = (CompanionItem(record_key="equipment.adventuring_gear.rope"),)
    _, legal = _companion(
        table,
        story,
        sheet=_companion_sheet(204),
        starting_equipment=COMPANION_FIGHTER_C_SAGE_B,
        holdings=rope,
    )
    assert legal == [], legal
    with table.factory() as s, s.begin():
        sheet = companions.bind(
            s,
            story,
            table.package,
            _proposal(
                sheet=_companion_sheet(204),
                starting_equipment=COMPANION_FIGHTER_C_SAGE_B,
                holdings=rope,
            ),
            turn_id=uuid4(),
            now=NOW,
        )
    assert _items(table, sheet) == [("equipment.adventuring_gear.rope", None, 1, False)]
    with table.factory() as s:
        payload = s.execute(
            sa.select(RpgCompanionEventORM.payload).where(
                RpgCompanionEventORM.sheet_id == str(sheet)
            )
        ).scalar_one()
    assert payload["starting_equipment"] == COMPANION_FIGHTER_C_SAGE_B
    with table.factory() as s:
        loaded = load_turn_character(s, sheet, now=NOW)
    assert loaded.stored.state.currency == {Currency.GP: 204}


def test_a_c27_companion_s_holdings_are_not_judged_as_starting_equipment(
    table: Table, srd_content: Seeder, untyped_gear: Any
) -> None:
    """The selected release: the GameMaster's stated holdings bind as before
    (a Longsword); a stated choice is refused by name."""
    story, _ = _story(table, srd_content)
    _, problems = _companion(table, story)
    assert problems == []
    _, stated = _companion(
        table, story, starting_equipment={"options": {"classes.fighter": "A"}}
    )
    assert any("does not type the starting equipment" in p for p in stated), stated


# ---------------------------------------------------------------------------
# The gaps closed by the native lane (``.claude-pr/m2-native/
# gear-missing-facts.md``): weapon, armor and tool prices and pack contents,
# read from the candidate itself; a stand-in only for a negative control.
# ---------------------------------------------------------------------------

GEAR_ROOT = "equipment.adventuring_gear"
LONGSWORD = "equipment.weapons.longsword"
EXPLORERS = f"{GEAR_ROOT}.explorers_pack"


def _priced(
    index: AuthorityIndex, *where: tuple[str, str]
) -> dict[tuple[str, str], list[object]]:
    """A second price row for the Longsword at each of *where*: the recorded
    weapons table's own row, as a schema-40 table of one."""
    held = index.component("equipment.weapons", "weapons_table")
    assert held is not None
    (table,) = [f.fact for f in held.facts if isinstance(f.fact, GearCatalogueFact)]
    row = next(
        r for r in table.rows if r.component and r.component.record_key == LONGSWORD
    )
    return {w: [dataclasses.replace(table, rows=(row,))] for w in where}


def test_a_typed_weapon_price_is_bought_and_a_twice_priced_one_refused() -> None:
    """Fighter C (155 GP) + Sage B (50 GP): a Longsword at the candidate's
    weapons table (15 GP, equipment.md weapons table) leaves 190 GP and is
    one weapon. Priced by a second row, it is refused, never resolved by
    picking one."""
    recorded = {
        "options": {"classes.fighter": "C", SAGE: "B"},
        "purchases": [{"record_key": LONGSWORD}],
    }
    index = gear_index(real_index())
    judged = starting_equipment.judge(index, _fighter_sage(190), recorded, ask=True)
    assert judged.problems == ()
    assert [(g.record_key, g.quantity) for g in judged.grants] == [(LONGSWORD, 1)]
    twice = with_pending(index, _priced(index, ("equipment.armor", "armor_table")))
    (refused,) = starting_equipment.judge(
        twice, _fighter_sage(190), recorded, ask=True
    ).problems
    assert "longsword is priced by more than one typed row" in refused


def test_a_typed_pack_is_held_as_its_contents_never_twice() -> None:
    """Fighter C + Sage B buying an Explorer's Pack (10 GP), 10 Torches and 4
    Rations: the pack's typed contents (equipment.md:1445) merge with the
    loose ones (20 Torches, 14 Rations), with no pack row. Untyped (C27, or
    a pack without ``pack_contents``), a pack stays one item."""
    recorded = {
        "options": {"classes.fighter": "C", SAGE: "B"},
        "purchases": [
            {"record_key": EXPLORERS},
            {"record_key": f"{GEAR_ROOT}.torch", "quantity": 10},
            {"record_key": f"{GEAR_ROOT}.rations", "quantity": 4},
        ],
    }
    index = gear_index(real_index())
    judged = starting_equipment.judge(
        index, _fighter_sage(192, sp=9), recorded, ask=True
    )
    assert judged.problems == ()
    assert judged.funds_gp == Fraction(1929, 10)  # the pack's price, not its parts'
    assert sorted(
        (g.record_key, g.component_key, g.quantity) for g in judged.grants
    ) == [
        (GEAR_ROOT, "bedroll", 1),
        (GEAR_ROOT, "oil", 2),
        (GEAR_ROOT, "tinderbox", 1),
        (GEAR_ROOT, "waterskin", 1),
        (f"{GEAR_ROOT}.backpack", None, 1),
        (f"{GEAR_ROOT}.rations", None, 14),
        (f"{GEAR_ROOT}.rope", None, 1),
        (f"{GEAR_ROOT}.torch", None, 20),
    ]
    # A companion's holdings are compared with the contents, not the pack.
    from afterworlds.models.rpg import CompanionItem

    as_pack = [CompanionItem(record_key=EXPLORERS)]
    assert starting_equipment.holdings_problems(judged.grants, as_pack)


# ---------------------------------------------------------------------------
# The GameMaster's grants beyond the standard equipment (:847)
# ---------------------------------------------------------------------------

GRANT = {
    "reason": "You begin at level 5, so I give you a Longsword and 150 GP.",
    "items": [{"record_key": LONGSWORD}],
    "gold_pieces": 150,
}
#: As stored: each item with its component and quantity made explicit.
STORED = {
    **GRANT,
    "items": [
        {
            "record_key": LONGSWORD,
            "component_key": None,
            "quantity": 1,
            "tool_variant": None,
            "equipped": False,
        }
    ],
}


def test_a_grant_needs_its_reason_and_its_own_recipient() -> None:
    index = real_index()
    judged, evidence = starting_equipment.grants(index, [GRANT], "character:x")
    assert judged.problems == ()
    assert [(g.record_key, g.quantity, g.equipped) for g in judged.grants] == [
        (LONGSWORD, 1, False)
    ]
    assert judged.funds_gp == 150
    assert evidence == [{**STORED, "recipient": "character:x"}]
    for bad, named in [
        ({**GRANT, "reason": " "}, "gamemaster_grants.0.reason"),
        ({"reason": "a gift"}, "at least one item or some Gold Pieces"),
        ({**GRANT, "recipient": "character:y"}, "granted to 'character:y'"),
        (
            {**GRANT, "items": [{"record_key": "equipment.nothing"}]},
            "gamemaster_grants:",
        ),
        ({**GRANT, "gold_pieces": -1}, "gold_pieces"),
    ]:
        problems, _ = starting_equipment.grants(index, [bad], "character:x")
        assert any(named in p for p in problems.problems), (named, problems)
        assert problems.grants == ()


def test_granted_gold_is_counted_in_the_funds() -> None:
    """Fighter A + Sage A leave 12 GP; with 150 GP granted the sheet holds
    162 GP, and 12 GP alone is refused naming the grant."""
    recorded = {"options": {"classes.fighter": "A", SAGE: "A"}}
    index = gear_index(real_index())

    def problems(gp: int) -> tuple[str, ...]:
        return starting_equipment.judge(
            index, _fighter_sage(gp), recorded, ask=True, extra_gp=150
        ).problems

    assert problems(162) == ()
    (short,) = problems(12)
    assert "leaves 162 GP" in short and "150 GP granted by the GameMaster" in short


def test_a_hero_s_grant_is_shown_before_accept_and_created_by_it(
    table: Table, srd_content: Seeder, c28_gear: None
) -> None:
    story, node = _setup(table, srd_content)
    sheet = _hero_sheet(table, story)
    state = _with(fighter((LEVEL_1,), 11), "rolled", BUILDERS).model_copy(
        update={"currency": {Currency.GP: 161, Currency.SP: 9, Currency.CP: 8}}
    )
    candidate = _propose(table, story, node, state, FIGHTER_A_SAGE_A, grants=[GRANT])
    assert candidate.problems == [], candidate.problems
    # As stated, with the recipient stamped by code: this story's own sheet.
    assert candidate.gamemaster_grants == [{**GRANT, "recipient": f"character:{sheet}"}]
    with table.factory() as s:
        _, block = rpg_setup.render_setup_block(s, story, node, now=NOW)
        from afterworlds.api.rpg_setup import build_setup_view

        view = build_setup_view(s, story)
    assert "candidate_gamemaster_grants: [" in block
    assert view.candidate is not None
    (row,) = [r for r in view.candidate.sheet if r.label == "Granted by the GM"]
    assert GRANT["reason"] in row.value and f"character:{sheet}" in row.value
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    swords = [i for i in _items(table, sheet) if i[0] == LONGSWORD]
    assert swords == [(LONGSWORD, None, 1, False)]  # granted, not equipped
    # The evidence outlives Accept: the accepted candidate keeps it.
    with table.factory() as s:
        kept = rpg_setup.load_setup(s, node).candidate
    assert kept is not None and kept.gamemaster_grants == candidate.gamemaster_grants


@pytest.mark.parametrize("path", ["gm_led", "completed_sheet"])
def test_a_grant_is_the_only_gear_where_none_is_typed_or_imported(
    table: Table, srd_content: Seeder, path: str, untyped_gear: Any
) -> None:
    """The published release (C27) types no starting equipment, and a
    completed sheet states none: the GameMaster's explicit grant is still
    shown and created, and nothing else is (no automatic grant). Their coins
    are not reconciled, as before (C27 types no Coin Values)."""
    story, node = _setup(table, srd_content)
    candidate = _propose(
        table,
        story,
        node,
        _with(fighter((LEVEL_1,), 11), "rolled", BUILDERS),
        None,
        path=path,
        grants=[GRANT],
    )
    assert candidate.problems == [], candidate.problems
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    assert _items(table, _hero_sheet(table, story)) == [(LONGSWORD, None, 1, False)]


def test_granted_armor_is_worn_under_the_one_suit_one_shield_rule() -> None:
    """A granted Shield worn with Fighter A's Chain Mail is legal; a granted
    suit worn over it is not (equipment.md:602), on either side alone or
    across both."""
    index = gear_index(real_index())
    standard = starting_equipment.judge(
        index,
        _fighter_sage(12),
        {
            "options": {"classes.fighter": "A", SAGE: "A"},
            "equipped": [{"record_key": CHAIN}],
        },
        ask=True,
    )

    def granted(record: str) -> Any:
        grant = {**GRANT, "items": [{"record_key": record, "equipped": True}]}
        return starting_equipment.grants(index, [grant], "character:x")[0]

    shield = granted("equipment.armor.shield")
    assert shield.problems == ()
    assert [g.equipped for g in shield.grants] == [True]
    assert starting_equipment.worn_together(standard, shield) == []
    (over,) = starting_equipment.worn_together(
        standard, granted("equipment.armor.leather_armor")
    )
    assert "2 suits of armor are equipped" in over
    two = {
        **GRANT,
        "items": [
            {"record_key": "equipment.armor.shield", "equipped": True, "quantity": 2}
        ],
    }
    (alone,) = starting_equipment.grants(index, [two], "character:x")[0].problems
    assert "2 Shields are equipped" in alone


def test_the_candidate_types_no_item_twice() -> None:
    """The all-records price scan refuses nothing the candidate prices once
    (a tool kind is priced per kind: a Gaming Set of dice, a Flute)."""
    prices = starting_equipment._prices(gear_index(real_index()))  # noqa: SLF001
    assert prices and all(row is not None for row in prices.values())
    arrows = starting_equipment.Purchase(record_key=f"{GEAR_ROOT}.arrows").price_key()
    assert prices[arrows].amount == 20  # the Ammunition table, priced once


def test_ammunition_is_bought_in_whole_bundles_at_the_bundle_price() -> None:
    """The candidate's Ammunition table (the fifth price catalogue): Arrows,
    20 for 1 GP. Fighter C + Sage B (205 GP) buying 40 Arrows pays 2 GP and
    holds one stack of 40; 30 Arrows is no whole bundle and is refused."""
    arrows = f"{GEAR_ROOT}.arrows"
    index = gear_index(real_index())

    def buy(n: int, left: int) -> Any:
        recorded = {
            "options": {"classes.fighter": "C", SAGE: "B"},
            "purchases": [{"record_key": arrows, "quantity": n}],
        }
        return starting_equipment.judge(index, _fighter_sage(left), recorded, ask=True)

    judged = buy(40, 203)
    assert judged.problems == ()
    assert [(g.record_key, g.quantity) for g in judged.grants] == [(arrows, 40)]
    (refused,) = buy(30, 203).problems
    assert "sold 20 at a time" in refused


def test_a_tool_is_bought_by_its_kind_and_never_kindless() -> None:
    """Fighter C + Sage B: a Gaming Set of dice costs 1 SP (equipment.md
    tools), leaving 204.9 GP; the kind is held on the tool's own component.
    A Gaming Set with no kind has no price."""
    dice = {"record_key": "equipment.tools.gaming_set", "tool_variant": "dice"}
    recorded = {"options": {"classes.fighter": "C", SAGE: "B"}, "purchases": [dice]}
    judged = starting_equipment.judge(
        gear_index(real_index()), _fighter_sage(204, sp=9), recorded, ask=True
    )
    assert judged.problems == ()
    ((record, component, variant),) = [
        (g.record_key, g.component_key, g.tool_variant) for g in judged.grants
    ]
    assert (record, component, variant) == (
        "equipment.tools.gaming_set",
        "gaming_set",
        ToolVariant.DICE,
    )
    kindless = {**recorded, "purchases": [{"record_key": dice["record_key"]}]}
    (refused,) = _problems(kindless, _fighter_sage(205))
    assert "gaming_set has no fixed price" in refused


def test_a_grant_to_another_recipient_blocks_accept_and_writes_nothing(
    table: Table, srd_content: Seeder, c28_gear: None
) -> None:
    story, node = _setup(table, srd_content)
    state = _with(fighter((LEVEL_1,), 11), "rolled", BUILDERS).model_copy(
        update={"currency": {Currency.GP: 161, Currency.SP: 9, Currency.CP: 8}}
    )
    other = {**GRANT, "recipient": "companion:Ser Bram"}
    candidate = _propose(table, story, node, state, FIGHTER_A_SAGE_A, grants=[other])
    assert any("granted to 'companion:Ser Bram'" in p for p in candidate.problems)
    with pytest.raises(rpg_setup.SetupInvalidError), table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    assert _items(table, _hero_sheet(table, story)) == []


def test_a_stored_sheet_never_gains_starting_equipment_later(
    table: Table,
    srd_content: Seeder,
    monkeypatch: pytest.MonkeyPatch,
    untyped_gear: Any,
) -> None:
    """Accepted under C27 with no holdings, then read under a binding that
    types starting equipment: reload and a retried Accept add nothing. Any
    missing gear is an explicit grant, never implicit."""
    story, node = _setup(table, srd_content)
    state = _with(fighter((LEVEL_1,), 11), "rolled", BUILDERS)
    candidate = _propose(table, story, node, state, None)
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    sheet = _hero_sheet(table, story)
    assert _items(table, sheet) == []
    real, typed_reads = untyped_gear, []  # the unpatched (C28) reader

    def typed(*a: Any, **k: Any) -> AuthorityIndex:
        typed_reads.append(1)
        return gear_index(real(*a, **k))

    for module in READERS:
        monkeypatch.setattr(module, "authority_index", typed)
    with table.factory() as s:
        load_turn_character(s, sheet, now=NOW)
    assert typed_reads  # the reload really read the typed binding
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    assert _items(table, sheet) == []


def test_a_companion_s_grant_is_in_its_holdings_and_bound_event(
    table: Table, srd_content: Seeder, c28_gear: None
) -> None:
    from afterworlds.models.rpg import CompanionItem

    story, _ = _story(table, srd_content)
    rope = CompanionItem(record_key="equipment.adventuring_gear.rope")
    sword = CompanionItem(record_key=LONGSWORD)
    common = {
        "sheet": _companion_sheet(354),
        "starting_equipment": COMPANION_FIGHTER_C_SAGE_B,
        "gamemaster_grants": [GRANT],
    }
    _, without = _companion(table, story, holdings=(rope,), **common)
    assert any(f"{LONGSWORD}: stated 0, expected 1" in p for p in without), without
    _, legal = _companion(table, story, holdings=(rope, sword), **common)
    assert legal == [], legal
    with table.factory() as s, s.begin():
        sheet = companions.bind(
            s,
            story,
            table.package,
            _proposal(holdings=(rope, sword), **common),
            turn_id=uuid4(),
            now=NOW,
        )
    assert _items(table, sheet) == [
        ("equipment.adventuring_gear.rope", None, 1, False),
        (LONGSWORD, None, 1, False),
    ]
    with table.factory() as s:
        payload = s.execute(
            sa.select(RpgCompanionEventORM.payload).where(
                RpgCompanionEventORM.sheet_id == str(sheet)
            )
        ).scalar_one()
    name = _proposal().name.strip()
    assert payload["gamemaster_grants"] == [
        {**STORED, "recipient": f"companion:{name}"}
    ]


def test_a_c27_companion_s_grant_is_refused_not_doubled(
    table: Table, srd_content: Seeder, untyped_gear: Any
) -> None:
    story, _ = _story(table, srd_content)
    _, problems = _companion(table, story, gamemaster_grants=[GRANT])
    assert any("holdings are already your statement" in p for p in problems), problems


def test_doffed_armor_is_written_by_cas_and_reloads_unworn(
    table: Table, srd_content: Seeder, c28_gear: None
) -> None:
    """The hero accepted wearing Chain Mail doffs it outside an encounter:
    the Turn's item write (``_apply_item_effects``) records it once, a reload
    no longer wears it, and a replay at the read revision is stale."""
    import dataclasses

    from afterworlds.pipeline.orchestrator.service import OrchestratorService
    from afterworlds.pipeline.rpg import don_doff
    from afterworlds.services.dnd5e_state.errors import StaleRevisionError

    story, node = _setup(table, srd_content)
    state = _with(fighter((LEVEL_1,), 11), "rolled", BUILDERS).model_copy(
        update={"currency": {Currency.GP: 11, Currency.SP: 9, Currency.CP: 8}}
    )
    candidate = _propose(table, story, node, state, FIGHTER_A_SAGE_A)
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    sheet = _hero_sheet(table, story)
    with table.factory() as s:
        loaded = load_turn_character(s, sheet, now=NOW)
    # The seeded package lacks the rule's record: read it from the
    # candidate's whole gear surface over the full SRD view.
    timed = dataclasses.replace(loaded, index=gear_index(real_index()))
    (chain,) = [i for i in timed.items if i.record_key == CHAIN]
    effect, record = don_doff.change(
        timed, chain.item_id, don=False, in_encounter=False
    )
    assert record["minutes"] == 5
    with table.factory() as s, s.begin():
        OrchestratorService._apply_item_effects(s, (effect,), timed, ())
    assert (CHAIN, None, 1, False) in _items(table, sheet)
    with table.factory() as s:
        reloaded = load_turn_character(s, sheet, now=NOW)
    assert reloaded.index is not None
    assert _worn_armor(reloaded, reloaded.index) == []
    with pytest.raises(StaleRevisionError), table.factory() as s, s.begin():
        OrchestratorService._apply_item_effects(s, (effect,), timed, ())
