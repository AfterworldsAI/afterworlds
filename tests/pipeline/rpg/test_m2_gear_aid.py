"""#231 M2 gear: a held item aiding a check (``aid_item_id``,
:mod:`afterworlds.pipeline.rpg.gear_aid`).

The Crowbar's Advantage (``equipment.md``:1396), the Book's and the Map's +5
(:1336, :1548) are the C28 candidate's own facts, asserted recorded in the
selected C28 index; C27 types none, so the aid refuses there.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import fact_from_payload
from afterworlds.pipeline.rpg import checks
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from tests.pipeline.rpg import c28_pending
from tests.pipeline.rpg.test_bounded_checks import _op
from tests.pipeline.rpg.test_grapple_route import recertified  # noqa: F401 - fixture
from tests.rpg_characters import item, srd_character
from tests.services.dnd5e_state.builders import legal_character, real_index

GEAR = "equipment.adventuring_gear"
CROWBAR, BOOK, MAP = f"{GEAR}.crowbar", f"{GEAR}.book", f"{GEAR}.map"


def _candidate(record: str) -> list[object]:
    component = record.rpartition(".")[2]
    return [
        fact_from_payload(e["fact"])
        for e in c28_pending._entries()  # noqa: SLF001
        if (e["record_key"], e["component_key"]) == (record, component)
        and e["fact"]["family"] in ("advantage", "item_check_bonus")
    ]


def _hero(*items: Any, typed: bool = True) -> Any:
    index = real_index()
    if typed:
        index = c28_pending.recorded(
            index,
            {(r, r.rpartition(".")[2]): _candidate(r) for r in (CROWBAR, BOOK, MAP)},
        )
    else:  # as C27: no aid typed
        index = c28_pending.without_families(index, "advantage", "item_check_bonus")
    state = legal_character(real_index(), "classes.fighter", 1)
    return srd_character(state, items=items, index=index)


def _check(hero: Any, held: Any, ability: str, skill: str | None) -> Any:
    proposal = _op(
        "difficulty_check", ability=ability, skill=skill, difficulty="medium"
    ).model_copy(update={"aid_item_id": held.item_id})
    return checks.prepare(proposal, hero)


def test_a_crowbar_gives_advantage_on_a_strength_check_only() -> None:
    crowbar = item(CROWBAR)
    hero = _hero(crowbar)
    plain = checks.prepare(
        _op("difficulty_check", ability="strength", skill=None, difficulty="medium"),
        hero,
    )
    aided = _check(hero, crowbar, "strength", None)
    assert CROWBAR in aided.advantage_sources
    assert CROWBAR not in plain.advantage_sources
    assert aided.bonus == plain.bonus  # Advantage, never a number
    assert f"item:{CROWBAR}" in aided.authorities
    athletics = _check(hero, crowbar, "strength", "athletics")
    assert CROWBAR in athletics.advantage_sources
    with pytest.raises(AdjudicationRefusal) as caught:
        _check(hero, crowbar, "dexterity", None)
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "types nothing for a dexterity check" in caught.value.detail


@pytest.mark.parametrize(
    ("record", "ability", "skill"),
    [(BOOK, "intelligence", "history"), (MAP, "wisdom", "survival")],
)
def test_a_book_or_a_map_adds_five_to_its_skills(
    record: str, ability: str, skill: str
) -> None:
    held = item(record)
    hero = _hero(held)
    plain = checks.prepare(
        _op("difficulty_check", ability=ability, skill=skill, difficulty="medium"),
        hero,
    )
    aided = _check(hero, held, ability, skill)
    assert aided.bonus == plain.bonus + 5
    assert aided.breakdown[record.rpartition(".")[2]] == 5
    assert f"item:{record}" in aided.authorities
    assert not aided.advantage_sources or record not in aided.advantage_sources


# The C27 half strips typed families, which the certification gate would refuse
# first; recertify so the typed-family refusal itself is what is asserted.
@pytest.mark.usefixtures("recertified")
def test_the_wrong_skill_an_unheld_item_and_c27_refuse() -> None:
    book = item(BOOK)
    hero = _hero(book)
    with pytest.raises(AdjudicationRefusal) as caught:
        _check(hero, book, "wisdom", "survival")
    assert "types nothing" in caught.value.detail
    with pytest.raises(AdjudicationRefusal) as caught:
        _check(hero, item(MAP), "wisdom", "survival")
    assert caught.value.kind is RefusalKind.MISSING_STATE
    with pytest.raises(AdjudicationRefusal) as caught:
        _check(_hero(book, typed=False), book, "intelligence", "history")
    assert "types nothing" in caught.value.detail
    from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter

    off_check = _op("dodge").model_copy(update={"aid_item_id": book.item_id})
    with pytest.raises(AdjudicationRefusal) as caught:
        D20RulesSystemAdapter().require_supported(off_check, hero)
    assert "only on a check" in caught.value.detail
    sword = item("equipment.weapons.longsword")
    with pytest.raises(AdjudicationRefusal) as caught:
        _check(_hero(sword), sword, "strength", None)
    assert "only adventuring gear" in caught.value.detail
