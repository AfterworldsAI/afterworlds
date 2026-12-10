"""CRD Issue 15d (#231), AC2 -- Primal Knowledge with no new skill to give.

The Owner's ruling C (relayed 10 December 2026): exchanges stay skill-only.
When no chain can yield a new skill, the player is offered narrower domains
of skills they are proficient in, and accepts one or explicitly forgoes the
choice; either completes Barbarian 3 with the same Rage benefit. The domains
are offered (``proficiency_legality._DOMAINS``): the player never invents
one, and a whole skill is never its own domain. The narrower the subject,
the deeper the knowledge the GameMaster grants in play; checks keep the usual
skill modifier (Expertise included). No tool is substituted and no number
changes. Incomplete evidence is not "no path": that stays a refusal naming the
evidence (``test_a_pick_the_sheet_does_not_date_never_moves`` in
``test_primal_knowledge_exchange``).

The no-path outcome is fed in by replacing ``primal_exchanges`` with one that
offers none: no reachable SRD build without a chain was found.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from pydantic import ValidationError

from afterworlds.api import rpg_sheet as seam
from afterworlds.api.dto import (
    RpgExchangeRequestDTO,
    RpgSheetAdvanceRequest,
    RpgSheetRepairRequest,
    RpgSpecializationOptionDTO,
    RpgSpecializationRequestDTO,
)
from afterworlds.api.errors import ApiErrorResponse
from afterworlds.ingestion.mechanical.representation import Skill
from afterworlds.models.dnd5e_state import SkillSpecialization
from afterworlds.models.enums import DiceHandling
from afterworlds.pipeline.rpg import advancement, checks
from afterworlds.pipeline.rpg import proficiency_legality as pl
from afterworlds.pipeline.rpg.capability import AdjudicationRefusal
from afterworlds.services import rpg_sheet
from afterworlds.services.dnd5e_state import validation
from afterworlds.services.dnd5e_state.errors import InvalidStateError
from tests.pipeline.rpg.test_bounded_checks import _proposal as check_proposal
from tests.rpg_characters import srd_character
from tests.services.dnd5e_state.builders import real_index
from tests.services.dnd5e_state.conftest import NOW, Table
from tests.services.dnd5e_state.test_primal_knowledge_exchange import (
    BERSERKER,
    LINKED,
    PRIMAL,
    gain,
    human_barbarian,
    human_soldier_ranger,
    key,
    refused,
    skills,
)
from tests.services.dnd5e_state.test_sheet_advancement import (
    BARBARIAN,
    events,
    set_dice,
)
from tests.services.dnd5e_state.test_sheet_repair import in_story, reloaded, review
from tests.services.dnd5e_state.test_sheet_revision import FIXED

Seeder = Callable[..., None]
DOMAIN = "Tracking"
SPECIALIZE = advancement.LevelPicks(
    subclass=BERSERKER, specialize=Skill.SURVIVAL.value, domain=DOMAIN
)
FORGO = advancement.LevelPicks(subclass=BERSERKER, forgo=True)
OFFERED = RpgSpecializationOptionDTO(skill=Skill.SURVIVAL.value, domain=DOMAIN)


@pytest.fixture
def no_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """The exchange search's no-path outcome: it offers no chain."""
    monkeypatch.setattr(pl, "primal_exchanges", lambda index, state: ())


def rages(state: object) -> tuple[int, int]:
    (counter,) = [
        c for c in state.usage_counters or () if c.entitlement_key == "rages"  # type: ignore[attr-defined]
    ]
    return counter.maximum, counter.expended


# ---------------------------------------------------------------------------
# The judge
# ---------------------------------------------------------------------------


def test_every_skill_has_narrower_domains_none_a_whole_skill() -> None:
    """Each of the eighteen skills offers domains the record accepts, and no
    domain is a skill's own name."""
    names = {s.value.replace("_", " ") for s in Skill}
    assert set(pl._DOMAINS) == set(Skill)
    for skill, domains in pl._DOMAINS.items():
        assert len(domains) >= 3 and len(set(domains)) == len(domains)
        for domain in domains:
            SkillSpecialization(source=PRIMAL, skill=skill, domain=domain)
            assert domain.lower() not in names


@pytest.mark.usefixtures("no_path")
def test_no_path_offers_domains_of_each_proficient_skill_or_forgoing() -> None:
    """Every list skill is held and no chain is offered: the level is
    admitted, offering the authored domains of every skill the character is
    proficient in (no tool, no untrained skill)."""
    index = real_index()
    state = human_barbarian()
    assert advancement.gain_refusal(index, state, BARBARIAN) is None
    found = advancement.level_choices(index, state, BARBARIAN)
    assert found is not None and found.fallback
    assert found.primal_options == () and found.exchanges == ()
    held = {s for s, _ in skills(state)}
    assert {s.skill for s in found.specialize} == held
    assert {(s.skill, s.domain) for s in found.specialize} == {
        (s, d) for s in held for d in pl._DOMAINS[s]
    }
    assert advancement.picks_refusal(found, SPECIALIZE) is None
    assert advancement.picks_refusal(found, FORGO) is None


def test_with_a_path_no_domain_is_offered_or_taken() -> None:
    """A chain (single or linked) or an untrained skill exists: no domain,
    no forgoing, and :func:`pl.specialized` refuses one sent anyway."""
    index = real_index()
    for state in (
        human_barbarian(),
        human_barbarian((Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.INSIGHT)),
        human_soldier_ranger(),
    ):
        found = advancement.level_choices(index, state, BARBARIAN)
        assert found is not None and not found.fallback and found.specialize == ()
        for picks in (SPECIALIZE, FORGO):
            assert "takes no specialization" in str(
                advancement.picks_refusal(found, picks)
            )
        with pytest.raises(InvalidStateError, match="only when it has no"):
            pl.specialized(
                index,
                advancement._raised(state, BARBARIAN),
                SPECIALIZE.specialization(),
            )


def test_a_long_chain_is_taken_and_never_traded_for_a_domain() -> None:
    """The Owner's linked example: the Ranger's pick moves only through a
    chain. The chain is offered and admitted; a domain is not."""
    index = real_index()
    state = human_soldier_ranger()
    found = advancement.level_choices(index, state, BARBARIAN)
    assert found is not None and found.exchanges and not found.fallback
    assert advancement.picks_refusal(found, LINKED) is None
    with_domain = advancement.LevelPicks(
        subclass=BERSERKER,
        relinquish=LINKED.relinquish,
        chain=LINKED.chain,
        replacement=LINKED.replacement,
        specialize=Skill.SURVIVAL.value,
        domain=DOMAIN,
    )
    assert "takes no specialization" in str(
        advancement.picks_refusal(found, with_domain)
    )


@pytest.mark.usefixtures("no_path")
@pytest.mark.parametrize(
    ("picks", "reason"),
    [
        (advancement.LevelPicks(subclass=BERSERKER), "choose one of the narrower"),
        (
            advancement.LevelPicks(
                subclass=BERSERKER, primal_knowledge=key(Skill.NATURE, PRIMAL)
            ),
            "no earlier choice's skill can move",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                relinquish=key(Skill.NATURE, PRIMAL),
                replacement=key(Skill.INSIGHT, PRIMAL),
                forgo=True,
            ),
            "no earlier choice's skill can move",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER, specialize=Skill.STEALTH.value, domain=DOMAIN
            ),
            "Choose one of the domains offered",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                specialize=Skill.STEALTH.value,
                domain=pl._DOMAINS[Skill.STEALTH][0],
            ),
            "Choose one of the domains offered",
        ),
        (
            advancement.LevelPicks(subclass=BERSERKER, specialize="thieves_tools"),
            "Choose one of the domains offered",
        ),
        (
            advancement.LevelPicks(subclass=BERSERKER, specialize=Skill.SURVIVAL.value),
            "Choose one of the domains offered",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER,
                specialize=Skill.SURVIVAL.value,
                domain="Glacier routes",
            ),
            "Choose one of the domains offered",
        ),
        (
            advancement.LevelPicks(
                subclass=BERSERKER, specialize=Skill.SURVIVAL.value, domain="Survival"
            ),
            "Choose one of the domains offered",
        ),
        (
            advancement.LevelPicks(subclass=BERSERKER, domain=DOMAIN, forgo=True),
            "not both",
        ),
    ],
    ids=[
        "nothing",
        "primal-skill",
        "exchange-and-forgo",
        "untrained-skill",
        "unheld-skill-domain",
        "tool",
        "no-domain",
        "invented-domain",
        "whole-skill",
        "domain-and-forgo",
    ],
)
def test_an_invalid_fallback_answer_is_refused_by_name(
    picks: advancement.LevelPicks, reason: str
) -> None:
    found = advancement.level_choices(real_index(), human_barbarian(), BARBARIAN)
    refusal = advancement.picks_refusal(found, picks)
    assert refusal is not None and reason in refusal


@pytest.mark.usefixtures("no_path")
@pytest.mark.parametrize("picks", [SPECIALIZE, FORGO], ids=["domain", "forgo"])
def test_either_answer_completes_the_level_with_the_same_rage_benefit(
    picks: advancement.LevelPicks,
) -> None:
    """Recorded on its own field: no skill, Expertise or other grant moves,
    the choice is closed (nothing left to choose, nothing wrong), the 2b
    validator accepts the sheet, the Rage counter is three with the spent
    use kept, and the check guard names Primal Knowledge's Rage clause, read
    from the class level, exactly as on the skill paths. The player is told
    what the answer does."""
    index = real_index()
    state = human_barbarian()
    after, told = advancement.gained(index, state, BARBARIAN, FIXED, (), picks)
    spec = picks.specialization()
    assert after.skill_specializations == (spec,)
    assert after.skill_proficiencies == state.skill_proficiencies
    assert not any(g.expertise for g in after.skill_proficiencies or ())
    assert told[1] == pl.describe_specialization(spec)
    if spec.skill is None:
        assert "forgone" in told[1] and "other benefits" in told[1]
    else:
        assert told[1].startswith("Tracking chosen as a survival specialty")
        assert "deeper knowledge" in told[1]
        assert "usual survival modifier" in told[1]
    assert pl.grant_failures(index, after) == ()
    assert [c for c in pl.open_choices(index, after) if c.source == PRIMAL] == []
    assert validation.validate_character(index, after) == ()
    assert rages(after) == (3, 1)
    with pytest.raises(AdjudicationRefusal) as refusal:
        checks.prepare(check_proposal(), srd_character(after))
    assert "classes.barbarian.primal_knowledge" in refusal.value.detail


def test_a_recorded_specialization_is_judged() -> None:
    """Outside the fallback it is wrong: for a feature not held, beside a
    Primal Knowledge skill, twice, or naming a skill not held. The record
    itself refuses a skill without a domain and multi-line text."""
    index = real_index()
    level_2 = human_barbarian()
    spec = SkillSpecialization(source=PRIMAL, skill=Skill.SURVIVAL, domain=DOMAIN)
    not_held = level_2.model_copy(update={"skill_specializations": (spec,)})
    assert "not a choice" in pl.grant_failures(index, not_held)[0].detail
    with_skill = human_barbarian(
        (Skill.ANIMAL_HANDLING, Skill.NATURE, Skill.INSIGHT), primal=Skill.SURVIVAL
    )
    assert pl.grant_failures(index, with_skill) == ()
    beside = with_skill.model_copy(update={"skill_specializations": (spec,)})
    (failure,) = pl.grant_failures(index, beside)
    assert "keep one" in failure.detail
    level_3 = human_barbarian(primal=Skill.INSIGHT).model_copy(
        update={
            "skill_proficiencies": human_barbarian().skill_proficiencies,
            "skill_specializations": (spec, spec),
        }
    )
    assert any("not a choice" in f.detail for f in pl.grant_failures(index, level_3))
    stealth = spec.model_copy(update={"skill": Skill.STEALTH})
    unheld = level_3.model_copy(update={"skill_specializations": (stealth,)})
    assert any("not proficient" in f.detail for f in pl.grant_failures(index, unheld))
    for bad in (
        {"skill": Skill.SURVIVAL},
        {"domain": DOMAIN},
        {"skill": Skill.SURVIVAL, "domain": "two\nlines"},
    ):
        with pytest.raises(ValidationError):
            SkillSpecialization.model_validate({"source": PRIMAL, **bad})


# ---------------------------------------------------------------------------
# The player's sheet: advancement, events, retry, reload
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("no_path")
@pytest.mark.parametrize(
    "body",
    [
        RpgSpecializationRequestDTO(skill=Skill.SURVIVAL.value, domain=DOMAIN),
        RpgSpecializationRequestDTO(forgo=True),
    ],
    ids=["domain", "forgo"],
)
def test_the_fallback_gains_barbarian_3_through_the_player_sheet_flow(
    table: Table, srd_content: Seeder, body: RpgSpecializationRequestDTO
) -> None:
    """Offered on the view, previewed with nothing written, confirmed and
    read again: the record, the advanced event naming the answer, nothing
    left to choose or repair, and a retry is stale."""
    old = human_barbarian()
    story, sheet = in_story(table, srd_content, old)
    (offer,) = [
        o
        for o in seam.read_sheet_view(table.factory, story).offers
        if o.class_record_key == BARBARIAN
    ]
    assert offer.refusal is None and offer.primal_knowledge_fallback
    assert OFFERED in offer.primal_knowledge_specialize

    def request(confirm: bool) -> RpgSheetAdvanceRequest:
        return RpgSheetAdvanceRequest(
            expected_sheet_revision=1,
            class_record_key=BARBARIAN,
            method="fixed",
            confirm=confirm,
            subclass=BERSERKER,
            specialization=body,
        )

    preview = seam.run_sheet_advance(table.factory, story, request(False))
    assert preview.level_gain is not None and len(preview.level_gain.grants) == 2
    assert reloaded(table, sheet) == (1, old) and events(table, story) == []
    done = seam.run_sheet_advance(table.factory, story, request(True))
    assert (done.level, done.sheet_revision, done.grant_problems) == (3, 2, [])
    assert (done.grant_choices, done.grant_specialize) == ([], None)
    assert done.level_gain is not None
    assert done.level_gain.grants == preview.level_gain.grants
    _, state = reloaded(table, sheet)
    spec = SkillSpecialization(
        source=PRIMAL,
        skill=None if body.forgo else Skill.SURVIVAL,
        domain=body.domain,
    )
    assert state.skill_specializations == (spec,)
    # The player-facing sheet shows the recorded domain or forgone choice.
    assert seam.read_sheet_view(table.factory, story).grant_specializations == [
        pl.describe_specialization(spec)
    ]
    assert state.skill_proficiencies == old.skill_proficiencies
    assert rages(state) == (3, 1)
    ((kind, _, _, payload),) = events(table, story)
    assert kind == "advanced"
    assert payload["picks"] == (
        {"subclass": BERSERKER, "forgo": True}
        if body.forgo
        else {"subclass": BERSERKER, "specialize": "survival", "domain": DOMAIN}
    )
    assert payload["recorded"] == list(preview.level_gain.grants)
    assert payload["before"]["skill_specializations"] is None
    assert payload["after"]["skill_specializations"] == [spec.model_dump(mode="json")]
    with pytest.raises(Exception) as caught:
        seam.run_sheet_advance(table.factory, story, request(True))
    assert getattr(caught.value, "status_code", None) == 409
    assert reloaded(table, sheet)[0] == 2 and len(events(table, story)) == 1


@pytest.mark.usefixtures("no_path")
def test_an_invalid_fallback_answer_writes_nothing(
    table: Table, srd_content: Seeder
) -> None:
    old = human_barbarian()
    story, sheet = in_story(table, srd_content, old)
    for picks in (
        advancement.LevelPicks(subclass=BERSERKER),
        advancement.LevelPicks(
            subclass=BERSERKER, specialize=Skill.STEALTH.value, domain=DOMAIN
        ),
        advancement.LevelPicks(
            subclass=BERSERKER, specialize="survival", domain="Glacier routes"
        ),
        advancement.LevelPicks(subclass=BERSERKER, specialize="survival", domain=""),
        advancement.LevelPicks(
            subclass=BERSERKER, specialize="survival", domain=DOMAIN, forgo=True
        ),
    ):
        for confirm in (False, True):
            assert refused(table, story, confirm=confirm, picks=picks)
    assert reloaded(table, sheet) == (1, old) and events(table, story) == []


@pytest.mark.usefixtures("no_path")
def test_a_player_rolled_level_keeps_its_specialization_with_the_request(
    table: Table, srd_content: Seeder
) -> None:
    """``player_rolls``: the domain is stored with the d12 request (judged
    first), survives a reload of the review, a different answer is refused
    while the request is open, and the result alone gains the level with it."""
    story, sheet = in_story(table, srd_content, human_barbarian())
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    gain(table, story, "rolled", picks=SPECIALIZE)
    request = review(table, story).die_request
    assert request is not None
    assert (request.specialize, request.domain, request.forgo) == (
        "survival",
        DOMAIN,
        False,
    )
    assert "cannot be changed now" in refused(
        table, story, method="rolled", roll=5, picks=FORGO
    )
    done = gain(table, story, "rolled", roll=5)
    assert (done.roll, done.domain, done.grants) == (5, DOMAIN, request.grants)
    state = reloaded(table, sheet)[1]
    assert state.skill_specializations == (SPECIALIZE.specialization(),)
    assert pl.grant_failures(real_index(), state) == ()


@pytest.mark.usefixtures("no_path")
def test_a_stored_request_the_sheet_no_longer_admits_is_refused(
    table: Table, srd_content: Seeder, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stale: the request was stored when no path existed; by its result the
    exchange search offers a chain, so the stored domain is refused by name
    and nothing is written."""
    story, sheet = in_story(table, srd_content, old := human_barbarian())
    set_dice(table, story, DiceHandling.PLAYER_ROLLS)
    gain(table, story, "rolled", picks=SPECIALIZE)
    monkeypatch.undo()
    assert "takes no specialization" in refused(table, story, method="rolled", roll=5)
    assert reloaded(table, sheet) == (1, old)


# ---------------------------------------------------------------------------
# Repair: a stored Barbarian 3 with no Primal Knowledge choice
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("no_path")
def test_legacy_repair_removes_the_repeat_and_records_the_fallback(
    table: Table, srd_content: Seeder
) -> None:
    """A Barbarian 3 stored before Decision B whose Primal Knowledge repeated
    Athletics, with no path: review offers the domains or forgoing beside
    the removal; one request removes the repeat and records a domain,
    previewed then confirmed and reloaded; the same request again is stale."""
    old = human_barbarian(primal=Skill.ATHLETICS)
    story, sheet = in_story(table, srd_content, old)
    view = seam.read_sheet_view(table.factory, story)
    assert view.grant_exchanges == [] and view.grant_fallback_blocked is None
    assert view.grant_specialize is not None and OFFERED in view.grant_specialize
    (finding,) = view.grant_findings

    def request(confirm: bool) -> RpgSheetRepairRequest:
        return RpgSheetRepairRequest(
            expected_sheet_revision=1,
            remove=[finding.key],
            specialization=RpgSpecializationRequestDTO(skill="survival", domain=DOMAIN),
            confirm=confirm,
        )

    preview = seam.run_sheet_repair(table.factory, story, request(False))
    assert preview.proposal is not None
    assert preview.proposal.grants[1] == pl.describe_specialization(
        SPECIALIZE.specialization()
    )
    assert reloaded(table, sheet) == (1, old)
    done = seam.run_sheet_repair(table.factory, story, request(True))
    assert done.sheet_revision == 2 and done.grant_problems == []
    assert done.grant_specialize is None
    state = reloaded(table, sheet)[1]
    assert state.skill_specializations == (SPECIALIZE.specialization(),)
    assert (Skill.ATHLETICS, PRIMAL) not in skills(state)
    with pytest.raises(Exception) as caught:
        seam.run_sheet_repair(table.factory, story, request(True))
    assert getattr(caught.value, "status_code", None) == 409


@pytest.mark.usefixtures("no_path")
def test_a_repair_refuses_a_malformed_or_unoffered_specialization(
    table: Table, srd_content: Seeder
) -> None:
    old = human_barbarian(primal=Skill.ATHLETICS)
    story, sheet = in_story(table, srd_content, old)
    athletics = key(Skill.ATHLETICS, PRIMAL)
    bad_domain = RpgSheetRepairRequest(
        expected_sheet_revision=1,
        remove=[athletics],
        specialization=RpgSpecializationRequestDTO(skill="survival", domain=" x"),
        confirm=True,
    )
    with pytest.raises(Exception) as caught:
        seam.run_sheet_repair(table.factory, story, bad_domain)
    assert getattr(caught.value, "status_code", None) == 422
    # An empty or mixed answer is never read as forgoing, on either route.
    for answer in (
        {},
        {"skill": "survival"},
        {"skill": "survival", "domain": DOMAIN, "forgo": True},
        {"domain": DOMAIN, "forgo": True},
    ):
        body = {"expected_sheet_revision": 1, "confirm": True, "specialization": answer}
        with pytest.raises(ValidationError, match="forgo alone"):
            RpgSheetRepairRequest.model_validate(body)
        with pytest.raises(ValidationError, match="forgo alone"):
            RpgSheetAdvanceRequest.model_validate(
                {**body, "class_record_key": BARBARIAN, "method": "fixed"}
            )
    both = RpgSheetRepairRequest(
        expected_sheet_revision=1,
        remove=[athletics],
        exchange=RpgExchangeRequestDTO(relinquish="a", replacement="b"),
        specialization=RpgSpecializationRequestDTO(forgo=True),
        confirm=True,
    )
    with pytest.raises(ApiErrorResponse) as refusal:
        seam.run_sheet_repair(table.factory, story, both)
    assert refusal.value.status_code == 422
    assert "cannot both be made" in str(refusal.value.error.detail)
    for remove, spec in (
        # Without removing the repeat, Primal Knowledge's choice is still made.
        ((), SkillSpecialization(source=PRIMAL)),
        (
            (athletics,),
            SkillSpecialization(source=PRIMAL, skill=Skill.STEALTH, domain=DOMAIN),
        ),
        # Free text the review did not offer.
        (
            (athletics,),
            SkillSpecialization(
                source=PRIMAL, skill=Skill.SURVIVAL, domain="Glacier routes"
            ),
        ),
    ):
        with pytest.raises(InvalidStateError), table.factory() as s, s.begin():
            rpg_sheet.repair(
                s,
                story,
                None,
                expected_revision=1,
                confirm=True,
                now=NOW,
                remove=remove,
                specialization=spec,
            )
    assert reloaded(table, sheet) == (1, old)
