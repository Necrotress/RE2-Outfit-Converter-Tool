"""A custom mesh root has to follow the file under sectionroot."""

from __future__ import annotations

from pathlib import Path

from re2_outfit_converter.platform.relocated_paths import rewrite_relocated_paths


def _utf16(text: str) -> bytes:
    return text.encode("utf-16le") + b"\x00\x00"


def test_custom_root_follows_the_mesh_under_sectionroot(tmp_path: Path):
    mesh = (
        "sectionroot/by_lemi21/lemi21/data00/lemi21/lemi21.mesh"
    )
    old = "ModByLemi21/by_Lemi21/Lemi21/data00/Lemi21/lemi21.mesh"
    shipped = tmp_path / "natives" / "stm" / Path(mesh + ".2109108288")
    shipped.parent.mkdir(parents=True)
    shipped.write_bytes(b"mesh")
    marker = _utf16("pl1000_Body_Mat")
    prefab = tmp_path / "natives" / "stm" / "objectroot" / "pl1000_body.pfb.17"
    prefab.parent.mkdir(parents=True)
    prefab.write_bytes(b"\x00\x00" + _utf16(old) + marker)

    notes = rewrite_relocated_paths(tmp_path)

    data = prefab.read_bytes()
    assert _utf16("sectionroot/by_lemi21/lemi21/data00/lemi21/lemi21.mesh") in data
    assert marker in data
    assert data.index(marker) == 2 + len(_utf16(old))
    assert notes == [
        "pl1000_body.pfb.17: ray tracing path now loads under sectionroot"
    ]
    assert rewrite_relocated_paths(tmp_path) == []


def test_a_path_that_would_grow_is_left_alone(tmp_path: Path):
    short = "ab/lemi21.mesh"
    shipped = tmp_path / "natives" / "stm" / "sectionroot" / "lemi21.mesh.2109108288"
    shipped.parent.mkdir(parents=True)
    shipped.write_bytes(b"mesh")
    prefab = tmp_path / "natives" / "stm" / "body.pfb.16"
    prefab.write_bytes(_utf16(short))
    assert rewrite_relocated_paths(tmp_path) == []
    assert prefab.read_bytes() == _utf16(short)
