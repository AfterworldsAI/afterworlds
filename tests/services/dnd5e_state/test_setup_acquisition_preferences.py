"""#231 -- standing preferences set by the Sojourner as the character gains
the feature, at RPG setup's Accept (Owner, 12 December 2026): Primal
Knowledge's hidden-check Strength skills and Persistent Rage's
hidden-Initiative preference ("regain expended uses", default saved for
later). On a real database with the selected release's records behind the
binding, through the accept route itself with JSON request bodies.

What is proved: the candidate view offers each preference only for a
character that gains its feature; the GM can neither author one in the
candidate nor see either field in the schema it proposes against; Accept
stores the player's choice, and storing none leaves the default; an
inadmissible choice, a stale candidate revision and a retry after acceptance
write nothing; a body from a client that sends neither field is the
default. Gaining Barbarian 15 by level is not reachable (advancement stops at
Barbarian 3), so setup is the only acquisition route proved here.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any, Literal
from uuid import UUID

import pytest

from afterworlds.api import rpg_setup as setup_seam
from afterworlds.api.dto import RpgAcceptCharacterRequest, RpgCharacterCandidateDTO
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.api.routes import rpg_setup as setup_routes
from afterworlds.ingestion.mechanical.representation import DieSize, Skill
from afterworlds.models.dnd5e_state import Dnd5eCharacterState
from afterworlds.models.enums import RpgSetupPhase
from afterworlds.persistence.crud.session_state import get_rpg_session_state_by_story
from afterworlds.services import rpg_setup
from afterworlds.services.dnd5e_state import store as character_store
from tests.services.dnd5e_state.builders import (
    legal_character,
    real_index,
    with_feat_picks,
)
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_sheet_proficiencies import _propose, _setup_story
from tests.services.dnd5e_state.test_sheet_revision import NO_RULE, seeded

Seeder = Callable[..., None]
BARBARIAN = "classes.barbarian"
PRIMAL_SKILLS = ["acrobatics", "intimidation", "perception", "stealth", "survival"]
# A barbarian's base AC calculations differ, so Accept carries the player's
# choice (CRD Issue 15d AC2); these tests are about the preferences beside it.
BASE_AC = {"base_armor_class": "default"}


def _barbarian(level: int) -> Dnd5eCharacterState:
    # A Barbarian gains its subclass at level 3 (classes.md).
    berserker = "classes.barbarian.path_of_the_berserker" if level >= 3 else None
    # Its Ability Score Improvement feats taken: setup asks them before Accept.
    index = real_index()
    return with_feat_picks(
        index,
        legal_character(
            index, BARBARIAN, level, hit_die=DieSize.D12, subclass=berserker
        ),
    )


def _candidate(
    table: Table,
    srd_content: Seeder,
    state: Dnd5eCharacterState,
    path: Literal["gm_led", "completed_sheet"] = "completed_sheet",
) -> tuple[UUID, RpgCharacterCandidateDTO]:
    """*state* proposed in a fresh story's character creation. The binding
    states no Hit Point rule, so the builders' sheets need no evidence; the
    preferences do not depend on it. A completed sheet by default: on C28 a
    GM-led candidate is first asked its starting equipment, which these
    preference tests are not about."""
    seeded(table, srd_content, NO_RULE)
    story, node = _setup_story(table)
    return story, _propose(table, story, node, state, path)


def _accept(table: Table, story: UUID, body: dict[str, Any]) -> dict[str, Any]:
    """POST .../rpg/setup/accept-character as the route runs it."""
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(session_factory=table.factory))
    )
    view = asyncio.run(
        setup_routes.accept_character(
            story,
            RpgAcceptCharacterRequest.model_validate_json(json.dumps(body)),
            request,  # type: ignore[arg-type]
            asyncio.Lock(),
        )
    )
    return view.model_dump(mode="json")


def _refused(table: Table, story: UUID, body: dict[str, Any]) -> ApiErrorResponse:
    with pytest.raises(ApiErrorResponse) as caught:
        _accept(table, story, body)
    return caught.value


def _stored(table: Table, story: UUID) -> Dnd5eCharacterState | None:
    with table.factory() as s:
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None
        found = character_store.get_character(s, rpg.character_sheet_id)
        return None if found is None else found.state


def test_the_candidate_offers_each_preference_only_with_its_feature(
    table: Table, srd_content: Seeder
) -> None:
    _, wizard = _candidate(table, srd_content, legal_character(real_index()))
    assert (
        wizard.primal_strength_options,
        wizard.persistent_rage_preference_offered,
    ) == (
        [],
        False,
    )
    _, third = _candidate(table, srd_content, _barbarian(3))
    assert (third.problems, third.primal_strength_options) == ([], PRIMAL_SKILLS)
    assert third.persistent_rage_preference_offered is False
    _, fifteenth = _candidate(table, srd_content, _barbarian(15))
    assert fifteenth.problems == []
    assert fifteenth.primal_strength_options == PRIMAL_SKILLS
    assert fifteenth.persistent_rage_preference_offered is True


def test_the_gm_cannot_author_either_preference(
    table: Table, srd_content: Seeder
) -> None:
    authored = _barbarian(15).model_copy(
        update={
            "primal_strength_skills": (Skill.STEALTH,),
            "persistent_rage_hidden_initiative": "regain_expended_uses",
            "heroic_inspiration_hidden_reroll": "reroll_natural_1",
            "relentless_endurance_hidden_drop": "use",
            "heroic_warrior_hidden_turn": "decline",
            "sneak_attack_hidden_hit": "apply",
            "tactical_mind_hidden_fail": "spend",
            "uncanny_metabolism_hidden_initiative": "use",
            "alert_hidden_initiative": "take_higher",
            "savage_attacker_hidden_hit": "use",
        }
    )
    story, shown = _candidate(table, srd_content, authored)
    named = len(rpg_setup.PLAYER_PREFERENCES)
    assert shown.problems[:named] == [
        f"{field}: the Sojourner sets this preference on Accept; leave it out"
        for field in rpg_setup.PLAYER_PREFERENCES
    ]
    # Where the binding types the GameMaster's award (C25), any character may
    # come to hold Heroic Inspiration, so the stored preference is admitted
    # as state (#231); the GameMaster still cannot author it (named above),
    # and Accept refuses below.
    refused = _refused(table, story, {"expected_candidate_revision": shown.revision})
    assert refused.status_code == 422
    assert _stored(table, story) is None
    # Nor is either field in the sheet schema the GM proposes against.
    with table.factory() as s:
        node = rpg_setup.anchor_node_id(s, story)
        assert node is not None
        _, block = rpg_setup.render_setup_block(s, story, node, now=NOW)
    schema = next(ln for ln in block.splitlines() if ln.startswith("character_schema"))
    assert "primal_strength_skills" not in schema
    assert "persistent_rage_hidden_initiative" not in schema
    assert "heroic_inspiration_hidden_reroll" not in schema
    assert "experience_points" in schema  # the rest of the sheet is still there


@pytest.mark.parametrize(
    ("sent", "kept"),
    [
        ({}, None),
        (
            {"persistent_rage_hidden_initiative": "regain_expended_uses"},
            "regain_expended_uses",
        ),
    ],
)
def test_a_barbarian_15_sets_persistent_rage_on_accept(
    table: Table, srd_content: Seeder, sent: dict[str, Any], kept: Any
) -> None:
    """Saved for later is the default and is stored as absent; the opt-in is
    stored as the player sent it."""
    story, shown = _candidate(table, srd_content, _barbarian(15))
    view = _accept(
        table,
        story,
        {
            "expected_candidate_revision": shown.revision,
            "primal_strength": ["survival", "stealth"],
            **BASE_AC,
            **sent,
        },
    )
    assert view["phase"] == RpgSetupPhase.PLAY_CONFIGURATION.value
    state = _stored(table, story)
    assert state is not None
    assert state.persistent_rage_hidden_initiative == kept
    # Stored in the option's order, whatever order the body sent.
    assert state.primal_strength_skills == (Skill.STEALTH, Skill.SURVIVAL)


def test_a_barbarian_3_sets_primal_knowledge_or_leaves_it_unset(
    table: Table, srd_content: Seeder
) -> None:
    story, shown = _candidate(table, srd_content, _barbarian(3))
    _accept(
        table,
        story,
        {
            "expected_candidate_revision": shown.revision,
            "primal_strength": [],
            **BASE_AC,
        },
    )
    state = _stored(table, story)
    assert state is not None
    assert state.primal_strength_skills is None
    assert state.persistent_rage_hidden_initiative is None


@pytest.mark.parametrize(
    ("level", "body", "message"),
    [
        (
            3,
            {"persistent_rage_hidden_initiative": "regain_expended_uses"},
            "This character has not gained Persistent Rage",
        ),
        (
            15,
            {"heroic_inspiration_hidden_reroll": "reroll_natural_1"},
            "has not gained Resourceful with a Heroic Inspiration reroll",
        ),
        (3, {"primal_strength": ["athletics"]}, "Choose Strength for hidden checks"),
        (3, {"primal_strength": ["stealth", "stealth"]}, "each once"),
        (
            1,
            {"primal_strength": ["stealth"]},
            "This character has no Primal Knowledge hidden-check preference",
        ),
    ],
)
def test_an_inadmissible_preference_writes_nothing(
    table: Table,
    srd_content: Seeder,
    level: int,
    body: dict[str, Any],
    message: str,
) -> None:
    story, shown = _candidate(table, srd_content, _barbarian(level))
    refused = _refused(
        table, story, {"expected_candidate_revision": shown.revision, **body}
    )
    assert refused.status_code == 422
    assert message in refused.error.message
    assert _stored(table, story) is None
    with table.factory() as s:
        rpg = get_rpg_session_state_by_story(s, story)
        assert rpg is not None and rpg.setup_phase is RpgSetupPhase.CHARACTER_CREATION


def test_an_unknown_preference_value_is_refused_by_the_body() -> None:
    with pytest.raises(ValueError, match="regain_expended_uses"):
        RpgAcceptCharacterRequest.model_validate(
            {
                "expected_candidate_revision": 1,
                "persistent_rage_hidden_initiative": "save_for_later",
            }
        )


def test_a_stale_revision_or_a_retry_after_accepting_changes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    story, shown = _candidate(table, srd_content, _barbarian(15))
    stale = _refused(
        table,
        story,
        {
            "expected_candidate_revision": shown.revision - 1,
            "persistent_rage_hidden_initiative": "regain_expended_uses",
        },
    )
    assert stale.status_code == 409
    assert _stored(table, story) is None
    _accept(table, story, {"expected_candidate_revision": shown.revision, **BASE_AC})
    # The retry (a lost response, or a changed mind) is the accepted no-op:
    # Accept is not a way to edit the preference afterwards.
    _accept(
        table,
        story,
        {
            "expected_candidate_revision": shown.revision,
            "primal_strength": ["stealth"],
            "persistent_rage_hidden_initiative": "regain_expended_uses",
        },
    )
    state = _stored(table, story)
    assert state is not None
    assert state.persistent_rage_hidden_initiative is None
    assert state.primal_strength_skills is None


def test_a_legacy_body_is_the_default() -> None:
    """A client from before this field sends only the revision."""
    body = RpgAcceptCharacterRequest.model_validate({"expected_candidate_revision": 4})
    assert (body.primal_strength, body.persistent_rage_hidden_initiative) == ([], None)


def test_the_view_offers_nothing_once_accepted(
    table: Table, srd_content: Seeder
) -> None:
    story, shown = _candidate(table, srd_content, _barbarian(15))
    _accept(table, story, {"expected_candidate_revision": shown.revision, **BASE_AC})
    with table.factory() as s:
        candidate = setup_seam.build_setup_view(s, story).candidate
    assert candidate is not None
    assert candidate.primal_strength_options == []
    assert candidate.persistent_rage_preference_offered is False
