# CRD Issue 15d — native C28 / schema 40 simulated preview (#231 M2), increment 13

**Status (30 December 2026): approved for recording by Codex under Owner standing delegation.** Preview `e5bc63b3…`, oracle identity `2b0287d3…`, schema 40, at `b9850449`. The approval covers the verified 270 facts and 14 qualifier groups only. It excludes the statement in `candidate/c28.json`/`reviewed.json` that creature senses were already typed in C27 (corrected in C29). It is not personal Owner approval, publication, activation, gameplay acceptance or merge authority. Recording, receipt and status: `review-15d-m2/recording-c28/`.

**Native evidence is three reports, used together** (the builder's own asserted report `reports/c28-preview.json` was never written and is not claimed):
* raw `preview/c28-preview.unasserted.json` `a7a86bb8…`, run on `f13b049b` (label SIMULATION);
* SUPPLEMENT `reports/c28-supplement-a7a86bb84366.json` `3104ae40…` from `verify_c28_report.py` `cdff8fcb…`, all assertions passed;
* delta `reports/c28-delta.json` `75f88453…`, all checks passed. Committed `delta_check.py` is LF `255f71ab…`; BUILD.md's `f30a35f6…` is the same file's CRLF form, and per Codex both give the identical report.

The rest of this file is the packet as built (review material when written).

**Ownership.** This packet owns the schema patch, the candidate, its tests and membership. The native builder (`build_c28_preview.py`) and the C27 delta are assigned separately and are not changed here; coordination is in `.claude-pr/m2-native/progress.md`.

**Packet status at increment 13 (before approval):** every obligation has exactly one status. 0 of 418 rows are **open**; 1 is **partial** (Fast Hands' magic item, M4).

## Current: increment 13, frozen at `.claude-pr/m2-native/frozen-inc13/` (supersedes inc12; `frozen-inc9` is a superseded intermediate, do not pin)

* Schema 40 hash `c983d73c93968b987cd21553eb4e258d147e1f56745619f23f9fee658667fdbd`; `schema40.patch` `67c48298…` (4803 lines; `--check patch-check21` gives export + patch == sandbox, 485 files).
* `candidate/c28.json` `8f67d580…`: 270 facts. `span_leads.json` `246fa897…`: 0 clauses without a lead.
* Ledger (`membership.json` `87f2b63d…`): 418 rows on 262 components: 316 typed, 1 partial, 23 existing, 16 runtime_only, 62 out, 0 open.
* **Codex BLOCKER :5599 corrected (inc12).** The Channel Divinity DC now sits on `classes.paladin.channel_divinity/channel_divinity`, span `1fa2affa…` [554,679).
  * `candidate/source_corrections.json` re-homes the read-only lane obligation. It is checked against the pinned C27 oracle, and derive's lane crosscheck applies it.
  * span_leads.py refuses sole-bound-span lane leads; the lane held one, this one.
  * No proposal edit, no rebind of anything accepted, no C27 change. `breaking_your_oath` now has no C28 fact and no ledger row: no input lists its GameMaster-discretion text.
* **Flight (Owner B, inc13):** `flight_rule` types 6 sentences. Flying's first sentence is `out` (C27 supporting authority, bound to no component).
  * The two batches it touches, movement-closure and reference-closure, are reproduced at their C27 anchors by `recovery/regen_closure.py`. That is the C23 rebind, with the missing chunk ids paired through recorded C27's own bindings. Tracked inputs only; write-once; pinned in `reviewed.json`.
* **Gear (inc12): new `gear_rule`; `light_emission.cone`.** The 26 gear clauses open at inc11 are now:
  * 22 typed (21 `gear_rule` facts on 16 items, plus the Bullseye Lantern's Cone);
  * 3 `out` (descriptions);
  * 1 `runtime_only` (a spike's scene outcome).
* Checks:
  * `validate_c28.py` reports the candidate valid, with 17 seeded mutations each refused.
  * All 78 focused tests in `tests/test_schema40.py` pass.
  * ruff and black are clean; mypy --strict is clean on the sandbox modules, derive_c28, span_leads, membership, validate_c28 and regen_closure.
  * These are focused diagnostics only; no CI.
* Readings for Codex (not settled): 44 `readings_to_check` in `candidate/reviewed.json`.
* Full detail and builder-lane action items: `.claude-pr/m2-native/progress.md`, in the "increment 13", "12", "11", "10" and "8" entries. Builder action: `delta_check.py:2588` and BUILD.md:247 still place the DC on `breaking_your_oath`; the two new batches need pinning in the build.

**Everything below is the increment 4 record (`frozen-inc4`), kept as history. Its figures are not current.**

## Inputs (pinned)

| Input | Pin |
| --- | --- |
| Base REV | `98469ace` (#266 merge). `src/afterworlds/ingestion` is identical at `55682ce8`. |
| Recorded C27 oracle | `srd-5-2-1-corpus-8781d4e0-a3b-c27.json` `919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b`, schema 39 |
| Schema 40 hash | `2a106bdf87cc84fbfd035e9df69e21aa8a26a0e650a30695ed1fe4e8bf0524f2` |
| `schema40.patch` | `c5b13ec1da6f1580e45115a475d88f4d435fd17e7396f2909b64e877f5ad2a8a` (2198 lines). Frozen copies of this increment, with `SHA256SUMS`: `.claude-pr/m2-native/frozen-inc4/` |
| c28-source lane / supplement (read only) | hashes recorded in `candidate/membership.json` `inputs` and `candidate/span_leads.json` |
| Recovered renders | `review-15d-m2/recovery-c28/out/`: conditions-pilot `c1929b0a…`, equipment `5eb398b6…`, core-play-completion `dc94ebd7…`. `review-15d-m1/recording-c23/recovery/out/`: rules-glossary-completion `d184f15c…` (identity `38dc2df7…` recomputed with the sandbox `load_proposal`, equal to C27's anchor). |

## What schema 40 adds (`schema40.patch`, six files)

**Families (25):** extra_damage_dice, weapon_set_benefit_gate, bonus_action_grant, damage_die_option, ability_substitution, unarmed_strike_option, grapple_escape, failed_check_bonus, feature_use_cost, rest_benefit, hit_point_dice_spend, unmoved_this_turn_requirement, hit_damage_reduction_reaction, feature_save_dc, creature_detection, healing_pool, perception_rule; new in increments 3-4: **option_use_cost, character_size, grapple_rule, hit_point_rule, item_uses, item_stabilization, half_speed_unprovoked_move, save_rider**. (`derive_c28.py` `NEW_FAMILIES` is the list the derivation asserts.)

**Fields on accepted shapes**, each omit-when-empty so accepted keys and payloads do not move: `action_allowance.instead_of` / `excluding`, `healing.plus_class_level`, `critical_hit_rule.made_with`, `Applicability.perception` / `target_role`.

**New members on old vocabularies**, each refused under 39: `AllowanceScope.attack_action_on_own_turn`; `ApplicabilityKind` perception, target_role, roller_within_feet; `Sense.darkvision`.

**New vocabularies:** SubstitutedRoll, RestBenefitKind, ShoveOutcome, DetectionReveal, PerceptionRelation, TargetRole, PerceptionRule, GrappleRule, HitPointRule, FeatureEvent.

**Lift and validation:** `5d-lift-schema-39-to-40` (rationale is count-free and names the categories). Placement per family (see progress.md table). Fixed in increment 4: the rule families' placement check filtered a list that never held them, so a misplaced or repeated `perception_rule` passed; it now scans every fact, and `perception_rule` is admitted on glossary rules **and conditions** (Invisible is a condition record). Regression-tested.

## Candidate (`candidate/c28.json`)

99 facts and 11 fact qualifiers on 72 fact components (67 handling moves), 9 batches.

* **A, conditions:** qualifiers on accepted facts (Blinded/Deafened, Dodge, Frightened, Grappled's target exception, Invisible, Hide, Prone, play.exploration and glossary Lightly Obscured); `perception_rule` for Hide and Invisible; Prone attacks-against.
* **B, Codex SRD readings** (not Owner choices): Divine Sense costs one Channel Divinity use (:5588-90), typed as Channel Divinity's **`option_use_cost`** naming `divine_sense`, on Channel Divinity's own span; no fact cites another component's span. Sacred Weapon's printed cost. Improved Critical 19 for weapons and Unarmed Strikes only (:4793).
* **B1, B2, C1:** Uncanny Metabolism restoration; Flurry and Stunning Strike Focus costs (partial); Jumper; Cunning Strike DC; Fast Hands Utilize (partial); Draconic Flight once per Long Rest; Darkvision ×6; Gnomish Cunning; Brave; Fey Ancestry.
* **D0:** glossary Heavily/Lightly Obscured restating play.exploration's accepted payloads (batch rules-glossary-completion).
* **D1:** `character_size` ×9; One Grapple per Hand `grapple_rule` ×3; Temporary Hit Points and Dead `hit_point_rule` ×6; Healer's Kit `item_uses` 10 + `item_stabilization` (Utilize, 1 use, Stable, at 0 HP, no check).
* **D2:** `half_speed_unprovoked_move` for Tactical Shift, Remarkable Athlete and Withdraw, each keyed by its printed event. One fact per move, not a separately qualified allowance and exemption.
* **D3:** `save_rider` for Push, Topple, Poison and Trip (success has no effect), with each DC by reference to a `feature_save_dc`. Stunning Strike's rider is held out whole, because its success also has an effect (open, `RIDER_SUCCESS`).

**Rulings** (`reviewed.json`): `codex_srd_readings_c28` (Divine Sense, Improved Critical) and `owner_choices_c28`, which holds only Lay on Hands `cure_combines_with_amount` (27 Dec) and multiple grapplers choice A (30 Dec, as relayed): each Grappled instance applies separately, so two grapplers give Disadvantage once, even against either. A new reading for Codex: Open Hand's Push/Topple DC is the Monk's Focus DC (:5082).

## Membership (`candidate/membership.py` → `membership.json`)

There are 326 rows on 214 components: the lane and supplement `new_fact` clauses (267), plus the supplement's own 59 existing/runtime_only/out rows. **typed** is derived from the clauses that `c28.json` cites, never declared. `existing` is verified against recorded C27 payloads.

| Status | Rows |
| --- | --- |
| typed | 117 |
| partial (Flurry's two strikes, Sacred Weapon's imbue, Stunning Strike's trigger, Fast Hands' Magic limb) | 4 |
| existing | 18 |
| runtime_only (supplement) | 6 |
| out (supplement) | 37 |
| open (named blocker) | 144 |

The largest open families:
* ITEM_USE: 41 rows (per-item rules for oil, rope, torch and the rest, plus improvised weapons and the Search/Study tables);
* OPTIONS_FEATURE: 16;
* CATALOGUE: 14;
* SENSE_RULE: 10;
* SPELLPREP: 8;
* LIGHT: 6.

The rest are small groups (BREATH, ACTIVATED, TARGET_STATE, BYREF, CHOICE, RIDER, and others). `membership.py` flags 22 typed clauses cited by sub-span; all were inspected this increment. Each is fully covered except for heights in the size lines, which are description.

## Commands (checkout root, local venv)

```
venv/Scripts/python.exe -I review-15d-m2/native-c28/candidate/derive_c28.py
venv/Scripts/python.exe -I review-15d-m2/native-c28/candidate/validate_c28.py
venv/Scripts/python.exe -I review-15d-m2/native-c28/candidate/membership.py
venv/Scripts/python.exe -I review-15d-m2/native-c28/candidate/span_leads.py
venv/Scripts/python.exe -I review-15d-m2/native-c28/make_patch.py --check <new empty dir>
venv/Scripts/python.exe -I -m pytest -q -p no:cacheprovider -c review-15d-m2/native-c28/tests/pytest.ini review-15d-m2/native-c28/tests/test_schema40.py
```

## Evidence at this head (offline only)

* **derive:** 99 facts and 11 qualifiers, in 9 batches. Each batch has exactly one accepted render, bound to its anchor and re-hashed.
* **validate:** valid. 17 seeded mutations each refused. Re-derivation is byte for byte.
* **tests:** 55 pass, including:
  * **replay with no missing qualifiers:** C27 plus every C28 fact and qualifier is emitted by projection and rebuilt by the oracle loader identically, and each qualifier's applicability is rebuilt by persistence's row loader unchanged;
  * the relocated Divine Sense cost and its relational refusals;
  * D1-D3 as printed, with their shape, placement and relation refusals;
  * the perception_rule placement regression.
* **patch:** export at 98469ace plus `schema40.patch` reproduces the sandbox exactly (485 files), checked in the new empty dir `patch-check8`; oracle, persistence and projection are included.
* **span_leads: passes (exit 0).** All 110 rows have a lead on their own component, with no cross-component lookup. `span_leads.py` gained an SRD-derived fallback outside this lane; its only two derived leads are :5588 ×2 → `channel_divinity` span `83a80dcc…`. Leads are not proof; the builder's span search proves each needle.
* **Black / Ruff / mypy strict:** clean on the six sandbox files and the packet's candidate scripts and tests.

## Residue

1. The 142 open rows (see above). They are next in this lane's priority order: species traits (Adrenaline Rush, Powerful Build, Large Form, Stonecunning, Breath Weapon), then the remaining attack riders (Addle, Stunning Strike whole, Reckless, Frenzy, Colossus Slayer, Savage Attacker, Grappler).
2. **Runtime interface not yet consumed** (progress.md): no runtime reads any schema-40 family yet, so every guard stays. `attacks.py` reads only `AUTOMATIC_ON_HIT`.
3. Builder lane: pin increment 4, using the answers and the per-family SRD table in progress.md.

Graphify refresh was skipped: it writes `src/graphify-out`, outside the allowed directories.
