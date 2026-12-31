"""CRD Issue 15d (#231 Owner choice A): Berserker Retaliation on ordinary
delivered Turns, through the orchestrator, the real adjudication pass and the
real action-resolution sequence, and resumed after the player answers.

A wolf's Bite hits a Berserker 10 from within 5 feet on the wolf's turn; the
GameMaster offers Retaliation right after it. The announce Turn rolls the
Bite and pauses for the player's choice, applying and auditing nothing; the
answer advances the sequence and the resume delivers it. Taken: the club
attack's dice are drawn once, after the answer, the wolf is hit, and the
Reaction is spent in the stored coordination. Let go: nothing more is drawn
and the Reaction stays open. Hidden, nothing of the Bite reaches the player:
not the question, the Turns' Writer views or the resumed narration's views.

Authority: the recorded, selected release (C23), its Retaliation facts
checked (``test_retaliation.typed_index``); the wolf, the club, the character
and the coordination are stored rows the commits check.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest

from afterworlds.entitlement.enums import RuntimeAccessPath
from afterworlds.ingestion.mechanical.representation import ConditionKind
from afterworlds.models.dnd5e_state import (
    CreatureState,
    DeathState,
    HitPoints,
    InitiativeEntry,
    SubjectReference,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import RpgInteractionPhase
from afterworlds.models.rpg import DiceResult, MechanicalDecisionSubmission
from afterworlds.pipeline.orchestrator import PipelineDisposition
from afterworlds.pipeline.rpg import grapple, retaliation
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.dice import SystemRandomDiceService
from afterworlds.pipeline.rpg.sequence import ActionResolutionService
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination, holdings, validation
from afterworlds.services.dnd5e_state import store as state_store
from afterworlds.services.dnd5e_state.holdings import (
    Holder,
    HolderKind,
    create_item,
    items_held_by,
)
from afterworlds.services.dnd5e_state.turn import TurnCharacter, TurnCreature
from tests.pipeline.orchestrator import test_spatial_turn as spatial
from tests.pipeline.rpg.test_adjudication_service import _FakeProvider
from tests.pipeline.rpg.test_retaliation import BERSERKER, typed_index
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

TAKE, LET_GO = f"{retaliation.TAKE}:0", retaliation.LET_GO
TAKE_UNARMED = f"{retaliation.TAKE}:1"
#: What names the Bite: its source, entry and damage.
SECRETS = ("wolf", "bite", "piercing")


class _Pass:
    """The real adjudication pass (provider stubbed); every subject is read
    from the store under the typed authority, as production's readers do."""

    def __init__(self, factory: Any) -> None:
        self._factory = factory
        self.rolls: list[dict[str, Any]] = []
        self.service = RpgAdjudicationPassService(
            adapter=D20RulesSystemAdapter(),
            subject_loader=self._subject,
            coordination_loader=self._coordination,
            bounded_loader=lambda _story, _ref: [],
            aura_loader=lambda _story: [],
        )
        self.sheet_id: UUID | None = None

    def _coordination(self, story_id: UUID) -> Any:
        with self._factory() as s:
            return coordination.read(s, story_id)

    def character(self) -> TurnCharacter:
        assert self.sheet_id is not None
        index = typed_index()
        with self._factory() as s:
            stored = state_store.get_character(s, self.sheet_id)
            assert stored is not None
            items = items_held_by(s, Holder(HolderKind.CHARACTER, self.sheet_id))
        ready = validation.validate_character(
            index, stored.state
        ) + validation.character_readiness(index, stored.state)
        return TurnCharacter(stored, ready, items, index)

    def _subject(self, _story: UUID, ref: Any) -> Any:
        if ref.kind == "character":
            return self.character()
        with self._factory() as s:
            stored = state_store.get_creature(s, ref.subject_id)
        assert stored is not None
        return TurnCreature(stored, (), (), typed_index())

    def is_adjudicable(self, sheet: Any) -> bool:
        return D20RulesSystemAdapter().is_adjudicable(sheet)

    def adjudicate(self, ctx: Any, state: Any, sheet: Any, dice: Any, **kw: Any) -> Any:
        kw["provider"] = _FakeProvider(self.rolls)
        return self.service.adjudicate(ctx, state, sheet, dice, **kw)

    def prepare_turn(self, *args: Any, **kw: Any) -> Any:
        return self.service.prepare_turn(*args, **kw)

    def resolve_turn(self, *args: Any, **kw: Any) -> Any:
        return self.service.resolve_turn(*args, **kw)


class _World:
    def __init__(self, rig: spatial._Rig, adjudication: _Pass, wolf: UUID) -> None:
        self.rig, self.adjudication, self.wolf = rig, adjudication, wolf
        self.sequences: ActionResolutionService | None = None

    @property
    def me(self) -> SubjectReference:
        return SubjectReference(kind="character", subject_id=self.rig.sheet.sheet_id)

    def spent(self) -> bool:
        with self.rig.session_factory() as s:
            document = coordination.read(s, self.rig.story_id).document
        return coordination.reaction_spent(document, self.me)

    def hp(self) -> int:
        hp = self.adjudication.character().stored.state.hit_points
        assert hp is not None
        return hp.current

    def wolf_hp(self) -> int:
        with self.rig.session_factory() as s:
            stored = state_store.get_creature(s, self.wolf)
        assert stored is not None and stored.state.hit_points is not None
        return stored.state.hit_points.current


@pytest.fixture()
def rolled(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Backend dice: every d20 15 (each die of an Advantage or Disadvantage
    pair), every other die 3. Each expression drawn is recorded."""
    seen: list[str] = []

    def roll(self: object, expression: str) -> DiceResult:
        seen.append(expression)
        count, _, rest = expression.partition("d")
        face = 15 if rest.startswith("20") else 3
        raw = (face,) * int(count)
        return DiceResult(expression=expression, raw_rolls=raw, chosen=face)

    monkeypatch.setattr(SystemRandomDiceService, "roll", roll)
    return seen


@pytest.fixture()
def world(
    session_factory: Any, monkeypatch: pytest.MonkeyPatch, rolled: list[str]
) -> Iterator[_World]:
    index = typed_index()
    # The builder's legal Hit Points (7) and Strength 8: the Bite's 3 + 2
    # leaves them standing; the club's 3 - 1 deals 2.
    state = legal_character(index, "classes.barbarian", 10, subclass=BERSERKER)
    hero = srd_character(state, index=index)
    monkeypatch.setattr(spatial, "srd_character", lambda: hero)
    # This store has no rules package: the club's admission reads the
    # character's binding from the typed authority in memory (as ``s1``).
    monkeypatch.setattr(holdings, "require_current", lambda *_a, **_k: None)
    monkeypatch.setattr(holdings, "authority_index", lambda *_a, **_k: index)
    adjudication = _Pass(session_factory)
    rig = spatial._make_rig(session_factory, adjudication=adjudication)
    adjudication.sheet_id = rig.sheet.sheet_id
    wolf_state = CreatureState(
        template_record_key="animals.wolf",
        hit_points=HitPoints(current=40, maximum=40, temporary=0),
        conditions=(),
        active_effects=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=ZeroHitPointTreatment(subject="monster"),
    )
    with session_factory() as s:
        wolf = state_store.create_creature(
            s, rig.story_id, "Wolf", wolf_state, index.binding, now="t"
        ).creature_id
        create_item(
            s,
            index,
            Holder(HolderKind.CHARACTER, rig.sheet.sheet_id),
            "equipment.weapons.club",
            equipped=True,
            now="t",
        )
        read = coordination.read(s, rig.story_id)
        order = (
            InitiativeEntry(
                subject=SubjectReference(kind="creature", subject_id=wolf), total=20
            ),
            InitiativeEntry(
                subject=SubjectReference(
                    kind="character", subject_id=rig.sheet.sheet_id
                ),
                total=10,
            ),
        )
        doc, start = coordination.start_encounter(
            read.document, order, encounter_id=uuid4()
        )
        coordination.commit(s, read, doc, (start,), turn_id=uuid4(), now="t")
        s.commit()
    session_state = rig.orch._rpg_session_resolver(rig.story_id)  # noqa: SLF001

    def current(_story: UUID) -> tuple[Any, TurnCharacter]:
        return session_state, adjudication.character()

    rig.orch._rpg_session_sheet_resolver = current  # noqa: SLF001
    made = _World(rig, adjudication, wolf)
    made.sequences = ActionResolutionService(
        adjudication,  # type: ignore[arg-type]
        D20RulesSystemAdapter(),
        SystemRandomDiceService(),
        session_factory,
        current,
    )
    rig.orch._rpg_sequence_service = made.sequences  # noqa: SLF001
    try:
        yield made
    finally:
        rig.orch.close()


def _ref(kind: str, subject_id: UUID) -> dict[str, str]:
    return {"kind": kind, "subject_id": str(subject_id)}


def _edge(operation: str, wolf: UUID) -> dict[str, Any]:
    return {
        "check_label": "Turn",
        "subsystem_tag": "turn",
        "visibility": "shown",
        "operation": operation,
        "subject": _ref("creature", wolf),
    }


def _bite(world: _World, visibility: str) -> dict[str, Any]:
    return {
        "check_label": "The wolf bites",
        "subsystem_tag": "attack",
        "visibility": visibility,
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": _ref("creature", world.wolf),
            "entry": "Bite",
            "target": _ref("character", world.rig.sheet.sheet_id),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "allies_within_5_feet_of_target": [],
        },
    }


def _offers(world: _World) -> list[dict[str, Any]]:
    """The GameMaster's Retaliation offer: the club in hand, with one
    judgment and scene. The engine adds every Unarmed Strike way
    (``retaliation.expand``): on the selected release its Damage option,
    Shove's push and prone and, the club leaving a hand free, Grapple, the
    wolf saving with ``target_save`` against a Shove or Grapple."""
    [club] = world.adjudication.character().items
    return [
        {
            "check_label": "Strike back",
            "subsystem_tag": "attack",
            "visibility": "shown",
            "operation": "weapon_attack",
            "reaction_to": retaliation.offer_for(world.wolf),
            "retaliation": {
                "source_remains_hidden": False,
                "unseen_by_source": False,
                "basis": "it bit from beside them in the open",
                "target_save": "strength",
            },
            "weapon_attack": {
                "weapon_item_id": str(club.item_id),
                "target": _ref("creature", world.wolf),
                "range": "within_reach",
                "cover": "none",
                "attacker_light": "bright",
                "target_light": "bright",
                "hands": {
                    "held": [{"item_id": str(club.item_id), "hands": 1}],
                    "free_hands": 1,
                },
            },
        }
    ]


#: The ways the player is offered on the selected release: the club, then
#: the added Unarmed Strike's Damage, Shove push, Shove prone and Grapple.
WAYS = 5
TAKE_PRONE = f"{retaliation.TAKE}:3"


def _options(ways: int = WAYS) -> list[str]:
    """The player's question: one Take per way, in order, then Let it go."""
    return [*(f"{retaliation.TAKE}:{i}" for i in range(ways)), LET_GO]


def _views(result: Any) -> list[Any]:
    adjudicated = result.rpg_adjudication_result
    if adjudicated is None:
        return []
    return [v.model_dump(mode="json") for v in adjudicated.writer_views]


def _records(world: _World, sequence_id: UUID) -> list[dict[str, Any]]:
    import sqlalchemy as sa

    with world.rig.session_factory() as s:
        raw = s.execute(
            sa.text(
                "SELECT records_json FROM action_resolution_sequences"
                " WHERE sequence_id = :q"
            ),
            {"q": str(sequence_id)},
        ).scalar_one()
    return [json.loads(r["modifiers_json"]) for r in json.loads(raw)]


@pytest.mark.parametrize("visibility", ["shown", "hidden"])
@pytest.mark.parametrize("answer", [TAKE, TAKE_UNARMED, LET_GO])
def test_the_bite_pauses_for_the_player_and_the_resume_delivers_their_choice(
    world: _World, rolled: list[str], visibility: str, answer: str
) -> None:
    sequences = world.sequences
    assert sequences is not None
    before = world.hp()
    # Four proposals: the bound counts the GameMaster's, never an added way.
    world.adjudication.rolls = [
        _edge("begin_turn", world.wolf),
        _bite(world, visibility),
        *_offers(world),
        _edge("end_turn", world.wolf),
    ]
    announce = world.rig.turn("I brace as the wolf lunges.")
    assert (
        announce.disposition is PipelineDisposition.DELIVERED
    ), announce.pipeline_error_summary
    # The Bite's dice are drawn; nothing lands or is audited before the answer.
    assert rolled == ["1d20", "1d6"], rolled
    assert world.hp() == before and world.wolf_hp() == 40
    assert spatial._audit_rows(world.rig) == []
    view = sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    assert view.interaction_phase is RpgInteractionPhase.PENDING_MECHANICAL_DECISION
    decision = view.pending_decision
    assert [o.option_id for o in decision.options] == _options()
    asked = decision.model_dump_json().lower()
    for secret in (*SECRETS, str(world.wolf)):
        assert secret not in asked, secret

    ready = sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=decision.decision_request_id,
            expected_decision_revision=decision.decision_revision,
            option_id=answer,
        )
    )
    assert ready.interaction_phase is RpgInteractionPhase.READY_FOR_NARRATION
    resumed = world.rig.orch.orchestrate_rpg_resume(
        world.rig.story_id,
        world.rig.node_id,
        ready.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )
    assert (
        resumed.disposition is PipelineDisposition.DELIVERED
    ), resumed.pipeline_error_summary
    taken = answer != LET_GO
    # The Bite's dice were never drawn again: only the chosen attack's, if
    # taken (the Bite left them Prone, so at Disadvantage). The Unarmed
    # Strike's 1 plus Strength rolls no damage die.
    expected = {TAKE: ["2d20kl1", "1d4"], TAKE_UNARMED: ["2d20kl1"], LET_GO: []}
    assert rolled[2:] == expected[answer], rolled
    assert world.hp() < before  # the Bite landed, once
    assert world.spent() is taken
    records = _records(world, ready.sequence_id)
    bite, club, unarmed = records[1], records[2], records[3]
    offer, other = (unarmed, club) if answer == TAKE_UNARMED else (club, unarmed)
    assert bite["operation"] == "creature_attack" and bite["hit"] is True
    assert offer["retaliation"]["choice"] == answer
    assert other["retaliation"] == "not_chosen" and other["choice"] == answer
    # The added Shove and Grapple ways, never chosen here, apply nothing.
    assert len(records) == 2 + WAYS + 1  # begin, Bite, the ways, end
    for unchosen in records[4 : 2 + WAYS]:
        assert unchosen["retaliation"] == "not_chosen", unchosen
    if taken:
        assert offer["operation"] == "weapon_attack" and offer["hit"] is True
        assert offer["retaliation"]["judgment"]["source_remains_hidden"] is False
        dealt = offer["damage"]["taken"]
        assert (world.wolf_hp() == 40 - dealt) and dealt >= 0
    else:
        assert offer["operation"] == "decline_reaction"
        assert world.wolf_hp() == 40
    if answer == TAKE:
        assert dealt > 0
    if answer == TAKE_UNARMED:
        assert offer["weapon"] == retaliation.UNARMED_STRIKE
        assert offer["damage_rolls"] == []
        assert dealt == max(0, 1 + offer["breakdown"]["strength_modifier"])
    # A replayed resume is refused, not applied twice.
    again = world.rig.orch.orchestrate_rpg_resume(
        world.rig.story_id,
        world.rig.node_id,
        ready.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.spent() is taken
    if visibility == "hidden":
        # Owner ruling A: nothing of the hidden Bite reaches the Sojourner;
        # their own club attack names only the club.
        told = json.dumps(
            [_views(announce), _views(resumed), decision.model_dump(mode="json")]
        ).lower()
        for secret in (*SECRETS, str(world.wolf)):
            assert secret not in told, secret


def _explicit(world: _World) -> list[dict[str, Any]]:
    """Every way written out by the GameMaster: the club and four Unarmed
    Strike ways, accepted where they fit the bound."""
    [club] = _offers(world)
    ways: list[dict[str, Any]] = [club]
    for option, outcome in (
        ("damage_option", None),
        ("shove_option", "push"),
        ("shove_option", "prone"),
        ("grapple_option", None),
    ):
        attack = {**club["weapon_attack"], "weapon_item_id": None}
        attack["unarmed_strike"] = option
        if option != "damage_option":
            attack |= {
                "save_ability": "strength",
                "shove_outcome": outcome,
                "push_ft": 5 if outcome == "push" else None,
            }
        ways.append({**club, "weapon_attack": attack})
    return ways


@pytest.mark.parametrize(
    "shape",
    [
        pytest.param("explicit", id="every-way-written-is-eight"),
        pytest.param("unrelated", id="two-more-proposals-is-six"),
    ],
)
def test_the_raw_bound_counts_what_the_gamemaster_wrote(
    world: _World, rolled: list[str], shape: str
) -> None:
    """The five-proposal bound is unchanged and counts the GameMaster's
    proposals before any way is added: every way written out with the turn's
    edges (8), or the four-proposal offer with two more (6), is refused
    before any die, with nothing applied."""
    offers = _explicit(world) if shape == "explicit" else _offers(world)
    extra = [] if shape == "explicit" else [_edge("end_turn", world.wolf)] * 2
    before = world.hp()
    world.adjudication.rolls = [
        _edge("begin_turn", world.wolf),
        _bite(world, "shown"),
        *offers,
        _edge("end_turn", world.wolf),
        *extra,
    ]
    result = world.rig.turn("I brace as the wolf lunges.")
    assert result.disposition is PipelineDisposition.PIPELINE_ERROR
    raw = 8 if shape == "explicit" else 6
    assert f"{raw} roll proposals exceed the per-turn bound of 5" in str(
        result.pipeline_error_summary
    )
    assert rolled == [] and world.hp() == before and world.wolf_hp() == 40
    assert world.spent() is False and spatial._audit_rows(world.rig) == []


def test_an_added_shove_can_be_the_retaliation(
    world: _World, rolled: list[str]
) -> None:
    """An Unarmed Strike way the engine added (Shove, knocking Prone) is
    offered and taken like the club: it alone resolves, against the wolf's
    stated Strength save (15 + 2 against DC 8 - 1 + 4: saved, so not Prone),
    spending the Reaction once; every other way records ``not_chosen``."""
    sequences = world.sequences
    assert sequences is not None
    world.adjudication.rolls = [
        _edge("begin_turn", world.wolf),
        _bite(world, "shown"),
        *_offers(world),
        _edge("end_turn", world.wolf),
    ]
    announce = world.rig.turn("I brace as the wolf lunges.")
    assert (
        announce.disposition is PipelineDisposition.DELIVERED
    ), announce.pipeline_error_summary
    view = sequences.current(world.rig.story_id)
    assert view is not None and view.pending_decision is not None
    decision = view.pending_decision
    labels = {o.option_id: o.player_visible_label for o in decision.options}
    assert list(labels) == _options()
    assert labels[TAKE_PRONE] == "Strike back with an Unarmed Strike (Shove: prone)"
    assert "can't be resolved" not in decision.prompt
    ready = sequences.submit_decision(
        MechanicalDecisionSubmission(
            decision_request_id=decision.decision_request_id,
            expected_decision_revision=decision.decision_revision,
            option_id=TAKE_PRONE,
        )
    )
    resumed = world.rig.orch.orchestrate_rpg_resume(
        world.rig.story_id,
        world.rig.node_id,
        ready.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )
    assert (
        resumed.disposition is PipelineDisposition.DELIVERED
    ), resumed.pipeline_error_summary
    assert rolled[2:] == ["1d20"], rolled  # the wolf's save alone
    assert world.spent() is True and world.wolf_hp() == 40
    records = _records(world, ready.sequence_id)
    ways = records[2 : 2 + WAYS]
    shove = ways[3]
    assert shove["retaliation"]["choice"] == TAKE_PRONE
    # The Shove's own identity (grapple_ops): named for display, keyed by
    # its Unarmed Strike option, never the damage way's weapon key.
    assert shove["weapon"] == "Unarmed Strike (Shove)"
    assert shove["unarmed_strike"] == shove["option"] == grapple.SHOVE
    # The GameMaster's stated Strength save: the wolf's 15 + 2 against DC
    # 8 + 4 - 1 resists, so nothing is applied and no Prone is stored.
    assert shove["retaliation"]["judgment"]["target_save"] == "strength"
    save = shove["save"]
    assert (save["ability"], save["raw_rolls"], save["breakdown"], save["total"]) == (
        "strength",
        [15],
        {"strength_save": 2},
        17,
    )
    assert shove["dc_breakdown"] == {
        "base": 8,
        "proficiency_bonus": 4,
        "strength_modifier": -1,
    }
    assert shove["dc"] == save["dc"] == 11
    assert shove["result"] == "resisted"
    with world.rig.session_factory() as s:
        wolf = state_store.get_creature(s, world.wolf)
    assert wolf is not None
    assert all(
        c.condition is not ConditionKind.PRONE for c in wolf.state.conditions or ()
    )
    assert [w["retaliation"] for i, w in enumerate(ways) if i != 3] == [
        "not_chosen"
    ] * (WAYS - 1)
    again = world.rig.orch.orchestrate_rpg_resume(
        world.rig.story_id,
        world.rig.node_id,
        ready.sequence_id,
        access_path=RuntimeAccessPath.HOSTED,
        sojourner_id=spatial.SOJOURNER,
    )
    assert again.disposition is PipelineDisposition.PIPELINE_ERROR
    assert world.spent() is True
