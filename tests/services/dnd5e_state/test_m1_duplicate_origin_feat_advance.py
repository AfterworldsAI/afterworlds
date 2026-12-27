"""CRD Issue 15d (#231) M1 AC2: a level is not gained on a sheet holding a
non-repeatable Origin feat twice; the sheet's offered removal puts it right,
and the level is then gained and survives reload.

A Soldier Fighter 1 (Savage Attacker from the background) with 300 XP and a
second Savage Attacker recorded. "A feat can be taken only once unless its
description states otherwise in a 'Repeatable' subsection" (``feats.md``:17);
Savage Attacker has none (``grants._states_repeatable``). Level 2 needs 300
XP (``character-creation.md`` "Level Advancement"). Production route:
``rpg_sheet.review`` / ``rpg_sheet.advance`` and the API seam's
``read_sheet_view`` / ``run_sheet_repair``.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
)
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.services.dnd5e_state.errors import InvalidStateError
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import rebackgrounded, with_legal_grants
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_m1_feat_legality import _request
from tests.services.dnd5e_state.test_sheet_advancement import advance, with_xp
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded, review
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter

Seeder = Callable[..., None]
SOLDIER = "character_origins.soldier"
SAVAGE = "feats.savage_attacker"
DUPLICATE = f"{SAVAGE}'s has none"
F_STYLE = GrantSource(
    record_key="classes.fighter.fighting_style", component_key="fighting_style"
)


def soldier_fighter() -> Dnd5eCharacterState:
    """A legal Soldier Fighter 1 at 300 XP: Constitution 13 untouched (the
    Soldier's +2 Strength, +1 Dexterity), so its maximum is 11."""
    index = selected_index()
    state = with_legal_grants(
        index, rebackgrounded(index, fighter((LEVEL_1,), 11), SOLDIER)
    )
    scores = GrantSource(record_key=SOLDIER, component_key="ability_scores")
    return with_xp(
        state.model_copy(
            update={
                "ability_adjustments": (
                    AbilityAdjustment(
                        ability=AbilityScore.STRENGTH, amount=2, source=scores
                    ),
                    AbilityAdjustment(
                        ability=AbilityScore.DEXTERITY, amount=1, source=scores
                    ),
                )
            }
        ),
        300,
    )


def twice(state: Dnd5eCharacterState) -> Dnd5eCharacterState:
    """*state* with Savage Attacker selected a second time."""
    return state.model_copy(
        update={
            "feats": (
                *(state.feats or ()),
                FeatSelection(feat_record_key=SAVAGE, source=F_STYLE),
            )
        }
    )


def test_the_legal_soldier_fighter_gains_level_2(
    table: Table, srd_content: Seeder
) -> None:
    """Control: the same sheet without the second selection is in order."""
    legal = soldier_fighter()
    assert [f.feat_record_key for f in legal.feats or ()].count(SAVAGE) == 1
    assert fl.blocking(selected_index(), legal) == ()
    story, sheet = in_story(table, srd_content, legal)
    assert review(table, story).advancement_blockers == ()
    assert advance(table, story).maximum_to == 18  # 11 + 6 + 1
    revision, state = reloaded(table, sheet)
    assert revision == 2 and len(state.level_history or ()) == 2


def test_a_duplicate_origin_feat_blocks_the_level_until_the_offered_removal(
    table: Table, srd_content: Seeder
) -> None:
    old = twice(soldier_fighter())
    wrong, *_ = fl.blocking(selected_index(), old)
    assert DUPLICATE in wrong.detail  # the repeatable guard, not another fault
    story, sheet = in_story(table, srd_content, old)

    (blocker,) = review(table, story).advancement_blockers
    assert blocker.startswith("Repair this sheet's feats") and DUPLICATE in blocker
    with pytest.raises(InvalidStateError) as caught:
        advance(table, story)
    assert DUPLICATE in str(caught.value)
    assert reloaded(table, sheet) == (1, old)  # nothing written

    view = seam.read_sheet_view(table.factory, story)
    offered = {f.key for f in view.grant_findings if f.removable and SAVAGE in f.key}
    # The feat guard offers only the second copy (index 1): the background's
    # stays. The Fighting Style check names that same copy from its side.
    ours = f"{fl.PREFIX}feat:1:{SAVAGE}"
    assert {k for k in offered if k.startswith(fl.PREFIX)} == {ours}
    seam.run_sheet_repair(table.factory, story, _request(1, (), (ours,)))
    revision, repaired = reloaded(table, sheet)
    assert revision == 2
    assert [f.feat_record_key for f in repaired.feats or ()].count(SAVAGE) == 1
    assert review(table, story).advancement_blockers == ()

    done = advance(table, story, revision=2)
    assert done.maximum_to == 18
    revision, state = reloaded(table, sheet)
    assert revision == 3 and len(state.level_history or ()) == 2
    assert fl.failures(selected_index(), state) == ()
