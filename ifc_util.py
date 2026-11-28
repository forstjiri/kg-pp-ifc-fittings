"""Společné IFC4 entity helpery pro zápis knihoven, nástroje a testy (jednotka mm)."""

import math

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.geom
import numpy as np


def point(file, xyz):
    return file.create_entity("IfcCartesianPoint", Coordinates=tuple(float(v) for v in xyz))


def direction(file, xyz):
    return file.create_entity("IfcDirection", DirectionRatios=tuple(float(v) for v in xyz))


def axis(file, location, axis_dir=None, ref=None):
    fields = {"Location": point(file, location)}
    if axis_dir is not None:
        fields["Axis"] = direction(file, axis_dir)
    if ref is not None:
        fields["RefDirection"] = direction(file, ref)
    return file.create_entity("IfcAxis2Placement3D", **fields)


def placement(file, location, axis_dir=None, ref=None, rel=None):
    fields = {"RelativePlacement": axis(file, location, axis_dir, ref)}
    if rel is not None:
        fields["PlacementRelTo"] = rel
    return file.create_entity("IfcLocalPlacement", **fields)


def new_file(name):
    """(file, project, context) — IFC4, mm, degree, MODEL_VIEW s přesností 1e-5."""
    file = ifcopenshell.api.run("project.create_file", version="IFC4")
    project = ifcopenshell.api.run(
        "root.create_entity", file, ifc_class="IfcProject", name=name
    )
    ifcopenshell.api.run("unit.assign_unit", file)
    # append_asset nepotřebuje převod Angle: stupně + deklarace degree fungují
    # i v hostiteli s PLANEANGLEUNIT degree (bez deklarace by se 6.2832 četlo
    # jako 6.28° místo 360°). První assign_unit jen vytvoří jednotku, druhé ji
    # přidá a zachová délkové/plošné/objemové jednotky.
    degree = ifcopenshell.api.run(
        "unit.add_conversion_based_unit", file, name="degree")
    ifcopenshell.api.run("unit.assign_unit", file, units=[degree])
    model = ifcopenshell.api.run("context.add_context", file, context_type="Model")
    context = ifcopenshell.api.run(
        "context.add_context", file, context_type="Model", context_identifier="Body",
        target_view="MODEL_VIEW", parent=model,
    )
    model.Precision = 1e-5
    project.RepresentationContexts = [model]
    return file, project, context


def declares_degree(file):
    """Soubor deklaruje PLANEANGLEUNIT degree (přes IfcConversionBasedUnit)."""
    return any(
        getattr(unit, "UnitType", None) == "PLANEANGLEUNIT"
        and str(getattr(unit, "Name", "")).lower() == "degree"
        for assignment in file.by_type("IfcUnitAssignment")
        for unit in assignment.Units
    )


def revolved_vertices(file, entity, settings=None):
    """(vrcholy v mm, počet trojúhelníků); pro kernel dekóduje stupně na radiány.

    IfcOpenShell 0.9.0.post1 respektuje deklaraci degree po appendu do projektu,
    ale při přímém vykreslení souboru s IfcProjectLibrary jednotky ignoruje a
    Angle čte jako radiány. Kontrola geometrie proto musí stupně převést zpět;
    na disku zůstávají Angle ve stupních tak, jak je IFC4 s deklarací vyžaduje.
    """
    solids = file.by_type("IfcRevolvedAreaSolid")
    original = ([solid.Angle for solid in solids]
                if file.by_type("IfcProjectLibrary") and declares_degree(file) else None)
    try:
        if original is not None:
            for solid in solids:
                solid.Angle = math.radians(float(solid.Angle))
        shape_ = ifcopenshell.geom.create_shape(settings or ifcopenshell.geom.settings(), entity)
        geometry = getattr(shape_, "geometry", shape_)
        return (np.asarray(geometry.verts).reshape(-1, 3),
                len(geometry.faces) // 3)
    finally:
        if original is not None:
            for solid, angle in zip(solids, original):
                solid.Angle = angle


def shape(file, context, items, rep_type="SweptSolid"):
    return file.create_entity(
        "IfcShapeRepresentation", ContextOfItems=context,
        RepresentationIdentifier="Body", RepresentationType=rep_type, Items=items,
    )


def product(file, context, name, family, items, place, rep_type="SweptSolid"):
    entity = ifcopenshell.api.run(
        "root.create_entity", file, ifc_class="IfcPipeFitting",
        predefined_type=family, name=name,
    )
    if place is not None:
        entity.ObjectPlacement = place
    entity.Representation = file.create_entity(
        "IfcProductDefinitionShape", Representations=[shape(file, context, items, rep_type)]
    )
    return entity


def ref_direction(vector):
    """Stabilní RefDirection pro vnější osu portu/placementu."""
    v = np.asarray(vector, float)
    ref = np.cross(v, (0, 0, 1)) if abs(v[2]) < 0.9 else np.array((1.0, 0.0, 0.0))
    norm = np.linalg.norm(ref)
    return ref / norm if norm > 1e-8 else np.array((1.0, 0.0, 0.0))


def property(file, name, value):
    return file.create_entity(
        "IfcPropertySingleValue", Name=name,
        NominalValue=file.create_entity("IfcText", str(value)),
    )


def pset(file, target, name, values):
    entity = file.create_entity(
        "IfcPropertySet", GlobalId=ifcopenshell.guid.new(), Name=name,
        HasProperties=[property(file, key, value) for key, value in values.items()],
    )
    target.HasPropertySets = tuple(target.HasPropertySets or ()) + (entity,)
    return entity
