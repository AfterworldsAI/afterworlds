# CRD Issue 15d (#231): C17 Rage and Primal Knowledge, native SIMULATED preview (review packet)

## In plain words

This is a trial run for review. **Nothing here is accepted, recorded, published or switched on.** Recorded C16 is still the selected Rules Package, at schema 28. No reader reads the new facts yet, so no roll changes.

At Barbarian 3, Primal Knowledge lets a raging Barbarian make an Acrobatics, Intimidation, Perception, Stealth or Survival check as a Strength check. In recorded C16 Rage is all prose, so a reader can't enter it, count or restore its uses, end it, or extend it. It can't offer the option either. The raw candidate in `../candidate-c17/` (revision 2) types what playing this needs, as the SRD prints it. This packet runs its nine facts through the acceptance machinery on a private copy.

**Revision 2 (10 December 2026).** This revision supersedes the five-fact preview (oracle identity `8f9d7635…`, preview file `f221c29a…`). That preview left Rage's uses, rest recovery, early end, extension and cap as prose. Its reports were removed in `1f109196`.

- **What is added:** nine facts on four components of the `classes` batch:

  | Component | Fact | Span(s) |
  | --- | --- | --- |
  | `classes.barbarian.rage/rage` | `action_economy {cost: bonus_action}` | `b95bbb21-…` |
  | `…rage/rage` | `feature_uses {count_from: classes.barbarian/progression, entitlement_key: rages, expended_per_use: 1, regain: [short_rest 1, long_rest all]}` | `337b0444-…` |
  | `…rage/strength_advantage` | `advantage` on the subject's Strength ability checks, and on its Strength saving throws | `ceaf529d-…` (one span, one expected rule) |
  | `…rage/duration` | `effect_lasts {end_of_turn, next, subject}` | `349ffdd0-…` |
  | `…rage/duration` | `effect_ends_early {when: [dons_armor heavy, has_condition incapacitated]}` | `349ffdd0-…` |
  | `…rage/duration` | `effect_extension {on_turn: next, turn_of: subject, by_one_of: [attack_roll_against_enemy, force_enemy_saving_throw, bonus_action], lasts: end of the subject's next turn}` | `349ffdd0-…`, `a7ea2279-…` (the means bullets), `345f62af-…` (the renewal) |
  | `…rage/duration` | `effect_maximum_duration {10 minutes}` | `345f62af-…` |
  | `classes.barbarian.primal_knowledge/primal_knowledge` | `check_ability_option {strength; acrobatics, intimidation, perception, stealth, survival; while_active rage/rage}` | `343b1755-…` |

- **What moves with them:**
  - Eleven `CONTEXTUAL` claims: one per fact and span. The extension claims each of its three spans.
  - Eight expected rules: one per component, family and span set.
  - Three handling moves, `prose_bound` → `mixed`: `rage`, `strength_advantage` and `duration`. Primal Knowledge was already `mixed`.
- **The format moves:** schema 28 → 29, recorded as the verified lift `5d-lift-schema-28-to-29` (commit `a5565a5f`).
  - Six new families: `effect_lasts`, `check_ability_option`, `feature_uses`, `effect_ends_early`, `effect_extension` and `effect_maximum_duration`.
  - One new vocabulary, `EffectExtensionMeans`.
- **Unchanged:**
  - The other three Rage components (`damage_resistance`, `rage_damage`, `no_concentration_or_spells`), still fact-free prose.
  - The C16 Rages column. All 810 `progression_entry` facts are kept, and `feature_uses` only points at them.
  - Primal Knowledge's skill choice.
  - Every other fact in the file.

## Identities

| Item | Identity |
| --- | --- |
| Raw candidate | `c17.json`, `0802ad76d421356f1e988ce8cab67d1107c344d2c61f7db2ca18bbcd8f593bfd` (commit `e5be140a`; supersedes `61ccf10d…`) |
| Schema-29 code and tests | commit `a5565a5f` on `crd-15d/primal-rage-play` (supersedes `64a3b573`) |
| Builder | `build_c17_preview.py`, `fd9c9316f2a0b8053a23bee4eaf689010e0216860f9b6e653d2c8cef5378bb70`. Committed in `1f109196` before the run; equal to `builder_sha256` in the report |
| Delta check | `delta_check.py`, `4008b97d334f63cb9392bcf44c0dfacedd181e6f40e9e64f8a7e760f9e16c94a` (commit `1f109196`) |
| Base: recorded C16 | `srd-5-2-1-corpus-8781d4e0-a3b-c16.json`, `6aa3ac8d43b756c51465db81e53ff9428a6b392c624dc8bcdcf92739f118a0a5`; oracle identity `7a305841…d37a`; projection `ef142713-f553-5673-8cc7-8317c0947081`. Read only |
| Schema | `5d-representation-schema-29`, `ed6ff27fe85be0593a3bc4746f47f96846b7dbf499615688d35ec1fcf699abcd` (from 28, `bc74d62b…432d`; supersedes the revision-1 hash `abf0de9d…`) |
| Accepted `classes` proposal (C15) | identity `a1da46fa…2581`, rendered `52e9acde…dbe7`, schema 27; legal under 29 |
| **C17 `classes` proposal** | identity `8656fa037be57d89493947aa32d54c88b9376f3ae133dadcb2ef1c8569b24b22`, rendered `b9e6a3ff4124cf6db9a9bb53d38c6fc6df3bc00542b13a466897545e36e76ff2` (3,043,446 bytes) |
| Report | `reports/c17-preview.json`, `2270d199c7f400bf2346304857c51e59e3e80a1e2cd6a49371bd5bb8332d3f2d` |
| Independent delta report | `reports/c17-delta.json`, `cd47e1ee51df051e49023a74ec8775d6b16341005957d372ddc21511867c0186` |
| **Preview oracle file** | `srd-5-2-1-corpus-8781d4e0-a3b-c17-PREVIEW.json`, `c4a2c82f19800acdefe36f6f2569af60f3290dac1485b80fc16591188960f9a3` (45,972,575 bytes) |
| **Preview oracle identity** | `b231e9d1962cdb82390cc3cdb454a7bf2918c0c8aef22f344efa7928dd5a8d1d` |
| Preview projection | `e43087f2-c27a-5508-83e5-9b1fd6081252`, payload hash `f9deee91e415bcd3b8f1841aad9a117069c35a193762dc4bbc2c61d58c836baa` |

The report records `base_code_revision` `8842d01f`, which is the candidate's baseline revision. The build ran on commit `1f109196`, which holds the schema-29 code (`a5565a5f`) and the committed builder. No `src/` or `tests/` file changed between `a5565a5f` and the run, so the focused test run on the schema commit still stands.

The preview oracle and the proposal live in the git-ignored `preview/`.

## The touched batch

`classes` alone is excised against its C15 proposal and re-accepted under SIMULATED evidence:
- reviewer `SIMULATION - not an Owner approval`;
- `accepted_at` `2026-12-09T00:00:00Z`.

The other 23 batches are untouched.

**Spans are found, not hardcoded.** Each fact has one or more printed needles. Each needle is searched in its component's bound spans in the pinned 5c leaves and occurs in exactly one. That span is then held to the id read from C16. The extension has three needles: the window clause, the means bullets and the renewal sentence.

**Replay control.** The same excise and accept with nothing added gives recorded C16 lifted to 29:
- the oracle identity is the same, `40ccc37c…4588`;
- everything outside the acceptance evidence is equal;
- the representation equals C16's.

## Preservation: C16 against the preview

The builder asserts this. `delta_check.py` asserts it again independently: it uses the standard library only and parses classes.md for itself. It reports "all checks passed".

| Part of the file | Change |
| --- | --- |
| Components | 3,956 before and after. Exactly the four candidate components differ, each only by its facts and the stated handling (9,628 → 9,637 facts) |
| Reused families | `action_economy` 4 → 5 and `advantage` 38 → 40: every accepted fact is kept, only the candidate's are added. `progression_entry` 810 → 810 |
| New families | 0 → 1 each of the six |
| Provenance | 52,376 → 52,387: one `CONTEXTUAL` claim per fact and span (eleven), none removed |
| Review units | `classes/barbarian` only, gaining eight rules |
| Obligations | `classes.barbarian.rage` and `classes.barbarian.primal_knowledge` only, each gaining just its new families |
| Records, prose bindings, relationships, references, spans, reference resolutions | identical |
| Lift list | C16's plus exactly `5d-lift-schema-28-to-29`, verified over all six collections |
| Acceptance rows | The other 23 batches are identical, in order. `classes` has 1 batch row, 1,028 record rows and 36 review-unit rows. Each row differs only in evidence and its rule or proposal identity, and the anchor names the C17 proposal at schema 29 |

## What the typed facts say (`native.feature_cases`)

These are read from the preview's own bytes:
- **Entry:** a Bonus Action. Each entry spends one use.
- **Uses:** counted from C16's Rages column at the Barbarian's level. The delta check reads 2, 2, 3, 3, 3, 4, 4, 4, 4, 4, 4, 5, 5, 5, 5, 5, 6, 6, 6, 6 for levels 1–20.
- **Rest recovery:** one expended use on a Short Rest, all expended uses on a Long Rest.
- **Strength Advantage:** on the subject's Strength ability checks and on its Strength saving throws.
- **Duration:** until the end of the subject's next turn.
- **Early end:** the Rage ends early if the subject dons Heavy armor or has the Incapacitated condition.
- **Extension:** on the subject's next turn, any one of three means extends the Rage to the end of the subject's following turn:
  - an attack roll against an enemy;
  - forcing an enemy to make a saving throw;
  - a Bonus Action.

  `an_extension_renews_the_typed_duration` is true: the renewal equals the typed duration.
- **Cap:** at most 10 minutes.
- **Primal Knowledge:** Strength is offered for exactly Acrobatics (normally Dexterity), Intimidation (Charisma), Perception (Wisdom), Stealth (Dexterity) and Survival (Wisdom). It is offered for none of the other 13 skills; Athletics is already Strength. The option waits on the typed entry component `classes.barbarian.rage/rage`.
- **Together:** a Strength check made under the option is a Strength ability check, so the typed Strength Advantage reads on it. The option replaces nothing, and the normal ability stays available.

## Native proofs

- **Validation:** `validate_candidate` reports 0 findings on the preview.
- **Malformed variants:** all 44 are refused, and the report holds each finding text. "No fact on its span" means the expected rule finds no such fact on its span(s), and the changed fact has no claim.

  | Variant | Findings | Refused because |
  | --- | --- | --- |
  | Entry made an Action; duration made this turn, or the start of the next; Stealth dropped | 3 each | no fact on its span |
  | Entry spends two uses; a Short Rest regains all; a Long Rest regains one; Long Rest recovery dropped | 3 each | no fact on its span |
  | Heavy-armor end dropped; Incapacitated end dropped; early end on Medium armor | 3 each | no fact on its span |
  | Cap made 10 rounds | 3 | no fact on its span |
  | Bonus Action means dropped; renewal only to this turn; window on this turn | 5 each | no fact on its spans |
  | Extension without its means claim, or without its renewal claim | 1 each | the expected rule finds no extension read from that span |
  | Strength saves made Disadvantage | 2 | the changed fact has no claim |
  | Duration to the end of a day | 8 | "lasts to the start or end of a turn, not of a day" |
  | Athletics added; a Dexterity option naming Acrobatics | 5 each | "names no skill its ability already governs" |
  | Skills out of order | 5 | "each skill once, in alphabetical order" |
  | No skills | 5 | "at least one skill" |
  | One regain row stating both one and all | 5 | "states exactly one of ['uses', 'all_uses']" |
  | Long Rest listed before Short Rest | 5 | "regain once per rest, in rest order" |
  | One early-end event naming armor and condition at once | 5 | "states exactly one of ['dons_armor', 'has_condition']" |
  | Means out of printed order | 7 | "names each means once, in printed order" |
  | Cap with an alternative end | 5 | "a longest duration names no alternative end" |
  | A second duration, option or cap | 2 each | "a component has at most one" |
  | Duration, option or uses on `glossary.dash` | 4 each | "sits only on a class feature" |
  | Option waiting on a missing component, or on a glossary rule | 4 each | "no class feature component of this release" |
  | Uses counted from a missing column (`ki_points`), or from the Rage component | 4 each | "holds no progression_entry of that key in this release" |
  | Early end or extension moved off the duration component | 2 each | "sits beside the effect_lasts it qualifies" |
  | Duration left `prose_bound` | 1 | "prose_bound handling with typed facts" |
  | Option or uses without its claim | 2 each | no provenance |
  | Strength saves without their claim | 1 | no provenance |

- **Older schemas:**
  - Declared at 28, the preview has 9 violations (0 at 29), and every one of the six new-family facts is refused under 28.
  - The three reused-family facts are admitted under 28 and 29.
  - `verify_lift` passes for 28 → 29 on recorded C16.
- **Stage, reconstruct, gate:** run in a private copy of the release store.
  - Persist, reconstruct and re-identify are clean for the preview and for C16 lifted to 29 (projection `f62faabd-…`).
  - Each passes its own publication gate and is refused against the other.

## C16 remains selected

- `committed_inputs_for` returns recorded C16 byte for byte, declaring schema 28 under the schema-29 build. C16 is the only unsuperseded claimant.
- `CERTIFIED_RELEASE` is still `ef142713-…`.
  - Every executable operation certifies on it, except `contest` (`missing_authority`, as before).
  - Every operation refuses the preview (`incompatible_certification`).
- The run left the committed oracle files and the selector files (`oracle.py`, `capability.py`, `MANIFEST.in`, `pyproject.toml`) unchanged. They are bound by digest in the report.
- **Readers:** no runtime or mapper file is edited. On the two touched records, the delivered index sees C16's one fact plus exactly the nine candidate facts (1 → 10).
- **For a later recording:** no governing set or fingerprint moves. Two records have changed components, so a recording moves `CERTIFIED_RELEASE` and those records' template digests, and must recompute them on its own head.

## How it was run

- **Private inputs**, each checked against its digest and none edited:
  - **The `classes` C15 proposal** was read in place from the C15 packet's git-ignored `preview/` in the sibling checkout `D:/AI/Claude/15d-multiclass-prerequisites/afterworlds`. That location was not among the inputs named for the task; it is bound by digest.
  - **The release store** `rel/afterworlds.db` (`9b427fff…`) and `rel/leaves.json` (`700b502b…42f7`) were read in place from `D:/AI/Claude/issue-15d-c11-native-work/inputs`.
- **Native scripts:** `common.py` and `excise.py` from the C9 native packet were used in place, unchanged, and pinned.
- **Runs:**
  - Before the run, the revision-1 outputs in `preview/` and both revision-1 reports were deleted.
  - `--dry`: passed.
  - Full build on `1f109196`: `ALL PROOFS PASSED` after 3,477 s.
  - `delta_check.py`: "all checks passed".
    - A `c17-delta.json` appeared mid-build, from a run not started from this session.
    - It was deleted and regenerated by a fresh run ("delta report written"). The bytes were identical, `cd47e1ee…`.
  - No clean-export rerun was made.

```
python review-15d-m1/native-c17/build_c17_preview.py --inputs <private inputs> --classes <classes-C15-PROPOSAL.json>
python review-15d-m1/native-c17/delta_check.py
```

Outputs are write-once: with the committed reports present, a rerun fails unless it reproduces them exactly.

## Not done (held)

Not done here:
- Codex or Owner verification and recording.
- Any selector, publication or recertification change.
- Any runtime reader of the facts: Rage entry, spending and regaining uses, early end, extension, the cap, the check option, and the refusals in `../candidate-c17/README.md`.
- Any rest operation. The typed recovery amounts have nothing to execute them yet. See the candidate README, "Genuinely open".
- Delivered-turn proof.
- A push, PR or merge.
