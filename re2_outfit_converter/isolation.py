"""Face/hair private IDs and shared texture isolation."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .analyzer import AnalysisResult
from .character import CLAIRE_PROFILE, CharacterProfile
from .paths import engine_dir, engine_path, mesh_roots, resolve_ci
from .outfits import (
    CLAIRE_FACE_IDS,
    CLAIRE_OUTFIT_BY_BODY_ID,
    CLAIRE_SHARED_IDS,
    EXCLUSIVE_PART_IDS,
    LEON_FACE_IDS,
    LEON_OUTFIT_BY_BODY_ID,
    LEON_SHARED_IDS,
    PAK_CHAIN_STEMS,
    RESERVED_MESH_IDS,
    Outfit,
    patchable,
)
from .reports import ConversionError, ConversionReport


_DISABLED_HAIR_DIR_RE = re.compile(r"^_+(pl[0-9]\d{3})$", re.IGNORECASE)


def promote_disabled_hair_folders(
    staging: Path,
    profile: CharacterProfile | None,
    report: ConversionReport,
) -> None:
    """Drop a leading ``_`` on a hair folder the author disabled.

    CR-AW stores the outfit's hair as ``_pl1070`` so it does not replace
    vanilla ``pl1070`` for every other costume. The mesh is still the
    mod's hair. Isolation can only see ``pl1070``.
    """
    if profile is None:
        profile = CLAIRE_PROFILE
    hair_ids = {mid.lower() for mid in profile.hair_mesh_ids}
    for root in mesh_roots(profile):
        root_dir = resolve_ci(staging, root)
        if root_dir is None:
            continue
        for entry in list(root_dir.iterdir()):
            if not entry.is_dir():
                continue
            match = _DISABLED_HAIR_DIR_RE.match(entry.name)
            if match is None:
                continue
            hair_id = match.group(1).lower()
            if hair_id not in hair_ids:
                continue
            if resolve_ci(staging, f"{root}/{hair_id}") is not None:
                report.warnings.append(
                    f"left {entry.name} alone ({hair_id} already exists)"
                )
                continue
            dest = entry.with_name(hair_id)
            entry.rename(dest)
            report.rename_ops.append(
                f"enabled disabled hair folder {entry.name}/  ->  {hair_id}/"
            )


def _isolated_folder_has_mesh(
    staging: Path,
    folder_id: str,
    profile: CharacterProfile | None,
) -> bool:
    """True when the isolated hair folder shipped a .mesh file."""
    for root in mesh_roots(profile):
        folder = resolve_ci(staging, f"{root}/{folder_id}")
        if folder is None or not folder.is_dir():
            continue
        for path in folder.iterdir():
            if path.is_file() and ".mesh" in path.name.lower():
                return True
    return False


def staging_mesh_ids(
    staging: Path,
    profile: CharacterProfile | None = None,
) -> set[str]:
    """Collect plXXXX folder/file stems present under mesh roots."""
    found: set[str] = set()
    for root in mesh_roots(profile):
        root_dir = resolve_ci(staging, root)
        if root_dir is None:
            continue
        for entry in root_dir.iterdir():
            m = re.match(r"(pl[0-9]\d{3})", entry.name, re.IGNORECASE)
            if m:
                found.add(m.group(1).lower())
    return found
def allocate_private_ids(seed: str, reserved: set[str]) -> tuple[str, str]:
    """Stable digit-only private face/hair IDs in pl1800–pl1899."""
    digest = hashlib.sha1(seed.encode("utf-8", errors="replace")).hexdigest()
    start = int(digest[:8], 16) % 100
    face_id: str | None = None
    for offset in range(100):
        cand = f"pl{1800 + ((start + offset) % 100)}"
        if cand not in reserved:
            face_id = cand
            reserved.add(cand)
            break
    if face_id is None:
        raise ConversionError(
            "Could not allocate a free private face mesh ID (pl1800–pl1899).")

    hair_id: str | None = None
    hair_start = (int(digest[8:16], 16) % 100)
    for offset in range(100):
        cand = f"pl{1800 + ((hair_start + offset) % 100)}"
        if cand not in reserved:
            hair_id = cand
            reserved.add(cand)
            break
    if hair_id is None:
        raise ConversionError(
            "Could not allocate a free private hair mesh ID (pl1800–pl1899).")
    return face_id, hair_id


def allocate_extra_private_id(
    seed: str, reserved: set[str], purpose: str,
) -> str:
    """Allocate another pl18xx ID when isolating multiple hair kits."""
    digest = hashlib.sha1(
        f"{seed}\0{purpose}".encode("utf-8", errors="replace")
    ).hexdigest()
    start = int(digest[:8], 16) % 100
    for offset in range(100):
        cand = f"pl{1800 + ((start + offset) % 100)}"
        if cand not in reserved:
            reserved.add(cand)
            return cand
    raise ConversionError(
        f"Could not allocate a free private mesh ID for {purpose} "
        "(pl1800–pl1899)."
    )


def pick_present_id(present: set[str], preferred: list[str]) -> str | None:
    for pid in preferred:
        if pid in present:
            return pid
    return None


def isolation_seed(analysis: AnalysisResult) -> str:
    """Stable seed so AddonFor packages share the main mod's private IDs."""
    info = analysis.modinfo
    for candidate in (info.addonfor, info.nameasbundle, info.name):
        if candidate and candidate.strip():
            return candidate.strip()
    if analysis.root is not None:
        return analysis.root.name
    return "mod"
def isolate_claire_face_hair(
    staging: Path,
    analysis: AnalysisResult,
    source: Outfit,
    target: Outfit,
    rename_map: dict[str, str],
    report: ConversionReport,
    *,
    keep_exclusive_ids: set[str] | None = None,
) -> tuple[str, str]:
    """Move shared face/hair onto private IDs; handle exclusive hats carefully.

    Shared ``pl1050`` / ``pl1070`` are isolated so converted mods do not
    fight other Fluffy Claire packs. ``pl1050.mesh`` is the head and neck
    for Military, Jacket, Tank Top, Noir, and both Classics. A custom head
    left on that file replaces the neck on all of them.

    Exclusive ``pl1071`` / ``pl1075``:
    - Kept on their vanilla ID when converting *into* that same exclusive slot
      (game ``.mdf2`` binds scarf/hat textures beside the mesh).
    - Isolated to ``pl18xx`` when converting *away* so the source Military/Noir
      slot stays vanilla. The hair redirect then loads the private mesh while
      still referencing the vanilla exclusive ``.mdf2`` (mesh material names
      stay on the exclusive ID — see ``ensure_isolated_hair_redirect``).

    ``keep_exclusive_ids`` lists exclusive hair IDs for all convert targets
    (defaults to ``{target.hair_id}``). Multi-map packs must pass every
    exclusive target so a secondary Noir/Military keep is not mis-isolated.

    All present hair kits are processed in one pass (kept exclusives, isolated
    exclusives, shared ``pl1070``, custom folders) — not just the first match.

    Returns ``(face_id, primary_hair_id)`` after isolation. ``primary_hair_id``
    prefers custom → isolated shared → isolated exclusive → kept exclusive.
    Use :func:`resolve_hair_id_for_target` to pick the redirect ID per outfit.
    """
    profile = (
        analysis.profile
        or target.profile
        or source.profile
        or CLAIRE_PROFILE
    )
    roots = mesh_roots(profile)
    face_ids = profile.face_ids
    exclusive_ids = profile.exclusive_part_ids
    shared_hair = profile.default_hair_id

    seed = isolation_seed(analysis)
    promote_disabled_hair_folders(staging, profile, report)
    present = staging_mesh_ids(staging, profile)
    reserved = set(RESERVED_MESH_IDS) | present
    face_priv, hair_priv = allocate_private_ids(seed, reserved)
    keep_excl = keep_exclusive_ids if keep_exclusive_ids is not None else {
        target.hair_id
    }

    face_src = pick_present_id(
        present,
        [source.head_id, target.head_id, *sorted(face_ids)],
    )

    face_out = face_priv
    if face_src and face_src != face_priv:
        for root in roots:
            root_dir = resolve_ci(staging, root)
            if root_dir is not None:
                rename_entries(
                    root_dir, staging, face_src, face_priv, rename_map, report,
                    register_dir_prefix=True,
                    keep_unshipped_same_id=True,
                )
        alias_standard_mesh_paths(
            staging, face_src, face_priv, rename_map, report, profile=profile)
        report.rename_ops.append(
            f"isolated face {face_src}  ->  {face_priv}")
    elif face_src:
        face_out = face_src

    custom_hair = pick_custom_hair_id(staging, present, analysis)
    kept_exclusives: list[str] = []
    isolated_exclusive: str | None = None
    isolated_shared: str | None = None

    # Keep exclusives that convert targets still need on vanilla IDs.
    for excl in sorted(exclusive_ids):
        if excl in present and excl in keep_excl:
            report.rename_ops.append(
                f"kept exclusive hair {excl} "
                f"(vanilla {excl}.mdf2 binds hat/scarf textures)"
            )
            kept_exclusives.append(excl)

    # Isolate exclusives not kept (convert-away / Delete leftover risk).
    for excl in sorted(exclusive_ids):
        if excl not in present or excl in keep_excl:
            continue
        dest = (
            hair_priv if isolated_exclusive is None and isolated_shared is None
            else allocate_extra_private_id(seed, reserved, f"excl-{excl}")
        )
        for root in roots:
            root_dir = resolve_ci(staging, root)
            if root_dir is not None:
                rename_entries(
                    root_dir, staging, excl, dest, rename_map,
                    report, remap_materials=False)
        alias_standard_mesh_paths(
            staging, excl, dest, rename_map, report, profile=profile)
        from .exclusive_mdf import ensure_private_exclusive_mdf
        ensure_private_exclusive_mdf(
            staging, dest, excl, rename_map, report, profile=profile)
        report.rename_ops.append(
            f"isolated exclusive hair {excl}  ->  {dest} "
            f"(source slot stays vanilla; private mdf for textures)"
        )
        if isolated_exclusive is None:
            isolated_exclusive = dest
        present.discard(excl)
        present.add(dest)

    # Always isolate shared default hair when present.
    if shared_hair in present:
        dest = (
            hair_priv
            if isolated_exclusive is None and isolated_shared is None
            else allocate_extra_private_id(
                seed, reserved, f"shared-{shared_hair}")
        )
        for root in roots:
            root_dir = resolve_ci(staging, root)
            if root_dir is not None:
                rename_entries(
                    root_dir, staging, shared_hair, dest, rename_map, report)
        alias_standard_mesh_paths(
            staging, shared_hair, dest, rename_map, report, profile=profile)
        # A real hair mesh is renamed onto the private id, so its material
        # names have to follow. Texture-only hair keeps the pak mesh, which
        # still binds pl1070_Hair_Mat. Renaming those tokens leaves the hash
        # behind and the hair draws invisible on every costume.
        if _isolated_folder_has_mesh(staging, dest, profile):
            register_known_mat_aliases(
                shared_hair, dest, rename_map,
                suffixes=("Hair_Mat", "Hair2_Mat", "Hair3_Mat"),
            )
        report.rename_ops.append(f"isolated hair {shared_hair}  ->  {dest}")
        isolated_shared = dest
        present.discard(shared_hair)
        present.add(dest)

    if custom_hair and is_stable_custom_mesh_id(custom_hair):
        report.rename_ops.append(
            f"kept custom hair {custom_hair} (already private)"
        )
        hair_out = custom_hair
    elif isolated_shared:
        hair_out = isolated_shared
    elif isolated_exclusive:
        hair_out = isolated_exclusive
    elif kept_exclusives:
        # Prefer target's exclusive when kept, else first kept.
        if target.hair_id in kept_exclusives:
            hair_out = target.hair_id
        elif source.hair_id in kept_exclusives:
            hair_out = source.hair_id
        else:
            hair_out = kept_exclusives[0]
    else:
        hair_out = ""

    return face_out, hair_out


def resolve_hair_id_for_target(
    staging: Path,
    target: Outfit,
    primary_hair: str,
) -> str:
    """Pick the hair mesh ID this convert target's redirect should load.

    Never cross-wires one exclusive hat (e.g. Noir ``pl1075``) into another
    exclusive slot (Military ``pl1071``). Prefers the target's own kept
    exclusive, then shared/custom ``primary_hair``.
    """
    present = staging_mesh_ids(staging, target.profile)
    tid = target.hair_id
    if tid in EXCLUSIVE_PART_IDS and tid in present:
        return tid
    if not primary_hair or primary_hair not in present:
        return ""
    if (
        primary_hair in EXCLUSIVE_PART_IDS
        and primary_hair != tid
    ):
        # Wrong exclusive for this slot — leave hide-vanilla redirect alone.
        return ""
    return primary_hair


def is_stable_custom_mesh_id(mesh_id: str) -> bool:
    """True for non-vanilla mesh folders already safe to leave private."""
    mid = mesh_id.lower()
    if mid in CLAIRE_SHARED_IDS or mid in CLAIRE_FACE_IDS:
        return False
    if mid in LEON_SHARED_IDS or mid in LEON_FACE_IDS:
        return False
    if mid in CLAIRE_OUTFIT_BY_BODY_ID or mid in LEON_OUTFIT_BY_BODY_ID:
        return False
    return bool(re.fullmatch(r"pl[0-9]\d{3}", mid))


def pick_custom_hair_id(
    staging: Path,
    present: set[str],
    analysis: AnalysisResult,
) -> str | None:
    """Prefer analyzer custom IDs that look like hair kits (not redirect bodies)."""
    _mesh_re = re.compile(r"\.mesh(?:\.\d+)?$", re.IGNORECASE)

    roots = mesh_roots(analysis.profile)
    def _hair_folder(mesh_id: str) -> Path | None:
        for root in roots:
            folder = resolve_ci(staging, f"{root}/{mesh_id}")
            if folder is None or not folder.is_dir():
                continue
            files = [p for p in folder.iterdir() if p.is_file()]
            if not any(_mesh_re.search(p.name) for p in files):
                continue
            # Require a hair-named asset so custom *body* IDs are not chosen.
            if any("hair" in p.name.lower() for p in files):
                return folder
        return None

    ordered: list[str] = []
    custom = analysis.custom_ids or analysis.claire_custom_ids
    for cid in custom:
        if cid not in ordered:
            ordered.append(cid)
    for mid in sorted(present):
        if mid not in ordered and is_stable_custom_mesh_id(mid):
            ordered.append(mid)
    for mid in ordered:
        if mid not in present or not is_stable_custom_mesh_id(mid):
            continue
        if _hair_folder(mid) is not None:
            return mid
    return None


def isolate_shared_outfit_textures(
    staging: Path,
    face_priv: str,
    rename_map: dict[str, str],
    report: ConversionReport,
) -> None:
    """Move CR-AW shared outfit texture folders onto private same-length names.

    Claire body materials often load textures from::

        Escape/Character/Player/wap100/Pl2020/Mesh/pl2900_*.tex
        Escape/Character/Textures/*.tex

    Those paths are shared across CR-AW Claire mods (BSAA, Moto, Beach Girl),
    so Fluffy overwrites cause vest/skin bleed. Rename the folders in-place to
    same-length private tokens derived from the face private ID
    (``Pl2020``→``Pl1808``, ``Textures``→``Tex_1808``) and patch mdf2 refs.

    Folder renames only move files that exist in the mod. Engine-path aliases
    for ``Escape/Character/...`` are always registered so AddonFor body
    ``.mdf2`` overlays (e.g. Apocalypse — ships dirt ``Pl2020`` textures but
    no ``Textures/`` folder) still remap to the same private paths as the main
    package. Without that, Fluffy lets the addon's unpatched mdf overwrite the
    main's ``Tex_XXXX`` binds → invisible body / freeze on outfit switch.

    Does **not** touch ``SectionRoot/Character/Textures`` — face materials
    still need vanilla paths there (e.g. ``pl_Face_BloodMask``).
    """
    if not face_priv.lower().startswith("pl") or len(face_priv) != 6:
        return
    digits = face_priv[2:]  # e.g. 1808
    pl2020_new = f"Pl{digits}"       # Pl1808 (len 6, same as Pl2020)
    textures_new = f"Tex_{digits}"   # Tex_1808 (len 8, same as Textures)

    moved = False
    for parent_rel in (
        "natives/x64/escape/character/player/wap100",
        "natives/x64/streaming/escape/character/player/wap100",
    ):
        parent = resolve_ci(staging, parent_rel)
        if parent is not None and rename_named_folder(
                parent, staging, "Pl2020", pl2020_new, rename_map, report):
            moved = True

    for parent_rel in (
        "natives/x64/escape/character",
        "natives/x64/streaming/escape/character",
    ):
        parent = resolve_ci(staging, parent_rel)
        if parent is not None and rename_named_folder(
                parent, staging, "Textures", textures_new, rename_map, report):
            moved = True

    # Always alias Escape body texture roots (even when folders were absent)
    # so AddonFor body .mdf2 files patch to the same private paths as Main.
    escape_pl_old = "Escape/Character/Player/wap100/Pl2020"
    escape_pl_new = f"Escape/Character/Player/wap100/{pl2020_new}"
    if len(escape_pl_old) == len(escape_pl_new):
        rename_map.setdefault(escape_pl_old, escape_pl_new)
    escape_tex_old = "Escape/Character/Textures"
    escape_tex_new = f"Escape/Character/{textures_new}"
    if len(escape_tex_old) == len(escape_tex_new):
        rename_map.setdefault(escape_tex_old, escape_tex_new)

    if moved:
        report.rename_ops.append(
            f"isolated shared textures  Pl2020->{pl2020_new}, "
            f"Textures->{textures_new}"
        )
def rename_named_folder(
    parent_dir: Path,
    staging: Path,
    old_name: str,
    new_name: str,
    rename_map: dict[str, str],
    report: ConversionReport,
) -> bool:
    """Rename one direct child folder (case-insensitive) and map shipped files.

    Only files that exist in the mod are added to ``rename_map``. A folder
    prefix rewrite would also retarget vanilla fallback paths the mod never
    shipped (same class of bug as bare face-ID rewrites).
    """
    if len(old_name) != len(new_name):
        report.warnings.append(
            f"Skipped texture folder rename {old_name}->{new_name}: "
            "length mismatch (binary paths must stay same length)."
        )
        return False
    entry = next(
        (c for c in parent_dir.iterdir()
         if c.is_dir() and c.name.lower() == old_name.lower()),
        None,
    )
    if entry is None:
        return False
    dest = entry.with_name(new_name)
    if dest.exists():
        report.warnings.append(
            f"Skipped renaming {entry.name}/ -> {new_name}/: target exists.")
        return False
    originals = [f.relative_to(entry) for f in entry.rglob("*") if f.is_file()]
    entry.rename(dest)
    report.rename_ops.append(f"folder {entry.name}/  ->  {new_name}/")
    for rel in sorted(originals):
        final = dest / rel
        add_rename(
            rename_map,
            (entry / rel).relative_to(staging).as_posix(),
            final.relative_to(staging).as_posix(),
        )
    return True
def alias_standard_mesh_paths(
    staging: Path,
    old_id: str,
    new_id: str,
    rename_map: dict[str, str],
    _report: ConversionReport,
    *,
    profile: CharacterProfile | None = None,
) -> None:
    """Map standard plXXXX.mdf2/mesh/chain paths onto isolated files.

    Some mods ship ``--pl1070.mdf2`` while PFBs still reference ``pl1070.mdf2``.
    After isolation, register same-length aliases so injected/converted PFBs
    load the private assets instead of another mod's shared hair id.
    """
    if len(old_id) != len(new_id):
        return
    profile = profile or CLAIRE_PROFILE
    player = profile.player_root
    for root in mesh_roots(profile):
        new_dir = resolve_ci(staging, f"{root}/{new_id}")
        if new_dir is None or not new_dir.is_dir():
            continue
        is_stream = "streaming" in root
        prefix = (
            f"streaming/sectionroot/character/player/{player}"
            if is_stream else
            f"sectionroot/character/player/{player}"
        )
        for path in sorted(new_dir.iterdir()):
            if not path.is_file():
                continue
            low = path.name.lower()
            for kind in (".mesh", ".mdf2", ".chain"):
                if kind not in low:
                    continue
                stem = path.name.split(".")[0].lower().lstrip("-")
                if stem not in (old_id, new_id):
                    continue
                new_eng = engine_path(path.relative_to(staging).as_posix())
                if not new_eng:
                    continue
                std_old = f"{prefix}/{old_id}/{old_id}{kind}"
                if len(std_old) == len(new_eng):
                    rename_map[std_old] = new_eng
# Shared maps the jacket (and the other Claire bodies) reference from the
# pak. A folder rewrite sends them to the new id, where the pak has no copy,
# and the body does not draw. Chain and holster maps are named with the
# source id; detail maps are not.
_SHARED_DETAIL_TEXTURES = frozenset({
    "cloth_nrm.tex",
    "cotton_detail_nrm.tex",
    "cotton2_detail_nrm.tex",
    "jeans_detail_nrm.tex",
    "leather_detail_nrm.tex",
})
_MAX_PATH_SCAN_BYTES = 32 * 1024 * 1024


def _keep_unshipped_vanilla_texture(basename: str, old_id: str) -> bool:
    low = basename.lower()
    if low in _SHARED_DETAIL_TEXTURES:
        return True
    prefix = old_id.lower() + "_"
    return low.startswith(prefix) and ("_chain_" in low or "_holster_" in low)


def _retarget_basename_id(text: str, old_id: str, new_id: str) -> str:
    """Swap the body id on the filename only. Leave parent folders alone."""
    if len(old_id) != len(new_id):
        return text
    parent, sep, base = text.rpartition("/")
    if not sep or not base.lower().startswith(old_id.lower()):
        return text
    return parent + sep + new_id + base[len(old_id):]


def _retarget_unshipped_folder_paths(
    staging: Path,
    old_dir: str,
    new_dir: str,
    old_id: str,
    rename_map: dict[str, str],
    *,
    shipped_basenames: set[str] | None = None,
    keep_unshipped_same_id: bool = False,
) -> None:
    """Move custom paths under ``old_dir``. Leave pak textures the mod did not ship.

    A bare directory prefix also rewrites Leather, Cotton, Chain, and Holster
    paths. Those files stay in the pak at the source folder.
    """
    old_l = old_dir.lower().rstrip("/")
    token = old_l + "/"
    known = {key.lower() for key in rename_map}
    for path in staging.rglob("*"):
        if not path.is_file() or not patchable(path.name):
            continue
        try:
            if path.stat().st_size > _MAX_PATH_SCAN_BYTES:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        for raw in re.findall(b"(?:[\x20-\x7e]\x00){8,}", data):
            text = raw.decode("utf-16le")
            low = text.lower().replace("\\", "/")
            idx = low.find(token)
            if idx < 0:
                continue
            if low in known:
                continue
            base = low.rsplit("/", 1)[-1]
            if _keep_unshipped_vanilla_texture(base, old_id):
                continue
            # A face folder holds the pak's own pl1050_RTT and blend maps.
            # Those stay. A custom pl1060_Face map, and a pl1050_Face map
            # this package actually shipped, follow the private folder.
            if (
                keep_unshipped_same_id
                and base.startswith(old_id.lower())
                and base not in (shipped_basenames or set())
            ):
                continue
            new_text = new_dir + text[idx + len(old_l):]
            if idx:
                new_text = text[:idx] + new_text
            # The directory move renames pl1001_Top_ALBM.tex to
            # pl1006_Top_ALBM.tex. A directory-only rewrite leaves the
            # old id in the filename, the texture does not load, and the
            # body does not draw. Nested folders such as pl1001_01 stay.
            new_id = new_dir.rstrip("/").rsplit("/", 1)[-1]
            new_text = _retarget_basename_id(new_text, old_id, new_id)
            if len(new_text) != len(text) or new_text.lower() == low:
                continue
            rename_map.setdefault(text, new_text)
            known.add(low)


def private_body_chain_id(
    root_dir: Path,
    old_id: str,
    chain_ids: dict[str, str] | None = None,
) -> str:
    """A pl18xx id for a body chain that must not take a pak chain name.

    ``chain_ids`` is shared across mesh roots. The base tree and the
    streaming tree have to pick the same id, or the prefab follows one
    file and the other root keeps a different name.
    """
    cache = chain_ids if chain_ids is not None else {}
    cached = cache.get(old_id.lower())
    if cached:
        return cached
    reserved = set(RESERVED_MESH_IDS)
    if root_dir.is_dir():
        for entry in root_dir.iterdir():
            match = re.match(r"(pl[0-9]\d{3})", entry.name, re.IGNORECASE)
            if match:
                reserved.add(match.group(1).lower())
    chosen = allocate_extra_private_id(old_id, reserved, "body-chain")
    cache[old_id.lower()] = chosen
    return chosen


def rename_entries(root_dir: Path, staging: Path, old_id: str, new_id: str,
                    rename_map: dict[str, str],
                    report: ConversionReport,
                    *,
                    remap_materials: bool = True,
                    register_dir_prefix: bool = False,
                    keep_unshipped_same_id: bool = False,
                    chain_ids: dict[str, str] | None = None) -> None:
    if chain_ids is None:
        chain_ids = {}
    for entry in sorted(root_dir.iterdir()):
        name_low = entry.name.lower()
        if not (name_low == old_id or name_low.startswith(old_id + ".")
                or name_low.startswith(old_id + "_")):
            continue
        # pl1005.chain is Noir's necktie. Check that before the destination
        # exists test: a pak file already on disk must not keep this chain
        # on the source id, where the leftover pass deletes it.
        if ".chain" in name_low and (
            new_id.lower() + ".chain"
        ) in PAK_CHAIN_STEMS:
            new_name = (
                private_body_chain_id(root_dir, old_id, chain_ids)
                + entry.name[len(old_id):]
            )
        else:
            new_name = new_id + entry.name[len(old_id):]
        dest = entry.with_name(new_name)
        if dest.exists():
            report.warnings.append(
                f"Skipped renaming {entry.name} -> {new_name}: target already exists.")
            continue

        if entry.is_dir():
            originals = [f.relative_to(entry) for f in entry.rglob("*") if f.is_file()]
            entry.rename(dest)
            report.rename_ops.append(f"folder {entry.name}/  ->  {new_name}/")
            old_dir = engine_dir(entry.relative_to(staging).as_posix())
            new_dir = engine_dir(dest.relative_to(staging).as_posix())
            if (
                register_dir_prefix
                and old_dir and new_dir and old_dir != new_dir
                and len(old_dir) == len(new_dir)
            ):
                shipped = {
                    path.name.lower()
                    for path in dest.rglob("*")
                    if path.is_file()
                }
                _retarget_unshipped_folder_paths(
                    staging, old_dir, new_dir, old_id, rename_map,
                    shipped_basenames=shipped,
                    keep_unshipped_same_id=keep_unshipped_same_id,
                )
            for rel in sorted(originals):
                moved = dest / rel
                final = moved
                name_low = moved.name.lower()
                new_file_name = None
                if name_low.startswith(f"--{old_id}"):
                    # CR-AW style --pl1070.mdf2 -> pl1891.mdf2 (PFBs use undashed names)
                    new_file_name = new_id + moved.name[len(old_id) + 2:]
                elif name_low.startswith(old_id):
                    new_file_name = new_id + moved.name[len(old_id):]
                elif old_id in name_low:
                    # e.g. embedded id in a longer stem
                    idx = name_low.index(old_id)
                    new_file_name = (
                        moved.name[:idx] + new_id + moved.name[idx + len(old_id):]
                    )
                if new_file_name and new_file_name != moved.name:
                    candidate = moved.with_name(new_file_name)
                    if candidate.exists():
                        report.warnings.append(
                            f"Kept original name for {moved.name} in {new_name}/: "
                            f"{candidate.name} already exists."
                        )
                    else:
                        moved.rename(candidate)
                        final = candidate
                add_rename(
                    rename_map,
                    (entry / rel).relative_to(staging).as_posix(),
                    final.relative_to(staging).as_posix(),
                )
            # Exact plXXXX_*_Mat tokens so rain/wet bind after body ID retarget.
            # Hashes are updated later in patch_mdf_material_hashes (string-only
            # overlays leave stale Murmur3 hashes → invisible body).
            if remap_materials:
                register_material_name_aliases(
                    dest, old_id, new_id, rename_map)
        else:
            add_rename(
                rename_map,
                entry.relative_to(staging).as_posix(),
                dest.relative_to(staging).as_posix(),
            )
            entry.rename(dest)
            report.rename_ops.append(f"{entry.name}  ->  {new_name}")
            if remap_materials and ".mesh" in dest.name.lower():
                register_material_name_aliases(
                    dest.parent, old_id, new_id, rename_map)


_MESH_MAT_RE = re.compile(rb"pl[01]\d{3}_[A-Za-z0-9_]+_Mat")


def register_known_mat_aliases(
    old_id: str,
    new_id: str,
    rename_map: dict[str, str],
    *,
    suffixes: tuple[str, ...],
) -> int:
    """Map ``old_id_{suffix}`` → ``new_id_{suffix}`` for fixed material tokens."""
    if len(old_id) != len(new_id) or old_id == new_id:
        return 0
    added = 0
    for suf in suffixes:
        old_m = f"{old_id}_{suf}"
        new_m = f"{new_id}_{suf}"
        if rename_map.get(old_m) == new_m:
            continue
        rename_map[old_m] = new_m
        added += 1
    return added


def register_material_name_aliases(
    folder: Path,
    old_id: str,
    new_id: str,
    rename_map: dict[str, str],
) -> int:
    """Map exact mesh material names old_id_*_Mat → new_id_*_Mat in rename_map.

    Used so rain/wet still bind after body ID retarget. Pair with
    ``patch_mdf_material_hashes`` after string overlays. Only exact
    ``plXXXX_*_Mat`` tokens are mapped (never a bare ``plXXXX_`` prefix), so
    unshipped Chain texture paths stay on the source outfit ID.

    Returns how many new aliases were added.
    """
    if not folder.is_dir() or len(old_id) != len(new_id) or old_id == new_id:
        return 0
    old_l = old_id.lower()
    added = 0
    for f in folder.rglob("*"):
        if not f.is_file() or ".mesh" not in f.name.lower():
            continue
        try:
            data = f.read_bytes()
        except OSError:
            continue
        for raw in _MESH_MAT_RE.findall(data):
            try:
                mat = raw.decode("ascii")
            except UnicodeDecodeError:
                continue
            if not mat.lower().startswith(old_l + "_"):
                continue
            new_mat = new_id + mat[len(old_id):]
            if rename_map.get(mat) == new_mat:
                continue
            rename_map[mat] = new_mat
            added += 1
    return added


def add_rename(rename_map: dict[str, str], rel_old: str, rel_new: str) -> None:
    old_engine = engine_path(rel_old)
    new_engine = engine_path(rel_new)
    if old_engine and old_engine != new_engine:
        rename_map[old_engine] = new_engine
