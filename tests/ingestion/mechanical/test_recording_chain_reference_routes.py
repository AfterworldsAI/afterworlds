"""The reference-routes recordings and the final ten references -- CRD Issue 5d.

The reference-alternatives, finite-reference-routes and
equipment-spell-references recordings each rebuild from its recorded time over
the one before it, at its recorded bytes, and pass their own pinned check at
the current schema; the committed oracle records the final ten references over
the last of them.

Moved verbatim from ``test_recording_chain_after_animals.py`` (itself moved
from ``test_animals_proposal.py``) so the two halves of the chain can run on
different CI shards: together they were the slowest shard. Test bodies are
unchanged.
"""

from __future__ import annotations

import hashlib

from afterworlds.ingestion.mechanical.oracle import (
    load_accepted_inputs,
    serialize_accepted_inputs,
)
from tests.ingestion.mechanical._replacement_chain import ANIMALS as ACCEPT
from tests.ingestion.mechanical._replacement_chain import (
    COMMITTED_SHA256,
    EQUIPMENT_SPELL_REFERENCES,
    FINAL_TEN_REFERENCES,
    FINITE_REFERENCE_ROUTES,
    REFERENCE_ALTERNATIVES,
    equipment_class_eligibility_recorded,
    equipment_spell_references_recorded,
    finite_reference_routes_recorded,
    reference_alternatives_recorded,
)
from tests.ingestion.mechanical.test_animals_proposal import _findings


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
