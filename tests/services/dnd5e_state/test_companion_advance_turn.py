"""#231 M2 (K-10; Codex finding on ``CompanionAdvanceProposal``): the
GameMaster advances a classed companion 3 -> 4 -> 5 in ordinary delivered
Turns, through the real adjudication tool and prompt contract.

The real orchestrator and adjudication pass service run on a real database
with the production companion checker, subject loader and scene loader. The
scripted GameMaster sees only its own request. It builds each
``companion_advance`` from the ``next_level`` entry in that request's
mechanical scene, never from a refusal. Proved: the tool schema takes
``picks`` and the system prompt states the contract; level 4 takes the
Ability Score Improvement, a Constitution increase and a fourth Weapon
Mastery kind in one Turn, and the maximum follows the new modifier at every
level. A missing increase, an unlisted key, level 4's picks replayed at
level 5, or a Turn that fails after the Writer fails the Turn and writes
nothing; the retry advances once. The sheet reloads legal and ready."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import sqlalchemy as sa

from afterworlds.api.pipeline_wiring import (
    _make_rpg_companion_checker,
    _make_rpg_scene_loader,
    _make_rpg_subject_loader,
)
from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.persistence.orm.dnd5e_state import RpgSheetAdvancementORM
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import grants, sheet_legality
from afterworlds.services import companions
from afterworlds.services.dnd5e_state import service as character_service
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.turn import load_turn_character
from tests.services.dnd5e_state.builders import real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_companion_bind_turn import _bind
from tests.services.dnd5e_state.test_companion_level_choices import _with_xp
from tests.services.dnd5e_state.test_experience_award_turn import playing, proposals
from tests.services.dnd5e_state.test_sheet_correction_turn import GameMaster, Rig, rig

Seeder = Callable[..., None]
FIGHTER = "classes.fighter"
ASI = "feats.ability_score_improvement"
SCENE = "Mechanical scene (GameMaster only; name ids only from here):\n"


def _scene(request: Any) -> dict[str, Any]:
    [text] = [b.text for b in request.rendered_blocks if b.text.startswith(SCENE)]
    return json.loads(text[len(SCENE) :])  # type: ignore[no-any-return]


@dataclass
class ReadingGameMaster(GameMaster):
    """Answers each request from what that request shows it."""

    decide: Callable[[dict[str, Any]], Any] | None = None

    def call(self, request: Any) -> Any:
        if self.decide is not None:
            self.parts = [self.decide(_scene(request))]
        return super().call(request)


def _offer(scene: dict[str, Any], sheet: UUID) -> dict[str, Any] | None:
    [me] = [s for s in scene["subjects"] if s["subject_id"] == str(sheet)]
    found = [o for o in me.get("next_level", []) if o["class_record_key"] == FIGHTER]
    return found[0] if found else None


def _chosen(choices: list[dict[str, Any]]) -> list[str]:
    """Every listed choice made from its listed keys: the Ability Score
    Improvement where a feat is offered, then a Constitution increase from
    its ``then``; otherwise the first keys, as many as remain."""
    picks: list[str] = []
    for c in choices:
        options = c["options"]
        if "then" in c:
            take = next((o for o in options if o.endswith(f":{ASI}")), options[0])
            picks.append(take)
            for follow in c["then"].get(take, []):
                con = [o for o in follow["options"] if "constitution=2" in o] or [
                    o for o in follow["options"] if "constitution" in o
                ]
                picks += (con or follow["options"])[: follow["remaining"]]
        else:
            picks += options[: c["remaining"]]
    return picks


def _advance(sheet: UUID, offer: dict[str, Any], **override: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    choices = offer.get("picks", [])
    if "subclass" in offer:
        subclass, listed = next(iter(offer["subclass"].items()))
        fields["subclass"] = subclass
        choices = listed["picks"]
    return {
        "subject": {"kind": "character", "subject_id": str(sheet)},
        "class_record_key": FIGHTER,
        "hit_points": "fixed",
        "picks": _chosen(choices),
        "reason": "the road has taught them",
        **fields,
        **override,
    }


def _rig(table: Table, story: UUID, gamemaster: GameMaster) -> Rig:
    r = rig(table, story, gamemaster)
    service = r.orch._rpg_adjudication_service  # noqa: SLF001 - test wiring
    service._companion_checker = _make_rpg_companion_checker(table.factory)
    service._subject_loader = _make_rpg_subject_loader(table.factory)
    service._scene_loader = _make_rpg_scene_loader(table.factory)
    return r


def _sheet(table: Table, sheet: UUID) -> tuple[int, Any, int]:
    with table.factory() as s:
        stored = character_service.read_character(s, sheet)
        events = s.execute(
            sa.select(sa.func.count()).where(
                RpgSheetAdvancementORM.sheet_id == str(sheet),
                RpgSheetAdvancementORM.kind == "advanced",
            )
        ).scalar_one()
    return stored.revision, stored.state, events


def _con(state: Any) -> int:
    score, _ = grants.ability_score(real_index(), state, AbilityScore.CONSTITUTION)
    return (score - 10) // 2


def test_the_gamemaster_advances_a_companion_to_level_5_from_the_scene(
    table: Table, srd_content: Seeder
) -> None:
    story, _ = playing(table, srd_content)
    seen: list[dict[str, Any]] = []
    gm = ReadingGameMaster(decide=lambda _: proposals(companion_bind=_bind()))
    r = _rig(table, story, gm)
    try:
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        with table.factory() as s:
            [sheet] = companions.open_companions(s, story)
        # Without the Experience Points the scene lists no next level.
        gm.decide = lambda scene: seen.append(scene) or proposals()
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        assert _offer(seen[-1], sheet) is None
        _with_xp(table, sheet, 6500)

        def from_scene(scene: dict[str, Any]) -> Any:
            seen.append(scene)
            offer = _offer(scene, sheet)
            assert offer is not None and "refusal" not in offer
            return proposals(companion_advance=_advance(sheet, offer))

        for level in (2, 3):
            gm.decide = from_scene
            result = r.turn()
            assert (
                result.disposition is PipelineDisposition.DELIVERED
            ), result.pipeline_error_summary
            assert len(_sheet(table, sheet)[1].level_history) == level
        assert "classes.fighter.champion" in _offer(seen[-1], sheet)["subclass"]  # type: ignore[index]

        # Level 4, as the scene lists it before any proposal.
        gm.decide = lambda scene: seen.append(scene) or proposals()
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        four = _offer(seen[-1], sheet)
        assert four is not None and four["class_level"] == 4
        [feat] = [c for c in four["picks"] if "then" in c]
        take = next(o for o in feat["options"] if o.endswith(f":{ASI}"))
        [increase] = feat["then"][take]
        complete = _chosen(four["picks"])
        assert take in complete and complete[1] in increase["options"]
        assert any(c["kind"] != feat["kind"] for c in four["picks"])  # mastery
        three = _sheet(table, sheet)
        hero_writes = len(r.writer.calls)

        def refused(picks: list[str], summary: str | None = None) -> None:
            gm.decide = lambda scene: proposals(
                companion_advance=_advance(sheet, four, picks=picks)
            )
            result = r.turn()
            assert result.disposition is PipelineDisposition.PIPELINE_ERROR
            assert "cannot be advanced" in (result.pipeline_error_summary or "")
            assert _sheet(table, sheet) == three  # nothing written

        refused([take, *complete[2:]])  # the increase left out
        refused([*complete, "weapon_mastery:not-a-listed-key"])
        refused([*complete, complete[-1]])  # a surplus repeat
        assert len(r.writer.calls) == hero_writes  # refused before narration

        # A Turn that fails after the Writer writes nothing; the retry once.
        gm.decide = from_scene
        r.writer.raise_exc = RuntimeError("the Writer failed")
        assert r.turn().disposition is not PipelineDisposition.DELIVERED
        assert _sheet(table, sheet) == three
        r.writer.raise_exc = None
        result = r.turn()
        assert (
            result.disposition is PipelineDisposition.DELIVERED
        ), result.pipeline_error_summary
        _, state4, events4 = _sheet(table, sheet)
        assert events4 == three[2] + 1
        assert len(state4.level_history) == 4
        assert _con(state4) == _con(three[1]) + 1
        assert state4.hit_points.maximum == 10 + 6 * 3 + 4 * _con(state4)
        index = real_index()
        assert sheet_legality.stated_maximum(index, state4)[0] == (
            state4.hit_points.maximum
        )
        with table.factory() as s:
            event = s.scalars(
                sa.select(RpgSheetAdvancementORM).where(
                    RpgSheetAdvancementORM.sheet_id == str(sheet),
                    RpgSheetAdvancementORM.turn_id == str(result.turn_id),
                )
            ).one()
        assert event.payload["level"] == 4
        assert event.payload["gamemaster_picks"] == complete

        # Level 5 lists nothing to pick; level 4's picks replayed are stale.
        four_state = _sheet(table, sheet)
        gm.decide = lambda scene: seen.append(scene) or proposals(
            companion_advance=_advance(
                sheet, _offer(scene, sheet) or {}, picks=complete
            )
        )
        stale = r.turn()
        assert stale.disposition is PipelineDisposition.PIPELINE_ERROR
        assert _sheet(table, sheet) == four_state
        five = _offer(seen[-1], sheet)
        assert five is not None and five["class_level"] == 5
        assert five["picks"] == []
        gm.decide = from_scene
        assert r.turn().disposition is PipelineDisposition.DELIVERED
        # The GameMaster's request carried the tool field and the contract.
        asked = r.gamemaster.requests[-1]
        schema = asked.tool_definitions[0].input_schema["properties"]
        advance = schema["companion_advance"]["oneOf"][0]["properties"]
        assert "picks" in advance
        assert "next_level" in schema["companion_advance"]["description"]
        assert "A companion gains a level only by your `companion_advance`" in " ".join(
            asked.system_blocks[0].text.split()
        )
    finally:
        r.orch.close()

    with table.factory() as s:  # reload in a fresh session
        stored = character_service.read_character(s, sheet)
        assert load_turn_character(s, sheet, now=NOW).ready
    state5 = stored.state
    assert len(state5.level_history) == 5
    assert state5.hit_points.maximum == 10 + 6 * 4 + 5 * _con(state5)
    assert sheet_legality.stated_maximum(index, state5)[0] == state5.hit_points.maximum
    assert validation.validate_character(index, state5) == ()
    assert [f.feat_record_key for f in state5.feats or ()][-1] == ASI
