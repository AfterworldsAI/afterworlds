# C18: Rage's Heavy armor entry restriction (CRD Issue 15d, #231)

**Status: raw candidate, derived from recorded C17. Nothing is accepted, recorded, installed or switched on.**

- `c18.json` is SHA-256 `0bf62b43f16eaf2dafc30c27c275bf02372ef067f7408e382e4fca32f3d1840e`. It was derived on the merged head `b6f3e083` from recorded C17 `cd9c2d58a1fa6f8b8c2094241aa497c0ac984576f22702d3e07285071833cda3` (commit `b1454de0`).
- `validate_c18.py` passes all 16 checks, including `base_is_the_recorded_c17`; its output is `validation.json`.

## In plain words

C17 typed how Rage is entered, counted, ended, extended and capped, but left one clause of `classes.md`:236 as prose: *"You can enter it as a Bonus Action **if you aren't wearing Heavy armor**."* C18 types that clause, and nothing else.

| Component | Fact | Source |
| --- | --- | --- |
| `classes.barbarian.rage` / `rage` | `effect_entry_restriction {refused_while_wearing: heavy}` | `classes.md`:236 "if you aren't wearing Heavy armor" |

It sits beside C17's `action_economy {cost: bonus_action}`, the entry it restricts. `rage/rage` is already `mixed` in C17, so no handling moves.

## Wearing is not donning

| | C17 (unchanged) | C18 (new) |
| --- | --- | --- |
| Line | :250 "it ends early if you **don** Heavy armor" | :236 "if you aren't **wearing** Heavy armor" |
| Kind | an event while Rage is active | a state, checked once at entry |
| Fact | `effect_ends_early` `when: [{dons_armor: heavy}, …]` on `rage/duration` | `effect_entry_restriction {refused_while_wearing: heavy}` on `rage/rage` |
| Placement rule | beside its `effect_lasts` | beside its `action_economy` entry |

Neither fact implies the other. The tests in `tests/ingestion/mechanical/test_feature_effect_facts.py` show:
- **Positive:** both on Rage together are clean.
- **Contrary:** each is refused on the other's component, by its own placement rule.
- **Either dropped:** the other stays clean.
- **Shapes:** neither shape can carry the other's field (`dons_armor` on the restriction, `refused_while_wearing` on an early end).

## Schema 30

Commit `8811b6de`. One family, `effect_entry_restriction`; type `EffectEntryRestrictionFact`, field `refused_while_wearing: ArmorCategory`. It reuses the accepted `ArmorCategory` and mints no vocabulary. Lift `5d-lift-schema-29-to-30`; hash `520db38e578c947e20810fd2cd1d7f0d35aa27d2dd9c7a77c549f6c6291d5f78`. Schema 29 (`ed6ff27f…`, bound into the approved C17 preview `c4a2c82f…`) is unchanged.

**Relational rules:** class feature only; at most one per component; beside an `action_economy`. There is no intrinsic rule, because the vocabulary is closed.

**Why a new family** (`reviewed.json` › `nearest_accepted_families`):
- `action_economy` would need a field on an accepted family.
- `effect_ends_early` is the donning event.
- `Applicability`/`fact_qualifiers` need a new kind and field on an accepted shape, and would condition the cost, not entry.
- `armor_training_penalty` is untrained wearing.
- `action_restriction` bans a slot.
- Fast Movement (:296) and Unarmored Defense are fact-free prose.

## Source, supersession and Rules Package overrides

- **Source.** In the Classes chapter only :236, :250 and :331 pair Rage with Heavy armor. Only :236 is about wearing; :250 and :331 are about donning. :331 (Persistent Rage, Barbarian 15) replaces the early end, not the entry. No line lifts or changes the entry restriction, so :236 is its only source.
- **Supersedes C17's prose.** C17's `left_prose_bound` entry for :236 (clause "if you aren't wearing Heavy armor") is the one entry C18 removes. Every other C17 prose and outside entry stands. `validate_c18.py` checks this against the pinned `candidate-c17/c17.json` (`0802ad76…`).
- **Rules Package overrides.** Here "override" means an override in `services/rules_authority`, which gives the effective view. That path's final-state check did not ask the feature-effect placement rules. A house rule disabling Rage's Bonus Action entry would have left the restriction standing alone, and one disabling the duration would have orphaned C17's donning end. Fixed in `fix(rules): keep feature-effect placement under Rules Package overrides`: both paths now ask `validation.feature_effect_placement_violations`, and `tests/services/rules_authority/test_feature_effect_override_placement.py` covers it. Removing either armor rule alone stays legal.
  - **Open:** whether the runtime reads the restriction from the effective (override-applied) view is for the runtime integration to prove.

## No fabricated base

The base is the recorded `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c17.json`. It is not on `crd-15d/c17-record-and-certify` yet: at the last check that branch was at `3ace8468`, a digest baseline. Its digest will differ from the preview's `c4a2c82f…`, as C15's did.

- `derive_c18.py` refuses a missing base. It also refuses any base that is not schema 29, lacks any of C17's nine facts, or already has an entry restriction. A non-recorded base may be written only outside this directory, marked `dry_run_base`.
- `validate_c18.py` fails `base_is_the_recorded_c17` on such a file. `--dry-run` skips only that check, and only for a candidate outside the packet.

**Dry run against the approved C17 preview** (`c4a2c82f…`, read in place): derive passes. Validate passes 15 checks, with the base check marked "NOT CHECKED: dry-run base". Without `--dry-run` it fails on the base, as intended. No output of the dry run is committed.

## Run on recorded C17

These ran on the merged head `b6f3e083`. `c18.json` and `validation.json` are committed in `fd0904ff`. The native preview built and passed; see `../native-c18/README.md`.

```
python review-15d-m1/candidate-c18/derive_c18.py
python review-15d-m1/candidate-c18/validate_c18.py
```

## Not done

Codex verification. Any runtime reader. Acceptance, recording, selector or publication of C18. A push.
