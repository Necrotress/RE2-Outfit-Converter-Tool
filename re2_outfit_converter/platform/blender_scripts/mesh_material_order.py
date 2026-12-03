"""Keep mesh material slots and MDF names paired after a Blender re-export.

RE Mesh Editor rebuilds the material table in first-seen viscon/submesh
order. Classic RE2 often still paints by slot index; RT binds by material
name + Murmur hash. A reshuffle or a leftover MDF name (Holster vs Body2)
makes clothing groups unload. Inverse is the same shuffle on RT → classic.

Renaming an MDF slot to the mesh name at that index is not undone on the
way back: the mesh is the truth, so classicize keeps the aligned names.
"""

from __future__ import annotations

import copy
import math
import os
import re
import struct
from itertools import combinations


def material_names(re_mesh) -> list[str]:
    return [re_mesh.rawNameList[i] for i in re_mesh.materialNameRemapList]


def _names_repeat(names: list[str]) -> bool:
    return len(names) != len(set(names))


def slot_remap(src_names: list[str], dest_names: list[str]) -> list[int] | None:
    """dest slot → src slot, or None if the name sets differ."""
    if _names_repeat(src_names) or _names_repeat(dest_names):
        return None
    if src_names == dest_names:
        return list(range(len(src_names)))
    if len(src_names) != len(dest_names) or set(src_names) != set(dest_names):
        return None
    index_in_src = {name: i for i, name in enumerate(src_names)}
    return [index_in_src[name] for name in dest_names]


def apply_slot_remap_to_indices(old_to_new: list[int], material_index: int) -> int:
    if material_index < 0 or material_index >= len(old_to_new):
        return material_index
    return old_to_new[material_index]


def _iter_subdivisions(re_mesh):
    headers = [re_mesh.lodHeader]
    if getattr(re_mesh, "shadowHeader", None) is not None:
        headers.append(re_mesh.shadowHeader)
    for header in headers:
        if header is None:
            continue
        for lod in getattr(header, "lodGroupList", []) or []:
            for group in getattr(lod, "meshGroupList", []) or []:
                for entry in getattr(group, "vertexInfoList", []) or []:
                    yield entry


def restore_mesh_material_order(src: str, dst: str, file_re_mesh) -> str | None:
    """Rewrite dest material remap + indices to match source slot order.

    Returns a short note when it changed the file, else None.
    """
    src_mesh = file_re_mesh.readREMesh(src)
    dst_mesh = file_re_mesh.readREMesh(dst)
    src_names = material_names(src_mesh)
    dest_names = material_names(dst_mesh)
    remap = slot_remap(src_names, dest_names)
    if remap is None:
        print(
            "RE2RTX_MESH: material set changed, left export order "
            f"src={src_names} dest={dest_names}"
        )
        return None
    if remap == list(range(len(remap))):
        return None

    name_to_raw = {}
    for raw_i in dst_mesh.materialNameRemapList:
        name_to_raw.setdefault(dst_mesh.rawNameList[raw_i], raw_i)
    dst_mesh.materialNameRemapList = [name_to_raw[name] for name in src_names]

    for entry in _iter_subdivisions(dst_mesh):
        entry.materialIndex = apply_slot_remap_to_indices(remap, entry.materialIndex)

    file_re_mesh.writeREMesh(dst_mesh, dst)
    return f"restored material order {dest_names} -> {src_names}"


def sibling_mesh_path(mdf_src: str, prefer_suffix: str | None = None) -> str | None:
    """``pl1004.mdf2.10`` → ``pl1004.mesh.*`` in the same folder, if any.

    When both the classic mesh and the RT mesh are on disk, pass the suffix
    the game will load. The export can drop empty slots, and aligning to the
    other mesh leaves the material file longer than the one that draws.
    """
    folder = os.path.dirname(mdf_src)
    stem = os.path.basename(mdf_src).split(".mdf2")[0].lower()
    if not stem or not os.path.isdir(folder):
        return None
    hits = [
        os.path.join(folder, name)
        for name in os.listdir(folder)
        if name.lower().startswith(stem + ".mesh.")
        and not name.lower().endswith(".1")
    ]
    if not hits:
        return None
    main = [h for h in hits if "_blend.mesh" not in os.path.basename(h).lower()]
    pool = main or hits
    if prefer_suffix:
        preferred = [
            h for h in pool if os.path.basename(h).lower().endswith(prefer_suffix.lower())
        ]
        if preferred:
            return _best_mesh(preferred, stem)
    return _best_mesh(pool, stem)


def _best_mesh(paths: list[str], stem: str) -> str:
    """The mesh the prefab loads, not a LOD or a second file in the folder."""
    def rank(path: str) -> tuple:
        name = os.path.basename(path).lower()
        head = name.split(".mesh.", 1)[0]
        return (0 if head == stem else 1, 1 if "lod" in head else 0, name)

    return sorted(paths, key=rank)[0]


# File Y is up. A cornea sits on the eye, about 1.58. The disco choker
# tops out at 1.513, so a slot whose highest vertex is still under the
# eye line is the band, not the lens.
_EYE_HEIGHT = 1.55
_NECK_FLOOR = 1.20
_NECK_BAND_VERTS = 30


def is_neck_band(min_y: float, max_y: float, vert_count: int) -> bool:
    """True when every vertex sits on the neck, under the eyes."""
    return (
        vert_count >= _NECK_BAND_VERTS
        and min_y >= _NECK_FLOOR
        and max_y < _EYE_HEIGHT
    )


def _neck_piece_kind(name: str) -> str:
    """``eyes_out`` or ``tear`` when this slot can be a neck piece."""
    low = name.lower()
    if low.endswith("eyes_out_mat"):
        return "eyes_out"
    if low.endswith("tearline_mat"):
        return "tear"
    return ""


def _primary_spans(re_mesh):
    header = getattr(re_mesh, "lodHeader", None)
    groups = getattr(header, "lodGroupList", None) or []
    if not groups:
        return []
    mesh_groups = getattr(groups[0], "meshGroupList", None) or []
    if not mesh_groups:
        return []
    group = mesh_groups[0]
    infos = list(getattr(group, "vertexInfoList", None) or [])
    if not infos:
        return []
    total = int(getattr(group, "vertexCount", 0) or 0)
    origin = int(infos[0].vertexStartIndex)
    spans = []
    for index, info in enumerate(infos):
        start = int(info.vertexStartIndex)
        if index + 1 < len(infos):
            end = int(infos[index + 1].vertexStartIndex)
        else:
            end = origin + total
        if end > start:
            spans.append((info, start, end))
    return spans


def _vertex_heights(re_mesh, start: int, end: int) -> list[float]:
    header = getattr(re_mesh, "meshBufferHeader", None)
    if header is None:
        return []
    element = next(
        (
            entry for entry in (getattr(header, "vertexElementList", None) or [])
            if int(getattr(entry, "typing", -1)) == 0
        ),
        None,
    )
    if element is None:
        return []
    buf = bytes(getattr(header, "vertexBuffer", b"") or b"")
    stride = int(element.stride)
    base = int(element.posStartOffset)
    heights = []
    for vertex in range(start, end):
        offset = base + vertex * stride
        if offset + 12 > len(buf) or stride < 12:
            break
        _x, height, _z = struct.unpack_from("<3f", buf, offset)
        heights.append(height)
    return heights


def neck_band_material_names(re_mesh) -> list[str]:
    """Neck pieces stored under an eye or tear name.

    The disco choker is ``pl1050_Eyes_Out_Mat`` and the strip under it is
    ``Tearline``. A real cornea and a real tearline sit up at the eye, so
    those stay on the lens shaders.
    """
    names = material_names(re_mesh)
    heights: dict[str, list[float]] = {}
    for info, start, end in _primary_spans(re_mesh):
        index = int(info.materialIndex)
        if index < 0 or index >= len(names):
            continue
        name = names[index]
        if not _neck_piece_kind(name):
            continue
        heights.setdefault(name, []).extend(_vertex_heights(re_mesh, start, end))
    found = []
    for name, ys in heights.items():
        if ys and is_neck_band(min(ys), max(ys), len(ys)):
            found.append(name)
    return found


def mesh_path_for_mdf(mdf_src: str, prefer_suffix: str | None = None) -> str | None:
    """Mesh this material file draws with.

    A sibling ``pl1001.mdf2`` sits next to ``pl1001.mesh``. An alternate
    such as ``pl1001_01.mdf2`` lives in a child folder and still draws
    the parent body mesh.
    """
    hit = sibling_mesh_path(mdf_src, prefer_suffix)
    if hit:
        return hit
    folder = os.path.dirname(mdf_src)
    parent = os.path.dirname(folder)
    stem = os.path.basename(parent)
    if not stem or not os.path.isdir(parent):
        return None
    return sibling_mesh_path(os.path.join(parent, stem + ".mdf2"), prefer_suffix)


def _mesh_name_is_cut(mesh_name: str, mdf_name: str) -> bool:
    """True when the mesh export cut a long material name.

    Vaccine slots leave the mesh with ``...Env_Alph`` and the MDF with
    ``...Env_Alpha``. That material still belongs to the slot.
    """
    return (
        len(mesh_name) >= 8
        and mesh_name != mdf_name
        and mdf_name.startswith(mesh_name)
    )


def _drop_materials_the_mesh_does_not_name(mdf, mesh_names: list[str]) -> list[str]:
    """Drop surplus materials so the MDF is not longer than the mesh.

    A longer material file checkerboards every slot on that mesh. The head
    is a different file, so it stays. Names the mesh does not use go first,
    then extra copies of a name. A cut vaccine name is kept unless the list
    is still longer. Never adds a material.
    """
    mats = list(getattr(mdf, "materialList", []) or [])
    extra = len(mats) - len(mesh_names)
    if extra <= 0 or not mesh_names:
        return []
    mesh_counts: dict[str, int] = {}
    for name in mesh_names:
        mesh_counts[name] = mesh_counts.get(name, 0) + 1
    seen: dict[str, int] = {}
    ranked: list[tuple[int, int]] = []
    for index, mat in enumerate(mats):
        name = mat.materialName
        seen[name] = seen.get(name, 0) + 1
        cut = any(_mesh_name_is_cut(mesh_name, name) for mesh_name in mesh_names)
        if name not in mesh_counts and not cut:
            ranked.append((0, index))
        elif name in mesh_counts and seen[name] > mesh_counts[name]:
            ranked.append((1, index))
        elif cut:
            ranked.append((2, index))
    # Rank is the priority. File order must not drop a cut vaccine name
    # while an unused material is still in the list.
    ranked.sort()
    drop_at = {index for _, index in ranked[:extra]}
    if not drop_at:
        return []
    notes: list[str] = []
    kept = []
    for index, mat in enumerate(mats):
        if index in drop_at:
            notes.append(f"dropped {mat.materialName} (mesh has no slot)")
            continue
        kept.append(mat)
    mdf.materialList = kept
    return notes


def _index_pairing_is_trustworthy(mdf_names: list[str], mesh_names: list[str]) -> bool:
    """True when renaming by index keeps each shared name's textures.

    A leftover name (Holster where the mesh says Body2) is safe to rename:
    the textures at that index belong to the mesh slot. A shared name may
    also sit one slot off when a leftover is what displaced it. Latex's
    ``clear_Mat`` is on the accessories index and ``Panel`` is on the clear
    index; the dress textures are the Holster leftover on Body2.

    A swap of two shared names is the other case. Elite's face list is
    Eyelash then Face; the mesh lists Face then Eyelash. Renaming by index
    puts the hair shader on the face, which drops the neck and the head.
    """
    if _names_repeat(mdf_names) or _names_repeat(mesh_names):
        return False
    mdf_at = {name: i for i, name in enumerate(mdf_names)}
    mesh_at = {name: i for i, name in enumerate(mesh_names)}
    mdf_set = set(mdf_at)
    mesh_set = set(mesh_at)
    shared = mdf_set & mesh_set
    if not shared:
        return True
    displaced = 0
    for name in shared:
        mdf_i = mdf_at[name]
        mesh_i = mesh_at[name]
        if mdf_i == mesh_i:
            continue
        if mesh_i >= len(mdf_names) or mdf_i >= len(mesh_names):
            return False
        # The other slot is also a shared name. That is a swap.
        if mdf_names[mesh_i] in mesh_set or mesh_names[mdf_i] in mdf_set:
            return False
        displaced += 1
    # One Skirt name on the wrong slot must not rename the whole list.
    # A leftover that pushed clear_Mat over by one slot may: the other
    # shared names already agree.
    return displaced * 2 < len(shared)


def _shared_names_only_label_empty_slots(
    mdf_names: list[str], mesh_names: list[str], used_names
) -> bool:
    """True when every shared name that moved sits on an empty mesh slot.

    Classic paints the submesh at that index. The name on the material is
    the empty slot (Skirt on the sock index, Cardigan on the skin index),
    so ray tracing looks the name up and draws nothing. A shared name that
    itself has faces is a real swap, and renaming by index would put the
    wrong shader on it.
    """
    if not used_names:
        return False
    if len(mdf_names) != len(mesh_names):
        return False
    if _names_repeat(mdf_names) or _names_repeat(mesh_names):
        return False
    mdf_at = {name: i for i, name in enumerate(mdf_names)}
    mesh_at = {name: i for i, name in enumerate(mesh_names)}
    shared = set(mdf_at) & set(mesh_at)
    if not shared:
        return False
    shifted = False
    for name in shared:
        if mdf_at[name] == mesh_at[name]:
            continue
        if name in used_names:
            return False
        shifted = True
    if not shifted:
        return False
    return any(name in used_names and name not in mdf_at for name in mesh_names)


def _shader_base(mat) -> str:
    return os.path.basename(
        (getattr(mat, "mmtrPath", "") or "").replace("\\", "/")
    ).lower()


def _player_shader(mat) -> bool:
    base = _shader_base(mat)
    if not base:
        return True
    return "record_player" in base and "hair" not in base


def _detail_is_plain(mat) -> bool:
    for tex in getattr(mat, "textureList", []) or []:
        kind = (getattr(tex, "textureType", "") or "").lower()
        if "detail" not in kind or "mask" in kind:
            continue
        return "null" in (getattr(tex, "texturePath", "") or "").lower()
    return True


def _copy_texture_paths(dst, src) -> None:
    by_type = {
        tex.textureType: tex.texturePath
        for tex in getattr(src, "textureList", []) or []
    }
    seen = set()
    for tex in getattr(dst, "textureList", []) or []:
        if tex.textureType in by_type:
            tex.texturePath = by_type[tex.textureType]
            seen.add(tex.textureType)
    for tex in getattr(src, "textureList", []) or []:
        if tex.textureType not in seen:
            dst.textureList.append(copy.copy(tex))


def _adopt_material(dst, src) -> None:
    """Use the donor shader and textures. The name is set by the caller."""
    dst.mmtrPath = getattr(src, "mmtrPath", "")
    if hasattr(src, "shaderType"):
        dst.shaderType = src.shaderType
    src_flags = getattr(getattr(src, "flags", None), "asInt32", None)
    dst_flags = getattr(dst, "flags", None)
    if src_flags is not None and hasattr(dst_flags, "asInt32"):
        dst_flags.asInt32 = src_flags
    dst.textureList = [copy.copy(tex) for tex in (src.textureList or [])]
    dst.propertyList = [
        copy.copy(prop) for prop in (getattr(src, "propertyList", None) or [])
    ]


def _albedo_size(mat, albedo_rank) -> int:
    if albedo_rank is None:
        return 0
    try:
        return int(albedo_rank(mat) or 0)
    except OSError:
        return 0


def _apply_donor(mat, donor) -> None:
    if _shader_base(mat) != _shader_base(donor):
        _adopt_material(mat, donor)
    else:
        _copy_texture_paths(mat, donor)


def _give_drawn_slots_the_outfit(
    mdf, mesh_names, used_names, face_counts=None, albedo_rank=None,
) -> list[str] | None:
    """Put each drawn piece on the atlas its size and role can use.

    The jacket mesh is named like a holster and the material at that index
    is a weapon cover. The repeated cloth atlas is the uniform. A second
    large atlas goes on the smaller garment, so the skirt is not stuck on
    the jacket's chart gutters. A tiny piece that was cut off the dress
    takes the metal map. A body slot that already has the body map keeps
    it. A cloth detail that is not a flat null is dropped when a plain
    copy of the same atlas exists, so a strap is not tiled with a weave.
    """
    mats = list(getattr(mdf, "materialList", []) or [])
    counts: dict[str, int] = {}
    sizes: dict[str, int] = {}
    for mat in mats:
        if not _player_shader(mat):
            continue
        key = _albedo_key(mat)
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
        sizes.setdefault(key, _albedo_size(mat, albedo_rank))
    if not counts:
        return None
    outfit = max(counts, key=lambda key: (counts[key], key))
    if counts[outfit] < 2:
        return None
    donors = [
        mat for mat in mats
        if _player_shader(mat) and _albedo_key(mat) == outfit
    ]
    donors.sort(key=lambda mat: (not _detail_is_plain(mat), mats.index(mat)))
    donor = donors[0]
    secondary = None
    if sizes.get(outfit, 0) >= 1_000_000:
        choices = [
            key for key, size in sizes.items()
            if key != outfit and "body" not in key and size >= 1_000_000
        ]
        if choices:
            secondary = max(choices, key=lambda key: (sizes[key], key))
    secondary_donor = next(
        (
            mat for mat in mats
            if secondary and _player_shader(mat) and _albedo_key(mat) == secondary
        ),
        None,
    )
    metal = next(
        (
            mat for mat in mats
            if _player_shader(mat) and "metal" in _albedo_key(mat)
        ),
        None,
    )
    present = {mat.materialName for mat in mats}
    notes: list[str] = []
    strays: list[tuple[object, str, str]] = []
    for mat, name in zip(mats, mesh_names):
        if name not in used_names or name in present:
            continue
        old = mat.materialName
        key = _albedo_key(mat)
        role = _material_role(name).lower()
        keep = key == outfit or (
            ("body" in role or role.startswith("skin")) and "body" in key
        )
        if not keep:
            strays.append((mat, name, old))
            continue
        label = "match mesh slot"
        if (
            key == outfit
            and not _detail_is_plain(mat)
            and _detail_is_plain(donor)
        ):
            _copy_texture_paths(mat, donor)
            label = "plain cloth"
        mat.materialName = name
        present.add(name)
        if old != name:
            notes.append(f"{old} -> {name} ({label})")
    faces = face_counts or {}
    if face_counts:
        large = [item for item in strays if faces.get(item[1], 0) >= 4000]
        tiny = [item for item in strays if faces.get(item[1], 0) < 4000]
    else:
        large = list(strays)
        tiny = []
    second_name = ""
    if secondary_donor is not None and len(large) >= 2:
        second_name = min(large, key=lambda item: faces.get(item[1], 0))[1]
    for mat, name, old in tiny + large:
        if metal is not None and (mat, name, old) in tiny:
            _apply_donor(mat, metal)
            label = "metal map"
        elif name == second_name:
            _apply_donor(mat, secondary_donor)
            label = "second outfit map"
        else:
            _apply_donor(mat, donor)
            label = "outfit map"
        mat.materialName = name
        present.add(name)
        if old != name:
            notes.append(f"{old} -> {name} ({label})")
    return notes


def drop_empty_submeshes(parsed) -> int:
    """Skip submeshes a mod blanked out (no vertices, or no faces).

    The without-wings addon leaves the wing submesh in the file with a
    face count of 0 and no vertices. RE Mesh Editor stops on that piece,
    the mesh is discarded, and the wings stay. A later piece that only
    reused the blank offset keeps the vertices it already has.
    """
    dropped: set[int] = set()
    removed = 0
    for lods in _parsed_lod_lists(parsed):
        for lod in lods:
            for group in getattr(lod, "visconGroupList", None) or []:
                kept = []
                for sub in getattr(group, "subMeshList", None) or []:
                    if _submesh_draws(sub):
                        kept.append(sub)
                        continue
                    dropped.add(id(sub))
                    removed += 1
                group.subMeshList = kept
    if not dropped:
        return 0
    for lods in _parsed_lod_lists(parsed):
        for lod in lods:
            for group in getattr(lod, "visconGroupList", None) or []:
                kept = []
                for sub in getattr(group, "subMeshList", None) or []:
                    linked = getattr(sub, "linkedSubMesh", None)
                    if (
                        getattr(sub, "isReusedMesh", False)
                        and linked is not None
                        and id(linked) in dropped
                    ):
                        sub.isReusedMesh = False
                    if _submesh_draws(sub):
                        kept.append(sub)
                        continue
                    removed += 1
                group.subMeshList = kept
    return removed


def _parsed_lod_lists(parsed):
    for name in (
        "mainMeshLODList",
        "shadowMeshLODList",
        "occlusionMeshLODList",
    ):
        lods = getattr(parsed, name, None)
        if lods:
            yield lods


def _submesh_draws(sub) -> bool:
    if getattr(sub, "isReusedMesh", False):
        return True
    return bool(getattr(sub, "vertexPosList", None)) and bool(
        getattr(sub, "faceList", None)
    )


def _drawn_face_counts(re_mesh) -> dict[str, int]:
    names = material_names(re_mesh)
    counts: dict[str, int] = {}
    for entry in _iter_subdivisions(re_mesh):
        index = int(getattr(entry, "materialIndex", -1))
        faces = int(getattr(entry, "faceCount", 0) or 0)
        if faces > 3 and 0 <= index < len(names):
            name = names[index]
            counts[name] = counts.get(name, 0) + faces
    return counts


def used_material_names(re_mesh) -> set[str]:
    """Material names on submeshes that actually have faces.

    Empty slots in this mesh are a single triangle (face count 3). Those
    are not a piece of the outfit.
    """
    return set(_drawn_face_counts(re_mesh))


def material_face_counts(re_mesh) -> dict[str, int]:
    """Face counts for materials that draw. Empty slots are omitted."""
    return _drawn_face_counts(re_mesh)


def _material_role(name: str) -> str:
    """``pl2020_Boots_Mat`` and ``pl1000_Boots_Mat`` share ``Boots_Mat``."""
    match = re.match(r"pl\d+_(.+)", name)
    return match.group(1) if match else name


# A clothing donor on one of these slots is a different shader than the
# face file expects. RTX loads every used name, and that one material
# unloads the whole face. The bunny-ears head is that case: the dress
# was the only unbound material, and the extra eye slot was the only hole.
_HEAD_SLOT_MARKERS = (
    "face", "eye", "lash", "tear", "hair", "teeth", "tooth", "mouth", "brow",
)


def _is_head_slot(name: str) -> bool:
    role = _material_role(name).lower()
    return any(marker in role for marker in _HEAD_SLOT_MARKERS)


def _is_env_shader(mat) -> bool:
    """True for an environment material, such as a lamp.

    That shader is not a clothing material. Binding it onto a skinned
    submesh makes the whole mesh draw nothing. The head is a different
    file, so it still draws.
    """
    path = (getattr(mat, "mmtrPath", "") or "").replace("\\", "/").lower()
    base = path.rsplit("/", 1)[-1]
    return base.startswith("env_")


def _albedo_key(mat) -> str:
    for tex in getattr(mat, "textureList", []) or []:
        path = (getattr(tex, "texturePath", "") or "").replace("\\", "/")
        kind = getattr(tex, "textureType", "") or ""
        if "Base" in kind or "albm" in path.lower():
            return path.rsplit("/", 1)[-1].lower()
    return ""


def _claim_classic_index_for_missing_names(
    mdf, mesh_names: list[str], used_names
) -> list[str]:
    """Give a drawn slot the material classic already paints at that index.

    The skirt mesh is named ``pl2020_Skirt_Mat`` and the material at that
    index is a strap entry with the stocking map. The name is not in the
    file, so ray tracing never finds it and a later pass hangs the suit
    map on the skirt. The strap name is not on the mesh, so the textures
    stay and the name becomes the skirt. A name the mesh already has
    stays on its own textures.
    """
    if not used_names:
        return []
    mats = list(getattr(mdf, "materialList", []) or [])
    if len(mats) != len(mesh_names):
        return []
    mesh_set = set(mesh_names)
    present = {mat.materialName for mat in mats}
    copies: dict[str, int] = {}
    for mat in mats:
        copies[mat.materialName] = copies.get(mat.materialName, 0) + 1
    notes: list[str] = []
    for index, name in enumerate(mesh_names):
        if name in present or name not in used_names:
            continue
        mat = mats[index]
        # One leftover still goes through the role match. A repeated name
        # is classic index stacking, and this slot is the copy that draws.
        if mat.materialName in mesh_set or copies.get(mat.materialName, 0) < 2:
            continue
        old = mat.materialName
        mat.materialName = name
        present.add(name)
        notes.append(f"{old} -> {name} (mesh slot index)")
    return notes


def _suit_or_skin(name: str) -> str:
    """The choker uses the suit map. The neck strip uses skin."""
    low = name.lower()
    if "glove" in low or "bottom" in low:
        return "suit"
    if "body" in low or "skin" in low:
        return "skin"
    return ""


def _assign_neck_bands(mdf, mesh_names: list[str], neck_bands) -> list[str]:
    """Name the clothing entry the neck piece already uses in classic.

    Classic paints ``Eyes_Out`` from the suit material at another slot, so
    the file never contains that name. Ray tracing looks the name up and
    the band draws nothing. The suit entry keeps its textures. The neck
    strip under the tearline name keeps the face skin, because its UVs
    are the face.
    """
    if not neck_bands:
        return []
    mesh_set = set(mesh_names)
    present = {mat.materialName for mat in mdf.materialList}
    donors = [
        mat for mat in mdf.materialList
        if mat.materialName not in mesh_set and not _is_env_shader(mat)
    ]
    face = next(
        (
            mat for mat in mdf.materialList
            if mat.materialName in mesh_set
            and mat.materialName.lower().endswith("face_mat")
        ),
        None,
    )
    notes: list[str] = []
    for name in mesh_names:
        if name not in neck_bands or name in present:
            continue
        kind = _neck_piece_kind(name)
        pick = None
        if kind == "eyes_out":
            suits = [mat for mat in donors if _suit_or_skin(mat.materialName) == "suit"]
            if len(suits) == 1:
                pick = suits[0]
        elif kind == "tear" and face is not None:
            skins = [mat for mat in donors if _suit_or_skin(mat.materialName) == "skin"]
            if len(skins) == 1:
                pick = skins[0]
                _copy_clothing_shader(pick, face)
                _keep_record_on_albedo_uv(pick)
        if pick is None:
            continue
        old = pick.materialName
        pick.materialName = name
        donors.remove(pick)
        present.add(name)
        notes.append(f"{old} -> {name} (neck piece)")
    return notes


def _bind_unmatched_mesh_names(mdf, mesh_names: list[str], used_names) -> list[str]:
    """Point an unused material at a mesh slot the MDF never named.

    The mesh and the MDF have the same count. Adding a material makes the
    body file longer than the mesh list, and the game then checkerboards
    every slot on that mesh. Rename a material the mesh does not look up.
    A slot named ``pl1000_Boots_Mat`` takes ``pl2020_Boots_Mat`` (same role).
    One leftover clothing slot takes the one clothing material whose
    texture is not already on a mesh name. When the only unique texture
    belongs to a lamp, the clothing entry that shares a texture already on
    the mesh takes the slot instead. Env_Emissive on a skinned submesh
    makes the whole mesh draw nothing. A face, eye, hair, or tear slot
    does not take a clothing donor either.
    """
    mesh_set = set(mesh_names)
    present = {mat.materialName for mat in mdf.materialList}
    holes: list[str] = []
    for name in mesh_names:
        if name in present:
            continue
        if used_names is not None and name not in used_names:
            continue
        if name not in holes:
            holes.append(name)

    donors_by_role: dict[str, list] = {}
    for mat in mdf.materialList:
        if mat.materialName in mesh_set or _is_env_shader(mat):
            continue
        donors_by_role.setdefault(_material_role(mat.materialName), []).append(mat)

    notes: list[str] = []
    still: list[str] = []
    for name in holes:
        donors = donors_by_role.get(_material_role(name), [])
        if len(donors) != 1:
            still.append(name)
            continue
        donor = donors.pop(0)
        old = donor.materialName
        donor.materialName = name
        notes.append(f"{old} -> {name} (mesh slot had no material)")

    if len(still) != 1:
        return notes

    bound = {mat.materialName for mat in mdf.materialList} & mesh_set
    shown = {_albedo_key(mat) for mat in mdf.materialList if mat.materialName in bound}
    shown.discard("")
    clothing_orphans = []
    env_orphans = []
    shared_clothing = []
    for mat in mdf.materialList:
        if mat.materialName in mesh_set:
            continue
        key = _albedo_key(mat)
        if _is_env_shader(mat):
            if key and key not in shown:
                env_orphans.append(mat)
            continue
        if key and key not in shown:
            clothing_orphans.append(mat)
        elif key and key in shown:
            shared_clothing.append(mat)
    if len(clothing_orphans) == 1 and not _is_head_slot(still[0]):
        donor = clothing_orphans[0]
    elif (
        not clothing_orphans
        and len(env_orphans) == 1
        and len(shared_clothing) == 1
        and not _is_head_slot(still[0])
    ):
        donor = shared_clothing[0]
    else:
        return notes
    old = donor.materialName
    donor.materialName = still[0]
    notes.append(f"{old} -> {still[0]} (only unbound clothing material)")
    return notes


def _cloned_entry(item):
    twin = copy.copy(item)
    value = getattr(twin, "propValue", None)
    if isinstance(value, list):
        twin.propValue = list(value)
    return twin


def _stream(re_mesh, typing: int):
    header = getattr(re_mesh, "meshBufferHeader", None)
    if header is None:
        return None
    return next(
        (
            entry for entry in (getattr(header, "vertexElementList", None) or [])
            if int(getattr(entry, "typing", -1)) == typing
        ),
        None,
    )


# Rain reads the second UV, and it needs that UV to vary across a triangle.
# One shared texel has no gradient, so the seam never shows the rain. The
# cheek band is where this face's wetmask is actually painted.
_NECK_WET_Y = 1.50
_CHEEK_Y = 1.56


def _yaw(x: float, z: float) -> float:
    return math.atan2(z, x)


def _yaw_delta(a: float, b: float) -> float:
    turn = abs(a - b) % math.tau
    return min(turn, math.tau - turn)


def _keep_record_on_albedo_uv(mat) -> bool:
    for prop in getattr(mat, "propertyList", None) or []:
        if getattr(prop, "propName", "") != "Rec_RTTUseSecondaryUV":
            continue
        if list(getattr(prop, "propValue", []) or []) == [0.0]:
            return False
        prop.propValue = [0.0]
        return True
    return False


def pin_neck_wetmask_uvs(re_mesh) -> int:
    """Give a neck-height tearline the cheek wetmask UVs.

    The strip's own second UV misses the painted mask, and one shared texel
    gives the rain no gradient, so the seam stays dry outside. A tearline
    up at the eye is the real tear and is left alone. The face shell is
    not rewritten.
    """
    pos = _stream(re_mesh, 0)
    uv1 = _stream(re_mesh, 3)
    if pos is None or uv1 is None:
        return 0
    header = re_mesh.meshBufferHeader
    buf = bytearray(bytes(getattr(header, "vertexBuffer", b"") or b""))
    names = material_names(re_mesh)
    base = int(pos.posStartOffset)
    stride = int(pos.stride)

    def place(vertex: int) -> tuple[float, float, float]:
        return struct.unpack_from("<3f", buf, base + vertex * stride)

    cheeks: list[tuple[float, float, int]] = []
    fallback: list[tuple[float, int]] = []
    targets: list[int] = []
    for info, start, end in _primary_spans(re_mesh):
        index = int(info.materialIndex)
        if index < 0 or index >= len(names):
            continue
        low = names[index].lower()
        if low.endswith("face_mat"):
            for vertex in range(start, end):
                x, height, z = place(vertex)
                yaw = _yaw(x, z)
                if height >= _CHEEK_Y:
                    cheeks.append(((x * x + z * z) ** 0.5, yaw, vertex))
                elif height >= _NECK_WET_Y:
                    fallback.append((yaw, vertex))
        elif low.endswith("tearline_mat"):
            ys = _vertex_heights(re_mesh, start, end)
            if ys and is_neck_band(min(ys), max(ys), len(ys)):
                targets.extend(range(start, end))
    # The outer edge of the cheek is where the wetmask falls off. The
    # inner skin is the part the rain actually paints.
    inner: list[tuple[float, int]] = []
    if cheeks:
        radii = sorted(item[0] for item in cheeks)
        limit = radii[len(radii) // 2] * 0.85
        inner = [(yaw, vertex) for radius, yaw, vertex in cheeks if radius <= limit]
    sources = inner or [(yaw, vertex) for _radius, yaw, vertex in cheeks] or fallback
    if not targets or not sources:
        return 0
    uv_base = int(uv1.posStartOffset)
    uv_stride = int(uv1.stride)
    for vertex in targets:
        x, _height, z = place(vertex)
        yaw = _yaw(x, z)
        _turn, source = min(sources, key=lambda item: _yaw_delta(item[0], yaw))
        src_at = uv_base + source * uv_stride
        dst_at = uv_base + vertex * uv_stride
        buf[dst_at:dst_at + 4] = buf[src_at:src_at + 4]
    header.vertexBuffer = buf
    return len(targets)


# Blender rebuilds normals and tangents on export. Hair lights along the
# authored tangent; the rebuilt one turns the strand into a white card.
# A tenth of a millimeter is float noise. Anything past that is a different
# vertex, and the authored tangent would land on the wrong point.
_SHADING_DRIFT = 0.0001
_AUTHORED_STREAMS = (1,)


def _stream_vertex_count(re_mesh, stream) -> int | None:
    header = getattr(re_mesh, "meshBufferHeader", None)
    if header is None or stream is None:
        return None
    stride = int(stream.stride)
    start = int(stream.posStartOffset)
    if stride <= 0 or start < 0:
        return None
    buf = bytes(getattr(header, "vertexBuffer", b"") or b"")
    later = [
        int(entry.posStartOffset)
        for entry in (getattr(header, "vertexElementList", None) or [])
        if int(entry.posStartOffset) > start
    ]
    end = min(later) if later else len(buf)
    if end < start or (end - start) % stride:
        return None
    return (end - start) // stride


def _positions_line_up(src_buf: bytes, dst_buf: bytes, src_pos, dst_pos, count: int) -> bool:
    if int(src_pos.stride) != 12 or int(dst_pos.stride) != 12:
        return False
    src_at = int(src_pos.posStartOffset)
    dst_at = int(dst_pos.posStartOffset)
    for vertex in range(count):
        src = struct.unpack_from("<3f", src_buf, src_at + vertex * 12)
        dst = struct.unpack_from("<3f", dst_buf, dst_at + vertex * 12)
        if max(abs(src[axis] - dst[axis]) for axis in range(3)) > _SHADING_DRIFT:
            return False
    return True


def restore_authored_shading(src_mesh, dst_mesh) -> int:
    """Copy normals and tangents back onto an export that kept vertex order.

    UVs and bone weights stay as exported. Returns how many streams were copied.
    """
    src_pos = _stream(src_mesh, 0)
    dst_pos = _stream(dst_mesh, 0)
    if src_pos is None or dst_pos is None:
        return 0
    count = _stream_vertex_count(src_mesh, src_pos)
    if not count or count != _stream_vertex_count(dst_mesh, dst_pos):
        return 0
    src_buf = bytes(src_mesh.meshBufferHeader.vertexBuffer)
    dst_header = dst_mesh.meshBufferHeader
    dst_buf = bytearray(bytes(getattr(dst_header, "vertexBuffer", b"") or b""))
    if not _positions_line_up(src_buf, dst_buf, src_pos, dst_pos, count):
        return 0
    copied = 0
    for typing in _AUTHORED_STREAMS:
        src_el = _stream(src_mesh, typing)
        dst_el = _stream(dst_mesh, typing)
        if src_el is None or dst_el is None:
            continue
        stride = int(src_el.stride)
        if stride <= 0 or stride != int(dst_el.stride):
            continue
        size = count * stride
        src_at = int(src_el.posStartOffset)
        dst_at = int(dst_el.posStartOffset)
        if src_at + size > len(src_buf) or dst_at + size > len(dst_buf):
            continue
        chunk = src_buf[src_at:src_at + size]
        if bytes(dst_buf[dst_at:dst_at + size]) == chunk:
            continue
        dst_buf[dst_at:dst_at + size] = chunk
        copied += 1
    if copied:
        dst_header.vertexBuffer = dst_buf
    return copied


def apply_authored_shading(src: str, dst: str, file_re_mesh) -> str | None:
    """Put the source strand tangents back on the exported mesh."""
    source = file_re_mesh.readREMesh(src)
    dest = file_re_mesh.readREMesh(dst)
    copied = restore_authored_shading(source, dest)
    if not copied:
        return None
    file_re_mesh.writeREMesh(dest, dst)
    return f"authored shading restored on {copied} stream(s)"


def apply_neck_wetmask_uvs(path: str, file_re_mesh) -> str | None:
    """Rewrite the exported mesh so the neck seam samples a wet texel."""
    loaded = file_re_mesh.readREMesh(path)
    count = pin_neck_wetmask_uvs(loaded)
    if not count:
        return None
    file_re_mesh.writeREMesh(loaded, path)
    return f"neck wetmask pinned on {count} vert(s)"


def _copy_clothing_shader(dest, src) -> None:
    """Reuse a clothing material's shader. The lamp slot stays one entry."""
    dest.mmtrPath = (
        getattr(src, "mmtrPath", "") or "MasterMaterial/Master/Record_Player.mmtr"
    )
    if hasattr(src, "shaderType"):
        dest.shaderType = src.shaderType
    elif hasattr(dest, "shaderType"):
        dest.shaderType = 0
    src_flags = getattr(src, "flags", None)
    dest_flags = getattr(dest, "flags", None)
    if src_flags is not None and dest_flags is not None:
        dest_flags.asInt32 = src_flags.asInt32
    props = getattr(src, "propertyList", None)
    if props is not None:
        dest.propertyList = [_cloned_entry(item) for item in props]
    textures = getattr(src, "textureList", None)
    if textures is not None:
        dest.textureList = [_cloned_entry(item) for item in textures]


def _cover_unnamed_placeholder(mdf, mesh_names: list[str]) -> list[str]:
    """Name the leftover lamp after the one mesh name the file does not have.

    The disco body still lists Body, and that slot is one triangle. The
    prefab looks the name up. The only leftover is a lamp, so the name is
    missing and Env_Emissive stays in the body file. A missing name leaves
    the body unbound. Env_Emissive on that triangle makes the whole mesh
    draw nothing. The lamp takes the name and a clothing shader already on
    the mesh. The material count does not change.
    """
    mesh_set = set(mesh_names)
    present = {mat.materialName for mat in mdf.materialList}
    missing: list[str] = []
    for name in mesh_names:
        if name in present or name in missing:
            continue
        missing.append(name)
    if len(missing) != 1 or _is_head_slot(missing[0]):
        return []
    env = [
        mat for mat in mdf.materialList
        if mat.materialName not in mesh_set and _is_env_shader(mat)
    ]
    if len(env) != 1:
        return []
    sibling = next(
        (
            mat for mat in mdf.materialList
            if mat.materialName in mesh_set and not _is_env_shader(mat)
        ),
        None,
    )
    if sibling is None:
        return []
    donor = env[0]
    old = donor.materialName
    _copy_clothing_shader(donor, sibling)
    donor.materialName = missing[0]
    return [f"{old} -> {missing[0]} (placeholder uses the clothing shader)"]


# Every subset of unused names is scored. Past this, fall through to the
# bind-then-drop path instead of hanging the convert.
_MAX_INDEX_DROP_SEARCH = 4096


def _index_rename_after_dropping_extras(
    mdf, mesh_names: list[str]
) -> list[str] | None:
    """Drop unused names, then index-rename, when that pairing is trustworthy.

    Latex can lose one empty slot on export. The dress is still the leftover
    name at that index. Dropping the extra unused name makes the lists line
    up. Shared names that disagree (Moto, Punisher) do not pass, so those
    stay on the bind-then-drop path.
    """
    mats = list(getattr(mdf, "materialList", []) or [])
    extra = len(mats) - len(mesh_names)
    if extra <= 0:
        return None
    mesh_set = set(mesh_names)
    candidates = []
    for index, mat in enumerate(mats):
        name = mat.materialName
        if name in mesh_set:
            continue
        if any(_mesh_name_is_cut(mesh_name, name) for mesh_name in mesh_names):
            continue
        candidates.append(index)
    if len(candidates) < extra:
        return None
    if math.comb(len(candidates), extra) > _MAX_INDEX_DROP_SEARCH:
        return None
    best: tuple | None = None
    for combo in combinations(candidates, extra):
        drop = set(combo)
        kept = [mat for index, mat in enumerate(mats) if index not in drop]
        names = [mat.materialName for mat in kept]
        if not _index_pairing_is_trustworthy(names, list(mesh_names)):
            continue
        renames = sum(1 for old, new in zip(names, mesh_names) if old != new)
        key = (renames, combo)
        if best is None or key < best[0]:
            best = (key, drop)
    if best is None:
        return None
    drop = best[1]
    notes: list[str] = []
    kept = []
    for index, mat in enumerate(mats):
        if index in drop:
            notes.append(f"dropped {mat.materialName} (mesh has no slot)")
            continue
        kept.append(mat)
    for mat, name in zip(kept, mesh_names):
        old = mat.materialName
        if old == name:
            continue
        mat.materialName = name
        notes.append(f"{old} -> {name} (match mesh slot)")
    mdf.materialList = kept
    return notes


def albedo_rank_in_folder(folder: str):
    """File size of each albedo beside the material file. 0 when it is absent."""
    sizes: dict[str, int] = {}
    if folder and os.path.isdir(folder):
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                sizes[name.lower()] = os.path.getsize(path)

    def rank(mat) -> int:
        key = _albedo_key(mat)
        if not key:
            return 0
        best = 0
        for name, size in sizes.items():
            if name == key or name.startswith(key + "."):
                best = max(best, size)
        return best

    return rank


def _collapse_duplicate_material_names(
    mdf, mesh_names: list[str], used_names, rank
) -> list[str]:
    """One RTX lookup per name. Keep the real albedo, not a flat duplicate.

    Classic can stack several materials on one name and paint by index.
    RTX keeps a single material for that name, so a white placeholder in
    front of the suit map hides the suit, and a live slot with no material
    (the skin) draws nothing. The largest albedo keeps the shared name.
    The next real map fills a mesh slot that still has no material.
    """
    if rank is None:
        return []
    notes: list[str] = []
    groups: dict[str, list] = {}
    for index, mat in enumerate(mdf.materialList):
        groups.setdefault(mat.materialName, []).append((index, mat))
    mesh_set = set(mesh_names)
    displaced: list[tuple[int, int, object]] = []
    for name, items in groups.items():
        if len(items) < 2 or name not in mesh_set:
            continue
        scored = []
        for index, mat in items:
            try:
                score = int(rank(mat) or 0)
            except OSError:
                score = 0
            scored.append((score, index, mat))
        best_score = max(item[0] for item in scored)
        if best_score <= 0:
            continue
        winner = min(
            (item for item in scored if item[0] == best_score),
            key=lambda item: item[1],
        )
        notes.append(f"{name} keeps {_albedo_key(winner[2]) or name}")
        for score, index, mat in scored:
            if mat is winner[2]:
                continue
            mat.materialName = f"__dup_{index}"
            displaced.append((score, index, mat))
    if not displaced:
        return []
    present = {mat.materialName for mat in mdf.materialList}
    used: list[str] = []
    unused: list[str] = []
    for name in mesh_names:
        if name in present or name in used or name in unused:
            continue
        if used_names is None or name in used_names:
            used.append(name)
        else:
            unused.append(name)
    displaced.sort(key=lambda item: (-item[0], item[1]))
    real = [item for item in displaced if item[0] > 0]
    rest = [item for item in displaced if item[0] <= 0]
    for hole in used:
        if not real:
            break
        _score, _index, mat = real.pop(0)
        key = _albedo_key(mat)
        mat.materialName = hole
        notes.append(f"{key or 'material'} -> {hole} (unbound mesh slot)")
    for hole, item in zip(unused, real + rest):
        item[2].materialName = hole
    return notes


def _reorder_same_names(mdf, mesh_names: list[str]) -> list[str] | None:
    """Move each material onto the mesh slot of its own name.

    The face file lists Eyelash, then Face. The mesh lists Face, then
    Eyelash. The hair shader has to stay named Eyelash and sit on the
    eyelash slot. Renaming the eyelash slot to Face drops the head.
    """
    mats = list(getattr(mdf, "materialList", []) or [])
    names = [mat.materialName for mat in mats]
    order = slot_remap(names, mesh_names)
    if order is None or order == list(range(len(order))):
        return None
    mdf.materialList = [mats[index] for index in order]
    return [
        f"{names[index]} moved to mesh slot {slot}"
        for slot, index in enumerate(order)
        if slot != index
    ]


def align_mdf_names_to_mesh(
    mdf,
    mesh_names: list[str],
    used_names: set[str] | None = None,
    albedo_rank=None,
    neck_bands: set[str] | None = None,
    face_counts: dict[str, int] | None = None,
) -> list[str]:
    """Rename MDF slots to the mesh names at the same index.

    Shaders and texture binds stay on the slot. Writer rebuilds hashes from
    the new names. A material file longer than the mesh drops the names the
    mesh does not use; adding materials checkerboards the whole mesh, so
    this never grows the list. If the two lists share names that already
    disagree about which slot they are on, the MDF name is the one the mesh
    looks up and this does not rename. A shared name that only labels an
    empty slot is not the outfit: a drawn slot keeps the repeated cloth
    map, and a stray cover or lamp map takes that cloth map. A body slot
    that already has the body map keeps it. A mesh slot that still has no
    material takes the name of an unused material.
    """
    if not mesh_names:
        return []
    mats = list(getattr(mdf, "materialList", []) or [])
    mdf_names = [mat.materialName for mat in mats]
    # A repeated name is classic index stacking. The last copy can sit on
    # the mesh slot and look "trustworthy", which would keep a small
    # placeholder and rename the real albedo away. Collapse by file size
    # instead.
    duplicated = len(mdf_names) != len(set(mdf_names))
    # The same names in a different order stay with their textures and move
    # to the mesh slot. Renaming that list by index put the hair shader on
    # the face. A longer file still has to rename a donor onto a hole
    # first: dropping first can delete the jacket material.
    if not duplicated and len(mats) == len(mesh_names):
        reordered = _reorder_same_names(mdf, list(mesh_names))
        if reordered is not None:
            return reordered
    if (
        not duplicated
        and len(mats) == len(mesh_names)
        and _index_pairing_is_trustworthy(mdf_names, list(mesh_names))
    ):
        notes: list[str] = []
        for mat, name in zip(mats, mesh_names):
            old = mat.materialName
            if old == name:
                continue
            mat.materialName = name
            notes.append(f"{old} -> {name} (match mesh slot)")
        return notes
    if (
        not duplicated
        and len(mats) == len(mesh_names)
        and _shared_names_only_label_empty_slots(
            mdf_names, list(mesh_names), used_names,
        )
    ):
        dressed = _give_drawn_slots_the_outfit(
            mdf, list(mesh_names), used_names, face_counts, albedo_rank,
        )
        if dressed is not None:
            return dressed
    if not duplicated:
        aligned = _index_rename_after_dropping_extras(mdf, list(mesh_names))
        if aligned is not None:
            return aligned
    notes = _assign_neck_bands(mdf, list(mesh_names), neck_bands or ())
    reordered = _reorder_same_names(mdf, list(mesh_names))
    if reordered:
        notes.extend(reordered)
    notes.extend(_claim_classic_index_for_missing_names(
        mdf, list(mesh_names), used_names,
    ))
    notes.extend(_collapse_duplicate_material_names(
        mdf, list(mesh_names), used_names, albedo_rank,
    ))
    notes.extend(_bind_unmatched_mesh_names(mdf, list(mesh_names), used_names))
    notes.extend(_cover_unnamed_placeholder(mdf, list(mesh_names)))
    notes.extend(_drop_materials_the_mesh_does_not_name(mdf, list(mesh_names)))
    return notes


def mesh_names_from_file(path: str, file_re_mesh) -> list[str]:
    return material_names(file_re_mesh.readREMesh(path))
