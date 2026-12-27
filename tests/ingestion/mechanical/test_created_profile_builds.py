"""CRD Issue 15d (#231) M1: the creators ``created_profile_builds`` seeds
pass the setup's own validation on the published C27 store, with nothing
left to choose, and hold the creating spell.

The judgement is ``rpg_setup._judge`` -- ``validate_candidate``'s problems
(every AC2 check, including ``feat_legality.blocking`` and
``starting_xp_failures``; an unmade feat or background increase is a
problem, so Accept waits for it) and its notes (where a feat's own increase,
chosen on the sheet after setup, would show) -- on the store's own
binding."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.services import rpg_setup
from tests.ingestion.mechanical.created_profile_builds import (
    CONCENTRATION,
    CREATOR,
    creator,
    sustaining,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    NOW,
    PACKAGE,
    client,
    g1_store,
)
from tests.services.dnd5e_state.builders import real_index

__all__ = ["client", "g1_store"]  # fixtures used by pytest


def _judged(
    client: TestClient, state: Dnd5eCharacterState
) -> tuple[list[str], list[str]]:
    with client.app.state.session_factory() as s:
        binding, problems, notes = rpg_setup._judge(
            s, PACKAGE, state.model_dump(mode="json"), [], now=NOW
        )
    assert binding is not None
    return problems, notes


@pytest.mark.parametrize("spell", sorted(CREATOR))
def test_each_creator_passes_setup_with_its_spell_and_nothing_to_choose(
    client: TestClient, spell: str
) -> None:
    effect = sustaining(spell) if CONCENTRATION[spell] else None
    state = creator(real_index(), spell, effect)
    assert _judged(client, state) == ([], [])
    assert spell in {a.spell_record_key for a in state.spell_access or ()}
    raised = {a.source.record_key for a in state.ability_adjustments or ()}
    assert "character_origins.sage" in raised


def test_a_wrong_maximum_and_a_new_characters_missing_xp_are_problems(
    client: TestClient,
) -> None:
    """Negative controls: the judgement is live, not vacuous."""
    state = creator(real_index(), "spells.summon_dragon")
    assert state.hit_points is not None
    wrong = state.model_copy(
        update={
            "hit_points": state.hit_points.model_copy(
                update={"current": 46, "maximum": 46}
            )
        }
    )
    problems, _ = _judged(client, wrong)
    assert any("hit_points.maximum" in p for p in problems), problems
    problems, _ = _judged(client, state.model_copy(update={"experience_points": 0}))
    assert any("begins with 48000 XP" in p for p in problems), problems


def test_an_unmade_background_increase_is_a_setup_problem(client: TestClient) -> None:
    """Without the Sage's increase the Sojourner still owes a choice: setup
    names it as a problem, so Accept waits for the pick, and no "after
    setup" note is left for it."""
    state = creator(real_index(), "spells.find_steed")
    bare = state.model_copy(update={"ability_adjustments": ()})
    problems, notes = _judged(client, bare)
    assert [p for p in problems if "character_origins.sage" in p] == problems
    assert len(problems) == 1, problems
    assert not any("character_origins.sage" in n for n in notes), notes
