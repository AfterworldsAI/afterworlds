# C23 recording (#231): recorded and selected

**Status (2026-12-14).** Codex approved C23 under the Owner's standing delegation; the Owner did not approve it personally. The receipt is `codex-approval-2026-12-14.md`; its machine copy is `codex-approval.json` (`66a81ccf…940f`), with `approver_is_owner` false. C23 is recorded, verified, selected and recertified, and committed on `crd-15d/m1-contributors` (recording `84ef589f`; inventory `31bb5c8b`). Not pushed, published or activated.

| | |
|---|---|
| Successor | `src/afterworlds/ingestion/mechanical/oracles/srd-5-2-1-corpus-8781d4e0-a3b-c23.json`, SHA-256 `feef6b38…224c`, 46,074,305 bytes, recorded 2026-12-14T17:29:59Z |
| Base | recorded C22 `294a6e72…9f26` (projection `b5bfe933-…`, schema 34), now superseded by digest and kept byte for byte |
| Identity / projection | `a2893720…20c7` / `4e35ede4-abc9-50bb-8e96-cb8a4942b8b1` (payload `4337fa08…a69b`) |
| Schema | `5d-representation-schema-35` (`be0a9e57…5787`), lift `5d-lift-schema-34-to-35` |
| Approved packet | `../native-c23/` at `82b1cfa8`; reviewed preview `5b6490d5…626c` (a simulation, preserved) |
| Touched batches | `actions-pilot` (`51d72a0e…` → `30f0358b…`), `class-option-catalogues` (`6d11f46a…` → `f251bfdd…`), `checks-actions-rests` (C19 `85077446…` → `5a0c4b65…`), `character-origins-feats` (C22 `0fc722d1…` → `6f1c9778…`), `classes` (C22 `561a7651…` → `8a4242b9…`) |

C23 types 11 facts on 8 components:

- 7 in the six families new in schema 35:
  - Retaliation's `damage_triggered_attack`;
  - Luck's and Heroic Inspiration's `die_reroll`;
  - the one-die `advantage_die_alteration_limit`;
  - the Unarmed Strike's `attack_reach`, `effect_option_choice` and `formula_attack`.
- 4 in accepted families:
  - Retaliation's Reaction (`action_economy`) and one attack (`action_allowance`);
  - Heroic Inspiration's cost (`resource_expenditure`, new `ExpendableResource` member `heroic_inspiration`);
  - Gift of the Depths' Swim Speed (`speed_grant`).

There is no applicability. Seven `prose_bound` components move to `mixed`; Retaliation was already `mixed`.

Only the touched batches' reviewer, time and rule differ from the preview. The other nineteen batches' rows equal C22's.

## Recovered proposal inputs

`actions-pilot` and `class-option-catalogues` were last recorded from proposals not held in the repository. `recovery/regen_rebind.py` reproduces both from tracked inputs, with no pickle and no private data:

- the inputs are the tracked REGEN proposals plus the pinned identifier map `recovery/rebind-map.json` (`b55cfd03…2832`, old and new bindings and chunk-id pairs only);
- the new binding is checked against the tracked release-order recording;
- identity and schema are checked against C22's `schema_anchors`, and each rendered SHA-256 is pinned;
- output goes to the git-ignored `recovery/out/`, write-once.

The recorder then reloads each file with its anchored identity.

## Evidence

- `record.out.txt`, `recorded-followup.json` (`a9ebecee…164e`): the record run.
  - Every pin matched, and `validate_candidate` reported 0 findings.
  - Reconstruction was clean: identical payload, and the reidentified projection was the same.
  - The publication gate passed.
- `verify-rerun/` (`recorded-followup.verify.json` `04193a9e…4504`, `verify.out.txt`): the same command in verify mode against the recorded file. The successor SHA is the same.
- `recert/diagnostic-variant-input.json` (`230b556c…43c8`): frozen while C22 was still selected, from `test_retaliation:typed_index`.
- `recert/behaviour-matrix.json` (`971282e5…7495`) with `matrix.out.txt`. The first run refused only because `READERS` was empty by design. The observed readers were reviewed and pinned, and the rerun passed. Every other check passed on both runs:
  - added facts equal the candidate's;
  - none removed;
  - no applicability;
  - handling equals the 7 moves;
  - new-family facts 0 → 7;
  - the frozen variant equals the recording.
- `recert/governing-components.json` (`d1c6d94b…e4ff`) with `governing.out.txt`, run after the capability session switched `CERTIFIED_RELEASE`. Recertification passed:
  - every manifest pin equals the recomputed fingerprint;
  - every moved governing set changed only among C23's 8 components;
  - no stale C22 template digest is stored in `src/` or `tests/`.

  All 25 executable operations' governing sets and fingerprints moved, and all 25 are re-pinned under the unpublished `15b-manifest-14`. The adapter is `15b-d20-18` for this whole unpublished PR, play changes after it was set included. The packet, under its head's `capability.py`, did not see this move. It comes from the capability session's changes: every operation now governs the `play.d20_tests` reroll components, and `weapon_attack` governs the Unarmed Strike and Retaliation's Reaction.

## Runtime on C23

- Owner, 14 December 2026:
  - the Sojourner is offered Retaliation, and Sojourn never takes it for them;
  - the GameMaster determines when the source exceptionally stays hidden (`source_remains_hidden`);
  - successful ambushes and plot information are preserved: the question is anonymous. It may indicate proximity but hides the source's identity and plot facts, and an offer that is not triggered leaves only a hidden record.
- Halfling Luck and Heroic Inspiration execute as post-roll rerolls (`rerolls.py`), so the 13 December Luck refusal is superseded.
- Codex's engineering readings (no Owner approval needed):
  - Luck rerolls a 1 on either die;
  - a reroll chains only on the same die;
  - temporary Hit Points absorbing damage still trigger Retaliation;
  - hidden rolls take Luck, and Heroic Inspiration follows its standing preference.
- Still held: other rerolls, feature Reactions other than Retaliation, and the Unarmed Strike's Grapple and Shove options.

## Selection

These changes select C23:

- `oracle.SUPERSEDED_ORACLE_SHA256` adds C22 `294a6e72…`;
- `MANIFEST.in` and `pyproject.toml` ship C23 and exclude C22;
- `oracles/README.md`;
- the publication, packaging, selector, succession, committed-authority, subclass-refusal and XP-advancement pins;
- the selected-release pins C21's recording also moved: `movement_support.py`, `test_creature_reward_family`, `test_initiative_roster`, `test_sunlight_determination`.

`capability.CERTIFIED_RELEASE` was switched to `4e35ede4-…` by the capability session, coordinated through `.claude-pr/c23-scratch/recorded.md`.

`test_subclass_refusal_at_authority_seams` now reaches schema 35's tuple fields through the recorded facts: Retaliation's `made_with` and the Unarmed Strike's `options`.

## Approval wording

The relayed sentence is "Under standing Owner delegation Codex, not Owner, approves C23 …". `guard.py` admits exactly that opening disclaimer. Any other negation still refuses as hedged, and `tests/test_guard.py` covers both directions.

## Boundary

- Owned by the capability session and not edited here: `capability.py`, its manifest and fingerprints, `GRANT_BASELINE`, and `tests/pipeline/rpg/test_certification*` (with `test_bounded_checks`' manifest version).
- The inventory and `test_srd_inventory.py` bind C23, written by the M1 contributor migration (`../m1-contributors/inventory/`) and committed at `31bb5c8b`.
- `test_gift_of_the_depths` runs on C23 with C22 as a pinned historical control.
- `docs/architecture/issue-15d-srd-playability.md` records C23 in "C23: recorded and selected". It also marks the 13 December Retaliation, Luck and Heroic Inspiration tradeoffs as superseded.
- The C22 evidence, the C23 candidate and the native packet are unchanged.
