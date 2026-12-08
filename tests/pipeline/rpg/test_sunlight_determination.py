"""CRD Issue 15d, Owner ruling of 2026-12-06 and its follow-up: a sunlight
determination the GameMaster's proposal left out is obtained, never left to
stop play, and the recorded C12 facts are applied from the determination made
for the roll.

* ``encounters.undetermined`` / ``determined``: who still needs a call, the
  calls completed from one clarification, and whoever it still leaves out
  (the caller's failure: only the GameMaster's own ``ambiguous`` is a coin).
* ``RpgAdjudicationPassService._ask_sunlight``: the one clarification call,
  its usage added to the pass, an absent or malformed answer its failure.
* On the recorded C12 successor (the selected release ``real_index`` reads):
  the Shadow, Vampire Spawn and Vampire roll Initiative like the typed five,
  and their saves and contest checks follow the determination the operation
  carries, never an entry finding read back
  (``test_sunlight_at_roll.py``).

The end-to-end cases are
``tests/ingestion/mechanical/test_sunlight_at_entry_on_published_release.py``
and ``tests/ingestion/mechanical/test_sunlight_at_roll_sequences.py``.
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
    RollProposal,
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
#: The selected release's projection: the recorded C14 successor, which
#: carries C12's three sunlight facts unchanged (``review-15d-m1/recording-c14/``).
SELECTED_PROJECTION = "0c04114b-1e10-5eca-807c-176a5e0c124a"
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


def _key(ref: SubjectRef) -> tuple[str, str]:
    return (ref.kind, str(ref.subject_id))


def test_only_a_bearing_combatant_left_without_a_usable_call_is_missing() -> None:
    lit, bare, stale, prior = (_subject() for _ in range(4))
    calls = (
        _made((lit,), "none"),
        # Names a finding the encounter does not record: unusable.
        _made((stale,), "established", same_as=prior),
    )
    # ``plain`` (sunlight does not bear on it) is never among those needing.
    kept, missing = encounters.undetermined(calls, (lit, bare, stale))
    assert missing == (bare, stale)
    assert kept == (calls[0],)
    # With the finding recorded, the established call stands.
    kept, missing = encounters.undetermined(calls, (lit, bare, stale), {_key(prior)})
    assert missing == (bare,) and kept == calls


def test_nothing_missing_leaves_the_calls_exactly_as_proposed() -> None:
    lit, prior = _subject(), _subject()
    calls = (_made((lit,), "established", same_as=prior),)
    # Sunlight does not bear on it: the unusable call is the ordinary
    # checks' to refuse, not this recovery's to drop.
    assert encounters.undetermined(calls, ()) == (calls, ())


def test_a_decisive_answer_is_taken_and_the_rest_is_left_not_coined() -> None:
    a, b, c, prior, stranger = (_subject() for _ in range(5))
    done, left = encounters.determined(
        (),
        (a, b, c),
        [
            _made((a,), "sunlight"),
            # Not asked about: ignored.
            _made((stranger,), "none"),
            # Reuses a finding nobody recorded: ignored.
            _made((b,), "established", same_as=prior),
        ],
    )
    assert [(call.subjects, call.exposure, call.basis) for call in done] == [
        ((a,), "sunlight", BASIS)
    ]
    # No ambiguity is inferred for them: the caller fails the pass.
    assert left == (b, c)


def test_an_answer_may_reuse_a_recorded_finding_and_is_taken_once() -> None:
    a, b, prior = (_subject() for _ in range(3))
    done, left = encounters.determined(
        (),
        (a, b),
        [
            _made((a, b), "established", same_as=prior),
            # A second answer for one already settled: ignored.
            _made((a,), "sunlight"),
            # Names a combatant twice: ignored.
            _made((b, b), "none"),
        ],
        {_key(prior)},
    )
    (call,) = done
    assert left == ()
    assert (call.subjects, call.exposure, call.same_as) == (
        (a, b),
        "established",
        prior,
    )


def test_an_answered_ambiguity_is_one_hidden_coin_with_the_gamemasters_basis() -> None:
    """The GameMaster's own ``ambiguous`` answer through the ordinary entry:
    the completed selection flips its coin before the Initiative die and logs
    the finding as the coin's, with the basis the GameMaster gave."""
    wizard, kobold = _attacker(), _creature("monsters.kobold.kobold_warrior")
    proposal, document = _enter("start_encounter", kobold, wizard)
    assert proposal.encounter is not None
    who = proposal.encounter.combatants[0]
    calls, left = encounters.determined((), (who,), [_made((who,), "ambiguous")])
    assert left == ()
    done = proposal.model_copy(
        update={"encounter": proposal.encounter.model_copy(update={"sunlight": calls})}
    )
    dice = _dice(1, 9)
    record = _run(done, wizard, dice, document, kobold)
    assert dice.calls == ["1d2", "2d20kl1"]
    assert _provenance(record)["sunlight"] == [
        {
            "subject": _ref(kobold),
            "in_sunlight": True,
            "decided": "coin",
            "basis": BASIS,
        }
    ]


def test_what_an_established_call_may_name_follows_the_turns_operations() -> None:
    """``recorded_before``: the findings certain to be recorded as each
    operation resolves. An entry adds its sunlight-bearing combatants, a
    later roll in a tracked fight those it calls; a start or an end drops
    what came before; an operation that may lapse settles nothing."""
    wizard = _attacker()
    old, new, plain = _creature(SHADOW), _creature(SHADOW), _creature()
    refs = {
        id(c): SubjectRef(kind="creature", subject_id=c.subject_id)
        for c in (old, new, plain)
    }
    bearing = lambda ref: ref != refs[id(plain)]  # noqa: E731
    start = _lit(
        _start([new, plain, wizard]),
        _call([new], "sunlight"),
        _call([plain], "none"),
    )
    roll = RollProposal.model_validate(
        {
            "check_label": "x",
            "subsystem_tag": "x",
            "visibility": "shown",
            "sunlight": [_call([old], "none")],
        }
    )
    lapsing = roll.model_copy(update={"reaction_to": "trigger"})
    end = roll.model_copy(update={"operation": "end_encounter", "sunlight": ()})
    standing = [_reference(refs[id(old)])]
    k = {name: _key(refs[id(c)]) for name, c in (("old", old), ("new", new))}
    assert encounters.recorded_before([roll, roll], None, bearing) == [set(), set()]
    assert encounters.recorded_before(
        [lapsing, start, roll, end, roll], standing, bearing
    ) == [{k["old"]}, {k["old"]}, {k["new"]}, {k["new"], k["old"]}, set()]
    # A call an operation still owes (it is being asked for) counts as made
    # where that operation is certain to roll, and nowhere else.
    bare = roll.model_copy(update={"sunlight": ()})
    owed = (refs[id(new)],)
    for turn, pending, named in (
        ([bare, bare], {0: owed}, {k["new"]}),
        ([_start([new, wizard]), bare], {0: owed}, {k["new"]}),
        ([bare.model_copy(update={"reaction_to": "trigger"}), bare], {0: owed}, set()),
        ([bare, end, bare], {0: owed}, set()),
        ([bare, _start([plain, wizard]), bare], {0: owed}, set()),
    ):
        assert encounters.recorded_before(turn, [], bearing, pending)[-1] == named
    assert encounters.recorded_before([bare, bare], None, bearing, {0: owed}) == [
        set(),
        set(),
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
    asked = [{"request": 3, "subject": kobold.model_dump(mode="json"), "name": "Snik"}]
    provider = _Provider(
        ProviderToolCallPart(
            tool_name="determine_sunlight",
            tool_input={
                "sunlight": [
                    _call([], "none")
                    | {"subjects": [kobold.model_dump(mode="json")], "request": 3}
                ]
            },
        )
    )
    calls, usage = _ask(provider, asked)
    # Each call comes back with the request it answers, which is no part of
    # the call itself.
    assert [(at, c.subjects, c.exposure) for at, c in calls] == [(3, (kobold,), "none")]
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
        [
            ProviderToolCallPart(
                tool_name="determine_sunlight",
                tool_input={
                    "sunlight": [
                        {"subjects": [], "exposure": "sunlight", "basis": "ill-formed"}
                    ]
                },
            )
        ],
    ],
)
def test_a_malformed_answer_is_the_passs_failure_and_is_asked_only_once(
    parts: list[Any],
) -> None:
    """Bad tool output is a technical failure, never an ambiguous scene."""
    provider = _Provider(*parts)
    with pytest.raises(AdjudicationPassError):
        _ask(provider, [])
    assert len(provider.requests) == 1


def test_an_ill_formed_call_does_not_echo_the_answer_in_the_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The failure's message reaches the player; the answer is the GameMaster's."""
    marker = "gm-only-fixture-marker-7f3a"
    # extra_forbidden echoes the stray value, as Pydantic would to a log.
    call = {"request": 0, "subjects": [], "exposure": "sunlight", "x": marker}
    provider = _Provider(
        ProviderToolCallPart(
            tool_name="determine_sunlight", tool_input={"sunlight": [call]}
        )
    )
    with caplog.at_level("DEBUG"), pytest.raises(AdjudicationPassError) as failed:
        _ask(provider, [])
    assert str(failed.value) == "Sunlight clarification failed schema validation"
    # The routine log is content-free too (CRD22 #206 behavior 6).
    assert caplog.records and marker not in caplog.text
    assert "basis" not in caplog.text


def test_a_failed_or_refused_clarification_is_the_passs_typed_failure() -> None:
    with pytest.raises(AdjudicationPassError):
        _ask(_Provider(fails=RuntimeError("down")), [])
    refusal = ProviderRefusalError.__new__(ProviderRefusalError)
    with pytest.raises(ProviderRefusalError):
        _ask(_Provider(fails=refusal), [])


# ---------------------------------------------------------------------------
# The recorded C12 successor
# ---------------------------------------------------------------------------


def test_the_selected_release_types_the_three_as_c12_recorded_them() -> None:
    """``real_index`` is the selected recorded successor itself (not a fixture
    adding its facts), and it keeps the three facts C12 recorded: the
    per-exposure Initiative cases for these three run on it in
    ``test_sunlight_at_entry.py``."""
    index = real_index()
    assert str(index.binding.mechanical_projection_uuid) == SELECTED_PROJECTION
    for template, entry in UNTYPED.items():
        assert encounters.sunlight_bearing(index, template)
        assert encounters._in_sunlight(index, template) == (  # noqa: SLF001
            f"{template}/{entry}",
        )


@pytest.mark.parametrize("template", sorted(UNTYPED))
def test_a_contest_check_follows_the_determination_made_for_it(
    template: str,
) -> None:
    """C12's facts reach the three's ability checks: Disadvantage in
    sunlight, none out of it, and a typed refusal before any die when the
    operation carries no determination."""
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
def test_a_shadows_save_follows_the_determination_made_for_it(
    ability: AbilityScore,
) -> None:
    """C12 types the Shadow's Sunlight Weakness on D20 Tests, so it reaches
    its saving throws; the determination made for the save settles it."""
    shadow = _creature(SHADOW)
    lit = saves.prepare(replace(shadow, in_sunlight=True), ability, 12, "x/y")
    assert lit.disadvantage_sources == (f"{SHADOW}/Sunlight Weakness",)
    assert lit.expression == "2d20kl1"
    shaded = saves.prepare(replace(shadow, in_sunlight=False), ability, 12, "x/y")
    assert shaded.disadvantage_sources == () and shaded.expression == "1d20"
    assert shaded.modifier == lit.modifier
    # No determination on the operation: refused before any die, typed,
    # never rolled without the penalty or on an earlier finding.
    with pytest.raises(AdjudicationRefusal) as refused:
        saves.prepare(shadow, ability, 12, "x/y")
    assert refused.value.kind is RefusalKind.MISSING_STATE
    assert "carries no sunlight determination" in str(refused.value)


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
    ("finding", "call", "dice"),
    [
        # It entered in sunlight and has moved into shade: no Disadvantage.
        (True, "none", ["1d20", "1d20"]),
        # It entered in shade and stands in sunlight now.
        (False, "sunlight", ["1d20", "2d20kl1"]),
        # Nothing has changed: the finding is reused.
        (True, "established", ["1d20", "2d20kl1"]),
        # No tracked fight at all: determined for the check itself.
        (None, "sunlight", ["1d20", "2d20kl1"]),
        (None, "ambiguous", ["1d2", "1d20", "2d20kl1"]),
    ],
)
def test_a_contest_is_determined_where_and_when_it_is_made(
    finding: bool | None, call: str, dice: list[str]
) -> None:
    """Through ``adjudicate``: the Shadow's check follows the call the
    contest carries, never the finding the tracked encounter recorded at its
    entry; two contests in one Turn settle and then reuse one finding."""
    from tests.pipeline.rpg import test_contests as tc

    wizard, shadow = tc._wizard(), tc._creature(SHADOW)  # noqa: SLF001
    me = SubjectReference(kind="character", subject_id=wizard.subject_id)
    it = SubjectReference(kind="creature", subject_id=shadow.subject_id)
    document = TurnCoordination()
    if finding is not None:
        document, _ = coordination.start_encounter(
            document,
            (
                InitiativeEntry(subject=me, total=15),
                InitiativeEntry(subject=it, total=9),
            ),
            encounter_id=uuid4(),
            sunlight=(
                SunlightFinding(
                    subject=it, in_sunlight=finding, decided="gamemaster", basis="noon"
                ),
            ),
        )
    rolled: list[str] = []

    class Dice:
        def roll(self, expression: str) -> DiceResult:
            rolled.append(expression)
            face = 1 if expression == "1d2" else 10
            faces = (face,) * int(expression.partition("d")[0])
            return DiceResult(expression=expression, raw_rolls=faces, chosen=face)

    ref = {"kind": "creature", "subject_id": str(shadow.subject_id)}
    made = {"subjects": [ref], "exposure": call, "basis": BASIS}
    if call == "established":
        made["same_as"] = ref  # type: ignore[assignment]
    proposals = [
        tc._contest(wizard, shadow).model_dump(  # noqa: SLF001
            mode="json", exclude_none=True
        )
        | {"sunlight": [made]}
    ]
    if finding is not None and call != "established":
        # A second contest in the same Turn, nothing changed in between: it
        # names the finding the first one has just settled.
        proposals.append(
            proposals[0]
            | {"sunlight": [made | {"exposure": "established", "same_as": ref}]}
        )
        dice = dice * 2
    result = RpgAdjudicationPassService(
        adapter=tc.D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: shadow,
        coordination_loader=lambda _story: StoredCoordination(
            tc._STORY_ID, 1, document  # noqa: SLF001
        ),
    ).adjudicate(
        tc._make_assembled(),  # noqa: SLF001
        tc._make_session(DiceHandling.AI_ROLLS),  # noqa: SLF001
        wizard,
        Dice(),
        provider=tc._FakeProvider(proposals),  # noqa: SLF001
        story_id=tc._STORY_ID,  # noqa: SLF001
        originating_turn_id=tc._TURN_ID,  # noqa: SLF001
        sequences=True,
    )
    assert rolled == dice
    lit = dice[-1] == "2d20kl1"
    for record in result.proposals:
        (found,) = record.sunlight
        assert found.in_sunlight is lit


def test_a_resumed_turn_folds_a_settled_check_and_determines_nothing_again() -> None:
    """A Turn resumes on the proposals and records its sequence stored
    (``prepare_turn`` / ``resolve_turn``): the first contest's coin is in
    its record, so nothing is asked or flipped for it again, and the second
    contest's ``established`` reuses that finding."""
    from tests.pipeline.rpg import test_contests as tc

    wizard, shadow = tc._wizard(), tc._creature(SHADOW)  # noqa: SLF001
    me = SubjectReference(kind="character", subject_id=wizard.subject_id)
    it = SubjectReference(kind="creature", subject_id=shadow.subject_id)
    document, _ = coordination.start_encounter(
        TurnCoordination(),
        (InitiativeEntry(subject=me, total=15), InitiativeEntry(subject=it, total=9)),
        encounter_id=uuid4(),
        sunlight=(
            SunlightFinding(
                subject=it, in_sunlight=False, decided="gamemaster", basis="noon"
            ),
        ),
    )
    ref = SubjectRef(kind="creature", subject_id=shadow.subject_id)
    contest = tc._contest(wizard, shadow)  # noqa: SLF001
    proposals = [
        contest.model_copy(update={"sunlight": (_made((ref,), "ambiguous"),)}),
        contest.model_copy(
            update={"sunlight": (_made((ref,), "established", same_as=ref),)}
        ),
    ]
    service = RpgAdjudicationPassService(
        adapter=tc.D20RulesSystemAdapter(),
        subject_loader=lambda _story, _ref: shadow,
        coordination_loader=lambda _story: StoredCoordination(
            tc._STORY_ID, 1, document  # noqa: SLF001
        ),
    )

    class Dice:
        def __init__(self) -> None:
            self.rolled: list[str] = []

        def roll(self, expression: str) -> DiceResult:
            self.rolled.append(expression)
            face = 1 if expression == "1d2" else 10
            faces = (face,) * int(expression.partition("d")[0])
            return DiceResult(expression=expression, raw_rolls=faces, chosen=face)

    first, records = Dice(), []  # type: ignore[var-annotated]
    prepared = service.prepare_turn(tc._STORY_ID, wizard, proposals)  # noqa: SLF001
    service.resolve_turn(prepared, False, first, records)  # type: ignore[arg-type]
    assert first.rolled == ["1d2", "1d20", "2d20kl1", "1d20", "2d20kl1"]

    # Resumed with the first contest already resolved: only the second rolls.
    resumed, held = Dice(), records[:1]
    prepared = service.prepare_turn(tc._STORY_ID, wizard, proposals)  # noqa: SLF001
    service.resolve_turn(prepared, False, resumed, held)  # type: ignore[arg-type]
    assert resumed.rolled == ["1d20", "2d20kl1"]
    assert held[0] == records[0]
    (found,) = held[1].sunlight
    assert (found.in_sunlight, found.decided) == (True, "coin")
