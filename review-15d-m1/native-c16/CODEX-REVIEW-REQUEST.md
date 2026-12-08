# Codex independent review request: C16 fixed creature XP (CRD Issue 15d, #231)

**Requested, not obtained.** This is a request for independent review of a pinned simulated candidate. It is not a recording request, and it grants no acceptance.

## Pinned candidate

| Item | Pin |
| --- | --- |
| Branch | `crd-15d/creature-xp-preview` (local, not pushed) |
| Schema-28 code and tests | `aa335a0e` |
| Packet | `cdfd0dfc` (the README and this request are in the next commit) |
| Raw candidate `candidate-c16/c16.json` | `98a0be63fa5b5cc3714a911e5bac7eff9bb2a3bae498048125e42b64443a2e9e` |
| Preview oracle file | `28ab5f747fd201cbd371084bcf761e641bb0eade471ca11a350739fd7778228f` |
| Preview oracle identity | `7a305841a6e052c950cc08b629d6468ac0fd9838b31a8e872213fa607f31d37a` |
| Schema | `5d-representation-schema-28`, `bc74d62bff5d48f6a5ca3cb6e046a8b83461b5a02ac25887c08154a3d89c432d` |
| Report / delta report | `ec644eec…92e0` / `e5629736…0036` |
| Base | recorded C15, `f7e14a75…5595`, identity `817e97bf…04d6` |

## Please verify independently

Compare against the visible source, not only against this packet's own checks.

1. Is each of the 336 `creature_experience_points` facts the XP its stat block's CR line prints, together with its printed in-lair value? This covers the four reversed "N XP" lines and the CR 0 profiles that print 0. Sources:
   - `docs/sources/community/dnd-5e-srd-markdown/`;
   - the official PDF `docs/sources/DnD5_5e_SRD_CC_v5_2_1.pdf`.
2. Is a new family the minimum, rather than reusing `CreatureChallengeFact`? Is placing the fact only on the creature profile (the component carrying `creature_size`, at most once) correct?
3. Is the preview recorded C15 plus exactly these facts, their claims and rules, and the 27 → 28 lift, with every other byte of the release preserved? See the README's preservation table and `delta_check.py`.
4. Is the boundary right? The packet leaves out:
   - GM discretionary XP;
   - defeat and neutralization, and world state;
   - party credit and division;
   - adding XP to a character;
   - choosing the in-lair value;
   - any reader.

## Decisions this review cannot make

- **Archmage, a source conflict for the Owner.** The stat block prints XP 8,000 (markdown :10881 and PDF p. 305). The CR 12 table cell is 8,400. The fact types the printed 8,000 and decides nothing.
  - *Correction, 8 December 2026 (Codex review finding).* This was not a decision for the Owner. The stat block's CR line gives "the Experience Points characters receive for defeating a monster" (`rules-glossary.md`:1364). That specific statement supersedes the general table (`playing-the-game.md`:105–109, `monsters.md`:205–207, `gameplay-toolbox.md`:965). So the printed 8,000 governs, and the table's 8,400 remains a recorded discrepancy. See `ARCHMAGE-XP-ADDENDUM.md`. No pin changes.
- **"In lair", known missing authority.** SRD 5.2.1 does not define a lair. Both printed values are typed, and neither is chosen.

Reply with findings against the pins above. Any finding that changes `c16.json` changes every downstream digest, and the preview must be rebuilt.
