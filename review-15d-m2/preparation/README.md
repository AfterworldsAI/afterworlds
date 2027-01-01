# M2 kickoff: one integrated candidate (CRD Issue 15d, #231)

**Use only after M1 acceptance is recorded.** M1 is not accepted. The Owner's M1 play is planned for 29 December 2026 at the earliest; M2 waits for recorded acceptance, not for that date. #231 says: "Deliver milestone 1's protections before delivering new families" ([#231](https://github.com/AfterworldsAI/afterworlds/issues/231), *Delivery milestones*).

This page joins the seven planning lanes. It credits no row and copies no lane document. [`crosscheck.py`](crosscheck.py) checks only the facts that two lanes both state.

The base is merged #266, commit [`98469ace`](https://github.com/AfterworldsAI/afterworlds/commit/98469ace5ada6cea2df4d46bcaeb37d1fb5fc450). This permalink is the only place the full hash is written. The lane data files carry the short pin `98469ace`, which `crosscheck.py` resolves with `git rev-parse` and compares to the permalink. The base is pinned to:
* C27 (oracle `919da727…`);
* adapter `15b-d20-33`;
* manifest `15b-manifest-24`;
* projection `25e1654b…`.

Every lane pins these same values.

**M2 exit condition** ([#231](https://github.com/AfterworldsAI/afterworlds/issues/231), *Delivery milestones*, milestone 2): Barbarian, Fighter, Monk and Rogue, plus the martial capabilities of Paladin and Ranger, work with the applicable background, species and origin feats. The milestone also delivers:
* rests, healing and resources;
* everyday actions, including Grapple, Shove, Hide and Help.

It records exactly which later caster or higher-level options remain open.

**M2 Owner playtest** (same line): a martial party goes through creation, combat, an exploration or social check, recovery and advancement, then continues after a reload.

## Lanes

| Lane | Owns | Check |
| --- | --- | --- |
| [inventory](inventory/README.md) | Milestone scope for each row. It does not retag. Its former senses and gear queue is resolved ([findings](inventory/m2-scope-findings.md)). | `python -B review-15d-m2/preparation/inventory/m2_inventory.py check` |
| [authority](authority/README.md) | C27 coverage, runtime status, proposals P0–P3, and the [contract notes](authority/contract-notes.md) and readiness contracts | `python -B review-15d-m2/preparation/authority/tools/m2_probe.py --check` |
| [builds](builds/README.md) | The six level 1–5 `m2b.*` builds, the legal options and the invalid controls | `python -I review-15d-m2/preparation/builds/check_builds.py` |
| [progression](progression/README.md) | The 6 × 5 matrix: the creation, advance and play cell for each gain | `python -B review-15d-m2/preparation/progression/validate_matrix.py` (imports this checkout's `afterworlds`) |
| [party](party/README.md) | Classed companions under OD-M2-1: [contract](party/contract.md), [one-character assumptions](party/assumptions.json) and [fixtures](party/fixtures.json) | `python -I review-15d-m2/preparation/party/check_party.py` |
| [turns](turns/README.md) | Everyday-turn vectors, shared causes, the AC6 witnesses W1–W7 and the Owner route | `python -I review-15d-m2/preparation/turns/check_vectors.py` |
| [verification](verification/README.md) | Test selection, the CI budget and the stale-input guards | `python -I review-15d-m2/preparation/verification/m2_prep.py check` |

## Rulings in force (`crosscheck.py` flags wording that contradicts them)

* **OD-M2-1, ruled 27 December 2026:** "One Sojourner directs one hero. The GM runs classed companions with their own persistent sheets, XP and advancement."
  * There is no multiplayer and no other control model.
  * The companions' acts are the GameMaster's.
  * The design is in [party/contract.md](party/contract.md).
* **#231 policy B:** a stat-block companion's Experience Point share is recorded only ([migration 0059](../../src/afterworlds/migrations/content/versions/0059_xp_settlements.py#L1)). Classed companions earn and advance through their own sheets (party fixtures P-XP).
* **Spells and martial levels.** Spell uses from P3, and casting in general, belong to M3. Lawful martial levels and their entitlements are delivered in M2. This covers:
  * Paladin and Ranger levels 1–5 with their nonspell features. Spell entitlements are recorded on the sheet; casting refuses by name.
  * The species levels 3 and 5. Each grant is recorded, and its use refuses by name ([contract-notes §3](authority/contract-notes.md)).
* **Grapple and Shove size follow the source:** the target is "no more than one size larger than you" ([rules-glossary.md:1499](../../docs/sources/community/dnd-5e-srd-markdown/rules-glossary.md#L1499), [:1501](../../docs/sources/community/dnd-5e-srd-markdown/rules-glossary.md#L1501)). This is not an Owner question.
* **Short Rest Hit Point Dice are spent one die at a time**, with a choice after each roll: "after each roll" ([rules-glossary.md:1283](../../docs/sources/community/dnd-5e-srd-markdown/rules-glossary.md#L1283)). Each step is a fixed one-die option, so no parameter contract is involved.
* **Lay on Hands, Owner decision of 27 December 2026 (as relayed):** "Use the existing choices in M2. Let the player select any legal amount, with a separate 5-point cost to cure Poisoned."
  * The amount is offered through the existing decision choices: each legal amount, from 1 to the points remaining, is one fixed option. No numeric parameter is added.
  * Curing Poisoned costs a separate 5 points, which do not also restore Hit Points ([classes.md:5550](../../docs/sources/community/dnd-5e-srd-markdown/classes.md#L5550)).
  * A general numeric-entry protocol (the Known Unknown "Parameterized adjustments") stays deferred; M2 does not need it.
* **No inventory retag.** The plan defines M2 scope, and mismatching tags are reported and left as they are.
* **The gear and senses queue is resolved** by direct dependency ([inventory findings](inventory/m2-scope-findings.md)).

* **Companions at zero HP and Heroic Inspiration** ([party/contract.md](party/contract.md) §6, K-13, K-15). These are SRD readings, not Owner decisions.
  * Zero HP is the GameMaster's choice for each individual. The bind records it explicitly, with no default. "Like a character" (death saves) is recommended for classed companions, and the Owner route records it for both companions (`turns/route.json` `party`).
  * A companion's Resourceful grant is recorded on its sheet. Only the hero expends Heroic Inspiration. A companion's duplicate may go to the hero when the hero lacks it, by the GameMaster's choice. Letting companions expend it would need its own ruling.
* **Tactical Mind, Sneak Attack and the Channel Divinity DC are derived readings, not Owner questions** ([authority/data/readiness.json](authority/data/readiness.json) R-TM-1…3, R-SA-1/2, R-CD-1; [contract-notes](authority/contract-notes.md) §3–4).
  * Tactical Mind triggers on an actual failed check. A visible failure offers the source's choice. On a hidden failure nobody is asked; a standing preference set at the gain decides, and with none the use is kept. A GM-run companion's choice is the GameMaster's.
  * Sneak Attack is offered on a visible eligible hit, with the same hidden-result preference. The ally "within 5 feet" is read from #211's scene, the same with the map open or closed. A missing fact uses the clarification path or refuses by name before any die.
  * A nonspell Channel Divinity save uses the referenced spell save DC (8 + Charisma modifier + Proficiency Bonus), with no casting prerequisite.

**No Owner question is pending for M2 planning.** Lay on Hands is a `gap` today only because no operation exists yet.

**Engineering choices, not decisions:** how the successor is bundled, test placement, file layout, the order of families inside the candidate, and fixture names.

## Shared dependencies

| Id | Dependency | Blocks |
| --- | --- | --- |
| D1 | M1 acceptance recorded | Everything |
| D2 | Level-gain admission (P0-02: `REVIEWED_LEVELS`, `REVIEWED_SUBCLASSES`, `SPECIES_LEVEL_GRANTS`, the level 4 feat choice and Paladin/Ranger nonspell levels) | The builds past level 2, the turns fixtures `fx_fighter3`/`fx_fighter5`, progression advancement, and companion advancement |
| D3 | One reviewed typed successor, C28 (expected schema 40) | Grapple/Shove, Extra Attack, Sneak Attack, Martial Arts, Tactical Mind, Second Wind/Action Surge, rest benefits, healing items, Help/Dodge/Hide |
| D4 | Shared state: the turn-scoped benefit, the grapple link, the item-use CAS and the healing primitive ([turns/boundaries.md §4](turns/boundaries.md)) | Help, Dodge, Hide, potions, kits, Second Wind and Hit Point Dice |
| D5 | Contributors that execute or refuse from typed authority | Ordinary play for every build |
| D6 | Companion path S1–S6 ([party/contract.md §5](party/contract.md)) | The party playtest. The encounter fence lifts only together with XP crediting and the reactor partition. |
| D7 | #211 scene facts | Hide and Dodge sight, Shove's push, the grapple drag, Sneak Attack's ally within 5 ft, companion tokens |

**#211 boundary** ([#231](https://github.com/AfterworldsAI/afterworlds/issues/231), *Mapper dependency*). M2 consumes #211's scene, routes, reach, cover and interruptions, and changes no mapper code. Equivalent state must give identical adjudication and visibility with the map open or closed (witness W6). Where a material fact is missing, the step uses the established clarification path or refuses by name before any die. Companion tokens and moves are #211 amendments (party M-4).

## Exit evidence by acceptance criterion ([#231](https://github.com/AfterworldsAI/afterworlds/issues/231), *Acceptance criteria* 1–7)

| AC | What M2 must show | Exit evidence on the integrated head |
| --- | --- | --- |
| 1. First delivery gate and recurrence protection | M1 accepted before any family lands. Each M2 contributor (checks, saves, attacks, damage, falls, turn and zero-HP triggers, bystanders) executes or refuses, and each has an inapplicable pair. | `test_ac1_contributor_comparison.py` extended to the M2 contributors, with a controlled removal of a known contributor ([verification/m2-test-plan.md](verification/m2-test-plan.md)) |
| 2. Sheet legality at creation and advancement | Speed, maximum HP, AC, resistances and proficiencies for every `m2b.*` level 1–5 sheet, for the hero and the companions. Rolled or fixed HP; repair; last valid state kept. | Each builds proof key and `invalid.json` control as a test. A valid build, a rejection and a repair at both creation and advancement. |
| 3. Accountability | Every M2 clause has a disposition. The candidate names the rows it closes. Open M3 and M4 options are listed precisely. | The inventory rebind. `m2_inventory.py check` re-pinned after review. |
| 4. Positive and negative proof | Each shape has a legal case plus its eligibility, timing, resource, target, level and interaction boundaries. Membership and parameter checks cover the repeated shapes. | The matrix `controls` (positive and refusal) as tests. The turns and party vectors as tests. |
| 5. Authority and certification | Deterministic consequences come from C28 and validated state. A changed dependency invalidates its certificate. A missing binding fails without mutation. | C28 recording and certificate rebind (at least `rest`, `stabilize` and `weapon_attack`). The manifest and adapter move for the companion operations. |
| 6. Production reachability and persistence | Delivered turns for each family. Persistence, visibility, interruption and rollback once per distinct path. Hidden facts stay off player surfaces. | W1–W7 ([turns/test-design.md](turns/test-design.md)), plus the companion witnesses: actor, encounter, XP and advancement ([party/fixtures.json](party/fixtures.json)) |
| 7. Closure evidence | The reconciled inventory, capability and certification changes, regressions, and the gates on the candidate. Bindings are recorded. | Required CI and Codex review on the head. The M2 Owner playtest is recorded. Umbrella closure is the Owner's. |

## Sequence: one candidate, one PR, no per-feature PRs

0. **Re-pin.** After M1 acceptance, rebase onto the accepted head. Rerun `crosscheck.py` and every lane check, and re-pin any lane that drifted.
1. **Architecture review before dependent code.** The prompt-contract and ADR amendments (party M-1 to M-6) and the C28 schema shape are reviewed and authorized under their own authority first. Code that depends on one starts only after it is authorized. The amendments still land in the same candidate.
2. **First implementation step: P0-02 and P0-01.** Both are runtime only and need no successor or amendment ([authority/m2-plan.md:151](authority/m2-plan.md#L151)).
   * P0-02 admits the lawful level gains, with the scope in `authority/data/proposed-facts.json` `P0-02.clauses`.
   * P0-01 removes one level of Exhaustion on a Long Rest.
3. **C28 candidate data,** prepared in parallel (P1, then P2). Codex reviews it, then it is recorded, and the schema lands together with the recording.
4. **D4 shared state,** once. This includes the Short Rest Hit Point Dice loop and the Lay on Hands amount choices, both on the existing decision protocol.
5. **Operations and contributors,** with seam tests per family. Each named refusal test is flipped deliberately. Then come witnesses W1–W7.
6. **Companions, S1–S6,** in the party contract's order, under its hard constraints and the amendments authorized in step 1.
7. **Close out:** one inventory rebind, one CI run on the integrated head, then the Owner playtest. Its route is the hero plus GM-run companions.

## What `crosscheck.py` compares

Each lane owns its fixes; `crosscheck.py` reports and edits nothing.

* **`[status]` builds contributor annotations.** A builds "listed" entry is table membership, not a refusal. Where the matrix or authority shows execution, builds must carry an `executed_despite_listing` anchor, and every anchor and evidence line it cites must resolve.
* **`[party]` the real route and the stand-alone inputs.**
  * The playtest party is `turns/route.json` `party`. It is checked against the party lane's cast (build, role, who directs it) and against each class's fixed HP per level.
  * The turns vectors' `fx_*` fixtures are stand-alone rule inputs. A fixture that reused a cast name would be compared with that cast member's build.
* **`[rulings]` lane wording that contradicts a ruling above.** Each line gives the file and line number.
* **Paladin and Ranger spellcasting.** The matrix splits each record into an M2 sheet row and an M3 casting row. Every split row is compared, not only the last.

## Commands

From the repository root, Python 3.12:

```bash
python -I review-15d-m2/preparation/crosscheck.py             # cross-lane agreements; exit 1 on any MISMATCH
python -I review-15d-m2/preparation/crosscheck.py --controls  # in-memory faults; each must be detected
python -I review-15d-m2/preparation/verification/m2_prep.py select --from-git   # tests for files edited since the base
```

How `crosscheck.py` works:
* It reads the lane data, C27, the inventory and `advancement.py` (parsed, not run), and it runs the inventory lane's `analyse()` in memory.
* It imports nothing from `afterworlds`, writes nothing and uses no network.
* A `NOTE` is a stated difference or a dependency. It never counts as agreement.
* A sibling file whose shape changed is reported as `STALE`.
* Link checks prove only that the target file exists. They do not check `#L` line anchors.
