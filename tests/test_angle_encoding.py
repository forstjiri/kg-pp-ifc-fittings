"""Úhly v IFC: radiány s deklarovanou jednotkou, oblouky bez směrové nejednoznačnosti.

IfcOpenShell 0.9 v souborech s IfcProjectLibrary ignoruje deklarované jednotky
a čte Angle jako surové radiány. Revoluce proto musí být kladná a nejvýše 2π;
částečné ohyby se zapisují jako IfcSweptDiskSolid podél křivky, jejíž směr je
dán ořezovými body, ne konvencí kernelu pro kladný úhel.
"""

import math

import ifcopenshell
import pytest

from generate_all import build_preview
from generator import generate_catalogue_library
from grid import build_grid
from kg_generator import kg_items
from pp_generator import pp_items

FILES = (
    "tvarovky-EN1401-1.ifc", "tvarovky-EN1451-1.ifc",
    "preview-kg.ifc", "preview-pp.ifc", "grid-kg.ifc", "grid-pp.ifc",
)


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    directory = tmp_path_factory.mktemp("angle-encoding")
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


@pytest.mark.parametrize("name", FILES)
def test_angle_encoding_and_direction_free_arcs(outputs, name):
    file = ifcopenshell.open(str(outputs[name]))
    units = [unit for assignment in file.by_type("IfcUnitAssignment")
             for unit in assignment.Units if unit.UnitType == "PLANEANGLEUNIT"]
    assert len(units) == 1, f"{name}: chybí nebo duplikuje se úhlová jednotka"
    assert units[0].is_a("IfcSIUnit") and units[0].Name == "RADIAN", (
        f"{name}: úhlová jednotka není RADIAN")
    solids = file.by_type("IfcRevolvedAreaSolid")
    assert solids, f"{name}: žádné revoluční těleso"
    assert all(0 < float(s.Angle) <= 2 * math.pi + 1e-9 for s in solids), (
        f"{name}: úhel mimo rozsah (0, 2π] — pravděpodobně zapsaný ve stupních")
    partial = [float(s.Angle) for s in solids if float(s.Angle) < 2 * math.pi - 1e-6]
    assert not partial, (f"{name}: částečné revoluce {partial} závisí na směru kernelu")
