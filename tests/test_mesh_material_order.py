"""Mesh material slots must stay in source order after a Blender re-export."""

from __future__ import annotations

import sys

from re2_outfit_converter.platform.blender_detect import blender_script_dir

sys.path.insert(0, str(blender_script_dir()))

import mesh_material_order  # noqa: E402


# Claire Latex Demon body: Blender first-seen order vs the file we imported.
_SRC = [
    "pl5300_Body_Mat",
    "pl5300_Skin_Mat",
    "pl5300_clear_Mat",
    "pl5300_Accessories_Mat",
    "pl5300_colorclear_Mat",
    "pl5300_Body2_Mat",
]
_EXPORTED = [
    "pl5300_Skin_Mat",
    "pl5300_Accessories_Mat",
    "pl5300_Body2_Mat",
    "pl5300_clear_Mat",
    "pl5300_colorclear_Mat",
    "pl5300_Body_Mat",
]


def test_stray_prop_maps_take_the_repeated_outfit_atlas():
    """Nurse Claire: the jacket mesh is named Holster and the file has a weapon cover there.

    Skirt and Cardigan label empty slots, and both use the outfit atlas.
    The body already has the body map and keeps it. The lamp, the cover,
    and the glass prop take the outfit atlas, because that is what those
    UVs were drawn for.
    """
    mesh = [
        "pl1003_Body_Mat",
        "pl2020_Socks_Mat",
        "pl2020_Skirt_Mat",
        "Skin_Mat",
        "pl2020_Boots_Mat",
        "pl2020_Cardigan_Mat",
        "pl2000_Props_Mat",
        "pl2000_Holsterparts_Mat",
        "pl2000_Supporter_Mat",
        "pl2020_Legholster_Mat",
    ]
    mdf = _Mdf([
        "Body_SM1",
        "pl2020_Skirt_Mat",
        "Diamond_SM2",
        "pl2020_Cardigan_Mat",
        "pl2000_LightDirt_Mat",
        "pl2000_Lightglass_Mat",
        "pl2000_light_Mat",
        "wp4500_Cover_Mat",
        "pl2000_Bandage_Mat",
        "vaccine_glass",
    ])
    mdf.materialList[0].textureList = [_Tex("pl2000_Body_ALBM.tex")]
    mdf.materialList[0].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[1].textureList = [_Tex("pl2000_Props_ALBM.tex")]
    mdf.materialList[1].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[3].textureList = [_Tex("pl2000_Props_ALBM.tex")]
    mdf.materialList[3].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[6].textureList = [_Tex("Light_ALBM.tex")]
    mdf.materialList[6].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[7].textureList = [_Tex("Cover_ALBM.tex")]
    mdf.materialList[7].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[9].textureList = [_Tex("vaccine_ALBM.tex")]
    mdf.materialList[9].mmtrPath = "MasterMaterial/Master/glass_reflectivetransparent.mmtr"
    used = {
        "pl1003_Body_Mat",
        "pl2020_Socks_Mat",
        "Skin_Mat",
        "pl2000_Props_Mat",
        "pl2000_Holsterparts_Mat",
        "pl2020_Legholster_Mat",
    }
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh, used)
    assert mdf.materialList[0].materialName == "pl1003_Body_Mat"
    assert mdf.materialList[0].textureList[0].texturePath == "pl2000_Body_ALBM.tex"
    assert mdf.materialList[1].materialName == "pl2020_Socks_Mat"
    assert mdf.materialList[1].textureList[0].texturePath == "pl2000_Props_ALBM.tex"
    assert mdf.materialList[3].materialName == "Skin_Mat"
    assert mdf.materialList[6].materialName == "pl2000_Props_Mat"
    assert mdf.materialList[6].textureList[0].texturePath == "pl2000_Props_ALBM.tex"
    assert mdf.materialList[7].materialName == "pl2000_Holsterparts_Mat"
    assert mdf.materialList[7].textureList[0].texturePath == "pl2000_Props_ALBM.tex"
    assert mdf.materialList[9].materialName == "pl2020_Legholster_Mat"
    assert mdf.materialList[9].textureList[0].texturePath == "pl2000_Props_ALBM.tex"
    assert mdf.materialList[9].mmtrPath.endswith("Record_Player.mmtr")
    assert "wp4500_Cover_Mat -> pl2000_Holsterparts_Mat (outfit map)" in notes
    assert "vaccine_glass -> pl2020_Legholster_Mat (outfit map)" in notes
    assert "Body_SM1 -> pl1003_Body_Mat (match mesh slot)" in notes


def test_skirt_pendant_and_strap_use_their_own_maps():
    """The dress is the smaller garment, the pendant is a few faces, the strap had a weave."""
    mesh = [
        "pl1003_Body_Mat",
        "pl2020_Socks_Mat",
        "pl2020_Skirt_Mat",
        "Skin_Mat",
        "pl2020_Boots_Mat",
        "pl2020_Cardigan_Mat",
        "pl2000_Props_Mat",
        "pl2000_Holsterparts_Mat",
        "pl2000_Supporter_Mat",
        "pl2020_Legholster_Mat",
    ]
    mdf = _Mdf([
        "Body_SM1",
        "pl2020_Skirt_Mat",
        "Diamond_SM2",
        "pl2020_Cardigan_Mat",
        "Metal_SM9",
        "pl2000_Lightglass_Mat",
        "pl2000_light_Mat",
        "wp4500_Cover_Mat",
        "Outfit_SM10",
        "vaccine_glass",
    ])
    plain = _Tex("NullNormal.tex")
    plain.textureType = "DetailMap"
    weave = _Tex("Cotton04_DTL.tex")
    weave.textureType = "DetailMap"
    skin = _Tex("Detail_Skin.tex")
    skin.textureType = "DetailMap"
    mdf.materialList[0].textureList = [_Tex("pl2000_Body_ALBM.tex"), skin]
    mdf.materialList[0].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[1].textureList = [_Tex("pl2000_Props_ALBM.tex"), plain]
    mdf.materialList[1].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[3].textureList = [_Tex("pl2000_Props_ALBM.tex"), weave]
    mdf.materialList[3].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[4].textureList = [_Tex("pl2000_metal_ALBM.tex")]
    mdf.materialList[4].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[6].textureList = [_Tex("Light_ALBM.tex")]
    mdf.materialList[6].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[7].textureList = [_Tex("Cover_ALBM.tex")]
    mdf.materialList[7].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[8].textureList = [_Tex("pl2000_prop2_ALBM.tex")]
    mdf.materialList[8].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[9].textureList = [_Tex("vaccine_ALBM.tex")]
    mdf.materialList[9].mmtrPath = "MasterMaterial/Master/glass_reflectivetransparent.mmtr"
    used = {
        "pl1003_Body_Mat",
        "pl2020_Socks_Mat",
        "Skin_Mat",
        "pl2020_Boots_Mat",
        "pl2000_Props_Mat",
        "pl2000_Holsterparts_Mat",
        "pl2020_Legholster_Mat",
    }
    faces = {
        "pl1003_Body_Mat": 100000,
        "pl2020_Socks_Mat": 840,
        "Skin_Mat": 90000,
        "pl2020_Boots_Mat": 800,
        "pl2000_Props_Mat": 70000,
        "pl2000_Holsterparts_Mat": 72000,
        "pl2020_Legholster_Mat": 28000,
    }

    def rank(mat):
        path = mat.textureList[0].texturePath.lower()
        if "prop" in path or "body" in path:
            return 16_000_000
        if "metal" in path:
            return 200_000
        return 50_000

    notes = mesh_material_order.align_mdf_names_to_mesh(
        mdf, mesh, used, albedo_rank=rank, face_counts=faces,
    )
    assert mdf.materialList[0].textureList[0].texturePath == "pl2000_Body_ALBM.tex"
    assert mdf.materialList[0].textureList[1].texturePath == "Detail_Skin.tex"
    assert mdf.materialList[3].materialName == "Skin_Mat"
    assert mdf.materialList[3].textureList[1].texturePath == "NullNormal.tex"
    assert mdf.materialList[4].materialName == "pl2020_Boots_Mat"
    assert mdf.materialList[4].textureList[0].texturePath == "pl2000_metal_ALBM.tex"
    assert mdf.materialList[6].textureList[0].texturePath == "pl2000_Props_ALBM.tex"
    assert mdf.materialList[7].textureList[0].texturePath == "pl2000_Props_ALBM.tex"
    assert mdf.materialList[9].materialName == "pl2020_Legholster_Mat"
    assert mdf.materialList[9].textureList[0].texturePath == "pl2000_prop2_ALBM.tex"
    assert "vaccine_glass -> pl2020_Legholster_Mat (second outfit map)" in notes
    assert "Metal_SM9 -> pl2020_Boots_Mat (metal map)" in notes
    assert "pl2020_Cardigan_Mat -> Skin_Mat (plain cloth)" in notes


def test_a_drawn_shared_name_is_not_index_renamed():
    """Face then eyelash is a real swap. Both slots have faces."""
    mesh = ["pl1050_Face_Mat", "pl1050_Eyelash_Mat"]
    mdf = _Mdf(["pl1050_Eyelash_Mat", "pl1050_Face_Mat"])
    mdf.materialList[0].textureList = [_Tex("hair_ALBA.tex")]
    mdf.materialList[1].textureList = [_Tex("face_ALBM.tex")]
    used = set(mesh)
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh, used)
    assert mdf.materialList[0].materialName == "pl1050_Face_Mat"
    assert mdf.materialList[0].textureList[0].texturePath == "face_ALBM.tex"
    assert mdf.materialList[1].textureList[0].texturePath == "hair_ALBA.tex"
    assert not any("match mesh slot" in note for note in notes)


def test_index_rename_skips_a_repeated_or_swapped_name():
    """A repeated name, or one shared name on the wrong slot, is not index-renamed."""
    claire_mdf = ["pl1000_Body_Mat", "pl1000_Chain_Mat", "pl1000_Body_Mat"]
    claire_mesh = ["pl1000_Body_Mat", "pl1000_Holster_Mat", "pl1000_Chain_Mat"]
    assert mesh_material_order._index_pairing_is_trustworthy(
        claire_mdf, claire_mesh,
    ) is False
    leon_mdf = ["pl0000_Body_Mat", "pl0000_Chain_Mat", "pl0000_Holster_Mat"]
    leon_mesh = ["pl0000_Chain_Mat", "pl0000_Body_Mat", "pl0000_Holster_Mat"]
    assert mesh_material_order._index_pairing_is_trustworthy(
        leon_mdf, leon_mesh,
    ) is False
    assert mesh_material_order.slot_remap(
        ["pl0000_Body_Mat", "pl0000_Body_Mat"],
        ["pl0000_Body_Mat", "pl0000_Chain_Mat"],
    ) is None


def test_latex_demon_body2_returns_to_the_dress_slot():
    """Body2 is the clothing. Export parked it on MDF index 2 (Env_Emissive)."""
    remap = mesh_material_order.slot_remap(_SRC, _EXPORTED)
    assert remap is not None
    assert mesh_material_order.apply_slot_remap_to_indices(remap, 2) == 5
    assert mesh_material_order.apply_slot_remap_to_indices(remap, 0) == 1
    assert mesh_material_order.apply_slot_remap_to_indices(remap, 5) == 0


def test_matching_order_is_identity():
    remap = mesh_material_order.slot_remap(_SRC, list(_SRC))
    assert remap == list(range(6))


def test_different_name_set_is_refused():
    assert mesh_material_order.slot_remap(["A", "B"], ["A", "C"]) is None


def test_round_trip_order_is_symmetric():
    """RT → classic hits the same first-seen shuffle; remap must invert."""
    forward = mesh_material_order.slot_remap(_SRC, _EXPORTED)
    back = mesh_material_order.slot_remap(_EXPORTED, _SRC)
    assert forward is not None and back is not None
    for dest_slot, src_slot in enumerate(forward):
        assert back[src_slot] == dest_slot


class _Tex:
    def __init__(self, path: str) -> None:
        self.textureType = "BaseMetalMap"
        self.texturePath = path


class _Mat:
    def __init__(self, name: str, albedo: str = "") -> None:
        self.materialName = name
        self.textureList = [_Tex(albedo)] if albedo else []


class _Mdf:
    def __init__(self, names: list[str]) -> None:
        self.materialList = [_Mat(n) for n in names]


def test_face_and_eyelash_are_not_swapped_to_match_mesh_order():
    """Same names, different order. Index rename puts the hair shader on the face."""
    mdf = _Mdf([
        "pl1050_Eyelash_Mat",
        "pl1050_Face_Mat",
        "pl1050_Tearline_Mat",
        "pl1050_Eyes_In_Mat",
        "pl1050_Eyes_Out_Mat",
    ])
    mdf.materialList[0].textureList = [_Tex("hair_ALBA.tex")]
    mdf.materialList[1].textureList = [_Tex("face_ALBM.tex")]
    mesh = [
        "pl1050_Face_Mat",
        "pl1050_Eyelash_Mat",
        "pl1050_Tearline_Mat",
        "pl1050_Eyes_In_Mat",
        "pl1050_Eyes_Out_Mat",
    ]
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh)
    by_name = {mat.materialName: mat for mat in mdf.materialList}
    assert mdf.materialList[0].materialName == "pl1050_Face_Mat"
    assert mdf.materialList[0].textureList[0].texturePath == "face_ALBM.tex"
    assert by_name["pl1050_Face_Mat"].textureList[0].texturePath == "face_ALBM.tex"
    assert by_name["pl1050_Eyelash_Mat"].textureList[0].texturePath == "hair_ALBA.tex"
    assert not any("match mesh slot" in note for note in notes)


def test_latex_demon_mdf_names_follow_the_mesh():
    """Holster is the dress. clear_Mat was pushed onto the accessories index by a leftover."""
    mdf = _Mdf([
        "pl5300_Body_Mat",
        "pl5300_Skin_Mat",
        "pl1000_Panel_Mat",
        "pl5300_clear_Mat",
        "pl5300_colorclear_Mat",
        "pl1003_Holster_Mat",
    ])
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, _SRC)
    assert [m.materialName for m in mdf.materialList] == _SRC
    assert "pl1003_Holster_Mat -> pl5300_Body2_Mat (match mesh slot)" in notes
    assert "pl1000_Panel_Mat -> pl5300_clear_Mat (match mesh slot)" in notes


def test_align_drops_materials_the_mesh_does_not_name():
    """A longer MDF checkerboards every slot. The extra name is removed."""
    mdf = _Mdf(["A", "B"])
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, ["A"])
    assert [m.materialName for m in mdf.materialList] == ["A"]
    assert notes == ["dropped B (mesh has no slot)"]


def test_align_does_not_add_materials_when_the_mesh_is_longer():
    mdf = _Mdf(["A"])
    assert mesh_material_order.align_mdf_names_to_mesh(mdf, ["A", "B"]) == []
    assert [m.materialName for m in mdf.materialList] == ["A"]


def test_sportsuit_body_drops_the_two_unused_materials():
    """Export drops empty slots. The suit and skin names stay, with their textures."""
    mesh_names = [
        "pl1000_Body_Mat",
        "pl1000_Boots_Mat",
        "pl2000_Supporter_Mat",
        "pl2000_Holsterparts_Mat",
        "pl2000_Button_Mat",
        "pl2000_Bag_Mat",
        "pl2000_light_Mat",
        "pl2000_LightDirt_Mat",
        "pl2000_Lightglass_Mat",
        "wp4500_Cover_Mat",
        "sm46_049_ES_VaccineCase01A_C_Mat__Env_Alph",
        "pl2000_Sling_Mat",
    ]
    mdf = _Mdf([
        "pl2000_Body_Mat",
        "pl1000_Boots_Mat",
        "pl1000_Body_Mat",
        "pl2000_Badge_Mat",
        "pl2000_light_Mat",
        "pl2000_Lightglass_Mat",
        "wp4500_Cover_Mat",
        "pl2000_LightDirt_Mat",
        "pl2000_Holsterparts_Mat",
        "pl2000_Button_Mat",
        "pl2000_Bag_Mat",
        "pl2000_Supporter_Mat",
        "pl2000_Sling_Mat",
        "sm46_049_ES_VaccineCase01A_C_Mat__Env_Alpha",
    ])
    mdf.materialList[1].textureList = [_Tex("pl2000_Ouft_ALBM.tex")]
    mdf.materialList[2].textureList = [_Tex("pl2000_Body_ALBM.tex")]
    used = {"pl1000_Body_Mat", "pl1000_Boots_Mat"}
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh_names, used)
    got = [m.materialName for m in mdf.materialList]
    assert len(got) == len(mesh_names)
    assert "pl2000_Body_Mat" not in got
    assert "pl2000_Badge_Mat" not in got
    boots = next(m for m in mdf.materialList if m.materialName == "pl1000_Boots_Mat")
    body = next(m for m in mdf.materialList if m.materialName == "pl1000_Body_Mat")
    assert boots.textureList[0].texturePath == "pl2000_Ouft_ALBM.tex"
    assert body.textureList[0].texturePath == "pl2000_Body_ALBM.tex"
    assert "dropped pl2000_Body_Mat (mesh has no slot)" in notes
    assert "dropped pl2000_Badge_Mat (mesh has no slot)" in notes


def test_punisher_jacket_is_renamed_before_extras_are_dropped():
    """The vest donor has to land on pl1000_Boots_Mat before surplus names go."""
    mesh_names = [
        "pl1000_Body_Mat",
        "pl1000_Boots_Mat",
        "pl2020_Skirt_Mat",
        "pl2000_Supporter_Mat",
    ]
    mdf = _Mdf([
        "pl2020_Boots_Mat",
        "pl2020_Skirt_Mat",
        "pl0000_body_strap_Mat",
        "pl1000_Body_Mat",
        "pl2000_Body_Mat",
        "pl2000_Supporter_Mat",
    ])
    mdf.materialList[0].textureList = [_Tex("pl2900_dress_albm.tex")]
    mdf.materialList[3].textureList = [_Tex("pl2900_Body_ALBM.tex")]
    used = {
        "pl1000_Body_Mat",
        "pl1000_Boots_Mat",
        "pl2020_Skirt_Mat",
        "pl2000_Supporter_Mat",
    }
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh_names, used)
    got = [m.materialName for m in mdf.materialList]
    assert len(got) == len(mesh_names)
    boots = next(m for m in mdf.materialList if m.materialName == "pl1000_Boots_Mat")
    assert boots.textureList[0].texturePath == "pl2900_dress_albm.tex"
    assert "pl2020_Boots_Mat -> pl1000_Boots_Mat (mesh slot had no material)" in notes
    assert "pl2000_Body_Mat" not in got


def test_align_is_noop_when_names_already_match():
    mdf = _Mdf(list(_SRC))
    assert mesh_material_order.align_mdf_names_to_mesh(mdf, _SRC) == []


def test_moto_keeps_authored_material_names():
    """Shared names stay put. The jacket and skirt slots get copies.

    Index rename put the leather on Skin_Mat and the glass shader on the
    jacket. The mesh draws the vest as pl1000_Boots_Mat and the skirt as
    pl2020_Socks_Mat, and neither name is in the MDF. Those two get copies.
    Skin_Mat has no faces, so it is left alone.
    """
    albedos = {
        "pl2020_Boots_Mat": "pl2900_dress_albm.tex",
        "pl2020_Skirt_Mat": "pl2900_Body_ALBM.tex",
        "pl0000_body_strap_Mat": "pl2900_dress3_albm.tex",
        "pl2020_Cardigan_Mat": "pl2900_dress_albm.tex",
        "pl1000_Body_Mat": "pl2900_Body_ALBM.tex",
        "pl2000_Body_Mat": "pl2900_Body_ALBM.tex",
        "pl2000_Supporter_Mat": "pl2900_dress2_albm.tex",
    }
    mdf_names = [
        "pl2020_Boots_Mat",
        "pl2020_Skirt_Mat",
        "pl0000_body_strap_Mat",
        "pl2020_Cardigan_Mat",
        "pl2000_LightDirt_Mat",
        "pl2000_Lightglass_Mat",
        "pl2000_light_Mat",
        "wp4500_Cover_Mat",
        "pl2000_Bag_Mat",
        "sm46_049_ES_VaccineCase01A_A_Mat__Env_Alpha",
        "sm46_049_ES_VaccineCase01A_A_Mat__Env_default",
        "sm46_049_ES_VaccineCase01A_Vaccine_Mat",
        "pl2020_Legholster_Mat",
        "pl1000_Body_Mat",
        "pl2000_Bag_Mat",
        "pl2000_Body_Mat",
        "pl2000_Holsterparts_Mat",
        "pl2000_Props_Mat",
        "pl2000_Sling_Mat",
        "pl2000_Supporter_Mat",
        "sm46_049_ES_VaccineCase01A_C_Mat__Env_Alpha",
    ]
    mesh_names = [
        "Skin_Mat",
        "pl2020_Socks_Mat",
        "pl2020_Skirt_Mat",
        "pl1000_Body_Mat",
        "pl1000_Boots_Mat",
        "pl2020_Cardigan_Mat",
        "pl2000_Props_Mat",
        "pl2000_Holsterparts_Mat",
        "pl2000_Supporter_Mat",
        "pl2020_Legholster_Mat",
        "wp4500_Cover_Mat",
        "pl2000_Bag_Mat",
        "pl2000_Bandage_Mat",
        "pl2000_Sling_Mat",
        "pl2000_light_Mat",
        "pl2000_Lightglass_Mat",
        "pl2000_LightDirt_Mat",
        "sm46_049_ES_VaccineCase01A_Vaccine_Mat",
        "sm46_049_ES_VaccineCase01A_A_Mat__Env_default",
        "sm46_049_ES_VaccineCase01A_A_Mat__Env_Alpha",
        "sm46_049_ES_VaccineCase01A_C_Mat__Env_Alpha",
    ]
    used = {
        "pl1000_Body_Mat",
        "pl1000_Boots_Mat",
        "pl2020_Socks_Mat",
        "pl2000_Supporter_Mat",
    }
    mdf = _Mdf(mdf_names)
    for mat in mdf.materialList:
        albedo = albedos.get(mat.materialName)
        if albedo:
            mat.textureList = [_Tex(albedo)]
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh_names, used)
    got = [m.materialName for m in mdf.materialList]
    assert len(got) == len(mdf_names)
    assert got[0] == "pl1000_Boots_Mat"
    assert got[2] == "pl2020_Socks_Mat"
    assert got[1] == "pl2020_Skirt_Mat"
    assert got[3] == "pl2020_Cardigan_Mat"
    assert "pl2020_Boots_Mat -> pl1000_Boots_Mat (mesh slot had no material)" in notes
    assert "pl0000_body_strap_Mat -> pl2020_Socks_Mat (only unbound clothing material)" in notes
    assert mdf.materialList[0].textureList[0].texturePath == "pl2900_dress_albm.tex"
    assert mdf.materialList[2].textureList[0].texturePath == "pl2900_dress3_albm.tex"


def test_skirt_keeps_the_index_map_when_names_repeat():
    """The drawn skirt has no material. The entry at that index is the stocking map.

    A repeated suit map must not take the skirt name first.
    """
    mesh = [
        "Skin_Mat",
        "pl2020_Socks_Mat",
        "pl2020_Skirt_Mat",
        "pl1000_Body_Mat",
        "pl2000_Holsterparts_Mat",
    ]
    mdf = _Mdf([
        "pl0000_body_strap_Mat",
        "pl2000_Bag_Mat",
        "pl0000_body_strap_Mat",
        "pl1000_Body_Mat",
        "pl2000_Bag_Mat",
    ])
    mdf.materialList[0].textureList = [_Tex("pl2900_dress3_albm.tex")]
    mdf.materialList[1].textureList = [_Tex("pl2900_dress2_albm.tex")]
    mdf.materialList[2].textureList = [_Tex("pl2900_dress3_albm.tex")]
    mdf.materialList[3].textureList = [_Tex("pl2900_Body_ALBM.tex")]
    mdf.materialList[4].textureList = [_Tex("pl2900_dress2_albm.tex")]
    sizes = {
        "pl2900_dress3_albm.tex": 100,
        "pl2900_dress2_albm.tex": 100,
        "pl2900_body_albm.tex": 100,
    }

    def rank(mat) -> int:
        return sizes.get(mesh_material_order._albedo_key(mat), 0)

    used = {"pl2020_Skirt_Mat", "pl1000_Body_Mat", "pl2000_Holsterparts_Mat"}
    mesh_material_order.align_mdf_names_to_mesh(
        mdf, mesh, used, albedo_rank=rank,
    )
    skirt = mdf.materialList[2]
    assert skirt.materialName == "pl2020_Skirt_Mat"
    assert skirt.textureList[0].texturePath == "pl2900_dress3_albm.tex"
    body = next(m for m in mdf.materialList if m.materialName == "pl1000_Body_Mat")
    assert body.textureList[0].texturePath == "pl2900_Body_ALBM.tex"


def test_bunny_eye_slot_does_not_take_the_dress():
    """The ears mesh uses Eyes_In. The only leftover material is the dress.

    Putting that body shader on the eye slot unloads the face file, so the
    head does not draw. The dress stays on its own name.
    """
    mesh_names = [
        "pl1050_Face_Mat",
        "pl1050_Eyelash_Mat",
        "pl1050_Tearline_Mat",
        "pl1050_Eyes_In_Mat",
        "pl1050_Eyes_Out_Mat",
    ]
    mdf = _Mdf([
        "pl1050_Eyelash_Mat",
        "pl1050_Face_Mat",
        "pl2000_Supporter_Mat",
        "pl1050_Eyes_Out_Mat",
        "pl1050_Tearline_Mat",
    ])
    mdf.materialList[0].textureList = [_Tex("pl1070_Hair_ALBA.tex")]
    mdf.materialList[1].textureList = [_Tex("pl1060_Face_ALBM.tex")]
    mdf.materialList[2].textureList = [_Tex("pl2900_dress2_albm.tex")]
    mdf.materialList[3].textureList = [_Tex("pl1050_Eye_Out_NRMR.tex")]
    mdf.materialList[4].textureList = [_Tex("pl1050_Tear.tex")]
    used = set(mesh_names)
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh_names, used)
    got = [m.materialName for m in mdf.materialList]
    assert "pl1050_Eyes_In_Mat" not in got
    assert "pl2000_Supporter_Mat" in got
    assert "pl1050_Face_Mat" in got
    dress = next(m for m in mdf.materialList if m.materialName == "pl2000_Supporter_Mat")
    assert dress.textureList[0].texturePath == "pl2900_dress2_albm.tex"
    assert not any("Eyes_In" in note for note in notes)


def test_sibling_mesh_path(tmp_path):
    mdf = tmp_path / "pl1004.mdf2.10"
    mesh = tmp_path / "pl1004.mesh.1808312334"
    rt = tmp_path / "pl1004.mesh.2109108288"
    mdf.write_bytes(b"x")
    mesh.write_bytes(b"y")
    rt.write_bytes(b"z")
    (tmp_path / "pl1004_blend.mesh.1808312334").write_bytes(b"z")
    assert mesh_material_order.sibling_mesh_path(
        str(mdf), "mesh.2109108288"
    ) == str(rt)
    assert mesh_material_order.sibling_mesh_path(
        str(mdf), "mesh.1808312334"
    ) == str(mesh)
    (tmp_path / "pl1004.mesh.1808312334.1").write_bytes(b"n")
    (tmp_path / "pl1004_lod1.mesh.2109108288").write_bytes(b"l")
    assert mesh_material_order.sibling_mesh_path(
        str(mdf), "mesh.2109108288"
    ) == str(rt)
    assert mesh_material_order.sibling_mesh_path(
        str(mdf), "mesh.1808312334"
    ) == str(mesh)


def test_cut_vaccine_name_is_kept_when_an_unused_name_is_earlier():
    mesh = [
        "pl1000_Body_Mat",
        "sm46_049_ES_VaccineCase01A_C_Mat__Env_Alph",
    ]
    mdf = _Mdf([
        "sm46_049_ES_VaccineCase01A_C_Mat__Env_Alpha",
        "pl2000_Badge_Mat",
        "pl1000_Body_Mat",
    ])
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh)
    got = [m.materialName for m in mdf.materialList]
    assert "pl2000_Badge_Mat" not in got
    assert "sm46_049_ES_VaccineCase01A_C_Mat__Env_Alpha" in got
    assert "dropped pl2000_Badge_Mat (mesh has no slot)" in notes


def test_one_role_donor_is_not_renamed_onto_every_hole():
    """Skirt already disagrees about its slot, so this is not an index rename."""
    mdf = _Mdf(["pl2020_Skirt_Mat", "pl2000_Body_Mat", "pl1000_Other_Mat"])
    for mat in mdf.materialList:
        mat.textureList = [_Tex("dress.tex")]
    notes = mesh_material_order.align_mdf_names_to_mesh(
        mdf,
        ["pl1000_Body_Mat", "pl2020_Body_Mat", "pl2020_Skirt_Mat"],
        {"pl1000_Body_Mat", "pl2020_Body_Mat", "pl2020_Skirt_Mat"},
    )
    got = [m.materialName for m in mdf.materialList]
    assert "pl1000_Body_Mat" in got
    assert "pl2020_Body_Mat" not in got
    assert "pl2000_Body_Mat -> pl1000_Body_Mat (mesh slot had no material)" in notes


def test_longer_latex_list_drops_the_extra_then_keeps_the_dress():
    mesh = [
        "pl5300_Body_Mat",
        "pl5300_Skin_Mat",
        "pl5300_clear_Mat",
        "pl5300_colorclear_Mat",
        "pl5300_Body2_Mat",
    ]
    mdf = _Mdf([
        "pl5300_Body_Mat",
        "pl5300_Skin_Mat",
        "pl1000_Panel_Mat",
        "pl5300_clear_Mat",
        "pl5300_colorclear_Mat",
        "pl1003_Holster_Mat",
    ])
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh)
    assert [m.materialName for m in mdf.materialList] == mesh
    assert "dropped pl1000_Panel_Mat (mesh has no slot)" in notes
    assert "pl1003_Holster_Mat -> pl5300_Body2_Mat (match mesh slot)" in notes


_BATTLESUIT = [
    "pl1001_Gun_Mat",
    "pl1001_Tanktop_Mat",
    "pl1001_Trousers_Mat",
    "pl1001_Boots_Mat",
    "pl1001_Chain_Mat",
    "pl1001_Holster_Mat",
    "pl1001_Body_Mat",
    "pl1001_Sling_Mat",
    "pl1001_Radio_Mat",
    "pl1001_Panel_Mat",
]
_BATTLESUIT_MDF = [
    "pl1001_Body_Mat",
    "pl1001_Boots_Mat",
    "pl1001_Holster_Mat",
    "pl1001_Tanktop_Mat",
    "pl1001_Trousers_Mat",
    "pl1001_Chain_Mat",
    "pl1001_Gun_Mat",
    "pl1001_Sling_Mat",
    "pl1001_Radio_Mat",
    "pl1001_Panel_Mat",
]


def test_duplicate_props_name_keeps_the_suit_map_and_fills_skin():
    """RTX binds one material per name. The white copy must not win."""
    mdf = _Mdf([
        "pl1003_Props_Mat",
        "pl1003_Props_Mat",
        "pl1003_Props_Mat",
        "pl1003_Other_Mat",
    ])
    mdf.materialList[0].textureList = [_Tex("pl1003_Prop1_ALBM.tex")]
    mdf.materialList[1].textureList = [_Tex("pl1003_Prop4_ALBM.tex")]
    mdf.materialList[2].textureList = [_Tex("pl1003_Prop5_ALBM.tex")]
    sizes = {
        "pl1003_prop1_albm.tex": 100,
        "pl1003_prop4_albm.tex": 5000,
        "pl1003_prop5_albm.tex": 5000,
    }

    def rank(mat) -> int:
        return sizes.get(mesh_material_order._albedo_key(mat), 0)

    mesh = [
        "pl1003_Gun_Mat",
        "pl1003_Props_Mat",
        "pl1003_Chain_Mat",
        "pl1003_Skin_Mat",
    ]
    mesh_material_order.align_mdf_names_to_mesh(
        mdf, mesh, {"pl1003_Props_Mat", "pl1003_Skin_Mat"}, albedo_rank=rank,
    )
    by_name = {mat.materialName: mat for mat in mdf.materialList}
    assert by_name["pl1003_Props_Mat"].textureList[0].texturePath.endswith(
        "Prop4_ALBM.tex"
    )
    assert by_name["pl1003_Skin_Mat"].textureList[0].texturePath.endswith(
        "Prop5_ALBM.tex"
    )


def test_last_duplicate_on_the_mesh_slot_does_not_keep_the_small_map():
    """The last copy can sit on the mesh index and still be the placeholder."""
    mdf = _Mdf([
        "pl1003_Props_Mat",
        "pl1003_Gun_Mat",
        "pl1003_Props_Mat",
        "pl1003_Chain_Mat",
    ])
    mdf.materialList[0].textureList = [_Tex("pl1003_Prop4_ALBM.tex")]
    mdf.materialList[2].textureList = [_Tex("pl1003_Prop1_ALBM.tex")]
    sizes = {
        "pl1003_prop4_albm.tex": 5000,
        "pl1003_prop1_albm.tex": 100,
    }

    def rank(mat) -> int:
        return sizes.get(mesh_material_order._albedo_key(mat), 0)

    mesh = [
        "pl1003_Skin_Mat",
        "pl1003_Gun_Mat",
        "pl1003_Props_Mat",
        "pl1003_Chain_Mat",
    ]
    mesh_material_order.align_mdf_names_to_mesh(
        mdf, mesh, {"pl1003_Props_Mat", "pl1003_Skin_Mat"}, albedo_rank=rank,
    )
    by_name = {mat.materialName: mat for mat in mdf.materialList}
    assert by_name["pl1003_Props_Mat"].textureList[0].texturePath.endswith(
        "Prop4_ALBM.tex"
    )


def test_battlesuit_keeps_the_suit_texture_on_the_tanktop_name():
    """The body mesh slot is named Tanktop, and that material has the suit maps.

    Renaming by index put the jacket pants on that slot. The name is what
    RTX looks up, so Tanktop has to keep the top texture and the wet mask.
    """
    mdf = _Mdf(_BATTLESUIT_MDF)
    mdf.materialList[3].textureList = [
        _Tex("pl1001_Top_ALBM.tex"),
        _Tex("pl1001_wetMask_MSK1.tex"),
    ]
    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, _BATTLESUIT)
    suit = next(m for m in mdf.materialList if m.materialName == "pl1001_Tanktop_Mat")
    assert suit.textureList[0].texturePath == "pl1001_Top_ALBM.tex"
    assert suit.textureList[1].texturePath == "pl1001_wetMask_MSK1.tex"
    assert "pl1001_Tanktop_Mat ->" not in " ".join(notes)


def test_alternate_mdf_uses_the_parent_body_mesh(tmp_path):
    body = tmp_path / "pl1001"
    alt = body / "pl1001_01"
    alt.mkdir(parents=True)
    mesh = body / "pl1001.mesh.2109108288"
    classic = body / "pl1001.mesh.1808312334"
    mdf = alt / "pl1001_01.mdf2.10"
    mesh.write_bytes(b"z")
    classic.write_bytes(b"y")
    mdf.write_bytes(b"x")
    assert mesh_material_order.mesh_path_for_mdf(
        str(mdf), "mesh.2109108288"
    ) == str(mesh)
    assert mesh_material_order.mesh_path_for_mdf(
        str(mdf), "mesh.1808312334"
    ) == str(classic)


def test_albedo_rank_uses_the_versioned_file_not_a_longer_stem(tmp_path):
    (tmp_path / "pl1003_prop1_albm.tex.10").write_bytes(b"a" * 10)
    (tmp_path / "pl1003_prop10_albm.tex.10").write_bytes(b"b" * 80)
    mdf = _Mdf(["pl1003_Props_Mat"])
    mdf.materialList[0].textureList = [_Tex("pl1003_Prop1_ALBM.tex")]
    rank = mesh_material_order.albedo_rank_in_folder(str(tmp_path))
    assert rank(mdf.materialList[0]) == 10


def test_index_drop_search_stops_when_the_subset_count_is_huge():
    mesh = [f"slot_{i}" for i in range(10)]
    names = [f"unused_{i}" for i in range(16)]
    notes = mesh_material_order._index_rename_after_dropping_extras(
        _Mdf(names), mesh
    )
    assert notes is None


class _Sub:
    def __init__(self, verts, faces, *, reused=False, linked=None):
        self.vertexPosList = verts
        self.faceList = faces
        self.isReusedMesh = reused
        self.linkedSubMesh = linked


class _Group:
    def __init__(self, subs):
        self.subMeshList = subs


class _Lod:
    def __init__(self, groups):
        self.visconGroupList = groups


class _Parsed:
    def __init__(self, groups):
        self.mainMeshLODList = [_Lod(groups)]
        self.shadowMeshLODList = []
        self.occlusionMeshLODList = []


def test_a_blank_wing_submesh_is_skipped_and_the_next_piece_keeps_its_vertices():
    wing = _Sub([], [])
    body = _Sub([(0, 0, 0)] * 3, [(0, 1, 2)])
    later = _Sub([(1, 0, 0)] * 3, [(0, 1, 2)], reused=True, linked=wing)
    parsed = _Parsed([_Group([body, wing]), _Group([later])])
    assert mesh_material_order.drop_empty_submeshes(parsed) == 1
    assert parsed.mainMeshLODList[0].visconGroupList[0].subMeshList == [body]
    assert later.isReusedMesh is False
    assert later.vertexPosList


def test_a_reused_blank_is_dropped_after_its_source_is():
    wing = _Sub([], [])
    blank = _Sub([], [], reused=True, linked=wing)
    parsed = _Parsed([_Group([wing, blank])])
    assert mesh_material_order.drop_empty_submeshes(parsed) == 2
    assert parsed.mainMeshLODList[0].visconGroupList[0].subMeshList == []


def test_an_env_material_is_not_renamed_onto_a_drawn_slot():
    mesh_names = ["pl1005_Arm_Mat", "pl1005_Body_Mat"]
    mdf = _Mdf(["pl2000_Arm_Mat", "pl1005_Body_Mat"])
    mdf.materialList[0].mmtrPath = "MasterMaterial/Master/Env_Emissive.mmtr"
    notes = mesh_material_order._bind_unmatched_mesh_names(
        mdf, mesh_names, {"pl1005_Arm_Mat", "pl1005_Body_Mat"},
    )
    assert mdf.materialList[0].materialName == "pl2000_Arm_Mat"
    assert not any("Arm" in note and "pl2000_Arm_Mat" in note for note in notes)


def test_a_lamp_does_not_take_the_drawn_arm_slot():
    """The suit shares one albedo. The lamp is the only unique texture.

    Binding Env_Emissive onto the arm makes the whole body draw nothing.
    The leftover clothing entry takes the arm. The lamp takes the unused
    Body name and that clothing shader, so the prefab can look Body up.
    """
    mesh_names = [
        "pl1005_Arm_Mat",
        "pl1005_Body02_Mat",
        "pl1005_Body_Mat",
        "pl1005_Bottom_Mat",
        "pl1005_Foot_Mat",
        "pl1005_Glove_Mat",
        "pl1005_suspenders_Mat",
    ]
    mdf = _Mdf([
        "pl1005_suspenders_Mat",
        "pl1005_Foot_Mat",
        "Body_SM1",
        "pl1005_Glove_Mat",
        "pl1000_Panel_Mat",
        "pl1005_Body02_Mat",
        "pl1005_Bottom_Mat",
    ])
    mdf.materialList[0].mmtrPath = "MasterMaterial/Master/Record_Player.mmtr"
    mdf.materialList[0].textureList = [_Tex("pl1005_body_albm.tex")]
    mdf.materialList[2].textureList = [_Tex("pl1005_body_albm.tex")]
    mdf.materialList[3].textureList = [_Tex("pl1005_body_albm.tex")]
    mdf.materialList[4].textureList = [_Tex("pl1005_lamp_albm.tex")]
    mdf.materialList[4].mmtrPath = "MasterMaterial/Master/Env_Emissive.mmtr"
    used = {"pl1005_Arm_Mat", "pl1005_Glove_Mat"}

    notes = mesh_material_order.align_mdf_names_to_mesh(mdf, mesh_names, used)

    assert mdf.materialList[2].materialName == "pl1005_Arm_Mat"
    assert mdf.materialList[2].textureList[0].texturePath == "pl1005_body_albm.tex"
    assert mdf.materialList[4].materialName == "pl1005_Body_Mat"
    assert mdf.materialList[4].mmtrPath.endswith("Record_Player.mmtr")
    assert mdf.materialList[4].textureList[0].texturePath == "pl1005_body_albm.tex"
    assert any("Body_SM1 -> pl1005_Arm_Mat" in note for note in notes)
    assert any("placeholder uses the clothing shader" in note for note in notes)
    assert not any("Panel" in note and "Arm" in note for note in notes)


def _band_mesh(name: str, height: float, count: int = 30):
    import struct

    class _Element:
        typing = 0
        posStartOffset = 0
        stride = 12

    class _Info:
        materialIndex = 0
        vertexStartIndex = 0

    class _Group:
        vertexInfoList = [_Info()]
        vertexCount = count

    class _Lod:
        meshGroupList = [_Group()]

    class _Lods:
        lodGroupList = [_Lod()]

    class _Buffer:
        vertexElementList = [_Element()]
        vertexBuffer = b"".join(
            struct.pack("<3f", 0.0, height, 0.02) for _ in range(count)
        )

    class _Mesh:
        rawNameList = [name]
        materialNameRemapList = [0]
        lodHeader = _Lods()
        meshBufferHeader = _Buffer()

    return _Mesh()


def test_a_neck_height_outer_eye_is_the_choker():
    assert mesh_material_order.is_neck_band(1.446, 1.513, 408)
    assert mesh_material_order.neck_band_material_names(
        _band_mesh("pl1050_Eyes_Out_Mat", 1.48)
    ) == ["pl1050_Eyes_Out_Mat"]


def test_a_real_cornea_stays_off_the_neck_band_list():
    assert mesh_material_order.is_neck_band(1.581, 1.611, 1762) is False
    assert mesh_material_order.neck_band_material_names(
        _band_mesh("pl1050_Eyes_Out_Mat", 1.60)
    ) == []
    assert mesh_material_order.neck_band_material_names(
        _band_mesh("pl1050_Eyes_Out_Mat", 0.0)
    ) == []


def _face_and_strip(strip_height: float, face_uv_matches: bool = True):
    import struct

    class _Element:
        def __init__(self, typing, offset, stride):
            self.typing = typing
            self.posStartOffset = offset
            self.stride = stride

    class _Info:
        def __init__(self, material_index, start):
            self.materialIndex = material_index
            self.vertexStartIndex = start

    strip_count = 30
    face_count = 3

    class _Group:
        vertexInfoList = [_Info(0, 0), _Info(1, face_count)]
        vertexCount = face_count + strip_count

    class _Lod:
        meshGroupList = [_Group()]

    class _Lods:
        lodGroupList = [_Lod()]

    # Right cheek, left cheek, then the jaw under the right cheek.
    positions = b"".join((
        struct.pack("<3f", 0.2, 1.60, 0.0),
        struct.pack("<3f", -0.2, 1.60, 0.0),
        struct.pack("<3f", 0.2, 1.46, 0.0),
        b"".join(
            struct.pack("<3f", 0.2, strip_height, 0.0) for _ in range(strip_count // 2)
        ),
        b"".join(
            struct.pack("<3f", -0.2, strip_height, 0.0) for _ in range(strip_count // 2)
        ),
    ))
    right = b"\x11\x22\x33\x44"
    left = b"\xaa\xbb\xcc\xdd"
    albedo = right + left + right
    second = albedo if face_uv_matches else b"\x55\x66\x77\x88" * face_count
    uvs = albedo + (b"\x00\x00\x00\x00" * strip_count)

    class _Buffer:
        vertexElementList = [
            _Element(0, 0, 12),
            _Element(2, len(positions), 4),
            _Element(3, len(positions) + len(uvs), 4),
        ]
        vertexBuffer = positions + uvs + second + (b"\x00\x00\x00\x00" * strip_count)

    class _Mesh:
        rawNameList = ["pl1050_Face_Mat", "pl1050_Tearline_Mat"]
        materialNameRemapList = [0, 1]
        lodHeader = _Lods()
        meshBufferHeader = _Buffer()

    return _Mesh()


def test_the_neck_seam_takes_the_cheek_wetmask_uv():
    mesh = _face_and_strip(1.46)
    right = b"\x11\x22\x33\x44"
    left = b"\xaa\xbb\xcc\xdd"
    assert mesh_material_order.pin_neck_wetmask_uvs(mesh) == 30
    start = mesh.meshBufferHeader.vertexElementList[2].posStartOffset
    uv1 = mesh.meshBufferHeader.vertexBuffer
    assert uv1[start:start + 12] == right + left + right
    assert uv1[start + 12:start + 12 + 15 * 4] == right * 15
    assert uv1[start + 12 + 15 * 4:] == left * 15


def test_a_real_secondary_uv_is_not_overwritten():
    mesh = _face_and_strip(1.46, face_uv_matches=False)
    assert mesh_material_order.pin_neck_wetmask_uvs(mesh) == 30
    start = mesh.meshBufferHeader.vertexElementList[2].posStartOffset
    uv1 = mesh.meshBufferHeader.vertexBuffer
    assert uv1[start:start + 12] == b"\x55\x66\x77\x88" * 3


def test_a_real_tearline_keeps_its_own_uv():
    mesh = _face_and_strip(1.60)
    right = b"\x11\x22\x33\x44"
    left = b"\xaa\xbb\xcc\xdd"
    assert mesh_material_order.pin_neck_wetmask_uvs(mesh) == 0
    start = mesh.meshBufferHeader.vertexElementList[2].posStartOffset
    uv1 = mesh.meshBufferHeader.vertexBuffer
    assert uv1[start:start + 12] == right + left + right
    assert uv1.endswith(b"\x00\x00\x00\x00" * 30)


def test_the_neck_record_map_stays_on_the_albedo_uv():
    class _Prop:
        def __init__(self, value):
            self.propName = "Rec_RTTUseSecondaryUV"
            self.propValue = value

    mdf = _Mdf([
        "pl1050_Face_Mat",
        "Body_SM1",
    ])
    mdf.materialList[0].propertyList = [_Prop([1.0])]
    mesh_material_order._assign_neck_bands(
        mdf,
        ["pl1050_Face_Mat", "pl1050_Tearline_Mat"],
        {"pl1050_Tearline_Mat"},
    )
    tear = next(mat for mat in mdf.materialList if mat.materialName.endswith("Tearline_Mat"))
    assert tear.propertyList[0].propValue == [0.0]
    assert mdf.materialList[0].propertyList[0].propValue == [1.0]


def test_the_choker_takes_the_suit_material_and_the_tear_takes_the_face():
    mdf = _Mdf([
        "pl1050_Eyelash_Mat",
        "pl1050_Face_Mat",
        "pl1050_Eyes_In_Mat",
        "pl1005_Glove_Mat",
        "Body_SM1",
    ])
    mdf.materialList[1].textureList = [_Tex("pl1060_Face_ALBM.tex")]
    mdf.materialList[3].textureList = [_Tex("pl1005_Bottom_ALBM.tex")]
    mdf.materialList[4].textureList = [_Tex("pl1005_Body_ALBM.tex")]
    mesh = [
        "pl1050_Face_Mat",
        "pl1050_Eyelash_Mat",
        "pl1050_Tearline_Mat",
        "pl1050_Eyes_In_Mat",
        "pl1050_Eyes_Out_Mat",
    ]
    notes = mesh_material_order.align_mdf_names_to_mesh(
        mdf, mesh, set(mesh),
        neck_bands={"pl1050_Tearline_Mat", "pl1050_Eyes_Out_Mat"},
    )
    by_name = {mat.materialName: mat for mat in mdf.materialList}
    assert mdf.materialList[4].materialName == "pl1050_Eyes_Out_Mat"
    assert mdf.materialList[4].textureList[0].texturePath == "pl1005_Bottom_ALBM.tex"
    assert mdf.materialList[2].materialName == "pl1050_Tearline_Mat"
    assert mdf.materialList[2].textureList[0].texturePath == "pl1060_Face_ALBM.tex"
    assert by_name["pl1050_Eyes_In_Mat"].textureList == []
    assert any("Glove" in note and "Eyes_Out" in note for note in notes)


def _shading_pair(moved: float):
    import struct

    class _Element:
        def __init__(self, typing, start, stride):
            self.typing = typing
            self.posStartOffset = start
            self.stride = stride

    position = struct.pack("<3f", 0.1, 1.5, 0.2)
    tangent = b"\x11" * 8
    uv = b"\x22\x33\x44\x55"
    weight = b"\x66" * 16
    source = position + tangent + uv + weight

    class _Buffer:
        def __init__(self, data):
            self.vertexElementList = [
                _Element(0, 0, 12),
                _Element(1, 12, 8),
                _Element(2, 20, 4),
                _Element(4, 24, 16),
            ]
            self.vertexBuffer = bytearray(data)

    exported = bytearray(source)
    exported[12:20] = b"\x00" * 8
    exported[20:24] = b"\x99\x99\x99\x99"
    exported[24:40] = b"\x00" * 16
    if moved:
        exported[0:12] = struct.pack("<3f", 0.1 + moved, 1.5, 0.2)

    class _Mesh:
        def __init__(self, data):
            self.meshBufferHeader = _Buffer(data)

    return _Mesh(source), _Mesh(exported)


def test_authored_hair_tangents_are_put_back():
    source, exported = _shading_pair(0.0)
    assert mesh_material_order.restore_authored_shading(source, exported) == 1
    got = bytes(exported.meshBufferHeader.vertexBuffer)
    assert got[12:20] == b"\x11" * 8
    assert got[20:24] == b"\x99" * 4
    assert got[24:40] == b"\x00" * 16


def test_a_nudged_vertex_keeps_the_exported_tangents():
    source, exported = _shading_pair(0.002)
    before = bytes(exported.meshBufferHeader.vertexBuffer)
    assert mesh_material_order.restore_authored_shading(source, exported) == 0
    assert bytes(exported.meshBufferHeader.vertexBuffer) == before


def test_a_moved_mesh_keeps_the_exported_tangents():
    source, exported = _shading_pair(0.05)
    before = bytes(exported.meshBufferHeader.vertexBuffer)
    assert mesh_material_order.restore_authored_shading(source, exported) == 0
    assert bytes(exported.meshBufferHeader.vertexBuffer) == before
