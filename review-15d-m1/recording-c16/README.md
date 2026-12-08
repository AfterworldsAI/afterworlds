# CRD Issue 15d (#231): C16 successor recording — approved, NOT RECORDED

## In plain words

On 8 December 2026 Codex approved C16 for recording. **Codex is the approver, not the Owner.** Codex acted under the Owner's standing delegation (*"You can approve future recordings of verified SRD data."*, the Owner's own words of 2026-12-07).

C16 types the XP each creature's stat block prints: 336 `creature_experience_points {experience_points, in_lair}` facts, one per creature profile, in four batches (`spell-descriptions` 4, `magic-items` 2, `animals` 95, `monsters` 235). The data format moves from schema 27 to schema 28.

**Nothing is recorded yet.** This folder holds the approval receipt and a prepared recorder. The recording session could not read the reviewed preview or the private inputs, which sit outside this checkout, so the recorder has not run. Recorded C15 is still the selected Rules Package.

## Approval

`codex-approval-2026-12-08.md` (`41373651…b97f`) and `codex-approval.json` hold:

- Codex's exact approval sentence and the Owner's delegation sentence, each quoted;
- the approved commit `d51179ea` (on `crd-15d/creature-xp-preview`; its later commit `263f4bb6` is outside the approval);
- the exact identities;
- the Archmage addendum, carried by digest;
- what the approval permits and does not permit.

Before the receipt was written, these were checked in this checkout against the committed packet: `c16.json` `98a0be63…2e9e`, builder `ff49936f…240f` equal to the report's `builder_sha256`, `delta_check.py` `2a0086bc…9708`, `stage_c11_proposals.py` `503d955f…35e9`, packet report `ec644eec…92e0` and delta report `e5629736…0036` both naming preview `28ab5f74…228f`, schema 28 `bc74d62b…432d`, addendum `98fe27b7…b258`, and the base, recorded C15, `f7e14a75…3595`. The recording branch is `d51179ea` plus only the C15 audit fix `7b431e10` (one test file).

Codex reported that it checked the native preview pin, an independent 336-profile inventory and the delta. Those are Codex's checks and are not repeated here.

## What the recording carries

- **Archmage.** The stat block prints 8,000 XP, and that is the payout (`../native-c16/ARCHMAGE-XP-ADDENDUM.md`). The CR/XP table's CR 12 cell prints 8,400. Both printed values are kept; the fact types 8,000. The frozen "undecided" text inside `c16.json` is superseded by the addendum, not edited.
- **In lair.** 27 stat blocks print an in-lair XP. Both printed values are typed. SRD 5.2.1 defines no lair, and nothing here decides when a creature is in one.

## Recording (pending)

`record_successor.py` will record `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c16.json`. It is the packet builder's `chain` with real evidence, nothing rebuilt:

- On recorded C15, in anchor order, each of the four batches is excised against the proposal it was last accepted from (three from C11, `monsters` from C12), and its approved C16 proposal is accepted natively. Reviewer `Codex (under Owner delegation)`. The lift `5d-lift-schema-27-to-28` is recorded after C15's lifts.
- It fails unless: oracle identity `7a305841…d37a`, projection `ef142713-f553-5673-8cc7-8317c0947081`, payload `02cecf77…62f1`, schema 28; the only difference from the reviewed preview is acceptance evidence on the four batches (4 batch rules, 7,364 record rows, 1,121 review-unit rows); the 20 untouched batches' rows equal C15's, in order; no SIMULATION residue; `validate_candidate` 0 findings; persist → reconstruct → re-identify clean; the read-only publication gate passes in a private store copy.
- Every input is read in place, read-only and pinned. It is write-once: a rerun rebuilds the file from its recorded time and must match byte for byte.

Run from this checkout's root, with Python 3.12 and the project's dependencies:

```
python review-15d-m1/recording-c16/record_successor.py \
  --preview D:/AI/Claude/15d-creature-xp-preview/afterworlds/review-15d-m1/native-c16/preview \
  --inputs D:/AI/Claude/issue-15d-c11-native-work/inputs \
  --proposals D:/AI/Claude/15d-creature-xp-preview/afterworlds/review-15d-m1/native-c16/preview/inputs/proposals \
              D:/AI/Claude/15d-combat-entry/afterworlds/review-15d-m1/native-c12/preview
```

The last directory is the C12 packet's git-ignored `preview/`, where the packet run found `monsters-C12-PROPOSAL.json` (`ac402ec0…c93c`). Confirm that location before running; the recorder takes the file by name from whichever `--proposals` directory holds it and checks its digest.

The approved preview is not rerun.

## Not done (held until the recorded file exists)

- `recorded-followup.json`.
- Selection: `oracle.SUPERSEDED_ORACLE_SHA256` gains C15's digest; `MANIFEST.in` and `pyproject.toml` ship C16 and exclude C15; `CERTIFIED_RELEASE` moves to the recorded projection. C15's bytes stay unchanged.
- Recertification on this head. The packet predicts no governing set or fingerprint moves, and the 336 creature records' template digests move. These must be computed on the head, not copied.
- The source-to-play inventory regeneration, proof re-binding and stale-input control.
- The tests that publish the certified release. Under the schema-28 build they refuse committed C15 until C16 is recorded and selected.

## Boundary

Local repository authority only. No push, PR, merge, publication or activation. No reader of the new facts; nothing awards, divides or adds XP, and nothing decides "in lair". #231 stays open, and gameplay credit stays subject to its proof and playtest requirements.
