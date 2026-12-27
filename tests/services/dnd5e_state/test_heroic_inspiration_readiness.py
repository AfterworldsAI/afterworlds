"""CRD Issue 15d (#231): a sheet that records no Heroic Inspiration.

The 2b state model keeps a missing ``heroic_inspiration`` distinct from
``False`` (F12), and readiness requires the family of every character.
ADR-015c admits a character to play only when readiness passes, so setup
names a candidate recording none and accepts the same sheet once it records
it. No supported path writes it back to unrecorded: the rest's effect sets
only true or false (``tests/pipeline/rpg/test_rest.py``). A sheet stored
without it out of band fails every delivered Turn closed, naming it
(``tests/pipeline/orchestrator/test_rage_turn.py``).
"""

from __future__ import annotations

from collections.abc import Callable

from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_primal_knowledge_exchange import human_barbarian
from tests.services.dnd5e_state.test_sheet_revision import candidate_problems, seeded

Seeder = Callable[..., None]


def test_setup_names_a_human_recording_no_heroic_inspiration(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    human = human_barbarian()
    assert human.heroic_inspiration is False
    recorded = candidate_problems(table, human)
    unrecorded = candidate_problems(
        table, human.model_copy(update={"heroic_inspiration": None})
    )
    # Order-free: readiness is named before legality (the fixture's 900 XP at
    # level 2 is not a new character's, #231 AC2).
    assert sorted(unrecorded) == sorted(
        [*recorded, "missing_state at heroic_inspiration: not recorded"]
    )
    assert not any("heroic_inspiration" in p for p in recorded)
