# CRD Issue 15d (#231) M1: certification for the playability-evidence diff

**Current header (coordination):** branch `crd-15d/m1-playability-evidence`
on base `4625fc4f` (merge of #259, on `origin/main`). Selected release:
recorded C26 `e2a302e9-ace9-542f-93cb-ba29ed6a16ca` (unchanged). Versions:
**`15b-manifest-19` (unchanged) / `15b-d20-27` (was `-26`, on `main`)**. No
governing set, pin, fall/award pin or exclusion moves. Peers: do not edit
`capability.py` versions, governing sets or pins, or the certification tests;
leave instructions here.

This folder is evidence, not acceptance. It makes no git writes, closes no
inventory row, and records, publishes and activates nothing. The C26 oracle
and the certification scope are unchanged.

## What moved, and why only the adapter

The live diff (runtime peers' work, audited on 22 December and again after
m1-play's Protective Magic, the ASI grant reader and the stalker's attack
sight correction landed) changes runtime behavior only. For each track:

| Track | What it newly reads | Certified by | Governing change |
|---|---|---|---|
| Unmade Weapon Mastery and its count (`attacks._refuse_unmade_mastery`; `mastery_legality.choices` capped at the options offered) | the class Weapon Mastery choice's count and admitted kinds | a refusal before any die. An attack that plays without the mastery rests on that feature, and an override of it refuses through the recorded choice's override-aware schema ("the choice was made under another schema", `grants.weapon_mastery`). **Tested.** A runtime certification was tried here, found redundant and reverted. Same shape as the adapter-only Expertise guard (`-23`) | none |
| Protective Magic (`prose_holds.refuse_hit_reaction`, from `damage.preflight` on an attack roll) | the target's Reaction state (the Turn's coordination, `damage.reaction_gone`), the conditions that bar Reactions (`conditions.cannot_act`), death, and the typed 3/Day (`creature_effects.remaining`) | `glossary.reaction/reaction` governed by `weapon_attack`; condition records by every operation; the template (uses) by `template_digests(target)`, certified before any die even on the silent path. **Tested** with an Incapacitated Mage, plain then house-ruled. Coordination and counters are runtime state, not rules, and need no certificate (ADR-015b certifies rules) | none |
| Invisible Stalker in attacks (`attacks._conditions` → `_with_standing`, used by `weapon_attack` and `creature_attack`) | the template's grant; `glossary.invisible/attacks_affected` | template digest on both routes; the Invisible condition is governed by every operation. **Tested:** an override refuses a weapon attack on the stalker | none |
| Legendary Resistance (`saves.prepare`: refuse only when `failure or 1 + modifier < dc`) | the template's save override; the save rules; a natural 1 failing only an attack roll | template digest; `play.d20_tests/{saving_throws,save_dc,natural_1}`, governed by `weapon_attack`, `creature_attack` and `creature_save_effect` (tested). The other `saves.prepare` callers take a character (`rage.py`) or run inside these routes' damage (`damage.py`: Undead Fortitude, a damage save) | none |
| Archmage conditional Immunity (`defense.damage_responses`, `condition_immune`) | template facts only | template digest | none |
| Orc in a multi-operation Turn (`service`, `orc.judging`) | the preflights' own damage bounds | Relentless Endurance per subject, as before | none |
| Invisible Stalker standing Invisible at Initiative, start **and join** (`encounters._with_standing`) | the template's `CreatureConditionGrantFact`; `glossary.invisible/surprise` | template digest (`certify_template`, before the read); `glossary.invisible` is in `CONDITION_RECORDS`, governed by every operation, start and join included | none |
| Fighting Style feat through an ASI (sheet: `fighting_style._through_feat_choices`; play: `grants.fighting_style` via `through_feat_choice_rests_on`) | the ASI component's `FeatChoiceFact`, the feat's prerequisite, `level_history` | sheet: setup/revision, not an operation certificate; play: per subject (`source:` digests of the feat, the ASI record, the qualifying style feature and the class; asserted by the peer's `test_m1_asi_fighting_style_play.py`. **Tested here:** an override of any of the four records refuses with `INCOMPATIBLE_CERTIFICATION`) | none |
| Sheet repair of identical entries (`order_roles`, `mastery_legality`, `fighting_style`, `api/rpg_sheet`) | nothing new | not an operation | none |

The manifest's Capability text is not edited, following the last
adapter-only batch (`0eecdc10..ee8e56a7`, which changed only the history
comment and `ADAPTER_VERSION`). `-26` is on `main` (`4625fc4f` is on
`origin/main`), so `ADAPTER_VERSION` moves to `15b-d20-27`, with a history
line in `capability.py`.

## Recertification

`recert.py` loads `../m1-c26-cert/recert/governing_components.py` by path
(unchanged) with `BASE = 4625fc4f`. It requires recorded C26 at both ends, no
governing set, fingerprint, fall or award pin moved, every pin equal to its
recomputed fingerprint, `EXCLUSIONS` unchanged, the adapter moved and the
manifest not.

**Passed:** 25 executable operations; fingerprints moved: none; pins
differing: none (`governing-components.json`, sha
`da7af9313bcb5a6107f69001a1e3e06ede0cb8a6d00b998ee7180b2de4a3a687`;
`afterworlds` imported from this checkout's `src`).

## Tests (focused diagnostics only; coverage off; not acceptance)

New, `tests/pipeline/rpg/test_m1_evidence_certification.py`:
* `start_encounter` and `join_encounter` govern `glossary.invisible/surprise`;
  an override of it refuses the stalker's start and its join before any die
  (`INCOMPATIBLE_CERTIFICATION`). Peers' `test_standing_invisible.py` covers
  the template override;
* the three creature-save routes govern `natural_1`, `saving_throws` and
  `save_dc`;
* house-rule negatives (each plays on the source, then refuses before any
  die): an uncovered-mastery attack under an overridden Weapon Mastery; an
  ASI Archery under an override of the feat, the ASI record, the style
  feature or the class; an attack on an Incapacitated Mage under an
  overridden template; an attack on the stalker under an overridden
  `glossary.invisible/attacks_affected`.

Version literals moved to `-27`: `test_bounded_checks` (certificate),
`test_order_bonus_turn`, `test_roll_source_turn`.

| Run | Result |
|---|---|
| `test_m1_evidence_certification`, `test_bounded_checks`, `test_order_bonus_turn`, `test_roll_source_turn` | **106 passed** (first review) |
| `test_m1_evidence_certification` after the second review (with the new negatives) | **14 passed** |
| `recert.py` rerun after the second review | **passed**, same sha `da7af931…a687` |
| `test_regeneration`, `test_heroic_inspiration_award_on_published_release` | **61 passed** (16 min; first recorded run of the restated C25 holds) |
| `test_c26_certification`, `test_c24_certification`, `test_fall_certification`, `test_award_aura_certification`, and the selected-C26 nodes of `test_certification.py` (nine-record stale test, every operation on C26, grant baseline, stale template certificate, three contest tests) | **85 passed** |

Black and Ruff are clean on my files; mypy strict is clean on `capability.py`.
These runs were on the live tree. A peer's later edit to the runtime files
invalidates them only for the files it touches; the recert must be rerun if
`capability.py` changes.

## Open test pins (dispositions)

* `test_heroic_inspiration_award_on_published_release.py:145,151` already
  pins `C26_PROJECTION` on base (the old `:143,149` note is stale).
* `test_regeneration.py:208-238`: C25 is used **as C25**, a deliberate
  negative control loaded by file. Kept.

## For peers (not done here)

* **Inventory owner:** `docs/architecture/issue-15d-srd-inventory/inventory.json`
  carries `15b-d20-26` on many rows. Its proofs fail the binding check
  ("proof is not bound to the current adapter_version") **until rebound**, so
  expect `test_srd_inventory.py` and the linked-proof run to be red now.
  Rebind to `15b-d20-27` (manifest unchanged) and rerun. Also, if
  `m1-styles-inventory/styles_refresh.py` is reused, its version tuple.
* **Profiles / proofs owners:** *done* — both TAGs now name `-27`
  (`m1-proofs` literally; `m1-profiles` from `ADAPTER_VERSION`).
* **Main architecture notes:** *done* — the `-27` move is in "M1 current
  status (playability evidence …)", and both README headers name `-27`.
* **Everyone:** if a runtime file changes again, tell me here. A new read
  of a shared rule (not a subject's own template or feature record) needs a
  governing set, which would move the manifest to `-20`. Editing the
  Capability text would move it too, so the text is left unchanged by
  precedent.

## Not claimed

* the full suite, coverage, mypy on the whole tree, pip-audit,
  detect-secrets and CI;
* `test_certification.py`'s superseded C8–C25 matrices (not rerun: no pin,
  set or release moved, and the recert recomputed every pin);
* the `*_on_published_release` files other than the award one;
* Graphify (not run, per this session's instructions);
* Codex review, row closures, M1 exit and Owner acceptance; publication and
  activation.
