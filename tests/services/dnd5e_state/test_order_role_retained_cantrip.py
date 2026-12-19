"""CRD Issue 15d (#231) M1, #253: repairing an Order role through the
sheet's own path may keep the cantrip only the replaced role cited.

A Cleric records both Protector's training and Guidance as Thaumaturge's
cantrip. The repair offers Thaumaturge with Guidance; confirming it removes
the Protector training, keeps Guidance once, cited to the role, and leaves
nothing to repair after reload.
"""

from __future__ import annotations

from collections.abc import Callable

from afterworlds.api import rpg_sheet as seam
from afterworlds.models.dnd5e_state import GrantSource
from afterworlds.pipeline.rpg import order_roles
from afterworlds.pipeline.rpg.grants import chosen_option
from tests.pipeline.rpg.test_champion_c24 import c24_index
from tests.pipeline.rpg.test_order_cantrip_evidence import _access
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_order_role_sheet import (
    GUIDANCE,
    ORDER,
    PROTECTOR,
    THAUMATURGE,
    _cleric,
    _request,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]


def test_both_roles_recorded_keeps_guidance_through_the_sheet(
    table: Table, srd_content: Seeder
) -> None:
    trained, _ = order_roles.chosen(c24_index(), _cleric(), (PROTECTOR,))
    both = trained.model_copy(
        update={
            "spell_access": (
                *(trained.spell_access or ()),
                _access("thaumaturge", GUIDANCE),
            )
        }
    )
    story, sheet = in_story(table, srd_content, both)
    view = seam.read_sheet_view(table.factory, story)
    (offer,) = [c for c in view.grant_choices if c.source == ORDER]
    assert THAUMATURGE in [o.key for o in offer.options]

    done = seam.run_sheet_repair(table.factory, story, _request(1, True, [THAUMATURGE]))
    assert (done.sheet_revision, done.problems, done.grant_problems) == (2, [], [])
    _, after = reloaded(table, sheet)
    guidance = [a for a in after.spell_access or () if a.spell_record_key == GUIDANCE]
    assert [a.source for a in guidance] == [
        GrantSource(record_key=ORDER, component_key="thaumaturge")
    ]
    assert not chosen_option(c24_index(), after, ORDER, "protector")
    assert order_roles.failures(c24_index(), after) == ()
