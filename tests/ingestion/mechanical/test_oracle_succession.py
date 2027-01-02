"""Same-release oracle succession by artifact digest (CRD Issue 2b G1).

A successor for the same 5c release cannot be selected by release version, so
resolution skips a committed file whose exact bytes a recorded successor
supersedes. Exercised through the directory-parameterized resolver.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from afterworlds.ingestion.mechanical import oracle
from afterworlds.ingestion.mechanical.acceptance import accept_proposal
from afterworlds.ingestion.mechanical.oracle import (
    OracleLoadError,
    _resolve_committed_inputs,
    accepted_inputs_payload,
)
from afterworlds.ingestion.mechanical.representation import (
    AbilityScore,
    CharacterAdvancementRowFact,
    ClassPrimaryAbilityFact,
    ContributorStated,
    CreatedCreatureTurn,
    CreatedCreatureTurnFact,
    CreatureExperiencePointsFact,
    CreatureInitiativeFact,
    CreatureRollModifierFact,
    CreatureSkillBonus,
    CreatureSkillsFact,
    CreatureSpeedFact,
    MovementMode,
    MulticlassPrerequisiteFact,
    Skill,
    fact_payload,
)
from tests.ingestion.mechanical.conftest import PACKAGE_UUID, RELEASE_VERSION
from tests.ingestion.mechanical.test_proposal_boundary import _proposal

#: The recorded CRD Issue 15d M1 C11 successor (2026-12-06 UTC).
C11_SHA256 = "787e3068414cee81ef6c768f72f1f33b960de885bc01e850161068327c0228af"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C12 successor (2026-12-06 UTC).
C12_SHA256 = "9feca7350006653deb6c022c5badacbf528e836c7709c7a432a553bd2fda44c8"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C13 successor (2026-12-07 UTC).
C13_SHA256 = "61dd5661957c01d6688dfe85336a3f590817b7280be0f5ef7c74ab31a891b433"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C14 successor (2026-12-08 UTC).
C14_SHA256 = "dfbf56ea0e2c9b1f0f0240dae5bf069622f2c0e8bc8bdf9e6589158f082b015e"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C15 successor (2026-12-08 UTC).
C15_SHA256 = "f7e14a750e78110f67ae6a9eab98c1d679afb13077ee6d64a904bee1b0d53595"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C16 successor (2026-12-08 UTC).
C16_SHA256 = "6aa3ac8d43b756c51465db81e53ff9428a6b392c624dc8bcdcf92739f118a0a5"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C17 successor (2026-12-10 UTC).
C17_SHA256 = "cd9c2d58a1fa6f8b8c2094241aa497c0ac984576f22702d3e07285071833cda3"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C18 successor (2026-12-10 UTC).
C18_SHA256 = "970426d2217a2cc05f3ff9e454700bdb426a9c11d2e39adeca1bee2b92d8a80f"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C19 successor (2026-12-12 UTC).
C19_SHA256 = "bac6df17d9b3e472431b6995ab11b455518f473151a2b70940f16b38b89010e7"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C20 successor (2026-12-13 UTC).
C20_SHA256 = "a2977e16fc83198e264e0535691c2956fce979052628d65a1b266ba1bb00b389"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C21 successor (2026-12-13 UTC).
C21_SHA256 = "53e9da063932f0674273df3538e9b0cdb670a449675fbbd354b6a0f63e135832"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C22 successor (2026-12-14 UTC).
C22_SHA256 = "294a6e728631a32ef9ca57aceabde921120887604195b8c0e626b84ef6d89f26"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C23 successor (2026-12-14 UTC).
C23_SHA256 = "feef6b382e2ba7dfcc47a30b917347517a8907361ab9e7b11fff0ff22e81224c"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C24 successor (2026-12-16 UTC).
C24_SHA256 = "b7216657b32f8363c74e52c9a2c9879c0ce6089f299295f923d8f18abb32acdb"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C25 successor (2026-12-19 UTC).
C25_SHA256 = "f0bb90a4f05dd71eda554cbcb6174cc8aeced30c239becb13bb3c16a5839d54c"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C26 successor (2026-12-21 UTC).
C26_SHA256 = "66910f563dbc423b900bdddcb0f24eb53d38daca5bb94d9b7f8d59ed61829440"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C27 successor (2026-12-25 UTC).
C27_SHA256 = "919da727a285b704fd216b4f9b7795d7364a26fb6f370e1c7ab3ca89628f392b"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C28 successor (2026-12-31 UTC).
C28_SHA256 = "344bb8a83546b4188e4e5997194f46b738f96b30251927c3125a8213ae15aca6"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C29 successor (2026-12-31 UTC).
C29_SHA256 = "c9e8568306df99c6dc792ccdcaf6a16b99a5102a03bd1b172da01b8d345033f1"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C30 successor (2027-01-01 UTC): C29 carried
#: across ``5d-lift-schema-41-to-42`` and nothing else.
C30_SHA256 = "b3f831e140b9fbfb6324bf2d0507313490f7135f147e7a8b89bc12e07817a848"  # noqa: E501  # pragma: allowlist secret
#: The recorded CRD Issue 15d C31 successor (2027-01-01 UTC): C30 with
#: ``combat-damage-breaking`` replaced, at schema 43.
C31_SHA256 = "5c662d2366256f7f76edd1243271fe5608e5c881668ceac5c34e349be8d35197"  # noqa: E501  # pragma: allowlist secret


def _accepted(tmp_path: Path, name: str, reviewer: str) -> Path:
    proposal = _proposal()
    inputs = accept_proposal(
        proposal,
        batch_id="batch-1",
        rule="every span of the bounded fixture",
        resolved_scope=tuple(p.span.span_id for p in proposal.proposed_spans),
        reviewer=reviewer,
        accepted_at="2026-10-10T00:00:00Z",
    )
    path = tmp_path / name
    path.write_text(json.dumps(accepted_inputs_payload(inputs)), encoding="utf-8")
    return path


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_two_claimants_for_one_release_are_refused(tmp_path: Path) -> None:
    _accepted(tmp_path, "a.json", "prior")
    _accepted(tmp_path, "b.json", "successor")
    with pytest.raises(OracleLoadError, match="2 committed oracles"):
        _resolve_committed_inputs(PACKAGE_UUID, RELEASE_VERSION, tmp_path)


def test_a_superseded_digest_leaves_the_successor_as_the_one_claimant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prior = _accepted(tmp_path, "a.json", "prior")
    _accepted(tmp_path, "b.json", "successor")
    before = prior.read_bytes()
    monkeypatch.setattr(oracle, "SUPERSEDED_ORACLE_SHA256", frozenset({_digest(prior)}))
    resolved = _resolve_committed_inputs(PACKAGE_UUID, RELEASE_VERSION, tmp_path)
    assert resolved is not None
    assert {a.reviewer for a in resolved.acceptances} == {"successor"}
    assert prior.read_bytes() == before  # kept byte for byte, only skipped


def test_superseding_the_only_claimant_resolves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prior = _accepted(tmp_path, "a.json", "prior")
    monkeypatch.setattr(oracle, "SUPERSEDED_ORACLE_SHA256", frozenset({_digest(prior)}))
    assert _resolve_committed_inputs(PACKAGE_UUID, RELEASE_VERSION, tmp_path) is None


def test_only_the_predecessor_g1_c5_and_c7_to_c30_are_superseded_by_digest() -> None:
    """The original artifact, its CRD Issue 2b G1 successor, the CRD Issue 15c
    native C5, C7 and C8 successors, the CRD Issue 15b C9 successor, the #211
    C10 successor and the CRD Issue 15d M1 C11, C12, C13, C14, C15, C16, C17,
    C18, C19, C20, C21, C22, C23, C24, C25, C26, C27, C28, C29 and C30
    successors, each kept byte for byte; the CRD Issue 15d C31 successor is
    the one claimant."""
    directory = oracle.COMMITTED_ORACLE_DIR
    prior = directory / "srd-5-2-1-corpus-8781d4e0-a3b.json"
    g1 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-g1.json"
    c5 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-15c.json"
    c7 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-15c-c7.json"
    c8 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-15c-c8.json"
    c9 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-15b-c9.json"
    c10 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c10.json"
    c11 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c11.json"
    c12 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c12.json"
    c13 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c13.json"
    c14 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c14.json"
    c15 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c15.json"
    c16 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c16.json"
    c17 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c17.json"
    c18 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c18.json"
    c19 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c19.json"
    c20 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c20.json"
    c21 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c21.json"
    c22 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c22.json"
    c23 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c23.json"
    c24 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c24.json"
    c25 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c25.json"
    c26 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c26.json"
    c27 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c27.json"
    c28 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c28.json"
    c29 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c29.json"
    c30 = directory / "srd-5-2-1-corpus-8781d4e0-a3b-c30.json"
    assert {
        _digest(prior),
        _digest(g1),
        _digest(c5),
        _digest(c7),
        _digest(c8),
        _digest(c9),
        _digest(c10),
        _digest(c11),
        _digest(c12),
        _digest(c13),
        _digest(c14),
        _digest(c15),
        _digest(c16),
        _digest(c17),
        _digest(c18),
        _digest(c19),
        _digest(c20),
        _digest(c21),
        _digest(c22),
        _digest(c23),
        _digest(c24),
        _digest(c25),
        _digest(c26),
        _digest(c27),
        _digest(c28),
        _digest(c29),
        _digest(c30),
    } == oracle.SUPERSEDED_ORACLE_SHA256
    assert _digest(g1) == (
        "2ccbaeba6de75d9787fbdd407e42dc2425fa20d4d26bcc298b681b550bd11258"  # noqa: E501  # pragma: allowlist secret
    )
    assert _digest(c5) == (
        "23e5d8e0fac60e3f5417b3a41e40e6f475366dd385856f38c42104f4dd264f69"  # noqa: E501  # pragma: allowlist secret
    )
    assert _digest(c7) == (
        "2853f30a832ca581c9d4169b82d0c360f3d6a2d78f0ad8980de9997eef51f373"  # noqa: E501  # pragma: allowlist secret
    )
    assert _digest(c8) == (
        "ead7fa9d4fde484098f71221ca5ef82dfb2c82229d8fca80ab5feeb4e4d62d0d"  # noqa: E501  # pragma: allowlist secret
    )
    assert _digest(c9) == (
        "01729b532a0ff46047608d9e46d539851ba2c9a32aaa9e0468ae0babb902ec7b"  # noqa: E501  # pragma: allowlist secret
    )
    assert _digest(c10) == (
        "ebaf532cfe28463779e31de13ebbdec27867ed13842ec0661d34510ed15259d3"  # noqa: E501  # pragma: allowlist secret
    )
    assert _digest(c11) == C11_SHA256
    assert _digest(c12) == C12_SHA256
    assert _digest(c13) == C13_SHA256
    assert _digest(c14) == C14_SHA256
    assert _digest(c15) == C15_SHA256
    assert _digest(c16) == C16_SHA256
    assert _digest(c17) == C17_SHA256
    assert _digest(c18) == C18_SHA256
    assert _digest(c19) == C19_SHA256
    assert _digest(c20) == C20_SHA256
    assert _digest(c21) == C21_SHA256
    assert _digest(c22) == C22_SHA256
    assert _digest(c23) == C23_SHA256
    assert _digest(c24) == C24_SHA256
    assert _digest(c25) == C25_SHA256
    assert _digest(c26) == C26_SHA256
    assert _digest(c27) == C27_SHA256
    assert _digest(c28) == C28_SHA256
    assert _digest(c29) == C29_SHA256
    assert _digest(c30) == C30_SHA256
    assert _digest(directory / "srd-5-2-1-corpus-8781d4e0-a3b-c31.json") == C31_SHA256


#: The eleven proposals the Owner accepted with the exact native C5 packet
#: (``.claude/review-notes/issue-15c-native/OWNER-ACCEPTANCE-PACKET.md``).
_ACCEPTED_15C_PROPOSALS = {
    "animals": "efa248a979c21d293701253cda86b561b876bec332667437769abebbb06221c9",  # noqa: E501  # pragma: allowlist secret
    "character-origins-feats": (
        "20716b7dcadd5e1216ff3594c5aa654cb41c2961fe49048b0c853c1eed381838"  # noqa: E501  # pragma: allowlist secret
    ),
    "checks-actions-rests": (
        "f459a65ded7f0f5eab59c6e57a357e8015efff973976aa17a89fb42c9422096d"  # noqa: E501  # pragma: allowlist secret
    ),
    "classes": "536c569f4226be24496edd8c1c1f27e59a6f873c7fcd53188aad9abc3a821e83",  # noqa: E501  # pragma: allowlist secret
    "combat-damage-breaking": (
        "75ce69ce7e2e5da48743dcb24c066540b90bdf9a116ba84e78959759be5cea7d"  # noqa: E501  # pragma: allowlist secret
    ),
    "core-play-completion": (
        "a9330308d5905b1ab6c296d34b149c2bf95332b91e5a7c75e94c6c50a33becb6"  # noqa: E501  # pragma: allowlist secret
    ),
    "equipment": "b01f54b917653f83b7dbeebd6ad54757bdf183f71235d76e9198815f21789c4b",  # noqa: E501  # pragma: allowlist secret
    "magic-items": "bc4979d74a841065af99502e0cf20d157ab4bedd1fd7a9724a2130ffa092e712",  # noqa: E501  # pragma: allowlist secret
    "monsters": "ff24d9daf6dd81a760778865a011a5da236b56514a32753c2a8034f5f3eec617",  # noqa: E501  # pragma: allowlist secret
    "spell-descriptions": (
        "dce22fbd6f89a61cbd7ab5efa0be75f81eec87840ae91731e8162c8fabfbbdc9"  # noqa: E501  # pragma: allowlist secret
    ),
    "spellcasting": "1033979c0b9308aed91f413826477c0318c054ae6af074b0a17b1fd3fe05363f",  # noqa: E501  # pragma: allowlist secret
}


#: The two proposals the Owner accepted with the exact consolidated C7
#: packet (``.claude/review-notes/issue-15c-c7-native/OWNER-PACKET.md``).
_ACCEPTED_C7_PROPOSALS = {
    "character-origins-feats": (
        "1e7b63d3800154eee539297b0ae5d4f9efbfe21c1776986db133e3cc046bfd28"  # noqa: E501  # pragma: allowlist secret
    ),
    "equipment": "b8c65454cae97f82cdb96c857aad84c70ba8c78e96fa24f1e95e89360e144a76",  # noqa: E501  # pragma: allowlist secret
}


#: The five proposals the Owner accepted with exact C8
#: (``.claude/review-notes/issue-15c-c8-native/owner-acceptance-2026-10-13.md``).
_ACCEPTED_C8_PROPOSALS = {
    "animals": "db3f0d2dd9c997f4f2edc1f8fd361244becf7720ab80834c7e2828d971e92014",  # noqa: E501  # pragma: allowlist secret
    "character-origins-feats": (
        "301572d46bc655125bc45ad8d08b53d044c0d28014c2ea0340bedd08d2a20f5f"  # noqa: E501  # pragma: allowlist secret
    ),
    "magic-items": "d88713097ad106b5e645b35cf1e0f1bffaa6408a8cd7af2faa4da68331f6996b",  # noqa: E501  # pragma: allowlist secret
    "monsters": "bec1bedc4097a7b42c6acbf64c6131688caa2c86cc85616006b2de1a85c886be",  # noqa: E501  # pragma: allowlist secret
    "spell-descriptions": (
        "1c01d1e4f603acebf8baa14b909b7b07406e0e3f0c27330a305363f923d527c7"  # noqa: E501  # pragma: allowlist secret
    ),
}


#: The four proposals the Owner accepted with PR #194 and the native C9 packet
#: (``.claude/review-notes/issue-15b-c9-recording/owner-acceptance-2026-10-14.md``).
_ACCEPTED_C9_PROPOSALS = {
    "animals": "3c6fa54203a5412d1d93b524d52ddb4fe80eb8627152c7761e14ac211c7305f3",  # noqa: E501  # pragma: allowlist secret
    "magic-items": "b5412d4bde82e7153f119783da126ac1251fcaa106cbe094f2416bd3400f9bc6",  # noqa: E501  # pragma: allowlist secret
    "monsters": "6445a5b1433ec73f9972c78f7d4f9edfd1bf204debc588ce55272effae3824ab",  # noqa: E501  # pragma: allowlist secret
    "spell-descriptions": (
        "2f296a37e843fc408a0b8cdab542d651364345c04d74cf36154a3e2479d3897b"  # noqa: E501  # pragma: allowlist secret
    ),
}


#: The four proposals the Owner accepted with the native C10 creature Speed
#: packet (``.claude/review-notes/issue-211-creature-speed/recording/
#: owner-acceptance-2026-12-03.md``).
_ACCEPTED_C10_PROPOSALS = {
    "animals": "6e2389500d55402f96796230d770e42d5d0646285c551d107adcdc236ec28bc4",  # noqa: E501  # pragma: allowlist secret
    "magic-items": "c1f2309c71fa7ffa3a859d45248bf419bc9c6647b4634400e9ed9387caa2ba50",  # noqa: E501  # pragma: allowlist secret
    "monsters": "6b0a66d7fe85af2365c35491ae8141fa6cd8150c0bfc4d5053339a4a8a01f877",  # noqa: E501  # pragma: allowlist secret
    "spell-descriptions": (
        "7233013a264d3d1588d747ac5e6e2b3ed6a1a82d7d1edc7a4e1b9d13e41a865b"  # noqa: E501  # pragma: allowlist secret
    ),
}


#: The five proposals the Owner accepted with the native C11 packet
#: (``review-15d-m1/recording-c11/owner-acceptance-2026-12-05.md``).
_ACCEPTED_C11_PROPOSALS = {
    "animals": "57442df9041428a59e44dfd72c19edde37a6a657b8dd8709cd2ddc82446068e2",  # noqa: E501  # pragma: allowlist secret
    "classes": "ad670f974e94dd70432c995972113606a43e6a988587231791a7a8efe6d4cf16",  # noqa: E501  # pragma: allowlist secret
    "magic-items": "cde88861804a72672f21f084678150e39b93f0dd53a777a8be1ef2ae1b04aaac",  # noqa: E501  # pragma: allowlist secret
    "monsters": "4ad18d1527ebc1607ae9e623ad3b29f78b2e2298ae9f88eccf3abfe0ca976765",  # noqa: E501  # pragma: allowlist secret
    "spell-descriptions": (
        "e02aa0f1d7332afc4fd64e65f9d562cdc70e71d7b22cc72435cf13a0b49b8b47"  # noqa: E501  # pragma: allowlist secret
    ),
}


#: The one proposal the Owner accepted with the native C12 packet
#: (``review-15d-m1/recording-c12/owner-acceptance-2026-12-06.md``).
_ACCEPTED_C12_PROPOSALS = {
    "monsters": "41e7e0ddbe1c4f9b05e95282a270ab4b075e9b1ff70959de202b05996d7279fe",  # noqa: E501  # pragma: allowlist secret
}


#: The three proposals the Owner accepted with the native C13 packet
#: (``review-15d-m1/recording-c13/owner-acceptance-2026-12-07.md``).
_ACCEPTED_C13_PROPOSALS = {
    "character-creation-foundations": (
        "5caebb52676ff969450c785a9e4120375a9eddc3189e1465d35a15022ef1a5ae"  # noqa: E501  # pragma: allowlist secret
    ),
    "character-origins-feats": (
        "236f1cb75e2a44f8075718586425cf60bc380903d0ffc5b8f8feabc5aba14150"  # noqa: E501  # pragma: allowlist secret
    ),
    "classes": "8755d637d7cd3faae5c6e09d642b4b3e22f0e70c07c73fc4026b500a3ea3225b",  # noqa: E501  # pragma: allowlist secret
}


#: The one proposal the Owner accepted with the native C14 packet
#: (``review-15d-m1/recording-c14/owner-acceptance-2026-12-07.md``).
_ACCEPTED_C14_PROPOSALS = {
    "character-creation-foundations": (
        "019b80189ee7784ab3b4e8f23ba74a55ff4a9c57ca265261911a249849810a9e"  # noqa: E501  # pragma: allowlist secret
    ),
}


#: The two proposals Codex approved, under the Owner's standing delegation,
#: with the native C15 packet (``review-15d-m1/recording-c15/
#: codex-approval-2026-12-08.md``).
_ACCEPTED_C15_PROPOSALS = {
    "classes": "a1da46fa68ce12d89bf4cec2e76b3d5c088a0d12e5a971fed78040878c122581",  # noqa: E501  # pragma: allowlist secret
    "character-creation-foundations": (
        "af2a47b655c34aca1f916f4626eb5a41dd3a347f42a2a704db89e4f6fd5cfb80"  # noqa: E501  # pragma: allowlist secret
    ),
}


#: The four proposals Codex approved, under the Owner's standing delegation,
#: with the native C16 packet (``review-15d-m1/recording-c16/
#: codex-approval-2026-12-08.md``).
_ACCEPTED_C16_PROPOSALS = {
    "spell-descriptions": (
        "421092fa93310355f95d459385d6840fe64fde5613d4a6d7dc19e237cbb08a3a"  # noqa: E501  # pragma: allowlist secret
    ),
    "magic-items": "9ac01e7d58034bc9a5a36e6a27074e0c728ddf9ac98439a7f3bed8b089f19dde",  # noqa: E501  # pragma: allowlist secret
    "animals": "5cd4afd2db45c3265db83b73e9b635a6d9efd82429bbb76ac4eef23d08af807b",  # noqa: E501  # pragma: allowlist secret
    "monsters": "fef7951e573265916f2650e3d7942c50ce7b5b03e71f6d420889f58df7ff1b85",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C16, whose 336 facts the recording typed.
_C16_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c16/c16.json"
)


#: The one proposal Codex approved, under the Owner's standing delegation,
#: with the native C17 revision-2 packet (``review-15d-m1/recording-c17/
#: codex-approval-2026-12-10.md``).
_ACCEPTED_C17_PROPOSALS = {
    "classes": "8656fa037be57d89493947aa32d54c88b9376f3ae133dadcb2ef1c8569b24b22",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C17 (revision 2), whose nine facts the
#: recording typed.
_C17_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c17/c17.json"
)
#: Schema 29's six new families.
_C17_FAMILIES = frozenset(
    {
        "effect_lasts",
        "check_ability_option",
        "feature_uses",
        "effect_ends_early",
        "effect_extension",
        "effect_maximum_duration",
    }
)


#: The one proposal Codex approved, under the Owner's standing delegation,
#: with the native C18 packet (``review-15d-m1/recording-c18/
#: codex-approval-2026-12-10.md``).
_ACCEPTED_C18_PROPOSALS = {
    "classes": "0c1b0b18591f865d11a782dca9c5946cd191eef8e3ad3b154ca8df65097fff8a",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C18, whose one fact the recording typed.
_C18_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c18/c18.json"
)


#: The three proposals Codex approved, under the Owner's standing delegation,
#: with the native C19 packet (``review-15d-m1/recording-c19/
#: codex-approval-2026-12-11.md``).
_ACCEPTED_C19_PROPOSALS = {
    "checks-actions-rests": (
        "850774468a6b36efd48186656e2f685c1024ccd622660ae14f5181b8471549e5"  # noqa: E501  # pragma: allowlist secret
    ),
    "character-origins-feats": (
        "6f4d4c4e58d709d673fd2cf4eb0fad990ffabfb51dbbfe82658d4cd52465f34c"  # noqa: E501  # pragma: allowlist secret
    ),
    "classes": "de3ef5ac0959fc10172b3c284da1bea215c7f6748adbaf7b18bfc9ef17c93e49",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C19, whose seventeen facts the recording typed.
_C19_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c19/c19.json"
)


#: The two proposals Codex approved, under the Owner's standing delegation,
#: with the native C20 packet (``review-15d-m1/recording-c20/
#: codex-approval-2026-12-12.md``).
_ACCEPTED_C20_PROPOSALS = {
    "combat-damage-breaking": (
        "132778a77a6b23d8f3af695bb8fa8fb59606f994602bdf544f39e77300102ae7"  # noqa: E501  # pragma: allowlist secret
    ),
    "classes": "423de9a4eea0bd1d1584ee84b2c8ed458cf39680fdf8e31f6a14251bc78263ee",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C20 (revision 2), whose six facts the
#: recording typed.
_C20_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c20/c20.json"
)


#: The two proposals Codex approved, under the Owner's standing delegation,
#: with the native C21 packet (``review-15d-m1/recording-c21/
#: codex-approval-2026-12-13.md``).
_ACCEPTED_C21_PROPOSALS = {
    "monsters": "6362b43fced5015afe7724c9d2bf33faad143f5da85067706fba687957d0b1dd",  # noqa: E501  # pragma: allowlist secret
    "classes": "237d3c2dfdb94e827c53ee05dca824b24243fccbc6e583dc0f265a142054e66e",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C21, whose five facts the recording typed.
_C21_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c21/c21.json"
)


#: The two proposals Codex approved, under the Owner's standing delegation,
#: with the native C22 packet (``review-15d-m1/recording-c22/
#: codex-approval-2026-12-13.md``).
_ACCEPTED_C22_PROPOSALS = {
    "character-origins-feats": "0fc722d1be358db83dcc7a71d448194ec7348bd02ad43628b249732ed8b943f2",  # noqa: E501  # pragma: allowlist secret
    "classes": "561a7651ce5e0f60a299c2bf49d70e35a40a12f1467ddcb6e88c50cafbf17996",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C22, whose 55 sheet grants the recording typed.
_C22_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c22/c22.json"
)

#: The five proposals Codex approved, under the Owner's standing delegation,
#: with the native C23 packet (``review-15d-m1/recording-c23/
#: codex-approval-2026-12-14.md``).
_ACCEPTED_C23_PROPOSALS = {
    "actions-pilot": "30f0358b885ab002db2061bff30d4aa3190d360751a8beddf7b7655e3861c988",  # noqa: E501  # pragma: allowlist secret
    "class-option-catalogues": "f251bfdda8d19c5d03cccf481bd208575e0c8939544cc47eb119875d0475bcc3",  # noqa: E501  # pragma: allowlist secret
    "checks-actions-rests": "5a0c4b652a3299e521adcae800eb978aff2689edd5325021b7f454ad0da5381f",  # noqa: E501  # pragma: allowlist secret
    "character-origins-feats": "6f1c977886bc33ef3a3e079694ed9800cae7c730cb8209b7c7dfa8093ea2c211",  # noqa: E501  # pragma: allowlist secret
    "classes": "8a4242b9242c5f0f2d46d83d0cb521159ccee3cb31ce392ca9ad4bd4bfb3b273",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C23, whose 11 facts the recording typed.
_C23_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c23/c23.json"
)

#: The three proposals Codex approved, under the Owner's standing delegation,
#: with the native C24 packet (``review-15d-m1/recording-c24/
#: codex-approval-2026-12-16.md``).
_ACCEPTED_C24_PROPOSALS = {
    "magic-items": "73da17054257643daba3ecc76579a001ccc41d165f3a5802da0bfbe921deaee8",  # noqa: E501  # pragma: allowlist secret
    "character-origins-feats": "ad3f739ba6a5d36b7ebab1dd245d0e6195b41b7f724730435b5dbbd35ae128b0",  # noqa: E501  # pragma: allowlist secret
    "classes": "226387df83c85316030a0716522f6fc00ac349d19122eb62d9e8c513d83857ec",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C24, whose 12 facts the recording typed.
_C24_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c24/c24.json"
)

#: The two proposals whose C25 preview Codex approved, under the Owner's
#: standing delegation (``review-15d-m1/recording-c25/
#: codex-approval-2026-12-18.md``).
_ACCEPTED_C25_PROPOSALS = {
    "checks-actions-rests": "404efcc46db6dc641cb9f67058e5a0e69fc46879e750634149cb4a24bfa79cdd",  # noqa: E501  # pragma: allowlist secret
    "classes": "abc143bbe3b5e5199008ba32d38cfdc3b9bcef1e0cd3ffd18a0e9be8de73fdb4",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C25, whose 8 facts the recording typed.
_C25_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/candidate-c25/c25.json"
)

#: The three proposals whose C26 preview Codex approved, under the Owner's
#: standing delegation (``review-15d-m1/recording-c26/
#: codex-approval-2026-12-20.md``).
_ACCEPTED_C26_PROPOSALS = {
    "monsters": "7120c62e45e3d6d45052b930ac7124c89e7b7c31729a107febb28e7e14ebe71e",  # noqa: E501  # pragma: allowlist secret
    "character-origins-feats": "ea68ce34859c4cd3136ba3ec7230b8a5226268e708c9ee3c321cae2aff2e79da",  # noqa: E501  # pragma: allowlist secret
    "classes": "141320dcfc174877baf2e2e733904cf641246010b462ead8f34074f8b182359c",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C26, whose 15 facts the recording typed.
_C26_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/native-c26/candidate/c26.json"
)

#: The proposal whose C27 preview Codex approved, under the Owner's
#: standing delegation (``review-15d-m1/recording-c27/
#: codex-approval-2026-12-24.md``).
_ACCEPTED_C27_PROPOSALS = {
    "monsters": "e06a5cc7b069ba3b2ec904d773ceb927540419b1a2f7403cd801ccc45d1cfb11",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C27, whose 9 facts the recording typed.
_C27_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m1/native-c27/candidate/c27.json"
)

#: The twelve proposals whose C28 preview Codex approved, under the
#: Owner's standing delegation (``review-15d-m2/recording-c28/
#: codex-approval-2026-12-30.md``).
_ACCEPTED_C28_PROPOSALS = {
    "conditions-pilot": "f9ce59b73e68d2f4071f46cb48b407eb8346dfab969c95bf8997c06c5fc972f4",  # noqa: E501  # pragma: allowlist secret
    "reference-closure": "e0190c9f05f0fc328c5012e5c2c0a2612a5a9664caf87a5662413f370bc1c25d",  # noqa: E501  # pragma: allowlist secret
    "movement-closure": "974adb36bb634f531b8163a6a2ceb56a0e5635fb55ce2d504470f65baccb1626",  # noqa: E501  # pragma: allowlist secret
    "core-play-dependencies": "e357ba12f7bb96e547fd6f1c6f7455c318535b1005121ec84fa722b78c00d152",  # noqa: E501  # pragma: allowlist secret
    "rules-glossary-completion": "b8ca1cea97bed2ae7cdda4c772465259a4b8c173a6d78edd82f55c90ec8e2e98",  # noqa: E501  # pragma: allowlist secret
    "core-play-completion": "e749e5e42ab7374ac614f422f37dddfd13cea2ff7bfafd4080043f3d5a9456f4",  # noqa: E501  # pragma: allowlist secret
    "equipment": "5c9283b2e2bdcbd93fcf8ed5db78edd07342725bb817b881ab482726351ec6b0",  # noqa: E501  # pragma: allowlist secret
    "combat-damage-breaking": "b818256ddd762ea4f2ec22a8c0d82ee127e53a91d14ef607e3fed76c78cc55f4",  # noqa: E501  # pragma: allowlist secret
    "actions-pilot": "e4a78372def0b07054c874d9924572221ff0cbd5da7ddce36a967ddfe9e9bee2",  # noqa: E501  # pragma: allowlist secret
    "checks-actions-rests": "2c1ad9ceb99be72348d802b0c91226cb160c976482e20f7d3353b7b6fd9dedb4",  # noqa: E501  # pragma: allowlist secret
    "character-origins-feats": "f9558f1c30540ff122b343ebbad6135a23c6772791d1fb0fd15265941f43483f",  # noqa: E501  # pragma: allowlist secret
    "classes": "a8040dc53e91a1c4fef960f5243c80d5f1711e39a03e5d6d4b5f90499ba69e33",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C28, whose 270 facts the recording typed.
_C28_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m2/native-c28/candidate/c28.json"
)

#: The four proposals whose C29 preview Codex approved, under the
#: Owner's standing delegation (``review-15d-m2/recording-c29/``).
_ACCEPTED_C29_PROPOSALS = {
    "spell-descriptions": "b1aba321e2315ad8af0d6f5c6c8b98049645a59943df24fcf07905061724290d",  # noqa: E501  # pragma: allowlist secret
    "animals": "60862351c1a95dc3973f32c4b9904034dba305df3a50d1f0be922a292e2998ab",  # noqa: E501  # pragma: allowlist secret
    "magic-items": "0ca94d6413ac997d03c8a1ace451576b77e2aa6ff6d75b642c906a97b0f8ea1d",  # noqa: E501  # pragma: allowlist secret
    "monsters": "607ae31ee491104802346149d615663afd30e6d37a31e83e43806feea917bb3e",  # noqa: E501  # pragma: allowlist secret
}
#: The reviewed raw candidate C29, whose 309 printed senses the recording
#: typed.
_C29_CANDIDATE = (
    Path(__file__).resolve().parents[3] / "review-15d-m2/native-c29/candidate/c29.json"
)

#: The one proposal whose C31 preview Codex approved, under the Owner's
#: delegation (``review-15d-m2/recording-c31/``).
_ACCEPTED_C31_PROPOSALS = {
    "combat-damage-breaking": "f7609a218a2c481c35ad3937d134f1d8e98a184dc1255e829759fe2e7df35cd8",  # noqa: E501  # pragma: allowlist secret
}


def _candidate_facts_recorded(
    inputs: oracle.AcceptedInputs, candidate: Path
) -> tuple[dict[tuple[str, str], list[str]], dict[tuple[str, str], list[str]]]:
    """Per component, the candidate's facts as recorded, and as reviewed."""
    raw = json.loads(candidate.read_text("utf-8"))
    by_component: dict[tuple[str, str], list[str]] = {}
    for f in raw["facts"]:
        key = (f["record_key"], f["component_key"])
        by_component.setdefault(key, []).append(json.dumps(f["fact"], sort_keys=True))
    recorded = {
        (c.record_key, c.semantic_key): sorted(
            p
            for p in (json.dumps(fact_payload(f), sort_keys=True) for f in c.facts)
            if p in by_component[(c.record_key, c.semantic_key)]
        )
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in by_component
    }
    return recorded, {k: sorted(v) for k, v in by_component.items()}


def test_the_committed_release_resolves_to_the_recorded_c31_successor() -> None:
    """The C31 successor: recorded C30 with C28's ``combat-damage-breaking``
    replaced by C31's, at schema 43. C30 is recorded C29 carried across the
    41 -> 42 lift and nothing else. C29: C5's eleven accepted proposals, two
    replaced by C7's, five (one of them C7's) by C8's, four of C8's by C9's,
    those four by C10's, those four and the 15c classes proposal by C11's, C11's
    ``monsters`` by C12's, Foundations, C8's ``character-origins-feats``
    and C11's ``classes`` by C13's, C13's Foundations by C14's, C13's
    ``classes`` and C14's Foundations by C15's, C11's
    ``spell-descriptions``, ``magic-items`` and ``animals`` and C12's
    ``monsters`` by C16's, C15's ``classes`` by C17's, C17's ``classes``
    by C18's, and the 15c ``checks-actions-rests``, C13's
    ``character-origins-feats`` and C18's ``classes`` by C19's, and the 15c
    ``combat-damage-breaking`` and C19's ``classes`` by C20's, and C16's
    ``monsters`` and C20's ``classes`` by C21's, and C19's
    ``character-origins-feats`` and C21's ``classes`` by C22's, and
    ``actions-pilot`` and ``class-option-catalogues`` as last recorded,
    C19's ``checks-actions-rests`` and C22's ``character-origins-feats``
    and ``classes`` by C23's, and C16's ``magic-items`` and C23's
    ``character-origins-feats`` and ``classes`` by C24's, and C23's
    ``checks-actions-rests`` and C24's ``classes`` by C25's, and C21's
    ``monsters``, C24's ``character-origins-feats`` and C25's ``classes``
    by C26's, and C26's ``monsters`` by C27's, and twelve batches by
    C28's, and ``spell-descriptions``, ``animals``, ``magic-items`` and
    ``monsters`` by C29's; C30 records the 41 -> 42 lift; C31 at the approved
    oracle identity and schema 43 (C31 records the 42 -> 43 lift)."""
    inputs = oracle.committed_inputs_for(
        "1299484e-c72d-509b-bd8d-d0169ee1f8d2", "5.2.1-corpus.8781d4e0-a3b"
    )
    assert inputs is not None
    identities = {b.batch_id: b.proposal_identity for b in inputs.batches}
    expected = {
        **_ACCEPTED_15C_PROPOSALS,
        **_ACCEPTED_C7_PROPOSALS,
        **_ACCEPTED_C8_PROPOSALS,
        **_ACCEPTED_C9_PROPOSALS,
        **_ACCEPTED_C10_PROPOSALS,
        **_ACCEPTED_C11_PROPOSALS,
        **_ACCEPTED_C12_PROPOSALS,
        **_ACCEPTED_C13_PROPOSALS,
        **_ACCEPTED_C14_PROPOSALS,
        **_ACCEPTED_C15_PROPOSALS,
        **_ACCEPTED_C16_PROPOSALS,
        **_ACCEPTED_C17_PROPOSALS,
        **_ACCEPTED_C18_PROPOSALS,
        **_ACCEPTED_C19_PROPOSALS,
        **_ACCEPTED_C20_PROPOSALS,
        **_ACCEPTED_C21_PROPOSALS,
        **_ACCEPTED_C22_PROPOSALS,
        **_ACCEPTED_C23_PROPOSALS,
        **_ACCEPTED_C24_PROPOSALS,
        **_ACCEPTED_C25_PROPOSALS,
        **_ACCEPTED_C26_PROPOSALS,
        **_ACCEPTED_C27_PROPOSALS,
        **_ACCEPTED_C28_PROPOSALS,
        **_ACCEPTED_C29_PROPOSALS,
        **_ACCEPTED_C31_PROPOSALS,
    }
    assert {k: identities[k] for k in expected} == expected
    assert oracle.oracle_identity(inputs.oracle) == (
        "9f03810190ba4dc7697fc00f79cec54d477b05b8d534f0e794a66ecf4d34ceec"  # noqa: E501  # pragma: allowlist secret
    )
    assert inputs.oracle.schema_version == "5d-representation-schema-43"
    assert [lf.lift_id for lf in inputs.lifts][-3:] == [
        "5d-lift-schema-40-to-41",
        "5d-lift-schema-41-to-42",
        "5d-lift-schema-42-to-43",
    ]
    # C31 beside C30: of 3956 components only the occupied-space rule moves,
    # and only by its trigger and its one fact qualifier.
    c30 = oracle.load_accepted_inputs(
        oracle.COMMITTED_ORACLE_DIR / "srd-5-2-1-corpus-8781d4e0-a3b-c30.json"
    )
    was_c = set(c30.oracle.representation.components)
    now_c = set(inputs.oracle.representation.components)
    assert len(was_c) == len(now_c) == 3956
    (old,) = was_c - now_c
    (new,) = now_c - was_c
    key = ("play.combat", "ending_in_occupied_space")
    assert (old.record_key, old.semantic_key) == (new.record_key, new.semantic_key)
    assert (new.record_key, new.semantic_key) == key
    assert old.applies_when is None and not old.fact_qualifiers
    assert new.applies_when is not None
    assert new.applies_when.kind.value == "ends_turn_in_occupied_space"
    assert len(new.fact_qualifiers) == 1
    assert dataclasses.replace(new, applies_when=None, fact_qualifiers=()) == old
    del c30, was_c, now_c
    # C30 is identity-only: beside C29 it moves the schema pair and adds the
    # one lift; every other field, every fact and every acceptance is C29's.
    directory = oracle.COMMITTED_ORACLE_DIR
    c29_raw = json.loads(
        (directory / "srd-5-2-1-corpus-8781d4e0-a3b-c29.json").read_bytes()
    )
    c30_raw = json.loads(
        (directory / "srd-5-2-1-corpus-8781d4e0-a3b-c30.json").read_bytes()
    )
    assert sorted(
        k for k in c29_raw.keys() | c30_raw.keys() if c29_raw.get(k) != c30_raw.get(k)
    ) == ["acceptance", "representation_schema"]
    was, now = c29_raw["acceptance"], c30_raw["acceptance"]
    assert sorted(k for k in was.keys() | now.keys() if was.get(k) != now.get(k)) == [
        "lifts"
    ]
    assert now["lifts"][:-1] == was["lifts"]
    assert now["lifts"][-1]["lift_id"] == "5d-lift-schema-41-to-42"
    del c29_raw, c30_raw, was, now
    # C29: no applicability, no handling moves; its 309 senses land on 257
    # stat-block components that were already ``mixed``.
    c29 = json.loads(_C29_CANDIDATE.read_text("utf-8"))
    assert c29["component_applicability"] == []
    c29_keys = {(f["record_key"], f["component_key"]) for f in c29["facts"]}
    assert len(c29_keys) == 257
    assert {
        (c.record_key, c.semantic_key): c.handling.value
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in c29_keys
    } == dict.fromkeys(c29_keys, "mixed")
    # C28: no component applicability; its 163 handling moves land on
    # ``mixed``, the 16 already mixed stay so, and Dodge's benefits_lost
    # stays ``structured`` (facts beside its accepted ones).
    c28 = json.loads(_C28_CANDIDATE.read_text("utf-8"))
    assert c28["component_applicability"] == []
    c28_keys = {(f["record_key"], f["component_key"]) for f in c28["facts"]}
    c28_structured = {
        (m["record_key"], m["component_key"]) for m in c28["facts_added_to_structured"]
    }
    assert (len(c28_keys), len(c28_structured)) == (180, 1)
    assert {
        (c.record_key, c.semantic_key): c.handling.value
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in c28_keys
    } == {k: "structured" if k in c28_structured else "mixed" for k in c28_keys}
    # C27: no applicability; its 7 handling moves (the Parry Reactions) land
    # on ``mixed``, and the Sphinx's reactions and the Marilith's traits,
    # already mixed, stay so.
    c27 = json.loads(_C27_CANDIDATE.read_text("utf-8"))
    assert c27["component_applicability"] == []
    c27_keys = {(f["record_key"], f["component_key"]) for f in c27["facts"]}
    assert len(c27_keys) == 9
    assert {
        (c.record_key, c.semantic_key): c.handling.value
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in c27_keys
    } == dict.fromkeys(c27_keys, "mixed")
    # C26: no applicability; its 13 handling moves land on ``mixed`` and the
    # Champion feature and the Troll's traits, already mixed, stay so.
    c26 = json.loads(_C26_CANDIDATE.read_text("utf-8"))
    assert c26["component_applicability"] == []
    c26_keys = {(f["record_key"], f["component_key"]) for f in c26["facts"]}
    assert len(c26_keys) == 15
    assert {
        (c.record_key, c.semantic_key): c.handling.value
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in c26_keys
    } == dict.fromkeys(c26_keys, "mixed")
    # C25: no applicability; its four handling moves land on ``mixed`` and
    # Aura of Devotion and Mindless Rage, already mixed, stay so.
    c25 = json.loads(_C25_CANDIDATE.read_text("utf-8"))
    assert c25["component_applicability"] == []
    c25_keys = {(f["record_key"], f["component_key"]) for f in c25["facts"]}
    assert len(c25_keys) == 6
    assert {
        (c.record_key, c.semantic_key): c.handling.value
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in c25_keys
    } == dict.fromkeys(c25_keys, "mixed")
    # C24: no applicability; its six handling moves land on ``mixed`` and
    # the three components already mixed stay so.
    c24 = json.loads(_C24_CANDIDATE.read_text("utf-8"))
    assert c24["component_applicability"] == []
    c24_keys = {(f["record_key"], f["component_key"]) for f in c24["facts"]}
    assert len(c24_keys) == 9
    assert {
        (c.record_key, c.semantic_key): c.handling.value
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in c24_keys
    } == dict.fromkeys(c24_keys, "mixed")
    # C23: no applicability; its seven handling moves land on ``mixed`` and
    # Retaliation, already mixed, stays so.
    c23 = json.loads(_C23_CANDIDATE.read_text("utf-8"))
    assert c23["component_applicability"] == []
    c23_keys = {(f["record_key"], f["component_key"]) for f in c23["facts"]}
    assert len(c23_keys) == 8
    assert {
        (c.record_key, c.semantic_key): c.handling.value
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in c23_keys
    } == dict.fromkeys(c23_keys, "mixed")
    # C22: no applicability; its 19 handling moves land on ``mixed`` and the
    # four components that were already mixed stay so.
    c22 = json.loads(_C22_CANDIDATE.read_text("utf-8"))
    assert c22["component_applicability"] == []
    c22_keys = {(f["record_key"], f["component_key"]) for f in c22["facts"]}
    assert {
        (c.record_key, c.semantic_key): c.handling.value
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in c22_keys
    } == dict.fromkeys(c22_keys, "mixed")
    # C21: Danger Sense applies unless Incapacitated, and the four components
    # it typed on are mixed (the Troll's traits already were).
    c21 = json.loads(_C21_CANDIDATE.read_text("utf-8"))
    components = {
        (c.record_key, c.semantic_key): c
        for c in inputs.oracle.representation.components
    }
    (applies,) = c21["component_applicability"]
    danger = components[(applies["record_key"], applies["component_key"])]
    assert danger.applies_when is not None
    assert (
        danger.applies_when.kind.value,
        danger.applies_when.condition and danger.applies_when.condition.value,
        danger.applies_when.negated,
    ) == ("condition_state", "incapacitated", True)
    assert {
        k: c.handling.value
        for k, c in components.items()
        if k in {(f["record_key"], f["component_key"]) for f in c21["facts"]}
    } == dict.fromkeys(
        {(f["record_key"], f["component_key"]) for f in c21["facts"]}, "mixed"
    )
    # C29, then C28, C27, C26, C25, C24, C23, C22, C21, C20 and C19 (carried
    # unchanged): exactly each reviewed candidate's facts on its components;
    # each schema's new families hold nothing else. C29's 309: the printed
    # creature senses (no new family; ``sensory_capability`` reused).
    # C28's 270: martial class
    # features, species traits, gear, grappling, hit points and flight
    # (its 14 fact-qualifier entries are checked in its own packet and the
    # recording's comparison with the preview). C27's nine: the seven
    # Parry Reactions, Burst of Ingenuity and Reactive. C26's fifteen: the four
    # Fighting Style feats' category and effect, the four features that
    # grant one, Blessed Warrior, Druidic Warrior and the Troll's Loathsome
    # Limbs. C25's eight: the Heroic
    # Inspiration award, Aura of Protection's three, Aura Expansion, Aura of
    # Courage, Aura of Devotion and Mindless Rage. C24's twelve: the nine combat
    # contributors (Remarkable Athlete's two Advantages and Slow Fall's
    # Reaction are in accepted families). C23's eleven: Retaliation, Luck and
    # Heroic Inspiration's rerolls with the one-die limit, the Unarmed
    # Strike's reach, effect choice and attack, Gift of the Depths' Swim
    # Speed. C22's 55: Speed, Resistance and Armor Class sheet grants.
    # C21's five: Danger Sense's Dexterity-save Advantage and
    # four creatures' Regeneration. C20's six: Relentless Rage's save option,
    # Persistent Rage's three replacements, Feral Instinct's Initiative
    # Advantage and the Hit Point ceiling on receiving healing. C19's
    # seventeen: Rage's benefits, the rest rules, Trance, Resourceful, Only
    # One at a Time, Barbarian Unarmored Defense. A later candidate may type
    # more facts in an earlier schema's family (C22's two Unarmored Defense
    # rows in C19's ``unarmored_armor_class``), so those count too.
    later: list[dict[str, Any]] = []
    for candidate, count in (
        (_C29_CANDIDATE, 309),
        (_C28_CANDIDATE, 270),
        (_C27_CANDIDATE, 9),
        (_C26_CANDIDATE, 15),
        (_C25_CANDIDATE, 8),
        (_C24_CANDIDATE, 12),
        (_C23_CANDIDATE, 11),
        (_C22_CANDIDATE, 55),
        (_C21_CANDIDATE, 5),
        (_C20_CANDIDATE, 6),
        (_C19_CANDIDATE, 17),
    ):
        recorded, reviewed = _candidate_facts_recorded(inputs, candidate)
        assert recorded == reviewed
        assert sum(map(len, recorded.values())) == count
        raw = json.loads(candidate.read_text("utf-8"))
        new_families = set(raw["schema_delta"]["new_families"])
        assert Counter(
            type(f).FAMILY.value
            for c in inputs.oracle.representation.components
            for f in (*c.facts, *(f for o in c.options for f in o.facts))
            if type(f).FAMILY.value in new_families
        ) == Counter(
            f["fact"]["family"]
            for f in (*raw["facts"], *later)
            if f["fact"]["family"] in new_families
        )
        later.extend(raw["facts"])
    # C18, carried unchanged: exactly the reviewed candidate's one fact,
    # Rage's entry refused while wearing Heavy armor, on rage/rage; the only
    # one of its family.
    c18 = json.loads(_C18_CANDIDATE.read_text("utf-8"))["facts"]
    assert [
        (c.record_key, c.semantic_key, fact_payload(f))
        for c in inputs.oracle.representation.components
        for f in c.facts
        if type(f).FAMILY.value == "effect_entry_restriction"
    ] == [(f["record_key"], f["component_key"], f["fact"]) for f in c18]
    assert c18[0]["fact"] == {
        "family": "effect_entry_restriction",
        "refused_while_wearing": "heavy",
    }
    # C17, carried unchanged: exactly the reviewed candidate's nine Rage and
    # Primal Knowledge facts on their four components, one in each of the six
    # schema-29 families.
    c17 = json.loads(_C17_CANDIDATE.read_text("utf-8"))["facts"]
    wanted = {(f["record_key"], f["component_key"]) for f in c17}
    found = {
        (c.record_key, c.semantic_key): sorted(
            json.dumps(fact_payload(f), sort_keys=True)
            for f in c.facts
            if json.loads(json.dumps(fact_payload(f))) in [x["fact"] for x in c17]
        )
        for c in inputs.oracle.representation.components
        if (c.record_key, c.semantic_key) in wanted
    }
    assert found == {
        key: sorted(
            json.dumps(f["fact"], sort_keys=True)
            for f in c17
            if (f["record_key"], f["component_key"]) == key
        )
        for key in wanted
    }
    assert sum(map(len, found.values())) == 9
    # Globally, C17's one per family, plus the reviewed C28 candidate's own
    # rows in two of them: four feature_uses (Second Wind, Action Surge,
    # Monk's Focus, Channel Divinity) and Reckless Attack's effect_lasts.
    c28_in_c17 = [
        (f["record_key"], f["component_key"], f["fact"]["family"])
        for f in json.loads(_C28_CANDIDATE.read_text("utf-8"))["facts"]
        if f["fact"]["family"] in _C17_FAMILIES
    ]
    assert sorted(c28_in_c17) == [
        ("classes.barbarian.reckless_attack", "reckless_attack", "effect_lasts"),
        ("classes.fighter.action_surge", "action_surge", "feature_uses"),
        ("classes.fighter.second_wind", "second_wind", "feature_uses"),
        ("classes.monk.monks_focus", "monks_focus", "feature_uses"),
        ("classes.paladin.channel_divinity", "channel_divinity", "feature_uses"),
    ]
    assert Counter(
        type(f).FAMILY.value
        for c in inputs.oracle.representation.components
        for f in c.facts
        if type(f).FAMILY.value in _C17_FAMILIES
    ) == Counter(_C17_FAMILIES) + Counter(family for *_, family in c28_in_c17)
    assert {
        (c.record_key, c.semantic_key, type(f).FAMILY.value)
        for c in inputs.oracle.representation.components
        for f in c.facts
        if type(f).FAMILY.value in _C17_FAMILIES
    } >= set(c28_in_c17)
    # C16: one printed XP per creature profile, exactly the reviewed
    # candidate's 336 facts (27 with an in-lair alternative).
    xp = {
        (c.record_key, c.semantic_key): [
            fact_payload(f)
            for f in c.facts
            if isinstance(f, CreatureExperiencePointsFact)
        ]
        for c in inputs.oracle.representation.components
        if any(isinstance(f, CreatureExperiencePointsFact) for f in c.facts)
    }
    candidate = json.loads(_C16_CANDIDATE.read_text("utf-8"))["facts"]
    assert xp == {(f["record_key"], f["component_key"]): [f["fact"]] for f in candidate}
    assert len(xp) == 336
    assert sum(v[0]["in_lair"] is not None for v in xp.values()) == 27
    # The Archmage's stat block prints 8,000 (the CR 12 table's 8,400 is not
    # typed); the Adult Red Dragon prints 18,000, or 20,000 in lair.
    assert xp[("monsters.mages.archmage", "archmage")][0]["experience_points"] == 8000
    assert xp[("monsters.red_dragons.adult_red_dragon", "adult_red_dragon")] == [
        {
            "family": "creature_experience_points",
            "experience_points": 18000,
            "in_lair": 20000,
        }
    ]
    # C15: one Primary Ability per class core_traits, and the one multiclass
    # prerequisite on Multiclassing's prerequisites.
    entry = {
        (c.record_key, c.semantic_key): [
            fact_payload(f)
            for f in c.facts
            if isinstance(f, (ClassPrimaryAbilityFact, MulticlassPrerequisiteFact))
        ]
        for c in inputs.oracle.representation.components
        if any(
            isinstance(f, (ClassPrimaryAbilityFact, MulticlassPrerequisiteFact))
            for f in c.facts
        )
    }
    assert len(entry) == 13
    assert entry[("character_creation.multiclassing", "prerequisites")] == [
        {
            "family": "multiclass_prerequisite",
            "minimum_score": 13,
            "of_new_class": True,
            "of_current_classes": True,
        }
    ]
    assert entry[("classes.fighter", "core_traits")] == [
        {
            "family": "class_primary_ability",
            "any_of": ["strength", "dexterity"],
            "all_of": [],
        }
    ]
    assert entry[("classes.monk", "core_traits")] == [
        {
            "family": "class_primary_ability",
            "any_of": [],
            "all_of": ["dexterity", "wisdom"],
        }
    ]
    # C14: the Character Advancement table, one row per level, on one
    # component.
    advancement = {
        (c.record_key, c.semantic_key): [
            (f.level, f.experience_points, f.proficiency_bonus)
            for f in c.facts
            if isinstance(f, CharacterAdvancementRowFact)
        ]
        for c in inputs.oracle.representation.components
        if any(isinstance(f, CharacterAdvancementRowFact) for f in c.facts)
    }
    assert list(advancement) == [
        ("character_creation.level_advancement", "character_advancement")
    ]
    (table,) = advancement.values()
    assert sorted(r[0] for r in table) == list(range(1, 21))
    assert (5, 6_500, 3) in table and (20, 355_000, 6) in table
    # C13: the 43 Hit Point maximum facts, in the five schema-25 families.
    hit_points = Counter(
        type(f).FAMILY.value
        for c in inputs.oracle.representation.components
        for f in (*c.facts, *(f for o in c.options for f in o.facts))
        if type(f).FAMILY.value
        in {
            "hit_point_die",
            "class_hit_points",
            "level_hit_point_gain",
            "hit_point_maximum_increase",
            "multiclass_hit_points",
        }
    )
    assert hit_points == {
        "hit_point_die": 12,
        "class_hit_points": 24,
        "level_hit_point_gain": 1,
        "hit_point_maximum_increase": 5,
        "multiclass_hit_points": 1,
    }
    facts = [
        (c.record_key, f)
        for c in inputs.oracle.representation.components
        for f in (*c.facts, *(f for o in c.options for f in o.facts))
    ]
    # C12: the "while in sunlight" Disadvantage is typed on eight stat blocks,
    # C11's five and the Shadow, Vampire Spawn and Vampire.
    sunlit = {
        (k, f.entry): sorted(e.roll.context.value for e in f.effects)
        for k, f in facts
        if isinstance(f, CreatureRollModifierFact)
        and f.applies_when is not None
        and f.applies_when.stated is ContributorStated.SUBJECT_IN_SUNLIGHT
    }
    assert len(sunlit) == 8
    assert sunlit[("monsters.shadow.shadow", "Sunlight Weakness")] == ["d20_test"]
    for vampire in ("monsters.vampires.vampire_spawn", "monsters.vampires.vampire"):
        assert sunlit[(vampire, "Sunlight")] == ["ability_check", "attack_roll"]
    # One printed Initiative entry per creature profile, as printed; four
    # stat blocks print none.
    initiative = {k: f for k, f in facts if isinstance(f, CreatureInitiativeFact)}
    assert (
        len(initiative)
        == len([f for f in facts if isinstance(f[1], CreatureInitiativeFact)])
        == 336
    )
    assert initiative["monsters.mages.archmage"] == CreatureInitiativeFact(
        modifier=7, score=17
    )
    assert initiative["monsters.gray_ooze.gray_ooze"] == CreatureInitiativeFact(
        modifier=-2, score=13
    )
    assert initiative["spells.find_steed.otherworldly_steed"] == (
        CreatureInitiativeFact(modifier=None, score=None)
    )
    assert sum(f.modifier is None for f in initiative.values()) == 4
    # Nineteen created-creature turn placements, each on its creating effect.
    turns = {k: f for k, f in facts if isinstance(f, CreatedCreatureTurnFact)}
    assert len(turns) == 19
    assert Counter(f.turn for f in turns.values()) == {
        CreatedCreatureTurn.AFTER_CREATOR: 14,
        CreatedCreatureTurn.ON_CREATOR_TURN: 1,
        CreatedCreatureTurn.SHARES_CREATOR_COUNT: 1,
        CreatedCreatureTurn.INHERITS_CREATOR_COUNT: 2,
        CreatedCreatureTurn.OWN_ROLL: 1,
    }
    assert turns["spells.simulacrum"].turn is CreatedCreatureTurn.ON_CREATOR_TURN
    assert turns["spells.find_steed"] == CreatedCreatureTurnFact(
        turn=CreatedCreatureTurn.SHARES_CREATOR_COUNT,
        controlled_while_ridden=True,
        independent_after_incapacitated_creator=True,
    )
    for split in (
        "monsters.black_pudding.black_pudding",
        "monsters.ochre_jelly.ochre_jelly",
    ):
        assert turns[split].turn is CreatedCreatureTurn.INHERITS_CREATOR_COUNT
    # Each of the 336 creature profiles carries its printed Speeds: 606 in all.
    speeds = {
        (c.record_key, c.semantic_key): tuple(
            f for f in c.facts if isinstance(f, CreatureSpeedFact)
        )
        for c in inputs.oracle.representation.components
        if any(isinstance(f, CreatureSpeedFact) for f in c.facts)
    }
    assert len(speeds) == 336
    assert sum(map(len, speeds.values())) == 606
    assert speeds[("monsters.goblins.goblin_warrior", "goblin_warrior")] == (
        CreatureSpeedFact(MovementMode.WALK, 30),
    )
    # The accepted succubus reading: its Humanoid form walks 30 ft. and has no
    # Fly Speed; the Fly Speed belongs to its true form only.
    succubus = speeds[("monsters.succubus.succubus", "succubus")]
    assert sorted(succubus, key=lambda f: (f.form or "", f.mode.value)) == [
        CreatureSpeedFact(MovementMode.FLY, 60),
        CreatureSpeedFact(MovementMode.WALK, 30),
        CreatureSpeedFact(MovementMode.WALK, 30, form="humanoid"),
    ]
    # Each of the 336 creature profiles carries its printed Skills entry.
    skills = {
        (c.record_key, c.semantic_key): f
        for c in inputs.oracle.representation.components
        for f in c.facts
        if isinstance(f, CreatureSkillsFact)
    }
    assert len(skills) == 336
    assert skills[("monsters.goblins.goblin_warrior", "goblin_warrior")] == (
        CreatureSkillsFact(
            skills=(
                CreatureSkillBonus(
                    skill=Skill.STEALTH, ability=AbilityScore.DEXTERITY, bonus=6
                ),
            )
        )
    )
