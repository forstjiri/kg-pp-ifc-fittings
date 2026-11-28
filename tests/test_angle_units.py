"""Úhlová jednotka: IFC zapisuje Angle ve stupních, ne v radiánech.

Katalog se otevírá sám správně (ifcopenshell bez deklarace předpokládá radiány),
ale po appendu do hostitele s PLANEANGLEUNIT degree se čtou stejná čísla jako
stupně a z plné otáčky 360° je tříska. Test proto kontroluje oba směry.
"""

import ifcopenshell
import ifcopenshell.api
import numpy as np
import pytest

from generate_all import build_preview
from generator import generate_catalogue_library
from grid import build_grid
from kg_generator import kg_items
from pp_generator import pp_items

# (název typu, standard mřížky)
APPENDED_TYPES = (
    ("PP odbočka 45° OD50/50", "pp"),
    ("PP koleno 30° OD50", "pp"),
    ("PP koleno 15° OD75", "pp"),
    ("KG odbočka 45° OD110/110", "kg"),
)


def _revolved_items(element):
    return [item for rep_map in element.RepresentationMaps
            for item in rep_map.MappedRepresentation.Items
            if item.is_a("IfcRevolvedAreaSolid")]


def _bbox(file, item):
    # Knihovna i mřížka mají IfcProjectLibrary, kde kernel deklaraci degree
    # ignoruje; hostitel ji respektuje. Oba případy sjednotí dekódování.
    from ifc_util import revolved_vertices

    vertices, _ = revolved_vertices(file, item)
    return vertices.min(axis=0), vertices.max(axis=0)


def _degree_host():
    """IFC4 hostitel s jednotkami metr + degree (běžná BIM šablona)."""
    host = ifcopenshell.api.run("project.create_file", version="IFC4")
    ifcopenshell.api.run("root.create_entity", host, ifc_class="IfcProject", name="host")
    units = [ifcopenshell.api.run("unit.add_si_unit", host, unit_type=unit_type)
             for unit_type in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")]
    units.append(ifcopenshell.api.run("unit.add_conversion_based_unit", host, name="degree"))
    ifcopenshell.api.run("unit.assign_unit", host, units=units)
    return host


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    """Všechny generované výstupy v dočasném adresáři.

    Knihovny stačí s jedním kolenem — jednotky a zápis Angle procházejí
    stejnou cestou (new_file + lathes_to_ifc) jako u celého sortimentu.
    """
    directory = tmp_path_factory.mktemp("angle-units")
    return {
        "tvarovky-EN1401-1.ifc": generate_catalogue_library(
            [next(item for item in kg_items() if item[0].family == "BEND")],
            directory / "tvarovky-EN1401-1.ifc", name="PVC-U KG"),
        "tvarovky-EN1451-1.ifc": generate_catalogue_library(
            [next(item for item in pp_items() if item[0].family == "BEND")],
            directory / "tvarovky-EN1451-1.ifc", name="PP MASTER 3 PLUS"),
        "preview-kg.ifc": build_preview("kg", directory / "preview-kg.ifc"),
        "preview-pp.ifc": build_preview("pp", directory / "preview-pp.ifc"),
        "grid-kg.ifc": build_grid("kg", directory / "grid-kg.ifc")[0],
        "grid-pp.ifc": build_grid("pp", directory / "grid-pp.ifc")[0],
    }


def _envelope(file, element):
    """Obálka všech revolučních těles typu (jednotlivé oblouky se mohou
    v kernelu lišit orientací, ale plné tělo musí mít stejný rozsah)."""
    boxes = [_bbox(file, item) for item in _revolved_items(element)]
    assert boxes, element.Name
    return (np.min([low for low, _ in boxes], axis=0),
            np.max([high for _, high in boxes], axis=0))


def test_append_into_degree_host_keeps_full_revolved_solids(outputs):
    for name, standard in APPENDED_TYPES:
        grid = ifcopenshell.open(str(outputs[f"grid-{standard}.ifc"]))
        source = next(t for t in grid.by_type("IfcPipeFittingType") if t.Name == name)
        host = _degree_host()
        appended = ifcopenshell.api.run(
            "project.append_asset", host, library=grid, element=source)
        expected = _envelope(grid, source)
        actual = _envelope(host, appended)
        assert np.allclose(expected, actual, atol=0.001), (name, expected, actual)


@pytest.mark.parametrize("filename", sorted((
    "tvarovky-EN1401-1.ifc", "tvarovky-EN1451-1.ifc",
    "preview-kg.ifc", "preview-pp.ifc", "grid-kg.ifc", "grid-pp.ifc",
)))
def test_output_declares_degree_and_writes_angles_in_degrees(outputs, filename):
    file = ifcopenshell.open(str(outputs[filename]))
    assignment = file.by_type("IfcUnitAssignment")[0]
    plane_units = [unit for unit in assignment.Units
                   if getattr(unit, "UnitType", None) == "PLANEANGLEUNIT"]
    assert len(plane_units) == 1, filename
    assert plane_units[0].Name.lower() == "degree", filename
    angles = [solid.Angle for solid in file.by_type("IfcRevolvedAreaSolid")]
    assert angles, filename
    assert all(0 < float(angle) <= 360 for angle in angles), filename
