"""CRD Issue 15d (#231) M1 AC2: the setup Writer prompt v4 asks for the
background's ability score increase, records it on the generated scores
without counting it twice, and leaves a feat's own increase to the setup
screen (asi30), as ``rpg_setup._judge`` words those problems.

Source: ``character-creation.md``:483 ("After assigning your ability scores,
adjust them according to your background ... increase one of those scores by
2 and a different one by 1, or increase all three by 1. None of these
increases can raise a score above 20.")."""

from __future__ import annotations

from afterworlds.ingestion.mechanical.representation import AbilityIncreaseChoiceFact
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.pipeline.rpg.setup_writer import RpgSetupWriterService
from tests.services.dnd5e_state.builders import real_index


def test_the_setup_prompt_v4_asks_for_the_background_increase_once() -> None:
    prompt = RpgSetupWriterService()._system_prompt
    assert "*Version: v8*" in prompt and "v4 (26 December 2026" in prompt
    assert "before any increase" in prompt
    assert "+2 to one and +1 to a different one of those three, or +1 to all three" in (
        prompt
    )
    assert "never add it to `ability_scores` as well: that counts it twice" in prompt
    assert "a background's `ability_scores` component" in prompt
    # The component the prompt names is the one every SRD background's
    # increase is keyed by on the bound rules.
    for background in ("acolyte", "criminal", "sage", "soldier"):
        keys = [
            k
            for k, _ in fl._component(
                real_index(),
                f"character_origins.{background}",
                AbilityIncreaseChoiceFact,
            )
        ]
        assert keys == ["ability_scores"], background


def test_the_setup_prompt_v4_leaves_a_feats_increase_to_the_setup_screen() -> None:
    prompt = RpgSetupWriterService()._system_prompt
    assert (
        "the Sojourner picks it on the setup screen before Accept; leave it out "
        "of the proposal"
    ) in prompt
    assert "keep `candidate_feats` and `candidate_ability_adjustments` verbatim" in (
        prompt
    )
    assert (
        "Apart from an origin choice or a feat's own ability score increase "
        "(the setup screen offers both)"
    ) in prompt


def test_the_setup_prompt_v5_asks_for_the_method_and_never_infers_it() -> None:
    """#231 M2: a GM-led build asks which ability-generation method the
    Sojourner used and records their answer; code names it until then."""
    prompt = RpgSetupWriterService()._system_prompt
    assert "*Version: v8*" in prompt and "v5 (30 December 2026" in prompt
    assert "record their answer as `ability_score_method`" in prompt.replace(
        "Record their answer", "record their answer"
    )
    assert "Never work the method out from the scores, and never roll for them" in (
        prompt
    )
    assert "leave `ability_score_method` out: code names it in `candidate_problem`" in (
        prompt
    )
    assert "A `completed_sheet` records `ability_score_method` only if" in prompt
