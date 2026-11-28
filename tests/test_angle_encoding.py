"""Úhly v IFC: radiány a žádná deklarovaná úhlová jednotka.

IfcOpenShell 0.9 v souborech s IfcProjectLibrary ignoruje deklarované jednotky
a čte Angle jako radiány. Zápis ve stupních by se v mřížce a v knihovně načetl
jako nesmyslně velký úhel, proto se do výstupů nikdy nezapisuje.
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
def test_angles_are_radians_without_declared_unit(outputs, name):
    file = ifcopenshell.open(str(outputs[name]))
    units = [unit for assignment in file.by_type("IfcUnitAssignment")
             for unit in assignment.Units if unit.UnitType == "PLANEANGLEUNIT"]
    assert not units, f"{name}: zapsána úhlová jednotka {units}"
    angles = [float(solid.Angle) for solid in file.by_type("IfcRevolvedAreaSolid")]
    assert angles, f"{name}: žádné revoluční těleso"
    assert all(0 < angle <= 2 * math.pi + 1e-9 for angle in angles), (
        f"{name}: úhel mimo rozsah (0, 2π] — pravděpodobně zapsaný ve stupních")
