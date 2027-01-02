"""Committed accepted authority: resolution and selection — CRD Issue 5d.

What remains after the original 5d artifact
``srd-5-2-1-corpus-36b786d8-fa2.json`` (nine batches on the retired
PDF-geometric release) was removed under Step 5 of the Recorded Owner Decision
of 21 September 2026. Its content assertions went with it; Git history retains
them. Two properties are still current:

* the retired release's identity is refused at resolution whichever half of it
  is named, while an identity the quarantine says nothing about still gets the
  ordinary "no such binding" answer; and
* every proposal identity any committed artifact names is exactly the set the
  Owner approved, so no other proposal can be selected as authority.
"""

from __future__ import annotations

import json

import pytest

from afterworlds.ingestion.mechanical.oracle import (
    COMMITTED_ORACLE_DIR,
    committed_inputs_for,
    committed_oracle_for,
    load_accepted_inputs,
)
from afterworlds.ingestion.mechanical.proposal import (
    load_proposal,
    proposal_identity,
)
from afterworlds.quarantine import QuarantinedAuthorityError
from tests.ingestion.mechanical._replacement_chain import (
    ANIMALS_CATALOGUE,
    BATCHES,
    CHARACTER_CREATION,
    EQUIPMENT_CLASS_ELIGIBILITY,
    FINITE_REFERENCE,
    FINITE_REFERENCE_ROUTES,
    FRAMING,
    NOTES,
    PLAYING_THE_GAME,
    REMAINING,
    proposal_path,
)
from tests.ingestion.mechanical.test_oracle_succession import (
    _ACCEPTED_15C_PROPOSALS,
    _ACCEPTED_C7_PROPOSALS,
    _ACCEPTED_C8_PROPOSALS,
    _ACCEPTED_C9_PROPOSALS,
    _ACCEPTED_C10_PROPOSALS,
    _ACCEPTED_C11_PROPOSALS,
    _ACCEPTED_C12_PROPOSALS,
    _ACCEPTED_C13_PROPOSALS,
    _ACCEPTED_C14_PROPOSALS,
    _ACCEPTED_C15_PROPOSALS,
    _ACCEPTED_C16_PROPOSALS,
    _ACCEPTED_C17_PROPOSALS,
    _ACCEPTED_C18_PROPOSALS,
    _ACCEPTED_C19_PROPOSALS,
    _ACCEPTED_C20_PROPOSALS,
    _ACCEPTED_C21_PROPOSALS,
    _ACCEPTED_C22_PROPOSALS,
    _ACCEPTED_C23_PROPOSALS,
    _ACCEPTED_C24_PROPOSALS,
    _ACCEPTED_C25_PROPOSALS,
    _ACCEPTED_C26_PROPOSALS,
    _ACCEPTED_C27_PROPOSALS,
    _ACCEPTED_C28_PROPOSALS,
    _ACCEPTED_C29_PROPOSALS,
    _ACCEPTED_C31_PROPOSALS,
)

#: The retired original release, refused rather than resolved.
PACKAGE_UUID = "4458fa10-4a66-5e0e-9ecc-ea37530ad2b4"
RELEASE_VERSION = "5.2.1-corpus.36b786d8-fa2"

#: The Owner-accepted CRD Issue 2b G1 proposal, by its reviewed file and the
#: identity the Owner accepted (``.claude/review-notes/issue-2b-g1-recording/``).
G1_PROPOSAL = (
    NOTES
    / "issue-2b-g1-candidate"
    / "candidate"
    / "issue-2b-g1-equipment-PROPOSAL.json"
)
G1_PROPOSAL_IDENTITY = (
    "8a8a737b0d1e47410de86bbeca44b66522b46511e078727d20760678943b5345"
)
G1_RECEIPT = NOTES / "issue-2b-g1-recording" / "owner-acceptance.json"
#: The Owner's recorded CRD Issue 15d M1 C11 acceptance receipt.
C11_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c11" / "owner-acceptance.json"
)
#: The Owner's recorded CRD Issue 15d C12 acceptance receipt.
C12_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c12" / "owner-acceptance.json"
)
#: The Owner's recorded CRD Issue 15d C13 acceptance receipt.
C13_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c13" / "owner-acceptance.json"
)
#: The Owner's recorded CRD Issue 15d C14 acceptance receipt.
C14_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c14" / "owner-acceptance.json"
)
#: The recorded CRD Issue 15d C15 approval receipt: Codex approved it under the
#: Owner's standing delegation; the Owner did not approve it personally.
C15_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c15" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C16 approval receipt, likewise Codex's.
C16_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c16" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C17 approval receipt, likewise Codex's.
C17_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c17" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C18 approval receipt, likewise Codex's.
C18_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c18" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C19 approval receipt, likewise Codex's.
C19_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c19" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C20 approval receipt, likewise Codex's.
C20_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c20" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C21 approval receipt, likewise Codex's.
C21_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c21" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C22 approval receipt, likewise Codex's.
C22_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c22" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C23 approval receipt, likewise Codex's.
C23_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c23" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C24 approval receipt, likewise Codex's.
C24_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c24" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C25 approval receipt, likewise Codex's.
C25_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c25" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C26 approval receipt, likewise Codex's.
C26_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c26" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C27 approval receipt, likewise Codex's.
C27_RECEIPT = (
    NOTES.parents[1] / "review-15d-m1" / "recording-c27" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C28 approval receipt, likewise Codex's.
C28_RECEIPT = (
    NOTES.parents[1] / "review-15d-m2" / "recording-c28" / "codex-approval.json"
)
#: The recorded CRD Issue 15d C29 approval receipt, likewise Codex's.
C29_RECEIPT = (
    NOTES.parents[1] / "review-15d-m2" / "recording-c29" / "codex-approval.json"
)
CONDITIONS_PILOT_PROPOSAL = proposal_path("conditions-pilot")
ACTIONS_PILOT_PROPOSAL = proposal_path("actions-pilot")
REFERENCE_CLOSURE_PROPOSAL = proposal_path("reference-closure")
MOVEMENT_CLOSURE_PROPOSAL = proposal_path("movement-closure")
COMBAT_TURN_1_PROPOSAL = proposal_path("combat-turn-1")
DAMAGE_AND_HIT_POINTS_PROPOSAL = proposal_path("damage-and-hit-points")
RULES_GLOSSARY_COMPLETION_PROPOSAL = proposal_path("rules-glossary-completion")
CLASS_OPTION_CATALOGUES_PROPOSAL = proposal_path("class-option-catalogues")
#: Accepted over the replacement chain, not part of it.
SPELL_DESCRIPTIONS_PROPOSAL = NOTES / "issue-5d-spell-descriptions-PROPOSAL.json"
GAMEPLAY_TOOLBOX_PROPOSAL = NOTES / "issue-5d-gameplay-toolbox-PROPOSAL.json"
MAGIC_ITEMS_PROPOSAL = NOTES / "issue-5d-magic-items-PROPOSAL.json"


def test_an_unrelated_release_still_resolves_to_nothing() -> None:
    """Resolution is by binding, not by "there is a file in the directory".

    The quarantine is identity-scoped, so this has to be asserted from both
    sides: naming *either* quarantined field is refused even when the other
    field matches nothing, and an identity the quarantine says nothing about
    still gets the ordinary "no such binding" answer rather than an error.
    """
    with pytest.raises(QuarantinedAuthorityError):
        committed_oracle_for(PACKAGE_UUID, "5.2.1-corpus.not-a-release")
    with pytest.raises(QuarantinedAuthorityError):
        committed_inputs_for("no-such-package", RELEASE_VERSION)
    unrelated = "11111111-2222-5333-8444-555555555555"
    assert committed_oracle_for(unrelated, "5.2.1-corpus.not-a-release") is None
    assert committed_inputs_for(unrelated, "5.2.1-corpus.not-a-release") is None


def test_no_refused_candidate_is_selectable() -> None:
    """Exactly the approved proposals are named; nothing else may reach the build.

    Selection is by what a committed artifact *names*, so the check is the
    complete set of named proposal identities across every committed file —
    there is no other route by which an unapproved proposal could become
    authority.
    """
    named = {
        b.proposal_identity
        for p in COMMITTED_ORACLE_DIR.glob("*.json")
        for b in load_accepted_inputs(p).batches
    }
    assert named == {
        # The clean restart's Owner-accepted batches.
        proposal_identity(load_proposal(CONDITIONS_PILOT_PROPOSAL)),
        proposal_identity(load_proposal(ACTIONS_PILOT_PROPOSAL)),
        proposal_identity(load_proposal(REFERENCE_CLOSURE_PROPOSAL)),
        proposal_identity(load_proposal(MOVEMENT_CLOSURE_PROPOSAL)),
        proposal_identity(load_proposal(COMBAT_TURN_1_PROPOSAL)),
        proposal_identity(load_proposal(DAMAGE_AND_HIT_POINTS_PROPOSAL)),
        # (Combat, damage and breaking: replaced by the finite-reference
        # routes proposal, below.)
        # (Checks, actions and rests; core play completion and dependencies;
        # character creation foundations; spellcasting: replaced by the
        # remaining-references proposals, below.)
        # (Character origins and feats: replaced by the finite-reference
        # atoms proposal, below.)
        # (Equipment: replaced by the cited-targets proposal, below.)
        proposal_identity(load_proposal(RULES_GLOSSARY_COMPLETION_PROPOSAL)),
        # (Classes: replaced by the finite-reference atoms proposal, below.)
        proposal_identity(load_proposal(CLASS_OPTION_CATALOGUES_PROPOSAL)),
        proposal_identity(load_proposal(SPELL_DESCRIPTIONS_PROPOSAL)),
        proposal_identity(load_proposal(GAMEPLAY_TOOLBOX_PROPOSAL)),
        proposal_identity(load_proposal(MAGIC_ITEMS_PROPOSAL)),
        # The superseded ``574662e9-0ef`` file's first seventeen, regenerated
        # for that release.
        *(
            proposal_identity(
                load_proposal(NOTES / f"issue-5d-{batch}-REGEN-574662e9-PROPOSAL.json")
            )
            for batch in list(BATCHES)[:17]
        ),
        # The Monsters-corrected release: the twenty regenerated proposals
        # the Owner approved, then Monsters, then Animals, with the Equipment
        # proposal since replaced by the Owner-accepted cited-targets one and
        # eight more, Monsters among them, by the Owner-accepted
        # remaining-references ones, and the Animals proposal by the
        # Owner-accepted part-catalogue one; then the Owner-accepted
        # framing-coverage batch appended, then the Owner-accepted Character
        # Creation catalogue batch; then five proposals replaced by the
        # Owner-accepted finite-reference atoms ones, and two (Core play
        # dependencies, Monsters) by the Owner-accepted Playing the Game atoms
        # ones, and Equipment by the Owner-accepted class-eligibility one,
        # and Combat, damage and breaking by the Owner-accepted
        # finite-reference routes one, at its position.
        *(
            regenerated
            for batch, (regenerated, _) in BATCHES.items()
            if batch not in ("equipment", FINITE_REFERENCE_ROUTES.COMBAT_BATCH)
            and batch not in REMAINING.PROPOSALS
            and batch not in FINITE_REFERENCE.PROPOSALS
            and batch not in PLAYING_THE_GAME.PROPOSALS
        ),
        *(
            recorded
            for batch, (recorded, _) in REMAINING.PROPOSALS.items()
            if batch not in FINITE_REFERENCE.PROPOSALS
            and batch not in PLAYING_THE_GAME.PROPOSALS
        ),
        ANIMALS_CATALOGUE.IDENTITY,
        *(accepted for accepted, _ in EQUIPMENT_CLASS_ELIGIBILITY.PROPOSALS.values()),
        FRAMING.IDENTITY,
        CHARACTER_CREATION.IDENTITY,
        *(
            accepted
            for batch, (accepted, _) in FINITE_REFERENCE.PROPOSALS.items()
            if batch not in PLAYING_THE_GAME.PROPOSALS
        ),
        *(accepted for accepted, _ in PLAYING_THE_GAME.PROPOSALS.values()),
        FINITE_REFERENCE_ROUTES.COMBAT_IDENTITY,
        # The official-order release: the same twenty-four batches natively
        # rebound, as named by the Owner-accepted candidate (SHA-256
        # ``8a6a9a9c…``), in its batch order.
        "51d72a0e059958dd33b2912e14c628aad6c2a9c02f1af8f070b7d3dcd33cf014",
        "9241c2b876b8cee294948463d6fde415b0741e32b91fbb4301dc50e8d75f8e69",
        "d4c62a9c6a84ec60f5a483080c5c984f4175a9ec3cc1a4eb920acbe138fec323",
        "0d7648019d7d51d72fc50ea7a98709bd81561e8d68a4297dfeadf44358e5c2c9",
        "6120f64771725581d478b9bdcd29a13588ee3dd9f9776c42d2628c2ad6bf3702",
        "d96c50a32e269ae17bac1b312b643ba468ed2065e89fcfef7030ce59a55a113a",
        "6d11f46a95c5a03d519be29ccaea43895ede4930d678116c7b0615e9a24236c2",
        "ab357393ce9c3d3bcbc06e7f18ff9c6cadb13c852fdb8dce09fb0ec43737df54",
        "b11159c1f9663a28b64e1351f7c1a954cb42de2fd1e79e8818bff965f942df51",
        "252dd80fe05787a50381f8c0740e0bfbadcbf8e3799acffc722b1200190336c8",
        "cb758b9991e8a7ad859091d8d418f2204dd3a8f0eb9bc7c15fb28cf09c2b37fb",
        "96afa186fb7be74d70bd6864327efc7ad7f91ecd97dc02a7b376382233615bd2",
        "bff0773c8f2bd790265a229eafc31f03f2b920cbef7e792291f3c9750b57b037",
        "41d03ab49b5c0707c97625b94f0115a274f71cc869c5bb8b26832cd723a0e5f1",
        "390f63672ea035abb0c8f0ae2efd4cffda81753df8089daee372931b5618d728",
        "ea611567cce289a74b71a83ba26890ac09e3ba31f3ad8ed2b35a84d816d5cb78",
        "8a5add7321cd98d1d83f1761aaa91acc6504a7a2e7f1a9bbd0022f10bf81e49a",
        "54a402acd35a15887b94f286a30804a87dd32e92e91d2b075bbb2367324eed5a",
        "bc559c6ec6bd1e84a000c5656682067b24a9cd868d98440ac19ec1e61ed2c48a",
        "ba2bae69724d8948e2195ed5a0fca90132c984bcce47445d5276fb25002f238a",
        "c4a017a7909ae1198844b1117fe45c06b08b5d2ac04ee72f5f1db69be647d000",
        "38dc2df713e64a8da6a7713f19b4ecb4ce58fbd47303de2c68d2b9195b2db34f",
        "93c816fba0698f551123cac5124f161e7b1ef2c7780b8d5bd35ab42dd4205d83",
        "4783913aeda24baed59b4d5c61487f6cfb64a25563d6203ab8d6ff8c3873fb8e",
        # The same-release G1 successor (CRD Issue 2b): the Owner-accepted
        # Equipment proposal (2026-10-11), named by the reviewed proposal file.
        G1_PROPOSAL_IDENTITY,
        # The same-release CRD Issue 15c native C5 successor: the eleven
        # proposals the Owner accepted (2026-10-12) with the exact packet.
        *_ACCEPTED_15C_PROPOSALS.values(),
        # The same-release CRD Issue 15c C7 successor: the two proposals the
        # Owner accepted (2026-10-13) with the exact consolidated packet.
        *_ACCEPTED_C7_PROPOSALS.values(),
        # The same-release CRD Issue 15c C8 successor: the five proposals the
        # Owner accepted (2026-10-13) with exact C8.
        *_ACCEPTED_C8_PROPOSALS.values(),
        # The same-release CRD Issue 15b C9 successor: the four proposals the
        # Owner accepted (2026-10-14) with PR #194 and the native C9 packet.
        *_ACCEPTED_C9_PROPOSALS.values(),
        # The same-release #211 C10 successor: the four proposals the Owner
        # accepted (2026-12-03) with the native C10 creature Speed packet.
        *_ACCEPTED_C10_PROPOSALS.values(),
        # The same-release CRD Issue 15d M1 C11 successor: the five proposals
        # the Owner accepted (2026-12-05) with the native C11 packet at
        # ``e7594a3``.
        *_ACCEPTED_C11_PROPOSALS.values(),
        # The same-release CRD Issue 15d C12 successor: the one proposal the
        # Owner accepted (2026-12-06) with the native C12 packet at ``ea6e5e7``.
        *_ACCEPTED_C12_PROPOSALS.values(),
        # The same-release CRD Issue 15d C13 successor: the three proposals
        # the Owner accepted (2026-12-07) with the native C13 packet at
        # ``822b6540``.
        *_ACCEPTED_C13_PROPOSALS.values(),
        # The same-release CRD Issue 15d C14 successor: the one proposal the
        # Owner accepted (2026-12-07) with the native C14 packet at
        # ``ee894b31``.
        *_ACCEPTED_C14_PROPOSALS.values(),
        # The same-release CRD Issue 15d C15 successor: the two proposals Codex
        # approved (2026-12-08, under the Owner's standing delegation) with the
        # native C15 packet at ``7fa8d956``.
        *_ACCEPTED_C15_PROPOSALS.values(),
        # The same-release CRD Issue 15d C16 successor: the four proposals
        # Codex approved (2026-12-08, under the Owner's standing delegation)
        # with the native C16 packet at ``d51179ea``.
        *_ACCEPTED_C16_PROPOSALS.values(),
        # The same-release CRD Issue 15d C17 successor: the one proposal Codex
        # approved (2026-12-10, under the Owner's standing delegation) with the
        # native C17 revision-2 packet at ``1f109196`` (receipts ``4b2667ce``).
        *_ACCEPTED_C17_PROPOSALS.values(),
        # The same-release CRD Issue 15d C18 successor: the one proposal Codex
        # approved (2026-12-10, under the Owner's standing delegation) with the
        # native C18 packet at ``ac79c004``.
        *_ACCEPTED_C18_PROPOSALS.values(),
        # The same-release CRD Issue 15d C19 successor: the three proposals
        # Codex approved (2026-12-11, under the Owner's standing delegation)
        # with the native C19 packet at ``0087018d``.
        *_ACCEPTED_C19_PROPOSALS.values(),
        # The same-release CRD Issue 15d C20 successor: the two proposals
        # Codex approved (2026-12-12, under the Owner's standing delegation)
        # with the native C20 packet at ``a7db4c33``.
        *_ACCEPTED_C20_PROPOSALS.values(),
        # The same-release CRD Issue 15d C21 successor: the two proposals
        # Codex approved (2026-12-13, under the Owner's standing delegation)
        # with the native C21 packet at ``10e5308b``.
        *_ACCEPTED_C21_PROPOSALS.values(),
        # The same-release CRD Issue 15d C22 successor: the two proposals
        # Codex approved (2026-12-13, under the Owner's standing delegation)
        # with the native C22 packet at ``fb95b3ea``.
        *_ACCEPTED_C22_PROPOSALS.values(),
        # The same-release CRD Issue 15d C23 successor: the five proposals
        # Codex approved (2026-12-14, under the Owner's standing delegation)
        # with the native C23 packet at ``82b1cfa8``.
        *_ACCEPTED_C23_PROPOSALS.values(),
        # The same-release CRD Issue 15d C24 successor: the three proposals
        # Codex approved (2026-12-16, under the Owner's standing delegation)
        # with the native C24 packet at ``d16b6780``.
        *_ACCEPTED_C24_PROPOSALS.values(),
        # The same-release CRD Issue 15d C25 successor: the two proposals
        # whose preview Codex approved (2026-12-18 Pacific, under the Owner's
        # standing delegation), the native C25 packet run on ``fb8428f3``.
        *_ACCEPTED_C25_PROPOSALS.values(),
        # The same-release CRD Issue 15d C26 successor: the three proposals
        # whose preview Codex approved (2026-12-20 Pacific, under the Owner's
        # standing delegation), the native C26 packet run on ``ee8e56a7``.
        *_ACCEPTED_C26_PROPOSALS.values(),
        # The same-release CRD Issue 15d C27 successor: the one proposal
        # whose preview Codex approved (2026-12-24 Pacific, under the Owner's
        # standing delegation), the native C27 packet run on ``08ffd5e7``.
        *_ACCEPTED_C27_PROPOSALS.values(),
        # The same-release CRD Issue 15d C28 successor: the twelve proposals
        # whose preview Codex approved (2026-12-30 Pacific, under the Owner's
        # standing delegation), the native C28 packet committed at
        # ``b9850449`` (run on ``f13b049b``).
        *_ACCEPTED_C28_PROPOSALS.values(),
        # The same-release CRD Issue 15d C29 successor: the four proposals
        # whose preview Codex approved (2026-12-31, under the
        # Owner's standing delegation), the native C29 packet committed at
        # ``b2bad9b2`` (run on ``ec968d34``).
        *_ACCEPTED_C29_PROPOSALS.values(),
        # (C30 records the 41 -> 42 lift and names no new proposal.)
        # The same-release CRD Issue 15d C31 successor: the one proposal
        # (``combat-damage-breaking``) whose preview Codex approved
        # (2026-12-31 Pacific, under the Owner's delegation) on base
        # ``5d59a8f5``, receipt ``review-15d-m2/recording-c31/
        # codex-approval-2026-12-31.md``.
        *_ACCEPTED_C31_PROPOSALS.values(),
    }
    assert proposal_identity(load_proposal(G1_PROPOSAL)) == G1_PROPOSAL_IDENTITY
    # The identity is the one the Owner's recorded receipt accepted.
    receipt = json.loads(G1_RECEIPT.read_text("utf-8"))
    assert receipt["accepted_proposal_identity"] == G1_PROPOSAL_IDENTITY
    # The C11 identities are the ones the Owner's recorded C11 receipt accepted.
    c11_receipt = json.loads(C11_RECEIPT.read_text("utf-8"))
    assert c11_receipt["accepted_commit"].startswith("e7594a3")
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c11_receipt["proposals"].items()
    } == _ACCEPTED_C11_PROPOSALS
    # And the C12 identity the one the recorded C12 receipt accepted.
    c12_receipt = json.loads(C12_RECEIPT.read_text("utf-8"))
    assert c12_receipt["accepted_commit"].startswith("ea6e5e7")
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c12_receipt["proposals"].items()
    } == _ACCEPTED_C12_PROPOSALS
    # And the C13 identities the ones the recorded C13 receipt accepted.
    c13_receipt = json.loads(C13_RECEIPT.read_text("utf-8"))
    assert c13_receipt["accepted_commit"].startswith("822b6540")
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c13_receipt["proposals"].items()
    } == _ACCEPTED_C13_PROPOSALS
    # And the C14 identity the one the recorded C14 receipt accepted.
    c14_receipt = json.loads(C14_RECEIPT.read_text("utf-8"))
    assert c14_receipt["accepted_commit"].startswith("ee894b31")
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c14_receipt["proposals"].items()
    } == _ACCEPTED_C14_PROPOSALS
    # And the C15 identities the ones the recorded C15 receipt approved, with
    # Codex, not the Owner, as the approver.
    c15_receipt = json.loads(C15_RECEIPT.read_text("utf-8"))
    assert c15_receipt["approved_commit"].startswith("7fa8d956")
    assert c15_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c15_receipt["proposals"].items()
    } == _ACCEPTED_C15_PROPOSALS
    # And the C16 identities the ones the recorded C16 receipt approved, with
    # Codex, not the Owner, as the approver.
    c16_receipt = json.loads(C16_RECEIPT.read_text("utf-8"))
    assert c16_receipt["approved_commit"].startswith("d51179ea")
    assert c16_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c16_receipt["proposals"].items()
    } == _ACCEPTED_C16_PROPOSALS
    # And the C17 identity the one the recorded C17 receipt approved, with
    # Codex, not the Owner, as the approver.
    c17_receipt = json.loads(C17_RECEIPT.read_text("utf-8"))
    assert c17_receipt["approved_code_commit"].startswith("1f109196")
    assert c17_receipt["approved_receipts_commit"].startswith("4b2667ce")
    assert c17_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c17_receipt["proposals"].items()
    } == _ACCEPTED_C17_PROPOSALS
    # And the C18 identity the one the recorded C18 receipt approved, with
    # Codex, not the Owner, as the approver.
    c18_receipt = json.loads(C18_RECEIPT.read_text("utf-8"))
    assert c18_receipt["approved_commit"].startswith("ac79c004")
    assert c18_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c18_receipt["proposals"].items()
    } == _ACCEPTED_C18_PROPOSALS
    # And the C19 identities the ones the recorded C19 receipt approved, with
    # Codex, not the Owner, as the approver.
    c19_receipt = json.loads(C19_RECEIPT.read_text("utf-8"))
    assert c19_receipt["approved_commit"].startswith("0087018d")
    assert c19_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c19_receipt["proposals"].items()
    } == _ACCEPTED_C19_PROPOSALS
    # And the C20 identities the ones the recorded C20 receipt approved, with
    # Codex, not the Owner, as the approver.
    c20_receipt = json.loads(C20_RECEIPT.read_text("utf-8"))
    assert c20_receipt["approved_commit"].startswith("a7db4c33")
    assert c20_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c20_receipt["proposals"].items()
    } == _ACCEPTED_C20_PROPOSALS
    # And the C21 identities the ones the recorded C21 receipt approved, with
    # Codex, not the Owner, as the approver.
    c21_receipt = json.loads(C21_RECEIPT.read_text("utf-8"))
    assert c21_receipt["approved_commit"].startswith("10e5308b")
    assert c21_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c21_receipt["proposals"].items()
    } == _ACCEPTED_C21_PROPOSALS
    # And the C22 identities the ones the recorded C22 receipt approved, with
    # Codex, not the Owner, as the approver.
    c22_receipt = json.loads(C22_RECEIPT.read_text("utf-8"))
    assert c22_receipt["approved_commit"].startswith("fb95b3ea")
    assert c22_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c22_receipt["proposals"].items()
    } == _ACCEPTED_C22_PROPOSALS
    # And the C23 identities the ones the recorded C23 receipt approved, with
    # Codex, not the Owner, as the approver.
    c23_receipt = json.loads(C23_RECEIPT.read_text("utf-8"))
    assert c23_receipt["approved_commit"].startswith("82b1cfa8")
    assert c23_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c23_receipt["proposals"].items()
    } == _ACCEPTED_C23_PROPOSALS
    # And the C24 identities the ones the recorded C24 receipt approved, with
    # Codex, not the Owner, as the approver.
    c24_receipt = json.loads(C24_RECEIPT.read_text("utf-8"))
    assert c24_receipt["approved_commit"].startswith("d16b6780")
    assert c24_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c24_receipt["proposals"].items()
    } == _ACCEPTED_C24_PROPOSALS
    # And the C25 identities the ones the recorded C25 receipt approved, with
    # Codex, not the Owner, as the approver.
    c25_receipt = json.loads(C25_RECEIPT.read_text("utf-8"))
    assert c25_receipt["approved_commit"].startswith("fb8428f3")
    assert c25_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c25_receipt["proposals"].items()
    } == _ACCEPTED_C25_PROPOSALS
    # And the C26 identities the ones the recorded C26 receipt approved, with
    # Codex, not the Owner, as the approver.
    c26_receipt = json.loads(C26_RECEIPT.read_text("utf-8"))
    assert c26_receipt["approved_commit"].startswith("ee8e56a7")
    assert c26_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c26_receipt["proposals"].items()
    } == _ACCEPTED_C26_PROPOSALS
    # And the C27 identity the one the recorded C27 receipt approved, with
    # Codex, not the Owner, as the approver.
    c27_receipt = json.loads(C27_RECEIPT.read_text("utf-8"))
    assert c27_receipt["approved_commit"].startswith("08ffd5e7")
    assert c27_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c27_receipt["proposals"].items()
    } == _ACCEPTED_C27_PROPOSALS
    # And the C28 identities the ones the recorded C28 receipt approved,
    # with Codex, not the Owner, as the approver.
    c28_receipt = json.loads(C28_RECEIPT.read_text("utf-8"))
    assert c28_receipt["approved_commit"].startswith("b9850449")
    assert c28_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c28_receipt["proposals"].items()
    } == _ACCEPTED_C28_PROPOSALS
    # And the C29 identities the ones the recorded C29 receipt approved,
    # with Codex, not the Owner, as the approver.
    c29_receipt = json.loads(C29_RECEIPT.read_text("utf-8"))
    assert c29_receipt["approved_commit"].startswith("b2bad9b2")
    assert c29_receipt["approver_is_owner"] is False
    assert {
        batch: entry["proposal_identity"]
        for batch, entry in c29_receipt["proposals"].items()
    } == _ACCEPTED_C29_PROPOSALS
