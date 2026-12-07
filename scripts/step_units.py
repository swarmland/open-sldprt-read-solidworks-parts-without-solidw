"""Read effective STEP units from the original shape representation contexts."""

import math

from OCP.STEPConstruct import STEPConstruct_UnitContext
from OCP.StepData import StepData_Factors
from OCP.StepRepr import StepRepr_GlobalUnitAssignedContext
from OCP.StepShape import StepShape_ShapeRepresentation
from OCP.TColStd import TColStd_SequenceOfAsciiString


UNIT_NAMES = ("length", "plane_angle", "solid_angle")


def effective_factors(context):
    if not isinstance(context, StepRepr_GlobalUnitAssignedContext):
        get_units = getattr(context, "GlobalUnitAssignedContext", None)
        context = get_units() if get_units is not None else None
    if context is None:
        raise ValueError("Missing STEP shape unit context")

    reader_units = STEPConstruct_UnitContext()
    internal_units = StepData_Factors()
    internal_units.SetCascadeUnit(1.0)  # millimetres
    status = reader_units.ComputeFactors(context, internal_units)
    if status != 0 or not (
        reader_units.LengthDone() and reader_units.PlaneAngleDone() and reader_units.SolidAngleDone()
    ):
        raise ValueError(f"Incomplete or incompatible STEP shape units (status {status})")
    factors = (reader_units.LengthFactor(), reader_units.PlaneAngleFactor(), reader_units.SolidAngleFactor())
    if not all(math.isfinite(factor) and factor > 0 for factor in factors):
        raise ValueError("Expected finite, positive STEP unit conversion factors")
    return factors


def read_units(reader):
    model = reader.StepModel()
    factors = set()
    for index in range(1, model.NbEntities() + 1):
        entity = model.Value(index)
        if isinstance(entity, StepShape_ShapeRepresentation):
            factors.add(effective_factors(entity.ContextOfItems()))
    if not factors:
        raise ValueError("No STEP shape representation unit factors")

    names = [TColStd_SequenceOfAsciiString() for _ in UNIT_NAMES]
    reader.FileUnits(*names)
    return {
        "declared": {
            key: [values.Value(index).ToCString() for index in range(1, values.Length() + 1)]
            for key, values in zip(UNIT_NAMES, names, strict=True)
        },
        "effective_factors": [dict(zip(UNIT_NAMES, row, strict=True)) for row in sorted(factors)],
    }
