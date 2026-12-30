from collections.abc import Callable, Iterable, Mapping
from itertools import zip_longest
from pathlib import Path
from typing import Any, Literal

from requests.exceptions import RequestException

from albert.collections.attachments import AttachmentCollection
from albert.collections.base import BaseCollection
from albert.core.logging import logger
from albert.core.session import AlbertSession
from albert.core.shared.identifiers import BlockId, DataTemplateId, WorkflowId
from albert.core.shared.models.base import EntityLink, EntityLinkWithName
from albert.core.shared.models.patch import PatchDatum, PatchOperation
from albert.exceptions import AlbertException, AlbertHTTPError
from albert.resources.data_templates import DataColumnValue
from albert.resources.parameters import ParameterCategory
from albert.resources.property_data import TaskDataColumn, TaskPropertyCreate
from albert.resources.tasks import (
    BaseTask,
    BatchSizeUnit,
    Block,
    PropertyTask,
    QuantityUsedEntry,
    QuantityUsedPatchDatum,
    TaskCategory,
    TaskInventoryInformation,
    TaskLotAllocation,
    TaskMetadata,
    TaskMetadataBlockdata,
    TaskMetadataDataTemplate,
    TaskMetadataInterval,
    TaskMetadataIntervalCombo,
    TaskMetadataIntervalDetail,
    TaskMetadataIntervals,
    TaskMetadataInventory,
    TaskMetadataWorkflow,
    TaskParameterAllocation,
    TaskPatchPayload,
    TaskState,
)
from albert.resources.worker_jobs import WorkerJob
from albert.resources.workflows import ParameterSetpoint, Workflow

CSV_EXTENSIONS: set[str] = {"csv"}


def mirror_project_from_parent_id(*, payload: dict, parent_id: str | None) -> dict:
    """Mirror ``parent_id`` into the payload's ``Project`` link when it is a Project ID."""
    if parent_id is not None and "Project" not in payload and parent_id.upper().startswith("PRO"):
        payload["Project"] = {"id": parent_id}
    return payload


def build_task_create_payload(*, task: BaseTask) -> dict[str, Any]:
    """Build the create payload for a task, linking its workflows by ID only.

    A task dump keeps each workflow's ``name`` and ``category`` so reads can tell
    the ``"FINAL"`` and ``"INITIAL"`` entries apart. The platform rejects both keys
    when a task is created, so the task and block workflows carry only their IDs.
    """
    payload = mirror_project_from_parent_id(
        payload=task.model_dump(mode="json", by_alias=True, exclude_none=True),
        parent_id=task.parent_id,
    )
    if "Workflow" in payload:
        payload["Workflow"] = [{"id": workflow["id"]} for workflow in payload["Workflow"]]
    for block in payload.get("Blocks", []):
        block["Workflow"] = [{"id": workflow["id"]} for workflow in block["Workflow"]]
    return payload


def resolve_unassigned_task_state(*, state: TaskState | None) -> TaskState:
    """Resolve the create-time lifecycle state for a task that has no assignee.

    An unassigned task must start Unclaimed. A missing state defaults to
    ``TaskState.UNCLAIMED`` and ownership states (``NOT_STARTED``,
    ``IN_PROGRESS``) are rejected, since a task cannot be claimed or in
    progress with no one assigned. Explicit terminal states (``COMPLETED``,
    ``CLOSED``, ``CANCELLED``) pass through for ingestion flows.
    """
    if state is None:
        return TaskState.UNCLAIMED
    if state in (TaskState.NOT_STARTED, TaskState.IN_PROGRESS):
        raise AlbertException(
            f"Task state '{state.value}' requires an assignee. Set assigned_to, or leave "
            "state unset to create the task as 'Unclaimed'."
        )
    return state


COMBINATIONS_MODE_CHILD_WORKFLOWS = "child_workflows"
"""Combinations mode of a block whose combinations are generated after it is added or its
workflow changes (increased intervals enabled for the tenant)."""


def child_workflow_block_ids(*, modes: Mapping[str, str | None]) -> list[str]:
    """Return the IDs of the blocks whose combinations must be generated, in order.

    ``modes`` maps block IDs to their combinations mode. Only ``"child_workflows"``
    needs generation; any other mode, or none, is treated as legacy.
    """
    unreported = [block_id for block_id, mode in modes.items() if mode is None]
    if unreported:
        logger.debug("Blocks %s report no combinations mode; treated as legacy", unreported)
    return [
        block_id for block_id, mode in modes.items() if mode == COMBINATIONS_MODE_CHILD_WORKFLOWS
    ]


def added_block_modes(*, data: Any, task_id: str) -> dict[str, str | None]:
    """Map each block an add-block call created to its combinations mode, in the order added.

    Raises ``AlbertException`` when the added blocks were not reported.
    """
    blocks = data.get("blocks") if isinstance(data, dict) else None
    if not blocks:
        raise AlbertException(
            f"Blocks were added to task {task_id}, but their IDs were not reported, so "
            "their combinations were not generated."
        )
    return {block["id"]: block.get("combinationsMode") for block in blocks}


def interleave_task_blocks(*, block_ids: Mapping[str, list[str]]) -> list[tuple[str, str]]:
    """Order ``(task ID, block ID)`` pairs round robin across tasks.

    Every task's first block comes first, then every task's second block, and so on,
    so that blocks of the same task are as far apart as possible.
    """
    rounds = zip_longest(*([(task_id, b) for b in ids] for task_id, ids in block_ids.items()))
    return [pair for round_ in rounds for pair in round_ if pair is not None]


def wait_for_block_jobs(
    *,
    jobs: Mapping[tuple[str, str], WorkerJob],
    wait: Callable[[tuple[str, str], WorkerJob], WorkerJob],
) -> dict[tuple[str, str], WorkerJob | None]:
    """Wait for each block's generation job, in order, and return the finished jobs.

    ``jobs`` maps ``(task ID, block ID)`` pairs to their started jobs, and ``wait`` waits
    for one of them to finish. A block whose wait times out, fails, or loses its
    connection maps to ``None``, and the remaining blocks are still waited for.
    """
    finished: dict[tuple[str, str], WorkerJob | None] = {}
    for key, job in jobs.items():
        try:
            finished[key] = wait(key, job)
        except (TimeoutError, AlbertException, RequestException) as e:
            logger.warning(
                "Could not wait for combination generation for task %s block %s: %s",
                *key,
                e,
            )
            finished[key] = None
    return finished


def build_property_payload(
    *,
    data_rows: Iterable[dict[str, dict]],
    column_to_csv_key: dict[str, str],
    data_columns: Iterable[DataColumnValue],
    interval: str,
    data_template_id: DataTemplateId,
) -> list[TaskPropertyCreate]:
    """Construct TaskPropertyCreate payloads from CSV rows and mapped columns."""
    columns_by_id = {
        column.data_column_id: column
        for column in data_columns
        if column and column.data_column_id
    }

    properties: list[TaskPropertyCreate] = []
    for trial_index, row in enumerate(data_rows, start=1):
        for data_column_id, csv_key in column_to_csv_key.items():
            value = row.get(csv_key)
            if value is None or value == "":
                continue
            column = columns_by_id.get(data_column_id)
            if column is None:
                continue
            properties.append(
                TaskPropertyCreate(
                    data_column=TaskDataColumn(
                        data_column_id=data_column_id,
                        column_sequence=column.sequence,
                    ),
                    value=str(value),
                    visible_trial_number=trial_index,
                    interval_combination=interval,
                    data_template=EntityLink(id=data_template_id),
                )
            )

    return properties


def build_task_metadata(
    *,
    task: PropertyTask | BaseTask,
    block_id: str,
    filename: str | None,
    session: AlbertSession | None = None,
    schema_version: int | None = None,
) -> TaskMetadata:
    """Construct task metadata payload for script-driven imports.

    Supports both v1 (legacy ROW combinations and Blockdata) and v2
    (Increased Intervals compact schemaVersion=2 and intervals.combos).
    When schema_version is omitted, auto-detects from the block's
    Increased Intervals attributes (combinationsMode, intervals_start_from, jobId,
    combinationsCount).
    """
    block_info = next((blk for blk in (task.blocks or []) if blk.id == block_id), None)
    if block_info is None:
        raise ValueError(
            f"Block '{block_id}' not found on task {task.id} for metadata construction."
        )

    # Determine schema version
    if schema_version is not None:
        resolved_version = schema_version
    else:
        has_increased_intervals = (
            block_info.combinations_mode == COMBINATIONS_MODE_CHILD_WORKFLOWS
            or block_info.intervals_start_from is not None
            or getattr(block_info, "job_id", None) is not None
            or any(
                getattr(wf, "combinations_count", None) is not None
                for wf in (block_info.workflow or [])
            )
        )
        resolved_version = 2 if has_increased_intervals else 1

    inventories: list[TaskMetadataInventory] = []
    for inv in task.inventory_information or []:
        inv_id = getattr(inv, "inventory_id", None) or getattr(inv, "id", None)
        inv_name = getattr(inv, "name", None) or getattr(inv, "inventory_name", None) or inv_id
        inventories.append(
            TaskMetadataInventory(
                id=inv_id,
                name=inv_name,
                category=getattr(inv, "category", None),
                lot_id=inv.lot_id,
                lot_name=getattr(inv, "lot_name", None),
                lot_number=inv.lot_number,
                barcode_id=getattr(inv, "barcode_id", None),
            )
        )

    if resolved_version == 2:
        dt_list = block_info.data_template or []
        first_dt = dt_list[0] if isinstance(dt_list, list) and dt_list else dt_list
        data_template_id = getattr(first_dt, "id", None) or ""

        columns: list[str] = []
        combos: list[TaskMetadataIntervalCombo] = []

        if session is not None:
            final_wf = next(
                (
                    wf
                    for wf in (block_info.workflow or [])
                    if getattr(wf, "category", None) == "FINAL"
                ),
                (block_info.workflow[0] if block_info.workflow else None),
            )
            wf_id = getattr(final_wf, "id", None) if final_wf else None

            if wf_id:
                row_key_to_values: dict[str, list[str | None]] = {}
                try:
                    intervals_resp = session.get(
                        "/api/v3/workflows/intervals", params={"id": wf_id}
                    )
                except AlbertHTTPError as e:
                    logger.warning(
                        "Could not fetch v2 workflow intervals for workflow %s: %s",
                        wf_id,
                        e,
                    )
                    intervals_resp = None

                if intervals_resp is not None and intervals_resp.status_code == 200:
                    intervals_data = intervals_resp.json()
                    wfl_intervals = (
                        intervals_data[0].get("Intervals", []) if intervals_data else []
                    )
                    if wfl_intervals:
                        first_int_details = wfl_intervals[0].get("intervalDetails", [])
                        columns = [d.get("name", "") for d in first_int_details if d.get("name")]
                        for item in wfl_intervals:
                            rkey = item.get("interval")
                            vals = [d.get("value") for d in item.get("intervalDetails", [])]
                            if rkey:
                                row_key_to_values[rkey] = vals

                try:
                    combos_resp = session.get(
                        f"/api/v3/tasks/{task.id}/blocks/{block_id}/combinations"
                    )
                except AlbertHTTPError as e:
                    logger.warning(
                        "Could not fetch v2 combinations for block %s on task %s: %s",
                        block_id,
                        task.id,
                        e,
                    )
                    combos_resp = None

                if combos_resp is not None and combos_resp.status_code == 200:
                    combos_data = combos_resp.json().get("combinations", [])
                    for c in combos_data:
                        cid = c.get("id")
                        rkey = c.get("intervalRowKey")
                        c_vals = row_key_to_values.get(rkey, [])
                        if cid:
                            combos.append(TaskMetadataIntervalCombo(id=cid, values=c_vals))

        intervals = TaskMetadataIntervals(columns=columns, combos=combos)
        return TaskMetadata(
            filename=filename,
            task_id=task.id,
            block_id=block_id,
            schema_version=2,
            data_template_id=data_template_id,
            inventories=inventories,
            intervals=intervals,
        )

    # resolved_version == 1
    data_templates: list[TaskMetadataDataTemplate] = []
    for dt in block_info.data_template or []:
        data_templates.append(
            TaskMetadataDataTemplate(
                id=getattr(dt, "id", None) or "",
                name=getattr(dt, "name", None),
                full_name=getattr(dt, "full_name", None),
                standards=getattr(dt, "standards", None),
            )
        )

    workflows: list[TaskMetadataWorkflow] = []
    workflow_json: dict[str, Any] = {}
    for wf in block_info.workflow or []:
        wf_id = getattr(wf, "id", None)
        wf_intervals: list[TaskMetadataInterval] = []
        if session is not None and wf_id:
            try:
                int_resp = session.get("/api/v3/workflows/intervals", params={"id": wf_id})
            except AlbertHTTPError as e:
                logger.warning(
                    "Could not fetch v1 workflow intervals for workflow %s: %s", wf_id, e
                )
                int_resp = None

            if int_resp is not None and int_resp.status_code == 200:
                int_data = int_resp.json()
                raw_intervals = int_data[0].get("Intervals", []) if int_data else []
                for raw_int in raw_intervals:
                    wf_intervals.append(
                        TaskMetadataInterval(
                            interval=raw_int.get("interval"),
                            interval_params=raw_int.get("intervalParams"),
                            interval_string=raw_int.get("intervalString"),
                            sequence=raw_int.get("sequence"),
                            interval_details=[
                                TaskMetadataIntervalDetail(
                                    name=d.get("name"),
                                    value=d.get("value"),
                                    unit_name=d.get("unitName"),
                                )
                                for d in raw_int.get("intervalDetails", [])
                            ],
                        )
                    )

            if not workflow_json:
                try:
                    wfl_resp = session.get(f"/api/v3/workflows/{wf_id}")
                except AlbertHTTPError as e:
                    logger.warning(
                        "Could not fetch v1 workflow details for workflow %s: %s", wf_id, e
                    )
                    wfl_resp = None

                if wfl_resp is not None and wfl_resp.status_code == 200:
                    workflow_json = wfl_resp.json()

        wf_name = (
            getattr(wf, "name", None)
            or (workflow_json.get("name") if isinstance(workflow_json, dict) else None)
            or "Workflow"
        )
        workflows.append(
            TaskMetadataWorkflow(
                albert_id=wf_id,
                name=wf_name,
                intervals=wf_intervals,
            )
        )

    blockdata = TaskMetadataBlockdata(
        id=block_id,
        datatemplate=data_templates,
        workflow=workflows,
        workflow_json=workflow_json,
    )
    return TaskMetadata(
        filename=filename,
        task_id=task.id,
        block_id=block_id,
        schema_version=1,
        inventories=inventories,
        blockdata=blockdata,
    )


def determine_extension(*, filename: str | None) -> str | None:
    """Return the lowercase extension (without the leading dot) for a filename."""

    if not filename:
        return None
    return Path(filename).suffix.lower().lstrip(".")


def resolve_attachment(
    *,
    attachment_collection: AttachmentCollection,
    task_id: str,
    file_path: str | Path | None,
    attachment_id: str | None,
    allowed_extensions: set[str],
    note_text: str | None,
    upload_key: str | None = None,
    content_type: str | None = None,
) -> str:
    """Ensure an attachment is available, optionally uploading a new file."""
    if file_path is not None:
        path = Path(file_path).expanduser()
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"File not found at '{path}'.")
        ext = determine_extension(filename=path.name)
        if allowed_extensions and (ext or "") not in allowed_extensions:
            raise ValueError(
                f"File extension {ext} is not permitted. Allowed extensions: {sorted(allowed_extensions)}"
            )
        note_text_to_use = note_text or ""
        with path.open("rb") as file_handle:
            uploaded_attachment_note = attachment_collection.upload_and_attach_file_as_note(
                parent_id=task_id,
                file_data=file_handle,
                note_text=note_text_to_use,
                file_name=path.name,
                upload_key=upload_key,
                content_type=content_type,
            )
        uploaded_attachments = uploaded_attachment_note.attachments or []
        if not uploaded_attachments:
            raise ValueError("Failed to upload attachment. Try again.")
        return uploaded_attachments[0].id

    if attachment_id is None:
        raise ValueError("attachment_id must be provided when file_path is not supplied.")
    return attachment_id


def fetch_csv_table_rows(
    *,
    session: AlbertSession,
    attachment_id: str,
    headers_only: bool = False,
) -> list[dict]:
    """Retrieve the CSV preview rows for a given attachment.

    When ``headers_only`` is True the endpoint returning only the header row is queried.
    """
    endpoint = (
        f"/api/v3/csvtables/{attachment_id}/headers"
        if headers_only
        else f"/api/v3/csvtables/{attachment_id}"
    )
    csv_tables_response = session.get(endpoint)
    csv_tables_payload = csv_tables_response.json()
    if not csv_tables_payload:
        raise ValueError("CSV preview response was empty; unable to import results.")

    first_key = next(iter(csv_tables_payload))
    table_rows = csv_tables_payload[first_key]

    if not isinstance(table_rows, list):
        raise ValueError("CSV preview must contain a header row.")
    return table_rows


def extract_extensions_from_attachment(*, attachment: Any) -> set[str]:
    """Extract allowed file extensions from an attachment's metadata."""

    if attachment is None:
        return set()

    metadata = getattr(attachment, "metadata", None)
    extensions = getattr(metadata, "extensions", None)
    if not extensions:
        return set()

    extracted: set[str] = set()
    for extension in extensions:
        name = getattr(extension, "name", None)
        if isinstance(name, str) and name:
            extracted.add(name.lower().lstrip("."))
    return extracted


def is_metadata_item_list(
    *,
    existing_object: BaseTask,
    updated_object: BaseTask,
    metadata_field: str,
) -> bool:
    """Return True if the metadata field is list-typed on either object."""

    if not metadata_field.startswith("Metadata."):
        return False

    metadata_field = metadata_field.split(".")[1]

    if existing_object.metadata is None:
        existing_object.metadata = {}
    if updated_object.metadata is None:
        updated_object.metadata = {}

    existing = existing_object.metadata.get(metadata_field, None)
    updated = updated_object.metadata.get(metadata_field, None)

    return isinstance(existing, list) or isinstance(updated, list)


# The platform supports batch size changes on Batch tasks only; Reaction Batch tasks refuse them.
_BATCH_SIZE_CATEGORIES = {TaskCategory.BATCH, TaskCategory.BATCH_WITH_QC}
# The batch size range the platform accepts for each task batch size unit; a task with no
# unit accepts no batch size change.
_BATCH_SIZE_RANGES = {
    BatchSizeUnit.KILOGRAMS: (0.001, 999999),
    BatchSizeUnit.GRAMS: (0.00001, 999999),
    BatchSizeUnit.POUNDS: (0.001, 999999),
}
# The platform refuses batch size changes once a task reaches one of these states.
_BATCH_SIZE_LOCKED_STATES = {TaskState.COMPLETED, TaskState.CLOSED, TaskState.CANCELLED}


def _changed_batch_sizes(
    *, existing: BaseTask, updated: BaseTask
) -> list[tuple[TaskInventoryInformation, TaskInventoryInformation]]:
    """Pair each kept inventory item whose batch size the caller changed with its stored row.

    A task can hold the same inventory and lot more than once, so rows are matched by
    ``inv_lot_unique_id``. An item without one falls back to its inventory and lot, which must
    then name a single row.
    """
    if "inventory_information" not in updated.model_fields_set:
        return []
    old_items = existing.inventory_information or []
    pairs = []
    for item in updated.inventory_information or []:
        if "batch_size" not in item.model_fields_set:
            continue
        if item.inv_lot_unique_id:
            matches = [x for x in old_items if x.inv_lot_unique_id == item.inv_lot_unique_id]
        else:
            matches = [
                x
                for x in old_items
                if x.inventory_id == item.inventory_id and x.lot_id == item.lot_id
            ]
        if all(x.batch_size == item.batch_size for x in matches):
            continue
        if len(matches) > 1:
            raise ValueError(
                f"Inventory item '{item.inventory_id}' appears more than once on the task; "
                "set inv_lot_unique_id to choose which row's batch size to change."
            )
        pairs.append((matches[0], item))
    return pairs


def check_batch_size_changes(*, existing: BaseTask, updated: BaseTask) -> None:
    """Raise ``ValueError`` when the platform would refuse a batch size change in ``updated``."""
    for _, item in _changed_batch_sizes(existing=existing, updated=updated):
        if item.batch_size is None:
            raise ValueError(
                f"Inventory item '{item.inventory_id}' needs a batch size; it cannot be cleared."
            )
        category = getattr(existing, "category", None)
        if category not in _BATCH_SIZE_CATEGORIES:
            name = getattr(category, "value", category)
            raise ValueError(f"Batch size can only be changed on a Batch task, not {name}.")
        # The update never sends a unit change, so the platform checks the stored unit.
        unit = existing.batch_size_unit
        if unit not in _BATCH_SIZE_RANGES:
            raise ValueError("Batch size cannot be changed on a task without a batch size unit.")
        low, high = _BATCH_SIZE_RANGES[unit]
        if not low <= item.batch_size <= high:
            raise ValueError(
                f"Batch size for inventory item '{item.inventory_id}' must be between "
                f"{low:g} and {high:g} on a task in {unit.value}."
            )
        states = {existing.state}
        if "state" in updated.model_fields_set:
            states.add(updated.state)
        locked = states & _BATCH_SIZE_LOCKED_STATES
        if locked:
            raise ValueError(
                f"Batch size cannot be changed on a task that is {sorted(locked)[0].value}."
            )


def generate_task_patch_payload(
    *,
    collection: BaseCollection,
    existing: BaseTask,
    updated: BaseTask,
) -> TaskPatchPayload:
    """Generate patch payload and capture metadata list updates."""

    base_payload = collection._generate_patch_payload(
        existing=existing,
        updated=updated,
        generate_metadata_diff=True,
    )
    return TaskPatchPayload(data=base_payload.data, id=existing.id)


def generate_adv_patch_payload(
    *,
    collection: BaseCollection,
    updated: BaseTask,
    existing: BaseTask,
) -> TaskPatchPayload:
    """Generate a patch payload for updating a task with special-case fields."""

    _updatable_attributes_special = {
        "inventory_information",
        "assigned_to",
        "tags",
        "project",
    }
    if updated.assigned_to is not None:
        updated.assigned_to = EntityLinkWithName(
            id=updated.assigned_to.id, name=updated.assigned_to.name
        )
    base_payload = generate_task_patch_payload(
        collection=collection,
        existing=existing,
        updated=updated,
    )

    for attribute in _updatable_attributes_special:
        # Leave special-case fields untouched when the caller never set them,
        # so an omitted field is not coerced to [] and read as a deletion.
        if attribute not in updated.model_fields_set:
            continue
        if attribute == "assigned_to":
            old_value = getattr(existing, attribute)
            new_value = getattr(updated, attribute)
            if new_value == old_value:
                continue
            if new_value and old_value and new_value.id == old_value.id:
                continue
            if old_value is None:
                base_payload.data.append(
                    {
                        "operation": PatchOperation.ADD,
                        "attribute": "AssignedTo",
                        "newValue": new_value,
                    }
                )
                continue

            if new_value is None:
                base_payload.data.append(
                    {
                        "operation": PatchOperation.DELETE,
                        "attribute": "AssignedTo",
                        "oldValue": old_value,
                    }
                )
                continue
            base_payload.data.append(
                {
                    "operation": PatchOperation.UPDATE,
                    "attribute": "AssignedTo",
                    "oldValue": EntityLink(
                        id=old_value.id
                    ),  # can't include name with the old value or you get an error
                    "newValue": new_value,
                }
            )

        if attribute == "inventory_information":
            old_value = getattr(existing, attribute) or []
            new_value = getattr(updated, attribute) or []
            existing_unique = {f"{x.inventory_id}#{x.lot_id}": x for x in old_value}
            updated_unique = {f"{x.inventory_id}#{x.lot_id}": x for x in new_value}

            # Find items to remove (in existing but not in updated)
            inv_to_remove = [
                item.model_dump(mode="json", by_alias=True, exclude_none=True)
                for key, item in existing_unique.items()
                if key not in updated_unique
            ]

            # Find items to add (in updated but not in existing)
            inv_to_add = [
                item.model_dump(mode="json", by_alias=True, exclude_none=True)
                for key, item in updated_unique.items()
                if key not in existing_unique
            ]

            # Add before removing: a task must always keep at least one inventory item,
            # so replacing the only item fails if the removal is applied first.
            if inv_to_add:
                base_payload.data.append(
                    {
                        "operation": PatchOperation.ADD,
                        "attribute": "inventory",
                        "newValue": inv_to_add,
                    }
                )

            # A kept item (same inventory and lot) whose batch size changed is updated in
            # place; the platform rescales the batch amounts to match. Refuse before anything
            # is written: update() applies operations one by one, so a batch size the
            # platform rejects would leave earlier ones saved.
            check_batch_size_changes(existing=existing, updated=updated)
            for old_item, item in _changed_batch_sizes(existing=existing, updated=updated):
                base_payload.data.append(
                    {
                        "operation": PatchOperation.UPDATE,
                        "attribute": "batchSize",
                        "invLotUniqueId": old_item.inv_lot_unique_id,
                        "oldValue": old_item.batch_size,
                        "newValue": item.batch_size,
                    }
                )

            if inv_to_remove:
                base_payload.data.append(
                    {
                        "operation": PatchOperation.DELETE,
                        "attribute": "inventory",
                        "oldValue": inv_to_remove,
                    }
                )

        if attribute == "tags":
            old_value = getattr(existing, attribute) or []
            new_value = getattr(updated, attribute) or []
            existing_tag_ids = {tag.id for tag in old_value if getattr(tag, "id", None)}
            updated_tag_ids = {tag.id for tag in new_value if getattr(tag, "id", None)}

            tags_to_add = updated_tag_ids - existing_tag_ids
            tags_to_remove = existing_tag_ids - updated_tag_ids

            for tag_id in tags_to_add:
                base_payload.data.append(
                    {
                        "operation": PatchOperation.ADD,
                        "attribute": "tagId",
                        "newValue": [tag_id],
                    }
                )

            for tag_id in tags_to_remove:
                base_payload.data.append(
                    {
                        "operation": PatchOperation.DELETE,
                        "attribute": "tagId",
                        "oldValue": [tag_id],
                    }
                )

        if attribute == "project":
            old_project = getattr(existing, "project", None)
            new_project = getattr(updated, "project", None)
            if isinstance(old_project, list) or isinstance(new_project, list):
                raise ValueError(
                    "Updating project is not supported for tasks with multiple associated projects."
                )
            old_id = getattr(old_project, "id", None)
            new_id = getattr(new_project, "id", None)
            if new_id == old_id:
                continue
            if old_id is None and new_id is not None:
                base_payload.data.append(
                    {
                        "operation": PatchOperation.ADD,
                        "attribute": "projectId",
                        "newValue": new_id,
                    }
                )
            elif old_id is not None and new_id is not None:
                base_payload.data.append(
                    {
                        "operation": PatchOperation.UPDATE,
                        "attribute": "projectId",
                        "oldValue": old_id,
                        "newValue": new_id,
                    }
                )
            elif old_id is not None and new_id is None:
                base_payload.data.append(
                    {
                        "operation": PatchOperation.DELETE,
                        "attribute": "projectId",
                        "oldValue": old_id,
                    }
                )

    return base_payload


def resolve_task_block(*, task: BaseTask, block_id: str) -> Block:
    """Return the named block of a task, raising when the task has no such block."""
    block = next((b for b in (getattr(task, "blocks", None) or []) if b.id == block_id), None)
    if block is None:
        raise AlbertException(f"Block '{block_id}' not found on task '{task.id}'.")
    return block


def get_current_workflow_id(*, workflows: list[Workflow | EntityLink] | None) -> str | None:
    """Return the current (final) workflow ID from a task's workflow list.

    The platform marks each entry's slot with a ``category``: ``"FINAL"`` is the
    active workflow and ``"INITIAL"`` the one the task started from. When
    no entry is marked ``"FINAL"`` (workflows recorded before categories were
    assigned), the first entry that is neither an initial workflow nor the
    platform default placeholder ("No Parameter Group", skipped only when another
    workflow sits alongside it) is treated as current, falling back to the initial
    workflow and then to the first entry.
    """
    if not workflows:
        return None
    initial_workflow_id: str | None = None
    uncategorized_workflow_id: str | None = None
    for workflow in workflows:
        if workflow.category == "FINAL":
            return workflow.id
        if workflow.category == "INITIAL":
            if initial_workflow_id is None:
                initial_workflow_id = workflow.id
            continue
        if workflow.name == "No Parameter Group" and len(workflows) > 1:
            # platform built-in placeholder; a real workflow alongside it is the current one
            continue
        if uncategorized_workflow_id is None:
            uncategorized_workflow_id = workflow.id
    return uncategorized_workflow_id or initial_workflow_id or workflows[0].id


def _special_parameter_value_id(*, value: Any) -> str | None:
    """Return the entity ID referenced by a special-parameter value, if any.

    Intervalized special values are plain ID strings; fixed values are
    ``{"id": ...}`` mappings or entity links.
    """
    if value is None:
        return None
    if isinstance(value, str):
        return value or None
    if isinstance(value, Mapping):
        return value.get("id")
    return getattr(value, "id", None)


def _parameter_label_matches(*, setpoint: ParameterSetpoint, parameter: str) -> bool:
    """Return True when a setpoint's name or short name matches the given selector."""
    lowered = parameter.lower()
    return any(lowered == label.lower() for label in (setpoint.short_name, setpoint.name) if label)


def resolve_parameter_row_id(
    *, workflow: Workflow, inventory_id: str, parameter: str | None = None
) -> str:
    """Resolve the allocation row ID of an inventory-linked special parameter.

    An intervalized parameter contributes the row ID of the interval entry whose
    value selects the inventory item; a fixed special parameter contributes its
    own row ID.
    """
    matches: list[tuple[str, str]] = []
    for group in workflow.parameter_group_setpoints:
        for setpoint in group.parameter_setpoints:
            if setpoint.category != ParameterCategory.SPECIAL:
                continue
            if parameter is not None and not _parameter_label_matches(
                setpoint=setpoint, parameter=parameter
            ):
                continue
            label = setpoint.short_name or setpoint.name or setpoint.parameter_id or "unknown"
            if setpoint.intervals:
                for interval in setpoint.intervals:
                    if (
                        _special_parameter_value_id(value=interval.value) == inventory_id
                        and interval.row_id
                    ):
                        matches.append((interval.row_id, label))
            elif setpoint.row_id and (
                _special_parameter_value_id(value=setpoint.value) == inventory_id
            ):
                matches.append((setpoint.row_id, label))
    unique_rows = {row_id for row_id, _ in matches}
    if not unique_rows:
        raise AlbertException(
            f"Inventory item '{inventory_id}' is not selected on any special parameter"
            + (f" matching '{parameter}'" if parameter is not None else "")
            + f" of workflow '{workflow.id}'."
        )
    if len(unique_rows) > 1:
        candidates = ", ".join(f"{row_id} ({label})" for row_id, label in matches)
        raise AlbertException(
            f"Inventory item '{inventory_id}' matches multiple parameter rows on workflow "
            f"'{workflow.id}': {candidates}. Pass 'parameter' or 'row_id' to disambiguate."
        )
    return matches[0][0]


def _tuple_occurrence(*, inv_lot_unique_id: str | None) -> int | None:
    """Return the trailing occurrence number of an inventory tuple identifier."""
    if not inv_lot_unique_id:
        return None
    try:
        return int(inv_lot_unique_id.rsplit("#", 1)[-1])
    except ValueError:
        return None


def resolve_task_lot_target(
    *, task: BaseTask, inventory_id: str, lot_id: str, occurrence: int | None = None
) -> tuple[str, float]:
    """Resolve the inventory tuple identifier and current quantity for a task-level allocation."""
    candidates = [
        info
        for info in task.inventory_information or []
        if info.inventory_id == inventory_id and info.lot_id == lot_id
    ]
    if occurrence is not None:
        candidates = [
            info
            for info in candidates
            if _tuple_occurrence(inv_lot_unique_id=info.inv_lot_unique_id) == occurrence
        ]
    if not candidates:
        raise AlbertException(
            f"Inventory item '{inventory_id}' with lot '{lot_id}' is not on task '{task.id}'."
        )
    if len(candidates) > 1:
        raise AlbertException(
            f"Inventory item '{inventory_id}' with lot '{lot_id}' appears "
            f"{len(candidates)} times on task '{task.id}'. Pass 'occurrence' to disambiguate."
        )
    target = candidates[0]
    if not target.inv_lot_unique_id:
        raise AlbertException(
            f"The inventory row for '{inventory_id}' with lot '{lot_id}' on task "
            f"'{task.id}' has no tuple identifier to allocate against."
        )
    return target.inv_lot_unique_id, target.quantity_used or 0


def build_quantity_used_data(
    *,
    task: BaseTask,
    allocations: list[TaskLotAllocation | TaskParameterAllocation],
    block_id: BlockId | None,
    workflow: Workflow | None,
    workflow_id: WorkflowId | None,
) -> list[PatchDatum]:
    """Assemble the quantityUsed patch data for ``allocate_inventory``.

    Task-level allocations each become an ``update`` datum addressed by their
    inventory tuple; special-parameter allocations are grouped into a single
    ``add`` datum whose new value lists one entry per allocation.
    """
    data: list[PatchDatum] = []
    entries: list[QuantityUsedEntry] = []
    for allocation in allocations:
        if isinstance(allocation, TaskLotAllocation):
            tuple_id, current_quantity = resolve_task_lot_target(
                task=task,
                inventory_id=allocation.inventory_id,
                lot_id=allocation.lot_id,
                occurrence=allocation.occurrence,
            )
            data.append(
                QuantityUsedPatchDatum(
                    operation=PatchOperation.UPDATE,
                    attribute="quantityUsed",
                    new_value=allocation.quantity,
                    old_value=current_quantity,
                    inv_lot_unique_id=tuple_id,
                )
            )
            continue
        if block_id is None or workflow_id is None:
            raise AlbertException(
                "block_id is required when allocating against a special parameter row."
            )
        if allocation.row_id is not None:
            row_id = allocation.row_id
        elif workflow is not None:
            row_id = resolve_parameter_row_id(
                workflow=workflow,
                inventory_id=allocation.inventory_id,
                parameter=allocation.parameter,
            )
        else:
            raise AlbertException(
                "A workflow is required to resolve the parameter row for inventory item "
                f"'{allocation.inventory_id}'."
            )
        entries.append(
            QuantityUsedEntry(
                row_id=row_id,
                workflow_id=workflow_id,
                inventory_id=allocation.inventory_id,
                block_id=block_id,
                lots=allocation.lots,
            )
        )
    if entries:
        data.append(
            PatchDatum(
                operation=PatchOperation.ADD,
                attribute="quantityUsed",
                new_value=[
                    entry.model_dump(mode="json", by_alias=True, exclude_none=True)
                    for entry in entries
                ],
            )
        )
    return data


def _assign_mapping(
    *,
    identifier: str,
    row_key: str,
    header_name: str,
    column_to_csv_key: dict[str, str],
    used_columns: set[str],
    used_headers: set[str],
) -> None:
    """Register a column-to-CSV mapping and track the consumed identifiers."""

    if not identifier:
        raise ValueError("Column identifier is required to assign mapping.")

    column_to_csv_key[identifier] = row_key
    used_columns.add(identifier)
    used_headers.add(header_name)


def map_csv_headers_to_columns(
    *,
    header_sequence: Iterable[tuple[str, str]],
    data_columns: Iterable[DataColumnValue],
    field_mapping: dict[str, str] | None = None,
    mapping_direction: Literal["csv_to_column", "column_to_csv"] = "csv_to_column",
    use_curve_data_ids: bool = False,
) -> dict[str, str]:
    """Map CSV headers to data template columns using case-insensitive name matches.

    Parameters
    ----------
    header_sequence : Iterable[tuple[str, str]]
        Sequence of tuples pairing row keys (e.g. ``col0``) with header labels.
    data_columns : Iterable[DataColumnValue]
        Iterable of data columns to map against. Hidden columns are ignored.
    field_mapping : dict[str, str] | None
        Optional explicit mappings overriding auto-detection. When ``mapping_direction``
        is ``"csv_to_column"`` (default), keys should match CSV header labels and values should
        match data template column names. When set to ``"column_to_csv"``, provide the inverse:
        keys as data template column names and values as CSV headers.
    mapping_direction : Literal["csv_to_column", "column_to_csv"]
        Direction describing how ``field_mapping`` is interpreted. Defaults to
        ``"csv_to_column"`` for backward compatibility.

    use_curve_data_ids : bool
        When True, map header names against the ``curve_data`` entries attached to each column.
        The resulting mapping keys will be the curve data identifiers rather than the parent
        data column identifiers. Defaults to False.

    Returns
    -------
    dict[str, str]
        Mapping from column identifiers (data column IDs or curve data IDs) to CSV row keys
        (``col#`` values) suitable for payloads.
    """

    visible_columns = [
        column for column in data_columns if column and not getattr(column, "hidden", False)
    ]

    column_to_csv_key: dict[str, str] = {}
    used_columns: set[str] = set()
    used_headers: set[str] = set()

    columns_by_name: dict[str, tuple[str, str]] = {}
    for column in visible_columns:
        if use_curve_data_ids:
            curve_entries = getattr(column, "curve_data", None) or []
            for curve_entry in curve_entries:
                curve_name = getattr(curve_entry, "name", None)
                curve_id = getattr(curve_entry, "id", None)
                if not curve_name or not curve_id:
                    continue
                normalized_name = curve_name.lower()
                if normalized_name in columns_by_name:
                    logger.warning(
                        "Multiple curve data columns share the name '%s'; only the first will be mapped.",
                        curve_name,
                    )
                    continue
                columns_by_name[normalized_name] = (curve_id, curve_name)
        else:
            column_name = column.name
            column_id = getattr(column, "data_column_id", None)
            if not column_name or not column_id:
                continue
            normalized_name = column_name.lower()
            if normalized_name in columns_by_name:
                logger.warning(
                    "Multiple data columns share the name '%s'; only the first will be mapped.",
                    column_name,
                )
                continue
            columns_by_name[normalized_name] = (column_id, column_name)

    header_lookup = {
        header_name.lower(): (row_key, header_name) for row_key, header_name in header_sequence
    }

    mapping = field_mapping or {}
    if mapping and mapping_direction == "column_to_csv":
        mapping = {value: key for key, value in mapping.items()}

    if mapping:
        for csv_header, column_name in mapping.items():
            if not isinstance(csv_header, str) or not isinstance(column_name, str):
                raise ValueError("field_mapping keys and values must be strings.")
            normalized_header = csv_header.lower()
            header_entry = header_lookup.get(normalized_header)
            if header_entry is None:
                logger.warning(
                    "field_mapping entry ignored: CSV header '%s' was not found in the preview.",
                    csv_header,
                )
                continue
            row_key, header_name = header_entry
            normalized_column = column_name.lower()
            matching_entry = columns_by_name.get(normalized_column)
            if matching_entry is None:
                logger.warning(
                    "field_mapping entry ignored: Column '%s' was not found on the template.",
                    column_name,
                )
                continue
            identifier, _display_name = matching_entry
            if identifier in used_columns:
                logger.info(
                    "Column %s already mapped; skipping CSV header '%s'.",
                    identifier,
                    header_name,
                )
                continue
            _assign_mapping(
                identifier=identifier,
                row_key=row_key,
                header_name=header_name,
                column_to_csv_key=column_to_csv_key,
                used_columns=used_columns,
                used_headers=used_headers,
            )

    for row_key, header_name in header_sequence:
        if header_name in used_headers:
            continue
        normalized_header = header_name.lower()
        matching_entry = columns_by_name.get(normalized_header)
        if matching_entry is None:
            logger.info("No matching column found for CSV header '%s'.", header_name)
            continue
        identifier, _display_name = matching_entry
        if identifier in used_columns:
            logger.info(
                "Column %s already mapped; skipping CSV header '%s'.",
                identifier,
                header_name,
            )
            continue
        _assign_mapping(
            identifier=identifier,
            row_key=row_key,
            header_name=header_name,
            column_to_csv_key=column_to_csv_key,
            used_columns=used_columns,
            used_headers=used_headers,
        )

    logger.debug("Resolved column-to-CSV mapping: %s", column_to_csv_key)
    return column_to_csv_key
