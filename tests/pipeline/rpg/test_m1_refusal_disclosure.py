"""CRD Issue 15d (#231 M1, AC6): what a refused Turn tells the party
(:mod:`afterworlds.pipeline.rpg.disclosure`).

The seams' own texts are fed in where a module states them, so a reworded
hold that slips past the classifier fails here. Each protected case pairs
with a readable one the party keeps (the player's own feature, a seen
creature, an ordinary refusal).
"""

from __future__ import annotations

import logging
from uuid import UUID, uuid4

import pytest

from afterworlds.mapper import fixture
from afterworlds.mapper.views import player_snapshot
from afterworlds.pipeline.rpg import burst, disclosure, split
from afterworlds.pipeline.rpg.aura_reach import Placement
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal, RefusalKind
from afterworlds.pipeline.rpg.models import AdjudicationPassError

GOBLIN_ID, LURKER_ID, HERO_ID = uuid4(), uuid4(), uuid4()


def _placement() -> Placement:
    truth = fixture.build(
        fixture.FixtureRefs(
            hero_ref=f"character:{HERO_ID}",
            goblin_ref=f"creature:{GOBLIN_ID}",
            lurker_ref=f"creature:{LURKER_ID}",
        )
    )
    return Placement(truth, player_snapshot(truth))


#: Holds that tell whether another creature's trait or Reaction can answer
#: (so that its Reaction or a use remains, and for Split its Hit Points),
#: as each module words them.
PROTECTED = [
    split._HELD,  # noqa: SLF001
    burst._HELD,  # noqa: SLF001
    burst._ASKED,  # noqa: SLF001
    # hit_reactions.py: a roster holder's own Reaction, Parry, another's.
    "the target's Whirlwind of Sand can answer this attack roll with a Reaction "
    "and is not executable here",
    "the target's Parry can turn this hit into a miss, and no decision can be "
    "asked here",
    "another creature's Reaction can answer this attack roll and is not "
    "executable here",
    # prose_holds.py: the covering and coarse holds, and the Captain's own
    # roll (refuse_authority), which names its template.
    "a covering creature's trait changes this damage and is not executable here",
    "where another creature stands is known only coarsely, so whether its trait "
    "changes this fall's damage is unknown",
    "monsters.hobgoblins.hobgoblin_captain/Aura of Authority can give this roll "
    "Advantage and is not executable here",
    # creature_effects.py: a creature's spent uses, by its template.
    "monsters.vrock.vrock/Stunning Screech's 1 daily uses are spent",
    # burst.py: whether a named holder's Reaction can answer the saves.
    "reaction_coverage names a creature whose Reaction cannot answer these saves",
    "auras_in_range names a creature whose Reaction could answer several of "
    "this operation's rolls, and one list cannot say which",
    # reactions.py: a reactor's Reactive (remaining Reactions).
    "goblin's Reactive may give it a Reaction for an Opportunity Attack",
    "goblin's Reactive Heads may give it more than one Opportunity Attack on "
    "this move, which is not executable here",
    # service._limited_uses: a creature's remaining uses.
    "Fire Breath is used 1 times this turn; 0 use(s) left",
]

#: Refusals the party keeps word for word.
READABLE = [
    # damage.py: the player's own feature is a lower-case record key.
    "the target's classes.barbarian.path_of_the_berserker.retaliation can answer "
    "a creature's damage roll with a Reaction and is not executable here",
    "the target's magic item magic_items.gloves_of_missile_snaring can change "
    "the damage of a Ranged weapon's attack and is not executable here",
    # bystanders.py: a Help target "must be another creature".
    "a Help target must be another creature",
    "it isn't your turn in the Initiative order",
    # bystanders.py: a party aura names its record key, not a creature.
    "an aura held by another creature can change this save and is not "
    "executable here: classes.paladin.aura_of_protection",
]


@pytest.mark.parametrize("text", PROTECTED)
def test_another_creature_s_trait_or_state_reads_generically(text: str) -> None:
    assert disclosure.protected(text)
    assert disclosure.public(text, _placement(), HERO_ID) is None


@pytest.mark.parametrize("text", READABLE)
def test_the_party_s_own_refusals_are_unchanged(text: str) -> None:
    assert not disclosure.protected(text)
    assert disclosure.public(text, _placement(), HERO_ID) == text


def test_a_uuid_becomes_the_name_the_party_sees() -> None:
    text = (
        f"character {HERO_ID}'s authority is not resolved, and creature "
        f"{GOBLIN_ID} was not read"
    )
    assert disclosure.public(text, _placement(), HERO_ID) == (
        "your character's authority is not resolved, and goblin warrior was not read"
    )


@pytest.mark.parametrize(
    "text",
    [
        f"creature {LURKER_ID} was not read",  # a hidden token's subject
        f"{uuid4()} is not among the combatants",  # no token at all
        "auras_in_range names lurker, which is out of reach",  # its token id
    ],
    ids=["hidden-subject", "no-token", "hidden-token-id"],
)
def test_an_unseen_creature_reads_generically(text: str) -> None:
    assert disclosure.public(text, _placement(), HERO_ID) is None


@pytest.mark.parametrize(
    "text",
    [
        # rage.py:1831, the player's own stale attestation.
        f"{str(uuid4())!r} is not the character's standing Rage",
        # capability.py:1956, a certification mismatch.
        f"begin_turn is certified for release 2026.1 projection {uuid4()}, not "
        f"2025.9 projection {uuid4()}",
        # rest.py:1291, the player's own rest.
        f"rest {uuid4()} needs 3600 seconds rested",
    ],
    ids=["rage-attestation", "projection", "rest"],
)
def test_a_record_s_id_names_no_creature_and_stays(text: str) -> None:
    for placement in (_placement(), None):
        assert disclosure.public(text, placement, HERO_ID) == text


def test_a_record_noun_does_not_shelter_a_creature_s_id() -> None:
    """Only the id right after the noun is the record's: a creature named
    later, by kind or bare, still reads generically."""
    rest = f"rest {uuid4()} was stopped by creature {LURKER_ID}"
    assert disclosure.public(rest, _placement(), HERO_ID) is None
    bare = f"rest {uuid4()} names {uuid4()}"
    assert disclosure.public(bare, _placement(), HERO_ID) is None


def test_without_a_map_only_the_acting_character_is_named() -> None:
    assert disclosure.public(f"creature {GOBLIN_ID} was not read", None, None) is None
    assert (
        disclosure.public(f"character {HERO_ID} is Prone", None, HERO_ID)
        == "your character is Prone"
    )


def test_the_refusal_keeps_its_kind_and_logs_the_precise_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    held = AdjudicationRefusal(
        RefusalKind.UNSUPPORTED_CAPABILITY, split._HELD
    )  # noqa: SLF001
    with caplog.at_level(logging.WARNING, logger=disclosure.__name__):
        told = disclosure.public_error(held, _placement(), HERO_ID)
    assert told == f"[unsupported_capability] {disclosure.GENERIC}"
    assert split._HELD in caplog.text  # noqa: SLF001
    plain = AdjudicationRefusal(RefusalKind.INVALID_SELECTION, "names no move")
    caplog.clear()
    assert (
        disclosure.public_error(plain, None, None)
        == "[invalid_selection] names no move"
    )
    assert caplog.text == ""


def test_an_untyped_pass_error_is_redacted_too() -> None:
    error = AdjudicationPassError(f"creature {LURKER_ID} could not be loaded")
    assert disclosure.public_error(error, _placement(), HERO_ID) == disclosure.GENERIC


def test_removing_the_boundary_classifier_leaks_the_split_hold(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Controlled negative: without the classifier, the hold reaches the party
    with Split's name, which the turn tests then catch."""
    monkeypatch.setattr(disclosure, "protected", lambda text: False)
    told = disclosure.public(split._HELD, _placement(), HERO_ID)  # noqa: SLF001
    assert told is not None and "Split" in told


def test_uuid_case_is_matched() -> None:
    upper = str(GOBLIN_ID).upper()
    assert disclosure.public(f"creature {upper} was not read", _placement(), None) == (
        "goblin warrior was not read"
    )
    assert isinstance(GOBLIN_ID, UUID)


def test_a_charge_contradiction_keeps_the_attacker_s_distance_on_its_cause() -> None:
    """The GameMaster states a charge the map contradicts (the attacker may
    be unseen): the refusal names neither the feet it moved nor whether it
    charged; its cause does."""
    from tests.pipeline.rpg import test_creature_charges as charges

    rhino = charges._creature(charges.RHINO, hp=45)  # noqa: SLF001
    with pytest.raises(AdjudicationRefusal) as caught:
        charges._turn(  # noqa: SLF001
            rhino,
            [
                charges._walk(rhino),  # noqa: SLF001
                charges._gore_at(
                    rhino, moved_straight_toward_target=True
                ),  # noqa: SLF001
            ],
            charges._Walk(("F8", "E8", "D8")),  # noqa: SLF001
        )
    detail = caught.value.detail
    assert caught.value.kind is RefusalKind.INVALID_SELECTION
    assert "map decides" in detail and "feet" not in detail and "charge " not in detail
    cause = caught.value.__cause__
    assert isinstance(cause, AdjudicationRefusal) and "feet" in cause.detail


def test_a_token_ref_names_the_seen_creature() -> None:
    text = f"token goblin already stands for creature:{GOBLIN_ID}: name it"
    assert disclosure.public(text, _placement(), HERO_ID) == (
        "token goblin already stands for goblin warrior: name it"
    )
