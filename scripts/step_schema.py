"""Check the generated Part 21 header and Open CASCADE STEP model diagnostics."""

from OCP.APIHeaderSection import APIHeaderSection_MakeHeader
from OCP.StepData import StepData_UndefinedEntity


AP214_SCHEMA = "AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }"
EXPECTED_HEADER = ("HeaderSection_FileDescription", "HeaderSection_FileName", "HeaderSection_FileSchema")


def validate_export_envelope(path):
    with path.open("rb") as source:
        first = next((line.strip() for line in source if line.strip()), b"")
        ended = False
        for row in source:
            line = row.strip()
            if not line:
                continue
            if ended:
                raise ValueError("Unexpected content after generated STEP END-ISO-10303-21;")
            if b"END-ISO-10303-21;" in line.upper():
                if line != b"END-ISO-10303-21;":
                    raise ValueError("Expected generated STEP END-ISO-10303-21; on its own line")
                ended = True
    if first != b"ISO-10303-21;" or not ended:
        raise ValueError("Generated STEP must begin with ISO-10303-21; and end with END-ISO-10303-21;")


def validate_export_model(reader):
    model = reader.StepModel()
    headers = model.Header()
    record_types = []
    headers.Start()
    while headers.More():
        record_types.append(headers.Value().DynamicType().Name())
        headers.Next()
    if tuple(record_types) != EXPECTED_HEADER:
        raise ValueError("Expected one FILE_DESCRIPTION, FILE_NAME and FILE_SCHEMA in the generated STEP header")

    header = APIHeaderSection_MakeHeader(model)
    level = header.ImplementationLevel()
    if level is None or level.ToCString() != "2;1":
        raise ValueError("Expected generated STEP implementation level 2;1")
    identifier = header.SchemaIdentifiersValue(1) if header.NbSchemaIdentifiers() == 1 else None
    if identifier is None or identifier.ToCString() != AP214_SCHEMA:
        raise ValueError(f"Expected generated STEP FILE_SCHEMA to declare {AP214_SCHEMA}")

    failures = []
    warning_count = 0
    diagnostics = reader.WS().ModelCheckList(True)
    diagnostics.Start()
    while diagnostics.More():
        check = diagnostics.Value()
        warning_count += check.NbWarnings()
        for index in range(1, check.NbFails() + 1):
            failures.append(check.CFail(index))
        diagnostics.Next()
    if failures:
        raise ValueError(f"Generated STEP model check failed ({len(failures)} errors): " + " | ".join(failures[:5]))

    for index in range(1, model.NbEntities() + 1):
        entity = model.Value(index)
        if isinstance(entity, StepData_UndefinedEntity):
            raise ValueError(f"Generated STEP contains undefined entity type {entity.StepType()}")

    return {
        "schema": AP214_SCHEMA,
        "implementation_level": "2;1",
        "entities_checked": model.NbEntities(),
        "warning_count": warning_count,
        "model_check": "Open CASCADE complete model diagnostics",
    }
