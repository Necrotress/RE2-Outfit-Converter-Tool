"""Cloth cutouts stay in the red channel so a barefoot addon can hide the mesh."""

from __future__ import annotations

import struct
from pathlib import Path

from re2_outfit_converter.platform.cloth_cutout import (
    enable_cloth_cutouts,
    texture_key,
)
from re2_outfit_converter.platform.tex_convert import convert_tex_to_rt


def _u16(text: str) -> bytes:
    return text.encode("utf-16le") + b"\x00\x00"


def _bc1(color: int) -> bytes:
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


def _mdf(name: str, flags: int, rec_cloth: float, atos_path: str) -> bytes:
    name_b = _u16(name)
    prop_b = _u16("Rec_Cloth")
    type_b = _u16("AlphaTranslucentOcclusionSSSMap")
    path_b = _u16(atos_path)
    header, mat, tex, prop, value = 16, 80, 32, 24, 4
    base = header + mat + tex + prop + value
    name_at = base
    prop_at_name = name_at + len(name_b)
    type_at = prop_at_name + len(prop_b)
    path_at = type_at + len(type_b)
    blob = bytearray(path_at + len(path_b))
    struct.pack_into("<IHHQ", blob, 0, 4605005, 21, 1, 0)
    struct.pack_into("<Q", blob, 16, name_at)
    struct.pack_into("<i", blob, 16 + 12, value)
    struct.pack_into("<i", blob, 16 + 16, 1)
    struct.pack_into("<i", blob, 16 + 20, 1)
    struct.pack_into("<i", blob, 16 + 36, flags)
    tex_at = header + mat
    prop_at = tex_at + tex
    data_at = prop_at + prop
    struct.pack_into("<Q", blob, 16 + 40, prop_at)
    struct.pack_into("<Q", blob, 16 + 48, tex_at)
    struct.pack_into("<Q", blob, 16 + 64, data_at)
    struct.pack_into("<Q", blob, tex_at, type_at)
    struct.pack_into("<Q", blob, tex_at + 16, path_at)
    struct.pack_into("<Q", blob, prop_at, prop_at_name)
    struct.pack_into("<i", blob, prop_at + 16, 0)
    struct.pack_into("<H", blob, prop_at + 20, 1)
    struct.pack_into("<f", blob, data_at, rec_cloth)
    blob[name_at:name_at + len(name_b)] = name_b
    blob[prop_at_name:prop_at_name + len(prop_b)] = prop_b
    blob[type_at:type_at + len(type_b)] = type_b
    blob[path_at:path_at + len(path_b)] = path_b
    return bytes(blob)


def _place(root: Path, rel: str, data: bytes) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_texture_key_ignores_case_and_version():
    mdf = "SectionRoot/Character/Player/pl1000/pl1005/pl2900_dress3_atos.tex"
    file = (
        r"Barefoot\natives\stm\sectionroot\character\player"
        r"\pl1000\pl1005\pl2900_dress3_atos.tex.34"
    )
    assert texture_key(mdf) == texture_key(file)


def test_barefoot_cutout_returns_to_the_red_channel(tmp_path: Path):
    red_off = (63 << 5) | 31
    white = (31 << 11) | (63 << 5) | 31
    skirt = (
        "SectionRoot/Character/Player/pl1000/pl1005/pl2900_dress3_atos.tex"
    )
    body = (
        "SectionRoot/Character/Player/pl1000/pl1005/pl2900_body_atos.tex"
    )
    costume = (
        "natives/stm/sectionroot/character/player/pl1000/pl1005"
    )
    mdf = _place(
        tmp_path,
        f"Main/{costume}/pl1005.mdf2.21",
        _mdf("pl2020_Skirt_Mat", 0x8000099, 1.0, skirt),
    )
    dress = _place(
        tmp_path,
        f"Barefoot/{costume}/pl2900_dress3_atos.tex.34",
        convert_tex_to_rt(_bc1(red_off), name="pl2900_dress3_atos.tex.10"),
    )
    skin = _place(
        tmp_path,
        f"Main/{costume}/pl2900_body_atos.tex.34",
        convert_tex_to_rt(_bc1(red_off), name="pl2900_body_atos.tex.10"),
    )
    _place(
        tmp_path,
        f"Skin/{costume}/pl1005.mdf2.21",
        _mdf("pl1000_Body_Mat", 0x8000099, 0.0, body),
    )

    notes = enable_cloth_cutouts(tmp_path)

    assert struct.unpack_from("<i", mdf.read_bytes(), 16 + 36)[0] == 0x800009B
    assert struct.unpack_from("<I", dress.read_bytes(), 16)[0] == 71
    assert struct.unpack_from("<I", skin.read_bytes(), 16)[0] == 77
    assert notes == ["cloth cutout: pl2020_Skirt_Mat tests the red mask"]
    assert enable_cloth_cutouts(tmp_path) == []

    opaque = tmp_path / "Opaque"
    _place(
        opaque,
        f"{costume}/pl1005.mdf2.21",
        _mdf("pl2020_Skirt_Mat", 0x8000099, 1.0, skirt),
    )
    _place(
        opaque,
        f"{costume}/pl2900_dress3_atos.tex.34",
        convert_tex_to_rt(_bc1(white), name="pl2900_dress3_atos.tex.10"),
    )
    assert enable_cloth_cutouts(opaque) == []
    assert struct.unpack_from(
        "<i", (opaque / f"{costume}/pl1005.mdf2.21").read_bytes(), 16 + 36,
    )[0] == 0x8000099


def test_a_solid_bc1_is_not_alpha_tested(tmp_path: Path):
    white = (31 << 11) | (63 << 5) | 31
    body = (
        "SectionRoot/Character/Player/pl1000/pl1005/pl1005_body_atos.tex"
    )
    bottom = (
        "SectionRoot/Character/Player/pl1000/pl1005/pl1005_bottom_atos.tex"
    )
    costume = "natives/stm/sectionroot/character/player/pl1000/pl1005"
    glove = _place(
        tmp_path, f"{costume}/glove.mdf2.21",
        _mdf("pl1005_Glove_Mat", 0x800009A, 1.0, bottom),
    )
    arm = _place(
        tmp_path, f"{costume}/arm.mdf2.21",
        _mdf("pl1005_Arm_Mat", 0x800009A, 0.0, body),
    )
    _place(
        tmp_path, f"{costume}/pl1005_bottom_atos.tex.34",
        convert_tex_to_rt(_bc1(white), name="pl1005_bottom_atos.tex.10"),
    )
    _place(
        tmp_path, f"{costume}/pl1005_body_atos.tex.34",
        convert_tex_to_rt(_bc1(white), name="pl1005_body_atos.tex.10"),
    )

    notes = enable_cloth_cutouts(tmp_path)

    assert struct.unpack_from("<i", glove.read_bytes(), 16 + 36)[0] == 0x8000098
    assert struct.unpack_from("<i", arm.read_bytes(), 16 + 36)[0] == 0x8000098
    assert notes == [
        "solid mask: pl1005_Arm_Mat is not alpha tested",
        "solid mask: pl1005_Glove_Mat is not alpha tested",
    ]


def test_hair_keeps_the_albedo_cutout(tmp_path: Path):
    white = (31 << 11) | (63 << 5) | 31
    hair = (
        "SectionRoot/Character/Player/pl1000/pl1070/pl1070_hair_atos.tex"
    )
    costume = "natives/stm/sectionroot/character/player/pl1000/pl1070"
    mdf = _place(
        tmp_path, f"{costume}/pl1070.mdf2.21",
        _mdf("pl1070_Hair_Mat", 0x83, 0.0, hair),
    )
    _place(
        tmp_path, f"{costume}/pl1070_hair_atos.tex.34",
        convert_tex_to_rt(_bc1(white), name="pl1070_hair_atos.tex.10"),
    )

    assert enable_cloth_cutouts(tmp_path) == []
    assert struct.unpack_from("<i", mdf.read_bytes(), 16 + 36)[0] == 0x83


def test_a_skin_user_keeps_the_alpha_cutout(tmp_path: Path):
    red_off = (63 << 5) | 31
    shared = (
        "SectionRoot/Character/Player/pl1000/pl1005/pl2900_dress3_atos.tex"
    )
    costume = "natives/stm/sectionroot/character/player/pl1000/pl1005"
    _place(
        tmp_path, f"{costume}/cloth.mdf2.21",
        _mdf("pl2020_Skirt_Mat", 0x8000099, 1.0, shared),
    )
    _place(
        tmp_path, f"{costume}/skin.mdf2.21",
        _mdf("pl1000_Body_Mat", 0x8000099, 0.0, shared),
    )
    tex = _place(
        tmp_path, f"{costume}/pl2900_dress3_atos.tex.34",
        convert_tex_to_rt(_bc1(red_off), name="pl2900_dress3_atos.tex.10"),
    )
    assert enable_cloth_cutouts(tmp_path) == []
    assert struct.unpack_from("<I", tex.read_bytes(), 16)[0] == 77
    assert struct.unpack_from(
        "<i", (tmp_path / f"{costume}/cloth.mdf2.21").read_bytes(), 16 + 36,
    )[0] == 0x8000099
