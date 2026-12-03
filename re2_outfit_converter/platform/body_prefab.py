"""Write the ray-tracing body prefab the game actually loads.

RTX ignores ``.pfb.16``. Elza, Military, and '98 ship a ``.pfb.17`` with
no chain, so a converted ``pl1004.chain.46`` never runs and the vest,
cardigan, and breasts stay still. Jacket's ``.pfb.17`` already names
``pl1000.chain``, which is why an in-place chain file is enough there.

A mod body prefab is usually a vanilla classic body prefab with in-place
string edits (mesh, material, chain). The matching ray-tracing prefab is
that same edit applied to the RT twin, so the offset table stays valid.
"""

from __future__ import annotations

import re
from pathlib import Path
from ..outfits import PAK_CHAIN_STEMS, Outfit
from ..paths import assets_dir, ensure_dir_ci, mesh_roots, parts_dir, resolve_ci

# Body chains the ray-tracing pak already has. A private chain such as
# pl1004.chain has to be in the mod or the prefab must not name it.
_PAK_CHAINS = PAK_CHAIN_STEMS
_TEMPLATE_DIR = "body_prefab"
_PART_TEMPLATE_DIR = "part_prefab"


def publish_rt_body_prefabs(staging: Path, report) -> None:
    """Add a ``.pfb.17`` next to a classic body prefab RTX would ignore.

    Ada copies in this kind of pack are Claire prefabs under ``pl2000``.
    The same twin covers them, so her body loads the mod mesh on ray tracing.
    """
    for pattern in ("pl1000_body_*.pfb.16", "pl2000_body_*.pfb.16"):
        _publish_derived_prefabs(
            staging, report, pattern, _TEMPLATE_DIR, "body",
            transplant=True,
        )


def publish_rt_part_prefabs(staging: Path, report) -> None:
    """Add a ``.pfb.17`` for a classic hair or face prefab RTX would ignore.

    The author's prefab names the mesh the addons replace. Without the
    ray-tracing twin, the pak prefab loads a different mesh and those
    addons never show. Ada's hair prefab is the Claire hair file under
    ``pl2000``; her face file is a different size and is left as shipped.
    """
    for pattern in ("pl1000_hair_*.pfb.16", "pl2000_hair_*.pfb.16"):
        _publish_derived_prefabs(
            staging, report, pattern, _PART_TEMPLATE_DIR, "hair",
        )
    _publish_derived_prefabs(
        staging, report, "pl1000_face_*.pfb.16", _PART_TEMPLATE_DIR, "face",
    )


def _publish_derived_prefabs(
    staging: Path,
    report,
    pattern: str,
    template_dir: str,
    label: str,
    *,
    transplant: bool = False,
) -> None:
    natives = staging / "natives"
    if not natives.is_dir():
        return
    pairs = _template_pairs(template_dir)
    if not pairs:
        return
    shipped = _chain_stems(natives)
    for prefab in natives.rglob(pattern):
        if not prefab.is_file():
            continue
        dest = prefab.with_name(prefab.name.split(".", 1)[0] + ".pfb.17")
        if dest.is_file():
            continue
        try:
            mod = prefab.read_bytes()
        except OSError as exc:
            report.warnings.append(f"{prefab.name}: {exc}")
            continue
        derived = _derive(mod, pairs)
        if derived is None and transplant:
            derived = _transplant_custom_chain(mod, prefab.name)
        if derived is None:
            if _custom_chains(mod):
                report.warnings.append(
                    f"{prefab.name}: {label} chain was not attached to a ray "
                    "tracing prefab, so those parts stay on the vanilla rig."
                )
            continue
        missing = [
            stem for stem in _custom_chains(derived)
            if stem not in shipped
        ]
        if missing:
            derived = _point_missing_chain_at_shipped(derived, missing, natives)
            missing = [
                stem for stem in _custom_chains(derived)
                if stem not in shipped
            ]
        if missing:
            report.warnings.append(
                f"{prefab.name}: ray tracing prefab was not written because "
                f"{', '.join(missing)} is not in the mod."
            )
            continue
        removed = _removed_mesh_still_named(derived, staging, report)
        if removed:
            report.warnings.append(
                f"{prefab.name}: ray tracing prefab was not written because "
                f"{removed} is not in the mod."
            )
            continue
        dest.write_bytes(derived)
        chains = ", ".join(sorted(_chain_stems_in(derived)))
        loaded = chains or "the mod mesh"
        report.warnings.append(
            f"{prefab.name}: ray tracing {label} prefab loads {loaded}."
        )


def _template_pairs(folder_name: str = _TEMPLATE_DIR) -> list[tuple[bytes, bytes]]:
    folder = assets_dir() / folder_name
    if not folder.is_dir():
        return []
    pairs: list[tuple[bytes, bytes]] = []
    for classic in sorted(folder.glob("*.pfb.16")):
        rt = classic.with_name(classic.name.replace(".pfb.16", ".pfb.17"))
        if rt.is_file():
            pairs.append((classic.read_bytes(), rt.read_bytes()))
    return pairs


def publish_classic_body_prefabs(staging: Path, report) -> None:
    """Write a ``.pfb.16`` from a ray-tracing body prefab that matches a template.

    Classic ignores ``.pfb.17``. The derive runs in reverse: the ray-tracing
    template is the source and the classic twin receives the same edits.
    """
    natives = staging / "natives"
    if not natives.is_dir():
        return
    pairs = [(rt, classic) for classic, rt in _template_pairs()]
    if not pairs:
        return
    for prefab in natives.rglob("pl1000_body_*.pfb.17"):
        if not prefab.is_file():
            continue
        dest = prefab.with_name(prefab.name.split(".", 1)[0] + ".pfb.16")
        if dest.is_file():
            continue
        try:
            mod = prefab.read_bytes()
        except OSError as exc:
            report.warnings.append(f"{prefab.name}: {exc}")
            continue
        derived = _derive(mod, pairs)
        if derived is None:
            continue
        dest.write_bytes(derived)
        chains = ", ".join(sorted(_chain_stems_in(derived))) or "its chain"
        report.warnings.append(
            f"{prefab.name}: classic body prefab loads {chains}."
        )


def _derive(mod: bytes, pairs: list[tuple[bytes, bytes]]) -> bytes | None:
    found: list[tuple[int, int, int, bytes]] = []
    for template, twin in pairs:
        parsed = _edits(template, mod)
        if parsed is None:
            continue
        edits, zeros, dwords = parsed
        if not edits and not zeros and not dwords:
            continue
        applied = _apply(twin, edits, zeros, dwords)
        if applied is None:
            continue
        found.append((len(edits), len(zeros), len(dwords), applied))
    if not found:
        return None
    found.sort(key=lambda item: item[:3])
    best = found[0]
    tied = [item for item in found if item[:3] == best[:3]]
    if len({item[3] for item in tied}) > 1:
        return None
    return best[3]


def _edits(
    template: bytes, mod: bytes,
) -> tuple[list[tuple[str, str]], list[bytes], list[tuple[int, bytes, bytes]]] | None:
    """In-place string swaps, cleared dwords, and other dword edits."""
    if len(template) != len(mod):
        return None
    covered = bytearray(len(template))
    edits: list[tuple[str, str]] = []
    i = 0
    while i + 1 < len(template):
        slot = _wstring_at(template, i)
        if slot is None:
            i += 2
            continue
        text, end = slot
        covered[i:end] = b"\x01" * (end - i)
        if template[i:end] != mod[i:end]:
            parsed = _wstring_at(mod, i)
            if parsed is None:
                return None
            new_text, new_end = parsed
            if new_end > end or len(new_text) > len(text):
                return None
            if mod[new_end:end] != b"\x00" * (end - new_end):
                return None
            edits.append((text, new_text))
        i = end if end % 2 == 0 else end + 1
    zeros: list[bytes] = []
    dwords: list[tuple[int, bytes, bytes]] = []
    i = 0
    while i < len(template):
        if template[i] == mod[i] or covered[i]:
            i += 1
            continue
        if (
            i % 4 == 0
            and i + 4 <= len(template)
            and not any(covered[i:i + 4])
        ):
            old = bytes(template[i:i + 4])
            new = bytes(mod[i:i + 4])
            if new == b"\x00\x00\x00\x00":
                zeros.append(old)
            else:
                dwords.append((i, old, new))
            i += 4
            continue
        return None
    return edits, zeros, dwords


def _apply(
    rt: bytes,
    edits: list[tuple[str, str]],
    zeros: list[bytes],
    dwords: list[tuple[int, bytes, bytes]],
) -> bytes | None:
    data = bytearray(rt)
    by_old: dict[str, str] = {}
    for old, new in edits:
        if old in by_old and by_old[old] != new:
            return None
        by_old[old] = new
    ordered = sorted(by_old.items(), key=lambda pair: len(pair[0]), reverse=True)
    for old, new in ordered:
        old_b = old.encode("utf-16le") + b"\x00\x00"
        if old_b not in data:
            return None
        new_b = (new.encode("utf-16le") + b"\x00\x00").ljust(len(old_b), b"\x00")
        if len(new_b) != len(old_b):
            return None
        data = bytearray(bytes(data).replace(old_b, new_b))
    for dword in zeros:
        start = 0
        hits: list[int] = []
        while True:
            idx = data.find(dword, start)
            if idx < 0:
                break
            hits.append(idx)
            start = idx + 1
        if len(hits) == 1:
            at = hits[0]
            data[at:at + 4] = b"\x00\x00\x00\x00"
    for offset, old, new in dwords:
        if offset + 4 > len(data):
            continue
        if bytes(data[offset:offset + 4]) != old:
            continue
        data[offset:offset + 4] = new
    return bytes(data)


def _wstring_at(data: bytes, pos: int) -> tuple[str, int] | None:
    if pos % 2 or pos + 5 >= len(data):
        return None
    if data[pos + 1] != 0 or not (32 <= data[pos] < 127):
        return None
    chars: list[str] = []
    j = pos
    while j + 1 < len(data) and data[j + 1] == 0 and 32 <= data[j] < 127:
        chars.append(chr(data[j]))
        j += 2
    if len(chars) < 2 or j + 1 >= len(data) or data[j] != 0 or data[j + 1] != 0:
        return None
    return "".join(chars), j + 2


def _transplant_custom_chain(classic: bytes, prefab_name: str) -> bytes | None:
    """Put a private chain on the slot prefab when the classic file matches no twin.

    Elza and Military ship no chain, so a vest or jacket sim never starts and
    the pak chain (Noir's necktie, on that slot) freezes the outfit change.
    The mesh, material, and chain paths are copied only when each one is the
    same length as the chain-bearing template. A shorter name would move the
    next field and the game would throw the prefab out. The template joint
    file stays: classic ships ``.jcns.11`` and ray tracing reads ``.jcns.19``.
    Pointing the costume at the classic file freezes the outfit change.
    """
    if not _custom_chains(classic):
        return None
    template = _chain_template(prefab_name, classic)
    if template is None:
        return None
    data = template
    mesh_old = _player_resource(template, ".mesh")
    mesh_new = _player_resource(classic, ".mesh")
    chain_old = _player_resource(template, ".chain")
    chain_new = _player_resource(classic, ".chain")
    if not mesh_old or not mesh_new or not chain_old or not chain_new:
        return None
    if len(mesh_old) != len(mesh_new) or len(chain_old) != len(chain_new):
        return None
    data = _replace_u16(data, mesh_old, mesh_new)
    data = _replace_u16(data, chain_old, chain_new)
    old = _player_resource(template, ".mdf2")
    new = _player_resource(classic, ".mdf2")
    if old and new and len(old) == len(new):
        data = _replace_u16(data, old, new)
    for old, new in _same_suffix_material_pairs(template, classic):
        data = _replace_u16(data, old, new)
    if data == template:
        return None
    return data


def _same_suffix_material_pairs(
    template: bytes, classic: bytes,
) -> list[tuple[str, str]]:
    """Pair ``plXXXX_*_Mat`` names that share the suffix and the length.

    ``pl1005_Body_Mat`` matches ``pl5300_Body_Mat``. ``Body02`` does not
    match ``Body2``. A shorter name would move the next field.
    """
    classic_by_suffix: dict[str, str] = {}
    for name in _prefab_mat_names(classic):
        _id, _, suffix = name.partition("_")
        if suffix:
            classic_by_suffix.setdefault(suffix, name)
    pairs: list[tuple[str, str]] = []
    used: set[str] = set()
    for name in sorted(_prefab_mat_names(template), key=len, reverse=True):
        _id, _, suffix = name.partition("_")
        new = classic_by_suffix.get(suffix)
        if not suffix or suffix in used or new is None:
            continue
        if len(name) != len(new) or name == new:
            continue
        pairs.append((name, new))
        used.add(suffix)
    return pairs


def _chain_template(prefab_name: str, classic: bytes | None = None) -> bytes | None:
    """A chain-bearing ray-tracing body whose materials fit this prefab.

    Elza and Military ship no chain, so they borrow one. Noir is the
    fallback. A body that names ``Skin`` takes a template that also names
    ``Skin`` when the mesh path is the same length, so those parts are not
    left on Noir's material list.
    """
    folder = assets_dir() / _TEMPLATE_DIR
    if not folder.is_dir():
        return None
    token = _template_slot_token(prefab_name)
    mesh_new = _player_resource(classic, ".mesh") if classic else None
    chain_new = _player_resource(classic, ".chain") if classic else None
    viable: list[tuple[int, bool, bool, str, bytes]] = []
    for path in sorted(folder.glob("pl1000_body_*.pfb.17")):
        data = path.read_bytes()
        if not _chain_stems_in(data):
            continue
        slot = _template_slot_token(path.name)
        if len(slot) != len(token):
            continue
        mesh_old = _player_resource(data, ".mesh")
        chain_old = _player_resource(data, ".chain")
        if not mesh_old or not chain_old:
            continue
        if mesh_new and len(mesh_old) != len(mesh_new):
            continue
        if chain_new and len(chain_old) != len(chain_new):
            continue
        score = _suffix_overlap(data, classic) if classic else 0
        viable.append((score, slot == token, slot == "costume_a", slot, data))
    if not viable:
        return None
    score, _own, _noir, slot, data = max(viable)
    if slot != token:
        renamed = _replace_u16(
            data, f"pl1000_body_{slot}", f"pl1000_body_{token}",
        )
        if renamed is None:
            return None
        data = renamed
    return data


def _suffix_overlap(template: bytes, classic: bytes) -> int:
    """How many material suffixes can move without changing their length."""
    classic_by_suffix: dict[str, list[str]] = {}
    for name in _prefab_mat_names(classic):
        _id, _, suffix = name.partition("_")
        if suffix:
            classic_by_suffix.setdefault(suffix, []).append(name)
    count = 0
    used: set[str] = set()
    for name in _prefab_mat_names(template):
        _id, _, suffix = name.partition("_")
        if not suffix or suffix in used:
            continue
        if any(len(other) == len(name) for other in classic_by_suffix.get(suffix, ())):
            used.add(suffix)
            count += 1
    return count


def _player_resource(data: bytes, suffix: str) -> str | None:
    needle = "SectionRoot/Character/Player/"
    i = 0
    while i + 1 < len(data):
        slot = _wstring_at(data, i)
        if slot is None:
            i += 2
            continue
        text, end = slot
        if text.startswith(needle) and text.endswith(suffix):
            return text
        i = end if end % 2 == 0 else end + 1
    return None


def _chain_stems(natives: Path) -> set[str]:
    found: set[str] = set()
    for path in natives.rglob("*"):
        if not path.is_file():
            continue
        low = path.name.lower()
        if ".chain." not in low:
            continue
        found.add(low.split(".chain.", 1)[0] + ".chain")
    return found


def _chain_stems_in(data: bytes) -> set[str]:
    stems: set[str] = set()
    i = 0
    while i + 1 < len(data):
        slot = _wstring_at(data, i)
        if slot is None:
            i += 2
            continue
        text, end = slot
        if text.lower().endswith(".chain"):
            stems.add(text.replace("\\", "/").rsplit("/", 1)[-1].lower())
        i = end if end % 2 == 0 else end + 1
    return stems


def _custom_chains(data: bytes) -> list[str]:
    return sorted(stem for stem in _chain_stems_in(data) if stem not in _PAK_CHAINS)


def _shipped_private_chain(natives: Path) -> tuple[str, str] | None:
    """The one private chain, as ``(pl1688.chain, pl1000/pl1688.chain)``."""
    found: set[tuple[str, str]] = set()
    for path in natives.rglob("*"):
        if not path.is_file():
            continue
        low = path.name.lower()
        if ".chain." not in low:
            continue
        stem = low.split(".chain.", 1)[0] + ".chain"
        if stem in _PAK_CHAINS:
            continue
        parts = [part.lower() for part in path.parts]
        try:
            at = parts.index("player")
        except ValueError:
            continue
        rel = "/".join([*parts[at + 1:-1], stem])
        found.add((stem, rel))
    if len(found) != 1:
        return None
    return found.pop()


def _point_missing_chain_at_shipped(
    data: bytes, missing: list[str], natives: Path,
) -> bytes:
    """Aim a prefab at the chain file the mod shipped.

    A ported costume can name ``pl2000/pl2000.chain`` while the file on
    disk is ``pl1000/pl1688.chain``. Leaving that path makes ray tracing
    drop the prefab, so the pak outfit draws. The folder and the file
    name move together, and only when that slice is the same length.
    """
    if len(missing) != 1:
        return data
    shipped = _shipped_private_chain(natives)
    if shipped is None:
        return data
    _stem, rel = shipped
    old = missing[0]
    updated = data
    i = 0
    while i + 1 < len(data):
        slot = _wstring_at(data, i)
        if slot is None:
            i += 2
            continue
        text, end = slot
        norm = text.replace("\\", "/")
        low = norm.lower()
        marker = "/" + old
        if low.endswith(marker):
            slash = low.rfind("/", 0, len(low) - len(marker))
            if slash >= 0:
                tail = norm[slash + 1:]
                if len(tail) == len(rel) and tail.lower() != rel:
                    updated = _replace_u16(updated, tail, rel)
        i = end if end % 2 == 0 else end + 1
    return updated


_MAT_NAME_RE = re.compile(r"pl[0-9]{4}_[A-Za-z0-9_]+_Mat")
# Primary slot of each Claire outfit. Jacket stays on the default prefab:
# costume_1 points at the alternate mdf, which is not what draws the mesh.
_SOURCE_BODY_TEMPLATE = {
    "jacket": "pl1000_body_default.pfb.17",
    "tanktop": "pl1000_body_costume_3.pfb.17",
    "classic_jacket": "pl1000_body_costume_5.pfb.17",
    "classic_tanktop": "pl1000_body_costume_8.pfb.17",
    "noir": "pl1000_body_costume_a.pfb.17",
    "military": "pl1000_body_costume_b.pfb.17",
    "elza": "pl1000_body_costume_c.pfb.17",
}


def point_body_prefab_at_shipped_mesh(
    staging: Path,
    report,
    body_id: str,
    slot: str,
) -> None:
    """Point a body prefab at the mesh this mod actually shipped.

    Renaming ``costume_8`` to ``costume_b`` does not change the path inside
    the file. The ray-tracing twin then still loads the vanilla mesh, and
    the converted body never draws. A prefab that already names a mesh in
    the mod is left as written. The body id is the same length on every
    Claire slot, so the character count in front of each name stays put.

    Classic ``.pfb.16`` is left alone. Rewriting its mesh path and material
    names is what hides the body on a classic slot change.
    """
    if len(body_id) != 6 or not _body_mesh_present(staging, body_id):
        return
    natives = staging / "natives"
    if not natives.is_dir():
        return
    for path in natives.rglob(f"pl1000_body_{slot}.pfb.17"):
        if not path.is_file():
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        named = _prefab_body_mesh_id(data)
        if (
            named is None
            or named.lower() == body_id.lower()
            or len(named) != len(body_id)
            or _body_mesh_present(staging, named)
        ):
            continue
        token = _prefab_body_slot_token(data) or slot
        updated = _retarget_source_body(
            data, named, body_id, token, slot, staging,
        )
        updated = _start_the_chain_this_mesh_uses(
            updated, staging, body_id, slot,
        )
        updated = _prefab_that_matches_the_body(updated, staging, body_id, slot)
        if updated == data:
            continue
        path.write_bytes(updated)
        chains = ", ".join(sorted(_chain_stems_in(updated))) or "no chain"
        report.warnings.append(
            f"{path.name}: ray tracing body prefab loads "
            f"pl1000/{body_id}/{body_id}.mesh and {chains}."
        )


def _prefab_body_mesh_id(data: bytes) -> str | None:
    """Body id in ``pl1000/<id>/<id>.mesh``, when the prefab names one."""
    i = 0
    while i + 1 < len(data):
        slot = _wstring_at(data, i)
        if slot is None:
            i += 2
            continue
        text, end = slot
        parts = text.replace("\\", "/").split("/")
        stem = parts[-1].split(".", 1)[0] if parts else ""
        if (
            len(parts) >= 3
            and parts[-1].lower().endswith(".mesh")
            and parts[-2].lower() == stem.lower()
            and parts[-3].lower() == "pl1000"
            and len(parts[-2]) == 6
        ):
            return parts[-2]
        i = end if end % 2 == 0 else end + 1
    return None


def _prefab_body_slot_token(data: bytes) -> str | None:
    i = 0
    while i + 1 < len(data):
        slot = _wstring_at(data, i)
        if slot is None:
            i += 2
            continue
        text, end = slot
        if text.startswith("pl1000_body_"):
            return text[len("pl1000_body_"):]
        i = end if end % 2 == 0 else end + 1
    return None



def publish_rt_slot_body_prefab(
    staging: Path,
    report,
    source: Outfit,
    body_id: str,
    slot: str,
) -> None:
    """Write the target slot's ``.pfb.17`` from the source outfit's prefab.

    A mesh-only ray-tracing mod ships no body prefab, so the pak file for
    the destination slot draws. That file names the destination materials
    and chain. The body does not draw, and the swap freezes. The prefab
    written here is the source outfit's, with the body id retargeted, so
    the mesh path and the chain stay a pair. Material names keep the
    source spelling. A shorter name shifts the next field and the game
    throws the file out.
    """
    if source.character != "claire" or len(body_id) != 6 or len(source.body_id) != 6:
        return
    natives = staging / "natives"
    if not natives.is_dir() or not _body_mesh_present(staging, body_id):
        return
    existing = [
        path for path in natives.rglob(f"pl1000_body_{slot}.pfb.17")
        if path.is_file()
    ]
    # The source template always names <body>/<body>.mesh. A mod that
    # shipped the body as pl1000.mesh inside the costume folder already
    # has a prefab pointing at that file. Replacing it makes the game
    # miss the mesh and draw the vanilla outfit.
    if _prefab_names_mesh_on_disk(existing, staging):
        return
    if _prefab_keeps_shipped_chain(existing, staging):
        return
    template_path = _source_body_template(source)
    if template_path is None:
        return
    data = _retarget_source_body(
        template_path.read_bytes(),
        source.body_id,
        body_id,
        _template_slot_token(template_path.name),
        slot,
        staging,
    )
    data = _start_the_chain_this_mesh_uses(data, staging, body_id, slot)
    data = _prefab_that_matches_the_body(data, staging, body_id, slot)
    if existing and all(path.read_bytes() == data for path in existing):
        return
    missing = [
        stem for stem in _chain_stems_in(data)
        if stem not in _PAK_CHAINS and not _chain_on_disk(staging, stem)
    ]
    if missing:
        report.warnings.append(
            f"pl1000_body_{slot}.pfb.17: ray tracing body prefab was not "
            f"written because {', '.join(missing)} is not in the mod."
        )
        return
    if existing:
        for path in existing:
            path.write_bytes(data)
        dest_name = existing[0].name
    else:
        dest_dir = ensure_dir_ci(staging, parts_dir())
        dest = dest_dir / f"pl1000_body_{slot}.pfb.17"
        dest.write_bytes(data)
        dest_name = dest.name
    chains = ", ".join(sorted(_chain_stems_in(data))) or "no chain"
    report.warnings.append(
        f"{dest_name}: ray tracing body prefab loads "
        f"pl1000/{body_id}/{body_id}.mesh and {chains}."
    )


def publish_rt_jacket_body_prefab(
    staging: Path,
    report,
    body_id: str,
    slot: str,
) -> None:
    """Write a jacket-shaped ``.pfb.17`` for this slot.

    Kept for callers that already know the mesh is a jacket. Slot changes
    go through :func:`publish_rt_slot_body_prefab`.
    """
    from ..outfits import CLAIRE_OUTFIT_BY_KEY

    publish_rt_slot_body_prefab(
        staging, report, CLAIRE_OUTFIT_BY_KEY["jacket"], body_id, slot,
    )


def _prefab_names_mesh_on_disk(paths: list[Path], staging: Path) -> bool:
    """True when a prefab already names a player mesh file in this mod."""
    for path in paths:
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if _player_mesh_on_disk(data, staging):
            return True
    return False


def _removed_mesh_still_named(data: bytes, staging: Path, report) -> str | None:
    """A mesh the convert deleted, if this prefab still names it.

    Blender can fail one file and the source is removed. The classic prefab
    still names that mesh. Writing the ray-tracing twin then asks the game
    for a file that is gone: the part does not draw, and the outfit switch
    freezes. A convert that did not delete the mesh is left to the existing
    publish path.
    """
    notes = " ".join(
        str(item) for item in (
            *getattr(report, "failed_ops", ()),
            *getattr(report, "removed_ops", ()),
        )
    ).lower()
    if ".mesh" not in notes:
        return None
    i = 0
    while i + 1 < len(data):
        slot = _wstring_at(data, i)
        if slot is None:
            i += 2
            continue
        text, end = slot
        parts = text.replace("\\", "/").split("/")
        base = parts[-1] if parts else ""
        if (
            len(parts) >= 3
            and base.lower().endswith(".mesh")
            and parts[-3].lower() == "pl1000"
        ):
            token = base.lower()
            stem = base.split(".", 1)[0]
            if token in notes and not _mesh_stem_present(
                staging, parts[-2], stem,
            ):
                return token
        i = end if end % 2 == 0 else end + 1
    return None


def _player_mesh_on_disk(data: bytes, staging: Path) -> bool:
    i = 0
    while i + 1 < len(data):
        slot = _wstring_at(data, i)
        if slot is None:
            i += 2
            continue
        text, end = slot
        parts = text.replace("\\", "/").split("/")
        base = parts[-1] if parts else ""
        if (
            len(parts) >= 3
            and base.lower().endswith(".mesh")
            and parts[-3].lower() == "pl1000"
            and _mesh_stem_present(staging, parts[-2], base.split(".", 1)[0])
        ):
            return True
        i = end if end % 2 == 0 else end + 1
    return False


def _mesh_stem_present(staging: Path, folder_id: str, stem: str) -> bool:
    prefix = stem.lower() + ".mesh"
    for root in mesh_roots():
        folder = resolve_ci(staging, f"{root}/{folder_id}")
        if folder is None:
            continue
        for path in folder.iterdir():
            if path.is_file() and path.name.lower().startswith(prefix):
                return True
    return False


def _prefab_keeps_shipped_chain(paths: list[Path], staging: Path) -> bool:
    """True when this slot's prefab already names a private chain in the mod.

    The source-outfit template has no chain on Elza and Military. Writing it
    over a transplanted prefab drops ``pl5300.chain`` and the cloth sim stops.
    """
    for path in paths:
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if any(_chain_on_disk(staging, stem) for stem in _custom_chains(data)):
            return True
    return False


def _slot_body_template(slot: str) -> bytes | None:
    name = (
        "pl1000_body_default.pfb.17"
        if slot in ("", "default")
        else f"pl1000_body_{slot}.pfb.17"
    )
    path = assets_dir() / _TEMPLATE_DIR / name
    if not path.is_file():
        return None
    return path.read_bytes()


def _mdf_material_names(staging: Path, body_id: str) -> set[str]:
    natives = staging / "natives"
    if not natives.is_dir():
        return set()
    prefix = body_id.lower() + ".mdf2."
    found: set[str] = set()
    for path in natives.rglob("*"):
        if not path.is_file() or not path.name.lower().startswith(prefix):
            continue
        try:
            found |= _prefab_mat_names(path.read_bytes())
        except OSError:
            continue
    return found


# Bone names that only one pak chain drives. The chain file lists the
# last link; the mesh lists every link, so the shared prefix is enough.
_MESH_CHAIN_MARKERS = (
    ("necklaceChain_", "pl1000.chain"),
    ("neckTie_", "pl1005.chain"),
)


def _chain_the_mesh_uses(staging: Path, body_id: str) -> str | None:
    """Pak chain whose bones are in this body mesh, if there is one."""
    for root in mesh_roots():
        folder = resolve_ci(staging, f"{root}/{body_id}")
        if folder is None:
            continue
        for path in folder.iterdir():
            if not path.is_file() or ".mesh" not in path.name.lower():
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            for marker, stem in _MESH_CHAIN_MARKERS:
                if marker.encode("ascii") in data or marker.encode("utf-16le") in data:
                    return stem
    return None


def _template_naming_chain(stem: str, staging: Path, body_id: str) -> bytes | None:
    """Chain-bearing body prefab that shares the most material names."""
    folder = assets_dir() / _TEMPLATE_DIR
    if not folder.is_dir():
        return None
    shipped = {_mat_suffix(name) for name in _mdf_material_names(staging, body_id)}
    best: tuple[int, str, bytes] | None = None
    for path in sorted(folder.glob("pl1000_body_*.pfb.17")):
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if stem not in _chain_stems_in(data):
            continue
        have = {_mat_suffix(name) for name in _prefab_mat_names(data)}
        score = len(shipped & have) if shipped else 0
        rank = (score, path.name)
        if best is None or rank > (best[0], best[1]):
            best = (score, path.name, data)
    return None if best is None else best[2]


def _mat_suffix(name: str) -> str:
    return name.split("_", 1)[1] if "_" in name else name


def _start_the_chain_this_mesh_uses(
    data: bytes, staging: Path, body_id: str, slot: str,
) -> bytes:
    """Give a necklace mesh the jacket chain when this prefab has none.

    Noir's prefab always names a chain. The military prefab does not.
    Writing that file onto Noir leaves the necklace undriven and the body
    never spawns; switching to the slot freezes. The military slot drops
    the jacket chain again afterwards, because starting it there freezes.
    """
    needed = _chain_the_mesh_uses(staging, body_id)
    if not needed or needed in _chain_stems_in(data):
        return data
    template = _template_naming_chain(needed, staging, body_id)
    if template is None:
        return data
    named = _prefab_body_mesh_id(template)
    if not named or len(named) != len(body_id):
        return data
    token = _prefab_body_slot_token(template) or slot
    return _retarget_source_body(
        template, named, body_id, token, slot, staging,
    )


def _prefab_that_matches_the_body(
    candidate: bytes, staging: Path, body_id: str, slot: str,
) -> bytes:
    """Keep the slot prefab when the shipped body is that outfit.

    A vanilla tank prefab pasted onto Military still lists the tank parts
    and starts ``pl1000.chain``. This mesh is the military body, so those
    names are not in its material file. Loading the jacket chain there
    freezes the outfit change. The slot's own prefab already names this
    mesh and does not start that chain.
    """
    shipped = _mdf_material_names(staging, body_id)
    if not shipped:
        return candidate
    template = _slot_body_template(slot)
    if template is None or template == candidate:
        return candidate
    if (_prefab_body_mesh_id(template) or "").lower() != body_id.lower():
        return candidate
    candidate_names = _prefab_mat_names(candidate)
    template_names = _prefab_mat_names(template)
    if not candidate_names or not template_names:
        return candidate
    if template_names - shipped:
        return candidate
    if not (candidate_names - shipped):
        return candidate
    if len(template_names & shipped) < len(candidate_names & shipped):
        return candidate
    return template


def _prefab_mat_names(data: bytes) -> set[str]:
    found: set[str] = set()
    i = 0
    while i + 1 < len(data):
        slot = _wstring_at(data, i)
        if slot is None:
            i += 2
            continue
        text, end = slot
        if _MAT_NAME_RE.fullmatch(text):
            found.add(text)
        i = end if end % 2 == 0 else end + 1
    return found


def _body_mesh_present(staging: Path, body_id: str) -> bool:
    for root in mesh_roots():
        folder = resolve_ci(staging, f"{root}/{body_id}")
        if folder is None:
            continue
        for path in folder.iterdir():
            if path.is_file() and ".mesh" in path.name.lower():
                return True
    return False


def _source_body_template(source: Outfit) -> Path | None:
    name = _SOURCE_BODY_TEMPLATE.get(source.key)
    if name is None:
        return None
    path = assets_dir() / _TEMPLATE_DIR / name
    if not path.is_file():
        return None
    return path


def _template_slot_token(filename: str) -> str:
    stem = filename.split(".pfb.", 1)[0]
    return stem[len("pl1000_body_"):]


def _chain_on_disk(staging: Path, stem: str) -> bool:
    natives = staging / "natives"
    if not natives.is_dir():
        return False
    low = stem.lower()
    prefix = low + "."
    for path in natives.rglob("*"):
        if not path.is_file():
            continue
        name = path.name.lower()
        if name == low:
            return True
        rest = name[len(prefix):] if name.startswith(prefix) else ""
        if rest.isdigit():
            return True
    return False


def _retarget_source_body(
    data: bytes,
    src_id: str,
    body_id: str,
    token: str,
    slot: str,
    staging: Path,
) -> bytes:
    """Point the source prefab at ``body_id``.

    A pak chain stays put when the mod did not ship a replacement. A
    replacement that moved with the body id is the chain this mesh runs.

    The mesh lives in ``pl1000/<body>/<body>.mesh``. Replacing only the
    filename leaves the folder as the source id and the body does not load.
    Material names change by the body id only. The character count in front
    of each name has to stay, because the next field starts immediately
    after that many wide characters.
    """
    if src_id != body_id:
        data = _replace_u16(
            data,
            f"pl1000/{src_id}/{src_id}.mesh",
            f"pl1000/{body_id}/{body_id}.mesh",
        )
        data = _replace_u16(
            data,
            f"pl1000/{src_id}/{src_id}.mdf2",
            f"pl1000/{body_id}/{body_id}.mdf2",
        )
        for variant in ("01", "02"):
            data = _replace_u16(
                data,
                f"pl1000/{src_id}/{src_id}_{variant}/{src_id}_{variant}.mdf2",
                f"pl1000/{body_id}/{src_id}_{variant}/{body_id}_{variant}.mdf2",
            )
        names = sorted(
            (name for name in _prefab_mat_names(data) if name.startswith(src_id + "_")),
            key=len,
            reverse=True,
        )
        for name in names:
            data = _replace_u16(data, name, body_id + name[len(src_id):])
        data = _retarget_shipped_chains(data, src_id, body_id, staging)
    if token != slot and len(token) == len(slot):
        data = _replace_u16(data, f"pl1000_body_{token}", f"pl1000_body_{slot}")
    return data


def _retarget_shipped_chains(
    data: bytes, src_id: str, body_id: str, staging: Path,
) -> bytes:
    """Point the prefab at the chain file this mod shipped for the new id.

    Noir's prefab names ``pl1005.chain``, which the pak also has. The disco
    suit replaces that file, and a Military convert renames it to
    ``pl1006.chain``. Leaving the pak name starts Noir's necktie on a mesh
    that does not have one, and the body does not spawn. A pak name stays
    only when the mod did not ship the renamed file.
    """
    src = src_id.lower()
    for stem in sorted(_chain_stems_in(data), key=len, reverse=True):
        if not stem.startswith(src + "."):
            continue
        new_stem = body_id + stem[len(src):]
        if new_stem == stem or not _chain_on_disk(staging, new_stem):
            continue
        data = _replace_u16(data, stem, new_stem)
    return data


def _replace_u16(data: bytes, old: str, new: str) -> bytes:
    if len(old) != len(new) or old == new:
        return data
    return data.replace(old.encode("utf-16le"), new.encode("utf-16le"))
