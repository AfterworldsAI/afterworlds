# CRD Issue 15d (#231) M1: certification for the creature-reactions batch

**Current header (coordination, for inventory planning):** branch
`crd-15d/m1-creature-reactions` on base `51525934` (merge of #260, on
`main`). Selected release: recorded C26 `e2a302e9-ace9-542f-93cb-ba29ed6a16ca`
(unchanged). Versions: **`15b-manifest-20` (was `-19`) / `15b-d20-28` (was
`-27`)**, one move each for every M1 change on this branch (m1-split,
m1-hit, m1-reactive incl. Hydra Reactive Heads, m1-burst, m1-contract,
m1-more). **Nine operation fingerprints move** (below); no fall or award pin,
exclusion or C26 authority moved. Peers: do not edit `capability.py`
versions, governing sets or pins, or the certification tests; leave
instructions here.

Evidence, not acceptance. No git writes, no row closed, nothing recorded,
published or activated. Graphify not run (no global rebuild per assignment).

## Why the manifest moves (it was required)

Burst of Ingenuity (`burst.answers`) lets a check, save or Initiative roll
while the Sphinx of Wonder's Reaction is spent (`damage.reaction_gone`). That
silent result rests on the Reaction rule. Before this change only the attack,
save-effect, move, Ready, door and decline routes governed
`glossary.reaction/reaction`, so the check routes did not.

**Probe (`probe_reaction_gap.py`, before the change):** a named Athletics
check beside a spent sphinx rolled on the source *and* rolled with
`glossary.reaction/reaction` overridden: a silent result on an unsupported
override. Precedent for governing a spent-Reaction read: `creature_save_effect`
(Retaliation, C23) and the `slow_fall_reaction` pin.

**Change (`capability.py`):** `_ROLL_REACTION_OPERATIONS` adds
`glossary.reaction/reaction` to the nine operations whose rollers
`burst.rollers` reads and which lacked it:

| Operation | Fingerprint `-19` → `-20` |
|---|---|
| `fixed_dc_check` | `3317ad68` → `7f106450` |
| `difficulty_check` | `899afeef` → `ae5d7b66` |
| `tool_check` | `86fef704` → `2f01c1d7` |
| `initiative` | `201684cb` → `35a4a433` |
| `stabilize` | `deac4ee3` → `2ceba044` |
| `contest` (S1, in memory) | `787bcf64` → `eff11c52` |
| `start_encounter`, `join_encounter` | `e6ac7bf9` → `0695640d` |
| `begin_turn` (a dying subject's death save) | `cc8b7c90` → `4e35f368` |

The other executable operations roll nothing Burst can answer
(`death_saving_throw` is refused when named alone, `adapter.py`:902; its
save is delivered by `begin_turn`) and stay
unchanged; the attack and save-effect routes governed it already. A history
line in `capability.py` records the move and the batch's runtime changes.

## Audit of the other reads (no further governing change)

| Track | New read | Certified by |
|---|---|---|
| hit_reactions (Parry ×7, Riposte, Whirlwind, Redirect, Antennae, Deflect Missile, Protection) | holder template via `_recorded` → `defense.template` (target and bystander guardian); Reaction state; conditions; typed Recharge | template per read (**tested**: Knight spent, guardian stated `[]`); `glossary.reaction` governed by both attack routes; condition records by every operation; Recharge is a template fact (as Protective Magic's 3/Day) |
| Split | template facts (`split.holds` reads the raw record) and size; Bloodied, Temporary HP, Critical Hits, damage rolls in the bounds | the target template is certified by both attack routes and the save effect before any die (**tested**: a 9 HP jelly, weapon and creature routes); all four rules governed by the three damaging routes (only callers of `damage.preflight` that a creature can be the target of) |
| Orc Temporary HP | `temporary_hit_points` | governed by every damaging route and `begin_turn` |
| Marilith Reactive / Hydra Reactive Heads (`reactions.opportunity_triggers`, `hit_reactions._can_react`, `creature_moves._can_react` via `reactions.may_still_react`) | template via `reactions._holds` → `defense.template`; `taken_in_turn` (runtime state) | template per read (**tested**: Marilith spent this turn, its silent pass) |
| Burst of Ingenuity | the Reaction rule (above); the sphinx's usage fact | **fixed above**; template: see residual 2 |
| prompt v50, scene marker, caller descriptions | none | not an operation (descriptions only) |
| AC2 level order (sheet, API, frontend) | none | not an operation |

## Tests (focused diagnostics only; coverage off; not acceptance)

New, `tests/pipeline/rpg/test_m1_reactcert_certification.py` (8 passed):
* the nine operations govern the Reaction rule, nine others do not, and the
  damaging routes still do; every pin matches, and an override refuses only
  the governing operations (`certify`);
* a named check beside a spent sphinx rolls on the source and refuses
  `INCOMPATIBLE_CERTIFICATION` before any die with the rule overridden (the
  probe is the bypass control: before `-20` it rolled);
* template overrides on the silent paths refuse before any die: Knight with
  its Reaction spent; jelly at 9 HP (weapon and creature routes); guardian
  stated out of range (Bound bypassed); Marilith spent this turn;
* a house-ruled sphinx at 2/2 spent: a named check refuses
  `INCOMPATIBLE_CERTIFICATION` with `burst._RULED`, undisclosed; stated `[]`
  it rolls;
* a fall's save beside a spent sphinx certifies `slow_fall_reaction` (the
  same single rule) in range, and reads nothing at 35 ft.

Edited: `test_c23_certification.py` (its over-refusal control was
`fixed_dc_check`, which now governs the rule; it is `death_saving_throw`);
version literals to `-20`/`-28` in `test_bounded_checks`,
`test_order_bonus_turn`, `test_roll_source_turn`.

| Run | Result |
|---|---|
| `recert.py` (BASE `51525934`) | **passed**: 25 executable; fingerprints moved exactly the nine; pins differing none; fall/award pins and `EXCLUSIONS` unmoved (`governing-components.json`) |
| new file | **8 passed** |
| `test_c23/c24/c26/fall/award_aura/m1_evidence_certification`, `test_bounded_checks`, `test_order_bonus_turn`, `test_roll_source_turn`, `test_inspiration_award`, `test_standing_invisible`, and the peers' `test_burst_of_ingenuity(_turn)`, `test_m1_gm_contract(_turn)`, `test_m1_hit_reactions`, `test_m1_split`, `test_split_on_published_release`, `test_m1_reactive(_turn)` | **424 passed, 8 failed**: the c23 control (fixed, rerun below) and 7 in `test_m1_reactive.py` from the peer's Hydra edit landing mid-run (tests ahead of `reactions.py`) |
| rerun `test_c23_certification` + `test_m1_reactive` on the current tree | **49 passed** |
| `test_certification.py` (all 485, incl. superseded C8–C25 matrices) | **485 passed** (11 min) |
| after the final history-comment edit: `recert.py`; new file + `test_c23_certification` | **passed** (`governing-components.json` sha `f27252b6…be433`); **33 passed** |
| after m1-burst's fixes (`burst.py` read and verified): `recert.py`; new file (sphinx test updated, fall test added) | **passed**, pins differing none; **9 passed** |

Also run on the final tree: the peers' newer `test_m1_creature_provokers`
and `test_m1_reactive_sequence`, **20 passed**. The peers' later edits
(`spatial_turn` reactor-refusal wording, the `ReactionSpent` legacy
serializer, `creature_moves` provokers) add no shared-rule read; `service.py`
was audited by lane, not line by line after its last change.

Black and Ruff are clean on my files; mypy strict is clean on `capability.py`. The run used the live tree; a peer's later edit
invalidates only the evidence for the files it touches, and the recert must
be rerun if `capability.py` changes.

## Residuals and concrete dependencies (owners named)

1. **Fall save beside a spent sphinx: fixed by m1-burst, verified.**
   `burst.fall` now calls `certify_fall(mover.index, "slow_fall_reaction")`
   only where a holder in range (or placed coarsely) lets the save roll on
   its spent Reaction. That set is exactly `glossary.reaction/reaction`
   (asserted), the same dependency Slow Fall uses: no new set, pin or version
   (`recert.py` reran: fall pins unmoved). Tested here: in range it rolls on
   the source and refuses `INCOMPATIBLE_CERTIFICATION` under an overridden
   rule; at 35 ft the override lands (nothing read).
2. **House-ruled sphinx: fixed by m1-burst, verified.** `burst.answers`
   re-raises `INCOMPATIBLE_CERTIFICATION` (around `cannot_act` and
   `remaining`); `burst.standing` turns it into a refusal with the
   undisclosing `burst._RULED` detail, and `burst.check` raises it only where
   the holder bears on the roll (its own, or named). Tested here: the named
   check beside a house-ruled sphinx at 2/2 refuses with that kind and
   detail, naming no holder; stated `[]`, it rolls. The early returns (dead,
   familiar away, Reaction spent) read no template content: read from code,
   not probed under an override.
2b. **Withdrawn (false positive): a standalone `death_saving_throw` does not
   roll.** `adapter.require_supported` (`adapter.py`:902) refuses it with
   `INVALID_SELECTION` ("a death save is made when a dying subject's turn
   begins (begin_turn), never named alone") before any die. A death save is
   delivered only through `begin_turn`, whose dying subject is a Burst
   roller (`bystanders.zero_hp_savers`) and which governs the Reaction rule
   (one of the nine). `service._SHEET_SAVES` naming it does not make it
   reachable. So `death_saving_throw` correctly stays out of
   `_ROLL_REACTION_OPERATIONS`, `NOT_ROLLING` and the `test_c23_certification`
   control stand, and no pin or test changes. Verified by reading the code;
   no test was added or run for this correction.
3. **Sojourner-move trigger route (pre-existing, not new; read from code:
   `spatial_turn` certifies only templates).**
   `spatial_turn` → `opportunity_triggers` runs under no operation
   certificate, so its spent-Reaction skip has always rested on an
   uncertified Reaction rule; the Reactive/Hydra changes add only refusals
   and a template read (certified). The attack, once taken, is certified by
   `creature_attack`. Owner: #211/integration; not changed here.
4. The `*_on_published_release` files other than
   `test_split_on_published_release` were not run. `creature_moves` runs
   under `creature_move`, which governs the Reaction rule already.

## For integration (not edited here)

* **Inventory** (`inventory.json`): rebind proofs from `15b-d20-27` /
  `15b-manifest-19` to **`15b-d20-28` / `15b-manifest-20`**;
  `test_srd_inventory.py` and the linked-proof run fail until then. Also any
  `m1-evidence/refresh.py` or `m1-styles-inventory/styles_refresh.py`
  version tuple.
* **Profiles / proofs TAGs** (`m1-profiles`, `m1-proofs`): name `-28`.
* **Architecture** (`issue-15d-srd-playability.md`): the `-20`/`-28` move,
  the nine governing additions (residuals 1–2 are fixed; 2b was withdrawn).
* **Certification of the m1-contract prompt v50** rides on this record (no
  separate move).
* **AC1 catalogue:** no certification change needed beyond the peers'
  requests in their READMEs.

## Not claimed

The full suite, coverage, mypy on the whole tree, pip-audit, detect-secrets,
CI, Codex review, row closures, the M1 exit, Owner acceptance, publication
and activation.
