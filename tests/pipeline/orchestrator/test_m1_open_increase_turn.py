"""CRD Issue 15d (#231) M1 AC2: play never reads an ability score a mandatory
increase the sheet does not record could raise (``open_increases``).

A background's increase (``character-creation.md``:162) or a held feat's
(Grappler, ``feats.md``) left unrecorded would read the score low. On a
delivered Turn through the orchestrator and the real adjudication pass on
the selected release, a check of an ability the open increase may raise
fails closed before any die, nothing written; shown, the player is told
which choice to make on the sheet; hidden, only the refusal's kind.
Negative controls: a check of an ability the open increase cannot reach
plays, and the refused check plays once the sheet's own pick path records
the increase.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

import pytest

from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
)
from afterworlds.models.enums import RollVisibility
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import feat_legality, grants, open_increases
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.orchestrator.test_m1_contributor_turns import _Pass
from tests.pipeline.orchestrator.test_relentless_fall_turn import (
    _stored,
    rolled,  # noqa: F401 (the backend-dice fixture)
)
from tests.pipeline.rpg.test_rage import selected_index
from tests.pipeline.rpg.test_weapon_attacks import CLUB, _creature
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

SAGE = "character_origins.sage/ability_scores"
GRAPPLER = "feats.grappler"
GRAPPLER_INCREASE = f"{GRAPPLER}/ability_score_increase"
WIZ_ASI = GrantSource(
    record_key="classes.wizard.ability_score_improvement",
    component_key="ability_score_improvement",
)
#: ability -> a skill checked with it
SKILL = {
    "strength": "athletics",
    "intelligence": "investigation",
    "charisma": "persuasion",
}


def _bare_sage() -> Dnd5eCharacterState:
    """A legal Sage Wizard 1 whose background increase (Constitution,
    Intelligence or Wisdom) is unrecorded."""
    state = legal_character(selected_index(), "classes.wizard", 1)
    return state.model_copy(update={"ability_adjustments": ()})


def _grappler(*, increase: bool) -> Dnd5eCharacterState:
    """A legal Wizard 4 that took Grappler through its Ability Score
    Improvement, Grappler's own +1 (Strength or Dexterity) recorded or not."""
    state = legal_character(
        selected_index(), "classes.wizard", 4, subclass="classes.wizard.evoker"
    )
    raised = AbilityAdjustment(
        ability=AbilityScore.STRENGTH,
        amount=1,
        source=GrantSource(record_key=GRAPPLER, component_key="ability_score_increase"),
    )
    return state.model_copy(
        update={
            "feats": (
                *(state.feats or ()),
                FeatSelection(feat_record_key=GRAPPLER, source=WIZ_ASI),
            ),
            "ability_adjustments": (
                *(state.ability_adjustments or ()),
                *((raised,) if increase else ()),
            ),
        }
    )


def _check(ability: str, visibility: RollVisibility) -> dict[str, Any]:
    return {
        "check_label": SKILL[ability].title(),
        "subsystem_tag": "lore",
        "visibility": visibility.value,
        "operation": "difficulty_check",
        "ability": ability,
        "skill": SKILL[ability],
        "difficulty": "easy",
    }


def _rig(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, state: Dnd5eCharacterState
) -> tuple[spatial._Rig, _Pass]:
    holder = srd_character(state, index=selected_index())
    goblin = _creature("monsters.goblins.goblin_warrior", hp=40)
    monkeypatch.setattr(spatial, "srd_character", lambda: holder)
    adjudication = _Pass(session_factory, goblin, (CLUB,))
    rig = spatial._make_rig(session_factory, adjudication=adjudication)
    adjudication.sheet = rig.sheet
    return rig, adjudication


def _delivers(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    state: Dnd5eCharacterState,
    ability: str,
) -> None:
    rig, adjudication = _rig(session_factory, monkeypatch, state)
    try:
        adjudication.rolls = [_check(ability, RollVisibility.SHOWN)]
        result = rig.turn("I try it.")
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        assert adjudication.dice is not None
        adjudication.dice.roll.assert_called_once_with("1d20")
    finally:
        rig.orch.close()


Build = Callable[[], Dnd5eCharacterState]
# Builders, not states: C27 loads when a test runs, not at collection.
OPEN = [
    pytest.param(_bare_sage, "intelligence", SAGE, id="background"),
    pytest.param(
        partial(_grappler, increase=False),
        "strength",
        GRAPPLER_INCREASE,
        id="held-feat",
    ),
]


@pytest.mark.parametrize(("build", "ability", "source"), OPEN)
def test_an_open_increase_fails_its_abilitys_check_closed_before_any_die(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    build: Build,
    ability: str,
    source: str,
) -> None:
    rig, adjudication = _rig(session_factory, monkeypatch, build())
    try:
        before = _stored(rig).stored.revision
        told: dict[RollVisibility, str] = {}
        for visibility in (RollVisibility.SHOWN, RollVisibility.HIDDEN):
            adjudication.rolls = [_check(ability, visibility)]
            adjudication.raised.clear()
            result = rig.turn("I try it.")
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            told[visibility] = str(result.pipeline_error_summary)
            [exc] = adjudication.raised
            assert source in str(exc.__cause__ or exc)
            assert adjudication.dice is not None
            assert adjudication.dice.roll.call_args_list == []
            assert _stored(rig).stored.revision == before
            assert spatial._audit_rows(rig) == []
        shown = told[RollVisibility.SHOWN]
        assert source in shown and "make the choice on the sheet first" in shown
        kind = shown.split("]", 1)[0] + "]"
        assert told[RollVisibility.HIDDEN].startswith(kind)
        assert source not in told[RollVisibility.HIDDEN]
    finally:
        rig.orch.close()


@pytest.mark.parametrize(
    ("build", "ability"),
    [
        # The Sage's increase cannot reach Charisma; Grappler's, Intelligence.
        pytest.param(_bare_sage, "charisma", id="background"),
        pytest.param(
            partial(_grappler, increase=False), "intelligence", id="held-feat"
        ),
        pytest.param(partial(_grappler, increase=True), "strength", id="recorded"),
    ],
)
def test_a_check_the_open_increase_cannot_raise_plays(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    build: Build,
    ability: str,
) -> None:
    _delivers(session_factory, monkeypatch, build(), ability)


@pytest.mark.parametrize(("build", "ability", "source"), OPEN)
def test_the_sheets_pick_lifts_the_refusal(
    session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    build: Build,
    ability: str,
    source: str,
) -> None:
    """The choice the refusal names is the one the sheet offers
    (``feat_legality.choices``, the sheet review's list); made through its
    pick path (``feat_legality.edited``, the repair's), the check plays with
    the raised score."""
    index, state = selected_index(), build()
    kind = "ability score increase"
    [choice] = [c for c in feat_legality.choices(index, state) if c.kind == kind]
    assert choice.source == source
    pick = next(o.key for o in choice.options if f"{ability}=" in o.key)
    made, _ = feat_legality.edited(index, state, (pick,), ())
    assert not [c for c in feat_legality.choices(index, made) if c.kind == kind]
    # Higher than the unguarded reader would have read it unpicked.
    raised = AbilityScore(ability)
    assert (
        open_increases.ability_score(index, made, raised)[0]
        > grants.ability_score(index, state, raised)[0]
    )
    _delivers(session_factory, monkeypatch, made, ability)


def test_the_guard_names_only_abilities_the_increase_may_raise() -> None:
    """Seam: the bare Sage refuses Constitution, Intelligence and Wisdom by
    name before reading them, and reads the other three as recorded."""
    index, state = selected_index(), _bare_sage()
    reach = (AbilityScore.CONSTITUTION, AbilityScore.INTELLIGENCE, AbilityScore.WISDOM)
    for ability in AbilityScore:
        if ability in reach:
            with pytest.raises(AdjudicationRefusal) as caught:
                open_increases.ability_score(index, state, ability)
            assert caught.value.kind is RefusalKind.MISSING_STATE
            assert caught.value.detail == (
                f"{SAGE} gives an ability score increase the sheet does not "
                f"record, and {ability.value} is one it may raise; make the "
                "choice on the sheet first"
            )
        else:
            assert open_increases.ability_score(index, state, ability) == (
                getattr(state.ability_scores, ability.value),
                (),
            )
