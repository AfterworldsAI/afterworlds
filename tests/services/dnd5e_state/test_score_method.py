"""#231 M2 builds: the ability score method is recorded and judged
(``character-creation.md``:304 Standard Array, :308-347 Point Cost).

Before this, the method had no field and base scores were only bounded 3-18,
so a "Standard Array" that was no permutation, or a Point Cost over 27, passed
setup (``review-15d-m2/preparation/builds`` controls
``ctl.standard_array_not_permutation`` and ``ctl.point_cost_over_27``). Now a
stated method is judged at setup (hero), at bind (GameMaster companion) and by
the revision gate (repair, advancement). Absent, as on every earlier sheet,
only the 3-18 bound applies, unchanged.
"""

from __future__ import annotations

from typing import Any

import pytest

from afterworlds.models.dnd5e_state import Dnd5eAbilityScores, Dnd5eCharacterState
from afterworlds.pipeline.rpg import feat_legality
from afterworlds.services import companions, rpg_setup, rpg_sheet
from afterworlds.services.dnd5e_state.errors import InvalidStateError
from tests.services.dnd5e_state.builders import legal_character, real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_companion_bind import (
    Seeder,
    _proposal,
    _story,
    all_gold,
)
from tests.services.dnd5e_state.test_sheet_revision import LEVEL_1, fighter

ORDER = ("strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma")
# Constitution stays 13 (the builders' own), so the Hit Points stand unchanged.
ARRAY = (15, 14, 13, 12, 10, 8)
ARRAY_TWO_15S = (15, 15, 13, 12, 10, 8)  # ctl.standard_array_not_permutation
COST_27 = (15, 15, 13, 10, 9, 9)  # 9+9+5+2+1+1: the whole budget
COST_28 = (15, 15, 13, 10, 10, 9)  # ctl.point_cost_over_27: one point over
COST_16 = (16, 14, 13, 10, 8, 8)  # Point Cost buys 8 to 15 only
BUILDERS = (8, 14, 13, 13, 11, 10)  # 0+7+5+5+3+2 = 22: under-spending is legal


def _with(
    state: Dnd5eCharacterState, method: str | None, scores: tuple[int, ...]
) -> Dnd5eCharacterState:
    return state.model_copy(
        update={
            "ability_score_method": method,
            "ability_scores": Dnd5eAbilityScores(
                **dict(zip(ORDER, scores, strict=True))
            ),
        }
    )


def _method_failures(state: Dnd5eCharacterState) -> list[str]:
    return [
        f.detail
        for f in feat_legality.blocking(real_index(), state)
        if f.path == "ability_score_method"
    ]


@pytest.mark.parametrize(
    ("method", "scores"),
    [
        ("standard_array", ARRAY),
        ("standard_array", tuple(reversed(ARRAY))),
        ("point_cost", COST_27),
        ("point_cost", BUILDERS),
        ("point_cost", (8,) * 6),
        ("rolled", (18, 3, 13, 17, 4, 9)),
        (None, ARRAY_TWO_15S),  # an earlier sheet: only the 3-18 bound
    ],
)
def test_a_legal_method_and_its_scores_raise_nothing(
    method: str | None, scores: tuple[int, ...]
) -> None:
    state = _with(legal_character(real_index(), "classes.fighter", 1), method, scores)
    assert feat_legality.blocking(real_index(), state) == ()


@pytest.mark.parametrize(
    ("method", "scores", "named"),
    [
        ("standard_array", ARRAY_TWO_15S, "not the Standard Array"),
        ("standard_array", BUILDERS, "not the Standard Array"),
        ("point_cost", COST_28, "cost 28 points; Point Cost has 27"),
        ("point_cost", COST_16, "Point Cost buys only 8 to 15"),
    ],
)
def test_scores_the_stated_method_cannot_give_are_refused_by_name(
    method: str, scores: tuple[int, ...], named: str
) -> None:
    state = _with(legal_character(real_index(), "classes.fighter", 1), method, scores)
    (detail,) = _method_failures(state)
    assert named in detail


def test_rolled_keeps_the_bound_and_never_rolls() -> None:
    """A rolled method is the Sojourner's supplied results (setup contract);
    no die is drawn here, and 3-18 still bounds each."""
    state = _with(
        legal_character(real_index(), "classes.fighter", 1),
        "rolled",
        (19, 14, 13, 12, 10, 8),
    )
    assert _method_failures(state) == []
    assert any(
        f.path == "ability_scores.strength"
        for f in feat_legality.blocking(real_index(), state)
    )


def _setup_problems(table: Table, state: Dnd5eCharacterState) -> list[str]:
    with table.factory() as s:
        _, problems, _ = rpg_setup._judge(
            s, table.package, state.model_dump(mode="json"), [], now=NOW
        )
    return problems


def _bind_problems(
    table: Table, story: object, state: Dnd5eCharacterState
) -> list[str]:
    with table.factory() as s:
        _, problems = companions.judge(
            s,
            story,  # type: ignore[arg-type]
            table.package,
            _proposal(sheet=state.model_dump(mode="json")),
            now=NOW,
        )
    return problems


@pytest.mark.parametrize(
    ("method", "scores", "named"),
    [
        ("standard_array", ARRAY, None),
        ("point_cost", COST_27, None),
        ("standard_array", ARRAY_TWO_15S, "not the Standard Array"),
        ("point_cost", COST_28, "Point Cost has 27"),
    ],
)
def test_hero_setup_and_companion_bind_judge_the_method_alike(
    table: Table,
    srd_content: Seeder,
    method: str,
    scores: tuple[int, ...],
    named: str | None,
) -> None:
    story, _ = _story(table, srd_content)
    state = _with(fighter((LEVEL_1,), 11), method, scores)
    for problems in (
        _setup_problems(table, state),
        _bind_problems(table, story, state),
    ):
        hits = [p for p in problems if "ability_score_method" in p]
        if named is None:
            assert hits == [], hits
        else:
            assert len(hits) == 1 and named in hits[0], problems


def test_the_revision_gate_refuses_a_method_newly_made_wrong() -> None:
    """A stored legal Point Cost sheet revised to 28 points is refused; an
    earlier sheet with no method is never refused for what it already was,
    and recording a method its scores cannot give is refused."""
    index = real_index()
    base = legal_character(index, "classes.fighter", 1)
    stored = _with(base, "point_cost", COST_27)
    rpg_sheet._judge_revision(index, stored, stored)
    with pytest.raises(InvalidStateError, match="Point Cost has 27"):
        rpg_sheet._judge_revision(index, stored, _with(base, "point_cost", COST_28))
    legacy = _with(base, None, ARRAY_TWO_15S)
    rpg_sheet._judge_revision(index, legacy, legacy)
    rpg_sheet._judge_revision(index, legacy, _with(base, "rolled", ARRAY_TWO_15S))
    with pytest.raises(InvalidStateError, match="not the Standard Array"):
        rpg_sheet._judge_revision(
            index, legacy, _with(base, "standard_array", ARRAY_TWO_15S)
        )


def test_the_setup_screen_shows_the_method_beside_the_scores() -> None:
    from afterworlds.api.rpg_setup import _sheet_rows

    state = _with(fighter((LEVEL_1,), 11), "point_cost", COST_27)
    labels = [r.label for r in _sheet_rows(state.model_dump(mode="json"))]
    at = labels.index("Ability scores")
    assert labels[at + 1] == "Ability score method"


def _envelope(path: str, state: Dnd5eCharacterState) -> object:
    from afterworlds.pipeline.rpg.setup_writer import (
        CharacterProposalResult,
        RpgSetupEnvelope,
    )

    return RpgSetupEnvelope(
        schema_version=1,
        gm_text="Here is your character.",
        result=CharacterProposalResult(
            kind="character_proposal",
            path=path,  # type: ignore[arg-type]
            character=state.model_dump(mode="json"),
        ),
    )


@pytest.mark.parametrize(
    ("path", "method", "scores", "asked"),
    [
        # A new GM-led build names its method; until then the question shows.
        ("gm_led", None, BUILDERS, "ask the Sojourner which method"),
        # The Sojourner's own rolled results stay valid (3-18 only).
        ("gm_led", "rolled", BUILDERS, None),
        ("gm_led", "standard_array", ARRAY_TWO_15S, "not the Standard Array"),
        # An imported completed sheet stating no method is not asked.
        ("completed_sheet", None, BUILDERS, None),
    ],
)
def test_setup_asks_a_gm_led_build_for_its_method_and_accepts_only_a_whole_one(
    table: Table,
    srd_content: Seeder,
    path: str,
    method: str | None,
    scores: tuple[int, ...],
    asked: str | None,
) -> None:
    from uuid import uuid4

    from afterworlds.models.enums import RpgSetupPhase
    from afterworlds.persistence.crud.session_state import (
        get_rpg_session_state_by_story,
    )
    from afterworlds.services.dnd5e_state import store as character_store
    from tests.services.dnd5e_state.test_sheet_proficiencies import _setup_story
    from tests.services.dnd5e_state.test_sheet_revision import seeded

    seeded(table, srd_content)
    story, node = _setup_story(table)
    state = _with(fighter((LEVEL_1,), 11), method, scores)
    envelope: Any = _envelope(path, state)  # type: ignore[arg-type]
    if path == "gm_led":
        # A GM-led build on C28 is asked its starting equipment too: state a
        # legal one, so only the method question can remain.
        state, choice = all_gold(state)
        envelope = _envelope(path, state)  # type: ignore[arg-type]
        envelope = envelope.model_copy(
            update={
                "result": envelope.result.model_copy(
                    update={"starting_equipment": choice}
                )
            }
        )
    with table.factory() as s, s.begin():
        rpg_setup.apply_envelope(
            s, story, node, RpgSetupPhase.CHARACTER_CREATION, uuid4(), envelope, now=NOW
        )
    with table.factory() as s:
        candidate = rpg_setup.load_setup(s, node).candidate
    assert candidate is not None
    hits = [p for p in candidate.problems if "ability_score_method" in p]
    if asked is None:
        assert hits == [] and candidate.problems == [], candidate.problems
        with table.factory() as s, s.begin():
            rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
        with table.factory() as s:
            rpg = get_rpg_session_state_by_story(s, story)
            assert rpg is not None
            stored = character_store.get_character(s, rpg.character_sheet_id)
            assert stored is not None
            # Recorded as stated; never inferred where none was stated.
            assert stored.state.ability_score_method == method
        return
    assert len(hits) == 1 and asked in hits[0], candidate.problems
    with pytest.raises(rpg_setup.SetupInvalidError), table.factory() as s, s.begin():
        rpg_setup.accept_character(s, story, candidate.revision, now=NOW)
    with table.factory() as s:
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None
        assert character_store.get_character(s, rpg.character_sheet_id) is None
