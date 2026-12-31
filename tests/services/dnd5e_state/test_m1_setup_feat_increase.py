"""CRD Issue 15d (#231) M1 AC2: a held feat's open increase is chosen at
setup, before Accept, so the stored maximum is judged with it.

Before: a higher-level start's Ability Score Improvement increase was a
note ("chosen on the sheet after setup") and Accept stored the build without
it, so a maximum stated for the base Constitution was stored and played on.
Now it is a candidate problem; the setup screen offers it (one at a time,
short keys against the displayed revision) through the origin-choice
request; the sheet's own repair records it (choice id, schema id); the
result is judged afresh, and a maximum it makes wrong is the GM's to restate
from the rendered entries. Sources: ``feats.md`` "Ability Score
Improvement"; ``character-creation.md`` (Hit Points, Constitution).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from uuid import UUID

import pytest

from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    Dnd5eCharacterState,
    FeatSelection,
    GrantSource,
    HitPoints,
)
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.pipeline.rpg import feat_legality as fl
from afterworlds.services import rpg_setup
from tests.pipeline.rpg.test_rage import selected_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_companion_bind import all_gold
from tests.services.dnd5e_state.test_m1_build_choice_guards import _sage
from tests.services.dnd5e_state.test_m1_feat_legality import ASI_FEAT, _wizard
from tests.services.dnd5e_state.test_origin_setup import (
    RED,
    _candidate,
    _choose,
    _cold,
    _proposal,
)
from tests.services.dnd5e_state.test_sheet_proficiencies import _propose, _setup_story
from tests.services.dnd5e_state.test_sheet_repair import reloaded
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter, seeded
from tests.services.dnd5e_state.test_trait_grant_evidence import (
    DRAGONBORN,
    _as_species,
)
from tests.services.dnd5e_state.test_trait_legality import _with

Seeder = Callable[..., None]
INCREASE = "ability score increase"


def _wizard_4(state: Dnd5eCharacterState | None = None) -> Dnd5eCharacterState:
    """A Sage Wizard 4 (Constitution 13: maximum 22) that took the Ability
    Score Improvement and records no increase for it."""
    start = _sage(
        state or _wizard(4), (AbilityScore.INTELLIGENCE, 2), (AbilityScore.WISDOM, 1)
    )
    assert isinstance(start, Dnd5eCharacterState)
    (choice,) = [c for c in fl.choices(selected_index(), start) if c.kind == "feat"]
    record, component = choice.source.split("/")
    taken = FeatSelection(
        feat_record_key=ASI_FEAT,
        source=GrantSource(record_key=record, component_key=component),
    )
    return start.model_copy(
        update={"feats": (*(start.feats or ()), taken), "experience_points": 2700}
    )


def _increase(candidate: object) -> object:
    (offer,) = [c for c in candidate.origin_choices if c.kind == INCREASE]  # type: ignore[attr-defined]
    return offer


def _pick(offer: object, label: str) -> str:
    return next(o.key for o in offer.options if o.label == label)  # type: ignore[attr-defined]


def _block(table: Table, story: UUID, node: UUID) -> list[str]:
    with table.factory() as s:
        return rpg_setup.render_setup_block(s, story, node, now=NOW)[1].splitlines()


def _accept(table: Table, story: UUID, revision: int) -> None:
    with table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, revision, now=NOW)


def test_the_feat_increase_is_picked_at_setup_and_the_maximum_restated(
    table: Table, srd_content: Seeder
) -> None:
    """GM proposal (apply_envelope) -> problem and screen offer -> Accept
    refused -> the Sojourner's +2 Constitution (origin-choice seam) ->
    recorded with its schema id, the stale maximum now a problem -> the GM's
    next proposal, built from the rendered entries, restates 26 -> Accept
    stores it; reload keeps both."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    shown = _propose(table, story, node, _wizard_4())
    (asked,) = [p for p in shown.problems if INCREASE in p]
    assert asked.startswith("missing_state at ability_adjustments")
    assert f"{ASI_FEAT}/" in asked and "picks it on the setup screen" in asked
    assert not [n for n in shown.notes if "after setup" in n and INCREASE in n]
    assert f"candidate_problem: {asked}" in _block(table, story, node)
    with pytest.raises(rpg_setup.SetupInvalidError):
        _accept(table, story, shown.revision)

    offer = _increase(shown)
    keys = [o.key for o in offer.options]  # type: ignore[attr-defined]
    assert keys == [f"feat-increase-{i}" for i in range(len(keys))]
    assert all(len(k) <= 80 for k in keys)
    _choose(table, story, shown.revision, [_pick(offer, "+2 Constitution")])

    picked = _candidate(table, story)
    assert picked.revision == shown.revision + 1
    assert picked.notes[0] == (
        f"Chosen by the Sojourner: +2 Constitution from {ASI_FEAT} recorded"
    )
    assert not [c for c in picked.origin_choices if c.kind == INCREASE]
    # Constitution 15 (+2): 8 + 3 x 6 = 26, not the 22 the GM stated.
    assert len(picked.problems) == 1 and "hit_points" in picked.problems[0]
    with pytest.raises(rpg_setup.SetupInvalidError):
        _accept(table, story, picked.revision)
    recorded = _proposal(table, node)
    (record,) = [c for c in recorded.choices or () if c.source.record_key == ASI_FEAT]
    assert record.schema_id and fl.choices(selected_index(), recorded) == ()
    # Only the pick's own entries moved; every earlier choice is kept. The GM's
    # sheet as ``_propose`` states it: the all-gold change and stated method.
    gm, _ = all_gold(_wizard_4())
    gm = gm.model_copy(
        update={"ability_score_method": gm.ability_score_method or "rolled"}
    )
    changed = {
        k
        for k in Dnd5eCharacterState.model_fields
        if getattr(recorded, k) != getattr(gm, k)
    }
    assert changed == {"choices", "feats", "ability_adjustments"}
    assert gm.choices and all(c in (recorded.choices or ()) for c in gm.choices)

    # The GM's correction: its own proposal, the rendered entries verbatim,
    # and the restated maximum. Nothing else of the candidate moved.
    lines = _block(table, story, node)
    restated = _wizard_4().model_dump(mode="json")
    for field in ("choices", "feats", "ability_adjustments"):
        (line,) = [x for x in lines if x.startswith(f"candidate_{field}: ")]
        restated[field] = json.loads(line.split(": ", 1)[1])
    restated["hit_points"] = HitPoints(current=26, maximum=26, temporary=0).model_dump(
        mode="json"
    )
    again = _propose(table, story, node, Dnd5eCharacterState.model_validate(restated))
    assert again.problems == [] and again.origin_choices == [], again.problems
    _accept(table, story, again.revision)
    with table.factory() as s:
        rpg = get_rpg_session_state_by_story(s, story)
    assert rpg is not None and rpg.character_sheet_id is not None
    stored = reloaded(table, rpg.character_sheet_id)[1]
    assert stored.hit_points is not None and stored.hit_points.maximum == 26
    assert stored.ability_adjustments == recorded.ability_adjustments


def test_a_species_pick_and_the_increase_go_in_one_request(
    table: Table, srd_content: Seeder
) -> None:
    """Both offers in one candidate: the screen sends both picks; each is
    recorded and neither overwrites the other."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    dragonborn = _with(_as_species(_wizard(4), DRAGONBORN), damage_responses=(_cold(),))
    shown = _propose(table, story, node, _wizard_4(dragonborn))
    kinds = sorted(c.kind for c in shown.origin_choices)
    assert kinds == [INCREASE, "draconic ancestor"]
    _choose(
        table, story, shown.revision, [RED, _pick(_increase(shown), "+2 Intelligence")]
    )
    picked = _candidate(table, story)
    assert picked.origin_choices == []
    assert any("draconic ancestor red chosen" in n for n in picked.notes)
    assert any(f"+2 Intelligence from {ASI_FEAT} recorded" in n for n in picked.notes)
    recorded = _proposal(table, node)
    assert {c.source.record_key for c in recorded.choices or ()} >= {
        DRAGONBORN,
        ASI_FEAT,
    }
    # Intelligence raises no maximum: the build is complete.
    assert picked.problems == [], picked.problems


@pytest.mark.parametrize(
    "picks",
    [
        ["feat-increase-999"],
        ["feat-increase-01"],
        ["feat-increase-0", "feat-increase-0"],
        ["feat-increase-0", "feat-increase-1"],
    ],
    ids=["unoffered", "not-the-key", "duplicate", "two-for-one"],
)
def test_an_increase_pick_not_offered_changes_nothing(
    table: Table, srd_content: Seeder, picks: list[str]
) -> None:
    seeded(table, srd_content)
    story, node = _setup_story(table)
    shown = _propose(table, story, node, _wizard_4())
    before = _proposal(table, node)
    with pytest.raises(ApiErrorResponse) as refused:
        _choose(table, story, shown.revision, picks)
    assert refused.value.status_code == 422
    assert _candidate(table, story).revision == shown.revision
    assert _proposal(table, node) == before


def test_a_stale_increase_pick_and_an_ordinary_start_are_left_alone(
    table: Table, srd_content: Seeder
) -> None:
    """A pick against a superseded revision is a conflict and writes
    nothing; a level 1 start has no feat increase to offer, and its setup is
    as before."""
    seeded(table, srd_content)
    story, node = _setup_story(table)
    shown = _propose(table, story, node, _wizard_4())
    pick = _pick(_increase(shown), "+2 Intelligence")
    _choose(table, story, shown.revision, [pick])
    after = _proposal(table, node)
    with pytest.raises(ApiErrorResponse) as stale:
        _choose(table, story, shown.revision, [pick])
    assert stale.value.status_code == 409
    assert _proposal(table, node) == after

    ordinary = fighter((LEVEL_1,), 11)
    shown = _propose(table, story, node, ordinary)
    assert shown.problems == [] and shown.origin_choices == []
    with table.factory() as s:
        offers = rpg_setup.feat_increase_offers(
            s, table.package, ordinary.model_dump(mode="json"), now=NOW
        )
    assert offers == ()
