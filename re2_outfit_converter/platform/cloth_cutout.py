"""Make a cloth cutout test the red channel, the way the open zipper does.

Record_Player with Rec_Cloth on discards texels from the red channel of a
BC1 ATOS, and only when BaseAlphaTestEnable is set. Leon's open-zip jacket
is that pair: format 71, about half the reds below the test, flags
0x800009b. Skin (Rec_Cloth off) tests alpha instead, so a body cutout stays
BC3. A barefoot addon is a second copy of the cloth ATOS. Promoting it to
BC3 puts the hole in a channel the skirt never reads, and the shoes stay.

A solid BC1 has no holes. Leaving the test on discards every texel, and
the body mesh draws nothing. That bit comes off when the ATOS is BC1 and
not a red mask. A real mask keeps it.

Hair and eyelashes cut the card out of the albedo. Their ATOS is a solid
color, and clearing the test draws the black border of every card.
"""

from __future__ import annotations

import struct
from pathlib import Path

from .tex_convert import (
    atos_red_cutout,
    bc1_without_cutout,
    demote_promoted_bc3_atos,
)

_MDF_MAGIC = 4605005
_BASE_ALPHA_TEST = 0x2
_CLOTH_ON = 0.5


def texture_key(path: str) -> str:
    """Section-root path of a texture, without the version suffix."""
    text = path.replace("\\", "/").lower()
    for suffix in (".34", ".10"):
        if text.endswith(suffix):
            text = text[: -len(suffix)]
            break
    marker = "sectionroot/"
    at = text.rfind(marker)
    if at >= 0:
        text = text[at + len(marker):]
    return text


def enable_cloth_cutouts(staging_root: Path) -> list[str]:
    """Turn cloth cutouts back into the red-channel mask the shader reads."""
    root = Path(staging_root)
    if not root.is_dir():
        return []
    files = _atos_files(root)
    parsed: list[tuple[Path, bytearray, list[_Material]]] = []
    skin_keys: set[str] = set()
    for mdf_path in sorted(root.rglob("*.mdf2.21")):
        data = bytearray(mdf_path.read_bytes())
        materials = _cloth_materials(data, _mdf_version(mdf_path))
        parsed.append((mdf_path, data, materials))
        for mat in materials:
            if mat.rec_cloth < _CLOTH_ON:
                skin_keys.update(mat.atos_keys)
    notes: list[str] = []
    seen: set[str] = set()
    for mdf_path, data, materials in parsed:
        changed = False
        for mat in materials:
            if mat.rec_cloth < _CLOTH_ON:
                continue
            cut_keys = [
                key for key in mat.atos_keys
                if key not in skin_keys
                and _key_is_red_cutout(files.get(key, ()))
            ]
            if not cut_keys:
                continue
            acted = (mat.flags & _BASE_ALPHA_TEST) == 0
            if acted:
                struct.pack_into(
                    "<i", data, mat.flags_at, mat.flags | _BASE_ALPHA_TEST,
                )
                mat.flags |= _BASE_ALPHA_TEST
                changed = True
            for key in cut_keys:
                if _demote_key(files[key]):
                    acted = True
            if acted and mat.name not in seen:
                seen.add(mat.name)
                notes.append(
                    f"cloth cutout: {mat.name} tests the red mask"
                )
        for mat in materials:
            if (mat.flags & _BASE_ALPHA_TEST) == 0 or not mat.atos_keys:
                continue
            if _cuts_out_the_albedo(mat.name):
                continue
            if not _solid_bc1_mask(files, mat.atos_keys):
                continue
            struct.pack_into(
                "<i", data, mat.flags_at, mat.flags & ~_BASE_ALPHA_TEST,
            )
            mat.flags &= ~_BASE_ALPHA_TEST
            changed = True
            if mat.name not in seen:
                seen.add(mat.name)
                notes.append(
                    f"solid mask: {mat.name} is not alpha tested"
                )
        if changed:
            mdf_path.write_bytes(data)
    return notes


class _Material:
    def __init__(self) -> None:
        self.name = ""
        self.flags = 0
        self.flags_at = 0
        self.rec_cloth = 0.0
        self.atos_keys: list[str] = []


def _mdf_version(path: Path) -> int:
    """Layout version. RE Engine stores it in the extension, not the header."""
    try:
        return int(path.suffix.lstrip("."))
    except ValueError:
        return 0


def _cloth_materials(data: bytes, version: int) -> list[_Material]:
    """Cloth materials in one RT mdf, with the file offset of their flags."""
    if (
        version < 19
        or version >= 31
        or len(data) < 16
        or struct.unpack_from("<I", data, 0)[0] != _MDF_MAGIC
    ):
        return []
    count = struct.unpack_from("<H", data, 6)[0]
    entry = 80
    found: list[_Material] = []
    for index in range(count):
        base = 16 + index * entry
        if base + entry > len(data):
            return found
        mat = _Material()
        mat.flags_at = base + 36
        mat.flags = struct.unpack_from("<i", data, mat.flags_at)[0]
        prop_count = struct.unpack_from("<i", data, base + 16)[0]
        tex_count = struct.unpack_from("<i", data, base + 20)[0]
        prop_at = struct.unpack_from("<Q", data, base + 40)[0]
        tex_at = struct.unpack_from("<Q", data, base + 48)[0]
        prop_data = struct.unpack_from("<Q", data, base + 64)[0]
        name_at = struct.unpack_from("<Q", data, base)[0]
        mat.name = _utf16(data, name_at) or f"material {index}"
        mat.rec_cloth = _rec_cloth(data, prop_at, prop_count, prop_data)
        mat.atos_keys = _atos_keys(data, tex_at, tex_count)
        if mat.atos_keys:
            found.append(mat)
    return found


def _rec_cloth(data: bytes, prop_at: int, count: int, prop_data: int) -> float:
    for index in range(max(0, count)):
        entry = prop_at + index * 24
        if entry + 24 > len(data):
            return 0.0
        name_at = struct.unpack_from("<Q", data, entry)[0]
        data_at = struct.unpack_from("<i", data, entry + 16)[0]
        params = struct.unpack_from("<H", data, entry + 20)[0]
        if _utf16(data, name_at) != "Rec_Cloth" or params < 1:
            continue
        value_at = prop_data + data_at
        if value_at + 4 > len(data):
            return 0.0
        return struct.unpack_from("<f", data, value_at)[0]
    return 0.0


def _atos_keys(data: bytes, tex_at: int, count: int) -> list[str]:
    keys: list[str] = []
    for index in range(max(0, count)):
        entry = tex_at + index * 32
        if entry + 24 > len(data):
            break
        type_at = struct.unpack_from("<Q", data, entry)[0]
        path_at = struct.unpack_from("<Q", data, entry + 16)[0]
        kind = _utf16(data, type_at).lower()
        path = _utf16(data, path_at)
        if "atos" in kind or "atos" in path.lower():
            keys.append(texture_key(path))
    return keys


def _utf16(data: bytes, offset: int) -> str:
    if offset <= 0 or offset + 2 > len(data):
        return ""
    end = offset
    while end + 1 < len(data) and data[end:end + 2] != b"\x00\x00":
        end += 2
        if end - offset > 1024:
            return ""
    return data[offset:end].decode("utf-16le", errors="ignore")


def _atos_files(root: Path) -> dict[str, list[Path]]:
    found: dict[str, list[Path]] = {}
    for path in root.rglob("*"):
        if not path.is_file() or ".tex." not in path.name.lower():
            continue
        key = texture_key(str(path))
        if "atos" not in key:
            continue
        found.setdefault(key, []).append(path)
    return found


def _cuts_out_the_albedo(name: str) -> bool:
    """Hair cards and lashes discard from the color map, not the ATOS red."""
    low = name.lower()
    return (
        "hair" in low
        or "eyelash" in low
        or low.endswith("lash")
        or "_lash" in low
        or "lash_" in low
    )


def _solid_bc1_mask(files: dict[str, list[Path]], keys: list[str]) -> bool:
    """True when every ATOS is present and none of them is a red hole mask."""
    paths: list[Path] = []
    for key in keys:
        found = files.get(key)
        if not found:
            return False
        paths.extend(found)
    if not paths:
        return False
    for path in paths:
        try:
            data = path.read_bytes()
        except OSError:
            return False
        if not bc1_without_cutout(data):
            return False
    return True


def _key_is_red_cutout(paths: tuple[Path, ...] | list[Path]) -> bool:
    for path in paths:
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if atos_red_cutout(data):
            return True
    return False


def _demote_key(paths: list[Path]) -> bool:
    demoted = False
    for path in paths:
        try:
            data = path.read_bytes()
        except OSError:
            continue
        shrunk = demote_promoted_bc3_atos(data)
        if shrunk is None:
            continue
        path.write_bytes(shrunk)
        demoted = True
    return demoted
