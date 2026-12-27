"""The recordings appended after the Animals catalogue -- CRD Issue 5d.

Each historical recording from framing coverage through the
equipment-spell-references recording rebuilds from its recorded time over the
one before it, at its recorded bytes, and passes its own pinned check; the
committed oracle records the final ten references over the last of them.

Moved verbatim from ``test_animals_proposal.py`` (whose Animals catalogue
recording these build over), so the two modules can run on different CI
shards: together they were the slowest shard. Test bodies are unchanged.
"""

from __future__ import annotations

import hashlib

from afterworlds.ingestion.mechanical.oracle import (
    load_accepted_inputs,
    serialize_accepted_inputs,
)
from tests.ingestion.mechanical._replacement_chain import ANIMALS as ACCEPT
from tests.ingestion.mechanical._replacement_chain import (
    CHARACTER_CREATION,
    COMMITTED_SHA256,
    EQUIPMENT_CLASS_ELIGIBILITY,
    EQUIPMENT_SPELL_REFERENCES,
    FINAL_TEN_REFERENCES,
    FINITE_REFERENCE,
    FINITE_REFERENCE_ROUTES,
    FRAMING,
    PLAYING_THE_GAME,
    REFERENCE_ALTERNATIVES,
    animals_catalogue_recorded,
    character_creation_recorded,
    equipment_class_eligibility_recorded,
    equipment_spell_references_recorded,
    finite_reference_recorded,
    finite_reference_routes_recorded,
    framing_recorded,
    playing_the_game_recorded,
    reference_alternatives_recorded,
)
from tests.ingestion.mechanical._schema_pins import lifted
from tests.ingestion.mechanical.test_animals_proposal import _findings


def test_the_framing_coverage_recording_rebuilds() -> None:  # type: ignore[no-untyped-def]
    # The framing-coverage recording, rebuilt from its recorded time: the
    # Owner's one step over the Animals catalogue recording.
    recorded = framing_recorded()
    data = serialize_accepted_inputs(recorded)
    assert hashlib.sha256(data).hexdigest() == FRAMING.RECORDED_SHA256["recorded"]
    prior = animals_catalogue_recorded()
    at = FRAMING._read_back(recorded)
    assert (at,) == FRAMING.RECORDED_AT
    assert serialize_accepted_inputs(FRAMING.composed(prior, FRAMING.OWNER, at)) == data
    assert not FRAMING._approvals(recorded)
    (batch,) = [b for b in recorded.batches if b.batch_id == FRAMING.BATCH]
    assert (batch.proposal_identity, batch.rule) == (FRAMING.IDENTITY, FRAMING.APPROVAL)
    # Counts, no violations, the prior kept whole, the reviewed DELTA, and
    # no span on the unit-only leaves.
    # The version-pinned verifier judges at this build's schema, so both
    # sides are carried across the registered crossings first; the byte
    # and replay assertions above stay on the recorded artifact itself.
    FRAMING._check("recorded", lifted(prior), lifted(recorded))
    refs = _findings(recorded)
    assert len(refs) == 64
    assert all(f.startswith("reference ") for f in refs)


def test_the_character_creation_catalogue_recording_rebuilds() -> None:  # type: ignore[no-untyped-def]
    # The Character Creation catalogue recording, rebuilt from its recorded
    # times: the Owner's two native steps over the framing-coverage recording.
    # The committed file keeps it outside the five finite-reference batches.
    recorded = character_creation_recorded()
    data = serialize_accepted_inputs(recorded)
    assert hashlib.sha256(data).hexdigest() == (
        CHARACTER_CREATION.RECORDED_SHA256["recorded"]
    )
    prior = framing_recorded()
    acc_at, res_at = CHARACTER_CREATION._read_back(recorded)
    assert (acc_at, res_at) == CHARACTER_CREATION.RECORDED_AT
    assert not CHARACTER_CREATION._approvals(recorded)
    (batch,) = [b for b in recorded.batches if b.batch_id == CHARACTER_CREATION.BATCH]
    assert (batch.proposal_identity, batch.rule) == (
        CHARACTER_CREATION.IDENTITY,
        CHARACTER_CREATION.APPROVAL,
    )
    # Counts, no violations, the two cleared findings, the prior kept whole,
    # the six members and framing unit unchanged, and the reviewed DELTA.
    # The version-pinned verifier judges at this build's schema, so both
    # sides are carried across the registered crossings first; the byte
    # and replay assertions above stay on the recorded artifact itself.
    CHARACTER_CREATION._check("recorded", lifted(prior), lifted(recorded))
    refs = _findings(recorded)
    assert len(refs) == 62
    assert all(f.startswith("reference ") for f in refs)


def test_the_finite_reference_atoms_recording_rebuilds() -> None:  # type: ignore[no-untyped-def]
    # The finite-reference atoms recording, rebuilt from its recorded time:
    # the Owner's one native step over the Character Creation catalogue
    # recording. The committed file keeps it outside the two Playing the Game
    # batches.
    recorded = finite_reference_recorded()
    data = serialize_accepted_inputs(recorded)
    assert hashlib.sha256(data).hexdigest() == (
        FINITE_REFERENCE.RECORDED_SHA256["recorded"]
    )
    assert FINITE_REFERENCE._read_back(recorded) == FINITE_REFERENCE.RECORDED_AT
    assert not FINITE_REFERENCE._approvals(recorded)
    assert {
        b.batch_id: (b.proposal_identity, b.rule)
        for b in recorded.batches
        if b.batch_id in FINITE_REFERENCE.PROPOSALS
    } == {
        b: (i, FINITE_REFERENCE.APPROVAL)
        for b, (i, _) in FINITE_REFERENCE.PROPOSALS.items()
    }
    # Counts, no violations, the ten cleared findings, the nineteen other
    # batches and all 1440 resolutions kept, prose, expectations and consumer
    # reading unchanged, and the reviewed DELTA.
    # The version-pinned verifier judges at this build's schema, so both
    # sides are carried across the registered crossings first; the byte
    # and replay assertions above stay on the recorded artifact itself.
    FINITE_REFERENCE._check(
        "recorded", lifted(character_creation_recorded()), lifted(recorded)
    )
    refs = _findings(recorded)
    assert len(refs) == 52
    assert all(f.startswith("reference ") for f in refs)


def test_the_playing_the_game_atoms_recording_rebuilds() -> None:  # type: ignore[no-untyped-def]
    # The Playing the Game atoms recording, rebuilt from its recorded time:
    # the Owner's one native step over the finite-reference atoms recording.
    # The committed file keeps it outside Equipment.
    recorded = playing_the_game_recorded()
    data = serialize_accepted_inputs(recorded)
    assert hashlib.sha256(data).hexdigest() == (
        PLAYING_THE_GAME.RECORDED_SHA256["recorded"]
    )
    assert PLAYING_THE_GAME._read_back(recorded) == PLAYING_THE_GAME.RECORDED_AT
    assert not PLAYING_THE_GAME._approvals(recorded)
    assert {
        b.batch_id: (b.proposal_identity, b.rule)
        for b in recorded.batches
        if b.batch_id in PLAYING_THE_GAME.PROPOSALS
    } == {
        b: (i, PLAYING_THE_GAME.APPROVAL)
        for b, (i, _) in PLAYING_THE_GAME.PROPOSALS.items()
    }
    # Counts, no violations, the three cleared findings, the twenty-two other
    # batches and all 1440 resolutions kept, prose, expectations and consumer
    # reading unchanged, and the reviewed DELTA.
    # The version-pinned verifier judges at this build's schema, so both
    # sides are carried across the registered crossings first; the byte
    # and replay assertions above stay on the recorded artifact itself.
    PLAYING_THE_GAME._check(
        "recorded", lifted(finite_reference_recorded()), lifted(recorded)
    )
    refs = _findings(recorded)
    assert len(refs) == 49
    assert all(f.startswith("reference ") for f in refs)


def test_the_equipment_class_eligibility_recording_rebuilds() -> None:  # type: ignore[no-untyped-def]
    # The Equipment class-eligibility recording, rebuilt from its recorded
    # time: the Owner's one native step over the Playing the Game atoms
    # recording. The committed file keeps it whole under the reference-routes
    # lift and resolutions.
    ece = EQUIPMENT_CLASS_ELIGIBILITY
    recorded = equipment_class_eligibility_recorded()
    data = serialize_accepted_inputs(recorded)
    assert hashlib.sha256(data).hexdigest() == ece.RECORDED_SHA256["recorded"]
    assert ece._read_back(recorded) == ece.RECORDED_AT
    assert not ece._approvals(recorded)
    assert {
        b.batch_id: (b.proposal_identity, b.rule)
        for b in recorded.batches
        if b.batch_id in ece.PROPOSALS
    } == {b: (i, ece.APPROVAL) for b, (i, _) in ece.PROPOSALS.items()}
    # Counts, no violations, the three cleared findings, the twenty-three
    # other batches and all 1440 resolutions kept, prose, expectations and
    # consumer reading unchanged, and the reviewed DELTA.
    # The version-pinned verifier judges at this build's schema, so both
    # sides are carried across the registered crossings first; the byte
    # and replay assertions above stay on the recorded artifact itself.
    ece._check("recorded", lifted(playing_the_game_recorded()), lifted(recorded))
    refs = _findings(recorded)
    assert len(refs) == 46
    assert all(f.startswith("reference ") for f in refs)


def test_the_reference_alternatives_recording_rebuilds() -> None:  # type: ignore[no-untyped-def]
    # The reference-alternatives recording, rebuilt from its recorded time:
    # the Owner's one native action over the Equipment class-eligibility
    # recording. The committed file keeps it outside combat-damage-breaking.
    rar = REFERENCE_ALTERNATIVES
    prior = equipment_class_eligibility_recorded()
    recorded = reference_alternatives_recorded()
    data = serialize_accepted_inputs(recorded)
    assert hashlib.sha256(data).hexdigest() == rar.RECORDED_SHA256["recorded"]
    assert rar._read_back(prior, recorded) == rar.RECORDED_AT
    assert not rar._approvals(prior, recorded)
    # Counts, no violations, the thirteen cleared findings, the 24 batches
    # and all 1440 resolutions and their approvals kept, 13 resolutions with
    # 132 routes and 197 destinations, and the reviewed DELTA.
    rar._check("recorded", prior, recorded)
    refs = _findings(recorded)
    assert len(refs) == 33
    assert all(f.startswith("reference ") for f in refs)


def test_the_finite_reference_routes_recording_rebuilds() -> None:  # type: ignore[no-untyped-def]
    # The finite-reference-routes recording, rebuilt from its recorded time:
    # the Owner's one native action over the reference-alternatives
    # recording. The committed file keeps it whole.
    frr = FINITE_REFERENCE_ROUTES
    recorded = finite_reference_routes_recorded()
    data = serialize_accepted_inputs(recorded)
    assert hashlib.sha256(data).hexdigest() == frr.RECORDED_SHA256["recorded"]
    assert frr._read_back(recorded) == frr.RECORDED_AT
    assert not frr._approvals(recorded)
    # Counts, no violations, the ten cleared findings, the 23 other batches
    # and all 1453 resolutions and their approvals kept, 10 resolutions with
    # 94 routes and 121 destinations, and the reviewed DELTA.
    frr._check("recorded", reference_alternatives_recorded(), recorded)
    refs = _findings(recorded)
    assert len(refs) == 23
    assert all(f.startswith("reference ") for f in refs)


def test_the_equipment_spell_references_recording_rebuilds() -> None:  # type: ignore[no-untyped-def]
    # The equipment-spell-references recording, rebuilt from its recorded
    # time: the Owner's one native action over the finite-reference-routes
    # recording. The committed file keeps it whole.
    esr = EQUIPMENT_SPELL_REFERENCES
    recorded = equipment_spell_references_recorded()
    data = serialize_accepted_inputs(recorded)
    assert hashlib.sha256(data).hexdigest() == esr.RECORDED_SHA256["recorded"]
    assert esr._read_back(recorded) == esr.RECORDED_AT
    assert not esr._approvals(recorded)
    # Counts, no violations, the thirteen cleared findings, the 24 batches
    # and all 1463 resolutions and their approvals kept, 13 resolutions with
    # 15 routes and 62 destinations, and the reviewed DELTA.
    esr._check("recorded", finite_reference_routes_recorded(), recorded)
    refs = _findings(recorded)
    assert len(refs) == 10
    assert all(f.startswith("reference ") for f in refs)


def test_the_committed_oracle_records_final_ten_references() -> None:  # type: ignore[no-untyped-def]
    data = ACCEPT.ACCEPTED_PATH.read_bytes()
    assert hashlib.sha256(data).hexdigest() == COMMITTED_SHA256
    # The superseded release's committed file, read by path: the production
    # resolver refuses its binding.
    committed = load_accepted_inputs(ACCEPT.ACCEPTED_PATH)
    assert serialize_accepted_inputs(committed) == data
    # The Owner's one native action: the equipment-spell-references recording
    # with the ten reviewed resolutions appended, at the recorded time.
    ften = FINAL_TEN_REFERENCES
    prior = equipment_spell_references_recorded()
    assert ften._read_back(committed) == ften.RECORDED_AT
    assert (
        serialize_accepted_inputs(ften.recorded(prior, ften.OWNER, ften.RECORDED_AT))
        == data
    )
    assert not ften._approvals(committed)
    # Counts, no violations, the ten cleared findings, the 24 batches and all
    # 1476 resolutions and their approvals kept, 10 resolutions with 144
    # routes and 201 destinations, and the reviewed PROPOSAL and DELTA.
    ften._check("recorded", prior, committed)
    refs = _findings(committed)
    assert len(refs) == 0
