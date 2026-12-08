# CRD Issue 15d (#231): C15 successor recording — prepared, NOT recorded

**Status: blocked before recording.** No C15 successor exists. Nothing is selected, pinned, packaged, recertified or regenerated, and recorded C14 is still the selected release.

## Approval

`codex-approval-2026-12-08.md` (`8a91e6b9…702a`) and `codex-approval.json` record the approval. **Codex is the approver, not the Owner.** Codex acted under the Owner's standing delegation (*"You can approve future recordings of verified SRD data."*, the Owner's own words of 2026-12-07). The receipt quotes Codex's approval sentence exactly. It does not present the Codex handoff as the Owner's words.

The approval covers `7fa8d956` under schema 27, preview SHA-256 `831dd70c…deb1`. Before writing the receipt, these were checked against the committed packet at that head:

- the report's `preview_sha256` and schema 27;
- the builder's SHA-256 equals the report's `builder_sha256` (`16eb65ce…eb35`);
- the delta report names the same preview;
- `c15.json` equals its pin.

## Recorder

`record_successor.py` is the C13 multi-batch recorder, adapted for C15:

- two batches, accepted in anchor order (`classes`, then Foundations);
- approver `Codex (under Owner delegation)`, and a rule that names the approval and the delegation, not an Owner acceptance;
- re-issued evidence rows taken from the packet: 2 batch, 1,180 record and 47 review-unit rows;
- 22 untouched batches;
- lift `5d-lift-schema-26-to-27`.

It checks the in-repository pins and the receipt before it reads any private input.

A run on this head with no private inputs gave this result:

- all 14 in-repository pins pass;
- the receipt and packet checks pass;
- the run stops, as designed, at the missing private store.

## Blocker

This session may read only this checkout. Reading or copying from `D:/AI/Claude/15d-multiclass-prerequisites/…/native-c15/preview` and `D:/AI/Claude/_scratch_15d/c13-native/inputs` was refused. The recording needs these files:

| File | Pin |
| --- | --- |
| `native-c15/preview/srd-5-2-1-corpus-8781d4e0-a3b-c15-PREVIEW.json` | `831dd70c…deb1` |
| `native-c15/preview/classes-C15-PROPOSAL.json` | `52e9acde…dbe7` |
| `native-c15/preview/character-creation-foundations-C15-PROPOSAL.json` | `4aadfa18…11cf` |
| private store `rel/afterworlds.db` | `common.STORE_SHA256` |
| private store `rel/leaves.json` | `700b502b…42f7` |
| `classes` C13 proposal (`--classes`) | `99c61983…aff8` |
| Foundations C14 proposal (`--foundations`) | `57d5c7a3…1191` |

The two prior proposals may not be in either named directory.

**To resume:**

1. Relaunch with those directories allowed, or place the files in this checkout. The preview files go in `native-c15/preview/`, which is git-ignored; the rest go in a local ignored scratch folder.
2. Run:

   ```
   python review-15d-m1/recording-c15/record_successor.py --inputs <dir> --classes <file> --foundations <file>
   ```

3. Then do the C14 steps:
   - selection: supersede C14's digest, update `MANIFEST.in` and `pyproject.toml`, and move `CERTIFIED_RELEASE`;
   - governing-component recertification and the behaviour matrix;
   - inventory regeneration and the stale-input control;
   - the publication and compatibility tests.
