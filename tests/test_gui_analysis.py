"""End-user analysis panel text helpers."""

from __future__ import annotations

from types import SimpleNamespace

from re2_outfit_converter.analyzer import AnalysisResult
from re2_outfit_converter.gui_analysis import (
    chip_label,
    detected_for_analyses,
    detected_groups,
    detection_names,
    format_loaded_headline,
    format_multi_outfit_row,
    format_outfit_row,
    is_game_build_load,
    visible_ui_mode,
)
from re2_outfit_converter.outfits import (
    CLAIRE_OUTFIT_BY_KEY,
    LEON_OUTFIT_BY_KEY,
)


def _analysis(**kwargs) -> AnalysisResult:
    result = AnalysisResult()
    for key, value in kwargs.items():
        setattr(result, key, value)
    return result


def test_outfit_row_short_names_only():
    analysis = _analysis(
        claire_outfits=[CLAIRE_OUTFIT_BY_KEY["tanktop"]],
        claire_body_ids={"pl1001"},
        claire_pfbs=[],
        characters={"Claire": 12},
    )
    text, ok = format_outfit_row(analysis)
    assert ok
    assert text == "Claire · Tank Top"
    assert "PFB" not in text
    assert "pl1001" not in text
    assert "mesh" not in text


def test_outfit_row_notes_non_claire_without_file_counts():
    analysis = _analysis(
        claire_outfits=[CLAIRE_OUTFIT_BY_KEY["elza"]],
        characters={"Claire": 20, "Leon": 3, "Ada": 1},
    )
    text, ok = format_outfit_row(analysis)
    assert ok
    assert text == "Claire · Elza Walker · Leon · Ada"
    assert "also has" not in text
    assert "files" not in text


def test_outfit_row_ignores_analysis_warnings():
    analysis = _analysis(
        claire_outfits=[CLAIRE_OUTFIT_BY_KEY["noir"]],
        characters={"Claire": 5},
        warnings=["No Claire files detected - this mod targets: Leon"],
    )
    text, ok = format_outfit_row(analysis)
    assert ok
    assert text == "Claire · Noir"
    assert "!" not in text
    assert "Leon" not in text


def test_outfit_row_addon_short():
    analysis = _analysis(characters={"Claire": 1})
    analysis.modinfo.addonfor = "Main Pack"
    text, ok = format_outfit_row(analysis)
    assert ok
    assert "Addon for Main Pack" in text
    assert "load with the main mod" in text
    assert "batch" not in text.lower()


def test_multi_outfit_row():
    tank = _analysis(
        claire_outfits=[CLAIRE_OUTFIT_BY_KEY["tanktop"]],
        characters={"Claire": 4},
    )
    addon = _analysis(claire_outfits=[], characters={"Claire": 2})
    loaded = [
        SimpleNamespace(analysis=tank),
        SimpleNamespace(analysis=addon),
    ]
    text, ok = format_multi_outfit_row(loaded)
    assert ok
    assert text == "Claire · Tank Top"
    assert "addon" not in text.lower()


def test_outfit_row_names_who_a_non_outfit_mod_affects():
    analysis = _analysis(characters={"Sherry": 8, "Ada": 2})
    text, ok = format_outfit_row(analysis)
    assert ok
    assert text == "Ada · Sherry"


def test_loaded_headline_one_mod_shows_the_author():
    analysis = _analysis()
    analysis.modinfo.name = "Hardcore Punisher"
    analysis.modinfo.author = "Douchebag"
    analysis.modinfo.version = "1.0"
    analysis.modinfo.addonfor = "Main Pack"
    loaded = [SimpleNamespace(analysis=analysis, source=None)]
    title, subtitle = format_loaded_headline(loaded)
    assert title == "Hardcore Punisher"
    assert subtitle == "by Douchebag"
    assert "1.0" not in title
    assert "AddonFor" not in title


def test_loaded_headline_several_mods_count_the_rest():
    main = _analysis()
    main.modinfo.name = "CR-AW Hardcore Punisher"
    main.modinfo.author = "Douchebag"
    addon = _analysis()
    addon.modinfo.name = "Remove Strap-On"
    addon.modinfo.addonfor = "CR-AW Hardcore Punisher"
    addon.modinfo.author = "Someone"
    loaded = [
        SimpleNamespace(analysis=addon, source=None),
        SimpleNamespace(analysis=main, source=None),
    ]
    title, subtitle = format_loaded_headline(loaded)
    assert title == "CR-AW Hardcore Punisher +1"
    assert subtitle == ""


def test_game_build_layout_follows_the_loaded_mod():
    sherry = _analysis(characters={"Sherry": 4})
    claire = _analysis(
        claire_outfits=[CLAIRE_OUTFIT_BY_KEY["jacket"]],
        characters={"Claire": 3},
    )
    assert is_game_build_load([sherry])
    assert not is_game_build_load([claire])
    assert not is_game_build_load([])
    assert not is_game_build_load([sherry, claire])


def test_chip_label_uses_the_short_costume_name():
    assert chip_label(CLAIRE_OUTFIT_BY_KEY["jacket"]) == "Jacket"
    assert chip_label(CLAIRE_OUTFIT_BY_KEY["tanktop"]) == "Tank"
    assert chip_label(CLAIRE_OUTFIT_BY_KEY["classic_jacket"]) == "Classic Jacket"
    assert chip_label(CLAIRE_OUTFIT_BY_KEY["classic_tanktop"]) == "Classic Tank"
    assert chip_label(CLAIRE_OUTFIT_BY_KEY["elza"]) == "Elza"
    assert chip_label(LEON_OUTFIT_BY_KEY["leon_sheriff"]) == "Sheriff"


def test_detected_groups_keep_a_character_with_no_costume():
    groups = detected_groups(
        [CLAIRE_OUTFIT_BY_KEY["jacket"], CLAIRE_OUTFIT_BY_KEY["elza"]],
        {"Claire": 4, "Ada": 1},
    )
    assert groups == [("Claire", ["Jacket", "Elza"]), ("Ada", [])]


def test_detection_names_are_people_not_costumes():
    claire = SimpleNamespace(
        outfits=[
            SimpleNamespace(character="claire", key="pl1000", name="Jacket"),
            SimpleNamespace(character="claire", key="pl1004", name="Elza Walker"),
        ],
        claire_outfits=[],
        characters={"Claire": 4},
        has_claire_files=True,
        has_leon_files=False,
        modinfo=SimpleNamespace(addonfor=""),
    )
    names, note = detection_names([claire])
    assert names == ["Claire"]
    assert note == ""

    mixed = SimpleNamespace(
        outfits=[],
        claire_outfits=[],
        characters={"Leon": 1, "Ada": 2, "Sherry": 1},
        has_claire_files=False,
        has_leon_files=True,
        modinfo=SimpleNamespace(addonfor=""),
    )
    names, note = detection_names([mixed])
    assert names == ["Leon", "Ada", "Sherry"]
    assert note == ""

    addon = SimpleNamespace(
        outfits=[],
        claire_outfits=[],
        characters={},
        has_claire_files=False,
        has_leon_files=False,
        modinfo=SimpleNamespace(addonfor="RE VERONICA"),
    )
    names, note = detection_names([addon])
    assert names == []
    assert note == "Addon for RE VERONICA (load with the main mod)"


def test_detected_for_analyses_uses_a_sentence_without_costumes():
    analysis = _analysis(characters={"Ada": 2, "Sherry": 1})
    groups, sentence, ok = detected_for_analyses([analysis])
    assert groups is None
    assert ok
    assert sentence == "Ada · Sherry"


def test_visible_ui_mode_follows_preference_unless_the_mod_has_no_outfit():
    sherry = _analysis(characters={"Sherry": 4})
    claire = _analysis(
        claire_outfits=[CLAIRE_OUTFIT_BY_KEY["jacket"]],
        characters={"Claire": 3},
    )
    assert visible_ui_mode("build", [claire]) == "build"
    assert visible_ui_mode("outfit", [claire]) == "outfit"
    assert visible_ui_mode("outfit", [sherry]) == "build"
    assert visible_ui_mode("outfit", []) == "outfit"
    assert visible_ui_mode("build", []) == "build"
