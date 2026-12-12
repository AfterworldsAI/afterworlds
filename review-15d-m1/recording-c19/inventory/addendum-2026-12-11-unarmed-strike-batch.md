# CRD Issue 15d (#231): addendum to the approved C19 packet, 11 December 2026

**What this is.** A dated correction of one factual statement in the Codex-approved C19 candidate. It is kept outside the approved packet, which stays byte-identical. It changes no fact, no recorded byte and no approval. It grants no acceptance, recording, selection or publication.

## The approved packet stays as approved

The recorder binds these bytes by digest (`../codex-approval.json`, `c19_sha256`). Commit `4bace4fd` restored them after `85acfb46` had edited them in place.

| File | SHA-256 on 11 December 2026 |
|---|---|
| `../../candidate-c19/c19.json` | `14e61d2e5217bc901dbcb812624e352f84dd6a35c2f50b510adf987c9170dc7d` (equals the approval's `c19_sha256`) |
| `../../candidate-c19/reviewed.json` | `33a09160f4f1fe3eaf44c5de5af26ac395ab9583db64adb2216d1a83f69d004d` |
| `../../candidate-c19/README.md` | `311780afcf479335885f70f709f8168736acc21869c878db982cd72b6d0ed5cd` |

Do not edit them to apply this correction. Read them together with this addendum.

## The correction

**As approved:** the candidate's `not_in_this_candidate` entry for an Unarmed Strike's own damage (`rules-glossary.md`:1497, `glossary.unarmed_strike/damage_option`) says the component "belongs to an accepted batch (rules-glossary-completion)". The same wording appears at `c19.json`:940, `reviewed.json`:113 and `README.md`:118.

**Corrected:** the component belongs to the accepted batch **`actions-pilot`**. So do the other four components of `glossary.unarmed_strike` (`definition`, `effect_choice`, `grapple_option`, `shove_option`). The recorded stores both say so:

| Recorded store | SHA-256 | Batch of every `glossary.unarmed_strike` span |
|---|---|---|
| C19 (selected) | `bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7` | `actions-pilot` |
| C18 (superseded) | `970426d2217a2cc05f3ff9e454700bdb426a9c11d2e39adeca1bee2b92d8a80f` | `actions-pilot` |

**The deferral's reason stands.** The reason is that "the accepted proposal is not on disk". The batch's accepted proposal is still not on disk:

- Recorded C19's schema anchor for `actions-pilot` is proposal identity `51d72a0e059958dd33b2912e14c628aad6c2a9c02f1af8f070b7d3dcd33cf014`.
- Two `actions-pilot` proposals are on disk, `.claude/review-notes/issue-5d-actions-pilot-REGEN-3fe24ff6-PROPOSAL.json` (`86d51bf7…`) and `…-REGEN-574662e9-PROPOSAL.json` (`62594095…`). Neither has that identity.

The Unarmed Strike's damage stays deferred, not decided. C19 types none of it.

**Unchanged and correct.** The approved statement that the glossary's Heroic Inspiration entry (`rules-glossary.md`:865-869) sits in `rules-glossary-completion` holds (`c19.json`:970, `reviewed.json`:131, `README.md`:129):

- Both `glossary.heroic_inspiration` components are in that batch in both stores.
- Its schema anchor `38dc2df7…` matches neither on-disk REGEN proposal (`e7772018…`, `99f85c48…`).

**Not affected.** The recorded C19 bytes do not contain the wrong batch name. Neither do the native-C19 preview proposals. The error is only in the candidate's prose.

## What the runtime does with an Unarmed Strike

The runtime makes no Unarmed Strike attack. It does not offer one; see `tests/pipeline/orchestrator/test_character_reaction_turn.py::test_an_unarmed_kael_cannot_be_offered_an_opportunity_attack`. So Rage Damage's `made_with: unarmed_strike` half has no route to execute. Only the weapon half executes (`rage.for_attack`). This is why the inventory row `classes.barbarian.rage/rage_damage` stays `open` (see `README.md` here).

## Evidence

`verify_batch_membership.py` (in this folder) reads both stores and the on-disk proposals and prints the tables above. It writes nothing. Run it from the repository root:

```text
python review-15d-m1/recording-c19/inventory/verify_batch_membership.py
```
