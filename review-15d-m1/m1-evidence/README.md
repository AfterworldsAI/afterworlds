# M1 playability evidence: integrated inventory refresh (CRD Issue 15d, #231)

This is the integrated inventory step for `crd-15d/m1-playability-evidence`
on base `4625fc4f`. It is evidence tooling, not acceptance. It makes no git
writes and closes no row. It records, publishes and activates nothing. The
inventory was **not** written, and the no-flag proof was **not** run.

* `refresh.py`: the tool. Its docstring gives the exact order and rules.
* `evidence.py`: reviewed data only. Sentences were checked against the
  linked test bodies, and each changed file's reviewed content is pinned by
  sha256.
* `test_refresh.py`: a synthetic self-test covering the header pin and the
  rebinding.

```
venv/Scripts/python.exe review-15d-m1/m1-evidence/refresh.py --collect   # collection + detection
venv/Scripts/python.exe review-15d-m1/m1-evidence/refresh.py --dry       # + inv.check, all IDs assumed passed
venv/Scripts/python.exe review-15d-m1/m1-evidence/refresh.py             # the integration run (below)
```

**Preconditions.** The working inventory must equal `HEAD`, so do not run
any peer's `--write` first: this tool applies their plans itself.

**The no-flag run** (2,771 linked IDs) must stay attached: run it from the
PowerShell tool, not backgrounded and not through the rtk-rewritten Bash
tool. It refuses while anything is pending. Then it does the following, in
order:
1. runs every linked ID once (`srd_inventory.run_evidence`) and refuses on
   any outcome but passed;
2. runs `srd_inventory.check` against `HEAD`;
3. requires `HEAD`'s inventory to fail against the new header (the stale
   control);
4. writes the inventory, but only if the file did not change during the run.

## What it does, from `HEAD`, in memory

1. **Cert alignment.** The generated header may differ from `HEAD` only by
   `adapter_version` `15b-d20-26` → `15b-d20-27`, as pinned from
   `m1-cert/README.md`. No generated row field may move, and every other
   binding key must already match. Every proof (147) is rebound.
2. **Peer plans.** The `m1-profiles` plan (336 profile rows) and the
   `m1-proofs` plan (36 rows plus Heroic Inspiration) are applied unchanged,
   loaded by path. Both TAGs name `-27`: m1-profiles computes it from
   `ADAPTER_VERSION`, and m1-proofs states it. No edit to m1-profiles was
   needed.
3. **AC1, against m1-ac's settled catalogue** (sha `956e37eb…`, pinned):
   * `relentless_endurance`'s sentence is replaced: its finding now carries
     the summed bound. Linked keys get their IDs swapped.
   * The key `protective_magic` is linked to the Archmage, Mage and Lich
     `/reactions` rows.
   * `conditional_creature_defense` is linked to the Archmage, Vampire
     Familiar and Half-Dragon.
   * `weapon_mastery_choice` is linked to the Fighter and Barbarian.
   * `legendary_resistance` is linked to the 32 holders' `/traits` rows.
   * **Omissions** are linked as open evidence, never as a claim. Each note
     begins "Open omission" and keeps its residual: "a witnessed correct
     result or a precise tested refusal". They are:
     * `creature_attack_reaction`: 13 holders' `/reactions` rows, namely
       Parry on 7 holders, Riposte, Whirlwind of Sand, Redirect Attack,
       Reflexive Antennae, Protection and Deflect Missile;
     * `split`: the Ochre Jelly and the Black Pudding;
     * `burst_of_ingenuity`: the Sphinx of Wonder. It is unprobed, so its
       outcome node is not linked.

     All 16 holders were checked against the source headings.
4. **Restated proved rows.** Each old sentence must occur exactly once.
   * The five `weapon_mastery` rows: the unmade choice is now refused in
     play. Their certificate residual now follows m1-cert's disposition.
   * `thaumaturge`: the identical-entries fix.
   * The four style-feat `/category` rows, plus `archery`, `defense` and
     `two_weapon_fighting`: the ASI route.
   * The Paladin and Ranger `fighting_style` rows: Archery.
   * The **profile Stalker row**: the m1-profiles sentence "attacks by and
     against it do not read the standing condition" is false since m1-play
     2d. It is restated in memory; m1-profiles' file is unchanged.
5. **Appended.**
   * Orc: the summed bound.
   * Blessed Warrior: option cantrips.
   * Improved Critical: every Fighter 3+ weapon attack refuses.
   * Retaliation: a character's attack now reads the target's spent
     Reaction.
   * **The creature-Reaction residual** goes on every proved claim that a
     character's attack on a creature plays: the five Weapon Mastery rows,
     Archery, Great Weapon Fighting, Two-Weapon Fighting, the Paladin and
     Ranger styles, Champion's Additional Fighting Style, Rage Damage and
     Sneak Attack. It says these Reactions are neither offered nor refused,
     so play always takes the Reaction-not-used branch, and that only
     Protective Magic is held.
6. **Newly linked open rows** (no proof or note at `HEAD`):
   * the Archmage, Vampire Familiar and Half-Dragon stat blocks. The
     Archmage's damage and Topple run with its Protective Magic spent;
   * the 32 Legendary Resistance `/traits` rows (membership only; behaviour
     on the Tarrasque and the Adult Black Dragon);
   * the Archmage, Mage and Lich `/reactions` rows (the Protective Magic
     hold, the delivered Turn and the AC1 control). Open: Shield and
     Counterspell are not executed;
   * the Invisible Stalker `/traits` row: Initiative, plus the attacks
     reading its standing Invisible from `test_m1_standing_attacks.py`,
     including the removed-view control. Open: no attack by or on it plays;
   * the 16 Reaction-omission rows above;
   * the Fighter and Wizard `ability_score_improvement` components.

**Controls linked:**
* the seven new AC1 controls: the bypassed unmade-mastery, Orc-bound,
  Legendary Resistance, conditional-defense and Protective Magic guards; the
  qualified defense line; the typed conditional lines;
* the standing-condition controls and the standing-attacks control.

No disposition moves.

**Detection.** Every mode reports these items, and each one blocks the
write:
* a linked file, modified against `HEAD` or untracked, whose sha256 is not
  the reviewed one (`REVIEWED`);
* an AC1 catalogue other than the reviewed one;
* a collected node, in an untracked test file or in a test function new
  against `HEAD` in a modified linked file, that no row links and no listed
  reason explains;
* a peer TAG naming another adapter.

Moved or renamed tests fail the collection check.

**Limit:** a new parametrization of an existing function in a modified
file is caught only by the hash check, not named by node.

## Last results (23 Dec 2026; focused diagnostics, not evidence)

* `--dry` results:
  * rows planned: profiles 336, proofs 37, AC1 60, m1-evidence 81;
  * 2,771 linked IDs, all collected (4,419 collected);
  * **pending 0**;
  * `inv.check` ok, nothing invalidated;
  * stale control: `HEAD` fails against the `-27` header (True);
  * dispositions: 88 guarded_refusal and 5,715 open, unchanged.
* **Pinned as settled:**
  * the AC1 comparison file and catalogue, equal to m1-ac's README hashes;
  * `test_m1_playability.py` and `test_m1_standing_attacks.py`;
  * the profile peer's `test_standing_invisible.py`;
  * the published-release Stalker test, read in full: 2d20kh1+7, no stored
    condition, and nothing shown on any surface.
* Self-tests: m1-evidence 3 passed. m1-proofs 3 passed earlier, unchanged
  since. Black and Ruff are clean.

## Integration issues (not blocking the tool; for the coordinator or Owner)

* **Every Fighter 3+ weapon attack refuses** (Improved Critical has no typed
  successor). This is a real M1 playability hold. The ASI Archery attack is
  witnessed only on a Fighter 1 / Wizard 4.
* **Creature Reaction omissions** (13 attack-Reaction holders, Split,
  Burst of Ingenuity) stay open in M1 under #231. They need a guard or an
  executed result. Counterspell, and Shield against Magic Missile, are also
  open (m1-play).
* **Residual scope.** The Reaction residual goes on the proved
  character-attack claims found by their linked weapon-attack witnesses. A
  claim reached only through other test files would not be found by that
  search.
* **m1-profiles' own file** still carries the superseded Stalker sentence.
  Only this refresh's in-memory restatement corrects it. A standalone
  m1-profiles `--write` would write the stale text, so do not run one.
* **Legendary Resistance count.** m1-play's README now says 32.
* **Rakshasa.** The `conditional_creature_defense` finding names its
  Piercing over-hold, but no Rakshasa row is linked.
* **ASI components of the other ten classes** are not linked. They take the
  same code but have no witness.
* **Stale text in peer files (not edited here):** the AC1 catalogue's
  `magic_resistance` finding. It is in the catalogue only: no inventory
  note carries it.
* **Heroic Inspiration sibling rows** flagged in `../m1-proofs/README.md`
  are unchanged.

## Not done

* The full suite, the no-flag linked proof, the inventory write,
  `test_srd_inventory.py`, pip-audit, detect-secrets and CI were not run.
* No git writes were made and no subagents were used. Graphify was not
  refreshed (shared tree).
