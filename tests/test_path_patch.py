"""Unit tests for same-length binary path overlays."""

from pathlib import Path

from re2_outfit_converter.path_patch import (
    overlay,
    patch_ascii_ci,
    patch_binaries,
    patch_utf16_ci,
    utf16_ascii_lower,
)
from re2_outfit_converter.reports import ConversionReport


def test_overlay_preserves_case_of_unchanged_chars():
    # Unchanged letters keep matched casing; replacements use `new` as written.
    assert overlay(b"AbCd", "abcd", "abXd", 1) == b"AbXd"


def test_patch_ascii_ci():
    data = b"xxxSECTIONROOT/pl1070/pl1070.mdf2yyy"
    lower = data.lower()
    old = "sectionroot/pl1070/pl1070.mdf2"
    new = "sectionroot/pl1800/pl1800.mdf2"
    needle = old.lower().encode("ascii")
    out, n = patch_ascii_ci(data, lower, old, new, needle)
    assert n == 1
    assert b"pl1800" in out
    assert b"pl1070" not in out


def test_patch_utf16_ci():
    old = "pl1070"
    new = "pl1800"
    u16 = b"".join(bytes([ord(c), 0]) for c in old)
    data = b"xx" + u16 + b"yy"
    view = utf16_ascii_lower(data)
    needle = b"".join(bytes([ord(c), 0]) for c in old.lower())
    out, n = patch_utf16_ci(data, view, old, new, needle)
    assert n == 1
    assert b"p\x00l\x001\x008\x000\x000" in out


def test_a_utf16_string_after_an_odd_header_is_still_rewritten():
    old = "pl1070"
    new = "pl1800"
    u16 = b"".join(bytes([ord(c), 0]) for c in old)
    data = b"\x00" + u16
    view = utf16_ascii_lower(data)
    needle = b"".join(bytes([ord(c), 0]) for c in old.lower())
    out, n = patch_utf16_ci(data, view, old, new, needle)
    assert n == 1
    assert b"p\x00l\x001\x008\x000\x000" in out


def test_a_rename_does_not_feed_the_next_rename(tmp_path: Path):
    report = ConversionReport()
    target = tmp_path / "body.mdf2"
    target.write_bytes(b"pl1000 pl1001")
    patch_binaries(
        tmp_path, {"pl1000": "pl1001", "pl1001": "pl1003"}, report,
    )
    assert target.read_bytes() == b"pl1001 pl1003"


def test_patch_binaries_warns_on_length_mismatch(tmp_path: Path):
    report = ConversionReport()
    f = tmp_path / "x.mdf2"
    f.write_bytes(b"sectionroot/pl1070/pl1070.mdf2")
    patch_binaries(tmp_path, {"short": "toolong"}, report)
    assert any("length mismatch" in w for w in report.warnings)
    assert any("Binary path patch:" in w for w in report.warnings)


def test_patchable_allowlist():
    from re2_outfit_converter.outfits import patchable

    assert patchable("pl1000.mdf2.10")
    assert patchable("thing.pfb.16")
    assert patchable("holder.scn.19")
    assert not patchable("skin.tex.10")
    assert not patchable("modinfo.ini")
    assert not patchable("readme.txt")


def test_body_rename_updates_the_texture_filename_for_every_slot(tmp_path: Path):
    from re2_outfit_converter.isolation import _retarget_unshipped_folder_paths

    # Every convertible Claire and Leon body id, each aimed at another slot.
    pairs = (
        ("pl1000", "pl1001"),
        ("pl1001", "pl1006"),
        ("pl1002", "pl1004"),
        ("pl1003", "pl1005"),
        ("pl1005", "pl1000"),
        ("pl1006", "pl1002"),
        ("pl1004", "pl1003"),
        ("pl0002", "pl0004"),
        ("pl0000", "pl0005"),
        ("pl0001", "pl0003"),
        ("pl0003", "pl0006"),
        ("pl0006", "pl0002"),
        ("pl0004", "pl0001"),
        ("pl0005", "pl0000"),
    )
    for old, new in pairs:
        staging = tmp_path / old
        mdf = staging / "body.mdf2.21"
        mdf.parent.mkdir()
        top = f"SectionRoot/Character/Player/pl1000/{old}/{old}_Top_ALBM.tex"
        nested = (
            f"SectionRoot/Character/Player/pl1000/{old}/{old}_01/{old}_01.mdf2"
        )
        chain = (
            f"SectionRoot/Character/Player/pl1000/{old}/{old}_chain_albm.tex"
        )
        mdf.write_bytes(
            top.encode("utf-16le") + b"\x00\x00"
            + nested.encode("utf-16le") + b"\x00\x00"
            + chain.encode("utf-16le")
        )
        rename_map: dict[str, str] = {}
        old_dir = f"SectionRoot/Character/Player/pl1000/{old}"
        new_dir = f"SectionRoot/Character/Player/pl1000/{new}"
        _retarget_unshipped_folder_paths(
            staging, old_dir, new_dir, old, rename_map,
        )
        assert rename_map[top] == (
            f"SectionRoot/Character/Player/pl1000/{new}/{new}_Top_ALBM.tex"
        )
        assert rename_map[nested] == (
            f"SectionRoot/Character/Player/pl1000/{new}/{old}_01/{new}_01.mdf2"
        )
        assert chain not in rename_map


def test_shorter_rename_does_not_overwrite_a_longer_path(tmp_path: Path):
    report = ConversionReport()
    body = tmp_path / "body.mdf2"
    body.write_bytes(b"pl1000/pl1006")
    patch_binaries(
        tmp_path,
        {
            "pl1000/pl1006": "pl1002/pl1002",
            "pl1006": "pl1004",
        },
        report,
    )
    assert body.read_bytes() == b"pl1002/pl1002"


def test_patch_binaries_skips_oversized(tmp_path: Path, monkeypatch):
    import re2_outfit_converter.path_patch as pp

    monkeypatch.setattr(pp, "MAX_PATCH_FILE_BYTES", 8)
    report = ConversionReport()
    f = tmp_path / "big.mdf2"
    f.write_bytes(b"sectionroot/pl1070/pl1070.mdf2")
    patch_binaries(
        tmp_path,
        {"sectionroot/pl1070/pl1070.mdf2": "sectionroot/pl1800/pl1800.mdf2"},
        report,
    )
    assert any("too large" in w for w in report.warnings)
    assert b"pl1070" in f.read_bytes()


def test_face_addon_keeps_vanilla_maps_and_follows_the_custom_face(tmp_path: Path):
    """pl1060_Face moves with the private face. pl1050_RTT stays on the pak."""
    from re2_outfit_converter.isolation import rename_entries

    root = (
        tmp_path / "natives" / "x64" / "sectionroot" / "character"
        / "player" / "pl1000"
    )
    face = root / "pl1050"
    face.mkdir(parents=True)
    albedo = (
        "SectionRoot/Character/Player/pl1000/pl1050/pl1060_Face_ALBM.tex"
    )
    rtt = "SectionRoot/Character/Player/pl1000/pl1050/pl1050_RTT.rtex"
    (face / "pl1060.mdf2.10").write_bytes(
        albedo.encode("utf-16le") + b"\x00\x00" + rtt.encode("utf-16le") + b"\x00\x00"
    )
    rename_map: dict[str, str] = {}
    rename_entries(
        root, tmp_path, "pl1050", "pl1811", rename_map, ConversionReport(),
        register_dir_prefix=True,
        keep_unshipped_same_id=True,
    )
    moved = rename_map[albedo]
    assert moved.lower().endswith("/pl1811/pl1060_face_albm.tex")
    assert "/pl1050/" not in moved.lower()
    assert rtt not in rename_map
