"""#231 M1 (CRD Issue 15d): a magic item's own creature takes its turn
immediately after its creator, only when stated unridden
(:mod:`afterworlds.pipeline.rpg.created_turns`).

The Figurine of Wondrous Power's creature "takes its turn immediately after
you on your Initiative count" (``magic-items.md``:2094; C27's
``CreatedCreatureTurnFact(after_creator)`` on the figurine's own entry). Its
Giant Fly, the one stat block the item nests, "can be ridden as a mount"
(:2100), and nothing typed says how a ridden one takes its turn: the
GameMaster's ``riding`` fact must say nobody rides it, as it enters and as
each of its turns begins; ridden, or not stated, it is refused before any
die.
"""

from __future__ import annotations

import dataclasses
import json
from typing import Any

import pytest

from afterworlds.pipeline.rpg import created_turns, scene
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import RefusalKind
from afterworlds.pipeline.rpg.service import load_adjudication_prompt
from afterworlds.services.dnd5e_state.validation import validate_creature
from tests.pipeline.rpg.test_created_creature_turns import (
    _begin,
    _begin_refused,
    _id,
    _incapacitated,
    _join_refused,
    _placed,
    _ride,
    _summoned,
    _turn,
)
from tests.pipeline.rpg.test_encounters import (
    _dice,
    _fight,
    _join,
    _order,
    _refused,
    _resolve,
    _start,
    _subjects,
)
from tests.pipeline.rpg.test_weapon_attacks import _attacker, _creature

GOBLIN = "monsters.goblins.goblin_warrior"  # printed Initiative +2
FIGURINE = "magic_items.figurine_of_wondrous_power"
FLY = f"{FIGURINE}.giant_fly"  # printed Initiative +1
COMPONENT = "figurine_of_wondrous_power"


def _fly(creator: Any, component: str = COMPONENT, source: str = FIGURINE) -> Any:
    return _summoned(FLY, source, creator.subject_id, component)


# ---------------------------------------------------------------------------
# Unridden: placed with no die
# ---------------------------------------------------------------------------


def test_an_unridden_fly_takes_its_turn_immediately_after_its_creator() -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    fly = _fly(wizard)
    dice = _dice(10, 10)  # the wizard's 12, the goblin's 12
    record = _resolve(
        wizard,
        _ride(
            _start([wizard, goblin, fly], tie_order=[fly, goblin, wizard]),
            (fly, False),
        ),
        dice,
        goblin,
        fly,
    )
    assert dice.calls == ["1d20", "1d20"]  # none for the fly
    assert _order(record) == [(_id(goblin), 12), (_id(wizard), 12), (_id(fly), 12)]
    [entry] = _placed(record)
    assert entry == {
        "member": {"kind": "creature", "subject_id": _id(fly)},
        "creator": {"kind": "character", "subject_id": _id(wizard)},
        "source": FIGURINE,
        "turn": "after_creator",
        "immediately_after_creator": True,
        "unseen": False,
        "ridden": False,
        "total": 12,
        "templates": entry["templates"],
        "authority": entry["authority"],
    }
    assert list(entry["templates"]) == [f"creature:{_id(fly)}"]
    assert list(entry["authority"]) == [f"{FIGURINE}/{COMPONENT}"]


def test_an_unridden_fly_joins_behind_its_creators_standing_count() -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    fly = _fly(wizard)
    dice = _dice()
    record = D20RulesSystemAdapter().resolve_roll(
        _ride(_join([fly], [fly, wizard, goblin]), (fly, False)),
        wizard, None, dice, False, _subjects(fly, goblin),
        _fight((wizard, 20), (goblin, 10)),
    )  # fmt: skip
    assert dice.calls == []
    event = record.encounter_event
    assert event is not None
    # The tie order puts it first: it still follows its creator.
    assert [(str(p.subject.subject_id), p.total) for p in event.order] == [
        (_id(wizard), 20),
        (_id(fly), 20),
        (_id(goblin), 10),
    ]


def test_an_incapacitated_creators_fly_still_needs_its_riding_stated() -> None:
    """The item states no Incapacitated branch: the same placement, and the
    same riding fact."""
    wizard, goblin = _incapacitated(), _creature(GOBLIN)
    fly = _fly(wizard)
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        wizard,
        _start([wizard, goblin, fly]),
        goblin,
        fly,
    )
    assert "is not stated" in detail
    record = _resolve(
        wizard, _ride(_start([wizard, fly]), (fly, False)), _dice(10), fly
    )
    assert _placed(record)[0]["immediately_after_creator"] is True


# ---------------------------------------------------------------------------
# Ridden or unstated: refused before any die, at either door
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ridden", "kind", "text"),
    [
        (None, RefusalKind.INVALID_SELECTION, "is not stated"),
        (True, RefusalKind.UNSUPPORTED_CAPABILITY, "is not typed"),
    ],
)
def test_a_fly_ridden_or_unstated_refuses_before_any_die(
    ridden: bool | None, kind: RefusalKind, text: str
) -> None:
    wizard, goblin = _attacker(), _creature(GOBLIN)
    fly = _fly(wizard)
    calls = () if ridden is None else ((fly, ridden),)
    detail = _refused(
        kind, wizard, _ride(_start([wizard, goblin, fly]), *calls), goblin, fly
    )
    assert text in detail
    join = _ride(_join([fly], [wizard, fly, goblin]), *calls)
    refused = _join_refused(
        join, wizard, _fight((wizard, 20), (goblin, 10)), fly, goblin
    )
    assert (refused.kind, text in refused.detail) == (kind, True)


# ---------------------------------------------------------------------------
# Its creation not established: refused as before
# ---------------------------------------------------------------------------


def test_a_fly_whose_creation_is_not_established_refuses() -> None:
    wizard = _attacker()
    # Another component of the item, which states no placement.
    other = _fly(wizard, component="effect")
    detail = _refused(
        RefusalKind.INVALID_SELECTION,
        wizard,
        _ride(_start([wizard, other]), (other, False)),
        other,
    )
    assert "states no turn placement" in detail
    # A spell's origin: the fly is not that spell's stat block.
    wrong = _fly(wizard, component="effect", source="spells.giant_insect")
    detail = _refused(
        RefusalKind.UNSUPPORTED_CAPABILITY, wizard, _start([wizard, wrong]), wrong
    )
    assert "was created by spells.giant_insect" in detail
    # Dismissed, or with no creator recorded.
    fly = _fly(wizard)
    summon = fly.stored.state.summon
    assert summon is not None
    for update, kind, text in (
        (
            {"dismissed_marker": "reverted-1"},
            RefusalKind.INVALID_SELECTION,
            "dismissal",
        ),
        ({"summoner_subject": None}, RefusalKind.MISSING_STATE, "records no creator"),
    ):
        state = fly.stored.state.model_copy(
            update={"summon": summon.model_copy(update=update)}
        )
        gone = dataclasses.replace(
            fly, stored=dataclasses.replace(fly.stored, state=state)
        )
        detail = _refused(
            kind, wizard, _ride(_start([wizard, gone]), (gone, False)), gone
        )
        assert text in detail


def test_an_overridden_figurine_is_not_executed() -> None:
    wizard = _attacker()
    fly = _fly(wizard)
    assert fly.index is not None
    touched = dataclasses.replace(
        fly, index=dataclasses.replace(fly.index, overridden=frozenset({FIGURINE}))
    )
    detail = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        wizard,
        _ride(_start([wizard, touched]), (touched, False)),
        touched,
    )
    assert f"an override changed {FIGURINE}" in detail
    # An override suppressing the placement itself (no fact left) does not
    # fall back to the fly's printed roll either.
    record = fly.index.record(FIGURINE)
    assert record is not None
    bare = dataclasses.replace(
        record,
        components=tuple(dataclasses.replace(c, facts=()) for c in record.components),
    )
    suppressed = dataclasses.replace(
        fly,
        index=dataclasses.replace(
            fly.index,
            records={**fly.index.records, FIGURINE: bare},
            overridden=frozenset({FIGURINE}),
        ),
    )
    detail = _refused(
        RefusalKind.INCOMPATIBLE_CERTIFICATION,
        wizard,
        _start([wizard, suppressed]),
        suppressed,
    )
    assert f"an override changed {FIGURINE}" in detail


def test_a_fly_with_no_origin_or_an_absent_one_rolls_its_printed_initiative() -> None:
    """Unchanged: no recorded origin (a narrated fly), or one naming a record
    the binding lacks, places nothing; it rolls its printed +1, and riding
    may not name it. The absent one is not admitted to the store: the state
    service's validation refuses its origin."""
    wizard = _attacker()
    absent = _fly(wizard, source="magic_items.no_such_item")
    assert absent.index is not None
    failures = validate_creature(absent.index, absent.stored.state)
    assert failures and all(f.path.startswith("summon") for f in failures)
    for fly in (_creature(FLY), absent):
        assert not created_turns.ridable(fly)
        dice = _dice(10, 10)
        record = _resolve(wizard, _start([wizard, fly]), dice, fly)
        assert dice.calls == ["1d20", "1d20"]
        assert "placed" not in json.loads(record.modifiers_json)
        detail = _refused(
            RefusalKind.INVALID_SELECTION,
            wizard,
            _ride(_start([wizard, fly]), (fly, False)),
            fly,
        )
        assert "no arriving steed" in detail


# ---------------------------------------------------------------------------
# Each of its turns
# ---------------------------------------------------------------------------


def test_an_unridden_flys_turn_begins_with_its_basis_kept() -> None:
    wizard = _attacker()
    fly = _fly(wizard)
    record = _begin(wizard, _turn(fly, (fly, False)), fly)
    assert record.turn_edge is not None and record.turn_edge.kind == "begin"
    assert json.loads(record.modifiers_json)["steed"] == {
        "source": FIGURINE,
        "creator": _id(wizard),
        "immediately_after_creator": True,
        "ridden": False,
    }


@pytest.mark.parametrize(
    ("ridden", "kind", "text"),
    [
        (True, RefusalKind.UNSUPPORTED_CAPABILITY, "is not typed"),
        (None, RefusalKind.INVALID_SELECTION, "is not stated"),
    ],
)
def test_a_fly_mounted_or_unstated_gets_no_turn(
    ridden: bool | None, kind: RefusalKind, text: str
) -> None:
    wizard = _attacker()
    fly = _fly(wizard)
    proposal = _turn(fly) if ridden is None else _turn(fly, (fly, ridden))
    refused = _begin_refused(wizard, proposal, fly)
    assert refused.kind is kind and text in refused.detail


def test_the_scene_marks_only_a_recorded_mount_as_needing_riding() -> None:
    """The GameMaster sees which creatures ``riding`` must name: the
    figurine's Fly and a Find Steed steed, by recorded origin, never a
    narrated Fly or a spell's other creature."""
    wizard = _attacker()
    marked = {
        "fly": _fly(wizard),
        "steed": _summoned(
            "spells.find_steed.otherworldly_steed",
            "spells.find_steed",
            wizard.subject_id,
        ),
    }
    unmarked = {
        "narrated": _creature(FLY),
        "insect": _summoned(
            "spells.giant_insect.giant_insect", "spells.giant_insect", wizard.subject_id
        ),
    }
    for name, subject in {**marked, **unmarked}.items():
        assert scene._subject(subject, False).get("needs_riding") is (
            True if name in marked else None
        ), name


def test_a_spell_creature_after_its_creator_still_needs_no_riding() -> None:
    """Negative control: the riding rail is the item's, not every
    after-creator placement's."""
    wizard = _attacker()
    insect = _summoned(
        "spells.giant_insect.giant_insect", "spells.giant_insect", wizard.subject_id
    )
    assert not created_turns.ridable(insect)
    record = _resolve(wizard, _start([wizard, insect]), _dice(10), insect)
    assert "ridden" not in _placed(record)[0]
    assert "steed" not in json.loads(
        _begin(wizard, _turn(insect), insect).modifiers_json
    )


def test_the_prompt_never_leaves_a_giant_fly_out_and_its_figurine_fly_never_rolls() -> (
    None
):
    """Prompt v54, as production loads it: the GameMaster never rolls for a
    Giant Fly, never omits one to get past its provenance, and lets the
    engine decide. The engine: a Fly stored as the figurine's creature never
    rolls its printed +1, whatever riding says (placed with no die, or
    refused before any die)."""
    prompt = " ".join(load_adjudication_prompt().split())
    # v54 stays in the version history under v56 (#231 M2 integration).
    assert "v54 (CRD Issue 15d, #231 M1 item creatures" in prompt
    for text in (
        f"You never roll for a Giant Fly (`{FLY}`) yourself",
        "never leave it out of the combatants to get past that",
        "never add `riding` for it",
        "let the engine decide; whatever it refuses, it refuses safely",
        "once its stored origin records the figurine",
    ):
        assert text in prompt, text
    for stale in (
        "rolls its own Initiative like any creature",
        "do not name it as",
        "never rolls its own Initiative: one the scene",
    ):
        assert stale not in prompt, stale
    wizard = _attacker()
    fly = _fly(wizard)
    assert scene._subject(fly, False)["needs_riding"] is True
    dice = _dice(10)
    record = _resolve(wizard, _ride(_start([wizard, fly]), (fly, False)), dice, fly)
    assert dice.calls == ["1d20"]  # the Wizard's alone
    assert _placed(record)[0]["member"]["subject_id"] == _id(fly)
    for calls in ((), ((fly, True),)):
        _refused(
            (
                RefusalKind.INVALID_SELECTION
                if not calls
                else RefusalKind.UNSUPPORTED_CAPABILITY
            ),
            wizard,
            _ride(_start([wizard, fly]), *calls),
            fly,
        )
