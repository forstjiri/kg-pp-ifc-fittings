"""Katalogová data: metadata, počty, kóty a geometrická identita."""

import json
import math
from pathlib import Path

import pytest

import kg_generator
import pp_generator
from swept_geometrie import elbow_lathes, socket_cup_profile, swept_bounds

ROOT = Path(__file__).resolve().parents[1]

# Načtení přes generátory = rozvinutí sdílených hodnot na původní kóty.
KG = kg_generator.load_table()
PP = pp_generator.TABLE


def test_socket_collar_is_a_single_continuous_band():
    elbow, _ = elbow_lathes(45, 110.4)
    for profile in (socket_cup_profile(110.4, 3.3, 126.9, 57, 54.5),
                    elbow.lathes[0].profile):
        radius = max(r for r, _ in profile)
        band = [i for i, (r, _) in enumerate(profile) if r == radius]
        assert len(band) >= 2
        assert band == list(range(band[0], band[-1] + 1))


def test_pp_110_110_45_branch_matches_handbook_socket_dimensions():
    definition, body = next(
        item for item in pp_generator.pp_items()
        if item[0].article == "M3-EA100/100/45"
    )
    bottom = swept_bounds(body)[0][1]
    vertex = body.lathes[-2].location[1]
    spigot, main, branch = definition.ports
    assert spigot.position_mm[1] - bottom == pytest.approx(59)
    assert main.position_mm[1] - bottom == pytest.approx(225 + 60.6)
    assert main.position_mm[1] - main.insertion_mm - vertex == pytest.approx(133)
    assert math.dist(branch.position_mm, (0, vertex, 0)) == pytest.approx(133 + 60.6)
    assert branch.insertion_mm == pytest.approx(60.6)


def test_pp_90_75_45_branch_matches_handbook_socket_dimensions():
    definition, body = next(
        item for item in pp_generator.pp_items(sizes={75, 90})
        if item[0].article == "M3-EA90/70/45"
    )
    bottom = swept_bounds(body)[0][1]
    vertex = body.lathes[-2].location[1]
    spigot, main, branch = definition.ports
    assert spigot.position_mm[1] - bottom == pytest.approx(56)
    assert main.position_mm[1] - bottom == pytest.approx(172 + 56.5)
    assert main.position_mm[1] - main.insertion_mm - vertex == pytest.approx(98)
    assert math.dist(branch.position_mm, (0, vertex, 0)) == pytest.approx(102 + 54.8)
    assert branch.insertion_mm == pytest.approx(54.8)


def test_all_pipelife_branches_use_catalogue_shoulder_dimensions():
    sizes = set(pp_generator.OD)
    fittings = {definition.article: (definition, body)
                for definition, body in pp_generator.pp_items(sizes)}
    socket_depth = {32: 44.9, 40: 50.6, 50: 51.2, 75: 54.8,
                    90: 56.5, 110: 60.6, 125: 66.5, 160: 75.5}
    for row in PP["simple_branches"]:
        if not row["article"].startswith("M3-EA"):
            continue
        definition, body = fittings[row["article"]]
        main, branch = definition.ports[1:]
        main_bottom = body.lathes[0].location[1]
        vertex = body.lathes[-2].location[1]
        l2 = row.get("l2_mm", socket_depth[row["dn_od"]])
        l3 = row.get("l3_mm", socket_depth[row["branch_dn_od"]])
        assert main.position_mm[1] - main_bottom == pytest.approx(row["length_mm"] + l2), row["article"]
        assert main.position_mm[1] - l2 - vertex == pytest.approx(row["z2_mm"]), row["article"]
        assert math.dist(branch.position_mm, (0, vertex, 0)) == pytest.approx(row["z3_mm"] + l3), row["article"]


def test_pestan_chamber_bases_follow_catalogue_dimensions():
    raw = json.loads((ROOT / "data/pestan_sachtova_dna.json").read_text())
    items = {d.article: (d, b) for d, b in kg_generator.pestan_chamber_bases()}
    assert len(items) == 2
    for row in raw["bases"]:
        definition, body = items[row["article"]]
        low, high = swept_bounds(body)
        inlet, outlet, shaft = definition.ports
        assert high[2] - low[2] == pytest.approx(row["H_mm"])
        assert high[1] - low[1] == pytest.approx(row["L_mm"])
        assert inlet.position_mm[2] == pytest.approx(row["H_mm"] - row["H1_mm"])
        assert shaft.position_mm == (0.0, 0.0, float(row["H_mm"]))
        assert inlet.end_type == outlet.end_type == "SOCKET"


def test_kg_catalogue_dimensions():
    assert len(KG["elbows"]) == 15
    assert len({row["article"] for row in KG["elbows"]}) == 15
    assert {row["angle_deg"] for row in KG["elbows"]} == {15, 30, 45, 67, 87}
    assert {row["dn_od"] for row in KG["elbows"]} == {110, 125, 160}
    assert len(KG["branches"]) == 12
    assert len(KG["reducers"]) == 3
    assert len(KG["caps"]) == 3
    assert len(KG["cleanouts"]) == 3
    for group in ("elbows", "branches", "reducers", "caps", "cleanouts"):
        assert all({"status", "source", "series"} <= row.keys() for row in KG[group])


def test_kg_elbow_geometry_identity():
    for dn, radius in ((110, 60), (125, 69), (160, 88)):
        bases = [row["l1_mm"] - radius * math.tan(math.radians(row["angle_deg"]) / 2)
                 for row in KG["elbows"] if row["dn_od"] == dn]
        assert max(bases) - min(bases) <= 2.0, (dn, bases)


def test_pp_rows_have_catalogue_metadata_and_nominal_dn():
    for family in ("elbows", "simple_branches", "reducers", "cleanouts", "caps"):
        for row in PP[family]:
            assert row["status"] == "catalogue"
            assert row["source"].startswith(("handbook 2026, str. ", "brochure str. ",
                                             "HT catalogue "))
            assert row["series"] in ("current", "ostendorf-ht") and "DN" in row
    assert all("branch_DN" in row for row in PP["simple_branches"]
               if row["series"] == "current")


def test_pp_handbook_elbows_and_l1_geometry():
    elbows = PP["elbows"]
    assert {row["angle_deg"] for row in elbows} == {15, 30, 45, 67.5, 87.5}
    assert len({row["article"] for row in elbows}) == len(elbows)
    assert all(row["l1_mm"] == row["length_mm"] - row["z1_mm"] - 7 for row in elbows)
    row = next(r for r in elbows if r["dn_od"] == 110 and r["angle_deg"] == 45)
    assert row["DN"] == 100
    assert (row["length_mm"], row["z1_mm"], row["article"]) == (92, 26, "M3-B100/45")


def test_pp_branch_dimensions_and_counts():
    branches = PP["simple_branches"]
    assert len([r for r in branches if r["angle_deg"] == 45]) == 20
    assert len([r for r in branches if r["angle_deg"] == 67.5]) == 4
    assert len([r for r in branches if r["angle_deg"] == 87.5]) == 19
    branch = next(r for r in branches if (r["dn_od"], r["branch_dn_od"],
                                          r["angle_deg"]) == (110, 50, 87.5))
    assert (branch["length_mm"], branch["z1_mm"], branch["z2_mm"], branch["z3_mm"]) == (
        128, 27, 35, 60)
    assert (branch["DN"], branch["branch_DN"], branch["l1_mm"]) == (100, 50, 59)
    assert PP["legacy_article_examples"]["3496102512"]["series"] == "legacy"


def test_pp_reducers_cleanouts_and_caps():
    assert len(PP["reducers"]) == 13
    assert all(r["large_dn_od"] > r["small_dn_od"] for r in PP["reducers"])
    row = next(r for r in PP["reducers"] if (r["large_dn_od"],
                                             r["small_dn_od"]) == (160, 110))
    assert (row["DN"], row["length_mm"], row["z1_mm"], row["article"]) == (
        150, 120, 39, "M3-R150/100")
    assert {r["dn_od"] for r in PP["cleanouts"]} == {50, 75, 90, 110, 125, 160}
    re110 = next(r for r in PP["cleanouts"] if r["dn_od"] == 110)
    assert (re110["length_mm"], re110["z1_mm"], re110["service_diameter_mm"],
            re110["service_reach_mm"]) == (192, 126, 64, 80)
    assert len(PP["caps"]) == 8
    assert [(r["dn_od"], r["length_mm"]) for r in PP["caps"]] == [
        (32, 33), (40, 39), (50, 39), (75, 39), (90, 42),
        (110, 46), (125, 50), (160, 58),
    ]
