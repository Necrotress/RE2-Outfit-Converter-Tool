"""Analysis panel text helpers for the GUI."""

from __future__ import annotations

from types import SimpleNamespace

from .analyzer import AnalysisResult
from .archive import ModSource
from .session import package_label as mod_label


def mod_display_name(analysis: AnalysisResult, source: ModSource) -> str:
    """Mod name for the load headline. Prefer the name inside the mod."""
    name = (analysis.modinfo.name or "").strip()
    if name:
        return name
    return mod_label(analysis, source)


def format_loaded_headline(loaded) -> tuple[str, str]:
    """Return (headline, author line) for the loaded packages.

    One mod shows its name, and ``by {author}`` when an author is set.
    Several mods show the main mod (the one that is not an addon) plus
    ``+N`` for the rest. Version and AddonFor stay off this line.
    """
    items = list(loaded)
    if not items:
        return "", ""
    if len(items) == 1:
        item = items[0]
        author = (item.analysis.modinfo.author or "").strip()
        subtitle = f"by {author}" if author else ""
        return mod_display_name(item.analysis, item.source), subtitle
    main = next(
        (item for item in items if not item.analysis.modinfo.addonfor),
        items[0],
    )
    extra = len(items) - 1
    headline = mod_display_name(main.analysis, main.source)
    if extra:
        headline = f"{headline} +{extra}"
    return headline, ""


def _primary_character_name(characters: dict[str, int]) -> str | None:
    if "Claire" in characters and "Leon" not in characters:
        return "Claire"
    if "Leon" in characters and "Claire" not in characters:
        return "Leon"
    if "Claire" in characters:
        return "Claire"
    if "Leon" in characters:
        return "Leon"
    return None


def _other_character_note(characters: dict[str, int]) -> str:
    """Short note when the pack also has content outside the primary character."""
    primary = _primary_character_name(characters)
    others = sorted(
        name for name in characters
        if primary is None or name != primary
    )
    if not others:
        return ""
    return "also has " + ", ".join(others)


def format_characters(analysis: AnalysisResult) -> str:
    """Legacy helper — prefer outfit-row notes for the GUI."""
    primary = _primary_character_name(analysis.characters)
    note = _other_character_note(analysis.characters)
    if primary and not note:
        return f"{primary} only"
    if primary and note:
        return f"{primary} · {note}"
    return note or "Claire only"


def _analysis_outfits(analysis: AnalysisResult):
    return analysis.outfits or analysis.claire_outfits


def affected_names(characters: dict[str, int]) -> list[str]:
    """Who a pack changes when it is not a Claire or Leon outfit."""
    return sorted(
        name for name in characters if name not in ("Claire", "Leon"))


def is_game_build_load(analyses) -> bool:
    """True when every loaded pack is outside the Claire and Leon outfit rows."""
    items = list(analyses)
    if not items:
        return False
    for analysis in items:
        if _analysis_outfits(analysis):
            return False
        if (
            analysis.modinfo.addonfor
            or analysis.has_claire_files
            or analysis.has_leon_files
        ):
            return False
    return True


def visible_ui_mode(preference: str, analyses) -> str:
    """Screen to show. A non-outfit load always uses the build screen.

    The saved preference is left alone. An empty load follows it.
    """
    if is_game_build_load(analyses):
        return "build"
    return "build" if preference == "build" else "outfit"


_CHARACTER_ORDER = ("Claire", "Leon", "Ada")


def _character_label(key: str) -> str:
    key = (key or "").strip()
    if not key:
        return "Claire"
    if key[:1].islower():
        return key[:1].upper() + key[1:]
    return key


_CHIP_NAMES = {
    "Tank Top": "Tank",
    "Classic (Tank Top)": "Classic Tank",
    "Elza Walker": "Elza",
    "Arklay Sheriff": "Sheriff",
}


def chip_label(outfit) -> str:
    """Short costume name for a detected chip."""
    name = (getattr(outfit, "name", "") or "").strip()
    if name in _CHIP_NAMES:
        return _CHIP_NAMES[name]
    if name.endswith(" (Default)"):
        return name[: -len(" (Default)")]
    if " (" in name and name.endswith(")"):
        head, rest = name.split(" (", 1)
        return f"{head} {rest[:-1]}"
    return name


def detected_groups(outfits, characters: dict[str, int]) -> list[tuple[str, list[str]]]:
    """Character, then that person's costume chips. Others are just the name."""
    grouped: dict[str, list[str]] = {}
    for outfit in outfits:
        label = _character_label(getattr(outfit, "character", "") or "claire")
        names = grouped.setdefault(label, [])
        chip = chip_label(outfit)
        if chip not in names:
            names.append(chip)
    for name in characters:
        grouped.setdefault(name, [])

    def sort_key(name: str) -> tuple[int, str]:
        try:
            rank = _CHARACTER_ORDER.index(name)
        except ValueError:
            rank = len(_CHARACTER_ORDER)
        return (rank, name.lower())

    return [(name, grouped[name]) for name in sorted(grouped, key=sort_key)]


def detected_for_analyses(analyses):
    """Chip groups when costumes were found, else the one-line sentence.

    Returns ``(groups or None, sentence, ok_color)``.
    """
    items = list(analyses)
    outfits = []
    seen: set[tuple[str, str]] = set()
    characters: dict[str, int] = {}
    for analysis in items:
        for outfit in _analysis_outfits(analysis):
            key = (
                _character_label(getattr(outfit, "character", "") or "claire"),
                outfit.key,
            )
            if key not in seen:
                seen.add(key)
                outfits.append(outfit)
        for name, count in analysis.characters.items():
            characters[name] = characters.get(name, 0) + count
    if outfits:
        return detected_groups(outfits, characters), "", True
    if len(items) == 1:
        text, ok = format_outfit_row(items[0])
        return None, text, ok
    loaded = [SimpleNamespace(analysis=item) for item in items]
    text, ok = format_multi_outfit_row(loaded)
    return None, text, ok


_CHARACTER_NAMES = frozenset({
    "Katherine Warren",
    "William Birkin",
    "Marvin Branagh",
    "Annette Birkin",
    "Ben Bertolucci",
    "Chief Irons",
    "Robert Kendo",
    "Tofu",
    "Hunk",
    "Sherry",
    "Ada",
    "Claire",
    "Leon",
})


def _detection_sort(name: str) -> tuple[int, str]:
    try:
        rank = _CHARACTER_ORDER.index(name)
    except ValueError:
        rank = len(_CHARACTER_ORDER)
    return (rank, name.lower())


def detection_names(analyses) -> tuple[list[str], str]:
    """One pill name per person in the pack, plus a leftover note.

    Claire and Leon are the person, never each costume. Other characters
    keep their names. Addon text stays a note. Face and hair are already
    covered by the Claire or Leon pill.
    """
    items = list(analyses)
    names: set[str] = set()
    for analysis in items:
        for name in getattr(analysis, "characters", {}) or {}:
            names.add(name)
        if getattr(analysis, "has_claire_files", False):
            names.add("Claire")
        if getattr(analysis, "has_leon_files", False):
            names.add("Leon")
        for outfit in _analysis_outfits(analysis):
            names.add(
                _character_label(getattr(outfit, "character", "") or "claire"))
    ordered = sorted(names, key=_detection_sort)

    _groups, sentence, _ok = detected_for_analyses(items)
    text = (sentence or "").strip()
    parts = [part.strip() for part in text.split(" · ") if part.strip()]
    if (
        not text
        or text.lower() in ("none", "none detected")
        or text.lower().startswith("no ")
        or (parts and all(part in names or part in _CHARACTER_NAMES for part in parts))
        or ("face/hair" in text and ({"Claire", "Leon"} & names))
    ):
        return ordered, ""
    return ordered, text


def _detected_text(outfits, characters: dict[str, int]) -> str:
    """Character, then that person's costumes. Others are just the name."""
    grouped: dict[str, list[str]] = {}
    for outfit in outfits:
        label = _character_label(getattr(outfit, "character", "") or "claire")
        names = grouped.setdefault(label, [])
        if outfit.name not in names:
            names.append(outfit.name)
    for name in characters:
        grouped.setdefault(name, [])

    def sort_key(name: str) -> tuple[int, str]:
        try:
            rank = _CHARACTER_ORDER.index(name)
        except ValueError:
            rank = len(_CHARACTER_ORDER)
        return (rank, name.lower())

    parts: list[str] = []
    for name in sorted(grouped, key=sort_key):
        costume_names = grouped[name]
        if costume_names:
            parts.append(f"{name} · {', '.join(costume_names)}")
        else:
            parts.append(name)
    return " · ".join(parts)


def format_outfit_row(analysis: AnalysisResult) -> tuple[str, bool]:
    """Return (outfit_text, ok_color) — short names for end users."""
    outfits = _analysis_outfits(analysis)
    primary = _primary_character_name(analysis.characters) or "Claire"
    if outfits:
        return _detected_text(outfits, analysis.characters), True
    if analysis.modinfo.addonfor:
        return (
            f"Addon for {analysis.modinfo.addonfor} "
            "(load with the main mod)",
            True,
        )
    if analysis.has_claire_files or analysis.has_leon_files:
        return (
            f"{primary} face/hair addon (load with a main outfit mod)",
            True,
        )
    affected = affected_names(analysis.characters)
    if affected:
        return _detected_text([], {name: 1 for name in affected}), True
    return f"No {primary} outfit detected", False


def format_multi_characters(loaded) -> str:
    char_counts: dict[str, int] = {}
    for m in loaded:
        for name, count in m.analysis.characters.items():
            char_counts[name] = char_counts.get(name, 0) + count
    primary = _primary_character_name(char_counts)
    note = _other_character_note(char_counts)
    if primary and not note:
        return f"{primary} only"
    if primary and note:
        return f"{primary} · {note}"
    return note or "Claire only"


def format_multi_outfit_row(loaded) -> tuple[str, bool]:
    """Short outfit list across a multi-mod load."""
    outfits = []
    seen: set[tuple[str, str]] = set()
    characters: dict[str, int] = {}
    for m in loaded:
        for outfit in _analysis_outfits(m.analysis):
            key = (_character_label(outfit.character), outfit.name)
            if key not in seen:
                seen.add(key)
                outfits.append(outfit)
        for name, count in m.analysis.characters.items():
            characters[name] = characters.get(name, 0) + count
    if outfits:
        return _detected_text(outfits, characters), True
    affected: list[str] = []
    seen_affected: set[str] = set()
    for m in loaded:
        for name in affected_names(m.analysis.characters):
            if name not in seen_affected:
                affected.append(name)
                seen_affected.add(name)
    if affected:
        return _detected_text([], {name: 1 for name in affected}), True
    return "None detected", False


def collect_warnings(report) -> tuple[object | None, list[str]]:
    """Extract output path and flattened warnings from a convert report."""
    from .reports import BatchReport, ConversionReport

    warnings: list[str] = []
    out = None
    if isinstance(report, BatchReport):
        out = report.output_zip
        warnings = list(report.warnings)
        for item in report.items:
            warnings.extend(item.warnings)
    elif isinstance(report, ConversionReport):
        out = report.output_zip or report.output_folder
        warnings = list(report.warnings)
    return out, warnings


def count_patch_skips(warnings: list[str]) -> int:
    return sum(
        1 for w in warnings
        if "path patch" in w.lower()
        or ("skipped" in w.lower() and "patch" in w.lower())
        or "length mismatch" in w.lower()
        or "too large" in w.lower()
    )
