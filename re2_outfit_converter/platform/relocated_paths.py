"""Point prefabs at a mesh after it moves under sectionroot.

Classic loads a custom root such as ``ModByLemi21/...`` from anywhere
under natives. Ray tracing only resolves ``sectionroot``, so the convert
moves the mesh there. The prefab string is a different length, so the
same-length path patch leaves it behind. The game then asks for a mesh
that is not in the mod: the body draws nothing, and switching the outfit
off and back freezes. Hair and face addons miss for the same reason.
"""

from __future__ import annotations

from pathlib import Path

_VERSIONED = (".pfb.", ".mdf2.", ".chain.")


def rewrite_relocated_paths(staging: Path) -> list[str]:
    """Retarget path strings at the sectionroot file the convert wrote."""
    root = Path(staging)
    stm = root / "natives" / "stm"
    if not stm.is_dir():
        return []
    shipped = _shipped_keys(stm)
    notes: list[str] = []
    for path in sorted(stm.rglob("*")):
        if not path.is_file() or not _carries_paths(path.name):
            continue
        try:
            data = bytearray(path.read_bytes())
        except OSError:
            continue
        changed = _rewrite_buffer(data, shipped)
        if not changed:
            continue
        path.write_bytes(data)
        notes.append(
            f"{path.name}: ray tracing path now loads under sectionroot"
        )
    return notes


def _carries_paths(name: str) -> bool:
    low = name.lower()
    return any(token in low for token in _VERSIONED)


def _shipped_keys(stm: Path) -> set[str]:
    keys: set[str] = set()
    for path in stm.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(stm).as_posix().lower()
        stem, _, suffix = rel.rpartition(".")
        if stem and suffix.isdigit():
            rel = stem
        keys.add(rel)
    return keys


def _rewrite_buffer(data: bytearray, shipped: set[str]) -> int:
    changed = 0
    index = 0
    while index + 1 < len(data):
        found = _wstring_at(data, index)
        if found is None:
            index += 2
            continue
        text, end = found
        new = _relocated(text, shipped)
        if new is None:
            index = end if end % 2 == 0 else end + 1
            continue
        old_b = text.encode("utf-16le") + b"\x00\x00"
        new_b = (new.encode("utf-16le") + b"\x00\x00").ljust(len(old_b), b"\x00")
        if len(new_b) != len(old_b) or data[index:index + len(old_b)] != old_b:
            index = end if end % 2 == 0 else end + 1
            continue
        data[index:index + len(old_b)] = new_b
        changed += 1
        index = end if end % 2 == 0 else end + 1
    return changed


def _relocated(text: str, shipped: set[str]) -> str | None:
    if "/" not in text and "\\" not in text:
        return None
    low = text.replace("\\", "/").lower()
    if low in shipped or low.startswith("sectionroot/"):
        return None
    parts = low.split("/")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return None
    candidate = "sectionroot/" + "/".join(parts[1:])
    if candidate not in shipped or len(candidate) > len(text):
        return None
    return candidate


def _wstring_at(data: bytes | bytearray, pos: int) -> tuple[str, int] | None:
    if pos % 2 or pos + 5 >= len(data):
        return None
    if data[pos + 1] != 0 or not (32 <= data[pos] < 127):
        return None
    chars: list[str] = []
    index = pos
    while index + 1 < len(data) and data[index + 1] == 0 and 32 <= data[index] < 127:
        chars.append(chr(data[index]))
        index += 2
    if len(chars) < 2 or index + 1 >= len(data) or data[index] != 0 or data[index + 1] != 0:
        return None
    return "".join(chars), index + 2
