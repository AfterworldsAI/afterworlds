"""CRD Issue 15d (#231 Milestone 1, priority row "Damage, falls and zero-HP
triggers"): a creature's trait changes what happens when it reaches 0 Hit
Points, through the product on the selected C20.

Undead Fortitude (``monsters-A-Z.md``:19481, :19555; typed on both Zombie
profiles as ``zero_hit_point_save``): *"If damage reduces the zombie to 0 Hit
Points, it makes a Constitution saving throw (DC 5 plus the damage taken)
unless the damage is Radiant or from a Critical Hit. On a successful save,
the zombie drops to 1 Hit Point instead."* The Troll's Regeneration (:17248;
typed from C21 as ``creature_regeneration``) defers its death to the start of
its turn, when it regenerates unless Acid or Fire damage suppressed it. The
Vampire's Misty Escape (:17693) is not typed: damage that could drop it
refuses before any die, where the generic monster death used to record it
dead.

Harness: ``sequence_stack`` (the production orchestrator on a private copy of
the published-release store), with the GameMaster's proposals and the backend
dice scripted (``_d20``: each d20 the next face, then 10; any other die 2).
Each creature joins a tracked encounter as a combatant (``start``) at 2 Hit
Points, as a prior fight left it. The character throws a Dagger (no knockout
decision: a ranged attack), Dexterity +2: 1d4 + 2, so 4 Piercing damage.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest

from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.orchestrator.models import PipelineDisposition
from afterworlds.pipeline.rpg.capability import CERTIFIED_RELEASE
from afterworlds.services.dnd5e_state import service
from tests.ingestion.mechanical.sequence_stack import (
    NOW,
    Stack,
    Story_,
    scripted_dice,
    stack,
)
from tests.ingestion.mechanical.test_action_resolution_on_published_release import (
    begin,
    club_attack,
)
from tests.ingestion.mechanical.test_bounded_d20_on_published_release import (
    _request_text,
    g1_store,
    gm,
)
from tests.ingestion.mechanical.test_combat_entry_on_published_release import _d20
from tests.ingestion.mechanical.test_creature_reward_on_published_release import (
    GM,
    decide,
    delivered,
    edge,
    hero,
    ref,
    start,
    thrown_dagger,
    to_the_character,
)

__all__ = ["g1_store", "gm", "stack"]  # fixtures used by pytest

ZOMBIE = "monsters.zombies.zombie"
OGRE_ZOMBIE = "monsters.zombies.ogre_zombie"
TROLL = "monsters.troll.troll"
HELL_HOUND = "monsters.hell_hound.hell_hound"
VAMPIRE = "monsters.vampires.vampire"
#: Printed maxima where a test regains toward it (``monsters-A-Z.md``:17185).
PRINTED_MAXIMUM = {TROLL: 94}


def _creature(stack: Stack, creature: UUID) -> Any:
    with stack.factory() as s:
        return service.read_creature(s, creature)


def _wounded(stack: Stack, creature: UUID, current: int) -> None:
    """Its current Hit Points set below its maximum through the state
    service, as a prior fight left it."""
    with stack.factory() as s:
        stored = service.read_creature(s, creature)
        hp = stored.state.hit_points
        service.update_creature(
            s,
            creature,
            stored.state.model_copy(
                update={"hit_points": hp.model_copy(update={"current": current})}
            ),
            expected_revision=stored.revision,
            now=NOW,
        )
        s.commit()


def _arrived(
    stack: Stack,
    gm: GM,
    mp: pytest.MonkeyPatch,
    story: Story_,
    *templates: str,
    encounter: bool = True,
) -> list[UUID]:
    """Each *template* at 2 Hit Points (of its printed maximum, where
    :data:`PRINTED_MAXIMUM` has it), joining a tracked encounter after the
    character (when *encounter*); the character's turn begins next."""
    foes = [
        stack.creature(story, template=t, hp=PRINTED_MAXIMUM.get(t, 2), name=f"Foe {i}")
        for i, t in enumerate(templates)
    ]
    for foe, template in zip(foes, templates, strict=True):
        if template in PRINTED_MAXIMUM:
            _wounded(stack, foe, 2)
    if encounter:
        start(stack, gm, mp, story, [hero(story), *(ref(f) for f in foes)])
    for foe in foes:
        found = _creature(stack, foe)
        assert found.binding.mechanical_projection_uuid == CERTIFIED_RELEASE[2]
    return foes


def _throw(
    stack: Stack, gm: GM, story: Story_, target: UUID, visibility: str = "shown"
) -> Any:
    gm.append([begin(story), thrown_dagger(stack, story, target, visibility)])
    return stack.turn(story, "I throw my dagger.")


def _attack(stack: Stack, story: Story_) -> dict[str, Any]:
    """The last delivered weapon attack's provenance."""
    found = [
        p
        for (raw,) in stack.rows(
            "SELECT modifiers_json FROM rpg_roll_audit WHERE story_id = :s"
            " ORDER BY global_sequence",
            s=str(story.story_id),
        )
        if isinstance(p := json.loads(raw), dict) and "damage" in p
    ]
    assert found, "no delivered attack"
    return dict(found[-1])


def _dead(stack: Stack, creature: UUID) -> bool:
    death = _creature(stack, creature).state.death_state
    assert death is not None
    return bool(death.dead)


@pytest.mark.parametrize("template", [ZOMBIE, OGRE_ZOMBIE])
@pytest.mark.parametrize(("face", "survives"), [(15, True), (2, False)])
def test_a_reduced_zombie_saves_to_1_hit_point_or_dies(
    stack: Stack,
    gm: GM,
    monkeypatch: pytest.MonkeyPatch,
    template: str,
    face: int,
    survives: bool,
) -> None:
    """The Dagger (d20 15) takes the zombie from 2 to 0; its Constitution
    save against 5 plus the 4 taken is the next d20: 15 succeeds (it is at 1
    Hit Point, alive), 2 fails (it dies)."""
    story = stack.story(DiceHandling.AI_ROLLS)
    [zombie] = _arrived(stack, gm, monkeypatch, story, template)
    rolled = _d20(monkeypatch, 15, face)
    result = _throw(stack, gm, story, zombie)
    assert result.disposition is PipelineDisposition.DELIVERED, result
    assert rolled.count("1d20") == 2  # the attack and the zombie's save
    damage = _attack(stack, story)["damage"]
    fortitude = damage["undead_fortitude"]
    assert damage["taken"] == 4 and fortitude["taken"] == 4
    assert fortitude["source"] == f"{template}/Undead Fortitude"
    assert fortitude["dc"] == 9
    save = fortitude["save"]
    assert (save["subject_kind"], save["subject_id"]) == ("creature", str(zombie))
    assert (save["ability"], save["dc"], save["raw_rolls"]) == (
        "constitution",
        9,
        [face],
    )
    assert save["dc_source"] == f"{template}/Undead Fortitude"
    assert fortitude["result"] == ("succeeded" if survives else "failed")
    assert damage["outcome"] == ("undead_fortitude" if survives else "died")
    assert stack.hp(zombie)[1] == (1 if survives else 0)
    assert _dead(stack, zombie) is not survives


def test_a_critical_hit_gives_no_save(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A natural 20 is a Critical Hit: the zombie dies with no save rolled."""
    story = stack.story(DiceHandling.AI_ROLLS)
    [zombie] = _arrived(stack, gm, monkeypatch, story, ZOMBIE)
    rolled = _d20(monkeypatch, 20, 20)
    assert _throw(stack, gm, story, zombie).disposition is PipelineDisposition.DELIVERED
    assert rolled.count("1d20") == 1  # the attack alone
    damage = _attack(stack, story)["damage"]
    assert damage["undead_fortitude"] == {
        "source": f"{ZOMBIE}/Undead Fortitude",
        "taken": damage["taken"],
        "result": "excluded_critical_hit",
    }
    assert damage["outcome"] == "died"
    assert stack.hp(zombie)[1] == 0 and _dead(stack, zombie)


def test_each_zombie_saves_for_itself_and_the_survivor_reloads_at_1(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two zombies, one throw each on successive turns: the first saves (15),
    the second fails (2). Each save names its own subject; neither result
    touches the other; a fresh read of the store shows the survivor at 1."""
    story = stack.story(DiceHandling.AI_ROLLS)
    first, second = _arrived(stack, gm, monkeypatch, story, ZOMBIE, ZOMBIE)
    _d20(monkeypatch, 15, 15)
    assert _throw(stack, gm, story, first).disposition is PipelineDisposition.DELIVERED
    saved = _attack(stack, story)["damage"]["undead_fortitude"]["save"]
    assert saved["subject_id"] == str(first)
    opening = to_the_character(stack, gm, story)
    _d20(monkeypatch, 15, 2)
    gm.append([*opening, begin(story), thrown_dagger(stack, story, second, "shown")])
    assert stack.turn(story).disposition is PipelineDisposition.DELIVERED
    failed = _attack(stack, story)["damage"]["undead_fortitude"]
    assert failed["save"]["subject_id"] == str(second)
    assert failed["result"] == "failed"
    assert (stack.hp(first)[1], _dead(stack, first)) == (1, False)
    assert (stack.hp(second)[1], _dead(stack, second)) == (0, True)


def test_a_hidden_throw_keeps_the_zombies_save_off_player_surfaces(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A hidden throw: the save is rolled and recorded on the audit, and the
    Turn the Sojourner sees names neither the save nor the trait."""
    story = stack.story(DiceHandling.AI_ROLLS)
    [zombie] = _arrived(stack, gm, monkeypatch, story, ZOMBIE)
    _d20(monkeypatch, 15, 15)
    result = _throw(stack, gm, story, zombie, "hidden")
    assert result.disposition is PipelineDisposition.DELIVERED, result
    assert _attack(stack, story)["damage"]["undead_fortitude"]["result"] == "succeeded"
    assert stack.hp(zombie)[1] == 1
    # What the Writer narrates from (its adjudication view) and what it wrote.
    shown = (
        _request_text("writer") + json.dumps(result.delivered_output, default=str)
    ).lower()
    for word in ("fortitude", "constitution", "saving throw"):
        assert word not in shown, word


def test_a_player_rolled_throw_rolls_the_zombies_save_on_the_backend_once(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In a player-rolled story the Sojourner rolls the attack and damage; the
    zombie's save is the backend's, rolled once when the damage resolves and
    not again on resume."""
    story = stack.story(DiceHandling.PLAYER_ROLLS)
    [zombie] = _arrived(stack, gm, monkeypatch, story, ZOMBIE, encounter=False)
    rolled = _d20(monkeypatch, 15)
    assert _throw(stack, gm, story, zombie).disposition is PipelineDisposition.DELIVERED
    view = stack.sequences.current(story.story_id)
    assert view is not None and view.pending_roll is not None
    damage = stack.roll(view.pending_roll, 15).pending_roll
    assert damage is not None
    stack.roll(damage, 2)
    assert rolled == ["1d20"]  # the zombie's save, on the backend
    assert stack.resume(story).disposition is PipelineDisposition.DELIVERED
    assert rolled == ["1d20"]
    assert stack.hp(zombie)[1] == 1 and not _dead(stack, zombie)


def test_a_melee_hit_declined_as_knockout_rolls_the_save_once(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Club hit (d20 15; 1d4 shows 4, Strength 8: 3 Bludgeoning) would drop
    the 2-HP zombie, so it pauses for the knockout decision; declined, the
    zombie is reduced to 0 and saves (15 against DC 8) once: the resumed
    narration rolls nothing more."""
    story = stack.story(DiceHandling.AI_ROLLS)
    [zombie] = _arrived(stack, gm, monkeypatch, story, ZOMBIE)
    # Every d20 15 and every other die 4 (with 2, Strength 8 leaves 1 damage).
    rolled = scripted_dice(monkeypatch, lambda e: (15,) if "d20" in e else (4,))
    gm.append([begin(story), club_attack(stack, story, zombie)])
    assert stack.turn(story, "I club it.").disposition is PipelineDisposition.DELIVERED
    decide(stack, story, "no_knock_out")
    assert stack.resume(story).disposition is PipelineDisposition.DELIVERED
    assert rolled.count("1d20") == 2  # the attack and the one save
    damage = _sequenced_attack(stack, story)["damage"]
    assert (damage["taken"], damage["undead_fortitude"]["dc"]) == (3, 8)
    assert damage["undead_fortitude"]["result"] == "succeeded"
    assert damage["outcome"] == "undead_fortitude"
    assert stack.hp(zombie)[1] == 1 and not _dead(stack, zombie)


def _sequenced_attack(stack: Stack, story: Story_) -> dict[str, Any]:
    """The attack an action-resolution sequence resolved (paused for a
    decision): its provenance, from the sequence's event rows."""
    found = []
    for event in stack.events(story):
        for entry in json.loads(event.mechanical_provenance or "{}").get("records", []):
            raw = entry["record"]["modifiers_json"]
            provenance = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(provenance, dict) and "damage" in provenance:
                found.append(provenance)
    assert found, "no sequenced attack"
    return dict(found[-1])


def _conditions(stack: Stack, creature: UUID) -> list[tuple[str, str | None]]:
    """Its conditions on a fresh read, with each source component."""
    return [
        (c.condition.value, c.source.component_key if c.source else None)
        for c in _creature(stack, creature).state.conditions or ()
    ]


def _unconscious(stack: Stack, creature: UUID) -> bool:
    return any(kind == "unconscious" for kind, _ in _conditions(stack, creature))


def test_a_troll_at_0_lies_unconscious_and_regenerates_at_its_turn(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two Trolls at 2 of their 94 Hit Points. The Dagger takes the first to
    0: it is Unconscious, not dead (Regeneration, ``monsters-A-Z.md``:17248:
    it dies only if it starts its turn at 0 and doesn't regenerate). At each
    Troll's own turn (real begin and end edges) it regains 15 for itself: the
    first stands at 15, its fall's Unconscious ended and Prone
    (``glossary.unconscious/remains_prone``); the second, untouched, goes from
    2 to 17 and is not Prone. Every reading is a fresh read of the store."""
    story = stack.story(DiceHandling.AI_ROLLS)
    first, second = _arrived(stack, gm, monkeypatch, story, TROLL, TROLL)
    hp = _creature(stack, first).state.hit_points
    assert (hp.current, hp.maximum) == (2, 94)
    _d20(monkeypatch, 15)
    assert _throw(stack, gm, story, first).disposition is PipelineDisposition.DELIVERED
    assert _attack(stack, story)["damage"]["outcome"] == "unconscious_regenerating"
    assert stack.hp(first)[1] == 0
    assert _conditions(stack, first) == [("unconscious", "falling_unconscious")]
    assert not _dead(stack, first)
    to_the_character(stack, gm, story)  # each Troll's turn begins and ends
    assert stack.hp(first)[1] == 15
    assert _conditions(stack, first) == [("prone", "remains_prone")]
    assert (stack.hp(second)[1], _conditions(stack, second)) == (17, [])
    assert not _dead(stack, first) and not _dead(stack, second)


def test_a_troll_dropped_by_fire_dies_when_its_turn_begins(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Hell Hound's Bite (``monsters-A-Z.md``:9130: 1d8 + 3 Piercing plus
    1d6 Fire; dice 2 and 2) takes a 2-HP Troll to 0: Unconscious, and its
    Regeneration is suppressed (a fresh read shows the mark). When its turn
    begins it doesn't regenerate, so it dies, with no save, still lying
    Unconscious (it never woke); the mark clears. Every reading is a fresh
    read of the store."""
    story = stack.story(DiceHandling.AI_ROLLS)
    hound, troll = _arrived(stack, gm, monkeypatch, story, HELL_HOUND, TROLL)
    _d20(monkeypatch, 15)
    # The character's own turn begins and ends (it acts first), then the hound's.
    opening = to_the_character(stack, gm, story, until=hound, active=False)
    gm.append([*opening, edge("begin_turn", ref(hound)), _bite(hound, troll)])
    delivered(stack, story)
    [damage] = _attack(stack, story)["damage"]  # a creature attack: one per target
    assert damage["outcome"] == "unconscious_regenerating"
    state = _creature(stack, troll).state
    assert state.hit_points.current == 0 and state.regeneration_suppressed is True
    assert _unconscious(stack, troll) and not _dead(stack, troll)
    rolled = _d20(monkeypatch)
    gm.append([edge("end_turn", ref(hound)), edge("begin_turn", ref(troll))])
    delivered(stack, story)
    assert rolled == []  # no death save: the Troll's own rule decides
    assert _dead(stack, troll) and stack.hp(troll)[1] == 0
    assert _conditions(stack, troll) == [("unconscious", "falling_unconscious")]
    assert _creature(stack, troll).state.regeneration_suppressed is False


def _bite(attacker: UUID, target: UUID) -> dict[str, Any]:
    return {
        "check_label": "Hell Hound bite",
        "subsystem_tag": "attack",
        "visibility": "shown",
        "operation": "creature_attack",
        "creature_attack": {
            "attacker": ref(attacker),
            "entry": "Bite",
            "target": ref(target),
            "range": "within_reach",
            "cover": "none",
            "attacker_light": "bright",
            "target_light": "bright",
            "target_within_5_feet": True,
            "allies_within_5_feet_of_target": [],
        },
    }


def test_damage_to_the_vampire_at_2_hit_points_refuses_before_any_die(
    stack: Stack, gm: GM, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Misty Escape (``monsters-A-Z.md``:17693) replaces the Vampire's death
    at 0 Hit Points and is not typed: a Dagger that would drop it refuses
    before the attack die, and writes nothing."""
    story = stack.story(DiceHandling.AI_ROLLS)
    # Its start_encounter would first need the GameMaster's Sunlight fact.
    [foe] = _arrived(stack, gm, monkeypatch, story, VAMPIRE, encounter=False)
    before = stack.hp(foe)
    rolled = _d20(monkeypatch, 15, 15)
    result = _throw(stack, gm, story, foe)
    assert result.disposition is not PipelineDisposition.DELIVERED
    summary = result.pipeline_error_summary or ""
    assert "unsupported_capability" in summary, summary
    assert rolled == []
    assert stack.hp(foe) == before and not _dead(stack, foe)
