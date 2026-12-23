"""Utilities for task property data operations."""

from __future__ import annotations

import ast
import math
import mimetypes
import operator
import re
import uuid
import warnings
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import pandas as pd

from albert.collections.attachments import AttachmentCollection
from albert.collections.data_templates import DataTemplateCollection
from albert.collections.files import FileCollection
from albert.core.logging import logger
from albert.core.session import AlbertSession
from albert.core.shared.identifiers import AttachmentId, BlockId, DataTemplateId, TaskId
from albert.core.shared.models.base import EntityLink
from albert.core.shared.models.patch import PatchOperation
from albert.core.utils import find_stack_level
from albert.resources.data_templates import CurveDBMetadata, ImportMode, StorageKeyReference
from albert.resources.files import FileNamespace
from albert.resources.interval_combinations import IntervalCombinationItem
from albert.resources.property_data import (
    CurvePropertyValue,
    CurvePropertyValuePayload,
    ImagePropertyValue,
    ImagePropertyValuePayload,
    PropertyDataPatchDatum,
    PropertyValue,
    ReturnScope,
    TaskDataColumn,
    TaskPropertyCreate,
    TaskPropertyData,
    TaskPropertyRecord,
    Trial,
)
from albert.resources.tasks import PropertyTask
from albert.resources.workflows import Workflow
from albert.utils.data_template import (
    create_curve_import_job,
    derive_curve_csv_mapping,
    exec_curve_script,
    get_script_attachment,
    get_target_data_column,
    prepare_curve_input_attachment,
    validate_data_column_type,
)
from albert.utils.tasks import CSV_EXTENSIONS, fetch_csv_table_rows


def get_task_from_id(*, session: AlbertSession, id: TaskId) -> PropertyTask:
    """Fetch a PropertyTask by id using the task collection."""
    from albert.collections.tasks import TaskCollection

    return TaskCollection(session=session).get_by_id(id=id)


def resolve_return_scope(
    *,
    task_id: TaskId,
    return_scope: ReturnScope,
    inventory_id,
    block_id,
    lot_id,
    prefetched_block: TaskPropertyData | None,
    get_all_task_properties: Callable[..., list[TaskPropertyData]],
    get_task_block_properties: Callable[..., TaskPropertyData],
) -> list[TaskPropertyData]:
    """Resolve the return payload based on scope and cached block data."""
    if return_scope == "task":
        return get_all_task_properties(task_id=task_id)

    if return_scope == "block":
        if prefetched_block is not None:
            return [prefetched_block]
        if inventory_id is None or block_id is None:
            raise ValueError("inventory_id and block_id are required when return_scope='combo'.")
        return [
            get_task_block_properties(
                inventory_id=inventory_id,
                task_id=task_id,
                block_id=block_id,
                lot_id=lot_id,
            )
        ]

    return []


def resolve_image_property_value(
    *, session: AlbertSession, task_id: TaskId, image_value: ImagePropertyValue
) -> dict:
    """Upload an image file and return the resolved payload dict."""
    resolved_path = Path(image_value.file_path).expanduser()
    if not resolved_path.exists() or not resolved_path.is_file():
        raise FileNotFoundError(f"File not found at '{resolved_path}'.")
    upload_ext = resolved_path.suffix.lower()
    if not upload_ext:
        raise ValueError("File extension is required for image property data.")

    upload_key = f"imagedata/original/{task_id}/{uuid.uuid4().hex[:10]}{upload_ext}"
    file_name = resolved_path.name
    content_type = mimetypes.guess_type(file_name)[0] or "application/octet-stream"
    file_collection = FileCollection(session=session)
    with resolved_path.open("rb") as file_handle:
        file_collection.sign_and_upload_file(
            data=file_handle,
            name=upload_key,
            namespace=FileNamespace.RESULT,
            content_type=content_type,
        )

    value = ImagePropertyValuePayload(
        file_name=file_name,
        s3_key=StorageKeyReference(
            original=upload_key,
            thumb=upload_key,
            preview=upload_key,
        ),
    )
    return value.model_dump(by_alias=True, mode="json", exclude_none=True)


def resolve_curve_property_value(
    *,
    session: AlbertSession,
    task_id: TaskId,
    block_id: BlockId | None,
    prop: TaskPropertyCreate,
    curve_value: CurvePropertyValue,
) -> dict:
    """Upload/import curve data and return the resolved payload dict."""
    if block_id is None:
        raise ValueError("block_id is required to import curve data for task properties.")

    data_template_id = resolve_data_template_id(prop=prop)
    data_template = DataTemplateCollection(session=session).get_by_id(id=data_template_id)
    target_column = get_target_data_column(
        data_template=data_template,
        data_template_id=data_template_id,
        data_column_id=prop.data_column.data_column_id,
        data_column_name=None,
    )
    validate_data_column_type(target_column=target_column)
    column_id = target_column.data_column_id
    if column_id is None:
        raise ValueError("Curve data column is missing an identifier.")

    attachment_collection = AttachmentCollection(session=session)
    file_collection = FileCollection(session=session)

    script_attachment_signed_url: str | None = None
    if curve_value.mode is ImportMode.SCRIPT:
        script_attachment, script_extensions = get_script_attachment(
            attachment_collection=attachment_collection,
            data_template_id=data_template_id,
            column_id=column_id,
        )
        if not script_extensions:
            raise ValueError("Script attachment must define allowed extensions.")
        script_attachment_signed_url = script_attachment.signed_url
        allowed_extensions = set(script_extensions)
    else:
        allowed_extensions = set(CSV_EXTENSIONS)

    upload_key = (
        f"curve-input/{task_id}/{block_id}/{data_template_id}/"
        f"{column_id}/{uuid.uuid4().hex[:10]}.csv"
    )
    raw_attachment = prepare_curve_input_attachment(
        attachment_collection=attachment_collection,
        data_template_id=data_template_id,
        column_id=column_id,
        allowed_extensions=allowed_extensions,
        file_path=curve_value.file_path,
        attachment_id=None,
        require_signed_url=curve_value.mode is ImportMode.SCRIPT,
        parent_id=task_id,
        upload_key=upload_key,
    )

    raw_key = raw_attachment.key
    if not raw_key:
        raise ValueError("Curve input attachment does not include an S3 key.")
    if raw_attachment.id is None:
        raise ValueError("Curve input attachment did not return an identifier.")
    resolved_attachment_id = AttachmentId(raw_attachment.id)

    processed_input_key = raw_key
    column_headers: dict[str, str] = {}

    if curve_value.mode is ImportMode.SCRIPT:
        processed_input_key, column_headers = exec_curve_script(
            session=session,
            data_template_id=data_template_id,
            column_id=column_id,
            raw_attachment=raw_attachment,
            file_collection=file_collection,
            script_attachment_signed_url=script_attachment_signed_url,
            task_id=task_id,
            block_id=block_id,
        )
    else:
        table_rows = fetch_csv_table_rows(
            session=session,
            attachment_id=resolved_attachment_id,
            headers_only=True,
        )
        header_row = table_rows[0]
        if not isinstance(header_row, dict):
            raise ValueError("Unexpected CSV header format returned by preview endpoint.")
        column_headers = {
            key: value
            for key, value in header_row.items()
            if isinstance(key, str) and isinstance(value, str) and value
        }

    csv_mapping = derive_curve_csv_mapping(
        target_column=target_column,
        column_headers=column_headers,
        field_mapping=curve_value.field_mapping,
    )

    job_id, partition_uuid, s3_output_key = create_curve_import_job(
        session=session,
        data_template_id=data_template_id,
        column_id=column_id,
        csv_mapping=csv_mapping,
        raw_attachment=raw_attachment,
        processed_input_key=processed_input_key,
        task_id=task_id,
        block_id=block_id,
    )

    table_name = f"{str(data_template_id).lower()}_{str(column_id).lower()}"
    value = CurvePropertyValuePayload(
        file_name=raw_attachment.name or "",
        s3_key=StorageKeyReference(
            s3_input=processed_input_key,
            rawfile=processed_input_key,
            s3_output=s3_output_key,
        ),
        job_id=job_id,
        csv_mapping=csv_mapping,
        athena=CurveDBMetadata(
            table_name=table_name,
            partition_key=partition_uuid,
        ),
    )
    return value.model_dump(by_alias=True, mode="json", exclude_none=True)


def warn_on_duplicate_task_property_targets(*, properties: list[TaskPropertyCreate]) -> None:
    """Warn if two values in one batch target the same cell.

    A cell is identified by interval, data column, column sequence and visible trial
    number. Values that share a cell would overwrite each other, which most often
    happens when several values for one column leave ``visible_trial_number`` unset
    and all default to trial 1.
    """
    seen: set[tuple] = set()
    duplicates: list[str] = []
    for prop in properties:
        key = (
            prop.interval_combination,
            prop.data_column.data_column_id,
            prop.data_column.column_sequence,
            prop.visible_trial_number,
        )
        if key in seen:
            duplicates.append(
                f"interval={key[0]}, data_column={key[1]}, "
                f"column_sequence={key[2]}, visible_trial_number={key[3]}"
            )
        seen.add(key)
    if duplicates:
        warnings.warn(
            "More than one value targets the same interval and trial for a data column, "
            "so one overwrites the other: "
            + "; ".join(duplicates)
            + ". Give each value a distinct visible_trial_number to keep them all.",
            UserWarning,
            stacklevel=find_stack_level(),
        )


def resolve_data_template_id(*, prop: TaskPropertyCreate) -> DataTemplateId:
    """Extract the data template id from a task property."""
    data_template = prop.data_template
    data_template_id = getattr(data_template, "id", None)
    if data_template_id is None and isinstance(data_template, dict):
        data_template_id = data_template.get("id") or data_template.get("albertId")
    if data_template_id is None:
        raise ValueError("data_template is required to import curve data.")
    return data_template_id


def resolve_task_property_payload(
    *,
    session: AlbertSession,
    task_id: TaskId,
    block_id: BlockId | None,
    properties: list[TaskPropertyCreate],
) -> list[dict]:
    """Build POST payloads for task properties, resolving image/curve values."""
    has_curve = any(isinstance(prop.value, CurvePropertyValue) for prop in properties)
    payload = []
    for prop in properties:
        prop_payload = prop.model_dump(exclude_none=True, by_alias=True, mode="json")
        if isinstance(prop.value, ImagePropertyValue):
            prop_payload["value"] = resolve_image_property_value(
                session=session,
                task_id=task_id,
                image_value=prop.value,
            )
        elif isinstance(prop.value, CurvePropertyValue):
            prop_payload["value"] = resolve_curve_property_value(
                session=session,
                task_id=task_id,
                block_id=block_id,
                prop=prop,
                curve_value=prop.value,
            )
        # When any curve property is in the batch, the backend evaluates the array
        # against CurveData (which has additionalProperties: false and does not define DataTemplate).
        # DataTemplate must therefore be stripped from every item in the batch.
        if has_curve:
            prop_payload.pop("DataTemplate", None)
        payload.append(prop_payload)
    return payload


def _is_empty_scalar(value: object) -> bool:
    """Return True for a missing or empty scalar (``None``, ``""``, ``0``, ``False``)."""
    return value is None or value == "" or value == 0


def ensure_patch_has_value(*, patch: PropertyDataPatchDatum) -> None:
    """Raise if a value add or update carries no usable value.

    An add needs a non-empty new value. An update needs a non-empty old or new
    value; an old-value-only update is a valid full clear.
    """
    if patch.attribute != "value":
        return
    if patch.operation == PatchOperation.ADD:
        missing = _is_empty_scalar(patch.new_value)
    elif patch.operation == PatchOperation.UPDATE:
        missing = _is_empty_scalar(patch.new_value) and _is_empty_scalar(patch.old_value)
    else:
        return
    if missing:
        raise ValueError("A value is required when adding or updating property data.")


def resolve_patch_payload(
    *,
    session: AlbertSession,
    task_id: TaskId,
    patch_payload: list[PropertyDataPatchDatum],
) -> list[dict]:
    """Build PATCH payloads."""
    resolved_payload = []
    for patch in patch_payload:
        ensure_patch_has_value(patch=patch)
        if isinstance(patch.new_value, ImagePropertyValue | CurvePropertyValue):
            raise ValueError(
                "Update ImagePropertyValue and CurvePropertyValue via "
                "update_or_create_task_properties."
            )
        resolved_payload.append(patch.model_dump(exclude_none=True, by_alias=True, mode="json"))
    return resolved_payload


def _get_column_map(
    *, dataframe: pd.DataFrame, property_data: TaskPropertyData
) -> dict[str, PropertyValue]:
    """Map dataframe columns to property data columns for bulk loads."""
    data_col_info = property_data.data[0].trials[0].data_columns
    column_map: dict[str, PropertyValue] = {}
    for col in dataframe.columns:
        column = [x for x in data_col_info if x.name == col]
        if len(column) == 1:
            column_map[col] = column[0]
        else:
            raise ValueError(
                f"Column '{col}' not found in block data columns or multiple matches found."
            )
    return column_map


def _df_to_task_prop_create_list(
    *,
    dataframe: pd.DataFrame,
    column_map: dict[str, PropertyValue],
    data_template_id: DataTemplateId,
    interval: str,
) -> list[TaskPropertyCreate]:
    """Convert a dataframe into TaskPropertyCreate entries."""
    task_prop_create_list: list[TaskPropertyCreate] = []
    for i, row in dataframe.iterrows():
        for col_name, col_info in column_map.items():
            if col_name not in dataframe.columns:
                raise ValueError(f"Column '{col_name}' not found in DataFrame.")

            task_prop_create_list.append(
                TaskPropertyCreate(
                    data_column=TaskDataColumn(
                        data_column_id=col_info.id,
                        column_sequence=col_info.sequence,
                    ),
                    value=str(row[col_name]),
                    visible_trial_number=i + 1,
                    interval_combination=interval,
                    data_template=EntityLink(id=data_template_id),
                )
            )
    return task_prop_create_list


def _stored_intervals(*, existing_data_rows: TaskPropertyData) -> set[str]:
    return {interval.interval_combination for interval in existing_data_rows.data}


def needs_stored_interval_ids(
    *, properties: list[TaskPropertyCreate], existing_data_rows: TaskPropertyData
) -> bool:
    """Return whether any property may name a stored child workflow by another form.

    True when the block stores its intervals by child workflow ID (``WFL...``) and a
    property gives an interval that is not stored and is not itself a child workflow ID,
    such as a ROW chain or an interval barcode.
    """
    stored = _stored_intervals(existing_data_rows=existing_data_rows)
    if not any(is_child_workflow_interval(interval) for interval in stored):
        return False
    return any(
        prop.interval_combination not in stored
        and not is_child_workflow_interval(prop.interval_combination)
        for prop in properties
    )


def use_stored_interval_ids(
    *,
    properties: list[TaskPropertyCreate],
    existing_data_rows: TaskPropertyData,
    combinations: Iterable[IntervalCombinationItem],
) -> list[TaskPropertyCreate]:
    """Give each property the interval ID its block stores, so existing trials match.

    A property whose interval is a ROW chain or interval barcode of one of
    ``combinations`` gets that combination's child workflow ID, when the block stores
    results under it. Other properties are returned unchanged.
    """
    stored = _stored_intervals(existing_data_rows=existing_data_rows)
    child_workflow_ids: dict[str, str] = {}
    for combination in combinations:
        if not combination.id or combination.id not in stored:
            continue
        for other_form in (combination.interval_row_key, combination.interval_barcode):
            if other_form:
                child_workflow_ids[other_form] = combination.id

    resolved = []
    for prop in properties:
        interval = prop.interval_combination
        if interval not in stored:
            # ROW chains follow Albert ID uppercasing; barcodes are case-sensitive.
            key = interval.upper() if _ROW_CHAIN_RE.fullmatch(interval.upper()) else interval
            if key in child_workflow_ids:
                prop = prop.model_copy(update={"interval_combination": child_workflow_ids[key]})
        resolved.append(prop)
    return resolved


def form_existing_row_value_patches(
    *,
    session: AlbertSession,
    task_id: TaskId,
    block_id: BlockId,
    existing_data_rows: TaskPropertyData,
    properties: list[TaskPropertyCreate],
):
    """Split incoming properties into patches vs new rows."""
    patches = []
    new_properties = []

    for prop in properties:
        if "value" not in prop.model_fields_set:
            continue
        resolved_trial_number = resolve_trial_number(
            prop=prop,
            existing_data_rows=existing_data_rows,
        )
        if resolved_trial_number is None:
            if prop.value is not None:
                new_properties.append(prop)
            continue

        prop_patches = process_property(
            session=session,
            task_id=task_id,
            block_id=block_id,
            prop=prop,
            existing_data_rows=existing_data_rows,
            trial_number=resolved_trial_number,
        )
        if prop_patches is not None:
            if prop_patches:
                patches.extend(prop_patches)
            continue
        if prop.value is not None:
            new_properties.append(
                prepare_new_task_property(
                    prop=prop,
                    existing_data_rows=existing_data_rows,
                    trial_number=resolved_trial_number,
                )
            )

    return patches, new_properties


def trial_has_recorded_data(
    *,
    existing_data_rows: TaskPropertyData,
    interval_combination: str,
    trial_number: int,
) -> bool:
    """Return True if the trial already has at least one stored property-data value."""
    trial = get_on_platform_row(
        existing_data_rows=existing_data_rows,
        interval_combination=interval_combination,
        trial_number=trial_number,
    )
    if trial is None:
        return False
    return any(col.property_data is not None for col in trial.data_columns)


def stored_trial_number(*, trial: Trial) -> int:
    """Return the trial number used when writing a value onto this row.

    A row's displayed number can differ from the number that identifies the
    stored trial. Use the stored number when it is present.
    """
    raw = trial.back_end_trial_number
    if raw is None:
        return trial.trial_number
    try:
        return int(raw)
    except (TypeError, ValueError):
        return trial.trial_number


def _targets_column(*, data_column: PropertyValue, prop: TaskPropertyCreate) -> bool:
    """Return True when a block column is the one a write is aimed at."""
    column_id = prop.data_column.data_column_id
    sequence = prop.data_column.column_sequence
    unique_id = f"{column_id}#{sequence}"
    if data_column.data_column_unique_id == unique_id:
        return True
    return data_column.id == column_id and data_column.sequence == sequence


def prepare_new_task_property(
    *,
    prop: TaskPropertyCreate,
    existing_data_rows: TaskPropertyData,
    trial_number: int | None,
) -> TaskPropertyCreate:
    """Keep trial_number only when it refers to a trial that already has stored data.

    A block listing can include an empty placeholder trial. That placeholder is
    not a stored trial, so trial_number is omitted and a new trial is created.
    If the trial already has data, trial_number is the stored trial number so a
    missing column is added to that trial.
    """
    if trial_number is None:
        return prop
    if trial_has_recorded_data(
        existing_data_rows=existing_data_rows,
        interval_combination=prop.interval_combination,
        trial_number=trial_number,
    ):
        row = get_on_platform_row(
            existing_data_rows=existing_data_rows,
            interval_combination=prop.interval_combination,
            trial_number=trial_number,
        )
        stored = stored_trial_number(trial=row) if row is not None else trial_number
        if prop.trial_number == stored:
            return prop
        return prop.model_copy(update={"trial_number": stored})
    if prop.trial_number is None:
        return prop
    return prop.model_copy(update={"trial_number": None})


def _trials_for_interval(
    *, existing_data_rows: TaskPropertyData, interval_combination: str
) -> list[Trial]:
    for interval in existing_data_rows.data:
        if interval.interval_combination == interval_combination:
            return list(interval.trials)
    return []


def process_property(
    *,
    session: AlbertSession,
    task_id: TaskId,
    block_id: BlockId,
    prop: TaskPropertyCreate,
    existing_data_rows: TaskPropertyData,
    trial_number: int,
) -> list | None:
    """Resolve patches for a property against existing trials."""
    trials = _trials_for_interval(
        existing_data_rows=existing_data_rows,
        interval_combination=prop.interval_combination,
    )
    # The displayed trial number wins. The stored number is the fallback for
    # callers that already passed it.
    chosen = [trial for trial in trials if trial.trial_number == trial_number]
    if not chosen:
        chosen = [trial for trial in trials if stored_trial_number(trial=trial) == trial_number]
    for trial in chosen:
        trial_patches = process_trial(
            session=session,
            task_id=task_id,
            block_id=block_id,
            trial=trial,
            prop=prop,
        )
        if trial_patches is not None:
            return trial_patches

    return None


def resolve_trial_number(
    *, prop: TaskPropertyCreate, existing_data_rows: TaskPropertyData
) -> int | None:
    """Resolve the trial number for a property using visible trial numbers."""
    if prop.trial_number is not None:
        return prop.trial_number

    visible_trial_number = prop.visible_trial_number
    if visible_trial_number is None:
        return None
    if isinstance(visible_trial_number, str):
        try:
            visible_trial_number = int(visible_trial_number)
        except ValueError:
            return None

    matching_trials = []
    for interval in existing_data_rows.data:
        if interval.interval_combination != prop.interval_combination:
            continue
        for trial in interval.trials:
            if trial.visible_trial_number == visible_trial_number:
                matching_trials.append(trial.trial_number)

    if len(matching_trials) == 1:
        return matching_trials[0]
    return None


def process_trial(
    *,
    session: AlbertSession,
    task_id: TaskId,
    block_id: BlockId,
    trial: Trial,
    prop: TaskPropertyCreate,
) -> list | None:
    """Generate patch operations for a trial's matching data column."""
    if "value" not in prop.model_fields_set:
        return []
    for data_column in trial.data_columns:
        if (
            _targets_column(data_column=data_column, prop=prop)
            and data_column.property_data is not None
        ):
            if isinstance(prop.value, CurvePropertyValue):
                resolved_value = resolve_curve_property_value(
                    session=session,
                    task_id=task_id,
                    block_id=block_id,
                    prop=prop,
                    curve_value=prop.value,
                )
                return [
                    PropertyDataPatchDatum(
                        id=data_column.property_data.id,
                        operation=PatchOperation.UPDATE,
                        attribute="value",
                        new_value=resolved_value,
                        old_value=data_column.property_data.value,
                    )
                ]
            if isinstance(prop.value, ImagePropertyValue):
                resolved_value = resolve_image_property_value(
                    session=session,
                    task_id=task_id,
                    image_value=prop.value,
                )
                return [
                    PropertyDataPatchDatum(
                        id=data_column.property_data.id,
                        operation=PatchOperation.UPDATE,
                        attribute="value",
                        new_value=resolved_value,
                        old_value=data_column.property_data.value,
                    )
                ]
            if prop.value is None:
                if data_column.property_data.value is None:
                    return []
                return [
                    PropertyDataPatchDatum(
                        id=data_column.property_data.id,
                        operation=PatchOperation.UPDATE,
                        attribute="value",
                        old_value=data_column.property_data.value,
                    )
                ]
            if data_column.property_data.value == prop.value:
                return []
            return [
                PropertyDataPatchDatum(
                    id=data_column.property_data.id,
                    operation=PatchOperation.UPDATE,
                    attribute="value",
                    new_value=prop.value,
                    old_value=data_column.property_data.value,
                )
            ]

    return None


def form_calculated_task_property_patches(
    *, existing_data_rows: TaskPropertyData, properties: list[TaskPropertyCreate]
):
    """Build patches for calculated columns after property updates."""
    patches = []
    covered_interval_trials = set()
    first_row_data_column = existing_data_rows.data[0].trials[0].data_columns
    columns_used_in_calculations = get_all_columns_used_in_calculations(
        first_row_data_column=first_row_data_column
    )
    for posted_prop in properties:
        trial_number = posted_prop.trial_number
        if trial_number is None:
            trial_number = resolve_trial_number(
                prop=posted_prop,
                existing_data_rows=existing_data_rows,
            )
        if trial_number is None:
            continue
        this_interval_trial = f"{posted_prop.interval_combination}-{trial_number}"
        if (
            this_interval_trial in covered_interval_trials
            or posted_prop.data_column.column_sequence not in columns_used_in_calculations
        ):
            continue
        on_platform_row = get_on_platform_row(
            existing_data_rows=existing_data_rows,
            trial_number=trial_number,
            interval_combination=posted_prop.interval_combination,
        )
        if on_platform_row is not None:
            these_patches = generate_data_patch_payload(trial=on_platform_row)
            patches.extend(these_patches)
        covered_interval_trials.add(this_interval_trial)
    return patches


def get_on_platform_row(
    *, existing_data_rows: TaskPropertyData, interval_combination: str, trial_number: int
):
    """Find the matching trial row by interval and trial number."""
    for interval in existing_data_rows.data:
        if interval.interval_combination == interval_combination:
            for trial in interval.trials:
                if trial.trial_number == trial_number:
                    return trial
    return None


def get_columns_used_in_calculation(*, calculation: str | None, used_columns: set[str]):
    """Collect column identifiers referenced in a calculation string."""
    if calculation is None:
        return used_columns
    column_pattern = r"COL\d+"
    matches = re.findall(column_pattern, calculation)
    used_columns.update(set(matches))
    return used_columns


def get_all_columns_used_in_calculations(*, first_row_data_column: list):
    """Aggregate column identifiers used in calculation fields."""
    used_columns = set()
    for calc in [x.calculation for x in first_row_data_column]:
        used_columns = get_columns_used_in_calculation(calculation=calc, used_columns=used_columns)
    return used_columns


_ALLOWED_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_ALLOWED_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_ALLOWED_FUNCS: dict[str, tuple[Callable[..., float], int]] = {
    "log10": (math.log10, 1),
    "ln": (math.log, 1),
    "sqrt": (math.sqrt, 1),
    "pi": (lambda: math.pi, 0),
}
_ALLOWED_NAMES = {"pi": math.pi}


def _safe_eval_math(*, expression: str) -> float:
    """Safely evaluate supported math expressions."""
    parsed = ast.parse(expression, mode="eval")

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int | float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
            return _ALLOWED_BINOPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARYOPS:
            return _ALLOWED_UNARYOPS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise ValueError("Unsupported function call.")
            func_name = node.func.id
            if func_name not in _ALLOWED_FUNCS:
                raise ValueError("Unsupported function.")
            if node.keywords:
                raise ValueError("Keyword arguments are not supported.")
            func, arity = _ALLOWED_FUNCS[func_name]
            if len(node.args) != arity:
                raise ValueError("Unsupported function arity.")
            if arity == 0:
                return func()
            return func(_eval(node.args[0]))
        if isinstance(node, ast.Name):
            if node.id in _ALLOWED_NAMES:
                return _ALLOWED_NAMES[node.id]
            raise ValueError("Unsupported name.")
        raise ValueError("Unsupported expression.")

    return _eval(parsed)


def evaluate_calculation(*, calculation: str, column_values: dict) -> float | None:
    """Evaluate a calculation expression against column values."""
    calculation = calculation.lstrip("=")
    try:
        if column_values:
            escaped_cols = [re.escape(col) for col in column_values]
            pattern = re.compile(rf"\b({'|'.join(escaped_cols)})\b")

            def repl(match: re.Match) -> str:
                """Replace column tokens with values in a calculation expression."""
                col = match.group(0)
                return str(column_values.get(col, match.group(0)))

            calculation = pattern.sub(repl, calculation)

        calculation = calculation.replace("^", "**")
        return _safe_eval_math(expression=calculation)
    except Exception as e:
        logger.info(
            "Error evaluating calculation '%s': %s. Likely do not have all values needed.",
            calculation,
            e,
        )
        return None


def generate_data_patch_payload(*, trial: Trial) -> list[PropertyDataPatchDatum]:
    """Generate patch payloads for calculated columns in a trial."""
    column_values = {
        col.sequence: col.property_data.value
        for col in trial.data_columns
        if col.property_data is not None
    }

    patch_data = []
    for column in trial.data_columns:
        if column.calculation and column.property_data is not None:
            recalculated_value = evaluate_calculation(
                calculation=column.calculation, column_values=column_values
            )
            if recalculated_value is not None:
                if column.property_data.value is None:
                    patch_data.append(
                        PropertyDataPatchDatum(
                            id=column.property_data.id,
                            operation=PatchOperation.ADD,
                            attribute="value",
                            new_value=recalculated_value,
                            old_value=None,
                        )
                    )
                elif str(column.property_data.value) != str(recalculated_value):
                    patch_data.append(
                        PropertyDataPatchDatum(
                            id=column.property_data.id,
                            operation=PatchOperation.UPDATE,
                            attribute="value",
                            new_value=recalculated_value,
                            old_value=column.property_data.value,
                        )
                    )

    return patch_data


def _setpoint_display_value(value: Any) -> str | None:
    """Reduce a setpoint or interval value to a plain string for tabular output."""
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    if isinstance(value, dict):
        return str(value.get("name") or value.get("id") or value)
    return getattr(value, "name", None) or getattr(value, "id", None) or str(value)


def build_interval_setpoint_map(
    *, workflow: Workflow, interval_ids: Iterable[str] = ()
) -> dict[str, dict[str, str]]:
    """Map each interval ID of a workflow to the parameter setpoints it represents.

    Combines the parameters the interval varies with the workflow's fixed setpoints, so
    each entry is the complete set of conditions for that interval. The ``"default"``
    key holds the fixed setpoints alone, for blocks with no intervalized parameters.

    Only ROW-chain interval IDs are resolved. On tenants with increased intervals, data
    is addressed by child workflow ID; translate those to their ROW chain first (see
    [`get_block_combinations`][albert.collections.tasks.TaskCollection.get_block_combinations]).

    Parameters
    ----------
    workflow : Workflow
        A fully populated workflow, as returned by
        [`get_by_id`][albert.collections.workflows.WorkflowCollection.get_by_id].
    interval_ids : Iterable[str], optional
        Additional ROW chains to resolve when the workflow does not include its
        combinations, or returns an empty combination list. Defaults to none.

    Returns
    -------
    dict[str, dict[str, str]]
        Interval ID to a mapping of parameter name to value.
    """
    fixed: dict[str, str] = {}
    varied: dict[str, tuple[str, str]] = {}

    for group in workflow.parameter_group_setpoints or []:
        for setpoint in group.parameter_setpoints or []:
            name = setpoint.name or setpoint.short_name or setpoint.parameter_id
            if not name:
                continue
            if setpoint.intervals:
                for interval in setpoint.intervals:
                    if interval.row_id:
                        value = _setpoint_display_value(interval.value)
                        varied[interval.row_id] = (name, "" if value is None else value)
            else:
                value = _setpoint_display_value(setpoint.value)
                if value is not None:
                    fixed[name] = value

    interval_map: dict[str, dict[str, str]] = {"default": dict(fixed)}

    # An interval ID is a chain of the row IDs of each varied parameter, joined with "X".
    chains = {c.interval_id for c in (workflow.interval_combinations or []) if c.interval_id}
    chains.update(varied)
    chains.update(interval_ids)
    for interval_id in chains:
        setpoints = dict(fixed)
        resolved = True
        for row_id in interval_id.split("X"):
            if row_id not in varied:
                resolved = False
                break
            name, value = varied[row_id]
            setpoints[name] = value
        if resolved:
            interval_map[interval_id] = setpoints

    return interval_map


def map_block_final_workflows(*, task: PropertyTask) -> dict[str, Workflow | EntityLink]:
    """Map each block ID of a task to that block's FINAL workflow.

    The property data endpoints do not return the workflows, so the block is the only
    place to learn which workflow's setpoints apply to a block's results.
    """
    mapping: dict[str, Workflow | EntityLink] = {}
    for block in getattr(task, "blocks", None) or []:
        workflow = getattr(block, "workflow", None)
        candidates = workflow if isinstance(workflow, list) else [workflow]
        chosen = None
        for candidate in candidates:
            if candidate is None:
                continue
            if str(getattr(candidate, "category", "") or "").upper() == "FINAL":
                chosen = candidate
                break
            chosen = chosen or candidate
        if chosen is not None:
            mapping[block.id] = chosen
    return mapping


_CHILD_WORKFLOW_ID_RE = re.compile(r"^WFL\d+$")
_ROW_CHAIN_RE = re.compile(r"^ROW\d+(?:XROW\d+)*$")


def is_child_workflow_interval(interval_id: str | None) -> bool:
    """Return whether an interval ID is a child workflow ID (``WFL...``).

    Tenants with increased intervals report each interval of an intervalized block as
    the child workflow holding that combination, instead of its ROW chain.
    """
    return bool(interval_id) and _CHILD_WORKFLOW_ID_RE.fullmatch(interval_id) is not None


def flatten_task_property_data(
    *,
    block: TaskPropertyData,
    task_id: TaskId,
    workflow_id: str | None,
    workflow_name: str | None,
    interval_setpoints: dict[str, dict[str, str]],
    interval_descriptions: dict[str, str],
    interval_row_keys: dict[str, str] | None = None,
) -> list[TaskPropertyRecord]:
    """Flatten one block's interval/trial tree into one record per measured value.

    Each record keeps the interval ID as reported in ``interval_combination``.
    ``interval_row_keys`` maps child workflow interval IDs to their ROW chain; the ROW
    chain goes on ``interval_row_key`` and is used to look up the setpoints. A reported
    ROW chain is its own row key, and an unmapped child workflow ID gets none.
    """
    data_template = block.data_template
    inventory = block.inventory
    row_keys = interval_row_keys or {}

    records: list[TaskPropertyRecord] = []
    for interval in block.data:
        reported_id = interval.interval_combination
        if is_child_workflow_interval(reported_id):
            row_key = row_keys.get(reported_id)
        elif reported_id and _ROW_CHAIN_RE.fullmatch(reported_id):
            row_key = reported_id
        else:
            row_key = None
        lookup_id = row_key or reported_id
        setpoints = interval_setpoints.get(lookup_id, {})
        description = (
            interval_descriptions.get(lookup_id)
            or interval_descriptions.get(reported_id)
            or interval.name
        )
        for trial in interval.trials:
            for column in trial.data_columns:
                property_data = column.property_data
                unit = column.unit
                unit_name = (
                    unit.get("name") if isinstance(unit, dict) else getattr(unit, "name", None)
                )
                records.append(
                    TaskPropertyRecord(
                        task_id=task_id,
                        block_id=block.block_id,
                        data_template_id=getattr(data_template, "id", None),
                        data_template_name=getattr(data_template, "name", None),
                        inventory_id=getattr(inventory, "inventory_id", None),
                        lot_id=getattr(inventory, "lot_id", None),
                        interval_combination=reported_id,
                        interval_description=description.strip() if description else None,
                        parameter_setpoints=dict(setpoints),
                        trial_number=trial.trial_number,
                        visible_trial_number=trial.visible_trial_number,
                        void=interval.void or trial.void,
                        data_column_id=column.id,
                        data_column_name=column.name,
                        sequence=column.sequence,
                        property_data_id=getattr(property_data, "id", None),
                        value=column.value
                        if column.value is not None
                        else getattr(property_data, "value", None),
                        numeric_value=column.numeric_value,
                        unit_name=unit_name,
                        calculation=column.calculation,
                        workflow_id=workflow_id,
                        workflow_name=workflow_name,
                        interval_row_key=row_key,
                    )
                )
    return records
