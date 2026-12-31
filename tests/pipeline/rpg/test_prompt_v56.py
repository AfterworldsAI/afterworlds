"""#231 M2 integration: the adjudication prompt v56 tells the GameMaster
whose choices are whose (the Sojourner's on a shown roll, their standing
preference on a hidden one; a companion's always the GameMaster's), the
reached features with their hidden-roll defaults, and every operation a
companion may take, as production loads it."""

from __future__ import annotations

from afterworlds.pipeline.rpg.capability import COMPANION_OPERATIONS
from afterworlds.pipeline.rpg.service import load_adjudication_prompt


def _prompt() -> str:
    return " ".join(load_adjudication_prompt().split())


def test_v56_states_the_controller_and_visibility_rules() -> None:
    prompt = _prompt()
    # v56 stays in the version history under v57 (#231 M2 Retaliation offers).
    assert "*Version: v57 (CRD Issue 15d, #231 M2 Retaliation offers" in prompt
    assert "; v56 (CRD Issue 15d, #231 M2 integration" in prompt
    for text in (
        "On a hidden roll it never asks: it applies the standing preference",
        "Every such choice is yours, whatever the roll's visibility",
        "`decide_companion_choice` tool alone",
        "a companion's consent is yours, the Sojourner's character's is theirs",
        "Hidden default: keep. With the Sojourner's `take_higher` preference",
        "a creature arriving with `join_encounter` brings no swap",
        "**Savage Attacker** (feat)",
        "**Uncanny Metabolism** (Monk)",
        "**Tactical Mind** (Fighter)",
        "the engine refuses another Initiative for that character",
        "Set `drag` (`{kind, subject_id}`)",
        "give `grasp_part`",
        "state the count in `grasp_parts`",
        "Storm's Thunder (Giant Ancestry)",
        "goes in `gamemaster_grants`",
    ):
        assert text in prompt, text


def test_the_companion_section_names_every_companion_operation() -> None:
    prompt = _prompt()
    section = prompt[prompt.index("### Classed companions") :]
    section = section[: section.index("### A Primal Knowledge specialty")]
    named = {
        "weapon_attack": "a weapon attack",
        "saving_throw": "a saving throw",
        "death_saving_throw": "a Death Saving Throw",
        "rage": "Rage",
        "rest": "a rest step",
        "begin_turn": "its turn's edges",
        "end_turn": "its turn's edges",
    }
    for operation in COMPANION_OPERATIONS:
        assert named.get(operation, f"`{operation}`") in section, operation
