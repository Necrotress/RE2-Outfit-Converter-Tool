"""Texture layout rules, built from a tiny header instead of a game dump."""

from __future__ import annotations

import struct

from re2_outfit_converter.platform.tex_convert import (
    RE3_TEX_VERSION,
    convert_tex_file,
    convert_tex_to_rt,
    demote_promoted_bc3_atos,
    is_rt_tex,
    tex_layout,
)


def _classic_tex(*, version: int = 10, unk04: int = 0, payload: bytes = b"PX") -> bytes:
    mip_count, num_images = 1, 1
    header = 32 + num_images * mip_count * 16
    buf = bytearray(header + len(payload))
    buf[0:4] = b"TEX\x00"
    struct.pack_into("<I", buf, 4, version)
    struct.pack_into("<HHH", buf, 8, 4, 4, 0)
    buf[14] = mip_count
    buf[15] = num_images
    struct.pack_into("<IIII", buf, 16, 98, 0, 0, unk04)
    struct.pack_into("<QII", buf, 32, header, 16, len(payload))
    buf[header:] = payload
    return bytes(buf)


def test_classic_round_trip_keeps_the_layout():
    classic = _classic_tex()
    assert tex_layout(classic) == "classic"
    assert not is_rt_tex(classic)
    upgraded = convert_tex_to_rt(classic)
    assert tex_layout(upgraded) == "rt"
    assert struct.unpack_from("<I", upgraded, 4)[0] == 34
    assert convert_tex_file(upgraded) == classic


def test_date_style_version_is_classic_not_rt():
    re3 = _classic_tex(version=RE3_TEX_VERSION)
    assert not is_rt_tex(re3)
    assert tex_layout(re3) == "classic"
    upgraded = convert_tex_to_rt(re3)
    assert struct.unpack_from("<I", upgraded, 4)[0] == 34
    assert tex_layout(upgraded) == "rt"


def test_rt_layout_detected_regardless_of_version():
    rt = convert_tex_to_rt(_classic_tex())
    stamped = rt[:4] + struct.pack("<I", RE3_TEX_VERSION) + rt[8:]
    assert tex_layout(stamped) == "rt"


def test_a_detail_map_with_a_gap_before_the_pixels_still_upgrades():
    """cloth_NRM leaves 16 bytes between the mip table and the pixels.

    The offsets point past that gap. Treating the table as unknown deleted
    the texture, and the body material file still named it.
    """
    classic = bytearray(_classic_tex(version=RE3_TEX_VERSION, unk04=1280))
    header = 32 + 16
    padded = bytearray(classic[:header] + b"\x00" * 16 + classic[header:])
    struct.pack_into("<Q", padded, 32, header + 16)
    assert tex_layout(bytes(padded)) == "classic"
    upgraded = convert_tex_to_rt(bytes(padded), name="cloth_nrm.tex.10")
    assert tex_layout(upgraded) == "rt"
    assert struct.unpack_from("<I", upgraded, 28)[0] == 1280
    mip_off = struct.unpack_from("<Q", upgraded, 40)[0]
    assert mip_off == 40 + 16
    assert upgraded[mip_off:mip_off + 2] == b"PX"


def test_re3_authored_unk04_is_kept_on_the_way_to_rt():
    classic = _classic_tex(version=RE3_TEX_VERSION, unk04=1280)
    upgraded = convert_tex_to_rt(classic, name="pl2900_dress_albm.tex.10")
    assert struct.unpack_from("<I", upgraded, 4)[0] == 34
    assert struct.unpack_from("<I", upgraded, 28)[0] == 1280


def _bc1_atos(color: int) -> bytes:
    """One 4x4 BC1 block in a classic TEX."""
    block = struct.pack("<HHI", color, color, 0)
    header = 32 + 16
    buf = bytearray(header + len(block))
    buf[0:4] = b"TEX\x00"
    struct.pack_into("<I", buf, 4, 10)
    struct.pack_into("<HHH", buf, 8, 4, 4, 0)
    buf[14] = 1
    buf[15] = 1
    struct.pack_into("<IIII", buf, 16, 71, 0, 0, 0)
    struct.pack_into("<QII", buf, 32, header, 8, len(block))
    buf[header:] = block
    return bytes(buf)


def test_bc1_atos_cutout_moves_into_alpha():
    """Red-only BC1 is the cloth mask. RT alpha-tests alpha, so red moves there."""
    red_off = (63 << 5) | 31
    upgraded = convert_tex_to_rt(
        _bc1_atos(red_off), name="pl2900_dress3_atos.tex.10",
    )
    assert struct.unpack_from("<I", upgraded, 16)[0] == 77
    assert upgraded[40 + 16] == 0
    assert upgraded[40 + 17] == 0


def test_colored_bc1_atos_stays_bc1():
    colored = (31 << 11) | (20 << 5) | 10
    upgraded = convert_tex_to_rt(
        _bc1_atos(colored), name="pl2900_dress3_atos.tex.10",
    )
    assert struct.unpack_from("<I", upgraded, 16)[0] == 71


def test_opaque_bc1_atos_is_left_alone():
    white = (31 << 11) | (63 << 5) | 31
    upgraded = convert_tex_to_rt(
        _bc1_atos(white), name="pl2900_dress3_atos.tex.10",
    )
    assert struct.unpack_from("<I", upgraded, 16)[0] == 71


def test_rt_unk04_follows_texture_kind():
    classic = _classic_tex()

    def unk04(name: str) -> int:
        return struct.unpack_from(
            "<I", convert_tex_to_rt(classic, name=name), 28
        )[0]

    assert unk04("torso_albm.tex.10") == 1408
    assert unk04("torso_nrmr.tex.10") == 1536
    assert unk04("torso_atos.tex.10") == 1152
    assert unk04("torso_alba.tex.10") == 256
    assert unk04("suit_detail.tex.10") == 384


def test_promoted_cloth_cutout_demotes_back_to_bc1():
    """Cloth reads the red channel. The BC3 copy has to shrink back."""
    red_off = (63 << 5) | 31
    source = _bc1_atos(red_off)
    upgraded = convert_tex_to_rt(source, name="pl2900_dress3_atos.tex.10")
    demoted = demote_promoted_bc3_atos(upgraded)
    assert demoted is not None
    assert struct.unpack_from("<I", demoted, 16)[0] == 71
    header = 40 + 16
    assert demoted[header:header + 8] == source[32 + 16:32 + 16 + 8]
    assert demote_promoted_bc3_atos(demoted) is None
