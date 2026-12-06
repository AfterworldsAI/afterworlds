"""CRD Issue 15d, Owner ruling of 2026-12-06 and its follow-up: a sunlight
determination the GameMaster's proposal left out is obtained, never left to
stop play, and the recorded C12 facts are applied from the finding.

* ``encounters.undetermined`` / ``determined``: who still needs a call, and
  the selection completed from one clarification, with ``ambiguous`` (the
  entry's fair hidden coin) for whoever it still leaves open.
* ``RpgAdjudicationPassService._ask_sunlight``: the one clarification call,
  its usage added to the pass, a useless answer yielding nothing.
* On the recorded C12 successor (the selected release ``real_index`` reads):
  the Shadow, Vampire Spawn and Vampire roll Initiative like the typed five,
  and the Shadow's saving throws read the finding of its entry.

The end-to-end cases are
``tests/ingestion/mechanical/test_sunlight_at_entry_on_published_release.py``.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.entitlement.enums import ModelTier, PipelinePassId
from afterworlds.ingestion.mechanical.representation import AbilityScore
from afterworlds.models.dnd5e_state import (
    InitiativeEntry,
    SubjectReference,
    SunlightFinding,
    TurnCoordination,
)
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import (
    ContestParticipant,
    DiceResult,
    SubjectRef,
    SunlightCall,
)
from afterworlds.pipeline._refusal import ProviderRefusalError
from afterworlds.pipeline._stable_prefix_renderer import RenderedBlock
from afterworlds.pipeline.provider._models import (
    ProviderCallRequest,
    ProviderCallResult,
    ProviderTextPart,
    ProviderToolCallPart,
)
from afterworlds.pipeline.rpg import contests, encounters, saves
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    RefusalKind,
    certify,
)
from afterworlds.pipeline.rpg.models import (
    AdjudicationPassError,
    AdjudicationPassResult,
)
from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
from afterworlds.services.dnd5e_state import coordination
from afterworlds.services.dnd5e_state.coordination import StoredCoordination
from tests.pipeline.rpg.test_encounters import _dice, _ref, _start
from tests.pipeline.rpg.test_sunlight_at_entry import (
    BASIS,
    UNTYPED,
    _call,
    _enter,
    _lit,
    _provenance,
    _run,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature
from tests.services.dnd5e_state.builders import real_index, s1_index

SHADOW = "monsters.shadow.shadow"
#: The recorded C12 successor's projection (``review-15d-m1/recording-c12/``).
C12_PROJECTION = "1093cf94-6d8c-5cf5-8573-ef7025bd6fa6"
SPAWN = "monsters.vampires.vampire_spawn"


def _subject() -> SubjectRef:
    return SubjectRef(kind="creature", subject_id=uuid4())


def _reference(ref: SubjectRef) -> SubjectReference:
    return SubjectReference(kind=ref.kind, subject_id=ref.subject_id)


def _selection(*combatants: SubjectRef, calls: tuple[SunlightCall, ...] = ()) -> Any:
    creatures = [_creature() for _ in combatants]
    selection = _start(creatures).encounter
    assert selection is not None
    return selection.model_copy(
        update={
            "combatants": combatants,
            "tie_order": combatants,
            "sunlight": calls,
        }
    )


def _made(subjects: tuple[SubjectRef, ...], exposure: str, **more: Any) -> SunlightCall:
    return SunlightCall(subjects=subjects, exposure=exposure, basis=BASIS, **more)


# ---------------------------------------------------------------------------
# Who needs a call, and the selection completed
# ---------------------------------------------------------------------------


def test_only_a_bearing_combatant_left_without_a_usable_call_is_missing() -> None:
    lit, bare, plain, stale, prior = (_subject() for _ in range(5))
    selection = _selection(
        lit,
        bare,
        plain,
        stale,
        calls=(
            _made((lit,), "none"),
            # Names a finding the encounter does not record: unusable.
            _made((stale,), "established", same_as=prior),
        ),
    )
    bearing = {lit.subject_id, bare.subject_id, stale.subject_id}
    kept, missing = encounters.undetermined(
        selection, lambda ref: ref.subject_id in bearing
    )
    assert missing == (bare, stale)
    assert kept.sunlight == (selection.sunlight[0],)
    # With the finding recorded, the established call stands.
    kept, missing = encounters.undetermined(
        selection, lambda ref: ref.subject_id in bearing, [_reference(prior)]
    )
    assert missing == (bare,) and kept.sunlight == selection.sunlight


def test_nothing_missing_leaves_the_selection_exactly_as_proposed() -> None:
    lit, prior = _subject(), _subject()
    selection = _selection(lit, calls=(_made((lit,), "established", same_as=prior),))
    # Sunlight does not bear on it: the unusable call is the ordinary
    # checks' to refuse, not this recovery's to drop.
    assert encounters.undetermined(selection, lambda ref: False) == (selection, ())


def test_a_decisive_answer_is_taken_and_the_rest_is_ambiguous_each_alone() -> None:
    a, b, c, prior, stranger = (_subject() for _ in range(5))
    selection = _selection(a, b, c)
    done = encounters.determined(
        selection,
        (a, b, c),
        [
            _made((a,), "sunlight"),
            # Not asked about: ignored.
            _made((stranger,), "none"),
            # Reuses a finding nobody recorded: ignored.
            _made((b,), "established", same_as=prior),
        ],
    )
    assert [(call.subjects, call.exposure, call.basis) for call in done.sunlight] == [
        ((a,), "sunlight", BASIS),
        ((b,), "ambiguous", encounters.UNDETERMINED_BASIS),
        ((c,), "ambiguous", encounters.UNDETERMINED_BASIS),
    ]


def test_an_answer_may_reuse_a_recorded_finding_and_is_taken_once() -> None:
    a, b, prior = (_subject() for _ in range(3))
    done = encounters.determined(
        _selection(a, b),
        (a, b),
        [
            _made((a, b), "established", same_as=prior),
            # A second answer for one already settled: ignored.
            _made((a,), "sunlight"),
            # Names a combatant twice: ignored.
            _made((b, b), "none"),
        ],
        [_reference(prior)],
    )
    (call,) = done.sunlight
    assert (call.subjects, call.exposure, call.same_as) == (
        (a, b),
        "established",
        prior,
    )


def test_a_missing_call_recovered_as_ambiguous_is_one_hidden_coin() -> None:
    """Continued ambiguity through the ordinary entry: the completed
    selection flips its coin before the Initiative die and logs the finding
    as the coin's, with the engine's own basis."""
    wizard, kobold = _attacker(), _creature("monsters.kobold.kobold_warrior")
    proposal, document = _enter("start_encounter", kobold, wizard)
    assert proposal.encounter is not None
    done = proposal.model_copy(
        update={
            "encounter": encounters.determined(
                proposal.encounter, (proposal.encounter.combatants[0],), []
            )
        }
    )
    dice = _dice(1, 9)
    record = _run(done, wizard, dice, document, kobold)
    assert dice.calls == ["1d2", "2d20kl1"]
    assert _provenance(record)["sunlight"] == [
        {
            "subject": _ref(kobold),
            "in_sunlight": True,
            "decided": "coin",
            "basis": encounters.UNDETERMINED_BASIS,
        }
    ]


# ---------------------------------------------------------------------------
# The one clarification call
# ---------------------------------------------------------------------------


class _Provider:
    def __init__(self, *parts: Any, fails: Exception | None = None) -> None:
        self.parts, self.fails = list(parts), fails
        self.requests: list[ProviderCallRequest] = []

    def call(self, request: ProviderCallRequest) -> ProviderCallResult:
        self.requests.append(request)
        if self.fails is not None:
            raise self.fails
        return ProviderCallResult(
            pass_id=request.pass_id,
            provider_name="fake",
            model_identifier="fake:model",
            model_tier=next(iter(ModelTier)),
            content_parts=self.parts,
            input_token_count=40,
            output_token_count=7,
            cache_read_token_count=None,
            cache_creation_token_count=3,
            cache_warmed=False,
            latency_ms=5,
        )


def _request() -> ProviderCallRequest:
    return ProviderCallRequest(
        pass_id=PipelinePassId.RPG_ADJUDICATION,
        system_blocks=[RenderedBlock(text="contract")],
        rendered_blocks=[RenderedBlock(text="scene")],
        max_output_tokens=100,
        forced_tool_name="produce_adjudication_proposals",
    )


def _usage() -> AdjudicationPassResult:
    return AdjudicationPassResult(
        proposals=(),
        writer_views=(),
        latency_ms=10,
        input_token_count=100,
        output_token_count=50,
        cache_read_token_count=20,
        cache_creation_token_count=None,
    )


def _ask(provider: _Provider, asked: list[dict[str, Any]]) -> Any:
    return RpgAdjudicationPassService._ask_sunlight(  # noqa: SLF001
        _request(), provider, asked, _usage()  # type: ignore[arg-type]
    )


def test_the_clarification_reuses_the_context_and_its_usage_joins_the_pass() -> None:
    kobold = _subject()
    asked = [{"subject": kobold.model_dump(mode="json"), "name": "Snik"}]
    provider = _Provider(
        ProviderToolCallPart(
            tool_name="determine_sunlight",
            tool_input={
                "sunlight": [
                    _call([], "none") | {"subjects": [kobold.model_dump(mode="json")]},
                    {"subjects": [], "exposure": "sunlight", "basis": "ill-formed"},
                ]
            },
        )
    )
    calls, usage = _ask(provider, asked)
    # The well-formed call is read; the ill-formed one is dropped, not raised.
    assert [(c.subjects, c.exposure) for c in calls] == [((kobold,), "none")]
    (sent,) = provider.requests
    base = _request()
    # The same system contract and context, then the question; one forced tool.
    assert sent.system_blocks == base.system_blocks
    assert sent.rendered_blocks[:-1] == base.rendered_blocks
    question = sent.rendered_blocks[-1].text
    assert "[Sunlight clarification]" in question
    assert str(kobold.subject_id) in question and "Snik" in question
    assert sent.forced_tool_name == "determine_sunlight"
    assert [t.name for t in sent.tool_definitions] == ["determine_sunlight"]
    # Both calls are settled with the pass; an unreported count stays so.
    assert (
        usage.latency_ms,
        usage.input_token_count,
        usage.output_token_count,
        usage.cache_read_token_count,
        usage.cache_creation_token_count,
    ) == (15, 140, 57, 20, 3)


@pytest.mark.parametrize(
    "parts",
    [
        [],
        [ProviderTextPart(text="it is hard to say")],
        [
            ProviderToolCallPart(
                tool_name="produce_adjudication_proposals", tool_input={}
            )
        ],
        [ProviderToolCallPart(tool_name="determine_sunlight", tool_input={})],
        [
            ProviderToolCallPart(
                tool_name="determine_sunlight", tool_input={"sunlight": "noon"}
            )
        ],
    ],
)
def test_a_useless_answer_yields_no_call_and_is_asked_only_once(
    parts: list[Any],
) -> None:
    provider = _Provider(*parts)
    calls, usage = _ask(provider, [])
    assert calls == [] and len(provider.requests) == 1
    assert usage.input_token_count == 140


def test_a_failed_or_refused_clarification_is_the_passs_typed_failure() -> None:
    with pytest.raises(AdjudicationPassError):
        _ask(_Provider(fails=RuntimeError("down")), [])
    refusal = ProviderRefusalError.__new__(ProviderRefusalError)
    with pytest.raises(ProviderRefusalError):
        _ask(_Provider(fails=refusal), [])


# ---------------------------------------------------------------------------
# The recorded C12 successor
# ---------------------------------------------------------------------------


def test_the_selected_release_is_the_recorded_c12_and_types_the_three() -> None:
    """``real_index`` is the recorded C12 successor itself (not a fixture
    adding its facts): the per-exposure Initiative cases for these three run
    on it in ``test_sunlight_at_entry.py``."""
    index = real_index()
    assert str(index.binding.mechanical_projection_uuid) == C12_PROJECTION
    for template, entry in UNTYPED.items():
        assert encounters.sunlight_bearing(index, template)
        assert encounters._in_sunlight(index, template) == (  # noqa: SLF001
            f"{template}/{entry}",
        )


@pytest.mark.parametrize("template", sorted(UNTYPED))
def test_a_contest_check_reads_the_finding_of_the_creatures_entry(
    template: str,
) -> None:
    """C12's facts reach the three's ability checks, so a contest reads the
    finding too: Disadvantage in sunlight, none out of it, and a typed
    refusal before any die when no finding is recorded."""
    index = s1_index()  # the contest's own certified authority
    base = _creature(template)
    creature = replace(
        base, index=index, stored=replace(base.stored, binding=index.binding)
    )
    ref = SubjectRef(kind="creature", subject_id=creature.subject_id)

    def check(lit: bool | None) -> Any:
        return contests._creature(  # noqa: SLF001
            replace(creature, in_sunlight=lit),
            AbilityScore.STRENGTH,
            None,
            certify(Operation.CONTEST, index),
            ContestParticipant(subject=ref, ability="strength"),
        )

    source = f"{template}/{UNTYPED[template]}"
    assert check(True).disadvantage_sources == (source,)
    assert check(False).disadvantage_sources == ()
    assert check(True).modifier == check(False).modifier
    with pytest.raises(AdjudicationRefusal) as refused:
        check(None)
    assert refused.value.kind is RefusalKind.MISSING_STATE


@pytest.mark.parametrize("ability", list(AbilityScore))
def test_a_shadows_save_reads_the_finding_of_its_entry(ability: AbilityScore) -> None:
    """C12 types the Shadow's Sunlight Weakness on D20 Tests, so it reaches
    its saving throws. In a tracked fight its finding settles it."""
    shadow = _creature(SHADOW)
    lit = saves.prepare(replace(shadow, in_sunlight=True), ability, 12, "x/y")
    assert lit.disadvantage_sources == (f"{SHADOW}/Sunlight Weakness",)
    assert lit.expression == "2d20kl1"
    shaded = saves.prepare(replace(shadow, in_sunlight=False), ability, 12, "x/y")
    assert shaded.disadvantage_sources == () and shaded.expression == "1d20"
    assert shaded.modifier == lit.modifier
    # No finding (it is in no tracked fight): refused before any die, typed,
    # never rolled without the penalty.
    with pytest.raises(AdjudicationRefusal) as refused:
        saves.prepare(shadow, ability, 12, "x/y")
    assert refused.value.kind is RefusalKind.MISSING_STATE
    assert "no sunlight finding is recorded" in str(refused.value)


def test_the_vampire_spawns_saves_do_not_turn_on_sunlight() -> None:
    """Its C12 fact names ability checks and attack rolls only."""
    spawn = _creature(SPAWN)
    prepared = saves.prepare(spawn, AbilityScore.DEXTERITY, 12, "x/y")
    assert prepared.disadvantage_sources == ()
    assert prepared == saves.prepare(
        replace(spawn, in_sunlight=True), AbilityScore.DEXTERITY, 12, "x/y"
    )


def test_a_shadows_lit_and_shaded_entries_do_not_share_a_roll() -> None:
    wizard = _attacker()
    lit, shaded = _creature(SHADOW), _creature(SHADOW)
    proposal = _lit(
        _start([lit, shaded]), _call([lit], "sunlight"), _call([shaded], "none")
    )
    dice = _dice(9, 9, 9)
    record = _run(proposal, wizard, dice, None, lit, shaded)
    assert dice.calls == ["2d20kl1", "1d20"]
    assert len(_provenance(record)["rolls"]) == 2


@pytest.mark.parametrize(
    ("finding", "die"), [(True, "2d20kl1"), (False, "1d20"), (None, None)]
)
def test_the_turn_gives_a_creature_its_tracked_fights_finding(
    finding: bool | None, die: str | None
) -> None:
    """Through ``adjudicate``: the Shadow a contest loads carries the finding
    the tracked encounter recorded for it (``prepare_turn``), so its check has
    Disadvantage in sunlight, none in shade, and is refused before any die
    when the fight recorded nothing for it."""
    from tests.pipeline.rpg import test_contests as tc

    wizard, shadow = tc._wizard(), tc._creature(SHADOW)  # noqa: SLF001
    me = SubjectReference(kind="character", subject_id=wizard.subject_id)
    it = SubjectReference(kind="creature", subject_id=shadow.subject_id)
    found = (
        ()
        if finding is None
        else (
            SunlightFinding(
                subject=it, in_sunlight=finding, decided="gamemaster", basis="noon"
            ),
        )
    )
    document, _ = coordination.start_encounter(
        TurnCoordination(),
        (InitiativeEntry(subject=me, total=15), InitiativeEntry(subject=it, total=9)),
        encounter_id=uuid4(),
        sunlight=found,
    )
    rolled: list[str] = []

    class Dice:
        def roll(self, expression: str) -> DiceResult:
            rolled.append(expression)
            faces = (10,) * int(expression.partition("d")[0])
            return DiceResult(expression=expression, raw_rolls=faces, chosen=10)

    service = RpgAdjudicationPassService(
        adapter=tc.D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: shadow,
        coordination_loader=lambda _story: StoredCoordination(
            tc._STORY_ID, 1, document  # noqa: SLF001
        ),
    )

    def turn() -> Any:
        return service.adjudicate(
            tc._make_assembled(),  # noqa: SLF001
            tc._make_session(DiceHandling.AI_ROLLS),  # noqa: SLF001
            wizard,
            Dice(),
            provider=tc._FakeProvider(  # noqa: SLF001
                [
                    tc._contest(wizard, shadow).model_dump(  # noqa: SLF001
                        mode="json", exclude_none=True
                    )
                ]
            ),
            story_id=tc._STORY_ID,  # noqa: SLF001
            originating_turn_id=tc._TURN_ID,  # noqa: SLF001
            sequences=True,
        )

    if die is None:
        with pytest.raises(AdjudicationRefusal) as refused:
            turn()
        assert refused.value.kind is RefusalKind.MISSING_STATE and rolled == []
        return
    turn()
    assert rolled == ["1d20", die]
