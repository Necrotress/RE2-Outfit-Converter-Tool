"""A bone link that names no bone is cleared so the mesh editor can import."""

from __future__ import annotations

import struct
import sys

from re2_outfit_converter.platform.blender_detect import blender_script_dir

sys.path.insert(0, str(blender_script_dir()))

import mesh_bones  # noqa: E402


def _identity() -> list[float]:
    values = [0.0] * 16
    values[0] = values[5] = values[10] = values[15] = 1.0
    return values


def test_orphan_root_parent_is_cleared(tmp_path):
    path = tmp_path / "body.mesh.1808312334"
    identity = _identity()
    _bind_mesh(
        path,
        ["root", "hips"],
        [-1, 16256],
        [
            {"local": identity, "world": identity, "inverse": identity},
            {"local": identity, "world": identity, "inverse": identity},
        ],
    )

    changed = mesh_bones.relax_orphan_bone_links(str(path), None)

    data = path.read_bytes()
    table = mesh_bones._bone_table(data)
    parent = struct.unpack_from("<h", data, table["header"] + 16 + 2)[0]
    local = struct.unpack_from("<f", data, table["local"])[0]
    assert changed == 1
    assert parent == -1
    assert local == 1.0


def test_a_false_parent_in_the_root_matrix_is_left_alone(tmp_path):
    """The editor's padded read sees the root 1.0 as a parent. Do not clear it."""
    path = tmp_path / "body.mesh.1808312334"
    identity = _identity()
    _bind_mesh(
        path,
        ["root", "hips"],
        [-1, 0],
        [
            {"local": identity, "world": identity, "inverse": identity},
            {"local": identity, "world": identity, "inverse": identity},
        ],
    )

    class _Api:
        def readREMesh(self, _path):
            raise AssertionError("the padded bone block must not be consulted")

    changed = mesh_bones.relax_orphan_bone_links(str(path), _Api())

    data = path.read_bytes()
    table = mesh_bones._bone_table(data)
    local = struct.unpack_from("<f", data, table["local"])[0]
    assert changed == 0
    assert local == 1.0


def test_a_latin1_name_byte_becomes_ascii(tmp_path):
    """The mesh editor reads names as UTF-8 and aborts on one Latin-1 byte."""
    path = tmp_path / "pl1075.mesh.1808312334"
    buf = bytearray(256)
    buf[:4] = b"MESH"
    struct.pack_into("<I", buf, 4, 386270720)
    struct.pack_into("<H", buf, 18, 1)
    struct.pack_into("<Q", buf, 120, 160)
    struct.pack_into("<Q", buf, 160, 176)
    buf[176:180] = b"d\xe9\x03\x00"
    path.write_bytes(buf)

    changed = mesh_bones.sanitize_mesh_name_bytes(str(path))

    data = path.read_bytes()
    assert changed == 1
    assert data[176:180] == b"d?\x03\x00"


def test_the_paired_material_name_gets_the_same_question_mark(tmp_path):
    path = tmp_path / "pl1075.mesh.1808312334"
    buf = bytearray(256)
    buf[:4] = b"MESH"
    struct.pack_into("<I", buf, 4, 386270720)
    struct.pack_into("<H", buf, 18, 1)
    struct.pack_into("<Q", buf, 120, 160)
    struct.pack_into("<Q", buf, 160, 176)
    buf[176:179] = b"d\xe9\x00"
    path.write_bytes(buf)
    mdf = tmp_path / "pl1075.mdf2.10"
    mdf.write_bytes("d\u00e9".encode("utf-16le") + b"\x00\x00")

    mesh_bones.sanitize_mesh_name_bytes(str(path))

    assert mdf.read_bytes().startswith("d?".encode("utf-16le"))


def _bind_mesh(path, bones, parents, matrices) -> None:
    """Two-bone pre-SF6 mesh. ``parents`` indexes ``bones``."""
    buf = bytearray(4096)
    buf[:4] = b"MESH"
    struct.pack_into("<I", buf, 4, 386270720)
    struct.pack_into("<H", buf, 18, len(bones))
    skel = 160
    struct.pack_into("<Q", buf, 48, skel)
    struct.pack_into("<I", buf, skel, len(bones))
    header = skel + 48
    local = header + len(bones) * 16
    world = local + len(bones) * 64
    inverse = world + len(bones) * 64
    struct.pack_into("<Q", buf, skel + 16, header)
    struct.pack_into("<Q", buf, skel + 24, local)
    struct.pack_into("<Q", buf, skel + 32, world)
    struct.pack_into("<Q", buf, skel + 40, inverse)
    names_at = inverse + len(bones) * 64
    while names_at % 8:
        names_at += 1
    struct.pack_into("<Q", buf, 104, names_at)
    text_at = names_at + len(bones) * 2
    offsets_at = text_at
    # Name bytes follow the offset table. Lay the table out first.
    cursor = offsets_at + len(bones) * 8
    struct.pack_into("<Q", buf, 120, offsets_at)
    for index, name in enumerate(bones):
        struct.pack_into("<Q", buf, offsets_at + index * 8, cursor)
        raw = name.encode("utf-8") + b"\x00"
        buf[cursor:cursor + len(raw)] = raw
        struct.pack_into("<H", buf, names_at + index * 2, index)
        cursor += len(raw)
        parent = parents[index]
        struct.pack_into("<H", buf, header + index * 16, index)
        struct.pack_into("<h", buf, header + index * 16 + 2, parent)
        struct.pack_into("<h", buf, header + index * 16 + 4, -1)
        struct.pack_into("<h", buf, header + index * 16 + 6, -1)
        struct.pack_into("<h", buf, header + index * 16 + 8, -1)
        for kind, base in (("local", local), ("world", world), ("inverse", inverse)):
            blob = struct.pack("<16f", *matrices[index][kind])
            buf[base + index * 64:base + index * 64 + 64] = blob
    path.write_bytes(buf)


def test_exported_bind_is_put_back_on_the_same_bone_name(tmp_path):
    identity = [0.0] * 16
    identity[0] = identity[5] = identity[10] = identity[15] = 1.0
    hips = identity.copy()
    hips[13] = 1.25
    source = tmp_path / "src.mesh.1808312334"
    exported = tmp_path / "dst.mesh.2109108288"
    _bind_mesh(
        source,
        ["root", "hips"],
        [-1, 0],
        [
            {"local": identity, "world": identity, "inverse": identity},
            {"local": hips, "world": hips, "inverse": hips},
        ],
    )
    # Export reordered the bones and wrote an empty bind with no parents.
    blank = [0.0] * 16
    _bind_mesh(
        exported,
        ["hips", "root"],
        [-1, -1],
        [
            {"local": blank, "world": blank, "inverse": blank},
            {"local": blank, "world": blank, "inverse": blank},
        ],
    )

    written = mesh_bones.restore_authored_bone_bind(str(source), str(exported))

    data = exported.read_bytes()
    table = mesh_bones._bone_table(data)
    assert written == 2
    hips_at = table["bones"].index("hips")
    root_at = table["bones"].index("root")
    inverse = struct.unpack_from("<16f", data, table["inverse"] + hips_at * 64)
    local = struct.unpack_from("<16f", data, table["local"] + hips_at * 64)
    world = struct.unpack_from("<16f", data, table["world"] + hips_at * 64)
    parent = struct.unpack_from("<h", data, table["header"] + hips_at * 16 + 2)[0]
    assert inverse[13] == 1.25
    assert local[13] == 1.25
    assert world[13] == 1.25
    assert parent == root_at
    assert table["bones"] == ["hips", "root"]
