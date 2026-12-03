"""Bone links the mesh editor can import.

RE Mesh Editor looks a parent index up in the bone list and aborts when that
index is not a bone. A classic file can store that as a large integer on a
root bone. Clearing it to "no parent" lets the import finish.

Rewriting bone order or cull boxes after export was tried against an
invisible body and did not change what the game drew. Bone order stays as
the exporter wrote it, because the vertex weights index that order.

The exporter can still mis-pack the bind, so the body leaves the head.
The local matrix, world matrix, inverse bind, and parent links are copied
back together onto the bone of the same name. They have to stay a pair.
Copying only the inverse bind tears the body apart.

The editor does not seek to the skeleton's stored offsets. It pads forward
from the remap list, and a list that ends two bytes into the first bone
makes that pad land inside the root local matrix. The 1.0 there is then a
parent index. Clearing it writes "no parent" over the float. The level
skins from the world matrix and the inverse bind, so it stays attached.
The costume screen builds the pose from the local matrices and smears.
"""

from __future__ import annotations

import os
import struct


def _in_range(value: int, count: int) -> bool:
    return value == -1 or 0 <= value < count


# Header versions whose name table sits at the RE2 offsets. The field is
# the internal version (386270720 on a classic RE2 mesh). The file-version
# numbers are accepted too. SF6 and later store that table somewhere else.
_PRE_SF6_FILE_VERSIONS = frozenset({
    386270720,
    21011200,
    2020091500,
    21041600,
    21091000,
    1808282334,
    1808312334,
    1902042334,
    2101050001,
    2102020001,
    2109108288,
    220128762,
    2109148288,
})


def sanitize_mesh_name_bytes(path: str) -> int:
    """Replace name bytes the mesh editor cannot read as UTF-8.

    A name can store one Latin-1 byte. The editor reads a byte at a time as
    UTF-8 and aborts the whole file, so the mesh and its material are
    deleted and the part never converts. The byte becomes '?' in place.
    The name stays the same length and the offsets stay put.
    """
    with open(path, "rb") as handle:
        data = bytearray(handle.read())
    if len(data) < 128 or data[:4] != b"MESH":
        return 0
    file_version = struct.unpack_from("<I", data, 4)[0]
    if file_version not in _PRE_SF6_FILE_VERSIONS:
        return 0
    name_count = struct.unpack_from("<H", data, 18)[0]
    name_off = struct.unpack_from("<Q", data, 120)[0]
    if not 0 < name_count <= 4096:
        return 0
    if name_off <= 0 or name_off + name_count * 8 > len(data):
        return 0
    changed = 0
    renamed: list[tuple[bytes, bytes]] = []
    for index in range(name_count):
        at = struct.unpack_from("<Q", data, name_off + index * 8)[0]
        if at <= 0 or at >= len(data):
            continue
        end = data.find(b"\x00", at)
        if end < 0 or end - at > 256:
            continue
        raw = bytes(data[at:end])
        try:
            raw.decode("utf-8")
        except UnicodeDecodeError:
            pass
        else:
            continue
        fixed = bytearray(raw)
        for offset, byte in enumerate(raw):
            if byte >= 0x80:
                fixed[offset] = 0x3F
                data[at + offset] = 0x3F
                changed += 1
        if bytes(fixed) != raw:
            renamed.append((raw, bytes(fixed)))
    if not changed:
        return 0
    with open(path, "wb") as handle:
        handle.write(data)
    _match_mdf_names(path, renamed)
    return changed


def _match_mdf_names(mesh_path: str, renamed: list[tuple[bytes, bytes]]) -> None:
    """Put the same '?' into the material file the mesh name was paired with.

    The mesh stores the character as one byte. The material file stores it
    as UTF-16. Leaving the original character there means the game never
    binds that material.
    """
    folder = os.path.dirname(mesh_path)
    stem = os.path.basename(mesh_path).split(".mesh", 1)[0].lower()
    if not folder or not stem or not renamed:
        return
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        low = name.lower()
        if not low.startswith(stem + ".mdf2."):
            continue
        mdf_path = os.path.join(folder, name)
        try:
            data = bytearray(open(mdf_path, "rb").read())
        except OSError:
            continue
        touched = False
        for old, new in renamed:
            old_u = old.decode("latin-1").encode("utf-16le")
            new_u = new.decode("latin-1").encode("utf-16le")
            if old_u not in data:
                continue
            data = bytearray(bytes(data).replace(old_u, new_u))
            touched = True
        if touched:
            with open(mdf_path, "wb") as handle:
                handle.write(data)


def relax_orphan_bone_links(path: str, file_re_mesh) -> int:
    """Rewrite bone links that name no bone so they mean no link.

    Returns how many fields changed. Links are edited at the file's own
    bone-info offset. A search for the editor's padded bone block matches
    the root local matrix and would write "no parent" over its 1.0.
    """
    del file_re_mesh
    sanitized = sanitize_mesh_name_bytes(path)
    if sanitized:
        print(
            f"RE2RTX_MESH: replaced {sanitized} name byte(s) the mesh "
            "editor cannot read"
        )
    with open(path, "rb") as handle:
        data = bytearray(handle.read())
    table = _bone_table(data)
    if table is None:
        return 0
    count = len(table["bones"])
    changed = 0
    for index in range(count):
        info = table["header"] + index * 16
        for slot in range(4):
            at = info + 2 + slot * 2
            value = struct.unpack_from("<h", data, at)[0]
            if _in_range(value, count):
                continue
            struct.pack_into("<h", data, at, -1)
            changed += 1
    if not changed:
        return 0
    with open(path, "wb") as handle:
        handle.write(data)
    return changed


def install_skeleton_offset_read(file_re_mesh) -> None:
    """Read each skeleton block from the offset the file stored.

    The stock reader pads forward from the remap list and never seeks.
    A remap list that ends on the first bone's index makes that pad skip
    one bone and treat the root local matrix as a parent. Import then
    aborts, and clearing the fake parent destroys the float the costume
    screen multiplies through.
    """
    read_uint = file_re_mesh.read_uint
    read_uint64 = file_re_mesh.read_uint64
    read_ushort = file_re_mesh.read_ushort
    get_padded = file_re_mesh.getPaddedPos
    bone_cls = file_re_mesh.Bone
    matrix_cls = file_re_mesh.Matrix4x4

    def _at(file, offset: int) -> None:
        if offset:
            file.seek(offset)
        else:
            file.seek(get_padded(file.tell(), 16))

    def read(self, file):
        self.boneCount = read_uint(file)
        self.remapCount = read_uint(file)
        self.NULL = read_uint64(file)
        self.boneHeaderOffset = read_uint64(file)
        self.boneLocalMatrixOffset = read_uint64(file)
        self.boneWorldMatrixOffset = read_uint64(file)
        self.boneInverseMatrixOffset = read_uint64(file)
        self.boneRemapList = [
            read_ushort(file) for _ in range(self.remapCount)
        ]
        _at(file, self.boneHeaderOffset)
        self.boneInfoList = []
        for _ in range(self.boneCount):
            entry = bone_cls()
            entry.read(file)
            self.boneInfoList.append(entry)
        _at(file, self.boneLocalMatrixOffset)
        self.localMatList = []
        for _ in range(self.boneCount):
            entry = matrix_cls()
            entry.read(file)
            self.localMatList.append(entry)
        _at(file, self.boneWorldMatrixOffset)
        self.worldMatList = []
        for _ in range(self.boneCount):
            entry = matrix_cls()
            entry.read(file)
            self.worldMatList.append(entry)
        _at(file, self.boneInverseMatrixOffset)
        self.inverseMatList = []
        for _ in range(self.boneCount):
            entry = matrix_cls()
            entry.read(file)
            self.inverseMatList.append(entry)

    file_re_mesh.Skeleton.read = read


def _mesh_names(data: bytes, name_off: int, name_count: int) -> list[str]:
    names = []
    for index in range(name_count):
        at = struct.unpack_from("<Q", data, name_off + index * 8)[0]
        if at <= 0 or at >= len(data):
            names.append("")
            continue
        end = data.find(b"\x00", at)
        if end < 0 or end - at > 256:
            names.append("")
            continue
        names.append(data[at:end].decode("utf-8", errors="replace"))
    return names


def _bone_table(data: bytes) -> dict | None:
    """Bone names, bind matrices, and link table for a pre-SF6 mesh."""
    if len(data) < 128 or data[:4] != b"MESH":
        return None
    version = struct.unpack_from("<I", data, 4)[0]
    if version not in _PRE_SF6_FILE_VERSIONS:
        return None
    name_count = struct.unpack_from("<H", data, 18)[0]
    skel = struct.unpack_from("<Q", data, 48)[0]
    bone_names_at = struct.unpack_from("<Q", data, 104)[0]
    name_off = struct.unpack_from("<Q", data, 120)[0]
    if not (0 < name_count <= 4096 and skel and bone_names_at and name_off):
        return None
    if skel + 48 > len(data) or name_off + name_count * 8 > len(data):
        return None
    bone_count = struct.unpack_from("<I", data, skel)[0]
    if not 0 < bone_count <= 4096:
        return None
    header = struct.unpack_from("<Q", data, skel + 16)[0]
    local = struct.unpack_from("<Q", data, skel + 24)[0]
    world = struct.unpack_from("<Q", data, skel + 32)[0]
    inverse = struct.unpack_from("<Q", data, skel + 40)[0]
    span = bone_count * 64
    info = bone_count * 16
    for start, size in (
        (header, info), (local, span), (world, span), (inverse, span),
        (bone_names_at, bone_count * 2),
    ):
        if start <= 0 or start + size > len(data):
            return None
    names = _mesh_names(data, name_off, name_count)
    bones = []
    for index in range(bone_count):
        name_index = struct.unpack_from("<H", data, bone_names_at + index * 2)[0]
        bones.append(names[name_index] if name_index < len(names) else "")
    return {
        "bones": bones,
        "header": header,
        "local": local,
        "world": world,
        "inverse": inverse,
    }


def restore_authored_bone_bind(src: str, dst: str) -> int:
    """Put each exported bone's bind back on the source bone of that name.

    Vertex weights already name the exported bone order, so the bone list
    stays put. The local matrix, world matrix, inverse bind, and parent
    links move together. Copying only the inverse bind tears the body apart.
    Returns how many bones were written.
    """
    with open(src, "rb") as handle:
        source = handle.read()
    with open(dst, "rb") as handle:
        data = bytearray(handle.read())
    src_table = _bone_table(source)
    dst_table = _bone_table(data)
    if src_table is None or dst_table is None:
        return 0
    src_at = {}
    for index, name in enumerate(src_table["bones"]):
        if name and name not in src_at:
            src_at[name] = index
    dst_at = {}
    for index, name in enumerate(dst_table["bones"]):
        if name and name not in dst_at:
            dst_at[name] = index

    def link(value: int) -> int:
        if value < 0 or value >= len(src_table["bones"]):
            return -1
        return dst_at.get(src_table["bones"][value], -1)

    written = 0
    for index, name in enumerate(dst_table["bones"]):
        src_index = src_at.get(name)
        if src_index is None:
            continue
        for key in ("local", "world", "inverse"):
            src_off = src_table[key] + src_index * 64
            dst_off = dst_table[key] + index * 64
            data[dst_off:dst_off + 64] = source[src_off:src_off + 64]
        src_info = src_table["header"] + src_index * 16
        dst_info = dst_table["header"] + index * 16
        for slot in range(4):
            value = struct.unpack_from("<h", source, src_info + 2 + slot * 2)[0]
            struct.pack_into("<h", data, dst_info + 2 + slot * 2, link(value))
        written += 1
    if not written:
        return 0
    with open(dst, "wb") as handle:
        handle.write(data)
    return written
