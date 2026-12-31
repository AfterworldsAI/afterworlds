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

Limits (the coverage statement in
docs/architecture/issue-15d-ac1-contributor-comparison.md, "M1 playability
batch"): the character scans and the creature Traits scan are phrase
patterns; every creature Reactions entry and every non-plain defense line is
scanned; Actions, Bonus and Legendary Actions are not; spells and magic
items enter only as the blanket rows; a silent result on an optional
reaction means "never offered", which the probe cannot tell from "not
applicable" without the row's review.
"""

from __future__ import annotations

import dataclasses
import json
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    ConditionKind,
    DamageType,
)
from afterworlds.models.dnd5e_state import (
    ActiveTurn,
    ChoiceRecord,
    ConditionInstance,
    CreatureState,
    DeathState,
    Dnd5eCharacterState,
    Encounter,
    FeatSelection,
    GrantSource,
    HitPoints,
    InitiativeEntry,
    OriginSelection,
    RecordChoice,
    SubjectReference,
    TurnCoordination,
    TurnSlashing,
    UsageCounter,
    VocabularyChoice,
    ZeroHitPointTreatment,
)
from afterworlds.models.enums import RollPurpose, RollVisibility
from afterworlds.models.rpg import RollProposal
from afterworlds.pipeline.rpg import (
    adapter,
    attacks,
    auras,
    bystanders,
    champion,
    checks,
    creature_effects,
    damage,
    defense,
    falls,
    feat_legality,
    grants,
    lifecycle,
    mastery,
    open_increases,
    open_maximum,
    prose_holds,
    rerolls,
    retaliation,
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
from afterworlds.services.dnd5e_state import coordination as coordination_state
from afterworlds.services.dnd5e_state.store import StoredCreature
from afterworlds.services.dnd5e_state.turn import (
    TurnCharacter,
    TurnCreature,
    TurnSubject,
)
from tests.pipeline.rpg import test_save_contributor_discovery as discovery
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
from tests.pipeline.rpg.test_relentless_persistent_rage import berserker
from tests.pipeline.rpg.test_rerolls import Scripted
from tests.pipeline.rpg.test_save_contributor_discovery import _turn
from tests.pipeline.rpg.test_weapon_attacks import (
    MONSTER,
    _attacker,
    _dice,
    _proposal,
    _run,
    _wielded,
    hands_for,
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


def test_a_new_qualified_defense_line_is_reported() -> None:
    """Negative control (m1-ac): the defense-line scan matches by complement,
    so a stat block's defense qualified in words no pattern names fails until
    reviewed; a plain list of types and conditions does not."""

    def with_lines(name: str) -> list[str]:
        lines = _read(name)
        if name == "monsters-A-Z.md":
            lines = [
                *lines,
                "**Resistances** Fire, Cold and Necrotic<br>",
                "**Immunities** Poison; Poisoned, Prone <br>",
                "**Resistances** Cold while it is submerged<br>",
            ]
        return lines

    problems = unreviewed(scan(with_lines))
    assert len(problems) == 1 and "while it is submerged" in problems[0], problems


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
        # A legal sheet records its subclass from level 3 (the SRD's Berserker).
        raging = _barbarian(level=spec["raging_barbarian"], raging=True)
        return _with_state(raging, classes=berserker(raging))
    index = selected_index()
    state = legal_character(index, spec["cls"], spec["level"], subclass=spec.get("sub"))
    update: dict[str, Any] = {}
    if "species" in spec:
        update["species"] = OriginSelection(
            record_key=f"character_origins.{spec['species']}"
        )
    if "feat" in spec:
        # *feat_source*: [record, component] it was taken through (a Fighting
        # Style feature); absent, the class itself.
        record, component = spec.get("feat_source", (spec["cls"], None))
        grant = FeatSelection(
            feat_record_key=spec["feat"],
            source=GrantSource(record_key=record, component_key=component),
        )
        update["feats"] = (*(state.feats or ()), grant)
    if "hp" in spec:
        assert state.hit_points is not None
        update["hit_points"] = state.hit_points.model_copy(
            update={"current": spec["hp"]}
        )
    if "conditions" in spec:
        update["conditions"] = _conditions(spec)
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
    if (
        "masteries" in spec
    ):  # exactly these Weapon Mastery kinds chosen, the rest unmade
        update["choices"] = tuple(
            (
                c.model_copy(
                    update={
                        "selected": tuple(
                            RecordChoice(record_key=k) for k in spec["masteries"]
                        )
                    }
                )
                if c.source.record_key.endswith(".weapon_mastery")
                else c
            )
            for c in update.get("choices", state.choices or ())
        )
    if "focus_expended" in spec:  # Focus Points spent from the class counter
        update["usage_counters"] = tuple(
            (
                c.model_copy(update={"expended": spec["focus_expended"]})
                if c.entitlement_key == "focus_points"
                else c
            )
            for c in state.usage_counters or ()
        )
    if "heroic_inspiration" in spec:
        update["heroic_inspiration"] = spec["heroic_inspiration"]
    if "hidden_reroll" in spec:
        update["heroic_inspiration_hidden_reroll"] = spec["hidden_reroll"]
    items = tuple(_wielded(k) for k in spec.get("items", ()))
    state = state.model_copy(update=update)
    if "increase" in spec:  # every open increase recorded on this ability
        state = _increased(state, spec["increase"])
    character = srd_character(state, items=items, index=index)
    if "attuned" in spec:  # equipped items attuned to this character
        attuned = tuple(
            dataclasses.replace(_wielded(k), attuned_subject_id=character.subject_id)
            for k in spec["attuned"]
        )
        character = dataclasses.replace(character, items=(*items, *attuned))
    if spec.get("raging"):
        character = _with_state(character, active_effects=(_rage_effect(character),))
    return character


def _increased(state: Dnd5eCharacterState, ability: str) -> Dnd5eCharacterState:
    """*state* with each open ability score increase recorded on *ability*,
    through the sheet's own pick path (``feat_legality.edited``)."""
    index = selected_index()
    kind = "ability score increase"
    open_ = [c for c in feat_legality.choices(index, state) if c.kind == kind]
    assert open_, "no open increase to record"
    picks = tuple(
        next(o.key for o in c.options if f"{ability}=" in o.key) for c in open_
    )
    made, _ = feat_legality.edited(index, state, picks, ())
    assert not [c for c in feat_legality.choices(index, made) if c.kind == kind]
    return made


def _conditions(spec: dict[str, Any]) -> tuple[ConditionInstance, ...]:
    """*conditions*: each a condition, or ``[condition, level]`` (Exhaustion),
    one instance apiece."""
    out = []
    for n, c in enumerate(spec.get("conditions", ())):
        name, level = (c, None) if isinstance(c, str) else c
        out.append(
            ConditionInstance(
                instance_id=f"ac1-{name}" if n == 0 else f"ac1-{name}-{n}",
                condition=ConditionKind(name),
                visibility="visible",  # type: ignore[arg-type]
                level=level,
            )
        )
    return tuple(out)


def _creature(spec: dict[str, Any]) -> TurnCreature:
    """*conditions*: as a character's (``_conditions``);
    *down*: at 0 Hit Points and Unconscious (as its fall left it);
    *treatment* ``character``: it falls Unconscious at 0 rather than dying;
    *suppressed*: Acid or Fire taken since its last turn began; *failures*:
    its recorded death-save failures."""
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
        conditions=(*_conditions(spec), *((down,) if spec.get("down") else ())),
        active_effects=(),
        death_state=DeathState(
            successes=0, failures=spec.get("failures", 0), stable=False, dead=False
        ),
        zero_hit_point_treatment=(
            ZeroHitPointTreatment(subject=treatment) if treatment else MONSTER
        ),
        regeneration_suppressed=spec.get("suppressed"),
        # *slashing*: [turn instance, Slashing taken in it] (Loathsome Limbs).
        turn_slashing=(
            TurnSlashing(instance=spec["slashing"][0], taken=spec["slashing"][1])
            if "slashing" in spec
            else None
        ),
        # *spent*: {usage counter id: uses expended of maximum} (the printed X/Day).
        usage_counters=(
            tuple(
                UsageCounter(
                    counter_id=counter,
                    source=GrantSource(record_key=spec["creature"]),
                    maximum=maximum,
                    expended=expended,
                )
                for counter, (expended, maximum) in spec["spent"].items()
            )
            if "spent" in spec
            else None
        ),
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
            "conditions": (*(state.conditions or ()), unconscious),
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


class _Reacting:
    """Dice with ``SequenceDice.react``'s signature: the GameMaster's answer
    to a post-hit Reaction question is *answer* (``take``, ``decline`` or
    ``inapplicable``), which must be one the question offers. Records each
    question's facts (*asked*), so a Reaction never offered shows none."""

    def __init__(self, dice: Any, answer: str) -> None:
        self._dice, self.answer = dice, answer
        self.asked: list[dict[str, Any]] = []

    def roll(self, expression: str) -> Any:
        return self._dice.roll(expression)

    def react(
        self, responder: Any, *, gamemaster: Any, player: Any, die: int | None = None
    ) -> bool:
        offered = {o.option_id.split(":")[0] for o in gamemaster.options}
        assert self.answer in offered, (self.answer, offered)
        assert gamemaster.decider == ("gamemaster", ""), gamemaster.decider
        self.asked.append(dict(gamemaster.question or {}))
        return self.answer == "take"


def _keyed(value: Any, key: str) -> list[Any]:
    """Every value stored under *key* anywhere in *value* (a provenance)."""
    if isinstance(value, dict):
        own = [value[key]] if key in value else []
        return own + [v for x in value.values() for v in _keyed(x, key)]
    if isinstance(value, list):
        return [v for x in value for v in _keyed(x, key)]
    return []


#: The one value an executed Aura of Protection leaves in a roll's provenance
#: (its breakdown key; the holder's digest is under ``authorities``, left out).
_AURA_BONUS = "aura_of_protection"


def _with_aura(out: dict[str, Any], provenance: Any) -> dict[str, Any]:
    """*out*, plus the Aura of Protection bonus *provenance* carries, if any:
    absent, the key is too, so a row's name cannot match an empty slot."""
    found = _keyed(provenance, _AURA_BONUS)
    return {**out, _AURA_BONUS: found} if found else out


def _rider(case: dict[str, Any], effects: Any, provenance: Any) -> dict[str, Any]:
    """The conditions *effects* apply. With *rider* (the condition the
    source says the hit or effect applies), the result changed exactly when
    it did not land *and* the record says it met an Immunity: judged on the
    rider alone, so damage another feature changes (Rage's resistance), a
    miss or a target killed outright cannot pass for the Immunity."""
    applied = sorted({e.target for e in effects if e.operation == "apply_condition"})
    out: dict[str, Any] = {"applied": applied}
    if "rider" in case:
        riders = _keyed(provenance, "rider")
        met = any(
            isinstance(r, dict) and r.get("condition") == "immune" for r in riders
        )
        out["changed"] = case["rider"] not in applied and met
    return out


def _save(case: dict[str, Any]) -> dict[str, Any]:
    """The subject's save (``saves.prepare``) against *dc* (15). *imposes*:
    the conditions a failure applies; each is also put to the seam that
    applies it (``defense.condition_immune``), so an Immunity that acts
    there, not on the roll, is seen: the result changed exactly when one
    would not land."""
    subject = _subject(case["subject"])
    imposes = [ConditionKind(c) for c in case.get("imposes", ())]
    prepared = saves.prepare(
        subject,
        AbilityScore(case["ability"]),
        case.get("dc", 15),
        "ac1",
        frozenset(imposes),
    )
    immune = [c.value for c in imposes if defense.condition_immune(subject, c)]
    # Authorities are left out: a digest says a source was read, not that it
    # changed the roll.
    return {
        "expression": prepared.expression,
        "advantage": prepared.advantage_sources,
        "disadvantage": prepared.disadvantage_sources,
        "failure": prepared.automatic_failure,
        "breakdown": prepared.breakdown,
        "immune_to": immune,
        "changed": bool(immune),
    }


def _death_save(case: dict[str, Any]) -> dict[str, Any]:
    character = _character(case["subject"])
    prepared = lifecycle.prepare(_dying(character))
    out: dict[str, Any] = {
        "expression": prepared.expression,
        "advantage": prepared.advantage_sources,
        "disadvantage": prepared.disadvantage_sources,
    }
    if prepared.exhaustion:  # absent unexhausted, as the record leaves it
        out["exhaustion"] = prepared.exhaustion
    return {**out, _AURA_BONUS: prepared.aura[0]} if prepared.aura else out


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
    # *selection*: further selection facts (a ranged entry's band, the enemies
    # within 5 feet of the attacker it needs).
    proposal = _bite(
        attacker,
        target,
        target_light=case.get("target_light", "bright"),
        **case.get("selection", {}),
    )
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
    out = {
        "damage": parts,
        "changed": any(
            p.get("taken") != p.get("rolled") or p.get("outcome") not in _PLAIN
            for p in parts
        ),
        # *rider*: judged on the condition instead (``_rider``).
        **_rider(case, record.sheet_effects, provenance),
    }
    if "storms_thunder" in provenance:  # the target's own offer after the hit
        out["storms_thunder"] = provenance["storms_thunder"]
    return _with_aura(out, provenance)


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


def _reaction_spent(
    actor: TurnSubject, target: TurnSubject, when: str
) -> TurnCoordination:
    """*actor*'s begun encounter turn with *target*'s Reaction taken: in it
    (``this_turn``), on an ``earlier_turn``, or in a record stored before
    ``taken_in_turn`` (``unrecorded_turn``)."""
    from tests.pipeline.rpg.test_m1_playability import _reaction_taken

    document = _reaction_taken(actor, target)
    assert document.encounter is not None and document.active is not None
    if when == "earlier_turn":
        active = document.active.model_copy(update={"instance": 2})
        return document.model_copy(update={"active": active})
    if when == "unrecorded_turn":
        stored = document.model_dump(mode="json")
        del stored["encounter"]["reactions_spent"][0]["taken_in_turn"]
        return TurnCoordination.model_validate(stored)
    assert when == "this_turn", when
    return document


def _attributed(
    run: Callable[[], dict[str, Any]],
    removed: Callable[[], Any],
    label: str,
) -> dict[str, Any]:
    """*run*, a refusal attributed to *label* by removal: under *removed* (a
    context taking that one contributor away) the same probe must run, or
    the refusal is someone else's and is reported as found. For a refusal
    whose detail names nothing, because it reaches the player."""
    try:
        return run()
    except AdjudicationRefusal as refusal:
        try:
            with removed():
                run()
        except AdjudicationRefusal:
            raise refusal from None
        raise AdjudicationRefusal(
            refusal.kind,
            f"{refusal.detail} [attributed to {label} by removal: without it "
            "the same probe runs]",
        ) from refusal


def _hit_reaction_seam(case: dict[str, Any]) -> dict[str, Any]:
    """``hit_reactions.refuse`` itself, for an exclusion the attack routes
    mask with an earlier refusal of their own (Redirect Attack's sight: both
    routes refuse a Blinded target or an Invisible attacker first). A
    Wizard's melee attack roll on *target*; *attacker_conditions*: its."""
    from afterworlds.pipeline.rpg import hit_reactions

    conditions = _conditions({"conditions": case.get("attacker_conditions", ())})
    hit_reactions.refuse(
        _creature(case["target"]),
        _attacker(conditions=conditions),
        ranged=bool(case.get("ranged")),
        damage_types=(DamageType.BLUDGEONING,),
        coordination=None,
        subjects=(),
        in_range=(),
    )
    return {"changed": False}


def _opportunity(case: dict[str, Any]) -> dict[str, Any]:
    """A hero leaving the reach of the creature *subject* on the hero's own
    encounter turn (``reactions.opportunity_triggers``, the yard of
    ``test_reactions``). *spent*: the creature's Reaction taken
    ``this_turn``, on an ``earlier_turn`` or in an ``unrecorded_turn``
    record; *ready*: it holds a Ready, and an offered Opportunity Attack is
    then taken as play commits it (``coordination.react``) to see whether the
    Ready survives. A refusal is attributed by removal, whatever its wording:
    from both of Reactive's readings (the name, ``hit_reactions.EVERY_TURN``,
    and C27's typed allowance, ``reactions.every_turn``), then from
    ``reactions.EXTRA_OPPORTUNITY`` (Reactive Heads)."""
    from afterworlds.pipeline.rpg import hit_reactions, reactions
    from tests.pipeline.rpg.test_m1_reactive import _fight, _triggers

    creature = _creature(case["subject"])
    document = _fight(creature, spent=case.get("spent"), ready=bool(case.get("ready")))

    def run() -> dict[str, Any]:
        triggers = _triggers(creature, document)
        offered = len({str(t.reactor.subject_id) for t in triggers})
        # The general rule (rules-glossary.md:1197): a Reaction taken leaves
        # none until the taker's next turn, so an offer to a creature recorded
        # spent is a contributor's change (a renewal), whatever names it.
        out = {"offered": offered, "changed": bool(case.get("spent")) and offered > 0}
        if case.get("ready") and triggers:
            # A take ends an ordinary holder's Ready (15b-43); one kept is a
            # contributor's change.
            reactor = triggers[0].reactor
            after, _ = coordination_state.react(
                document, reactor, every_turn=reactions.per_turn_holder(creature)
            )
            kept = coordination_state.readied(after, reactor) is not None
            out |= {"ready_kept": kept, "changed": out["changed"] or kept}
        return out

    def without(module: Any, table: str) -> Callable[[], Any]:
        @contextmanager
        def removed() -> Iterator[None]:
            with patch.object(module, table, frozenset()):
                yield

        return removed

    @contextmanager
    def unreactive() -> Iterator[None]:
        with (
            patch.object(hit_reactions, "EVERY_TURN", frozenset()),
            patch.object(reactions, "every_turn", lambda *_a, **_k: False),
        ):
            yield

    def heads() -> dict[str, Any]:
        return _attributed(
            run, without(reactions, "EXTRA_OPPORTUNITY"), "Reactive Heads"
        )

    try:
        return _attributed(run, unreactive, "Reactive")
    except AdjudicationRefusal as refusal:
        if "[attributed to" in refusal.detail:
            raise
    return heads()


def _choosing(
    sheet: TurnCharacter,
    proposals: list[RollProposal],
    named: tuple[Any, ...],
    stored: tuple[Any, ...],
    document: TurnCoordination | None,
    answers: list[str],
) -> dict[str, Any]:
    """``test_shared_damage._play`` as production wires it, with sequences
    (a Sojourner's choice can pause the Turn) and a provider answering each
    forced ``decide_reaction`` with the next of *answers* (15b-44: asked in
    the same adjudication). Returns what was asked, the Reactions the
    records carry, and the pause's prompt and chooser, if any."""
    from afterworlds.models.enums import DiceHandling
    from afterworlds.pipeline.provider._models import ProviderToolCallPart
    from afterworlds.pipeline.rpg.caller import DECIDE_REACTION_TOOL_NAME
    from afterworlds.pipeline.rpg.service import RpgAdjudicationPassService
    from afterworlds.services.dnd5e_state.coordination import StoredCoordination
    from tests.pipeline.rpg import test_shared_damage as shared
    from tests.pipeline.rpg.test_adjudication_service import (
        _STORY_ID,
        _TURN_ID,
        _FakeProvider,
        _make_assembled,
        _make_session,
    )
    from tests.pipeline.rpg.test_prose_holds import _low_dice
    from tests.pipeline.rpg.test_turn_sequencing import actor_turn

    asked: list[str] = []
    left = list(answers)

    class _Deciding(_FakeProvider):  # type: ignore[misc]
        def call(self, request: Any) -> Any:
            result = super().call(request)
            if request.forced_tool_name != DECIDE_REACTION_TOOL_NAME:
                return result
            asked.append(request.rendered_blocks[-1].text)
            if not left:
                raise AssertionError(f"asked with no scripted answer: {asked[-1]}")
            decision = {"question": 0, "decision": left.pop(0), "weapon": None}
            part = ProviderToolCallPart(
                tool_name=DECIDE_REACTION_TOOL_NAME,
                tool_input={"decisions": [{**decision, "basis": "ac1 probe"}]},
            )
            return result.model_copy(update={"content_parts": [part]})

    by_id = {str(s.subject_id): s for s in (sheet, *named, *stored)}
    if document is None:
        proposals = shared._on_its_turn(sheet, proposals)
    dice = _low_dice()
    result = RpgAdjudicationPassService(
        adapter=D20RulesSystemAdapter(),
        subject_loader=lambda _story, ref: by_id[str(ref.subject_id)],
        coordination_loader=(
            actor_turn(sheet)
            if document is None
            else lambda _story: StoredCoordination(_STORY_ID, 1, document)
        ),
        bounded_loader=lambda _story, _ref: [],
        aura_loader=lambda _story: [],
        template_loader=lambda _story, keys: [
            s
            for s in stored
            if isinstance(s, TurnCreature)
            and s.stored.state.template_record_key in keys
        ],
    ).adjudicate(
        _make_assembled(),
        _make_session(DiceHandling.AI_ROLLS),
        sheet,
        dice,
        provider=_Deciding(
            [p.model_dump(mode="json", exclude_none=True) for p in proposals]
        ),
        story_id=_STORY_ID,
        originating_turn_id=_TURN_ID,
        sequences=True,
    )
    out: dict[str, Any] = {
        "rolled": dice.roll.called,
        "asked": asked,
        "unasked": left,
        "reactions": [
            json.loads(r.modifiers_json).get("reactions") for r in result.proposals
        ],
        "decisions": [
            json.loads(r.modifiers_json).get("reaction_decisions")
            for r in result.proposals
        ],
    }
    if result.sequence is not None:
        snapshot = result.sequence.pause.decision[0]
        out |= {"paused": snapshot.prompt, "chooser": snapshot.chooser}
    # The totals the consumers read: a check's, each Initiative entry's and
    # each contest side's (a take the record states but a total ignores is
    # the defect this catches).
    out["totals"] = [_totals(r) for r in result.proposals]
    # A take changes the total; a decline or a pause is seen by name.
    out["changed"] = any(out["reactions"])
    return out


def _totals(record: Any) -> list[int]:
    sides = json.loads(record.modifiers_json or "{}")
    event = record.encounter_event
    return [
        *([record.total] if record.total is not None else []),
        *(p.total for p in (event.order if event is not None else ())),
        *(sides[s]["total"] for s in ("initiator", "resister") if s in sides),
    ]


def _burst(case: dict[str, Any]) -> dict[str, Any]:
    """Burst of Ingenuity through the adjudication service, a Sphinx of
    Wonder stored in the story and named by no proposal
    (``test_shared_damage._play``). *route*: ``check`` (a Fighter 1's
    Athletics climb), ``save`` (a wyrmling's Acid Breath on a wolf),
    ``own_save`` (the breath on the sphinx itself, which the Turn names),
    ``own_initiative`` (``start_encounter`` with the sphinx a combatant),
    ``initiative`` (the Fighter and a wolf start combat beside it),
    ``pack_initiative`` (the Fighter and two wolves, one shared roll),
    ``join`` (a wolf joins a fight under way, the sphinx in it at 15 with
    its Reaction ``fight_spent`` or not), ``own_join`` (the sphinx joins),
    ``contest`` (a Wizard 3 grapples an ape; the S1 contest authority bound
    in memory, as the contest's own tests bind it), ``attack`` (the
    Fighter's Greatclub on a wolf), ``death_save`` (the Fighter dying at
    its turn start), ``initiative_check`` (the ``initiative`` operation
    alone) or ``first_aid`` (the Fighter's ``stabilize`` on a dying wolf);
    *holder*: the stored template (the
    Sphinx of Wonder) at 24 Hit Points, *sphinx*: its further spec (*spent*,
    *conditions*); *second*: a second sphinx's spec, stored and stated
    beside the first; *stated*: as ``_shared_damage``; *cover*: the rollers
    (``fighter``, ``wolf``, ``wolf2``, ``ape``, ``wizard``) the GameMaster
    places within the first sphinx's 30 feet (top-level
    ``reaction_coverage``); *answers*: the GameMaster's answers in order
    (or one *gm_answer*); *baseline*: answers for a second run whose totals
    are subtracted (``moved``: what the takes added to the totals the order,
    the comparison or the check read). The refusal names nothing, so it is
    attributed by removal from ``burst.TEMPLATES``."""
    from afterworlds.models.rpg import ReactionCoverage
    from afterworlds.pipeline.rpg import burst
    from tests.pipeline.rpg import test_shared_damage as shared
    from tests.pipeline.rpg.test_burst_of_ingenuity import CLIMB
    from tests.pipeline.rpg.test_encounters import _fight, _join, _start

    fighter = shared._fighter()
    sphinx = _creature({"creature": case["holder"], "hp": 24, **case.get("sphinx", {})})
    second = (
        (_creature({"creature": case["holder"], "hp": 24, **case["second"]}),)
        if "second" in case
        else ()
    )
    wolf = shared._mob("animals.wolf", hp=40)
    wolf2 = shared._mob("animals.wolf", hp=40)
    dragon = _wyrmling()
    route = case["route"]
    named: tuple[Any, ...]
    sheet: TurnCharacter = fighter
    # Initiative: ``start_encounter`` with the sphinx a combatant
    # (``own_initiative``) or the Fighter and the wolf beside it.
    document = (
        TurnCoordination()
        if route.endswith("initiative") or route in ("contest", "death_save")
        else None
    )
    if route.endswith("join"):
        # A fight under way; the sphinx in it (``join``) or arriving.
        fighting = [(fighter, 20)] + ([(sphinx, 15)] if route == "join" else [])
        document = _fight(*fighting)
        if case.get("fight_spent"):
            document, _ = coordination_state.react(
                document,
                SubjectReference(kind="creature", subject_id=sphinx.subject_id),
            )
    if route == "fight_check":
        # The climb on the Fighter's own encounter turn, the sphinx in the
        # fight after it.
        document, _ = coordination_state.apply_edge(
            _fight((fighter, 20), (sphinx, 15), (wolf, 10)),
            "begin",
            SubjectReference(kind="character", subject_id=fighter.subject_id),
            begun_this_turn=False,
        )
    rollers = {"fighter": fighter, "wolf": wolf, "wolf2": wolf2}
    if route in ("check", "fight_check"):
        # In the fight, the wolf is a combatant the Turn reads.
        proposal, named = CLIMB, ((wolf,) if route == "fight_check" else ())
    elif route == "own_initiative":
        proposal, named = _start([fighter, sphinx]), (sphinx,)
    elif route == "initiative":
        proposal, named = _start([fighter, wolf]), (wolf,)
    elif route == "pack_initiative":
        proposal, named = _start([fighter, wolf, wolf2]), (wolf, wolf2)
    elif route == "join":
        proposal, named = _join([wolf], [fighter, sphinx, wolf]), (wolf, sphinx)
    elif route == "own_join":
        proposal, named = _join([sphinx], [fighter, sphinx]), (sphinx,)
    elif route == "contest":
        from tests.pipeline.rpg.test_contests import APE, _contest, _wizard
        from tests.pipeline.rpg.test_contests import _creature as s1_creature

        sheet, ape = _wizard(), s1_creature(APE)
        rollers = {"wizard": sheet, "ape": ape}
        proposal, named = _contest(sheet, ape), (ape,)
    elif route == "attack":
        proposal, named = shared._swing(wolf), (wolf,)
    elif route == "death_save":
        # The Fighter dying at its own turn's start (its death save).
        sheet = _dying(fighter)
        proposal, named = _edge(sheet), ()
    elif route == "initiative_check":
        # The ``initiative`` operation alone (a Dexterity check, no order set).
        proposal = RollProposal(
            check_label="Initiative",
            subsystem_tag="check",
            visibility=RollVisibility.SHOWN,
            operation="initiative",
        )
        named = ()
    elif route == "first_aid":
        # The Fighter's first aid (``stabilize``, a Medicine check) on a dying wolf.
        from tests.pipeline.rpg.test_actor_turns import _dying as dying_creature

        patient = dying_creature()
        proposal = RollProposal(
            check_label="First aid",
            subsystem_tag="help",
            visibility=RollVisibility.SHOWN,
            operation="stabilize",
            subject=_ref(patient),
        )
        named = (patient,)
    else:
        victim = sphinx if route == "own_save" else wolf
        proposal, named = _breath(dragon, victim), (dragon, victim)
    if case.get("stated") == "named":
        proposal = shared._stating(proposal, sphinx, *second)
    elif case.get("stated") == "empty":
        proposal = shared._stating(proposal)
    if "cover" in case:
        cover = ReactionCoverage.model_validate(
            {
                "holder": _ref(sphinx),
                "rollers": [_ref(rollers[r]) for r in case["cover"]],
            }
        )
        proposal = proposal.model_copy(update={"reaction_coverage": (cover,)})
    stored = (() if route.startswith("own_") else (sphinx,)) + second
    answers = case.get("answers", [case["gm_answer"]] if "gm_answer" in case else [])
    if route == "familiar_check":
        # The Sojourner's own familiar in the sphinx's form (Pact of the
        # Chain), present and named in range: the choice is theirs.
        from afterworlds.models.dnd5e_state import CreaturePresence
        from tests.pipeline.rpg.test_burst_of_ingenuity import _familiar

        sphinx = _familiar(fighter, CreaturePresence.PRESENT)
        proposal, named, stored = shared._stating(CLIMB, sphinx), (), (sphinx,)
    proposals = [proposal]
    if case.get("then_begin"):
        # The same Turn then begins the sphinx's own turn (*then_begin*),
        # after ending the Fighter's where one is under way.
        if route == "fight_check":
            ending = _edge(fighter).model_copy(
                update={"operation": "end_turn", "check_label": "end_turn"}
            )
            proposals.append(ending)
        proposals.append(_edge(sphinx))

    def run() -> dict[str, Any]:
        # Production wiring (a sequence service: sequences on) unless the case
        # probes the sequences-off hold; *gm_answer*: the GameMaster's answer.
        if case.get("sequences", True):
            playing = proposals if not removed else uncovered
            out = _choosing(sheet, playing, named, stored, document, answers)
            if "baseline" in case:
                plain = _choosing(
                    sheet, playing, named, stored, document, case["baseline"]
                )
                out["moved"] = sum(
                    a - b
                    for got, base in zip(out["totals"], plain["totals"], strict=True)
                    for a, b in zip(got, base, strict=True)
                )
            return out
        dice = shared._play(
            fighter, [proposal], *named, stored=stored, document=document
        )
        return {"rolled": dice.roll.called}

    # Under removal the GameMaster would state no range for a holder the
    # story no longer has (a coverage claim for one is refused).
    removed = False
    uncovered = [p.model_copy(update={"reaction_coverage": None}) for p in proposals]

    @contextmanager
    def without() -> Iterator[None]:
        nonlocal removed
        removed = True
        try:
            with patch.object(burst, "TEMPLATES", frozenset()):
                yield
        finally:
            removed = False

    return _attributed(run, without, "Burst of Ingenuity")


def _weapon_attack(case: dict[str, Any]) -> dict[str, Any]:
    """*weapon*: the wielded weapon's record (a Club by default); *ability*:
    the attack's stated ability (a Finesse weapon needs one);
    *target_is_enemy*: the GameMaster's statement. The target is a creature
    or (``cls``) another character. *two_handed*: a Versatile weapon held in
    both hands; *extra*: Light's (or Nick's) extra attack with the weapon,
    *other_hand* holding the first; *faces*: the damage dice's faces (4)."""
    target = _subject(case["target"])
    key = case.get("weapon", "equipment.weapons.club")
    # *ammunition*: a shot at normal range with it (a Ranged weapon).
    ammo = case.get("ammunition")
    other = case.get("other_hand")
    keys = [key, *([ammo] if ammo else []), *([other] if other else [])]
    attacker = (
        _character({**case["attacker_subject"], "items": keys})
        if "attacker_subject" in case
        else _attacker(*(_wielded(k) for k in keys))
    )
    weapon = next(i for i in attacker.items if i.record_key == key)
    facts = {
        k: case[k]
        for k in ("ability", "target_is_enemy", "two_handed", "extra")
        if k in case
    }
    if other:
        held = next(i for i in attacker.items if i.record_key == other)
        facts["hands"] = hands_for(held, weapon)
    if ammo:
        facts |= {
            "range": "within_normal_range",
            "hostiles_within_5_feet": (),
            "ammunition_item_id": next(
                i.item_id for i in attacker.items if i.record_key == ammo
            ),
        }
    # *selection*: further selection facts as stated (a thrown shot's band).
    facts |= case.get("selection", {})
    if "attacker_conditions" in case:  # e.g. an Invisible attacker
        conditions = _conditions({"conditions": case["attacker_conditions"]})
        attacker = _with_state(attacker, conditions=conditions)
    faces = tuple(case.get("faces", (4,)))
    d20 = case.get("d20", 19)  # the attack roll's face
    proposal = _proposal(target, weapon, **facts)
    dice: Any = _dice((d20,), faces)
    if "gm_answer" in case:  # the GameMaster answers a post-hit Reaction
        dice = _Reacting(dice, case["gm_answer"])
    if "reaction" in case:
        # The target's Reaction recorded taken in the attacker's encounter
        # turn (``this_turn``), an ``earlier_turn``, or a record stored before
        # ``taken_in_turn`` (``unrecorded_turn``): the Turn's coordination.
        record = D20RulesSystemAdapter().resolve_roll(
            proposal,
            attacker,
            None,
            dice,
            gm_cheating=False,
            subjects={_key(target): target},
            coordination=_reaction_spent(attacker, target, case["reaction"]),
        )
    else:
        record = _run(attacker, target, proposal, dice)
    provenance = json.loads(record.modifiers_json)
    outcome = (provenance.get("damage") or {}).get("outcome")
    out = {
        "provenance": provenance,
        "effects": [(e.target, e.subject_kind) for e in record.sheet_effects],
        "changed": outcome not in _PLAIN,
    }
    if isinstance(dice, _Reacting):
        # What the GameMaster was asked (nothing: the Reaction never offered)
        # and the attack's outcome after the answer. A miss rolls no damage,
        # so here only a question asked is the Reaction's change.
        out |= {
            "asked": dice.asked,
            "outcome": record.outcome,
            "changed": bool(dice.asked),
        }
    return out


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


def _save_effect_on_creature(case: dict[str, Any]) -> dict[str, Any]:
    """*source*'s save-effect *entry* (one affecting each enemy in its area)
    on the creature *target*, named its enemy there, which succeeds (a
    natural 20). *source_spent*: the source's usage counters (``_creature``'s
    *spent*), e.g. its breath's Recharge, charged."""
    from afterworlds.models.rpg import CreatureSaveEffectSelection

    source = _creature(
        {
            "creature": case["source"],
            "hp": 100,
            **({"spent": case["source_spent"]} if "source_spent" in case else {}),
        }
    )
    target = _creature(case["target"])
    # *cohort* false: an entry affecting every creature in its area (a
    # line), whose selection names its targets only.
    cohort = {"enemies_in_area": (_ref(target),)} if case.get("cohort", True) else {}
    proposal = RollProposal(
        check_label=case["entry"],
        subsystem_tag="save_effect",
        visibility=RollVisibility.SHOWN,
        operation="creature_save_effect",
        creature_save_effect=CreatureSaveEffectSelection(
            source=_ref(source),
            entry=case["entry"],
            targets=(_ref(target),),
            **cohort,
        ),
    )
    record = D20RulesSystemAdapter().resolve_roll(
        proposal,
        _attacker(),
        None,
        _edge_dice([20]),
        False,
        {_key(source): source, _key(target): target},
    )
    [result] = json.loads(record.modifiers_json)["targets"]
    return {"target": result}


def _creature_save(case: dict[str, Any]) -> dict[str, Any]:
    return _save(case)


def _condition(case: dict[str, Any]) -> dict[str, Any]:
    """Whether *condition* lands on the subject, at the seam every route that
    applies one asks (``defense.condition_immune``)."""
    immune = defense.condition_immune(
        _subject(case["subject"]), ConditionKind(case["condition"])
    )
    return {"immune": immune, "changed": immune}


def _orc_multiattack(case: dict[str, Any]) -> dict[str, Any]:
    """A Brown Bear's Multiattack (Bite, then Claw) in one Turn on an Orc
    party member at *hp* who is not the acting character, so the route
    cannot ask its player (the runtime peer's ``_bear_on``, service pass)."""
    from tests.pipeline.rpg.test_m1_playability import _bear_on, _orc_ally

    dice = _bear_on(_orc_ally(case["hp"]))
    return {"rolls": len(dice.roll.call_args_list)}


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


#: The turn instance an ``end_turn`` probe ends (a bystander wolf's turn).
_ENDING = 9


def _end_turn(case: dict[str, Any]) -> dict[str, Any]:
    """A wolf's turn (instance ``_ENDING``) ends through the adapter, with
    *subject* read by the Turn: any turn's end is when an end-of-turn trait of
    a bystander is judged. The record's modifiers and the creatures it brings
    into play are what the code did."""
    subject = _subject(case["subject"])
    wolf = _creature({"creature": "animals.wolf", "hp": 11})
    proposal = RollProposal(
        check_label="end_turn",
        subsystem_tag="turn",
        visibility=RollVisibility.SHOWN,
        operation="end_turn",
        subject=_ref(wolf),
    )
    document = TurnCoordination(
        active=ActiveTurn(subject=mastery.reference(wolf), instance=_ENDING),
        next_instance=_ENDING + 1,
    )
    subjects = {_key(s): s for s in (wolf, subject)}
    adapter_ = D20RulesSystemAdapter()
    adapter_.require_supported(proposal, _attacker(), subjects, document)
    record = adapter_.resolve_roll(
        proposal, _attacker(), None, None, False, subjects, document  # type: ignore[arg-type]
    )
    return {
        "modifiers": json.loads(record.modifiers_json),
        "created": [c.subject.kind for c in record.created],
        "changed": bool(record.created),
    }


def _aura_route(case: dict[str, Any]) -> dict[str, Any]:
    """A save another creature's aura could change, through the service's
    own discovery and aura check (``RpgAdjudicationPassService``) with
    *holder* among the story's characters and named in range (or not). The
    save is *saver*'s: a dying character's ``begin_turn`` death save, a
    creature's own ``begin_turn``, or the zero-HP save a wolf's bite brings
    (Relentless Rage, Undead Fortitude), or a condition another creature's
    hit applies (*struck_by*: its attacker, entry and further selection
    facts; a Sprite's Enchanting Bow charms with no save). Rolled means no
    aura question. The delivered records show what was executed: an Aura of
    Protection bonus on the save, and the conditions applied (*rider*: see
    ``_rider``). *answer*: the saver's player's answer to a question (a
    Relentless Rage save is offered, never made for the player)."""
    holder = _character(case["holder"])
    in_range = (_ref(holder),) if case["in_range"] else ()
    saver = case["saver"]
    wizard = _character({"cls": "classes.wizard", "level": 3, "species": "human"})
    if saver.get("bitten") or "struck_by" in saver:
        strike = saver.get("struck_by", {})
        wolf = _creature({"creature": strike.get("attacker", "animals.wolf"), "hp": 11})
        target = _subject(
            {k: v for k, v in saver.items() if k not in ("bitten", "struck_by")}
        )
        sheet = target if isinstance(target, TurnCharacter) else wizard
        proposal = _bite(
            wolf, target, auras_in_range=in_range, **strike.get("selection", {})
        )
        if "entry" in strike:
            assert proposal.creature_attack is not None
            proposal = proposal.model_copy(
                update={
                    "creature_attack": proposal.creature_attack.model_copy(
                        update={"entry": strike["entry"]}
                    )
                }
            )
        call = (sheet, proposal, [holder])
        kw: dict[str, Any] = {"subjects": (wolf, target)}
        if isinstance(target, TurnCharacter) and retaliation.holds(target):
            # On the wolf's encounter turn with the Reaction already spent,
            # Retaliation cannot answer, so the bite reaches the aura check.
            me, it = mastery.reference(target), mastery.reference(wolf)
            order = tuple(
                InitiativeEntry(subject=s, total=t) for s, t in ((it, 20), (me, 10))
            )
            document = TurnCoordination(
                encounter=Encounter(encounter_id=uuid4(), order=order)
            )
            document, _ = coordination_state.apply_edge(
                document, "begin", it, begun_this_turn=False
            )
            kw["document"], _ = coordination_state.take_reaction(document, me)
    elif "creature" in saver:
        target = _creature(saver)
        call = (wizard, _edge(target, auras_in_range=in_range), [holder])
        kw = {"document": TurnCoordination(), "subjects": (target,)}
    else:
        target = _dying(_character(saver))
        call = (target, _edge(target, auras_in_range=in_range), [holder])
        kw = {"document": TurnCoordination(), "subjects": (target,)}
    with _answering_turn(case.get("answer")):
        result, dice = _turn(*call, **kw)  # an aura question refuses here
    effects = [e for p in result.proposals for e in p.sheet_effects]
    records = [json.loads(p.modifiers_json) for p in result.proposals]
    out = {
        "rolled": dice.roll.called,
        "changed": False,
        **_rider(case, effects, records),
    }
    return _with_aura(out, records)


@contextmanager
def _answering_turn(answer: str | None) -> Iterator[None]:
    """``_turn``'s dice answering every question with *answer* (``decide``
    is looked up on the type); ``None``: as ``_turn`` builds them, asking
    nothing."""
    if answer is None:
        yield
        return
    plain = discovery._death_dice

    class _Deciding(MagicMock):
        def decide(self, _request: Any) -> str:
            return str(answer)

    def deciding() -> MagicMock:
        dice = _Deciding()
        dice.roll.side_effect = plain().roll.side_effect
        return dice

    with patch.object(discovery, "_death_dice", deciding):
        yield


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


def _escape_check(case: dict[str, Any]) -> dict[str, Any]:
    """The character's check to escape a grapple (#231 M2), as
    ``grapple_ops`` prepares it: the contest check on the escape."""
    character = _character(case["subject"])
    assert character.index is not None
    return _prepared_check(
        checks.contest_check(
            character,
            AbilityScore(case["ability"]),
            None,
            certify(Operation.ESCAPE_GRAPPLE, character.index),
            Operation.ESCAPE_GRAPPLE,
        )
    )


class _Faces:
    """Backend dice showing *face* on every die; no decision source."""

    def __init__(self, face: int) -> None:
        self.face = face

    def roll(self, expression: str) -> Any:
        from afterworlds.models.rpg import DiceResult

        return DiceResult(
            expression=expression, raw_rolls=(self.face,), chosen=self.face
        )


def _rolled_check(case: dict[str, Any]) -> dict[str, Any]:
    """The character's own ability check resolved through the adapter on a
    d20 showing *face* (1 by default: it fails), so what follows the die (a
    failed check's offer) is observed, not only the preparation."""
    proposal = _op(
        "difficulty_check",
        ability=case["ability"],
        skill=case.get("skill"),
        difficulty="easy",
    )
    record = D20RulesSystemAdapter().resolve_roll(
        proposal,
        _character(case["subject"]),
        None,
        _Faces(case.get("face", 1)),
        gm_cheating=False,
    )
    modifiers = json.loads(record.modifiers_json)
    modifiers.pop("certificate", None)
    return {"outcome": record.outcome, "modifiers": modifiers}


def _initiative(case: dict[str, Any]) -> dict[str, Any]:
    """The character's Initiative roll as an encounter starts, with the
    authorities it relied on (an executed contributor that adds a bonus,
    such as Alert's Proficiency Bonus, is named there)."""
    character = _character(case["subject"])
    assert character.index is not None
    certificate = certify(Operation.INITIATIVE, character.index)
    prepared = checks.initiative_check(character, certificate)
    return {**_prepared_check(prepared), "authorities": sorted(prepared.authorities)}


def _fall(case: dict[str, Any]) -> dict[str, Any]:
    """A rolled 20-foot fall (2d6 for 7) landing on the character.
    *encounter*: whether it falls in a tracked encounter (``None``: no
    reader); *answer*: the player's answer to a fall question. The checks
    the Turn runs before the fall's die (``falls.fall_preflight``,
    ``falls.slow_fall_ready``; #231 M1) run first, as the move's dice do.
    *encounter_read*: the Turn's read of the stored encounter it commits
    against (``in_order``: the mover in its Initiative order; ``spent``: its
    Reaction already taken), handed to both checks as the Turn does."""
    fall = FallRoll(
        depth_ft=20,
        expression="2d6",
        raw_rolls=(3, 4),
        total=7,
        prone=True,
        encounter=case.get("encounter"),
    )
    mover = _character(case["subject"])
    document: TurnCoordination | None = None
    read = case.get("encounter_read")
    if read is not None:
        me = mastery.reference(mover)
        other = mastery.reference(_creature({"creature": "animals.wolf", "hp": 11}))
        order = (InitiativeEntry(subject=me if read["in_order"] else other, total=9),)
        document = TurnCoordination(
            encounter=Encounter(encounter_id=uuid4(), order=order)
        )
        if read.get("spent"):
            document, _ = coordination_state.take_reaction(document, me)
    falls.fall_preflight(mover, fall.depth_ft, fall.expression, prone=fall.prone)
    falls.slow_fall_ready(
        mover,
        fall.expression,
        fall.encounter,
        None if read is None else (lambda: (document, ())),
    )
    dice = _Answering(None, case["answer"]) if "answer" in case else None
    record, _ = falls.fall_record(
        fall,
        mover,
        gm_cheating=False,
        dice=dice,  # type: ignore[arg-type]
        coordination=document,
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


def _shared_damage(case: dict[str, Any]) -> dict[str, Any]:
    """Bound or Confer Fire Resistance (``prose_holds.check_shared_damage``)
    through the adjudication service, the *holder* stored in the story and
    not named by the Turn (``test_shared_damage._play``). *route*:
    ``weapon_attack`` (a Fighter 1's Greatclub, Bludgeoning),
    ``creature_attack`` (a wolf's Bite, Piercing; *fire*: a nightmare's
    Hooves, Fire) or ``creature_save_effect`` (a wyrmling's Acid Breath);
    *on_holder*: the damage is the holder's own; *stated*: ``named`` (the
    GameMaster names the holder in ``auras_in_range``), ``empty`` or absent
    (unstated). The refusal names nothing (its detail reaches the player),
    so it is attributed by removal: the same Turn without the holder's
    ``SHARED_DAMAGE`` entry must roll, or the refusal is someone else's.

    *contributor* (#231 M1, m1-reactac): the guardian holds two, Bound and
    Protection (``hit_reactions.BYSTANDER``, an attack roll's hit on the
    wearer), and the service finds a stored guardian only through the
    ``SHARED_DAMAGE`` table, so removing Bound's entry silences both.
    ``bound`` (the default) therefore probes Bound with Protection's entry
    absent; ``protection`` probes Protection with Bound's check passed over
    (its table kept, so the guardian is still found) and attributes by
    removing Protection's entry; ``both`` runs them as they stand, the
    refusal unattributed. *holder_conditions*: the holder's."""
    from afterworlds.pipeline.rpg import hit_reactions
    from tests.pipeline.rpg import test_shared_damage as shared

    template = case["holder"]
    contributor = case.get("contributor", "bound")
    fighter = shared._fighter()
    holder = shared._mob(template, hp=60, conditions=case.get("holder_conditions", ()))
    wolf = shared._mob("animals.wolf", hp=40)
    on_holder = bool(case.get("on_holder"))
    proposal: RollProposal
    if case["route"] == "weapon_attack":
        victim = holder if on_holder else wolf
        proposal, named = shared._swing(victim), (victim,)
    elif case["route"] == "creature_attack":
        attacker = shared._nightmare() if case.get("fire") else wolf
        victim = holder if on_holder else fighter
        proposal = (
            shared._hooves(attacker, victim)
            if case.get("fire")
            else _bite(attacker, victim)
        )
        named = (attacker, *((victim,) if on_holder else ()))
    else:
        dragon = _wyrmling()
        victim = holder if on_holder else wolf
        proposal, named = _breath(dragon, victim), (dragon, victim)
    if case.get("stated") == "named":
        proposal = shared._stating(proposal, holder)
    elif case.get("stated") == "empty":
        proposal = shared._stating(proposal)
    stored = () if on_holder else (holder,)

    def play() -> dict[str, Any]:
        dice = shared._play(fighter, [proposal], *named, stored=stored)
        return {"rolled": dice.roll.called, "changed": False}

    if contributor == "both":
        return play()
    if contributor == "protection":
        # Emptied by a bypass, no refusal is left to attribute.
        label = getattr(hit_reactions.BYSTANDER.get(template), "entry", template)

        @contextmanager
        def unprotected() -> Iterator[None]:
            others = {k: v for k, v in hit_reactions.BYSTANDER.items() if k != template}
            with patch.object(hit_reactions, "BYSTANDER", others):
                yield

        with patch.object(prose_holds, "check_shared_damage", lambda *_: None):
            return _attributed(play, unprotected, label)
    others = {k: v for k, v in hit_reactions.BYSTANDER.items() if k != template}
    with patch.object(hit_reactions, "BYSTANDER", others):
        try:
            return play()
        except AdjudicationRefusal as refusal:
            entry = prose_holds.SHARED_DAMAGE.pop(template)
            try:
                play()
            except AdjudicationRefusal:
                raise refusal from None
            finally:
                prose_holds.SHARED_DAMAGE[template] = entry
            raise AdjudicationRefusal(
                refusal.kind,
                f"{refusal.detail} [attributed to {entry[0]} by removal: without "
                "its entry the same Turn rolls]",
            ) from refusal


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
    "save_effect_on_creature": _save_effect_on_creature,
    "creature_save": _creature_save,
    "condition": _condition,
    "orc_multiattack": _orc_multiattack,
    "begin_turn": _begin_turn,
    "end_turn": _end_turn,
    "aura_route": _aura_route,
    "roster_begin_turn": _roster_begin_turn,
    "aura_check": _aura_check,
    "shared_damage": _shared_damage,
    "check": _check,
    "escape_check": _escape_check,
    "rolled_check": _rolled_check,
    "initiative": _initiative,
    "fall": _fall,
    "reroll": _reroll,
    "hit_reaction_seam": _hit_reaction_seam,
    "opportunity": _opportunity,
    "burst": _burst,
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


def test_bypassing_the_open_increase_guard_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unguarded, the Bite on a holder whose Boon increase is unrecorded plays
    on the unraised score; the recorded and the no-score cases are unmoved.
    The Bite's most (14) takes Resistance in Dim Light (7) and cannot reach
    the stored maximum, so the maximum's guard (its own import of the
    refusal, left in place) holds neither it nor anything else here: [9]
    stays held, and its own control is the open-maximum one below."""
    monkeypatch.setattr(open_increases, "refuse_open_increase", lambda *_: None)
    [problem] = compare("night_spirit")
    assert problem.startswith(
        "night_spirit[7] applicable creature_attack: expected refused_naming, "
        "observed executed"
    ), problem


def test_bypassing_the_open_maximum_guard_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unguarded, damage whose most reaches the stored maximum plays while the
    Boon's increase, which may raise that maximum, is unrecorded; the bounded,
    recorded and attack cases are unmoved."""
    monkeypatch.setattr(open_maximum, "before_damage", lambda *_: None)
    [problem] = compare("night_spirit")
    assert problem.startswith(
        "night_spirit[9] applicable damage: expected refused_naming, "
        "observed executed"
    ), problem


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
    aura went unread: with the switch bypassed (C25: ``auras.active``, and
    the bystander check's), the bonus is wrongly added and reported."""
    monkeypatch.setattr(bystanders, "settled_incapacitated", lambda _s: False)
    monkeypatch.setattr(auras, "active", lambda _h: True)
    [problem] = compare("aura_of_protection")
    assert problem.startswith(
        "aura_of_protection[2] inapplicable death_save: expected silent, observed "
        "executed"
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


def test_dropping_aura_of_devotion_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Aura of Devotion isolated (m1-playtest-combat, rebound to C25): with it
    dropped from every list that reads it, including its typed Immunity
    (``auras.IMMUNITY``), the holder's Charmed save, the Sprite's no-save
    charm on the holder and on an ally in the aura all land (omissions)."""
    aura = "classes.paladin.oath_of_devotion.aura_of_devotion"
    monkeypatch.delitem(saves.SAVE_CONTRIBUTORS, aura)
    monkeypatch.delitem(defense.CONDITION_IMMUNITY_FEATURES, aura)
    monkeypatch.delitem(bystanders.IMMUNITY_AURAS, aura)
    monkeypatch.delitem(auras.IMMUNITY, aura)
    problems = compare("aura_of_devotion")
    assert len(problems) == 3, problems
    assert _omitted(problems, "aura_of_devotion[0] applicable save")
    assert _omitted(problems, "aura_of_devotion[3] applicable creature_attack")
    assert _omitted(problems, "aura_of_devotion[5] applicable aura_route")


def test_emptying_the_fixed_increases_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no capstone listed (``grants.FIXED_INCREASES``), a Monk 20's
    Initiative and Dexterity check and a Barbarian 20's Constitution save read
    the base score silently: each is an omission. The Strength check stays
    masked by Indomitable Might, unchanged."""
    monkeypatch.setattr(grants, "FIXED_INCREASES", {})
    body = compare("body_and_mind")
    assert len(body) == 2, body
    assert _omitted(body, "body_and_mind[0] applicable initiative")
    assert _omitted(body, "body_and_mind[1] applicable check")
    [primal] = compare("primal_champion")
    assert _omitted([primal], "primal_champion[0] applicable save")


def test_bypassing_the_aura_bonus_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """With no Aura of Protection bonus (C25 ``auras.save_bonus``), the
    holder's own save, an ally's death save, a GameMaster-named ally's save,
    a Ghoul Claw save, a Relentless Rage save and both Zombies' Undead
    Fortitude saves roll without it: every one an omission."""
    monkeypatch.setattr(auras, "save_bonus", lambda _s: None)
    expected = {
        "aura_of_protection": (
            "[0] applicable save",
            "[3] applicable aura_route",
            "[6] applicable aura_route",
            "[7] applicable creature_attack",
        ),
        "relentless_rage": ("[1] applicable aura_route",),
        "undead_fortitude": ("[4] applicable aura_route", "[5] applicable aura_route"),
    }
    for row, wheres in expected.items():
        problems = compare(row)
        assert len(problems) == len(wheres), problems
        for where in wheres:
            assert _omitted(problems, f"{row}{where}"), problems


def test_bypassing_the_typed_immunities_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no typed Immunity (C25 ``auras.immune``), Courage's Frightened,
    Devotion's Charmed and Mindless Rage's both land, on a failed save, on a
    no-save hit and on an ally in the aura: every one an omission."""
    monkeypatch.setattr(auras, "immune", lambda *_: False)
    expected = {
        "aura_of_courage": (
            "[0] applicable save",
            "[2] applicable creature_attack",
            "[4] applicable aura_route",
        ),
        "aura_of_devotion": (
            "[0] applicable save",
            "[3] applicable creature_attack",
            "[5] applicable aura_route",
        ),
        "mindless_rage": ("[0] applicable save", "[2] applicable creature_attack"),
    }
    for row, wheres in expected.items():
        problems = compare(row)
        assert len(problems) == len(wheres), problems
        for where in wheres:
            assert _omitted(problems, f"{row}{where}"), problems


def test_untyping_the_auras_restores_the_refusals_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Executed only because C25 types them: with the shapes unread
    (``auras.typed``), every executed aura case refuses again, before any
    die, naming the aura (the C24 behaviour), so execution is not read off
    a fixture that merely stops refusing."""
    monkeypatch.setattr(auras, "typed", lambda *_: False)
    for row, executed in {
        "aura_of_protection": (0, 3, 6, 7),
        "aura_of_courage": (0, 2, 4),
        "aura_of_devotion": (0, 3, 5),
        "mindless_rage": (0, 2),
        "relentless_rage": (1,),
        "undead_fortitude": (4, 5),
    }.items():
        problems = compare(row)
        for i in executed:
            assert any(
                p.startswith(f"{row}[{i}] applicable")
                and "expected executed, observed refused_naming" in p
                for p in problems
            ), problems


def test_bypassing_loathsome_limbs_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the C26 typed trait unread (``troll_limbs.severance``, as under a
    binding that does not type it), the C25 hold re-arms by name before any
    die on every Slashing case, and no turn's end severs (an omission). With
    the hold also bypassed, Slashing rolls untallied: each an omission."""
    from afterworlds.pipeline.rpg import troll_limbs

    monkeypatch.setattr(troll_limbs, "severance", lambda _s: None)
    problems = compare("loathsome_limbs")
    for i in (0, 2, 3, 6, 7):  # the C25 holds, each by name
        assert any(
            p.startswith(f"loathsome_limbs[{i}] applicable")
            and "expected executed, observed refused_naming" in p
            for p in problems
        ), problems
    assert _omitted(problems, "loathsome_limbs[4] applicable creature_damage")
    assert _omitted(problems, "loathsome_limbs[8] applicable end_turn")
    monkeypatch.setattr(prose_holds, "refuse_limbs", lambda *_: None)
    problems = compare("loathsome_limbs")
    for where in ("[0] applicable creature_damage", "[2] applicable weapon_attack"):
        assert _omitted(problems, f"loathsome_limbs{where}"), problems


def test_bypassing_the_fighting_styles_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the C26 Fighting Style reader bypassed where play calls it (the
    attack and Armor Class modules import it by name), every legally held
    style plays without its clause: each an omission. The Wizard's illegal
    Archery pick, which the reader refuses, then plays plain too (reported)."""
    monkeypatch.setattr(attacks, "fighting_style", lambda *_: None)
    monkeypatch.setattr(defense, "fighting_style", lambda *_: None)
    expected = {
        "archery": (
            "[2] applicable weapon_attack",
            "[4] applicable weapon_attack",  # Paladin 2 (m1-ac)
            "[5] applicable weapon_attack",  # Ranger 2 (m1-ac)
        ),
        "defense": (
            "[0] applicable weapon_attack",
            "[2] applicable weapon_attack",  # through an ASI (m1-ac)
        ),
        "great_weapon_fighting": (
            "[0] applicable weapon_attack",
            "[1] applicable weapon_attack",
        ),
        "two_weapon_fighting": ("[0] applicable weapon_attack",),
    }
    for row, wheres in expected.items():
        problems = compare(row)
        for where in wheres:
            assert _omitted(problems, f"{row}{where}"), problems
    assert _omitted(compare("archery"), "archery[0] applicable weapon_attack")


def test_bypassing_the_exhaustion_reduction_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With Exhaustion's reduction unread where each route reads it (the
    attack, check and save modules import it by name; death saves read the
    save module's), every exhausted D20 Test rolls plain: each an omission.
    The level-6 refusal is the reader's own, so it goes too (reported)."""
    for module in (attacks, checks, saves):
        monkeypatch.setattr(module, "d20_reduction", lambda *_: 0)
    problems = compare("exhaustion_d20")
    assert len(problems) == 7, problems
    for where in (
        "[0] applicable check",
        "[2] applicable save",
        "[3] applicable initiative",
        "[4] applicable death_save",
        "[5] applicable weapon_attack",
        "[7] applicable creature_save",
    ):
        assert _omitted(problems, f"exhaustion_d20{where}"), problems
    assert any(p.startswith("exhaustion_d20[8] applicable save") for p in problems)


def test_bypassing_shared_damage_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bound and Confer Fire Resistance (m1-playtest-bystanders): without the
    check, damage the GameMaster says a holder covers, or does not state,
    rolls unchanged on every route (omissions). The Bound probe keeps the
    guardian's Protection out (``_shared_damage``, m1-reactac), so the
    attack-roll cases still measure Bound rather than the Reaction that now
    also refuses them."""
    monkeypatch.setattr(prose_holds, "check_shared_damage", lambda *_: None)
    problems = compare("damage_side_effects")
    for i in (4, 5, 6, 7, 10, 11):
        assert _omitted(
            problems, f"damage_side_effects[{i}] applicable shared_damage"
        ), problems


def test_bypassing_superior_defense_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An eligible Monk 18's turn start, unguarded, plays without the option
    (classes.md:5173): the wrong turn the guard stops (omissions)."""
    monkeypatch.setattr(adapter, "refuse_superior_defense", lambda *_: None)
    problems = compare("superior_defense")
    for i in (0, 1, 2):
        assert _omitted(
            problems, f"superior_defense[{i}] applicable begin_turn"
        ), problems


def test_dropping_studied_attacks_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """The attack refusal names every contributor: with Studied Attacks
    dropped, a Champion 13's attack no longer names it, reported. Since #231
    M2 executes Improved Critical, nothing else refuses that attack: it rolls
    unasked, an omission (before, Improved Critical still refused it)."""
    monkeypatch.setattr(
        attacks,
        "ATTACK_CONTRIBUTORS",
        attacks.ATTACK_CONTRIBUTORS - {"classes.fighter.studied_attacks"},
    )
    assert _omitted(
        compare("studied_attacks"), "studied_attacks[0] applicable weapon_attack"
    )


class _Unread:
    """Stands in for a typed fact class, so no fact is an instance of it: the
    binding's typing of that fact goes unread."""


def test_bypassing_legendary_resistance_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the save override unread (``saves`` imports it by name), both
    saves Legendary Resistance can answer roll plain: omissions. The save no
    die can fail is unchanged."""
    monkeypatch.setattr(saves, "CreatureSaveOverrideFact", _Unread)
    problems = compare("legendary_resistance")
    assert len(problems) == 2, problems
    for where in ("[0] applicable", "[2] applicable"):
        assert _omitted(problems, f"legendary_resistance{where}"), problems


def test_bypassing_the_conditional_defenses_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the typed conditional defenses unread on damage and conditions,
    the Half-Dragon takes Fire in full and the Familiar and the Archmage are
    Charmed: each an omission. The over-holds go too (reported as changed
    outcomes)."""
    monkeypatch.setattr(defense, "CreatureConditionalDefenseFact", _Unread)
    problems = compare("conditional_creature_defense")
    for i in (0, 4, 6):
        where = f"conditional_creature_defense[{i}] applicable"
        assert _omitted(problems, where), problems
    assert {p.split(":")[0].split()[0] for p in problems} == {
        f"conditional_creature_defense[{i}]" for i in (0, 4, 6, 8, 9)
    }, problems


def test_bypassing_the_protective_magic_guard_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the hit-Reaction holders emptied (as before the guard), a hit
    Shield could answer rolls plain on the Archmage and the Mage: each an
    omission. The cases where no Reaction is left are unchanged, and the
    conditional-defense mask (case 11) is reported as lifted."""
    monkeypatch.setattr(prose_holds, "HIT_REACTIONS", {})
    problems = compare("protective_magic")
    for where in ("[0] applicable", "[1] applicable"):
        assert _omitted(problems, f"protective_magic{where}"), problems
    assert not any(
        p.startswith(f"protective_magic[{i}]") for i in (3, 4, 5) for p in problems
    ), problems
    assert any(
        p.startswith(
            "conditional_creature_defense[11] inapplicable weapon_attack: "
            "expected refused_other, observed silent"
        )
        for p in compare("conditional_creature_defense")
    )


# ---------------------------------------------------------------------------
# m1-reactac: creature Reactions and Reaction economy (#231 M1 AC1)
# ---------------------------------------------------------------------------


def _case_templates(case: dict[str, Any]) -> set[str]:
    """The creature templates a case puts in the contributor's place: its
    target, subject or holder."""
    found = {case.get("holder")} | {
        spec.get("creature")
        for spec in (case.get("target"), case.get("subject"))
        if isinstance(spec, dict)
    }
    return {t for t in found if isinstance(t, str)}


def unprobed_members(row_id: str) -> list[str]:
    """Members of a grouped row (each scan hit it holds, placed in its stat
    block by the source alone, ``_stat_blocks``) with no applicable case
    placing that template in the contributor's role."""
    by_line = {key: t for t, lines in _stat_blocks().items() for key, _ in lines}
    members = {by_line[k] for k, v in catalogue()["hits"].items() if v == row_id}
    probed = {
        t
        for case in _rows()[row_id]["cases"]
        if case["role"] == "applicable"
        for t in _case_templates(case)
    }
    return sorted(members - probed)


@pytest.mark.parametrize(
    "row_id", sorted(k for k, r in _rows().items() if r.get("members_probed"))
)
def test_every_member_of_a_reaction_row_is_probed(row_id: str) -> None:
    """A grouped Reaction row witnesses each holder, not a representative:
    the membership comes from the source scan, so a holder no case reaches
    is visible (the Marilith and the Hydra included, through the
    creature_reaction_economy scan)."""
    assert unprobed_members(row_id) == []


def test_a_member_left_unprobed_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """Negative control: drop the Rust Monster's cases and the membership
    check names it."""
    row = dict(_rows()["creature_attack_reaction"])
    row["cases"] = [
        c
        for c in row["cases"]
        if "monsters.rust_monster.rust_monster" not in _case_templates(c)
    ]
    monkeypatch.setitem(_rows(), "creature_attack_reaction", row)
    assert unprobed_members("creature_attack_reaction") == [
        "monsters.rust_monster.rust_monster"
    ]


def _expected_only(row_id: str, omitted: set[int]) -> None:
    """Under a bypass: exactly the cases *omitted* differ, each reported as
    an omitted contributor; every other case (inapplicables included) is
    unchanged."""
    problems = compare(row_id)
    differing = {int(p.split("[", 1)[1].split("]", 1)[0]) for p in problems}
    assert differing == omitted, problems
    for i in omitted:
        assert _omitted(problems, f"{row_id}[{i}] applicable"), problems


def _indices(row_id: str, test: Callable[[dict[str, Any]], bool]) -> set[int]:
    return {i for i, c in enumerate(_rows()[row_id]["cases"]) if test(c)}


def test_bypassing_the_own_hit_reactions_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the targets' own Reactions unread (``hit_reactions.OWN``
    emptied), every hit a Parry, Riposte, Whirlwind of Sand, Redirect Attack,
    Reflexive Antennae or Deflect Missile could answer lands unasked: each an
    omission, the executed Parry cases included (the typed fact is still
    bound, so the name table's loss alone is caught). The sight masks,
    Protection and the inapplicables are unchanged. The Marilith's Parry on
    the reactive row goes the same way."""
    from afterworlds.pipeline.rpg import hit_reactions

    monkeypatch.setattr(hit_reactions, "OWN", {})
    own = _indices(
        "creature_attack_reaction",
        lambda c: c["role"] == "applicable"
        and c["kind"] in ("weapon_attack", "hit_reaction_seam"),
    )
    assert {0, 2, 3, 4, 5, 6, 7} <= own  # the seven Parry holders
    _expected_only("creature_attack_reaction", own)
    _expected_only(
        "reactive",
        _indices(
            "reactive",
            lambda c: c["role"] == "applicable" and c["kind"] == "weapon_attack",
        ),
    )


def test_bypassing_protection_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the bystander guardian unread (``hit_reactions.BYSTANDER``
    emptied), a hit on a possible wearer rolls, named or unstated: each an
    omission. Bound's own cases are unchanged."""
    from afterworlds.pipeline.rpg import hit_reactions

    monkeypatch.setattr(hit_reactions, "BYSTANDER", {})
    _expected_only(
        "creature_attack_reaction",
        _indices(
            "creature_attack_reaction",
            lambda c: c["role"] == "applicable"
            and c.get("contributor") == "protection",
        ),
    )
    assert compare("damage_side_effects") == []


def test_bypassing_reactive_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reactive is read twice: by name (``hit_reactions.EVERY_TURN``, which
    keeps a spent Marilith from being passed over) and from C27's typed
    allowance (``reactions.every_turn``, which renews it). With both unread,
    a Marilith spent on an earlier or unrecorded turn is passed over
    silently, its Ready's end goes unguarded, and its Parry is never asked:
    every applicable case an omission, the same-turn and ordinary cases
    unchanged. creature_attack_reaction is unchanged (an unspent Marilith)."""
    from afterworlds.pipeline.rpg import hit_reactions, reactions

    monkeypatch.setattr(hit_reactions, "EVERY_TURN", frozenset())
    monkeypatch.setattr(reactions, "every_turn", lambda *_a, **_k: False)
    _expected_only(
        "reactive", _indices("reactive", lambda c: c["role"] == "applicable")
    )
    assert compare("creature_attack_reaction") == []


def test_untyping_reactive_restores_the_holds(monkeypatch: pytest.MonkeyPatch) -> None:
    """With only the typed allowance unread (C27's ``reactions.every_turn``:
    as on a release without it), the name keeps every spent Marilith held
    rather than passed over: the renewals (the Opportunity Attack and Parry)
    and the kept Ready are reported refused, and nothing is silent."""
    from afterworlds.pipeline.rpg import reactions

    monkeypatch.setattr(reactions, "every_turn", lambda *_a, **_k: False)
    problems = compare("reactive")
    assert {int(p.split("[", 1)[1].split("]", 1)[0]) for p in problems} == {0, 2, 6}
    for i in (0, 2, 6):
        assert any(
            p.startswith(f"reactive[{i}] applicable")
            and "expected executed, observed refused_naming" in p
            for p in problems
        ), problems


def test_untyping_the_reaction_responses_restores_the_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With C27's typed responses unread (``reaction_choices.executable``
    returning nothing, as on a release without the families), every Parry
    and Burst take, decline or pause the comparison expects is reported
    refused by name before any die, never silent. The pre-die Parry hold
    returns too, so the hits Parry cannot turn (a total beyond the raised
    AC, a natural 20, a miss: cases 1, 34, 35) are reported as over-held.
    The retained holds and the other inapplicables are unchanged. Execution
    rests on the bound fact, and the comparison's expectation on the
    source, not on either."""
    from afterworlds.pipeline.rpg import reaction_choices

    monkeypatch.setattr(reaction_choices, "executable", lambda *_a, **_k: None)
    over_held = {"creature_attack_reaction": {1, 34, 35}}
    for row_id in ("creature_attack_reaction", "reactive", "burst_of_ingenuity"):
        executed = _indices(row_id, lambda c: c["expect"] == "executed")
        typed = {
            i
            for i in executed
            if _rows()[row_id]["cases"][i]["kind"] in ("weapon_attack", "burst")
        }
        assert typed, row_id
        held = over_held.get(row_id, set())
        problems = compare(row_id)
        assert {int(p.split("[", 1)[1].split("]", 1)[0]) for p in problems} == (
            typed | held
        ), problems
        for i in typed:
            assert any(
                p.startswith(f"{row_id}[{i}] applicable")
                and "expected executed, observed refused_naming" in p
                for p in problems
            ), problems
        for i in held:
            assert any(
                p.startswith(f"{row_id}[{i}] inapplicable")
                and "expected silent, observed refused_naming" in p
                for p in problems
            ), problems


def test_bypassing_reactive_heads_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With Reactive Heads unread (``reactions.EXTRA_OPPORTUNITY`` emptied), a
    spent Hydra is passed over silently again, the omission this batch first
    observed: each applicable case. The controls are unchanged, and so is
    the Marilith's Reactive."""
    from afterworlds.pipeline.rpg import reactions

    monkeypatch.setattr(reactions, "EXTRA_OPPORTUNITY", frozenset())
    _expected_only(
        "reactive_heads",
        _indices("reactive_heads", lambda c: c["role"] == "applicable"),
    )
    assert compare("reactive") == []


@pytest.mark.parametrize("passed_over", ["before_damage", "after_damage"])
def test_either_split_guard_alone_keeps_every_case(
    monkeypatch: pytest.MonkeyPatch, passed_over: str
) -> None:
    """The preflight and the resolution backstop each catch every case on
    their own (#231 M1): with either passed over, the comparison is
    unchanged, so the pair below must remove both to see the omission."""
    from afterworlds.pipeline.rpg import split

    monkeypatch.setattr(split, passed_over, lambda *_a, **_k: None)
    assert compare("split") == []


def test_bypassing_split_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """With ``split.before_damage`` and its backstop ``split.after_damage``
    passed over, damage that could Bloody the Ochre Jelly and the pudding's
    Lightning land (omissions). The jelly's Slashing lands on its Immunity,
    so it reads as the Immunity's change, not as silent: still reported. The
    Corrosive Form mask and the inapplicables stay."""
    from afterworlds.pipeline.rpg import split

    monkeypatch.setattr(split, "before_damage", lambda *_a, **_k: None)
    monkeypatch.setattr(split, "after_damage", lambda *_a, **_k: None)
    problems = compare("split")
    assert {int(p.split("[", 1)[1].split("]", 1)[0]) for p in problems} == {
        0,
        1,
        8,
    }, problems
    assert _omitted(problems, "split[0] applicable"), problems
    assert _omitted(problems, "split[8] applicable"), problems
    assert any(
        p.startswith("split[1] applicable")
        and "expected refused_naming, observed executed" in p
        for p in problems
    ), problems


def test_bypassing_burst_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the sphinx's template unread (``burst.TEMPLATES`` emptied), every
    check, save, contest side and Initiative roll it could change rolls,
    named, unstated or its own: each an omission. A case stating a per-roller
    range for the sphinx is refused by that range's own check (reported, not
    silent). The other inapplicables roll as before, and a case another
    refusal masks stays masked."""
    from afterworlds.pipeline.rpg import burst

    monkeypatch.setattr(burst, "TEMPLATES", frozenset())
    per_roller = _indices("burst_of_ingenuity", lambda c: "cover" in c)
    problems = compare("burst_of_ingenuity")
    omitted = _indices(
        "burst_of_ingenuity",
        lambda c: c["role"] == "applicable" and c["expect"] != "refused_other",
    )
    differing = {int(p.split("[", 1)[1].split("]", 1)[0]) for p in problems}
    assert differing == (omitted - per_roller) | per_roller, problems
    for i in omitted - per_roller:
        assert _omitted(problems, f"burst_of_ingenuity[{i}] applicable"), problems
    # A per-roller range stated for a holder the runtime no longer reads
    # fails closed by its own check (burst.coverage), not silently.
    for i in per_roller:
        assert any(
            p.startswith(f"burst_of_ingenuity[{i}] ")
            and "observed refused_naming" in p
            and "cannot answer" in p
            for p in problems
        ), problems


def _burst_on(operations: tuple[str, ...]) -> set[int]:
    routes = {
        "contest": ("contest",),
        "start_encounter": ("own_initiative", "initiative", "pack_initiative"),
        "join_encounter": ("join", "own_join"),
    }
    wanted = {r for o in operations for r in routes[o]}
    return _indices(
        "burst_of_ingenuity",
        lambda c: c["expect"] == "executed" and c["route"] in wanted,
    )


def test_narrowing_the_answerable_operations_restores_the_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With a contest and an encounter's start and join taken out of
    ``service._ANSWERABLE`` (the binding of this batch), every take or
    decline the comparison expects on them is reported refused by name
    before any die. The checks and saves are unchanged."""
    from afterworlds.pipeline.rpg import service

    dropped = ("contest", "start_encounter", "join_encounter")
    monkeypatch.setattr(
        service, "_ANSWERABLE", frozenset(service._ANSWERABLE - set(dropped))
    )
    expected = _burst_on(dropped)
    assert expected, "no contest or Initiative case is expected to execute"
    problems = compare("burst_of_ingenuity")
    assert {int(p.split("[", 1)[1].split("]", 1)[0]) for p in problems} == (
        expected
    ), problems
    for i in expected:
        assert any(
            p.startswith(f"burst_of_ingenuity[{i}] applicable")
            and "expected executed, observed refused_naming" in p
            for p in problems
        ), problems


def test_a_total_that_ignores_the_take_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With Initiative totals reading no post-roll bonus (each die's
    ``bonus`` zeroed as ``encounters`` draws it, the defect before this
    batch), the record still states the take but no entry moves: each
    Initiative take is reported as not showing its movement, though its
    outcome class (executed) is unchanged. A contest total ignoring the take
    is caught earlier, by the sequence's own replay check, which fails the
    Turn closed. The checks are unchanged."""
    from afterworlds.pipeline.rpg import contests, encounters
    from afterworlds.pipeline.rpg.models import ActionSequenceIntegrityError

    def zeroed(module: Any) -> None:
        drawn = module.request
        monkeypatch.setattr(
            module,
            "request",
            lambda *a, **k: drawn(*a, **k).model_copy(update={"bonus": 0}),
        )

    zeroed(encounters)
    expected = {
        i
        for i in _burst_on(("start_encounter", "join_encounter"))
        if "baseline" in _rows()["burst_of_ingenuity"]["cases"][i]
    }
    assert expected
    problems = compare("burst_of_ingenuity")
    assert {int(p.split("[", 1)[1].split("]", 1)[0]) for p in problems} == (
        expected
    ), problems
    assert all('does not show \'"moved": ' in p for p in problems), problems
    zeroed(contests)
    row = _rows()["burst_of_ingenuity"]
    for i in _burst_on(("contest",)):
        with pytest.raises(ActionSequenceIntegrityError, match="not reproduced"):
            observe(row, row["cases"][i])


def test_every_conditional_defense_line_is_typed() -> None:
    """The defense-line scan is the source side; each hit's stat block must
    type a conditional defense the code reads, so an untyped one is visible."""
    from afterworlds.ingestion.mechanical.representation import (
        CreatureConditionalDefenseFact,
    )

    index = selected_index()
    typed = {
        key
        for key in index.records
        if key.startswith(("monsters.", "animals."))
        and any(
            isinstance(f, CreatureConditionalDefenseFact) for f in facts_of(index, key)
        )
    }
    members = [
        k for k, v in catalogue()["hits"].items() if v == "conditional_creature_defense"
    ]
    assert len(typed) == len(members) == 4, (sorted(typed), members)


def test_bypassing_the_unmade_mastery_guard_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unguarded, an attack the open pick could cover plays without the
    mastery the player never chose: each an omission."""
    monkeypatch.setattr(attacks, "_refuse_unmade_mastery", lambda *_: None)
    problems = compare("weapon_mastery_choice")
    assert len(problems) == 2, problems
    for where in ("[0] applicable", "[4] applicable"):
        assert _omitted(problems, f"weapon_mastery_choice{where}"), problems


def test_unsumming_the_orc_bounds_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """Told every earlier bound is 0, the Claw is judged on the Turn's Hit
    Points and rolls at 25 (an omission: the summed 30 could drop the Orc
    unasked). Told no bound is known, the 40 case refuses again (the
    over-refusal the sum lifted)."""
    from afterworlds.pipeline.rpg import orc

    class _Zero(dict[str, int]):
        def get(self, _key: str, _default: Any = None) -> int:  # type: ignore[override]
            return 0

    @contextmanager
    def zero() -> Iterator[dict[str, int]]:
        yield _Zero()

    monkeypatch.setattr(orc, "judging", zero)
    assert _omitted(compare("relentless_endurance"), "relentless_endurance[10]")

    @contextmanager
    def unknown() -> Iterator[dict[str, int]]:
        yield {}

    monkeypatch.setattr(orc, "judging", unknown)
    problems = compare("relentless_endurance")
    assert any(
        p.startswith(
            "relentless_endurance[9] inapplicable orc_multiattack: expected "
            "silent, observed refused_naming"
        )
        for p in problems
    ), problems


def test_the_encounter_slow_fall_turns_on_the_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The tracked-encounter cases rest on the Turn's coordination read: told
    the Reaction is spent whatever it records, the used case is no longer
    offered (reported)."""
    monkeypatch.setattr(falls, "reaction_spent_in", lambda *_a, **_k: True)
    problems = compare("slow_fall")
    assert any(
        p.startswith("slow_fall[5] applicable fall: does not show") for p in problems
    ), problems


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


# ---------------------------------------------------------------------------
# m1-precision: the four recorded over-holds made precise (#231 M1 AC1)
# ---------------------------------------------------------------------------


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _stat_blocks(
    read: Callable[[str], list[str]] = _read,
) -> dict[str, list[tuple[str, str]]]:
    """Each creature template's stat block lines, ``file:line`` and text: a
    Monsters ``## group`` / ``### block`` (``monsters.<group>.<block>``) or
    an Animals ``## block`` (``animals.<block>``)."""
    out: dict[str, list[tuple[str, str]]] = {}
    for name, prefix in (("monsters-A-Z.md", "monsters"), ("animals.md", "animals")):
        group = block = None
        for n, line in enumerate(read(name), 1):
            if line.startswith("## "):
                group = _slug(line[3:])
                block = group if prefix == "animals" else None
            elif line.startswith("### ") and prefix == "monsters":
                block = _slug(line[4:])
            if block is not None:
                key = (
                    f"monsters.{group}.{block}"
                    if prefix == "monsters"
                    else f"animals.{block}"
                )
                out.setdefault(key, []).append((f"{name}:{n}", line))
    return out


def _save_forcing() -> set[str]:
    """Every executable roster entry (``template:entry``) whose typed facts
    force a save: a save effect, or an attack's rider save."""
    from afterworlds.pipeline.rpg.roster import EXECUTABLE

    index = selected_index()
    found = set()
    for item in EXECUTABLE:
        template, entry = item.split(":", 1)
        for fact in facts_of(index, template):
            if getattr(fact, "entry", None) != entry:
                continue
            rider = getattr(getattr(fact, "hit_effect", None), "rider_save", None)
            if getattr(fact, "save", None) is not None or rider is not None:
                found.add(item)
    return found


def magic_scan(read: Callable[[str], list[str]] = _read) -> list[str]:
    """Differences between the source and the reviewed ``magic_scan``: every
    line naming magic or a spell in the stat block of a creature with a
    save-forcing executable entry needs a disposition; the entries the
    dispositions label magical must be exactly ``MAGICAL_EFFECTS``; and no
    executable entry's own paragraph may be dispositioned away."""
    from afterworlds.pipeline.rpg.roster import EXECUTABLE

    reviewed: dict[str, Any] = _rows()["greater_magic_resistance"]["magic_scan"]
    blocks = _stat_blocks(read)
    found: dict[str, tuple[str, str]] = {}
    for template in sorted({f.split(":", 1)[0] for f in _save_forcing()}):
        for key, line in blocks.get(template, []):
            if re.search(r"magic|spell", line, re.I):
                found[key] = (template, line)
    problems = [
        f"unreviewed magic line {k}: {found[k][1][:120]}"
        for k in found
        if k not in reviewed
    ] + [
        f"reviewed magic line {k} is no longer in the scan"
        for k in reviewed
        if k not in found
    ]
    labelled = {e for v in reviewed.values() if isinstance(v, list) for e in v}
    if labelled != set(prose_holds.MAGICAL_EFFECTS):
        problems.append(
            f"labelled {sorted(labelled)} != MAGICAL_EFFECTS "
            f"{sorted(prose_holds.MAGICAL_EFFECTS)}"
        )
    for key, value in reviewed.items():
        if not isinstance(value, str) or key not in found:
            continue
        template, line = found[key]
        named = re.match(r"\*\*_(.+?)(?: \(.*\))?\._\*\*", line)
        if named and f"{template}:{named.group(1)}" in EXECUTABLE:
            problems.append(f"{key} is executable {named.group(1)}'s own paragraph")
    return problems


def test_every_magic_line_of_a_save_forcing_creature_is_reviewed() -> None:
    reasons = {"-spellcasting", "-magic_resistance", "-inscrutable"}
    scanned = _rows()["greater_magic_resistance"]["magic_scan"]
    assert all(isinstance(v, list) or v in reasons for v in scanned.values())
    assert magic_scan() == []


def test_a_new_magical_label_is_reported() -> None:
    """Negative control: a source sentence labelling a save-forcing entry
    magical fails the comparison until reviewed, whatever MAGICAL_EFFECTS
    says."""
    head = "**_Acid Breath (Recharge 5–6)._**"

    def labelled(name: str) -> list[str]:
        lines = _read(name)
        if name != "monsters-A-Z.md":
            return lines
        return [
            line.replace(head, f"{head} Magical.") if line.startswith(head) else line
            for line in lines
        ]

    problems = magic_scan(labelled)
    assert problems and all("unreviewed magic line" in p for p in problems), problems


def test_dropping_a_magical_effect_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the Third Roar no longer read as magical, the reviewed labels
    disagree with the code and the Rakshasa's save rolls (an omission)."""
    monkeypatch.setattr(
        prose_holds,
        "MAGICAL_EFFECTS",
        prose_holds.MAGICAL_EFFECTS - {"monsters.sphinxes.sphinx_of_valor:Third Roar"},
    )
    assert any("!= MAGICAL_EFFECTS" in p for p in magic_scan())
    problems = compare("greater_magic_resistance")
    assert _omitted(
        problems, "greater_magic_resistance[2] applicable save_effect_on_creature"
    ), problems


def test_labelling_the_breath_magical_holds_it_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The breath runs only because it is unlabelled: read as magical, the
    Rakshasa's save refuses by name before any die (reported)."""
    monkeypatch.setattr(
        prose_holds,
        "MAGICAL_EFFECTS",
        prose_holds.MAGICAL_EFFECTS
        | {"monsters.black_dragons.black_dragon_wyrmling:Acid Breath"},
    )
    problems = compare("greater_magic_resistance")
    assert any(
        p.startswith(
            "greater_magic_resistance[1] inapplicable breath_on_creature: "
            "expected silent, observed refused_naming"
        )
        for p in problems
    ), problems


def test_no_executable_creature_entry_has_an_unbounded_damage_term() -> None:
    """Every executable creature entry's damage has a known most
    (``damage.most_damage``), so the creature routes always hand an Orc's
    Relentless Endurance (and the other drop holds) a bound: none relies on
    the seam's fail-closed ``most is None`` (relentless_endurance[3])."""
    from afterworlds.pipeline.rpg.roster import EXECUTABLE

    index = selected_index()
    unbounded = []
    for item in sorted(EXECUTABLE):
        template, entry = item.split(":", 1)
        for fact in facts_of(index, template):
            if getattr(fact, "entry", None) != entry:
                continue
            terms = [
                *(getattr(fact, "hit_damage", None) or ()),
                *(getattr(fact, "failure_damage", None) or ()),
            ]
            rider = getattr(fact, "hit_effect", None)
            if rider is not None and rider.conditional_damage is not None:
                terms.append(rider.conditional_damage.term)
            if terms and damage.most_damage(terms) is None:
                unbounded.append(item)
    assert unbounded == []


def test_unbounding_the_weapon_attack_restores_the_orc_over_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The Orc's safe weapon-attack case rolls only because the route now
    hands over its bound: without it (the route before m1-precision) the hit
    refuses again (reported)."""
    original = attacks._most

    def unbounded(*args: Any, **kwargs: Any) -> int | None:
        if not kwargs.get("always") and not prose_holds.drop_sensitive(args[2]):
            return None
        return original(*args, **kwargs)

    monkeypatch.setattr(attacks, "_most", unbounded)
    problems = compare("relentless_endurance")
    assert any(
        p.startswith(
            "relentless_endurance[7] inapplicable weapon_attack: "
            "expected silent, observed refused_naming"
        )
        for p in problems
    ), problems


def test_ignoring_the_treatment_restores_the_burst_over_hold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Judged as a monster's death whatever its treatment (before
    m1-precision), the character-treated mephit is held again (reported);
    judged never able to die, the massive-damage case is omitted."""
    monkeypatch.setattr(prose_holds, "_can_kill", lambda _t, _r, _k, lethal: lethal)
    problems = compare("death_burst")
    assert any(
        p.startswith(
            "death_burst[3] inapplicable weapon_attack: expected silent, "
            "observed refused_naming"
        )
        for p in problems
    ), problems
    monkeypatch.setattr(prose_holds, "_can_kill", lambda *_: False)
    assert _omitted(compare("death_burst"), "death_burst[4] applicable weapon_attack")


def test_bypassing_the_dying_burst_guard_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the death-save guard, a dying holder that a natural 1 would
    kill rolls its death save as if nothing turned on it (an omission)."""
    monkeypatch.setattr(prose_holds, "refuse_dying_burst", lambda *_: None)
    problems = compare("death_burst")
    assert _omitted(problems, "death_burst[5] applicable begin_turn"), problems


@pytest.mark.parametrize(
    ("row_id", "index"),
    [
        ("relentless_endurance", 8),
        ("death_burst", 4),
        ("death_burst", 5),
        ("greater_magic_resistance", 2),
        # m1-reactac: the hit-Reaction, Reactive and Split holds. On C27 Parry
        # (cases 0-7 and reactive 6) is asked after the d20, so only the
        # retained holds are here: Riposte, Redirect Attack, Whirlwind of Sand,
        # Reflexive Antennae, Deflect Missile and the unrecorded-turn Parry.
        *(("creature_attack_reaction", i) for i in (8, 9, 10, 11, 12)),
        ("reactive", 7),
        ("split", 0),
        ("split", 8),
    ],
)
def test_a_precision_refusal_rolls_no_die(
    monkeypatch: pytest.MonkeyPatch, row_id: str, index: int
) -> None:
    """Each applicable case m1-precision keeps or adds refuses before any die
    is requested, so no shown or hidden roll precedes the refusal."""
    rolled: list[str] = []

    def counting(make: Callable[..., Any]) -> Callable[..., Any]:
        def build(*args: Any, **kwargs: Any) -> Any:
            dice = make(*args, **kwargs)
            inner = dice.roll.side_effect

            def roll(expression: str) -> Any:
                rolled.append(expression)
                return inner(expression)

            dice.roll.side_effect = roll
            return dice

        return build

    module = sys.modules[__name__]
    monkeypatch.setattr(module, "_dice", counting(_dice))
    monkeypatch.setattr(module, "_edge_dice", counting(_edge_dice))
    row = _rows()[row_id]
    got, detail = observe(row, row["cases"][index])
    assert got == "refused_naming", detail
    assert rolled == []


@pytest.mark.parametrize(
    "index",
    sorted(
        _indices(
            "burst_of_ingenuity",
            lambda c: c["expect"] == "refused_naming" and c.get("sequences", True),
        )
    ),
)
def test_a_burst_refusal_rolls_no_die(
    monkeypatch: pytest.MonkeyPatch, index: int
) -> None:
    """Each Burst refusal the comparison expects (an unstated range, one
    naming for several rollers, unrecorded uses) comes
    before any die of the refused Turn: the
    first service run's dice draw nothing (the removal run that attributes
    the refusal rolls its own)."""
    from tests.pipeline.rpg import test_prose_holds

    made: list[Any] = []
    low = test_prose_holds._low_dice

    def counting() -> Any:
        dice = low()
        made.append(dice)
        return dice

    monkeypatch.setattr(test_prose_holds, "_low_dice", counting)
    row = _rows()["burst_of_ingenuity"]
    got, detail = observe(row, row["cases"][index])
    assert got == "refused_naming", detail
    assert made and not made[0].roll.called


# ---------------------------------------------------------------------------
# Ordinary Magic Resistance (#231 M1, m1-magic): controlled negatives
# ---------------------------------------------------------------------------


def test_dropping_the_roars_magic_label_is_reported_as_an_omission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read as nonmagical, the Third Roar drops the Vrock's Advantage."""
    monkeypatch.setattr(
        prose_holds,
        "MAGICAL_EFFECTS",
        prose_holds.MAGICAL_EFFECTS - {"monsters.sphinxes.sphinx_of_valor:Third Roar"},
    )
    problems = compare("magic_resistance")
    assert _omitted(
        problems, "magic_resistance[0] applicable save_effect_on_creature"
    ), problems


def test_labelling_the_breath_magical_grants_advantage_and_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read as magical, the breath gives the Vrock Advantage: the
    inapplicable case no longer rolls plain."""
    monkeypatch.setattr(
        prose_holds,
        "MAGICAL_EFFECTS",
        prose_holds.MAGICAL_EFFECTS
        | {"monsters.black_dragons.black_dragon_wyrmling:Acid Breath"},
    )
    problems = compare("magic_resistance")
    assert any(
        p.startswith(
            "magic_resistance[1] inapplicable breath_on_creature: expected silent, "
            "observed executed"
        )
        for p in problems
    ), problems


@pytest.mark.parametrize("blanket", [True, False])
def test_ignoring_the_classification_is_reported(
    monkeypatch: pytest.MonkeyPatch, blanket: bool
) -> None:
    """A reader that always grants (a blanket Advantage) or never grants (the
    trait silently disregarded) fails the comparison."""
    real = saves._creature_trait

    def fixed(*args: Any, **kwargs: Any) -> bool | None:
        return real(*args[:4], blanket)

    monkeypatch.setattr(saves, "_creature_trait", fixed)
    problems = compare("magic_resistance")
    if blanket:
        assert any(
            p.startswith("magic_resistance[1] inapplicable breath_on_creature")
            for p in problems
        ), problems
        assert any(
            p.startswith("magic_resistance[2] applicable creature_save")
            for p in problems
        ), problems
    else:
        assert _omitted(
            problems, "magic_resistance[0] applicable save_effect_on_creature"
        ), problems
