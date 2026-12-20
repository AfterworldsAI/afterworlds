"""CRD Issue 15d (#231) M1 AC2: class and role cantrip repair offers.

Reported open after #253: the class-cantrip offers excluded every known
cantrip. On base ``0eecdc10`` that was two faults in opposite directions,
plus an unjudged sibling:

* a cantrip only a faulty role held (which the role pick replaces) was not
  offered to an off-list class cantrip in the same request;
* "Keep X" was offered while X was known from a legal class entry, so the
  repair wrote X twice and judged the result clean;
* a cantrip cited to an Order role the character never gained (a Wizard's
  Thaumaturge cantrip) was judged by nobody.

Offers now exclude only cantrips an entry no pick moves already knows, and
the result of every pick is checked: each placed cantrip is known once.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.models.dnd5e_state import Dnd5eCharacterState, GrantSource, SpellAccess
from afterworlds.pipeline.rpg import order_roles
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.test_champion_c24 import c24_index
from tests.pipeline.rpg.test_order_cantrip_evidence import _access
from tests.services.dnd5e_state.builders import legal_character
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_order_role_sheet import (
    GUIDANCE,
    ORDER,
    PROTECTOR,
    THAUMATURGE,
    _cleric,
    _request,
)
from tests.services.dnd5e_state.test_origin_setup import class_cantrip
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
CLERIC = "classes.cleric"
OWN = class_cantrip(CLERIC)


def _cls(spell: str, component: str | None = None) -> SpellAccess:
    return SpellAccess(
        pool_id=CLERIC,
        spell_record_key=spell,
        mode="cantrip_known",
        source=GrantSource(record_key=CLERIC, component_key=component),
    )


def _key(old: str, new: str, component: str | None = None) -> str:
    return f"{order_roles.CANTRIP_PREFIX}{CLERIC}:{component or '-'}:{old}:{new}"


def _offered(state: Dnd5eCharacterState) -> set[str]:
    return {o.key for c in order_roles.choices(c24_index(), state) for o in c.options}


def _known(state: Dnd5eCharacterState, spell: str) -> int:
    return sum(
        a.spell_record_key == spell and a.mode == "cantrip_known"
        for a in state.spell_access or ()
    )


def _both_roles(*access: SpellAccess) -> Dnd5eCharacterState:
    """Protector's training and Guidance as Thaumaturge's cantrip: the role
    is faulty, and any role pick replaces both roles' entries."""
    trained, _ = order_roles.chosen(c24_index(), _cleric(), (PROTECTOR,))
    return trained.model_copy(
        update={
            "spell_access": (
                *(trained.spell_access or ()),
                _access("thaumaturge", GUIDANCE),
                *access,
            )
        }
    )


# -- a cantrip a faulty role holds may go to the class in the same request --


def test_a_cantrip_the_role_pick_frees_is_offered_to_the_class() -> None:
    state = _both_roles(_cls("spells.fire_bolt"))
    assert _key("spells.fire_bolt", GUIDANCE) in _offered(state)
    after, _ = order_roles.chosen(
        c24_index(), state, (PROTECTOR, _key("spells.fire_bolt", GUIDANCE))
    )
    assert _known(after, GUIDANCE) == 1
    assert order_roles.failures(c24_index(), after) == ()


@pytest.mark.parametrize(
    "keys",
    [
        # The role entry is left standing: Guidance would be known twice.
        (_key("spells.fire_bolt", GUIDANCE),),
        # Thaumaturge keeps Guidance, and the class takes it as well.
        (THAUMATURGE, _key("spells.fire_bolt", GUIDANCE)),
    ],
    ids=["role-left-standing", "both-take-it"],
)
def test_a_cantrip_known_twice_by_the_result_is_refused(keys: tuple[str, ...]) -> None:
    state = _both_roles(_cls("spells.fire_bolt"))
    with pytest.raises(InvalidStateError) as caught:
        order_roles.chosen(c24_index(), state, keys)
    assert "would be known twice" in str(caught.value)


# -- "Keep" is not offered for a cantrip a legal entry already knows --------


def test_keep_is_not_offered_for_a_cantrip_a_legal_class_entry_knows() -> None:
    state = _cleric(_cls(OWN, "spellcasting"))
    assert _known(state, OWN) == 2
    offered = _offered(state)
    assert _key(OWN, OWN, "spellcasting") not in offered
    others = {k for k in offered if k.startswith(_key(OWN, "", "spellcasting"))}
    assert others and all(not k.endswith(f":{OWN}") for k in others)
    with pytest.raises(InvalidStateError):
        order_roles.chosen(c24_index(), state, (_key(OWN, OWN, "spellcasting"),))
    pick = sorted(others)[0]
    after, _ = order_roles.chosen(c24_index(), state, (pick, PROTECTOR))
    assert _known(after, OWN) == 1
    assert order_roles.failures(c24_index(), after) == ()


def test_keep_is_still_offered_when_only_the_citation_was_wrong() -> None:
    """Control: the faulty entry is the only one knowing it."""
    state = _cleric(_cls("spells.mending", "spellcasting"))
    assert _key("spells.mending", "spells.mending", "spellcasting") in _offered(state)


def test_a_cantrip_a_legal_class_entry_knows_is_not_offered_in_place() -> None:
    """Control: the class's own legal cantrip survives every pick."""
    state = _cleric(_cls("spells.fire_bolt"))
    assert _key("spells.fire_bolt", OWN) not in _offered(state)


# -- a role cantrip from an Order never gained ------------------------------


def test_a_role_cantrip_without_the_order_is_named_and_removable() -> None:
    index = c24_index()
    wizard = legal_character(index, "classes.wizard", 1)
    invented = _access("thaumaturge", GUIDANCE)
    state = wizard.model_copy(
        update={"spell_access": (*(wizard.spell_access or ()), invented)}
    )
    (failure,) = [f for f in order_roles.failures(index, state) if GUIDANCE in f.detail]
    assert failure.code is FailureCode.INCONSISTENT
    assert "has not gained" in failure.detail
    remove = f"{order_roles.CANTRIP_PREFIX}{ORDER}:thaumaturge:{GUIDANCE}:"
    assert _offered(state) >= {remove}
    after, changes = order_roles.chosen(index, state, (remove,))
    assert invented not in (after.spell_access or ())
    assert changes and "removed" in changes[0]
    assert not [f for f in order_roles.failures(index, after) if GUIDANCE in f.detail]


def test_a_gained_thaumaturge_cantrip_is_not_named() -> None:
    """Control: the Cleric's own recorded role."""
    state = _cleric(_access("thaumaturge", GUIDANCE))
    assert order_roles.failures(c24_index(), state) == ()


# -- through the sheet's repair path ---------------------------------------


def test_the_freed_cantrip_reaches_the_class_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _both_roles(_cls("spells.fire_bolt")))
    view = seam.read_sheet_view(table.factory, story)
    offers = {o.key for c in view.grant_choices for o in c.options}
    pick = _key("spells.fire_bolt", GUIDANCE)
    assert {pick, PROTECTOR} <= offers
    preview = seam.run_sheet_repair(
        table.factory, story, _request(1, False, [PROTECTOR, pick])
    )
    assert preview.sheet_revision == 1
    done = seam.run_sheet_repair(
        table.factory, story, _request(1, True, [PROTECTOR, pick])
    )
    assert (done.sheet_revision, done.problems, done.grant_problems) == (2, [], [])
    _, after = reloaded(table, sheet)
    guidance = [a for a in after.spell_access or () if a.spell_record_key == GUIDANCE]
    assert [a.source for a in guidance] == [GrantSource(record_key=CLERIC)]
