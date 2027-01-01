# CRD Issue 15d — recording C30 (schema 42), #231 M2

**Status at recording (2027-01-01T00:37:51Z; historical): recorded and
selected (local); not committed.** Not published, activated or certified; no
merge authority. The runtime adapter is not approved:
`capability.CERTIFIED_RELEASE` still names C29 (`a79a4d5d-…`), so
certification-gated runtime suites refuse C30 until the certification lane
moves it under its own authority.

*Since then (31 December, Pacific; local only):* the certification lane moved
`CERTIFIED_RELEASE` to C30 (`47a65e5a-…`) within the same M2 version bump
(`.claude-pr/m2-scratch/cert30.md`), and the integrated Owner route played on
a disposable C30 store (terminal 105 and browser 126 checks, none failed or
blocked). Still not committed, published or activated. Current status:
[../README.md](../README.md).

* **Recorded at** `2027-01-01T00:37:51Z` (31 December, Pacific).
* **Successor:** `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c30.json`,
  `b3f831e140b9fbfb6324bf2d0507313490f7135f147e7a8b89bc12e07817a848`, 46,760,823 bytes.
* **What it is:** recorded C29 (`c9e85683…33f1`, unchanged) carried across the
  registered lift `5d-lift-schema-41-to-42` and nothing else. Against C29 only
  `representation_schema` and `acceptance.lifts` (one appended) differ. No
  proposal, fact or acceptance edit; no re-ingestion.
* **Identity:** oracle identity `a4c01870…01ba`, projection
  `47a65e5a-ddde-50d2-9429-46f00ee1d200`, schema 42 `3bc009eb…d177`; equal to
  the reviewed preview (`native-c30/reports/c30-preview.json`).
* **Native checks** (`recorded-followup.json`, on a temporary copy of the
  configured C29 G1 store; the store's digest is checked unchanged):
  `validate_candidate`, persisted reconstruction, re-identified projection and
  the publication gate. Nothing was published.

## Why schema 42 (root cause)

Schemas 40 and 41 registered 113 `vocabulary_member` introduction-manifest
rows without a rendering, so each named no value set
(`test_schema_14_proficiency_inputs.py::test_no_vocabulary_member_row_is_rendered_without_its_closure`).
Schema 42 adds the rendering (`_SCHEMA_40_VOCABULARY_ALL`) and admits nothing:
every accepted payload is byte-identical under 41 and 42, which `verify_lift`
proves element by element. Because the schema hash covers the manifest, the
correction is a new contract, and the selected release must move to it.

## Authority

`codex-approval-2026-12-31.md`: Codex's approval, verbatim, under the Owner's
standing delegation for verified SRD data. Not personal Owner approval,
publication, activation, gameplay acceptance, adapter certification or merge.

## Order followed

1. `.claude-pr/m2-rec30/land_schema42.py`: `native-c30/schema42.patch`
   (`14020c5e…`) applied by the packet's `sandbox.apply` to the HEAD
   (`85a4f2f6`) blobs of the three files; each equals `sandbox.FILES`.
2. `record_c30.py STORE`: write-once; a second run is verify mode.
3. Selection: C29 into `SUPERSEDED_ORACLE_SHA256`; packaging, README, pins.
4. Ingestion controls: schema pins (current 42, UNMINTED 43, crossing
   41 -> 42), bounded oracle, supersession and schema identity tests.

## Reproduce

```
venv/Scripts/python.exe review-15d-m2/recording-c30/record_c30.py STORE
```

`STORE` is a configured G1 store (read only through a temporary copy). With
C30 on disk the recorder runs in verify mode and writes only `verify-rerun/`.
