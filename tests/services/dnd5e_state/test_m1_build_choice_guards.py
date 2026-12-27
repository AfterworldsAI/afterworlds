"""CRD Issue 15d (#231) M1 AC2: an open mandatory increase or feat is not
left behind derived state that ignores it.

Before: setup accepted a Sage with no background increase (a note, "chosen
on the sheet after setup"), so its maximum and every roll were judged on
the base score; and a level was gained on such a sheet, or on one with an
invented feat. Now:

* setup asks: the background's increase and any feat a held source leaves
  to choose are candidate problems the GM puts to the Sojourner, listing the
  options; their pick is a plain entry in the next proposal. A feat's own
  increase (cited through a ChoiceRecord, which a proposal cannot state: a
  level 4 start's Ability Score Improvement) is also a problem, picked on
  the setup screen (``test_m1_setup_feat_increase``);
* a level is not gained while the sheet has an open or wrong feat or
  increase: the sheet's chooser and removals put it right first.

Sources: ``character-creation.md``:162 (the background's increase),
"Level Advancement"; ``feats.md`` "Ability Score Improvement".
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
)
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state.errors import InvalidStateError
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_m1_feat_legality import (
    ASI_FEAT,
    SAGE,
    SAGE_SCORES,
    _request,
    _setup,
    _wizard,
)
from tests.services.dnd5e_state.test_sheet_advancement import advance, with_xp
from tests.services.dnd5e_state.test_sheet_proficiencies import _propose, _setup_story
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded, review
from tests.services.dnd5e_state.test_sheet_revision import (
    LEVEL_1,
    NO_RULE,
    fighter,
    seeded,
)

Seeder = Callable[..., None]
BACKGROUND = f"{SAGE}/ability_scores"


def _sage(state: Dnd5eCharacterState, *amounts: tuple[AbilityScore, int]) -> object:
    return state.model_copy(
        update={
            "ability_adjustments": tuple(
                AbilityAdjustment(ability=a, amount=n, source=SAGE_SCORES)
                for a, n in amounts
            )
        }
    )


def _ours(found: list[str]) -> list[str]:
    return [p for p in found if "leaves the Sojourner" in p]


# -- setup --------------------------------------------------------------------


def test_setup_asks_for_the_background_increase_and_accepts_the_stated_pick(
    table: Table, srd_content: Seeder
) -> None:
    """The GM's candidate omits the Sage's increase: Accept waits, and the
    GM's next turn is told to ask (every option listed). The proposal that
    states the Sojourner's pick is accepted with it."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    omitted = fighter((LEVEL_1,), 11).model_copy(update={"ability_adjustments": ()})
    shown = _propose(table, story, node, omitted)
    (asked,) = _ours(shown.problems)
    assert asked.startswith("missing_state at ability_adjustments")
    assert BACKGROUND in asked and "+2 Intelligence and +1 Wisdom" in asked
    assert not [n for n in shown.notes if BACKGROUND in n]  # never "after setup"
    with table.factory() as s:
        _, block = rpg_setup.render_setup_block(s, story, node, now=NOW)
    assert f"candidate_problem: {asked}" in block.splitlines()
    with pytest.raises(rpg_setup.SetupInvalidError), table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, shown.revision, now=NOW)

    stated = _sage(omitted, (AbilityScore.INTELLIGENCE, 2), (AbilityScore.WISDOM, 1))
    assert isinstance(stated, Dnd5eCharacterState)
    again = _propose(table, story, node, stated)
    assert again.problems == [], again.problems
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, again.revision, now=NOW)
    with table.factory() as s:
        rpg = get_rpg_session_state_by_story(s, story)
    assert rpg is not None and rpg.character_sheet_id is not None
    accepted = reloaded(table, rpg.character_sheet_id)[1]
    assert accepted.ability_adjustments == stated.ability_adjustments


def test_a_higher_level_start_states_its_feat_then_its_increase_is_asked(
    table: Table, srd_content: Seeder
) -> None:
    """Wizard 4: an unrecorded Ability Score Improvement is asked for. Once
    the proposal states the feat, its own increase (a ChoiceRecord the
    proposal cannot state) is still a problem, picked on the setup screen
    (``test_m1_setup_feat_increase``), never a note left for after setup."""
    seeded(table, srd_content)
    start = _sage(_wizard(4), (AbilityScore.INTELLIGENCE, 2), (AbilityScore.WISDOM, 1))
    assert isinstance(start, Dnd5eCharacterState)
    problems, _ = _setup(table, start)
    (asked,) = _ours(problems)
    assert asked.startswith("missing_state at feats") and "Grappler" in asked
    (choice,) = [c for c in fl.choices(selected_index(), start) if c.kind == "feat"]
    record, component = choice.source.split("/")
    taken = start.model_copy(
        update={
            "feats": (
                *(start.feats or ()),
                FeatSelection(
                    feat_record_key=ASI_FEAT,
                    source=GrantSource(record_key=record, component_key=component),
                ),
            )
        }
    )
    problems, notes = _setup(table, taken)
    (asked,) = _ours(problems)
    assert asked.startswith("missing_state at ability_adjustments")
    assert ASI_FEAT in asked and "picks it on the setup screen" in asked
    assert not [n for n in notes if ASI_FEAT in n and "after setup" in n], notes


def test_a_fully_stated_barbarian_15_passes_setup_clean(
    table: Table, srd_content: Seeder
) -> None:
    """The guard never blocks a legal higher-level start: the acquisition
    fixture's Barbarian 15 (Ability Score Improvements at 4, 8 and 12), each
    feat and increase recorded as the sheet's chooser records them, has no
    setup problem; without them, each gain is asked for (the recipe for the
    fixtures that omit them)."""
    seeded(table, srd_content, NO_RULE)
    index = selected_index()
    state = legal_character(
        real_index(),
        "classes.barbarian",
        15,
        hit_die=DieSize.D12,
        subclass="classes.barbarian.path_of_the_berserker",
    )
    assert [p for p in _ours(_setup(table, state)[0]) if "feats" in p]
    for _ in range(10):  # 3 feats and 3 increases, one pick at a time
        open_ = fl.choices(index, state)
        if not open_:
            break
        choice = open_[0]
        pick = next(
            o.key
            for o in choice.options
            if (o.key.endswith(ASI_FEAT) if choice.kind == "feat" else True)
            and "Constitution" not in o.label
        )
        state, _ = fl.edited(index, state, (pick,), ())
    assert fl.choices(index, state) == ()
    assert sum(f.feat_record_key == ASI_FEAT for f in state.feats or ()) == 3
    problems, notes = _setup(table, state)
    assert problems == [], problems
    assert not [n for n in notes if "after setup" in n and ASI_FEAT in n]


# -- advancement --------------------------------------------------------------


def test_a_level_waits_for_the_open_increase_then_is_gained(
    table: Table, srd_content: Seeder
) -> None:
    """A stored Fighter with 300 XP and no Sage increase: the review names
    the choice and the gain is refused with nothing written; chosen on the
    sheet, the level is gained."""
    old = with_xp(
        fighter((LEVEL_1,), 11).model_copy(update={"ability_adjustments": ()}), 300
    )
    story, sheet = in_story(table, srd_content, old)
    (blocker,) = review(table, story).advancement_blockers
    assert f"ability score increase ({BACKGROUND})" in blocker
    with pytest.raises(InvalidStateError):
        advance(table, story)
    assert reloaded(table, sheet) == (1, old)
    view = seam.read_sheet_view(table.factory, story)
    (choice,) = [c for c in view.grant_choices if c.kind == "ability score increase"]
    pick = next(
        o.key for o in choice.options if o.label == "+2 Intelligence and +1 Wisdom"
    )
    seam.run_sheet_repair(table.factory, story, _request(1, (pick,)))
    assert review(table, story).advancement_blockers == ()
    done = advance(table, story, revision=2)
    assert done.maximum_to == 18  # Constitution untouched: 11 + 6 + 1
    revision, state = reloaded(table, sheet)
    assert revision == 3 and fl.failures(selected_index(), state) == ()


def test_a_level_waits_for_an_invented_feat_to_be_removed(
    table: Table, srd_content: Seeder
) -> None:
    alert = FeatSelection(
        feat_record_key="feats.alert",
        source=GrantSource(record_key=SAGE, component_key="feat"),
    )
    legal = with_xp(fighter((LEVEL_1,), 11), 300)
    old = legal.model_copy(update={"feats": (*(legal.feats or ()), alert)})
    story, sheet = in_story(table, srd_content, old)
    (blocker,) = review(table, story).advancement_blockers
    assert blocker.startswith("Repair this sheet's feats") and "feats.alert" in blocker
    with pytest.raises(InvalidStateError):
        advance(table, story)
    assert reloaded(table, sheet) == (1, old)
