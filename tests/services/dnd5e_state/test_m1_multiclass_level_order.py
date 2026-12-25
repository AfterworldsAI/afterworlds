"""CRD Issue 15d (#231) M1 AC2: a legacy multiclass sheet with no recorded
level order.

Setup has always recorded ``level_history``; a sheet stored before it did is
a multiclass character whose initial class (and so its level-1 grants, its
first Hit Points and when each feature was gained) is unknown. The sheet
view raised on that shape (``grants._classes``). Now it names the missing
order and asks the player for it through the ordinary repair
(``character-creation.md`` "Multiclassing": the initial class is the one
taken at level 1). Nothing is inferred: the order is the player's record,
checked against the class levels the sheet holds, and recording it is
judged against the sheet as it already was under that order, so it reveals
faults without being refused for them.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

import pytest

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import (
    RpgBaseArmorClassRequest,
    RpgHeroicInspirationPreferenceRequest,
    RpgHitPointEvidenceDTO,
    RpgPrimalPreferenceRequest,
    RpgSheetAdvanceRequest,
    RpgSheetRepairRequest,
    RpgSheetViewDTO,
)
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import DieSize
from afterworlds.models.dnd5e_state import (
    ClassLevel,
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPointGain,
)
from afterworlds.pipeline.rpg import sheet_legality
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.builders import legal_character
from tests.services.dnd5e_state.conftest import Table
from tests.services.dnd5e_state.test_fighting_style import ARCHERY, _feat, with_
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded

Seeder = Callable[..., None]
WIZ, FTR, CLERIC = "classes.wizard", "classes.fighter", "classes.cleric"
W1F1 = {WIZ: 1, FTR: 1}


def _legacy(
    levels: dict[str, int],
    *feats: FeatSelection,
    history: tuple[str, ...] | None = None,
) -> Dnd5eCharacterState:
    """A Wizard-built sheet holding *levels*, recording *history* (``None``:
    a legacy sheet with no order) and no Hit Point evidence."""
    base = legal_character(selected_index(), WIZ, 1, hit_die=DieSize.D6)
    dice = {WIZ: DieSize.D6, FTR: DieSize.D10}
    state = base.model_copy(
        update={
            "classes": tuple(
                ClassLevel(class_record_key=k, level=n, hit_die=dice[k].value)
                for k, n in levels.items()
            ),
            "level_history": history,
            "hit_point_gains": None,
        }
    )
    return with_(state, *feats)


def _order(
    revision: int, confirm: bool, *order: str, **more: object
) -> RpgSheetRepairRequest:
    return RpgSheetRepairRequest(
        expected_sheet_revision=revision,
        level_order=list(order),
        confirm=confirm,
        **more,  # type: ignore[arg-type]
    )


def _refused(table: Table, story: UUID, body: RpgSheetRepairRequest) -> str:
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_repair(table.factory, story, body)
    assert caught.value.status_code == 422
    return (caught.value.error.detail or {}).get("problems", "")


def _status(table: Table, story: UUID, body: RpgSheetRepairRequest) -> int:
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_repair(table.factory, story, body)
    return caught.value.status_code


def _asked(view: RpgSheetViewDTO) -> dict[str, int]:
    return {a.class_record_key: a.levels for a in view.level_order_ask}


# -- the view ----------------------------------------------------------------


def test_the_view_asks_for_the_order_and_offers_nothing_it_decides(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = in_story(table, srd_content, _legacy(W1F1))
    view = seam.read_sheet_view(table.factory, story)  # raised before
    assert _asked(view) == W1F1 and view.level == 0
    assert [(p.code, p.path) for p in view.grant_problems] == [
        ("missing_state", "level_history")
    ]
    assert (view.grant_choices, view.grant_findings, view.asks) == ([], [], [])
    assert view.proposal is None and not view.advancement_available
    assert any("order" in b for b in view.advancement_blockers)


def test_every_other_sheet_change_asks_for_the_order_first(
    table: Table, srd_content: Seeder
) -> None:
    """Advancement and the three standing choices are judged by the order
    too: each is a typed refusal with nothing written, never a raise."""
    story, sheet = in_story(table, srd_content, _legacy(W1F1))
    before = reloaded(table, sheet)
    calls = (
        lambda: seam.run_sheet_advance(
            table.factory,
            story,
            RpgSheetAdvanceRequest(
                expected_sheet_revision=1,
                class_record_key=WIZ,
                method="fixed",
                confirm=False,
            ),
        ),
        lambda: seam.run_primal_preference(
            table.factory,
            story,
            RpgPrimalPreferenceRequest(expected_sheet_revision=1, primal_strength=[]),
        ),
        lambda: seam.run_heroic_inspiration_preference(
            table.factory,
            story,
            RpgHeroicInspirationPreferenceRequest(
                expected_sheet_revision=1,
                heroic_inspiration_hidden_reroll="reroll_natural_1",
            ),
        ),
        lambda: seam.run_base_armor_class(
            table.factory,
            story,
            RpgBaseArmorClassRequest(
                expected_sheet_revision=1, base_armor_class="default"
            ),
        ),
    )
    for call in calls:
        with pytest.raises(ApiErrorResponse) as caught:
            call()
        assert caught.value.status_code == 422
        assert "order" in (caught.value.error.detail or {}).get("problems", "")
        assert reloaded(table, sheet) == before


def _maximum_after(
    table: Table, srd_content: Seeder, order: tuple[str, ...]
) -> int | None:
    story, _ = in_story(table, srd_content, _legacy(W1F1))
    seam.run_sheet_repair(table.factory, story, _order(1, True, *order))
    healed = seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=2,
            hit_point_evidence=[
                RpgHitPointEvidenceDTO(method="level_1"),
                RpgHitPointEvidenceDTO(method="fixed"),
            ],
            confirm=True,
        ),
    )
    assert healed.problems == []
    return healed.maximum_hp


def test_the_order_decides_the_hit_point_maximum(
    table: Table, srd_content: Seeder
) -> None:
    """Level 1 takes the initial class's full die, the next the other's
    fixed value (``character-creation.md``): Fighter 10 + Wizard 4 against
    Wizard 6 + Fighter 6, the same Constitution modifier in both."""
    fighter_first = _maximum_after(table, srd_content, (FTR, WIZ))
    wizard_first = _maximum_after(table, srd_content, (WIZ, FTR))
    assert fighter_first is not None and wizard_first is not None
    assert fighter_first - wizard_first == 2


def test_an_order_that_recorded_evidence_contradicts_is_refused(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Level 2 recorded as a rolled 9: a Fighter's d10 can show it, a
    Wizard's d6 cannot. The order and the evidence are both kept as recorded
    once saved, so the contradicting order is refused before it is."""
    gains = (HitPointGain(method="level_1"), HitPointGain(method="rolled", roll=9))
    state = _legacy(W1F1).model_copy(update={"hit_point_gains": gains})
    story, sheet = in_story(table, srd_content, state)
    before = reloaded(table, sheet)
    assert "is not a result of" in _refused(table, story, _order(1, True, FTR, WIZ))
    assert reloaded(table, sheet) == before
    # Control: bypassing the check records the contradiction (the defect).
    real = sheet_legality.stated_maximum
    monkeypatch.setattr(
        sheet_legality,
        "stated_maximum",
        lambda index, s: (real(index, s)[0], ()),
    )
    seam.run_sheet_repair(table.factory, story, _order(1, True, FTR, WIZ))
    assert reloaded(table, sheet)[1].level_history == (FTR, WIZ)
    monkeypatch.undo()
    # The agreeing order records.
    other, other_sheet = in_story(table, srd_content, state)
    seam.run_sheet_repair(table.factory, other, _order(1, True, WIZ, FTR))
    assert reloaded(table, other_sheet)[1].level_history == (WIZ, FTR)


def test_a_recorded_order_is_never_asked(table: Table, srd_content: Seeder) -> None:
    """Inapplicable control: a recorded multiclass order is kept as
    recorded."""
    story, _ = in_story(table, srd_content, _legacy(W1F1, history=(WIZ, FTR)))
    view = seam.read_sheet_view(table.factory, story)
    assert view.level_order_ask == [] and view.level == 2
    assert "already records the order" in _refused(
        table, story, _order(1, False, FTR, WIZ)
    )


# -- the repair ----------------------------------------------------------------


def test_the_two_orders_of_one_build_repair_differently(
    table: Table, srd_content: Seeder
) -> None:
    """The initial class decides the level-1 grants: Wizard first keeps the
    Wizard's and adds the Fighter's multiclass training; Fighter first
    brings the Fighter's own. A preview writes nothing."""
    story, sheet = in_story(table, srd_content, _legacy(W1F1))
    before = reloaded(table, sheet)
    wizard_first = seam.run_sheet_repair(
        table.factory, story, _order(1, False, WIZ, FTR)
    )
    fighter_first = seam.run_sheet_repair(
        table.factory, story, _order(1, False, FTR, WIZ)
    )
    assert reloaded(table, sheet) == before
    assert wizard_first.proposal is not None and fighter_first.proposal is not None
    a, b = wizard_first.proposal.grants, fighter_first.proposal.grants
    assert a[0] == f"Level order recorded: level 1 {WIZ}, level 2 {FTR}"
    assert b[0] == f"Level order recorded: level 1 {FTR}, level 2 {WIZ}"
    assert a[1:] != b[1:]
    # The Hit Point maximum is not decided by an order alone: kept as stored.
    for p in (wizard_first.proposal, fighter_first.proposal):
        assert (p.maximum_to, p.current_to) == (p.maximum_from, p.current_from)


def test_a_confirmed_order_survives_reload_and_then_asks_for_hit_points(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _legacy(W1F1))
    _, stored = reloaded(table, sheet)
    done = seam.run_sheet_repair(table.factory, story, _order(1, True, FTR, WIZ))
    assert done.sheet_revision == 2 and done.level_order_ask == []
    revision, after = reloaded(table, sheet)
    assert (revision, after.level_history) == (2, (FTR, WIZ))
    # Only the order and what the sources determine for it moved; Hit
    # Points, scores, origins and Experience Points are kept.
    for kept in (
        "hit_points",
        "ability_scores",
        "species",
        "background",
        "experience_points",
        "classes",
    ):
        assert getattr(after, kept) == getattr(stored, kept), kept
    assert after.hit_point_gains is None
    # Fighter is the initial class now: its Saving Throw proficiencies are
    # added. The Wizard's, no longer entitled, are not removed for the
    # player: the next view names them, removable.
    saves = {
        (g.source.record_key, g.ability) for g in after.saving_throw_proficiencies or ()
    }
    assert {k for k, _ in saves} == {FTR, WIZ}
    wizard_saves = {a for k, a in saves if k == WIZ}
    view = seam.read_sheet_view(table.factory, story)
    named = [
        f for f in view.grant_findings if f.removable and "wizard" in f.label.lower()
    ]
    assert any(a.value in f.label.lower() for a in wizard_saves for f in named), [
        f.label for f in view.grant_findings
    ]
    # A fresh read: the order is not asked again, and each level's Hit
    # Point evidence is, in that order.
    assert view.level == 2 and view.level_order_ask == []
    assert [(a.level, a.class_record_key, a.die) for a in view.asks] == [
        (1, FTR, None),
        (2, WIZ, "d6"),
    ]
    healed = seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=2,
            hit_point_evidence=[
                RpgHitPointEvidenceDTO(method="level_1"),
                RpgHitPointEvidenceDTO(method="rolled", roll=4),
            ],
            confirm=True,
        ),
    )
    assert healed.problems == [] and healed.asks == []
    _, final = reloaded(table, sheet)
    assert final.level_history == (FTR, WIZ)
    assert final.hit_point_gains == (
        HitPointGain(method="level_1"),
        HitPointGain(method="rolled", roll=4),
    )


def test_a_wrong_order_is_refused_and_a_valid_one_then_records(
    table: Table, srd_content: Seeder
) -> None:
    story, sheet = in_story(table, srd_content, _legacy(W1F1))
    before = reloaded(table, sheet)
    for order in ((WIZ, WIZ), (WIZ,), (WIZ, FTR, FTR), (CLERIC, FTR)):
        assert "once per level" in _refused(table, story, _order(1, True, *order))
        assert reloaded(table, sheet) == before
    # Picks before the order: nothing is judged until it is recorded.
    assert "record the order" in _refused(
        table,
        story,
        RpgSheetRepairRequest(expected_sheet_revision=1, choose=["x"], confirm=True),
    )
    assert reloaded(table, sheet) == before
    # Nor with the order: picks offered without it cannot ride along.
    for more in ({"choose": ["x"]}, {"remove": ["x"]}):
        assert "on its own" in _refused(table, story, _order(1, True, WIZ, FTR, **more))
        assert reloaded(table, sheet) == before
    # The correction after a refusal.
    done = seam.run_sheet_repair(table.factory, story, _order(1, True, WIZ, FTR))
    assert done.sheet_revision == 2
    assert reloaded(table, sheet)[1].level_history == (WIZ, FTR)
    # The same confirmation again is stale; at the new revision, recorded.
    assert _status(table, story, _order(1, True, WIZ, FTR)) == 409
    assert "already records the order" in _refused(
        table, story, _order(2, True, FTR, WIZ)
    )


# -- one class ---------------------------------------------------------------


def _single_fighter() -> Dnd5eCharacterState:
    """A legal Fighter 1 stored before the order and evidence were kept,
    with the Experience Points of level 2."""
    legal = legal_character(selected_index(), FTR, 1, hit_die=DieSize.D10)
    return legal.model_copy(
        update={
            "level_history": None,
            "hit_point_gains": None,
            "experience_points": 300,
        }
    )


def test_a_single_class_sheet_records_its_only_order_then_gains_a_level(
    table: Table, srd_content: Seeder
) -> None:
    """Without ``level_history`` a single-class sheet cannot gain a level
    (``_blocking``). Its one possible order, its level count of its class,
    is offered and recorded through the repair; the Hit Point evidence is
    still required, and then the level is gained."""
    story, sheet = in_story(table, srd_content, _single_fighter())
    before = reloaded(table, sheet)
    view = seam.read_sheet_view(table.factory, story)
    # Blocked, and why; the rest of the sheet is still judged and offered.
    assert not view.advancement_available
    assert any("order" in b for b in view.advancement_blockers)
    assert _asked(view) == {FTR: 1}
    assert "level_history" not in {p.path for p in view.grant_problems}
    advance = RpgSheetAdvanceRequest(
        expected_sheet_revision=1, class_record_key=FTR, method="fixed", confirm=True
    )
    with pytest.raises(ApiErrorResponse) as caught:
        seam.run_sheet_advance(table.factory, story, advance)
    assert caught.value.status_code == 422
    # Malformed, combined and stale requests write nothing.
    for order in ((WIZ,), (FTR, FTR), (FTR, WIZ)):
        assert "once per level" in _refused(table, story, _order(1, True, *order))
    assert "on its own" in _refused(table, story, _order(1, True, FTR, choose=["x"]))
    assert _status(table, story, _order(7, True, FTR)) == 409
    preview = seam.run_sheet_repair(table.factory, story, _order(1, False, FTR))
    assert preview.proposal is not None
    assert preview.proposal.grants[0] == f"Level order recorded: level 1 {FTR}"
    assert reloaded(table, sheet) == before
    # Confirmed through the seam the route calls, then read fresh.
    seam.run_sheet_repair(table.factory, story, _order(1, True, FTR))
    revision, after = reloaded(table, sheet)
    assert (revision, after.level_history) == (2, (FTR,))
    old, new = before[1].model_dump(), after.model_dump()
    assert {k for k in old if old[k] != new[k]} == {"level_history"}, {
        k: (old[k], new[k]) for k in old if old[k] != new[k]
    }
    view = seam.read_sheet_view(table.factory, story)
    assert view.level == 1 and view.level_order_ask == []
    # Hit Point evidence is still required before the level.
    assert not view.advancement_available
    assert [(a.level, a.die) for a in view.asks] == [(1, None)]
    seam.run_sheet_repair(
        table.factory,
        story,
        RpgSheetRepairRequest(
            expected_sheet_revision=2,
            hit_point_evidence=[RpgHitPointEvidenceDTO(method="level_1")],
            confirm=True,
        ),
    )
    view = seam.read_sheet_view(table.factory, story)
    assert view.advancement_available, view.advancement_blockers
    gained = seam.run_sheet_advance(
        table.factory,
        story,
        advance.model_copy(update={"expected_sheet_revision": 3}),
    )
    assert gained.level == 2
    assert reloaded(table, sheet)[1].level_history == (FTR, FTR)


def test_recorded_hit_point_evidence_must_agree_with_the_order(
    table: Table, srd_content: Seeder
) -> None:
    one_gain = _legacy(W1F1).model_copy(
        update={"hit_point_gains": (HitPointGain(method="level_1"),)}
    )
    story, sheet = in_story(table, srd_content, one_gain)
    before = reloaded(table, sheet)
    assert "1 Hit Point gain(s) are recorded for 2" in _refused(
        table, story, _order(1, True, WIZ, FTR)
    )
    assert reloaded(table, sheet) == before


def test_the_order_decides_whether_an_asi_style_feat_was_legal(
    table: Table, srd_content: Seeder
) -> None:
    """Archery through the Wizard's level-4 Ability Score Improvement needs
    a Fighting Style feature gained first. Recording the late order is not
    refused for the fault it reveals: the next view names it, removable."""
    archery = _feat(
        ARCHERY,
        GrantSource(
            record_key=f"{WIZ}.ability_score_improvement",
            component_key="ability_score_improvement",
        ),
    )
    levels = {WIZ: 4, FTR: 1}

    def findings_after(order: tuple[str, ...]) -> list[str]:
        story, _ = in_story(table, srd_content, _legacy(levels, archery))
        seam.run_sheet_repair(table.factory, story, _order(1, True, *order))
        view = seam.read_sheet_view(table.factory, story)
        return [f.key for f in view.grant_findings if f.key.endswith(ARCHERY)]

    assert findings_after((FTR,) + (WIZ,) * 4) == []
    assert len(findings_after((WIZ,) * 4 + (FTR,))) == 1
