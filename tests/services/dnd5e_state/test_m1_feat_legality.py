"""CRD Issue 15d (#231) M1 AC2: base scores, increases, feats and starting
XP at setup and on the sheet, on the selected C27 (``feat_legality``).

Before: setup accepted Alert cited to the Sage, a Sage with no Magic
Initiate, a base Strength of 30, a +3 background increase and a level 3
character with 0 XP; a missing background increase or Ability Score
Improvement was never asked for. Sources: ``character-creation.md``:112,
:162, :298-351, :839; ``feats.md`` "Ability Score Improvement".
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import RpgSheetRepairRequest
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import AbilityScore, DieSize
from afterworlds.models.dnd5e_state import (
    AbilityAdjustment,
    ClassLevel,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointGain,
    HitPoints,
)
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.services import rpg_setup, rpg_sheet
from afterworlds.services.dnd5e_state.errors import FailureCode, InvalidStateError
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded
from tests.services.dnd5e_state.test_sheet_revision import seeded

Seeder = Callable[..., None]
SAGE = "character_origins.sage"
SAGE_SCORES = GrantSource(record_key=SAGE, component_key="ability_scores")
WIZ = "classes.wizard"
ASI_FEAT = "feats.ability_score_improvement"


def _wizard(level: int = 1, **update: object) -> Dnd5eCharacterState:
    """A legal Sage Wizard with its Hit Point evidence (fixed), Constitution
    13 (+1): 7 at level 1, 5 more a level."""
    extra = {"subclass": "classes.wizard.evoker"} if level >= 3 else {}
    state = legal_character(selected_index(), WIZ, level, hit_die=DieSize.D6, **extra)
    maximum = 7 + 5 * (level - 1)
    return state.model_copy(
        update={
            "hit_point_gains": (
                HitPointGain(method="level_1"),
                *(HitPointGain(method="fixed") for _ in range(level - 1)),
            ),
            "hit_points": HitPoints(current=maximum, maximum=maximum, temporary=0),
            **update,
        }
    )


def _raised(state: Dnd5eCharacterState, *amounts: tuple[AbilityScore, int]) -> object:
    return state.model_copy(
        update={
            "ability_adjustments": tuple(
                AbilityAdjustment(ability=a, amount=n, source=SAGE_SCORES)
                for a, n in amounts
            )
        }
    )


def _setup(table: Table, state: Dnd5eCharacterState) -> tuple[list[str], list[str]]:
    with table.factory() as s:
        _, problems, notes = rpg_setup._judge(
            s, table.package, state.model_dump(mode="json"), [], now=NOW
        )
    return problems, notes


def _ours(problems: list[str]) -> list[str]:
    keys = ("feats[", "ability_scores.", "ability_adjustments", "experience_points")
    return [p for p in problems if any(k in p for k in keys)]


# -- setup -------------------------------------------------------------------


def test_setup_refuses_invented_omitted_and_out_of_range_entries(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)
    legal = _raised(_wizard(), (AbilityScore.INTELLIGENCE, 2), (AbilityScore.WISDOM, 1))
    assert isinstance(legal, Dnd5eCharacterState)
    problems, notes = _setup(table, legal)
    assert _ours(problems) == [] and problems == [], problems
    alert = FeatSelection(
        feat_record_key="feats.alert",
        source=GrantSource(record_key=SAGE, component_key="feat"),
    )
    scores = legal.ability_scores
    assert scores is not None
    wrong = {
        "does not grant feats.alert": {"feats": (*(legal.feats or ()), alert)},
        "omits": {"feats": ()},
        "base score 30": {"ability_scores": scores.model_copy(update={"strength": 30})},
        "base score 2": {"ability_scores": scores.model_copy(update={"charisma": 2})},
    }
    for detail, update in wrong.items():
        found = _ours(_setup(table, legal.model_copy(update=update))[0])
        assert len(found) == 1 and detail in found[0], (detail, found)
    for bad in (
        ((AbilityScore.STRENGTH, 2), (AbilityScore.WISDOM, 1)),  # not a Sage ability
        ((AbilityScore.INTELLIGENCE, 3),),  # not a pattern
    ):
        # The maximum's Constitution check names it too (it reads every
        # increase); this module names the group, with its removal.
        found = _ours(_setup(table, _raised(_wizard(), *bad))[0])  # type: ignore[arg-type]
        assert any(f.startswith("inconsistent") and "an increase" in f for f in found)
    # The omitted background increase is the Sojourner's to state before
    # Accept (``test_m1_build_choice_guards``), never treated as made.
    problems, notes = _setup(table, _wizard(ability_adjustments=()))
    (asked,) = problems
    assert "to choose the ability score increase" in asked
    assert not [n for n in notes if "after setup" in n]


def test_setup_requires_the_minimum_xp_of_the_starting_level(
    table: Table, srd_content: Seeder
) -> None:
    seeded(table, srd_content)

    def xp(level: int, points: int) -> list[str]:
        state = _raised(
            _wizard(level, experience_points=points),
            (AbilityScore.INTELLIGENCE, 2),
            (AbilityScore.WISDOM, 1),
        )
        assert isinstance(state, Dnd5eCharacterState)
        return [p for p in _setup(table, state)[0] if "experience_points" in p]

    assert xp(1, 0) == [] and xp(3, 900) == []
    for level, points, minimum in ((1, 300, 0), (3, 0, 900), (3, 2700, 900)):
        (found,) = xp(level, points)
        assert f"begins with {minimum} XP" in found


# -- the sheet: choose, remove, add; revisions -------------------------------


def _choice(view: object, kind: str) -> object:
    (found,) = [c for c in view.grant_choices if c.kind == kind]  # type: ignore[attr-defined]
    return found


def _request(
    revision: int, choose: tuple[str, ...] = (), remove: tuple[str, ...] = ()
) -> RpgSheetRepairRequest:
    return RpgSheetRepairRequest(
        expected_sheet_revision=revision,
        choose=list(choose),
        remove=list(remove),
        confirm=True,
    )


def test_the_omitted_background_increase_is_chosen_and_raises_the_maximum(
    table: Table, srd_content: Seeder
) -> None:
    """+2 Constitution (13 to 15, +1 to +2): the maximum rises 7 to 8 and
    survives reload; current Hit Points stay 7."""
    story, sheet = in_story(table, srd_content, _wizard(ability_adjustments=()))
    view = seam.read_sheet_view(table.factory, story)
    assert view.grant_problems == [] and view.problems == []
    choice = _choice(view, "ability score increase")
    assert len(choice.options) == 7  # type: ignore[attr-defined]
    pick = next(
        o.key
        for o in choice.options  # type: ignore[attr-defined]
        if o.label == "+2 Constitution and +1 Intelligence"
    )
    # A key the sheet does not offer is refused, nothing written.
    with pytest.raises(ApiErrorResponse):
        seam.run_sheet_repair(table.factory, story, _request(1, (pick + "x",)))
    assert reloaded(table, sheet)[0] == 1
    done = seam.run_sheet_repair(table.factory, story, _request(1, (pick,)))
    assert done.sheet_revision == 2
    revision, after = reloaded(table, sheet)
    assert revision == 2 and after.hit_points is not None
    assert (after.hit_points.maximum, after.hit_points.current) == (8, 7)
    assert {(a.ability, a.amount) for a in after.ability_adjustments or ()} == {
        (AbilityScore.CONSTITUTION, 2),
        (AbilityScore.INTELLIGENCE, 1),
    }
    index = selected_index()
    assert fl.failures(index, after) == ()
    again = seam.read_sheet_view(table.factory, story)
    assert not [c for c in again.grant_choices if c.kind == "ability score increase"]


def test_an_ability_score_improvement_is_chosen_then_its_increase(
    table: Table, srd_content: Seeder
) -> None:
    """Wizard 4 recording no Ability Score Improvement: the feat, then +2
    Constitution, raises the maximum by one per level (22 to 26)."""
    start = _raised(
        _wizard(4), (AbilityScore.INTELLIGENCE, 2), (AbilityScore.WISDOM, 1)
    )
    assert isinstance(start, Dnd5eCharacterState)
    story, sheet = in_story(table, srd_content, start)
    feat = _choice(seam.read_sheet_view(table.factory, story), "feat")
    labels = [o.label for o in feat.options]  # type: ignore[attr-defined]
    assert "Ability Score Improvement" in labels and "Grappler" in labels
    take = next(o.key for o in feat.options if o.key.endswith(ASI_FEAT))  # type: ignore[attr-defined]
    seam.run_sheet_repair(table.factory, story, _request(1, (take,)))
    raise_ = _choice(
        seam.read_sheet_view(table.factory, story), "ability score increase"
    )
    assert len(raise_.options) == 21  # type: ignore[attr-defined]  # 6 singles, 15 pairs
    con = next(o.key for o in raise_.options if o.label == "+2 Constitution")  # type: ignore[attr-defined]
    seam.run_sheet_repair(table.factory, story, _request(2, (con,)))
    revision, after = reloaded(table, sheet)
    assert revision == 3 and after.hit_points is not None
    assert (after.hit_points.maximum, after.hit_points.current) == (26, 22)
    assert fl.failures(selected_index(), after) == ()


def test_an_invented_feat_is_removed_and_an_omitted_one_added(
    table: Table, srd_content: Seeder
) -> None:
    base = _raised(_wizard(), (AbilityScore.INTELLIGENCE, 2), (AbilityScore.WISDOM, 1))
    assert isinstance(base, Dnd5eCharacterState)
    alert = FeatSelection(
        feat_record_key="feats.alert",
        source=GrantSource(record_key=SAGE, component_key="feat"),
    )
    story, sheet = in_story(
        table, srd_content, base.model_copy(update={"feats": (alert,)})
    )
    view = seam.read_sheet_view(table.factory, story)
    assert any("does not grant feats.alert" in p.detail for p in view.grant_problems)
    (finding,) = [f for f in view.grant_findings if f.key.startswith(fl.PREFIX)]
    assert finding.removable
    # The proposal adds the omitted Magic Initiate on its own.
    assert view.proposal is not None and any(
        "feats.magic_initiate" in g for g in view.proposal.grants
    )
    seam.run_sheet_repair(table.factory, story, _request(1, remove=(finding.key,)))
    _, after = reloaded(table, sheet)
    assert [f.feat_record_key for f in after.feats or ()] == ["feats.magic_initiate"]
    assert fl.failures(selected_index(), after) == ()


def test_a_revision_never_adds_a_wrong_entry_but_keeps_a_stored_one(
    table: Table, srd_content: Seeder
) -> None:
    index = selected_index()
    good = _raised(_wizard(), (AbilityScore.INTELLIGENCE, 2), (AbilityScore.WISDOM, 1))
    assert isinstance(good, Dnd5eCharacterState)
    story, sheet = in_story(table, srd_content, good)
    alert = FeatSelection(
        feat_record_key="feats.alert",
        source=GrantSource(record_key=SAGE, component_key="feat"),
    )
    over = AbilityAdjustment(
        ability=AbilityScore.STRENGTH, amount=1, source=SAGE_SCORES
    )
    for proposed in (
        good.model_copy(update={"feats": (*(good.feats or ()), alert)}),
        good.model_copy(  # Strength is not a Sage ability
            update={"ability_adjustments": (*(good.ability_adjustments or ()), over)}
        ),
    ):
        with table.factory() as s, pytest.raises(InvalidStateError):
            rpg_sheet.revise_character(s, sheet, proposed, expected_revision=1, now=NOW)
    assert reloaded(table, sheet) == (1, good)
    # A stored fault is not refused again (only what a revision newly makes
    # wrong): the sheet still changes elsewhere.
    stale = good.model_copy(update={"feats": (*(good.feats or ()), alert)})
    assert fl.revision_failures(index, stale, stale) == ()
    assert fl.revision_failures(index, stale, good) == ()
    # An open choice is offered, not refused: a revision may leave one (a
    # feat taken whose own increase is chosen next), as a pending mastery.
    assert (
        fl.revision_failures(
            index, good, good.model_copy(update={"ability_adjustments": ()})
        )
        == ()
    )


def test_a_multiclass_sheet_without_its_order_takes_no_feat_pick(
    table: Table, srd_content: Seeder
) -> None:
    """The level order decides feat timing and level 1 grants: a pick is
    refused until it is recorded, nothing written (the order ask stands)."""
    start = _wizard().model_copy(
        update={
            "classes": (
                ClassLevel(class_record_key=WIZ, level=1, hit_die=DieSize.D6),
                ClassLevel(
                    class_record_key="classes.fighter", level=1, hit_die=DieSize.D10
                ),
            ),
            "level_history": None,
            "hit_point_gains": None,
            "experience_points": 300,
        }
    )
    story, sheet = in_story(table, srd_content, start)
    view = seam.read_sheet_view(table.factory, story)
    assert not [c for c in view.grant_choices if c.kind == "ability score increase"]
    key = fl._option_key(
        SAGE_SCORES, ((AbilityScore.CONSTITUTION, 2), (AbilityScore.WISDOM, 1))
    )
    with pytest.raises(ApiErrorResponse):
        seam.run_sheet_repair(table.factory, story, _request(1, (key,)))
    assert reloaded(table, sheet)[0] == 1


def test_only_established_refusals_block_setup() -> None:
    """A feat whose eligibility the readers cannot certify is noted, not
    refused, so a legal build stays creatable; it is never reported legal."""
    index = selected_index()
    legal = _wizard()
    assert all(
        f.code is not FailureCode.INCONSISTENT for f in fl.failures(index, legal)
    )
    assert fl.blocking(index, legal) == ()
