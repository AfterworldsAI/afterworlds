"""#231 AC1 contributor comparison (CRD Issue 15d, milestone 1): saves,
creature damage, turn start and zero HP.

The comparison is built from the pinned source, not from the runtime's own
contributor lists. ``ac1_contributors.json`` holds:

* the source scans (files, Traits sections, phrase patterns), and a reviewed
  disposition for **every** hit: a contributor row, or a reason it is none;
* one row per contributor: its source line and quote, and probes that drive
  the real seam or route with a subject holding it (applicable) and one that
  does not need it (inapplicable), each with the reviewed outcome.

A probe is classified by what the code actually did, looking only for the
contributor's own names: refused naming it, refused for something else
(``masked_by`` says what), executed (named in the result, or the result
changed), or silent. An applicable probe that is silent is an omission; the
catalogue records each one known today as a finding with an owner, and any
other silent result fails. Nothing here imports ``SAVE_CONTRIBUTORS`` or any
other runtime list to form an expectation; the negative controls delete from
them to show the comparison catches the omission.

Limits (also in docs/architecture/issue-15d-ac1-contributor-comparison.md):
the scans are phrase patterns over three character files and the creature
Traits sections; spells and magic items enter only as the blanket rows; a
silent result on an optional reaction means "never offered", which the
probe cannot tell from "not applicable" without the row's review.
"""

from __future__ import annotations

import dataclasses
import json
import re
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    DamageType,
)
from afterworlds.models.dnd5e_state import (
    ChoiceRecord,
    ConditionInstance,
    CreatureState,
    DeathState,
    Encounter,
    FeatSelection,
    GrantSource,
    HitPoints,
    InitiativeEntry,
    OriginSelection,
    RecordChoice,
    TurnCoordination,
    VocabularyChoice,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import RollPurpose, RollVisibility
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import (
    adapter,
    attacks,
    bystanders,
    champion,
    checks,
    creature_effects,
    damage,
    defense,
    falls,
    lifecycle,
    mastery,
    rerolls,
    saves,
)
from afterworlds.pipeline.rpg.adapter import D20RulesSystemAdapter
from afterworlds.pipeline.rpg.capability import (
    AdjudicationRefusal,
    Operation,
    certify,
)
from afterworlds.pipeline.rpg.defense import facts_of
from afterworlds.pipeline.rpg.defense import template as template_of
from afterworlds.pipeline.rpg.dice import RollRequest
from afterworlds.pipeline.rpg.movement import FallRoll
from afterworlds.pipeline.rpg.steps import SequenceDice
from afterworlds.services.dnd5e_state.store import StoredCreature
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)
from tests.pipeline.rpg.test_bounded_checks import _op
from tests.pipeline.rpg.test_creature_attacks import _bite, _ref, _resolve
from tests.pipeline.rpg.test_creature_effects import _breath, _wyrmling
from tests.pipeline.rpg.test_creature_effects import _dice as _edge_dice
from tests.pipeline.rpg.test_rage import (
    _barbarian,
    _rage_effect,
    _with_state,
    selected_index,
)
from tests.pipeline.rpg.test_rerolls import Scripted
from tests.pipeline.rpg.test_save_contributor_discovery import _turn
from tests.pipeline.rpg.test_weapon_attacks import (
    MONSTER,
    _attacker,
    _dice,
    _proposal,
    _run,
    _wielded,
)
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import legal_character

CATALOGUE_PATH = Path(__file__).with_name("ac1_contributors.json")
REPO = Path(__file__).resolve().parents[3]


@lru_cache(maxsize=1)
def catalogue() -> dict[str, Any]:
    return json.loads(CATALOGUE_PATH.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def _rows() -> dict[str, dict[str, Any]]:
    return catalogue()["rows"]  # type: ignore[no-any-return]


# ---------------------------------------------------------------------------
# The source scan
# ---------------------------------------------------------------------------


def _read(name: str) -> list[str]:
    root = REPO / catalogue()["source_root"]
    return (root / name).read_text(encoding="utf-8").splitlines()


def scan(read: Callable[[str], list[str]] = _read) -> dict[str, str]:
    """Every hit of the catalogue's scans, ``file:line`` -> the line."""
    found: dict[str, str] = {}
    for spec in catalogue()["scans"]:
        patterns = [re.compile(p, re.I) for p in spec["patterns"]]
        for name in spec["files"]:
            section = None
            for n, line in enumerate(read(name), 1):
                if line.startswith("#### "):
                    section = line[5:].strip()
                    continue
                if spec["section"] and (
                    section != spec["section"] or not line.startswith("**_")
                ):
                    continue
                if any(p.search(line) for p in patterns):
                    found[f"{name}:{n}"] = line
    return found


def unreviewed(found: dict[str, str]) -> list[str]:
    """Scan hits with no disposition, and dispositions no hit supports."""
    hits = catalogue()["hits"]
    return [
        f"unreviewed source hit {k}: {found[k][:120]}" for k in found if k not in hits
    ] + [
        f"reviewed hit {k} is no longer in the source scan"
        for k in hits
        if k not in found
    ]


def test_every_source_hit_has_a_reviewed_disposition() -> None:
    assert unreviewed(scan()) == []
    rows, reasons = _rows(), catalogue()["reasons"]
    for key, value in catalogue()["hits"].items():
        if value.startswith("-"):
            assert value[1:] in reasons, key
        else:
            assert value in rows, key


def test_an_unreviewed_source_line_is_reported() -> None:
    """Negative control: a new contributor sentence in a scanned file fails
    the comparison until reviewed, whatever the runtime lists say."""

    def with_new_feature(name: str) -> list[str]:
        lines = _read(name)
        if name == "classes.md":
            lines = [*lines, "You have Advantage on Wisdom saving throws."]
        return lines

    problems = unreviewed(scan(with_new_feature))
    assert len(problems) == 1 and "unreviewed source hit classes.md:" in problems[0]


@pytest.mark.parametrize("row_id", sorted(_rows()))
def test_each_row_cites_its_source(row_id: str) -> None:
    row = _rows()[row_id]
    name, _, line = row["source"].partition(":")
    scanned = {f for spec in catalogue()["scans"] for f in spec["files"]}
    if name in scanned:
        assert catalogue()["hits"].get(row["source"]) == row_id
        text = _read(name)[int(line) - 1]
        if row.get("quote"):
            assert row["quote"] in text
    else:  # a blanket row for an unscanned file
        assert (REPO / catalogue()["source_root"] / name).is_file()
    assert row.get("cases") or row.get("not_probed") or row.get("evidence")
    if row.get("finding") or row.get("not_probed"):
        # An open case keeps a #231 owner, so it cannot drop out of view.
        assert row.get("owner", "").startswith("#231 "), row_id
    for path in row.get("evidence", ()):
        assert (REPO / path).is_file(), path
    cases = row.get("cases", [])
    for case in cases:
        assert case["expect"] in {
            "refused_naming",
            "refused_other",
            "executed",
            "silent",
        }, (row_id, case)
        omitted = case["role"] == "applicable" and case["expect"] == "silent"
        over = case["role"] == "inapplicable" and case["expect"] == "refused_naming"
        if omitted or over:
            assert row.get("finding") and row.get("owner"), row_id
        if case["expect"] == "refused_other":
            assert case.get("masked_by"), row_id


@pytest.mark.parametrize(
    "row_id", sorted(k for k, r in _rows().items() if r.get("typed_entries"))
)
def test_a_grouped_row_has_every_member_typed(row_id: str) -> None:
    """Grouped creature rows witness representatives; every member the scan
    finds must carry the typed entry the shared code reads, so an untyped
    member is visible rather than silently skipped."""
    row = _rows()[row_id]
    members = [k for k, v in catalogue()["hits"].items() if v == row_id]
    index = selected_index()
    typed = {
        key
        for key in index.records
        if key.startswith(("monsters.", "animals."))
        and any(
            getattr(f, "entry", None) in row["typed_entries"]
            for f in facts_of(index, key)
        )
    }
    assert len(typed) == len(members), (sorted(typed), members)


# ---------------------------------------------------------------------------
# Subjects
# ---------------------------------------------------------------------------


def _character(spec: dict[str, Any]) -> TurnCharacter:
    if "raging_barbarian" in spec:
        return _barbarian(level=spec["raging_barbarian"], raging=True)
    index = selected_index()
    state = legal_character(index, spec["cls"], spec["level"], subclass=spec.get("sub"))
    update: dict[str, Any] = {}
    if "species" in spec:
        update["species"] = OriginSelection(
            record_key=f"character_origins.{spec['species']}"
        )
    if "feat" in spec:
        grant = FeatSelection(
            feat_record_key=spec["feat"], source=GrantSource(record_key=spec["cls"])
        )
        update["feats"] = (*(state.feats or ()), grant)
    if "hp" in spec:
        assert state.hit_points is not None
        update["hit_points"] = state.hit_points.model_copy(
            update={"current": spec["hp"]}
        )
    if "conditions" in spec:
        update["conditions"] = tuple(
            ConditionInstance(
                instance_id=f"ac1-{c}",
                condition=ConditionKind(c),
                visibility="visible",  # type: ignore[arg-type]
            )
            for c in spec["conditions"]
        )
    if "choose" in spec:  # [vocabulary, value]: a recorded choice
        vocabulary, value = spec["choose"]
        recorded = ChoiceRecord(
            choice_id=f"ac1-{vocabulary}",
            source=GrantSource(record_key=update["species"].record_key),
            schema_id="ac1-probe",
            selected=(VocabularyChoice(vocabulary=vocabulary, value=value),),
        )
        update["choices"] = (*(state.choices or ()), recorded)
    for record in spec.get("pick", ()):  # a recorded option, e.g. an invocation
        picked = ChoiceRecord(
            choice_id=f"ac1-{record}",
            source=GrantSource(record_key=spec["cls"]),
            schema_id="ac1-probe",
            selected=(RecordChoice(record_key=record),),
        )
        update["choices"] = (*update.get("choices", state.choices or ()), picked)
    if "heroic_inspiration" in spec:
        update["heroic_inspiration"] = spec["heroic_inspiration"]
    if "hidden_reroll" in spec:
        update["heroic_inspiration_hidden_reroll"] = spec["hidden_reroll"]
    items = tuple(_wielded(k) for k in spec.get("items", ()))
    character = srd_character(state.model_copy(update=update), items=items, index=index)
    if "attuned" in spec:  # equipped items attuned to this character
        attuned = tuple(
            dataclasses.replace(_wielded(k), attuned_subject_id=character.subject_id)
            for k in spec["attuned"]
        )
        character = dataclasses.replace(character, items=(*items, *attuned))
    if spec.get("raging"):
        character = _with_state(character, active_effects=(_rage_effect(character),))
    return character


def _creature(spec: dict[str, Any]) -> TurnCreature:
    """*down*: at 0 Hit Points and Unconscious (as its fall left it);
    *treatment* ``character``: it falls Unconscious at 0 rather than dying;
    *suppressed*: Acid or Fire taken since its last turn began."""
    index = selected_index()
    hp = 0 if spec.get("down") else spec["hp"]
    down = ConditionInstance(
        instance_id="ac1-down",
        condition=ConditionKind.UNCONSCIOUS,
        visibility="visible",  # type: ignore[arg-type]
    )
    treatment = spec.get("treatment")
    state = CreatureState(
        template_record_key=spec["creature"],
        hit_points=HitPoints(
            current=hp, maximum=spec.get("max_hp", spec["hp"]), temporary=0
        ),
        conditions=(down,) if spec.get("down") else (),
        active_effects=(),
        death_state=DeathState(successes=0, failures=0, stable=False, dead=False),
        zero_hit_point_treatment=(
            ZeroHitPointTreatment(subject=treatment) if treatment else MONSTER
        ),
        regeneration_suppressed=spec.get("suppressed"),
    )
    stored = StoredCreature(
        creature_id=uuid4(),
        story_id=uuid4(),
        display_name=spec["creature"],
        revision=1,
        binding=index.binding,
        state=state,
    )
    return TurnCreature(stored, (), (), index)


def _subject(spec: dict[str, Any]) -> TurnSubject:
    return _creature(spec) if "creature" in spec else _character(spec)


def _key(subject: TurnSubject) -> tuple[str, str]:
    kind = "creature" if isinstance(subject, TurnCreature) else "character"
    return kind, str(subject.subject_id)


def _dying(character: TurnCharacter) -> TurnCharacter:
    state = character.stored.state
    assert state.hit_points is not None
    unconscious = ConditionInstance(
        instance_id="ac1-unconscious",
        condition=ConditionKind.UNCONSCIOUS,
        visibility="visible",  # type: ignore[arg-type]
    )
    dying = state.model_copy(
        update={
            "hit_points": state.hit_points.model_copy(update={"current": 0}),
            "conditions": (unconscious,),
        }
    )
    return srd_character(dying, items=character.items, index=character.index)


def _edge(subject: TurnSubject, **kw: Any) -> RollProposal:
    return RollProposal(
        check_label="begin_turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation="begin_turn",
        subject=_ref(subject),
        **kw,
    )


# ---------------------------------------------------------------------------
# Probes: each drives the real seam or route and returns what it did
# ---------------------------------------------------------------------------

_PLAIN = {"damaged", "unconscious_and_dying", "died", "died_massive_damage"}


class _Answering:
    """A decision source answering every question with *answer*, rolling
    through *dice* (``dice.decide`` is looked up on the type)."""

    def __init__(self, dice: Any, answer: str) -> None:
        self._dice, self.answer = dice, answer

    def roll(self, expression: str) -> Any:
        return self._dice.roll(expression)

    def decide(self, _request: Any) -> str:
        return self.answer


def _save(case: dict[str, Any]) -> dict[str, Any]:
    prepared = saves.prepare(
        _subject(case["subject"]),
        AbilityScore(case["ability"]),
        15,
        "ac1",
        frozenset(ConditionKind(c) for c in case.get("imposes", ())),
    )
    # Authorities are left out: a digest says a source was read, not that it
    # changed the roll.
    return {
        "expression": prepared.expression,
        "advantage": prepared.advantage_sources,
        "disadvantage": prepared.disadvantage_sources,
        "failure": prepared.automatic_failure,
        "breakdown": prepared.breakdown,
    }


def _death_save(case: dict[str, Any]) -> dict[str, Any]:
    character = _character(case["subject"])
    prepared = lifecycle.prepare(_dying(character))
    return {
        "expression": prepared.expression,
        "advantage": prepared.advantage_sources,
        "disadvantage": prepared.disadvantage_sources,
    }


def _damage(case: dict[str, Any]) -> dict[str, Any]:
    """*most*: the route knows the damage's maximum; *attack*: ``melee`` or
    ``ranged``; *light*: the target's; *reaction_spent*: the target's;
    *within_5_feet*: the source's distance as the selection states it."""
    target = _subject(case["subject"])
    kind = DamageType(case["damage_type"])
    damage.preflight(
        target,
        kind,
        most=case.get("most"),
        attack=case.get("attack"),
        light=case.get("light"),
        reaction_spent=case.get("reaction_spent", False),
        within_5_feet=case.get("within_5_feet"),
    )
    taken = damage.take_damage(
        target, case["amount"], kind, critical=False, light=case.get("light")
    )
    return {
        "outcome": taken.outcome,
        "taken": taken.taken,
        "responses": taken.responses,
        "effects": sorted({e.target for e in taken.effects}),
        "changed": taken.taken != case["amount"] or taken.outcome not in _PLAIN,
    }


def _creature_attack(case: dict[str, Any]) -> dict[str, Any]:
    target = _character(case["subject"])
    attacker = _creature({"creature": case["attacker"], "hp": 50})
    proposal = _bite(attacker, target, target_light=case.get("target_light", "bright"))
    assert proposal.creature_attack is not None
    proposal = proposal.model_copy(
        update={
            "creature_attack": proposal.creature_attack.model_copy(
                update={"entry": case["entry"]}
            )
        }
    )
    dice = _dice((19,), (3,))
    if "answer" in case:  # the bitten character's own player answers
        dice = _Answering(dice, case["answer"])
    record = _resolve(proposal, target, {_key(attacker): attacker}, dice)
    provenance = json.loads(record.modifiers_json)
    parts = provenance.get("damage") or []
    return {
        "damage": parts,
        "changed": any(
            p.get("taken") != p.get("rolled") or p.get("outcome") not in _PLAIN
            for p in parts
        ),
    }


def _bystander_drop(case: dict[str, Any]) -> dict[str, Any]:
    """During *holder*'s Turn a wolf's bite drops a goblin (2 Hit Points).
    *near*: whether the GameMaster states the holder an enemy of the goblin
    within 10 feet (``enemies_within_10_feet``; absent: unstated)."""
    from afterworlds.models.rpg import EnemyNear

    holder = _character(case["holder"])
    wolf = _creature({"creature": "animals.wolf", "hp": 11})
    goblin = _creature({"creature": "monsters.goblins.goblin_warrior", "hp": 2})
    facts: dict[str, Any] = {}
    if "near" in case:
        pair = EnemyNear(character=_ref(holder), enemy=_ref(goblin))
        facts["enemies_within_10_feet"] = (pair,) if case["near"] else ()
    record = _resolve(
        _bite(wolf, goblin, **facts),
        holder,
        {_key(wolf): wolf, _key(goblin): goblin},
        _dice((19,), (3,)),
    )
    gains = [e.target for e in record.sheet_effects if e.target == "temporary_hp"]
    provenance = json.loads(record.modifiers_json)
    return {
        "bystanders": provenance.get("dark_ones_blessing_bystanders", []),
        "gains": gains,
        "changed": bool(gains),
    }


def _weapon_attack(case: dict[str, Any]) -> dict[str, Any]:
    """*weapon*: the wielded weapon's record (a Club by default); *ability*:
    the attack's stated ability (a Finesse weapon needs one);
    *target_is_enemy*: the GameMaster's statement."""
    target = _creature(case["target"])
    key = case.get("weapon", "equipment.weapons.club")
    attacker = (
        _character({**case["attacker_subject"], "items": [key]})
        if "attacker_subject" in case
        else _attacker(_wielded(key))
    )
    weapon = next(i for i in attacker.items if i.record_key == key)
    facts = {k: case[k] for k in ("ability", "target_is_enemy") if k in case}
    record = _run(
        attacker, target, _proposal(target, weapon, **facts), _dice((19,), (4,))
    )
    provenance = json.loads(record.modifiers_json)
    outcome = (provenance.get("damage") or {}).get("outcome")
    return {
        "provenance": provenance,
        "effects": [(e.target, e.subject_kind) for e in record.sheet_effects],
        "changed": outcome not in _PLAIN,
    }


def _creature_damage(case: dict[str, Any]) -> dict[str, Any]:
    return _damage(case)


def _breath_on_creature(case: dict[str, Any]) -> dict[str, Any]:
    """A Black Dragon Wyrmling's Acid Breath (Dexterity save, half damage on
    a success) against the creature, which succeeds (a natural 20)."""
    dragon, target = _wyrmling(), _creature(case["target"])
    record = D20RulesSystemAdapter().resolve_roll(
        _breath(dragon, target),
        _attacker(),
        None,
        _edge_dice([20]),
        False,
        {_key(dragon): dragon, _key(target): target},
    )
    [result] = json.loads(record.modifiers_json)["targets"]
    rolled = json.loads(record.modifiers_json)["damage_rolls"][0]
    return {
        "target": result,
        "changed": result.get("damage", {}).get("taken") != rolled // 2,
    }


def _creature_save(case: dict[str, Any]) -> dict[str, Any]:
    return _save(case)


def _begin_turn(case: dict[str, Any]) -> dict[str, Any]:
    """*in_combat*: the subject is in a tracked encounter's order;
    *answer*: the player's answer to a turn-start question."""
    subject = _subject(case["subject"])
    others = [_creature(o) for o in case.get("others", ())]
    actor = subject if isinstance(subject, TurnCharacter) else _attacker()
    subjects = {_key(s): s for s in (subject, *others)}
    coordination = None
    if case.get("in_combat"):
        entry = InitiativeEntry(subject=mastery.reference(subject), total=20)
        coordination = TurnCoordination(
            encounter=Encounter(encounter_id=uuid4(), order=(entry,))
        )
    dice = _edge_dice([10, 10], 6)
    record = D20RulesSystemAdapter().resolve_roll(
        _edge(subject),
        actor,
        None,
        _Answering(dice, case["answer"]) if "answer" in case else dice,
        False,
        subjects,
        coordination,
    )
    return {
        "modifiers": json.loads(record.modifiers_json),
        "effects": [(e.target, e.value_json) for e in record.sheet_effects],
        "changed": any(e.target == "current_hp" for e in record.sheet_effects),
    }


def _aura_route(case: dict[str, Any]) -> dict[str, Any]:
    """A save another creature's aura could change, through the service's
    own discovery and aura check (``RpgAdjudicationPassService``) with
    *holder* among the story's characters and named in range (or not). The
    save is *saver*'s: a dying character's ``begin_turn`` death save, a
    creature's own ``begin_turn``, or the zero-HP save a wolf's bite brings
    (Relentless Rage, Undead Fortitude). Rolled means no aura question."""
    holder = _character(case["holder"])
    in_range = (_ref(holder),) if case["in_range"] else ()
    saver = case["saver"]
    wizard = _character({"cls": "classes.wizard", "level": 3, "species": "human"})
    if saver.get("bitten"):
        wolf = _creature({"creature": "animals.wolf", "hp": 11})
        target = _subject({k: v for k, v in saver.items() if k != "bitten"})
        sheet = target if isinstance(target, TurnCharacter) else wizard
        call = (sheet, _bite(wolf, target, auras_in_range=in_range), [holder])
        kw: dict[str, Any] = {"subjects": (wolf, target)}
    elif "creature" in saver:
        target = _creature(saver)
        call = (wizard, _edge(target, auras_in_range=in_range), [holder])
        kw = {"document": TurnCoordination(), "subjects": (target,)}
    else:
        target = _dying(_character(saver))
        call = (target, _edge(target, auras_in_range=in_range), [holder])
        kw = {"document": TurnCoordination(), "subjects": (target,)}
    _, dice = _turn(*call, **kw)  # an aura question refuses here
    return {"rolled": dice.roll.called, "changed": False}


def _roster_begin_turn(case: dict[str, Any]) -> dict[str, Any]:
    """A lone ``begin_turn`` of *subject* (the acting character) through the
    service, with *others* only on the encounter's roster: the Turn names
    none of them (#231 M1, WS-D). *in_range*: the indices of *others* the
    GameMaster states in ``auras_in_range`` (absent: unstated). A refusal
    must name no roster combatant (no leak); rolled or not, a run is silent."""
    sheet = _character(case["subject"])
    others = [_creature(o) for o in case.get("others", ())]
    stated = case.get("in_range")
    facts = (
        {}
        if stated is None
        else {"auras_in_range": tuple(_ref(others[i]) for i in stated)}
    )
    order = tuple(
        InitiativeEntry(subject=mastery.reference(s), total=20 - n)
        for n, s in enumerate((sheet, *others))
    )
    document = TurnCoordination(encounter=Encounter(encounter_id=uuid4(), order=order))
    try:
        _turn(
            sheet, _edge(sheet, **facts), [], document=document, subjects=tuple(others)
        )
    except AdjudicationRefusal as refusal:
        for other in others:
            assert str(other.subject_id) not in refusal.detail, refusal.detail
            assert (
                template_of(other).split(".")[1] not in refusal.detail
            ), refusal.detail
        raise
    return {"changed": False}


def _prepared_check(prepared: checks.PreparedCheck) -> dict[str, Any]:
    return {
        "advantage": prepared.advantage_sources,
        "disadvantage": prepared.disadvantage_sources,
        "breakdown": prepared.breakdown,
    }


def _check(case: dict[str, Any]) -> dict[str, Any]:
    """The character's own ability check (``checks.prepare``)."""
    proposal = _op(
        "difficulty_check",
        ability=case["ability"],
        skill=case.get("skill"),
        difficulty="easy",
    )
    return _prepared_check(checks.prepare(proposal, _character(case["subject"])))


def _initiative(case: dict[str, Any]) -> dict[str, Any]:
    """The character's Initiative roll as an encounter starts."""
    character = _character(case["subject"])
    assert character.index is not None
    certificate = certify(Operation.INITIATIVE, character.index)
    return _prepared_check(checks.initiative_check(character, certificate))


def _fall(case: dict[str, Any]) -> dict[str, Any]:
    """A rolled 20-foot fall (2d6 for 7) landing on the character.
    *encounter*: whether it falls in a tracked encounter (``None``: no
    reader); *answer*: the player's answer to a fall question. The checks
    the Turn runs before the fall's die (``falls.fall_preflight``,
    ``falls.slow_fall_ready``; #231 M1) run first, as the move's dice do."""
    fall = FallRoll(
        depth_ft=20,
        expression="2d6",
        raw_rolls=(3, 4),
        total=7,
        prone=True,
        encounter=case.get("encounter"),
    )
    mover = _character(case["subject"])
    falls.fall_preflight(mover, fall.depth_ft, fall.expression, prone=fall.prone)
    falls.slow_fall_ready(mover, fall.expression, fall.encounter)
    dice = _Answering(None, case["answer"]) if "answer" in case else None
    record, _ = falls.fall_record(
        fall, mover, gm_cheating=False, dice=dice  # type: ignore[arg-type]
    )
    facts = json.loads(record.modifiers_json)
    return {"facts": facts, "changed": facts["damage"]["taken"] != fall.total}


def _reroll(case: dict[str, Any]) -> dict[str, Any]:
    """The character's hidden die (*purpose*, *expression*, ``1d20`` by
    default) in the shared dice path, its holders bound from the subject
    (``rerolls.bind``): the backend shows a 1, then a 20. Hidden, a reroll
    is taken without asking, so the faces kept are what the code did."""
    character = _character(case["subject"])
    me = _key(character)
    dice = SequenceDice(
        backend=Scripted(1, 20),  # type: ignore[arg-type]
        sequence_id=uuid4(),
        actor=me,
        player_rolls=False,
    )
    rerolls.bind(dice, character, {})
    request = RollRequest(purpose=RollPurpose(case["purpose"]), roller=me, label="ac1")
    with dice.operation(0, True):
        result = dice.roll_described(case.get("expression", "1d20"), request)
    return {
        "raw": result.raw_rolls,
        "rerolls": dice.rerolled.get(0, []),
        "spent": [e.target for e in dice.spent_effects.get(0, [])],
        "changed": result.raw_rolls != (1,),
    }


def _aura_check(case: dict[str, Any]) -> dict[str, Any]:
    holder = _character(case["holder"])
    in_range = (_ref(holder),) if case["in_range"] else ()
    bystanders.check_auras([holder], [("character", str(uuid4()))], in_range)
    return {"changed": False}


PROBES: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "save": _save,
    "death_save": _death_save,
    "damage": _damage,
    "creature_attack": _creature_attack,
    "bystander_drop": _bystander_drop,
    "weapon_attack": _weapon_attack,
    "creature_damage": _creature_damage,
    "breath_on_creature": _breath_on_creature,
    "creature_save": _creature_save,
    "begin_turn": _begin_turn,
    "aura_route": _aura_route,
    "roster_begin_turn": _roster_begin_turn,
    "aura_check": _aura_check,
    "check": _check,
    "initiative": _initiative,
    "fall": _fall,
    "reroll": _reroll,
}


def observe(row: dict[str, Any], case: dict[str, Any]) -> tuple[str, str]:
    """What the code did with this probe, judged only by the row's names."""
    names = row.get("names", [])
    try:
        result = PROBES[case["kind"]](case)
    except AdjudicationRefusal as refusal:
        named = any(n in refusal.detail for n in names)
        return ("refused_naming" if named else "refused_other"), refusal.detail
    changed = bool(result.pop("changed", False))
    text = json.dumps(result, default=str, sort_keys=True)
    if changed or any(n in text for n in names):
        return "executed", text
    return "silent", text


def compare(row_id: str) -> list[str]:
    """Every difference between the reviewed outcome and the code's."""
    row = _rows()[row_id]
    out = []
    for i, case in enumerate(row.get("cases", ())):
        got, detail = observe(row, case)
        want = case["expect"]
        where = f"{row_id}[{i}] {case['role']} {case['kind']}"
        if got != want:
            omitted = case["role"] == "applicable" and got == "silent"
            tag = " (an omitted contributor)" if omitted else ""
            out.append(f"{where}: expected {want}, observed {got}{tag}: {detail[:240]}")
        elif got == "refused_other" and case["masked_by"] not in detail:
            out.append(
                f"{where}: masked by something other than "
                f"{case['masked_by']}: {detail[:240]}"
            )
        else:
            # The outcome class is right but not the reviewed result.
            shows = case.get("shows") or []
            for text in [shows] if isinstance(shows, str) else shows:
                if text not in detail:
                    out.append(f"{where}: does not show {text!r}: {detail[:240]}")
    return out


@pytest.mark.parametrize(
    "row_id", sorted(k for k, r in _rows().items() if r.get("cases"))
)
def test_the_code_matches_the_reviewed_outcome(row_id: str) -> None:
    assert compare(row_id) == []


# ---------------------------------------------------------------------------
# Controlled negatives: bypass a known contributor, the comparison reports it
# ---------------------------------------------------------------------------


def test_dropping_a_feature_from_the_runtime_list_is_reported_as_an_omission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delitem(saves.SAVE_CONTRIBUTORS, "classes.rogue.evasion")
    [problem] = compare("rogue_evasion")
    assert problem.startswith(
        "rogue_evasion[0] applicable save: expected refused_naming, observed "
        "silent (an omitted contributor)"
    )


def test_dropping_a_species_trait_from_the_runtime_list_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the typed Advantage unread, the trait's hold still refuses the
    Dwarf's save (reported); with the hold also dropped, the save rolls plain:
    reported as an omission."""
    monkeypatch.setattr(saves, "_condition_saves", lambda *_: (frozenset(), [], [], {}))
    [problem] = compare("dwarven_resilience")[:1]
    assert problem.startswith(
        "dwarven_resilience[0] applicable save: expected executed, observed "
        "refused_naming"
    )
    monkeypatch.delitem(
        saves.SAVE_CONTRIBUTING_TRAITS,
        ("character_origins.dwarf", "dwarven_resilience"),
    )
    assert _omitted(compare("dwarven_resilience"), "dwarven_resilience[0] applicable")


def _omitted(problems: list[str], where: str) -> bool:
    return any(
        p.startswith(where) and "observed silent (an omitted contributor)" in p
        for p in problems
    )


def test_bypassing_regeneration_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the typed Regeneration unread, the untyped-binding hold still
    refuses the Troll before any die, and the Oni's turn regains nothing
    (reported). With the hold also removed, a club drops the Troll to plain
    monster death: reported as an omission."""
    monkeypatch.setattr(damage, "regeneration", lambda _target: None)
    problems = compare("regeneration")
    assert (
        "regeneration[0] applicable weapon_attack: expected executed, observed "
        "refused_naming" in "\n".join(problems)
    )
    assert _omitted(problems, "regeneration[8] applicable begin_turn")
    monkeypatch.delitem(damage.ZERO_HP_HELD, "monsters.troll.troll")
    assert _omitted(compare("regeneration"), "regeneration[0] applicable weapon_attack")


def test_bypassing_the_zero_hp_hold_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the Vampire's hold removed, a hit drops it to 0 Hit Points as
    ordinary monster death; the comparison reports the omitted Misty
    Escape, the wrong answer the hold prevents."""
    monkeypatch.delitem(damage.ZERO_HP_HELD, "monsters.vampires.vampire")
    assert _omitted(compare("misty_escape"), "misty_escape[0] applicable")


def test_bypassing_zero_hp_save_discovery_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the zero-HP savers undiscovered, an ally's Aura of Protection
    is skipped at a dying subject's death save and at a Zombie's Undead
    Fortitude: the omission the discovery prevents."""
    monkeypatch.setattr(bystanders, "zero_hp_savers", lambda *_: [])
    assert _omitted(compare("aura_of_protection"), "aura_of_protection[3] applicable")
    assert _omitted(compare("undead_fortitude"), "undead_fortitude[4] applicable")


def test_bypassing_a_typed_damage_grant_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the C22 typed grants unread on damage, Poison damage to a Dwarf is
    taken in full on the seam and through a creature's bite, and a Night
    Spirit in Darkness takes Fire in full: all reported."""
    monkeypatch.setattr(defense, "grant_responses", lambda *_: ())
    problems = compare("dwarven_resilience")
    assert _omitted(problems, "dwarven_resilience[2] applicable damage")
    assert _omitted(problems, "dwarven_resilience[3] applicable creature_attack")
    assert _omitted(compare("night_spirit"), "night_spirit[4] applicable damage")


def test_dropping_an_attack_contributor_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        attacks,
        "ATTACK_CONTRIBUTORS",
        attacks.ATTACK_CONTRIBUTORS - {"classes.rogue.sneak_attack"},
    )
    assert _omitted(compare("sneak_attack"), "sneak_attack[0] applicable weapon_attack")


def test_dropping_an_initiative_contributor_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        checks,
        "INITIATIVE_CONTRIBUTORS",
        checks.INITIATIVE_CONTRIBUTORS - {"classes.rogue.thief.thiefs_reflexes"},
    )
    assert _omitted(compare("thiefs_reflexes"), "thiefs_reflexes[0] applicable")


def test_emptying_the_reroll_holders_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no holder bound to the dice, the natural 1 stands: the omitted
    Luck and Heroic Inspiration are reported, never read as correct."""
    monkeypatch.setattr(rerolls, "holders", lambda *_: {})
    for where in ("[0]", "[1]", "[2]"):
        assert _omitted(compare("halfling_luck"), f"halfling_luck{where} applicable")
    assert _omitted(compare("heroic_inspiration"), "heroic_inspiration[0] applicable")


def test_bypassing_the_fall_guard_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """Guard and executor both bypassed (typed, the executor reads them; its
    ``None`` alone re-arms the untyped guard): the fall rolls plain."""
    monkeypatch.setattr(falls, "refuse_fall_contributors", lambda _mover: None)
    monkeypatch.setattr(falls, "_slow_fall", lambda *_: None)
    monkeypatch.setattr(falls, "_descent", lambda *_: None)
    assert _omitted(compare("slow_fall"), "slow_fall[0] applicable fall")
    assert _omitted(
        compare("ring_of_feather_falling"), "ring_of_feather_falling[0] applicable"
    )


def test_bypassing_the_inactive_aura_switch_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A dying Paladin 6's own death save is silent because the aura is off
    while its holder is Incapacitated (classes.md:5623), not because the
    aura went unread: with the switch bypassed, the refusal naming it
    returns."""
    monkeypatch.setattr(bystanders, "settled_incapacitated", lambda _s: False)
    [problem] = compare("aura_of_protection")
    assert problem.startswith(
        "aura_of_protection[2] inapplicable death_save: expected silent, observed "
        "refused_naming"
    )


def test_bypassing_creature_evasion_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(creature_effects, "_evasion", lambda *_: None)
    assert _omitted(
        compare("creature_evasion"), "creature_evasion[0] applicable breath_on_creature"
    )


def test_bypassing_the_turn_start_guard_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(adapter, "_refuse_turn_start_features", lambda _s: None)
    monkeypatch.setattr(champion, "_rally", lambda *_a, **_k: None)
    assert _omitted(compare("heroic_rally"), "heroic_rally[0] applicable begin_turn")


def test_dropping_the_order_bonuses_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(checks, "ORDER_CHECK_BONUSES", ())
    assert _omitted(compare("thaumaturge"), "thaumaturge[0] applicable check")
    assert _omitted(compare("magician"), "magician[0] applicable check")


@pytest.mark.parametrize(
    "template", ["monsters.oni.oni", "monsters.shield_guardian.shield_guardian"]
)
def test_a_turn_start_death_save_keeps_its_regeneration_record(template: str) -> None:
    """Held at 0 under character treatment, the creature doesn't regenerate
    ("if it has at least 1 Hit Point") and makes its death save. The record
    keeps both: the Regeneration read and the save, with only the save's d20
    rolled (the same die, the same result)."""
    creature = _creature(
        {"creature": template, "hp": 100, "down": True, "treatment": "character"}
    )
    record = D20RulesSystemAdapter().resolve_roll(
        _edge(creature),
        _attacker(),
        None,
        _edge_dice([12], 6),
        False,
        {_key(creature): creature},
    )
    provenance = json.loads(record.modifiers_json)
    assert provenance["operation"] == "death_saving_throw"
    assert record.raw_rolls == (12,) and provenance["result"] == "success"
    assert provenance["regeneration"] == {
        "source": f"{template}/Regeneration",
        "hit_points_before": 0,
        "result": "below_minimum",
    }
    assert "recharge" not in provenance  # it has no spent Recharge entry
