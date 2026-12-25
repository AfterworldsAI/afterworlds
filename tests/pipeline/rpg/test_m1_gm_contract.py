"""#231 M1 (CRD Issue 15d): the GameMaster's contract for ``auras_in_range``
holders, prompt v50, and v51's per-roller ``reaction_coverage``.

One list per operation answers every holder question, so each scene marker
carries its own test and "only allies" binds ``save_aura`` holders alone. A
Sphinx of Wonder is marked ``check_save_reaction`` (Burst of Ingenuity,
``monsters-A-Z.md``:15976) and named by range alone, friend or foe, seen or
not. These tests pin the scene marker, the prompt and tool text the engine's
asks rely on, and the engine's answer in the shapes the contract describes:
several targets beside a Paladin's ``aura_coverage``, a sphinx that is both a
saver and beside another, and an unseen sphinx.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest

from afterworlds.models.dnd5e_state import CreaturePresence, TurnCoordination
from afterworlds.models.enums import DiceHandling
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import burst, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.caller import PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.service import (
    RpgAdjudicationPassService,
    load_adjudication_prompt,
)
from tests.pipeline.rpg.test_adjudication_service import (
    _STORY_ID,
    _TURN_ID,
    _FakeProvider,
    _make_assembled,
    _make_session,
)
from tests.pipeline.rpg.test_auras import PALADIN, WIZARD, _area, _coverage, _pc
from tests.pipeline.rpg.test_burst_of_ingenuity import (
    CLIMB,
    _familiar,
    _held,
    _sphinx,
)
from tests.pipeline.rpg.test_creature_attacks import _ref
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
from tests.pipeline.rpg.test_encounters import _fight, _join, _start
from tests.pipeline.rpg.test_prose_holds import _dead, _mob, _stating
from tests.pipeline.rpg.test_shared_damage import _fighter, _play, _swing

MARKERS = ("save_aura", "damage_cover", "check_save_reaction")


def _flat(text: str) -> str:
    return " ".join(text.split())


def _descriptions(node: Any, key: str) -> Iterator[str]:
    """Every description of a *key* property anywhere in the tool schema."""
    if isinstance(node, dict):
        for name, value in node.items():
            if name == key and isinstance(value, dict) and "description" in value:
                yield value["description"]
            yield from _descriptions(value, key)
    elif isinstance(node, list):
        for value in node:
            yield from _descriptions(value, key)


# ---------------------------------------------------------------------------
# The scene marks the holder, and only it
# ---------------------------------------------------------------------------


def test_the_scene_marks_a_sphinx_of_wonder_and_no_other_holder() -> None:
    marked = scene._subject(_sphinx(), False)  # noqa: SLF001
    assert marked["check_save_reaction"] == burst.ENTRY == "Burst of Ingenuity"
    familiar = _familiar(_fighter(), CreaturePresence.PRESENT)
    assert scene._subject(familiar, False)["check_save_reaction"] == burst.ENTRY
    # A spent sphinx is still marked: whether it can answer is the engine's.
    assert "check_save_reaction" in scene._subject(_sphinx(spent=2), False)
    guardian = scene._subject(_mob("monsters.shield_guardian.shield_guardian"), False)
    assert guardian["damage_cover"] == "Bound"
    assert "check_save_reaction" not in guardian
    assert "check_save_reaction" not in scene._subject(_mob("animals.wolf"), False)
    paladin = scene._subject(_pc(PALADIN, 6), False)
    assert paladin["save_aura"] is True and "check_save_reaction" not in paladin


def test_without_the_template_the_scene_marks_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: with the table emptied the GameMaster is never
    told the sphinx can answer, which is the omission the marker guards."""
    sphinx = _sphinx()
    assert "check_save_reaction" in scene._subject(sphinx, False)
    monkeypatch.setattr(burst, "TEMPLATES", frozenset())
    assert "check_save_reaction" not in scene._subject(sphinx, False)


# ---------------------------------------------------------------------------
# The prompt and the tool name each marker's own test
# ---------------------------------------------------------------------------


def test_every_marker_has_its_test_in_the_prompt_and_the_tool() -> None:
    prompt = _flat(load_adjudication_prompt())
    tool = json.dumps(PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC)
    for marker in MARKERS:
        assert f"`{marker}`" in prompt, marker
        assert marker in tool, marker
    assert "v50 (CRD Issue 15d, #231 M1 holders by marker" in prompt
    # "Only allies" binds save_aura holders; it is no longer the rule for all.
    assert "Name a holder only when the subject is its ally" not in prompt
    assert "name only holders allied" not in tool
    # No re-ask exists for this list: nothing may promise one.
    for promise in (
        "The engine asks for this list when it needs it",
        "names no one) when the engine asks",
    ):
        assert promise not in prompt, promise
    assert "An empty list is never wrong when no one meets a test" in prompt
    for text in ("within 30 feet", "friend or foe", "never a way to decline"):
        assert text in prompt, text
    assert "Only `save_aura` holders go in `aura_coverage`" in prompt


def test_reaction_coverage_is_the_save_effects_per_roller_range() -> None:
    """v51: on a save effect with two or more targets a ``check_save_reaction``
    holder near another target goes in ``reaction_coverage`` with exactly
    those targets, never its own save and never also ``auras_in_range``. It
    is range alone, distinct from ``aura_coverage``'s allies, and the tool
    lets the field be omitted (historic proposals stay valid)."""
    prompt = _flat(load_adjudication_prompt())
    for text in (
        "a `check_save_reaction` holder within 30 feet of another target is "
        "named in `reaction_coverage`",
        "`{holder, rollers}` with exactly the other targets within 30 feet of it",
        "Never list its own save",
        "A holder is in `reaction_coverage` or `auras_in_range`, never both",
        "never `aura_coverage`'s allies",
    ):
        assert text in prompt, text
    [area] = [
        d
        for d in _descriptions(
            PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC, "creature_save_effect"
        )
        if "aura_coverage" in d
    ]
    flat = _flat(area)
    assert "reaction_coverage: with two or more targets" in flat, flat
    assert "its own save is never listed" in flat and "never uses or declines" in flat
    from afterworlds.pipeline.rpg import caller

    item = caller._REACTION_COVERAGE["oneOf"][0]["items"]  # noqa: SLF001
    assert item["required"] == ["holder", "rollers"]
    assert item["properties"]["rollers"]["minItems"] == 1
    assert caller._REACTION_COVERAGE["oneOf"][1] == {"type": "null"}  # noqa: SLF001
    spec = json.dumps(PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC)
    assert '"reaction_coverage": {"oneOf"' in spec
    aura = _flat(caller._SELECTION_AURAS["description"])  # noqa: SLF001
    assert "name it in reaction_coverage instead" in aura, aura


def test_every_auras_in_range_field_states_the_sphinx_test() -> None:
    """Each tool field the GameMaster fills names the marker, its range, and
    that naming neither uses nor declines; none says 'Null when not asked',
    which would let a needed list go unstated (the Turn then fails)."""
    found = list(
        _descriptions(PRODUCE_ADJUDICATION_PROPOSALS_TOOL_SPEC, "auras_in_range")
    )
    assert len(found) >= 2, found  # the top-level list and the selections'
    for text in found:
        flat = _flat(text)
        assert "check_save_reaction" in flat and "30 feet" in flat, flat
        assert "never uses or declines" in flat, flat
        assert "Null when not asked" not in flat, flat


# ---------------------------------------------------------------------------
# The engine answers the shapes the contract describes
# ---------------------------------------------------------------------------


def _breath_beside(sphinx: Any, **selection: Any) -> Any:
    """A wyrmling's Acid Breath on the wizard (the sheet) and a wolf through
    the service, a Paladin 6 a story aura holder and *sphinx* stored in the
    story, named by no subject of the Turn."""
    from tests.pipeline.rpg.test_creature_effects import _dice, _wyrmling
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    paladin, wizard = _pc(PALADIN, 6, charisma=16), _pc(WIZARD, 3)
    dragon, wolf = _wyrmling(), _mob("animals.wolf", hp=40)
    by_id = {str(s.subject_id): s for s in (dragon, wolf, wizard, paladin)}
    selection = {
        k: [_ref(s).model_dump(mode="json") for s in v] if k == "auras_in_range" else v
        for k, v in selection.items()
    }
    coverage = selection.pop("coverage_for", None)
    if coverage is not None:
        selection["aura_coverage"] = [
            _coverage(paladin if h == "paladin" else sphinx, wizard) for h in coverage
        ]
    breath = _area(dragon, wizard, wolf, **selection)
    dice = _dice([8] * 4)
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=actor_turn(dragon),
        aura_loader=lambda _story: [paladin, wizard],
        template_loader=lambda _story, _keys: [sphinx],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        wizard,
        dice,
        provider=_FakeProvider([breath.model_dump(mode="json", exclude_none=True)]),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
    )
    [record] = result.proposals
    saves = json.loads(record.modifiers_json)["targets"]
    return dice, {t["subject"]["subject_id"]: t["save"] for t in saves}, wizard


def test_two_targets_a_paladins_coverage_and_a_sphinx_in_one_operation() -> None:
    """One breath, two targets: the Paladin in ``aura_coverage`` for the
    wizard alone, the sphinx in ``auras_in_range`` (within 30 feet of a
    target). Able, the sphinx's naming is refused before any die: one naming
    for two savers does not say which is in range, so the contract (v51)
    puts it in ``reaction_coverage``; spent, it bears on nothing and the
    breath runs with the aura on the wizard's save only. Out of range (an
    empty list), it runs. In ``aura_coverage`` the sphinx is refused, as the
    contract says only save_aura holders go there."""
    able, spent = _sphinx(spent=0), _sphinx(spent=2)
    named = {"auras_in_range": [able], "coverage_for": ["paladin"]}
    ambiguous = _held(
        lambda: _breath_beside(able, **named), RefusalKind.INVALID_SELECTION
    )
    assert "reaction_coverage" in ambiguous.detail

    dice, saves, wizard = _breath_beside(
        spent, auras_in_range=[spent], coverage_for=["paladin"]
    )
    assert dice.roll.called
    covered = json.dumps(saves.pop(str(wizard.subject_id)))
    assert "aura_of_protection" in covered, covered
    assert "aura_of_protection" not in json.dumps(saves)

    dice, saves, wizard = _breath_beside(
        able, auras_in_range=[], coverage_for=["paladin"]
    )
    assert dice.roll.called
    assert "aura_of_protection" in json.dumps(saves[str(wizard.subject_id)])

    with pytest.raises(AdjudicationRefusal) as caught:
        _breath_beside(able, auras_in_range=[], coverage_for=["paladin", "sphinx"])
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "aura_coverage" in caught.value.detail


@pytest.mark.parametrize("stated", ["named", "empty"])
def test_a_sphinx_saving_beside_another_saver_by_what_is_named(
    stated: str,
) -> None:
    """One subject, two roles: the sphinx is a target of the breath and
    within 30 feet of the other. Stated empty, its own save is held with no
    decision route (sequences off) and, as production runs it, is the
    GameMaster's to decide. Named in the one list, which cannot say the wolf
    is in range, it is refused before any die either way, pointing to
    ``reaction_coverage`` (v51)."""
    from tests.pipeline.rpg.test_burst_of_ingenuity import _choose

    fighter, sphinx, dragon = _fighter(), _sphinx(spent=0), _wyrmling()
    wolf = _mob("animals.wolf", hp=40)
    names = (sphinx,) if stated == "named" else ()
    breath = _stating(_breath(dragon, wolf, sphinx), *names)
    if stated == "named":
        for run in (
            lambda: _play(fighter, [breath], dragon, wolf, sphinx),
            lambda: _choose([breath], dragon, wolf, sphinx),
        ):
            refusal = _held(run, RefusalKind.INVALID_SELECTION, sphinx)
            assert "reaction_coverage" in refusal.detail
    else:
        _held(
            lambda: _play(fighter, [breath], dragon, wolf, sphinx),
            RefusalKind.UNSUPPORTED_CAPABILITY,
            sphinx,
        )
        out = _choose([breath], dragon, wolf, sphinx, answers=("take",))
        [[taken]] = [r for r in out["reactions"] if r]
        assert taken["holder"]["id"] == str(sphinx.subject_id)


@pytest.mark.parametrize("condition", ["invisible", "blinded"])
def test_an_unseen_or_unseeing_sphinx_can_still_answer(condition: str) -> None:
    """Burst's trigger names no sight: an Invisible or Blinded sphinx can
    still answer. Its range is asked unstated; named, it is decided after
    the die as production runs it, and held where no decision can be asked
    (sequences off); every refusal names no holder."""
    from tests.pipeline.rpg.test_burst_of_ingenuity import _choose

    able = _sphinx(spent=0, conditions=[condition])
    out = _choose([_stating(CLIMB, able)], stored=(able,), answers=("take",))
    assert len(out["asked"]) == 1 and out["changed"]
    fighter, sphinx = _fighter(), _sphinx(conditions=[condition])
    _held(
        lambda: _play(fighter, [CLIMB], stored=(sphinx,)),
        RefusalKind.MISSING_STATE,
        sphinx,
    )
    _held(
        lambda: _play(fighter, [_stating(CLIMB, sphinx)], stored=(sphinx,)),
        RefusalKind.UNSUPPORTED_CAPABILITY,
        sphinx,
    )
    assert _play(fighter, [_stating(CLIMB)], stored=(sphinx,)).roll.called


def _operation(kind: str, *names: Any, stored: tuple[Any, ...] = ()) -> Any:
    """*kind* through the service with ``auras_in_range`` naming *names* (an
    empty list when none) and *stored* creatures in the story."""
    fighter, wolf = _fighter(), _mob("animals.wolf", hp=40)
    if kind == "check":
        return _play(fighter, [_stating(CLIMB, *names)], stored=stored)
    if kind == "start":
        start: RollProposal = _stating(_start([fighter, wolf]), *names)
        return _play(fighter, [start], wolf, stored=stored, document=TurnCoordination())
    if kind == "join":
        other = _mob("animals.wolf")
        joining = _stating(_join([other], [fighter, wolf, other]), *names)
        under_way = _fight((fighter, 20), (wolf, 10))
        return _play(fighter, [joining], wolf, other, stored=stored, document=under_way)
    if kind == "save":
        dragon = _wyrmling()
        breath = _stating(_breath(dragon, wolf), *names)
        return _play(fighter, [breath], dragon, wolf, stored=stored)
    assert kind == "attack"
    return _play(fighter, [_stating(_swing(wolf), *names)], wolf, stored=stored)


@pytest.mark.parametrize("kind", ["check", "start", "join", "save"])
@pytest.mark.parametrize(
    "unable",
    [lambda: _sphinx(spent=2), lambda: _dead(_sphinx())],
    ids=["spent", "dead"],
)
def test_a_named_sphinx_that_cannot_answer_lets_each_roll_run(
    kind: str, unable: Any
) -> None:
    """The scene marks every sphinx and the contract names it by range alone,
    so a spent or dead one is named too: the engine, not the GameMaster,
    rules it out, and the roll runs."""
    sphinx = unable()
    assert _operation(kind, sphinx, stored=(sphinx,)).roll.called


@pytest.mark.parametrize("kind", ["check", "start", "join", "save", "attack"])
def test_an_unneeded_empty_list_is_never_refused(kind: str) -> None:
    """The contract: an empty list is never wrong when no one meets a test.
    With no holder in the story, each operation stated empty rolls."""
    assert _operation(kind).roll.called
