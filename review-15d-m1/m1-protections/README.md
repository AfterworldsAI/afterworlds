# CRD Issue 15d (#231) M1: protections integration (certification and evidence)

Branch `crd-15d/m1-protections`, base `fdf3e992` (#252 merged). Nothing is
published or activated. This is evidence, not acceptance, and it closes no
inventory row.

## Scope of this integration

| Part | Where |
|---|---|
| Combat: Dark One's Blessing bystander clause (each named holder certified on its own binding), fall damage preflight, Slow Fall refused before the die | `../m1-fall-drop/README.md` |
| Sheets: invented grants, origin choices picked through sheet repair, `advance` gate (`trait_legality.py`, `services/rpg_sheet.py`, `api/rpg_sheet.py`) | `../m1-ac2/README.md` (batch 2) |
| Setup: the Sojourner's origin choice at GM-led setup (`POST /{story_id}/rpg/setup/origin-choice`, `RpgChooseOriginRequest`, `origin_choices` in `api/dto.py`, `services/rpg_setup.py` `choose_origin`, `RpgSetupPanel.tsx`, `api/client.ts`, generated `api/schema.ts`); setup writer prompt v2; ADR-015c's origin-choice operation | `../m1-origin-setup/README.md` (batch 1) |
| Sheets and setup: Divine/Primal Order role and class-list cantrips at setup and on existing sheets (`pipeline/rpg/order_roles.py`, `services/rpg_setup.py` `order_role_failures`, `services/rpg_sheet.py` `order_choices`, `RpgSheetPanel.tsx`) | `../m1-origin-setup/README.md` (batch 2) |
| Certification, versions, recertification | `recert/`, `capability.py` |
| Inventory refresh | `inventory/` |
| Docs | ADR-015b, `issue-15d-srd-playability.md`, `issue-15d-ac1-contributor-comparison.md` |

## Certification

**Gap.** `creature_attack` and `creature_save_effect` call
`fiend.bystander_gains`, which grants Dark One's Blessing's Temporary Hit
Points under `play.damage_and_healing/no_stacking_temporary`. Before this
change, only `weapon_attack` governed that rule. An override of the rule left
both creature routes certified while they applied it.

**Change (`src/afterworlds/pipeline/rpg/capability.py`).**
* That component joins both governing sets.
* `MANIFEST_VERSION` `15b-manifest-15` → `-16`: the two fingerprints were
  published under `-15` on `main`.
* `ADAPTER_VERSION` `15b-d20-19` → `-20`: runtime behaviour changed since
  `-19` was published.
* `CERTIFIED_RELEASE` is unchanged (C24): this is not a new release.
* The manifest prose for `weapon_attack`, `creature_attack` and
  `creature_save_effect` now states the bystander clause and its refusals.
* History comments are appended; none is rewritten.

**Recertification (`recert/governing_components.py`, output
`recert/governing.out.txt` (transcribed by hand from the console, since the
session could not tee), evidence `recert/governing-components.json` (written
by the script)).**
The script compares this head's `_governing` with `fdf3e992`'s
`capability.py` on the same selected C24 index, for every executable
operation (`contest` with S1, in memory). The only delta is
`no_stacking_temporary` added to the two creature routes:

| Operation | `-15` pin | `-16` pin |
|---|---|---|
| `creature_attack` | `396ff78c…` | `c0dda414…a559a78` |
| `creature_save_effect` | `dcd9befc…` | `5859189f…5f2f409` |

Every other fingerprint equals its pin. The C24 recording's own evidence
(`../recording-c24/recert/`) is not touched.

### Defect family and sibling audit

**Family:** a route that executes a shared rule its governing set omits. This
is the second round on the `_governing` hotspot (C24 added the same rule to
`weapon_attack`).

| Sibling | Disposition |
|---|---|
| `creature_attack`, `creature_save_effect` → no-stacking (bystander gain) | **patched** |
| `weapon_attack` (own drop, Retaliation, another character's attack) | already safe: `weapon_attack` governs it since C24 |
| `begin_turn`, `end_turn`, `rest` and the other operations | already safe: none calls `fiend.*`. Only `attacks.py`, `creature_attacks.py` and `creature_effects.py` call `refuse_before` / `bystander_gains`; the service only judges the Hit Point reading |
| Bystander gain reads (ability modifier, class level, Temporary Hit Points) | already safe: `_CHECK_PROCEDURE` (every operation) and `_BLOODIED_PROCEDURE` (both routes) govern them; the feature is per subject (`certify_template` in `fiend.terms`) |
| Bystander holder's own binding | **patched** (`fiend.refuse_before`). Subjects carry their own bindings (`turn.load_turn_character`); the attacker's and target's are certified for the operation (`creature_attacks.py`, `creature_effects.py`, `attacks.py`). Before the fix, holders read by `service._load_blessing_holders` were checked only through `terms()` → `certify_template` on the feature, so a holder whose binding overrode `no_stacking_temporary` would have gained without refusal. Now `refuse_before` calls `certify(operation, holder.index)` for every typed holder other than the reducer that `enemies_within_10_feet` names beside the victim, before any die. A holder stated out of range is not read. Tests: `test_fiend_c24.py::test_a_named_holder_on_a_changed_no_stacking_rule_refuses_before_any_die[weapon/bite/breath]` (`INCOMPATIBLE_CERTIFICATION`), `::test_a_holder_on_a_changed_rule_stated_out_of_range_is_not_refused[weapon/bite/breath]` (over-refusal control), `::test_a_retaliation_beside_a_holder_on_a_changed_rule_refuses_first` (Retaliation offer, refused at preparation) |
| Fall damage preflight's shared reads (`lost_first`, `hit_points`, `massive_damage`, `damage_at_0_hit_points`, `stable`) | out of scope: no manifest operation certifies a Sojourner's fall (the move is the mapper's, #211). The fall reads each rule through `damage._one`'s typed-fact check and each feature through `certify_template`. It read the same components through `take_damage` before. Certifying the move with an operation is **owner decision needed** |
| Sheet legality's grant reads (`trait_legality`) | already safe at play: the same `speed_grant` / `damage_response_grant` families are pinned in `GRANT_BASELINE` and refused by `require_grant_baseline` at the play reader; no new pin is needed |

**Tests.**
* `tests/pipeline/rpg/test_c24_certification.py`: the no-stacking tests now
  assert all three granting routes. Overridden: incompatible certification.
  Removed: missing authority. `begin_turn`, `end_turn` and `rest` stay
  certified as controls.
* The two old node IDs were renamed to say what they assert. The inventory
  refresh drops and relinks them.
* Version pins moved: `test_bounded_checks.py`
  (`test_the_certificate_binds_the_exact_release_and_versions`),
  `test_order_bonus_turn.py`, `test_roll_source_turn.py`.

## Inventory (`inventory/`)

* `protections_refresh.py`: the reviewed data. It holds the header change,
  the one generated-field change (the no-stacking row's
  `certificate_inputs`), exact `NOTE_EDITS`, and the `ADDED` / `DROPPED` IDs
  and `NEGATIVES` for four rows.
* `refresh.py`: the tool. Its input is always `fdf3e992`'s inventory
  (`git show`), so a rerun is reproducible. It:
  * rebinds every proof to `-20`/`-16`;
  * regenerates each linked AC1 sentence from the catalogue at `fdf3e992`
    and from the working catalogue, and swaps them;
  * applies the C24 refresh's negatives policy;
  * refuses any other change.
* `linked_ids.py`, `inspect_rows.py`, `ac1_counts.py`, `compare_written.py`:
  read-only helpers.

Rows touched: Dark One's Blessing, Slow Fall, `glossary.falling/fall_damage`,
and Gift of the Protectors (still `open`, partial). No disposition changes:
86 `guarded_refusal`, 5717 `open`, none `playable`.

**Dark One's Blessing row.** 30 added IDs (38 across the four rows). The last seven are the
holder-binding tests above, all declared injected controls (`NEGATIVES`): the
three override refusals, the three out-of-range controls (each also on the
house-rule binding) and the Retaliation refusal. The row's note now states
that a named holder whose own binding does not certify the operation refuses
before any die.

**Linked IDs.** `linked_ids.py` collected the eight linked test files
changed since `fdf3e992`. Only this change's two renamed IDs were absent.

**Evidence split.**
* The real run executes the touched rows' linked IDs and every linked ID in
  a test file changed since `fdf3e992`.
* The rest are carried as passed from the C24 real run
  (`.claude-pr/c24-scratch/codex-migration.log`). That run was on `-19`
  code. They are rebound to `-20`/`-16` **without being rerun**, though this
  head's runtime changed (fiend, falls, damage, service).

`tests/pipeline/rpg/test_srd_inventory.py` pins nothing that moves here.

## Run log (focused diagnostics only, 17 December 2026)

* `recert/governing_components.py`: passed after the re-pin. The first run
  refused, naming exactly the two pins.
* `scripts/run_focused_tests.py --check capability.py` passed: **28
  passed**. It covered:
  * `test_c24_certification.py`;
  * `test_certification.py`'s C24 nodes (every executable operation
    certifies on C24; an unrelated override leaves others certified; the
    grant baseline);
  * `test_bounded_checks.py::test_the_certificate_binds_the_exact_release_and_versions`;
  * `test_order_bonus_turn.py` and `test_roll_source_turn.py`.
* Ruff is clean on the changed source and tests. Black is clean on those
  and on this directory.
* `linked_ids.py`: 343 IDs collected over the eight changed linked files.
  The only absent ones are the two renamed IDs, which the refresh drops.
* `linked_ids.py` (extended): every one of the first 31 `ADDED` IDs
  collects.
* `inventory/refresh.py` (real run, temporary storage on D:,
  `.claude-pr/c25-scratch/refresh.log`): header `15b-d20-20` /
  `15b-manifest-16`; linked 1106, **run 289, not passed 0**, carried 817;
  dispositions 86 `guarded_refusal`, 5717 `open`; `inventory.json` written
  (5803 rows).
* After that run, the seven holder-binding IDs were added to
  `protections_refresh.py`:
  * all seven collect (`pytest --collect-only` on the node IDs);
  * `inventory/refresh.py --dry` passes on structure: linked 1113, run 296,
    carried 817; the negatives policy accepts the seven as declared
    injected controls.
* `inventory/refresh.py` (final real run, with the seven,
  `.claude-pr/c25-scratch/proof-write.log`): header `15b-d20-20` /
  `15b-manifest-16`; linked 1113, **run 296, not passed 0**, carried 817;
  dispositions 86 `guarded_refusal`, 5717 `open`; `inventory.json` written
  (5803 rows). This supersedes the 289-ID run above.
* mypy (strict, project config): `capability.py` clean.
* Frontend and API (integration):
  * `frontend/src/api/schema.ts` regenerated from `dump_openapi_schema`
    output through `openapi-typescript`;
  * the frontend suite on Node 22: 250 passed;
  * the API, GM-led setup (including remote access) and sheet-route tests:
    85 passed.

## Not claimed

Not claimed here:
* the full suite, coverage, pip-audit, detect-secrets and CI;
* the full `tests/pipeline/rpg/test_certification.py` (it did not finish
  within 20 minutes; only its C24-relevant nodes were run);
* Codex review;
* row closures and M1 completion;
* publication, activation and Owner acceptance.

The Graphify refresh was denied by this session's permission layer.
