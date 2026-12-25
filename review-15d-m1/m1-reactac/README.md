# #231 M1: AC1 comparison for creature Reactions (`crd-15d/m1-creature-reactions`)

Base `51525934`, uncommitted, in a tree peers are editing. These are focused
diagnostics only: no full suite, CI, coverage, mypy, inventory check, Codex
review, acceptance, recording, publication or activation. No row closes.
Graphify was not run (the assignment allows no global rebuild).

**Files edited** (only these):
* `tests/pipeline/rpg/ac1_contributors.json`
* `tests/pipeline/rpg/test_ac1_contributor_comparison.py`
* `tests/pipeline/rpg/test_profile_initiative_evidence.py` (Burst's stale
  disposition only)
* `docs/architecture/issue-15d-ac1-contributor-comparison.md` (a new dated
  section)

Scratch (untracked): `.claude-pr/ac1-comparison-scratch/reactac_*.py`.

## What changed

**The three expected failures are resolved, by recording what the code now
does rather than by loosening a check.**
* `creature_attack_reaction[0]` and `split[0]` now expect `refused_naming`.
* `test_bypassing_shared_damage_is_reported` keeps its six omissions.
  * The cause was found first. The service discovers a stored guardian only
    through `prose_holds.SHARED_DAMAGE` (`service._shared_holders`). Popping
    Bound's entry for attribution therefore silenced Protection too.
  * Fix: the probe takes a `contributor` switch.
    * `bound` (the default): Protection's `BYSTANDER` entry is held out.
    * `protection`: Bound's check is passed over and its table kept, and
      the refusal is attributed by removing `BYSTANDER`.
    * `both`: run live, as play does. Bound refuses first, recorded as
      `refused_other` with `masked_by`.

**Source membership.**
* **New scan `creature_reaction_economy`** (Traits naming Reactions). It
  finds exactly the Marilith's Reactive (:11143) and the Hydra's Reactive
  Heads (:9765). They are new rows `reactive` and `reactive_heads`.
* **`members_probed`.** Each holder the scan finds, placed in its stat block
  from the source and never from a runtime table, needs an applicable case.
  This applies to `creature_attack_reaction` (13), `split` (2),
  `protective_magic` (3), `burst_of_ingenuity`, `reactive` and
  `reactive_heads`. A negative control drops the Rust Monster and is
  reported.

**Every shaped Reaction is exercised, applicable and inapplicable.** Each
applicable case pins the refusing entry with `shows`.

| Shape | Applicable (refused before any die) | Inapplicable (silent unless noted) |
| --- | --- | --- |
| AC after a melee hit: Parry ×7, Riposte | each holder, melee Club | thrown Dagger ×2; Incapacitated; Reaction spent. Case 1 (a total Parry cannot turn) is `refused_naming`: the pre-die over-hold |
| AC after any hit: Whirlwind of Sand | thrown Dagger | Incapacitated |
| Consequence on a hit: Reflexive Antennae | thrown Dagger | Reaction spent |
| Ranged B/P/S hit: Deflect Missile | thrown Dagger (Piercing) | melee Club; Recharge spent |
| Before the roll, another target: Redirect Attack | Club; seam | Blinded goblin and Invisible attacker: `refused_other` on the route (masked by its own sight rule), with the seam as the underlying observation |
| Bystander: Protection | named and unstated, creature and weapon routes (service) | empty list; breath; the guardian itself; Incapacitated; both live (masked by Bound) |
| Damage: Split | Club that could Bloody; Slashing at full HP; Lightning on the pudding | bound cannot Bloody; spent; 9 HP; Incapacitated; 9 HP Slashing and Acid on the pudding (`executed`: the Immunity changes them). The pudding's Club is masked by Corrosive Form |
| Check, save or Initiative bystander: Burst of Ingenuity | named check, unstated check, bystander's save, own save, own Initiative at `start_encounter`, a start beside it named (service) | stated empty (check, start); 2/2 spent (check, own save, own Initiative); Incapacitated; attack beside it |
| Economy: Reactive | Opportunity Attack spent on an earlier turn, unrecorded, or with a Ready; Parry spent on an earlier turn or unrecorded | spent this turn (Opportunity Attack and Parry); unspent; an ordinary goblin |
| Economy: Reactive Heads | Opportunity Attack spent on an earlier turn or this turn | unspent (offered); Incapacitated |

Protective Magic is unchanged (6 cases), now with `members_probed`.

**Route coverage.** Every own-shape case is a character's `weapon_attack`.
The creature-attack call site (`creature_attacks.creature_attack` →
`hit_reactions.refuse`) is reached only by Protection's `creature_attack`
cases, which make the same call. The peer's
`test_a_creatures_attack_on_a_holder_is_held_or_checked` covers the own
shapes on that route. No new probe was built for it.

**Genuine bypass negatives.** Each asserts that exactly the expected cases
change:
* `OWN` emptied, with case 1's over-hold lifted and the Marilith Parry
  following;
* `BYSTANDER` emptied, with Bound unchanged;
* `EVERY_TURN` emptied;
* `EXTRA_OPPORTUNITY` emptied, with `reactive` unchanged;
* `split.before_damage` passed over. Cases 0 and 8 become omissions, and
  case 1 reads `executed` (the jelly's Slashing Immunity), which is still
  reported;
* `burst.TEMPLATES` emptied.

`test_a_precision_refusal_rolls_no_die` gains nine adapter-route cases.

**New probe knobs and kinds.**
* `weapon_attack` gains `selection`, `attacker_conditions` and `reaction`
  (this, earlier or unrecorded turn, through the Turn's coordination).
* `save_effect_on_creature` gains `source_spent` and `cohort`.
* New kinds: `hit_reaction_seam`, `opportunity` (the `test_m1_reactive`
  yard) and `burst` (service, `test_shared_damage._play`).
* Refusals that name nothing are attributed by removal (`_attributed`),
  independent of wording.

**Initiative evidence.** Burst moves from `optional_unoffered` ("never
offered") to a new `held_before_any_die` disposition. The 687 adapter-level
cases are unchanged.

## Evidence (focused, `venv/Scripts/python.exe scripts/run_focused_tests.py`)

* **Final run (after the Burst Initiative cases): 1136 passed, 0 failed,
  one process.** The run covered the comparison module (296 tests; 269
  before),
  `test_profile_initiative_evidence` (687), `test_m1_hit_reactions`,
  `test_m1_reactive`, `test_m1_split`, `test_burst_of_ingenuity` and
  orchestrator `test_m1_reactive_turn`.
* **One warning:** the pre-existing Pydantic `size` serializer warning.
* **Formatting:** Black and Ruff are clean on both test files.
* **Baseline before any edit:** 266 passed, 3 failed (the three above).
* **Peer drift during the run.** `reactions.py` changed mid-session (the
  peer's Hydra guard). The first final run failed only on `reactive_heads`,
  which still recorded the omission. Its detail wording changed again
  between that run and the next read. The row was re-recorded, attribution
  was made removal-based, and the whole set was rerun.
* **Source hashes at the final passing run** (sha256, first 12).
  `reactions.py` and `service.py` moved again between the last two runs,
  under peers:
  * `hit_reactions.py` `476f202f5a6b`, `split.py` `655b9b6e4db2`,
    `burst.py` `99bef975b047`, `reactions.py` `794efd85af9e`,
    `creature_moves.py` `cff64b999fbf`;
  * `coordination.py` `28059e570966`, `damage.py` `cf7077904f9b`,
    `service.py` `b8aa2599e3ad`, `attacks.py` `7796fff68603`,
    `creature_attacks.py` `cbf923aedfeb`;
  * catalogue `0143906e2f8b`, comparison test `78dc435e2b12`, profile test
    `b0f6f0c72968`.

## Counts

| | Before | Now |
| --- | --- | --- |
| Scans | 8 | 9 |
| Reviewed hits | 359 (228 rows / 131 reasons) | 361 (230 / 131) |
| Rows | 108 (101 with cases) | 110 (104 with cases) |
| Probes | 410 | 477 |
| Probe kinds | 22 | 25 |

Per row:

| Row | Cases | Applicable | Inapplicable |
| --- | --- | --- | --- |
| `creature_attack_reaction` | 34 | 16 refused by name, 1 masked | 14 silent, 2 masked, 1 over-hold |
| `reactive` | 9 | 5 | 4 |
| `reactive_heads` | 4 | 2 | 2 |
| `split` | 10 | 3 refused by name, 1 masked | 4 silent, 2 Immunity |
| `burst_of_ingenuity` | 13 (was `not_probed`) | 6 | 7 |

## Concrete wrong or uncovered behaviors surfaced (not fixed: outside my files)

1. **Hydra Reactive Heads was silently omitted.** The first run of the new
   `opportunity` probe on a spent Hydra was `silent`, with nothing offered.
   A peer's guard (`reactions.EXTRA_OPPORTUNITY`) landed during this batch,
   and the row now records the guarded refusal. Its bypass test reproduces
   the omission.
2. **Protection depends on Bound's table.** A stored guardian is found only
   through `prose_holds.SHARED_DAMAGE`. If Bound were executed or its entry
   removed, Protection would silently lose story-wide discovery. Owner:
   service holder discovery (m1-hit). It needs its own `BYSTANDER` key in
   the template-loader query.
3. **The Reactive wording now names the trait, deliberately.**
   * The current `reactions.py` details say "…'s Reactive may give it a
     Reaction…" and "…'s Reactive Heads may give it an extra Reaction…".
   * The peer's `test_m1_reactive._guarded` now asserts that wording ("The
     trait is named (as a target's Parry is); a Ready never is").
   * `m1-reactive/README.md` still says the detail "names no trait (hidden
     data preserved)", so it is stale on this point.
   * The Opportunity Attack holder may be a creature the player has not met
     (the reason Protection and Bound name nothing). **Integration should
     confirm this is acceptable under AC6**, or align it with the bystander
     wording.
   * My catalogue does not depend on the wording.
4. **Pre-die over-holds** (by design for M1, open):
   * Parry and its kin refuse a hit the bonus cannot turn (case 1).
   * Protective Magic, Split and Burst likewise refuse whenever the Reaction
     could answer.
   * Reactive refuses every earlier-turn Marilith, and Reactive Heads every
     spent Hydra (heads unrecorded).
5. **Masks recorded, with the underlying observation kept:**
   * Redirect Attack's sight, through the seam;
   * the Black Pudding's Corrosive Form, through Lightning Breath;
   * Bound before Protection, through the `protection` contributor.
6. **A fresh Sphinx of Wonder cannot start a delivered encounter.** Its own
   `start_encounter` Initiative refuses before any die while a use may be
   left (`burst_of_ingenuity[9]`, counters unrecorded). It rolls only with
   both uses recorded spent (`[10]`). That is a precise refusal, not the
   printed result, for one of the 336 profiles under the M1 Initiative exit.
   The 687 adapter-level profile cases do not see it, because the hold is
   the service's. Carry m1-burst integration item 3:
   `m1-integrated-play/initiative-336.md`, `m1-profiles/README.md` and
   `m1-playtest/initiative-336.md`.
7. **Reactive's GameMaster-move sibling is fixed by a peer, not probed
   here.** `creature_moves._can_react` now counts a spent Reaction that
   `reactions.may_still_react` says may renew (the Marilith, the Hydra), so
   a route it might provoke on refuses. m1-reactive's dependency 2 is met.
   The `reactive` finding was corrected to say so.
8. **Classification blind spot.** When a bypassed Reaction's damage lands on
   an Immunity, the comparison reads "executed", not "omitted" (Split case
   1). It is still a reported difference, and the test asserts the exact
   label.

## Required certification, inventory and architecture changes (integration)

* **Inventory** (`docs/architecture/issue-15d-srd-inventory/inventory.json`,
  27 catalogue links; not edited):
  * Link the new AC1 node ids for the Reactions components of all 13
    `creature_attack_reaction` holders, both Split holders, the Sphinx of
    Wonder, the Marilith's Reactive and the Hydra's Reactive Heads Traits
    components. The node ids are:
    * `test_the_code_matches_the_reviewed_outcome[<row>]` and
      `test_every_member_of_a_reaction_row_is_probed[<row>]`;
    * the six `test_bypassing_*` added here.
  * Every row stays open as a guarded refusal.
* **AC1 catalogue section of the M1 list** (`issue-15d-srd-playability.md`
  item 3): "Discovered optional Reactions … silent today" is stale for all
  ten. All are guarded, Reactive and Reactive Heads included.
* **Certification:** no fact, operation or adapter change from these files.
  Peers' `ADAPTER_VERSION` bumps (m1-hit `-28`, then m1-reactive) ride on
  their runtime changes. `test_m1_evidence_certification.py` does not read
  my files (grepped).
* **Evidence refresh pins.** `review-15d-m1/m1-evidence/evidence.py`
  (`REVIEWED`, :766 and :778) pins sha256 hashes for both
  `test_profile_initiative_evidence.py` and
  `test_ac1_contributor_comparison.py`, and `refresh.py` refuses on drift.
  The next refresh needs the new hashes and these node ids reviewed. I did
  not edit it.

## Dependencies

* **Peer helpers imported:**
  * `test_m1_reactive._fight` and `._triggers`;
  * `test_m1_playability._reaction_taken`;
  * `test_burst_of_ingenuity.CLIMB`;
  * `test_shared_damage._play`, `_mob` and `_stating`.
* **Runtime tables read:** `hit_reactions.OWN`, `BYSTANDER` and
  `EVERY_TURN`; `reactions.EXTRA_OPPORTUNITY`; `split.before_damage`; and
  `burst.TEMPLATES`. They are read only for removal-attribution and bypass
  tests, never to form expectations. A rename breaks these tests visibly.
* **Same commit required.** Collection still succeeds without the peers'
  work, because the imports are inside the probes, but the cases fail.
  These untracked or uncommitted files must land with this:
  * modules: `hit_reactions.py`, `split.py` and `burst.py`;
  * `reactions.EXTRA_OPPORTUNITY` and `may_still_react`, plus
    `ReactionSpent.taken_in_turn`;
  * tests: `test_m1_reactive.py`, `test_burst_of_ingenuity.py`,
    `test_m1_hit_reactions.py`, `test_m1_split.py`,
    `test_split_on_published_release.py`, `test_m1_reactive_turn.py`,
    `test_burst_of_ingenuity_turn.py`, `test_m1_gm_contract.py` and
    `test_m1_gm_contract_turn.py` (the last six as catalogue `evidence`
    paths, which `test_each_row_cites_its_source` requires to exist).
* **`reactions.py` and `service.py` were still changing at hand-off.**
  Rerun this module after the peers settle.
