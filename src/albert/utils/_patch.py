from copy import deepcopy

from albert.core.session import AlbertSession
from albert.core.shared.models.patch import (
    DTPatchDatum,
    GeneralPatchDatum,
    GeneralPatchPayload,
    PatchDatum,
    PatchPayload,
    PGPatchDatum,
    PGPatchPayload,
)
from albert.resources.data_templates import CurveDataEntityLink, DataColumnValue, DataTemplate
from albert.resources.parameter_groups import (
    DataType,
    EnumValidationValue,
    ParameterGroup,
    ParameterValue,
    ValueValidation,
)
from albert.resources.tags import Tag
from albert.utils.data_template import ensure_data_column_validation


def _parameter_unit_patches(
    initial_parameter_value: ParameterValue, updated_parameter_value: ParameterValue
) -> PGPatchDatum | None:
    """Generate unit patch for a parameter value."""

    if "unit" not in updated_parameter_value.model_fields_set:
        return None
    if initial_parameter_value.unit == updated_parameter_value.unit:
        return None
    if initial_parameter_value.unit is None:
        if updated_parameter_value.unit is not None:
            return PGPatchDatum(
                operation="add",
                attribute="unitId",
                newValue=updated_parameter_value.unit.id,
                rowId=updated_parameter_value.sequence,
            )
    elif updated_parameter_value.unit is None:
        if initial_parameter_value.unit is not None:
            return PGPatchDatum(
                operation="delete",
                attribute="unitId",
                oldValue=initial_parameter_value.unit.id,
                rowId=updated_parameter_value.sequence,
            )
    elif initial_parameter_value.unit.id != updated_parameter_value.unit.id:
        return PGPatchDatum(
            operation="update",
            attribute="unitId",
            oldValue=initial_parameter_value.unit.id,
            newValue=updated_parameter_value.unit.id,
            rowId=updated_parameter_value.sequence,
        )
    return None


def _data_column_unit_patches(
    initial_data_column_value: DataColumnValue, updated_data_column_value: DataColumnValue
) -> DTPatchDatum | None:
    """Generate unit patch for a data column value."""

    if "unit" not in updated_data_column_value.model_fields_set:
        return None
    if initial_data_column_value.unit == updated_data_column_value.unit:
        return None
    elif initial_data_column_value.unit is None:
        if updated_data_column_value.unit is not None:
            return DTPatchDatum(
                operation="add",
                attribute="unit",
                newValue=updated_data_column_value.unit.id,
                colId=initial_data_column_value.sequence,
            )

    elif updated_data_column_value.unit is None:
        if initial_data_column_value.unit is not None:
            return DTPatchDatum(
                operation="delete",
                attribute="unit",
                oldValue=initial_data_column_value.unit.id,
                colId=initial_data_column_value.sequence,
            )
    elif initial_data_column_value.unit.id != updated_data_column_value.unit.id:
        return DTPatchDatum(
            operation="update",
            attribute="unit",
            oldValue=initial_data_column_value.unit.id,
            newValue=updated_data_column_value.unit.id,
            colId=initial_data_column_value.sequence,
        )
    return None


def _parameter_unit_family_patches(
    initial_parameter_value: ParameterValue, updated_parameter_value: ParameterValue
) -> PGPatchDatum | None:
    """Generate a unit family patch for a parameter value."""
    if "unit_family" not in updated_parameter_value.model_fields_set:
        return None
    initial = initial_parameter_value.unit_family
    updated = updated_parameter_value.unit_family
    if initial == updated:
        return None
    if (
        updated is not None
        and "unit" in updated_parameter_value.model_fields_set
        and updated_parameter_value.unit is None
    ):
        raise ValueError("unit_family cannot be added or changed while clearing unit.")
    if initial is None and updated is not None:
        return PGPatchDatum(
            operation="add",
            attribute="unitFamilyId",
            newValue=updated.id,
            rowId=updated_parameter_value.sequence,
        )
    if updated is None and initial is not None:
        if (
            "unit" not in updated_parameter_value.model_fields_set
            or updated_parameter_value.unit is not None
        ):
            raise ValueError("unit_family cannot be removed without also clearing unit.")
        return None
    if initial.id != updated.id:
        return PGPatchDatum(
            operation="update",
            attribute="unitFamilyId",
            oldValue=initial.id,
            newValue=updated.id,
            rowId=updated_parameter_value.sequence,
        )
    return None


def _data_column_unit_family_patches(
    initial_data_column_value: DataColumnValue, updated_data_column_value: DataColumnValue
) -> DTPatchDatum | None:
    """Generate a unit family patch for a data column value."""
    if "unit_family" not in updated_data_column_value.model_fields_set:
        return None
    initial = initial_data_column_value.unit_family
    updated = updated_data_column_value.unit_family
    if initial == updated:
        return None
    if (
        updated is not None
        and "unit" in updated_data_column_value.model_fields_set
        and updated_data_column_value.unit is None
    ):
        raise ValueError("unit_family cannot be added or changed while clearing unit.")
    if initial is None and updated is not None:
        return DTPatchDatum(
            operation="add",
            attribute="unitFamily",
            newValue=updated.id,
            colId=initial_data_column_value.sequence,
        )
    if updated is None and initial is not None:
        if (
            "unit" not in updated_data_column_value.model_fields_set
            or updated_data_column_value.unit is not None
        ):
            raise ValueError("unit_family cannot be removed without also clearing unit.")
        return None
    if initial.id != updated.id:
        return DTPatchDatum(
            operation="update",
            attribute="unitFamily",
            oldValue=initial.id,
            newValue=updated.id,
            colId=initial_data_column_value.sequence,
        )
    return None


def ensure_new_row_unit_pair(value: ParameterValue | DataColumnValue) -> None:
    """Reject a family-only reference on a row being added."""
    if value.unit_family is not None and value.unit is None:
        raise ValueError("unit_family cannot be provided without unit when adding a row.")


def split_unit_pair_replacements(
    patches: list[PatchDatum],
    *,
    unit_attribute: str,
    family_attribute: str,
    row_attribute: str,
) -> tuple[list[PatchDatum], list[PatchDatum], list[PatchDatum]]:
    """Split unit replacements with a family add or update into clear and add phases."""
    candidates: dict[str, dict[str, PatchDatum]] = {}
    for patch in patches:
        row_id = getattr(patch, row_attribute, None)
        if row_id is None:
            continue
        if (
            patch.attribute == unit_attribute
            and patch.operation == "update"
            or patch.attribute == family_attribute
            and patch.operation in {"add", "update"}
        ):
            candidates.setdefault(row_id, {})[patch.attribute] = patch

    replacements = {
        row_id: operations
        for row_id, operations in candidates.items()
        if set(operations) == {unit_attribute, family_attribute}
    }
    if not replacements:
        return patches, [], []

    remaining = []
    for patch in patches:
        row_id = getattr(patch, row_attribute, None)
        selected = replacements.get(row_id, {})
        if patch is selected.get(patch.attribute):
            continue
        remaining.append(patch)

    clears = []
    additions = []
    for operations in replacements.values():
        unit = operations[unit_attribute]
        family = operations[family_attribute]
        clears.append(unit.model_copy(update={"operation": "delete", "new_value": None}))
        additions.extend(
            [
                unit.model_copy(update={"operation": "add", "old_value": None}),
                family.model_copy(update={"operation": "add", "old_value": None}),
            ]
        )
    return remaining, clears, additions


def _parameter_value_patches(
    initial_parameter_value: ParameterValue, updated_parameter_value: ParameterValue
) -> PGPatchDatum | None:
    """Generate a Patch for a parameter value."""

    if "value" not in updated_parameter_value.model_fields_set:
        return None
    if initial_parameter_value.value == updated_parameter_value.value:
        return None
    elif initial_parameter_value.value is None:
        if updated_parameter_value.value is not None:
            return PGPatchDatum(
                operation="add",
                attribute="value",
                newValue=updated_parameter_value.value,
                rowId=updated_parameter_value.sequence,
            )
    elif updated_parameter_value.value is None:
        if initial_parameter_value.value is not None:
            return PGPatchDatum(
                operation="delete",
                attribute="value",
                oldValue=initial_parameter_value.value,
                rowId=updated_parameter_value.sequence,
            )
    elif initial_parameter_value.value != updated_parameter_value.value:
        return PGPatchDatum(
            operation="update",
            attribute="value",
            oldValue=initial_parameter_value.value,
            newValue=updated_parameter_value.value,
            rowId=updated_parameter_value.sequence,
        )
    return None


def _data_column_value_patches(
    initial_data_column_value: DataColumnValue, updated_data_column_value: DataColumnValue
) -> DTPatchDatum | None:
    """Generate a Patch for a data column value."""
    if "value" not in updated_data_column_value.model_fields_set:
        return None
    if initial_data_column_value.value == updated_data_column_value.value:
        return None
    elif initial_data_column_value.value is None:
        if updated_data_column_value.value is not None:
            return DTPatchDatum(
                operation="add",
                attribute="value",
                newValue=updated_data_column_value.value,
                colId=initial_data_column_value.sequence,
            )
    elif updated_data_column_value.value is None:
        if initial_data_column_value.value is not None:
            return DTPatchDatum(
                operation="delete",
                attribute="value",
                oldValue=initial_data_column_value.value,
                colId=initial_data_column_value.sequence,
            )
    elif initial_data_column_value.value != updated_data_column_value.value:
        return DTPatchDatum(
            operation="update",
            attribute="value",
            oldValue=initial_data_column_value.value,
            newValue=updated_data_column_value.value,
            colId=initial_data_column_value.sequence,
        )
    return None


def _data_column_calculation_patches(
    initial_data_column_value: DataColumnValue, updated_data_column_value: DataColumnValue
) -> DTPatchDatum | None:
    """Generate a Patch for a data column calculation."""
    if "calculation" not in updated_data_column_value.model_fields_set:
        return None
    if initial_data_column_value.calculation == updated_data_column_value.calculation:
        return None
    elif initial_data_column_value.calculation is None:
        if updated_data_column_value.calculation is not None:
            return DTPatchDatum(
                operation="add",
                attribute="calculation",
                newValue=updated_data_column_value.calculation,
                colId=initial_data_column_value.sequence,
            )
    elif updated_data_column_value.calculation is None:
        if initial_data_column_value.calculation is not None:
            return DTPatchDatum(
                operation="delete",
                attribute="calculation",
                oldValue=initial_data_column_value.calculation,
                colId=initial_data_column_value.sequence,
            )
    elif initial_data_column_value.calculation != updated_data_column_value.calculation:
        return DTPatchDatum(
            operation="update",
            attribute="calculation",
            oldValue=initial_data_column_value.calculation,
            newValue=updated_data_column_value.calculation,
            colId=initial_data_column_value.sequence,
        )
    return None


def _data_column_hidden_patch(
    initial_data_column_value: DataColumnValue, updated_data_column_value: DataColumnValue
) -> DTPatchDatum | None:
    """Generate a Patch for a data column's hidden flag."""
    if "hidden" not in updated_data_column_value.model_fields_set:
        return None
    if bool(initial_data_column_value.hidden) == bool(updated_data_column_value.hidden):
        return None
    return DTPatchDatum(
        operation="update",
        attribute="hidden",
        old_value=bool(initial_data_column_value.hidden),
        new_value=bool(updated_data_column_value.hidden),
    )


def apply_data_column_hidden(
    *,
    session: AlbertSession,
    data_template_url: str,
    requested: list[DataColumnValue],
    created: list[DataColumnValue],
) -> bool:
    """Apply requested ``hidden`` flags to freshly created data columns.

    The flag is set with a follow-up per-column update after the columns are created.

    Parameters
    ----------
    session : AlbertSession
        The active session.
    data_template_url : str
        URL of the parent data template.
    requested : list[DataColumnValue]
        The columns as they were requested.
    created : list[DataColumnValue]
        The columns as returned by Albert. Matched to ``requested`` by data column ID
        in order, so repeated IDs pair up one-to-one and extra default columns are
        ignored.

    Returns
    -------
    bool
        True if any update was sent.
    """
    available: dict[str, list[DataColumnValue]] = {}
    for made in created:
        if made.data_column_id is not None and made.sequence is not None:
            available.setdefault(made.data_column_id, []).append(made)
    patches = []
    for wanted in requested:
        wanted_id = wanted.data_column_id or (
            wanted.data_column.id if wanted.data_column else None
        )
        matches = available.get(wanted_id) if wanted_id else None
        if not matches:
            continue
        made = matches.pop(0)
        if not wanted.hidden:
            continue
        patches.append(
            GeneralPatchDatum(
                attribute="datacolumn",
                colId=made.sequence,
                actions=[
                    PatchDatum(
                        operation="update", attribute="hidden", old_value=False, new_value=True
                    )
                ],
            )
        )
    if not patches:
        return False
    session.patch(
        data_template_url,
        json=GeneralPatchPayload(data=patches).model_dump(
            mode="json", by_alias=True, exclude_none=True
        ),
    )
    return True


def data_column_validation_patches(
    initial_data_column: DataColumnValue, updated_data_column: DataColumnValue
) -> DTPatchDatum | None:
    """Generate validation patches for a data column."""
    # An unset validation list can still be appended to in place, so only skip it while empty.
    if (
        "validation" not in updated_data_column.model_fields_set
        and not updated_data_column.validation
    ):
        return None
    if initial_data_column.validation == updated_data_column.validation:
        return None
    elif initial_data_column.validation is None and updated_data_column.validation is not None:
        return DTPatchDatum(
            operation="add", attribute="validation", newValue=updated_data_column.validation
        )
    elif updated_data_column.validation is None and initial_data_column.validation is not None:
        return DTPatchDatum(
            operation="delete", attribute="validation", oldValue=initial_data_column.validation
        )
    # We need to clear enum values without modifying anything in memory
    initial_data_column_copy = deepcopy(initial_data_column)
    updated_data_column_copy = deepcopy(updated_data_column)

    if (
        initial_data_column_copy.validation
        and len(initial_data_column_copy.validation) == 1
        and initial_data_column_copy.validation[0].datatype == DataType.ENUM
    ):
        initial_data_column_copy.validation[0].value = None
    if (
        updated_data_column_copy.validation
        and len(updated_data_column_copy.validation) == 1
        and updated_data_column_copy.validation[0].datatype == DataType.ENUM
    ):
        updated_data_column_copy.validation[0].value = None
    if initial_data_column_copy.validation != updated_data_column_copy.validation:
        return DTPatchDatum(
            operation="update",
            attribute="validation",
            oldValue=initial_data_column.validation,
            newValue=updated_data_column.validation,
        )
    return None


def _normalize_curve_links(links: list[CurveDataEntityLink] | None) -> list[CurveDataEntityLink]:
    if links is None:
        return []
    # Sort consistently by (id, axis) for stable comparisons
    return sorted(links, key=lambda x: (x.id, x.axis))


def data_column_curve_data_patches(
    initial_data_column: DataColumnValue, updated_data_column: DataColumnValue
) -> DTPatchDatum | None:
    """Generate curveData patches for a data column."""
    if "curve_data" not in updated_data_column.model_fields_set:
        return None
    initial_links = _normalize_curve_links(initial_data_column.curve_data)
    updated_links = _normalize_curve_links(updated_data_column.curve_data)

    if initial_links == updated_links:
        return None

    if (initial_links is None or len(initial_links) == 0) and len(updated_links) > 0:
        return DTPatchDatum(
            operation="add",
            attribute="curveData",
            newValue=updated_data_column.curve_data,
        )

    if (updated_links is None or len(updated_links) == 0) and len(initial_links) > 0:
        return DTPatchDatum(
            operation="delete",
            attribute="curveData",
            oldValue=initial_data_column.curve_data,
        )

    # Otherwise, update
    return DTPatchDatum(
        operation="update",
        attribute="curveData",
        oldValue=initial_data_column.curve_data,
        newValue=updated_data_column.curve_data,
    )


def _parameter_required_patch(
    initial_parameter_value: ParameterValue, updated_parameter_value: ParameterValue
) -> PGPatchDatum | None:
    """Generate a patch for a parameter required flag."""
    updated_required = updated_parameter_value.required
    if updated_required is None:
        return None
    initial_required = initial_parameter_value.required
    # When `required` was never set, it must be added rather than updated; an
    # `update` is rejected because there is no existing value to match against.
    if initial_required is None:
        return PGPatchDatum(
            operation="add",
            attribute="required",
            newValue=updated_required,
            rowId=updated_parameter_value.sequence,
        )
    if initial_required == updated_required:
        return None
    return PGPatchDatum(
        operation="update",
        attribute="required",
        oldValue=initial_required,
        newValue=updated_required,
        rowId=updated_parameter_value.sequence,
    )


def parameter_validation_patch(
    initial_parameter: ParameterValue, updated_parameter: ParameterValue
) -> PGPatchDatum | None:
    """Generate validation patches for a parameter."""
    if "validation" not in updated_parameter.model_fields_set and not updated_parameter.validation:
        return None

    # We need to clear enum values without modifying anything in memory
    # if initial_parameter.validation == updated_parameter.validation:
    #     return None
    initial_parameter_copy = deepcopy(initial_parameter)
    updated_parameter_copy = deepcopy(updated_parameter)
    if (
        initial_parameter_copy.validation
        and len(initial_parameter_copy.validation) == 1
        and initial_parameter_copy.validation[0].datatype == DataType.ENUM
    ):
        initial_parameter_copy.validation[0].value = None
    if (
        updated_parameter_copy.validation
        and len(updated_parameter_copy.validation) == 1
        and updated_parameter_copy.validation[0].datatype == DataType.ENUM
    ):
        updated_parameter_copy.validation[0].value = None
    # Only return None if validations are truly identical (both structure and datatype)
    if initial_parameter_copy.validation == updated_parameter_copy.validation and (
        (not initial_parameter.validation and not updated_parameter.validation)
        or (len(initial_parameter.validation) == 0 and len(updated_parameter.validation) == 0)
        or (
            initial_parameter.validation
            and updated_parameter.validation
            and len(initial_parameter.validation) > 0
            and len(updated_parameter.validation) > 0
            and initial_parameter.validation[0].datatype
            == updated_parameter.validation[0].datatype
        )
    ):
        return None
    if initial_parameter_copy.validation is None:
        if updated_parameter_copy.validation is not None:
            return PGPatchDatum(
                operation="add",
                attribute="validation",
                newValue=updated_parameter.validation,
                rowId=updated_parameter.sequence,
            )
    elif updated_parameter_copy.validation is None:
        if initial_parameter_copy.validation is not None:
            return PGPatchDatum(
                operation="delete",
                attribute="validation",
                oldValue=initial_parameter.validation,
                rowId=updated_parameter.sequence,
            )
    elif initial_parameter_copy.validation != updated_parameter_copy.validation:
        return PGPatchDatum(
            operation="update",
            attribute="validation",
            newValue=updated_parameter.validation,
            rowId=updated_parameter.sequence,
        )
    return None


def generate_data_column_patches(
    initial_data_column: list[DataColumnValue] | None,
    updated_data_column: list[DataColumnValue] | None,
    *,
    remove_omitted: bool = True,
) -> tuple[list[DTPatchDatum], list[DataColumnValue], dict[str, list[dict]]]:
    """Generate patches for a data column.
    Returns a group of patches as well as the data column values to add/put.

    When ``remove_omitted`` is False, existing columns missing from
    ``updated_data_column`` are kept instead of deleted.
    """
    if initial_data_column is None:
        initial_data_column = []
    if updated_data_column is None:
        updated_data_column = []
    patches = []
    enum_patches = {}
    new_data_columns = [
        x
        for x in updated_data_column
        if x.sequence not in [y.sequence for y in initial_data_column] or not x.sequence
    ]
    deleted_data_columns = (
        [
            x
            for x in initial_data_column
            if x.sequence not in [y.sequence for y in updated_data_column]
        ]
        if remove_omitted
        else []
    )
    updated_data_columns = [
        x for x in updated_data_column if x.sequence in [y.sequence for y in initial_data_column]
    ]
    # TODO: verify and fix deleting multiple data columns in a single update() call.
    # Backend only allows one "datacolumns" delete patch per request; batching all
    # sequences into one oldValue list leaves the removed DataColumn records in a
    # state where a later DELETE /datacolumns/{id} 500s ("reading 'splice'").
    for del_dc in deleted_data_columns:
        patches.append(
            DTPatchDatum(operation="delete", attribute="datacolumns", oldValue=[del_dc.sequence])
        )

    for updated_dc in updated_data_columns:
        these_actions = []
        initial_dc = next(x for x in initial_data_column if x.sequence == updated_dc.sequence)
        # unit_patch = _data_column_unit_patches(initial_dc, updated_dc)
        value_patch = _data_column_value_patches(initial_dc, updated_dc)
        calculation_patch = _data_column_calculation_patches(initial_dc, updated_dc)
        validation_patch = data_column_validation_patches(initial_dc, updated_dc)
        curve_data_patch = data_column_curve_data_patches(initial_dc, updated_dc)
        # if unit_patch:
        #     these_actions.append(unit_patch)
        if value_patch:
            these_actions.append(value_patch)
        if calculation_patch:
            these_actions.append(calculation_patch)
        enum_options_patches = _data_column_enum_option_patches(initial_dc, updated_dc)
        if enum_options_patches is not None:
            enum_patches[updated_dc.sequence] = enum_options_patches
            if enum_options_patches and not _is_enum_validation(initial_dc.validation):
                validation_patch = None
        if validation_patch:
            these_actions.append(validation_patch)
        if curve_data_patch:
            these_actions.append(curve_data_patch)
        hidden_patch = _data_column_hidden_patch(initial_dc, updated_dc)
        if hidden_patch:
            these_actions.append(hidden_patch)
        # actions cannot have colId, so we need to remove it
        for action in these_actions:
            action.colId = None
        if len(these_actions) > 0:
            this_patch = GeneralPatchDatum(
                attribute="datacolumn",
                actions=these_actions,
                colId=updated_dc.sequence,
            )
            patches.append(this_patch)

        unit_patch = _data_column_unit_patches(initial_dc, updated_dc)
        if unit_patch:
            patches.append(unit_patch)
        unit_family_patch = _data_column_unit_family_patches(initial_dc, updated_dc)
        if unit_family_patch:
            patches.append(unit_family_patch)
    return patches, new_data_columns, enum_patches


def _is_enum_validation(validation: list[ValueValidation] | None) -> bool:
    return bool(validation) and validation[0].datatype == DataType.ENUM


def _data_column_enum_option_patches(
    initial_dc: DataColumnValue, updated_dc: DataColumnValue
) -> list[dict] | None:
    """Diff enum options for a column whose updated validation is ENUM, else None.

    Options must go through the enums endpoint, which mints the enum IDs; an inline
    validation patch stores options without IDs, which breaks translations.
    """
    if not _is_enum_validation(updated_dc.validation):
        return None
    existing_enums = (
        initial_dc.validation[0].value if _is_enum_validation(initial_dc.validation) else []
    )
    return generate_enum_patches(
        existing_enums=existing_enums,
        updated_enums=updated_dc.validation[0].value,
    )


def generate_enum_patches(
    existing_enums: list[EnumValidationValue], updated_enums: list[EnumValidationValue]
) -> list[dict]:
    """Generate enum patches for a data column or parameter validation."""

    if existing_enums is None:
        existing_enums = []
    if updated_enums is None:
        updated_enums = []
    existing_enums = [x for x in existing_enums if isinstance(x, EnumValidationValue)]
    updated_enums = [x for x in updated_enums if isinstance(x, EnumValidationValue)]
    existing_lookup = {x.text: x for x in existing_enums}
    existing_ids = {x.id for x in existing_enums if x.id is not None}

    rehydrated_updated_enums = []
    for e in updated_enums:
        if e.id is not None:
            rehydrated_updated_enums.append(e)
            continue
        else:
            # look for the enum in existing_enums
            if e.text in existing_lookup:
                e = existing_lookup[e.text]
            rehydrated_updated_enums.append(e)

    updated_enums = rehydrated_updated_enums
    enums_in_both = [x for x in updated_enums if x.id is not None and x.id in existing_ids]
    if existing_enums == updated_enums:
        return []
    enum_patches = []

    existing_enums_values = [x for x in existing_enums if isinstance(x, EnumValidationValue)]

    enums_in_both = [x for x in enums_in_both if isinstance(x, EnumValidationValue)]

    updated_enum_ids = [x.id for x in updated_enums if x.id is not None]

    deleted_enums = [
        x for x in existing_enums if x.id is not None and x.id not in updated_enum_ids
    ]
    new_enums = [x for x in updated_enums if x.id is None or x.id not in existing_ids]
    enums_with_new_names = []
    for enum_to_check in enums_in_both:
        initial_enum = next(x for x in existing_enums_values if x.id == enum_to_check.id)
        if initial_enum.text != enum_to_check.text:
            enums_with_new_names.append(enum_to_check)

    for new_enum in new_enums:
        enum_patches.append({"operation": "add", "text": new_enum.text})
    for deleted_enum in deleted_enums:
        enum_patches.append({"operation": "delete", "id": deleted_enum.id})
    for updated_enum in enums_with_new_names:
        enum_patches.append(
            {"operation": "update", "id": updated_enum.id, "text": updated_enum.text}
        )

    return enum_patches


def generate_parameter_patches(
    initial_parameters: list[ParameterValue] | None,
    updated_parameters: list[ParameterValue] | None,
    parameter_attribute_name: str = "parameter",
    *,
    remove_omitted: bool = True,
) -> tuple[list[PGPatchDatum], list[ParameterValue], dict[str, list[dict]]]:
    """Generate patches for a parameter.

    When ``remove_omitted`` is False, existing parameters missing from
    ``updated_parameters`` are kept instead of deleted.
    """
    parameter_patches = []
    enum_patches = {}
    if initial_parameters is None:
        initial_parameters = []
    if updated_parameters is None:
        updated_parameters = []

    initial_seq_map = {p.sequence: p for p in initial_parameters if p.sequence}
    sequence_matched = {
        p.sequence for p in updated_parameters if p.sequence and p.sequence in initial_seq_map
    }
    # A group can hold the same parameter on several rows (e.g. two equipment rows), so
    # each entry without a matching sequence claims its own existing row of that
    # parameter: first the row with the same short name, then the next row in order.
    unmatched_by_id: dict[str | None, list[ParameterValue]] = {}
    for p in initial_parameters:
        if p.sequence not in sequence_matched:
            unmatched_by_id.setdefault(p.id, []).append(p)

    claimed: dict[int, ParameterValue] = {}
    unresolved = []
    for index, p_updated in enumerate(updated_parameters):
        if p_updated.sequence and p_updated.sequence in initial_seq_map:
            claimed[index] = initial_seq_map[p_updated.sequence]
            continue
        candidates = unmatched_by_id.get(p_updated.id, [])
        same_name = next((c for c in candidates if c.short_name == p_updated.short_name), None)
        if same_name is not None:
            candidates.remove(same_name)
            claimed[index] = same_name
        else:
            unresolved.append(index)
    for index in unresolved:
        candidates = unmatched_by_id.get(updated_parameters[index].id)
        if candidates:
            claimed[index] = candidates.pop(0)

    updated_param_pairs = []  # tuple of (initial, updated)
    new_parameters = []
    for index, p_updated in enumerate(updated_parameters):
        p_initial = claimed.get(index)
        if p_initial is None:
            new_parameters.append(p_updated)
            continue
        if p_initial.sequence:
            p_updated.sequence = p_initial.sequence
        updated_param_pairs.append((p_initial, p_updated))

    updated_matched_sequences = {p_updated.sequence for _, p_updated in updated_param_pairs}
    deleted_parameters = (
        [p for p in initial_parameters if p.sequence not in updated_matched_sequences]
        if remove_omitted
        else []
    )

    if len(deleted_parameters) > 0:
        parameter_patches.append(
            PGPatchDatum(
                operation="delete",
                attribute=parameter_attribute_name,
                oldValue=[x.sequence for x in deleted_parameters],
            )
        )
    for existing_param, updated_param in updated_param_pairs:
        unit_patch = _parameter_unit_patches(existing_param, updated_param)
        unit_family_patch = _parameter_unit_family_patches(existing_param, updated_param)
        value_patch = _parameter_value_patches(existing_param, updated_param)
        required_patch = _parameter_required_patch(existing_param, updated_param)
        validation_patch = parameter_validation_patch(existing_param, updated_param)

        if unit_patch:
            parameter_patches.append(unit_patch)
        if unit_family_patch:
            parameter_patches.append(unit_family_patch)
        if value_patch:
            parameter_patches.append(value_patch)
        if required_patch:
            parameter_patches.append(required_patch)
        # Check if this parameter will have enum patches
        will_have_enum_patches = (
            updated_param.validation is not None
            and updated_param.validation != []
            and updated_param.validation[0].datatype == DataType.ENUM
        )

        # Only add validation patch if this parameter won't have enum patches
        # (enum patches will handle the validation update)
        if validation_patch and not will_have_enum_patches:
            parameter_patches.append(validation_patch)
        elif validation_patch and will_have_enum_patches:
            pass  # Skipped validation patch (will use enum validation instead)

        if will_have_enum_patches:
            existing = (
                existing_param.validation[0].value
                if existing_param.validation is not None and len(existing_param.validation) > 0
                else []
            )
            enum_patches[updated_param.sequence] = generate_enum_patches(
                existing_enums=existing,
                updated_enums=updated_param.validation[0].value,
            )
    return parameter_patches, new_parameters, enum_patches


def handle_tags(
    existing_tags: list[Tag], updated_tags: list[Tag], attribute_name: str = "tag"
) -> list[PatchDatum]:
    """Handle tags updates."""
    patches = []

    existing_tag_ids = {x.id for x in existing_tags} if existing_tags is not None else set()
    updated_tag_ids = {x.id for x in updated_tags} if updated_tags is not None else set()
    # Add new tags
    for tag in updated_tag_ids - existing_tag_ids:
        patches.append(
            PatchDatum(
                operation="add",
                attribute=attribute_name,
                newValue=tag,
            )
        )

    # Remove old tags
    for tag in existing_tag_ids - updated_tag_ids:
        patches.append(
            PatchDatum(
                operation="delete",
                attribute=attribute_name,
                oldValue=tag,
            )
        )

    return patches


def generate_data_template_patches(
    initial_patches: PatchPayload,
    updated_data_template: DataTemplate,
    existing_data_template: DataTemplate,
    *,
    remove_omitted_rows: bool = True,
    include_tags: bool = True,
):
    """Generate the patches for a data template update.

    Data column and parameter lists on ``updated_data_template`` replace the existing
    rows: listed rows are added or updated, and rows that are not listed are deleted.
    Pass ``remove_omitted_rows=False`` to keep the rows that are not listed.
    """
    updated_data_columns = (
        updated_data_template.data_column_values
        if updated_data_template.data_column_values is not None
        else existing_data_template.data_column_values
    )
    updated_parameters = (
        updated_data_template.parameter_values
        if updated_data_template.parameter_values is not None
        else existing_data_template.parameter_values
    )
    # First handle the data columns
    general_patches = initial_patches
    patches, new_data_columns, data_column_enum_patches = generate_data_column_patches(
        initial_data_column=existing_data_template.data_column_values,
        updated_data_column=updated_data_columns,
        remove_omitted=remove_omitted_rows,
    )

    tag_patches = (
        handle_tags(
            existing_tags=existing_data_template.tags,
            updated_tags=updated_data_template.tags,
            attribute_name="tag",
        )
        if include_tags and "tags" in updated_data_template.model_fields_set
        else []
    )
    # add the general patches
    general_patches.data.extend(patches)
    general_patches.data.extend(tag_patches)

    parameter_patches, new_parameters, parameter_enum_patches = generate_parameter_patches(
        initial_parameters=existing_data_template.parameter_values,
        updated_parameters=updated_parameters,
        parameter_attribute_name="parameters",
        remove_omitted=remove_omitted_rows,
    )

    acl_add_values: list[dict[str, str]] = []
    acl_delete_values: list[dict[str, str]] = []
    if updated_data_template.users_with_access is not None:
        existing_acl = existing_data_template.users_with_access or []
        updated_acl = updated_data_template.users_with_access or []

        # Keep ID order stable while removing duplicates.
        existing_ids = list(
            dict.fromkeys(entry.id for entry in existing_acl if getattr(entry, "id", None))
        )
        updated_ids = list(
            dict.fromkeys(entry.id for entry in updated_acl if getattr(entry, "id", None))
        )

        existing_set = set(existing_ids)
        updated_set = set(updated_ids)
        to_add = updated_set - existing_set
        to_delete = existing_set - updated_set

        acl_add_values = [{"id": entry_id} for entry_id in updated_ids if entry_id in to_add]
        acl_delete_values = [
            {"id": entry_id} for entry_id in existing_ids if entry_id in to_delete
        ]

    return (
        general_patches,
        new_data_columns,
        data_column_enum_patches,
        new_parameters,
        parameter_enum_patches,
        parameter_patches,
        acl_add_values,
        acl_delete_values,
    )


def build_acl_patch_payload(
    *,
    operation: str,
    values: list[dict[str, str]],
) -> GeneralPatchPayload | None:
    """Build a DataTemplate ACL patch payload for add/delete operations."""
    if len(values) == 0:
        return None
    datum_kwargs = {"new_value": values} if operation == "add" else {"old_value": values}
    return GeneralPatchPayload(
        data=[GeneralPatchDatum(attribute="ACL", operation=operation, **datum_kwargs)]
    )


def create_parameters_with_enums(
    *,
    session: AlbertSession,
    parameters_base_url: str,
    patch_url: str,
    parameters: list[ParameterValue],
) -> list[ParameterValue]:
    """Create parameters, including any ENUM validation options.

    Parameters
    ----------
    session : AlbertSession
        The active session.
    parameters_base_url : str
        Base URL for the parameters resource.
    patch_url : str
        URL of the parent resource to patch after enum options are registered.
    parameters : list[ParameterValue]
        Parameters to create.

    Returns
    -------
    list[ParameterValue]
        The created parameters with sequences assigned.
    """
    if not parameters:
        return []

    pending: dict[str, list[EnumValidationValue]] = {}
    payloads: list[dict] = []
    for p in parameters:
        ensure_new_row_unit_pair(p)
        d = p.model_dump(mode="json", by_alias=True, exclude_none=True)
        if (
            p.id is not None
            and p.validation
            and p.validation[0].datatype == DataType.ENUM
            and isinstance(p.validation[0].value, list)
        ):
            pending[p.id] = p.validation[0].value
            d["validation"] = [{"datatype": DataType.STRING}]
        payloads.append(d)

    response = session.put(parameters_base_url, json={"Parameters": payloads})
    returned = [ParameterValue(**x) for x in response.json()["Parameters"]]

    for param in returned:
        enum_values = pending.get(param.id)
        if not enum_values or param.sequence is None:
            continue
        enum_ops = [{"operation": "add", "text": v.text} for v in enum_values]
        returned_enums = session.put(
            f"{parameters_base_url}/{param.sequence}/enums",
            json=enum_ops,
        ).json()
        patch_payload = PGPatchPayload(
            data=[
                PGPatchDatum(
                    operation="update",
                    attribute="enumSequence",
                    rowId=param.sequence,
                    new_value=[{"id": e["id"]} for e in returned_enums],
                )
            ]
        )
        session.patch(
            patch_url,
            json=patch_payload.model_dump(mode="json", by_alias=True, exclude_none=True),
        )

    return returned


def create_data_columns_with_enums(
    *,
    session: AlbertSession,
    data_columns_base_url: str,
    data_template_url: str,
    data_columns: list[DataColumnValue],
) -> list[DataColumnValue]:
    """Create data columns, including any ENUM validation options.

    Parameters
    ----------
    session : AlbertSession
        The active session.
    data_columns_base_url : str
        Base URL for the data columns resource.
    data_template_url : str
        URL of the parent data template.
    data_columns : list[DataColumnValue]
        Data columns to create.

    Returns
    -------
    list[DataColumnValue]
        The created data columns with sequences assigned.
    """
    if not data_columns:
        return []

    pending: dict[str, list[EnumValidationValue]] = {}
    payloads: list[dict] = []
    for col in data_columns:
        ensure_new_row_unit_pair(col)
        ensure_data_column_validation(col)
        d = col.model_dump(
            mode="json",
            by_alias=True,
            exclude_none=True,
            exclude={
                "created",
                "csv_mapping",
                "curve_data",
                "job",
                "name",
                "script",
                "sequence",
                "status",
                "updated",
            },
        )
        if (
            col.data_column_id is not None
            and col.validation
            and col.validation[0].datatype == DataType.ENUM
            and isinstance(col.validation[0].value, list)
        ):
            pending[col.data_column_id] = col.validation[0].value
            d["validation"] = [{"datatype": DataType.STRING}]
        payloads.append(d)

    response = session.put(data_columns_base_url, json={"DataColumns": payloads})
    returned = [DataColumnValue(**x) for x in response.json()["DataColumns"]]
    apply_data_column_hidden(
        session=session,
        data_template_url=data_template_url,
        requested=list(data_columns),
        created=returned,
    )

    for col in returned:
        enum_values = pending.get(col.data_column_id)
        if not enum_values or col.sequence is None:
            continue
        enum_ops = [{"operation": "add", "text": v.text} for v in enum_values]
        returned_enums = session.put(
            f"{data_columns_base_url}/{col.sequence}/enums",
            json=enum_ops,
        ).json()
        patch_payload = GeneralPatchPayload(
            data=[
                GeneralPatchDatum(
                    attribute="datacolumn",
                    colId=col.sequence,
                    actions=[
                        PatchDatum(
                            operation="update",
                            attribute="enumSequence",
                            new_value=[{"id": e["id"]} for e in returned_enums],
                        )
                    ],
                )
            ]
        )
        session.patch(
            data_template_url,
            json=patch_payload.model_dump(mode="json", by_alias=True, exclude_none=True),
        )

    return returned


def generate_parameter_group_patches(
    initial_patches: PatchPayload,
    updated_parameter_group: ParameterGroup,
    existing_parameter_group: ParameterGroup,
    *,
    include_tags: bool = True,
):
    # convert to PGPatchPayload to be able to add PGPatchDatum
    general_patches = PGPatchPayload(data=initial_patches.data)
    parameters_were_set = "parameters" in updated_parameter_group.model_fields_set
    updated_parameters = (
        updated_parameter_group.parameters
        if parameters_were_set or updated_parameter_group.parameters
        else existing_parameter_group.parameters
    )
    parameter_patches, new_parameters, parameter_enum_patches = generate_parameter_patches(
        initial_parameters=existing_parameter_group.parameters,
        updated_parameters=updated_parameters,
        parameter_attribute_name="parameters",
        remove_omitted=parameters_were_set,
    )
    tag_patches = (
        handle_tags(
            existing_tags=existing_parameter_group.tags,
            updated_tags=updated_parameter_group.tags,
            attribute_name="tagId",
        )
        if include_tags and "tags" in updated_parameter_group.model_fields_set
        else []
    )
    # add to the general patches
    general_patches.data.extend(parameter_patches)
    general_patches.data.extend(tag_patches)

    return general_patches, new_parameters, parameter_enum_patches
