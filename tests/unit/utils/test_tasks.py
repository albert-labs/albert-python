"""Unit tests for task patch-payload generation and CSV/attachment helpers.

The ``generate_adv_patch_payload`` tests are allowed under the patch-builder
exception in OPINIONS.md: they guard non-obvious diff behavior for the
task-specific special attributes (``assigned_to``, ``inventory_information``,
``tags``, ``project``) with no I/O to fake.
"""

from __future__ import annotations

import types

import pytest
import requests
import responses

from albert.collections.tasks import TaskCollection
from albert.core.shared.models.base import EntityLink, EntityLinkWithName
from albert.core.shared.models.patch import PatchOperation
from albert.exceptions import AlbertException
from albert.resources.attachments import AttachmentMetadata
from albert.resources.data_templates import CurveDataEntityLink, DataColumnValue
from albert.resources.notes import Note, NoteAttachmentEntityLink
from albert.resources.parameters import ParameterCategory
from albert.resources.tags import Tag
from albert.resources.tasks import (
    AllocatedLot,
    BaseTask,
    BatchSizeUnit,
    BatchTask,
    Block,
    GeneralTask,
    PropertyTask,
    ReactionBatchTask,
    TaskInventoryInformation,
    TaskLotAllocation,
    TaskParameterAllocation,
    TaskPatchPayload,
    TaskState,
)
from albert.resources.worker_jobs import WorkerJob, WorkerJobState
from albert.resources.workflows import ParameterGroupSetpoints, ParameterSetpoint, Workflow
from albert.utils.tasks import (
    added_block_modes,
    build_property_payload,
    build_quantity_used_data,
    build_task_create_payload,
    build_task_metadata,
    check_batch_size_changes,
    child_workflow_block_ids,
    determine_extension,
    extract_extensions_from_attachment,
    fetch_csv_table_rows,
    generate_adv_patch_payload,
    get_current_workflow_id,
    interleave_task_blocks,
    is_metadata_item_list,
    map_csv_headers_to_columns,
    mirror_project_from_parent_id,
    resolve_attachment,
    resolve_parameter_row_id,
    resolve_task_block,
    resolve_task_lot_target,
    resolve_unassigned_task_state,
    wait_for_block_jobs,
)
from tests.unit.conftest import UNIT_BASE_URL

# ---------------------------------------------------------------------------
# mirror_project_from_parent_id
# ---------------------------------------------------------------------------


def test_mirror_project_from_parent_id_injects_project_for_project_parent():
    """Test that a Project parent_id is mirrored into a payload missing Project."""
    payload = {"name": "Task"}

    result = mirror_project_from_parent_id(payload=payload, parent_id="PRO1")

    assert result == {"name": "Task", "Project": {"id": "PRO1"}}


def test_mirror_project_from_parent_id_preserves_existing_project():
    """Test that an explicit Project in the payload is never overwritten."""
    payload = {"name": "Task", "Project": {"id": "PRO9"}}

    result = mirror_project_from_parent_id(payload=payload, parent_id="PRO1")

    assert result == {"name": "Task", "Project": {"id": "PRO9"}}


def test_mirror_project_from_parent_id_ignores_non_project_parent():
    """Test that an Inventory parent_id is not mirrored into Project."""
    payload = {"name": "Task"}

    result = mirror_project_from_parent_id(payload=payload, parent_id="INV1")

    assert result == {"name": "Task"}


def test_mirror_project_from_parent_id_no_parent_leaves_payload_untouched():
    """Test that a missing parent_id leaves the payload unchanged."""
    payload = {"name": "Task"}

    result = mirror_project_from_parent_id(payload=payload, parent_id=None)

    assert result == {"name": "Task"}


def test_mirror_project_from_parent_id_accepts_lowercase_prefix():
    """Test that a lowercase project prefix is still recognized as a Project ID."""
    payload = {"name": "Task"}

    result = mirror_project_from_parent_id(payload=payload, parent_id="pro1")

    assert result == {"name": "Task", "Project": {"id": "pro1"}}


# ---------------------------------------------------------------------------
# build_task_create_payload
# ---------------------------------------------------------------------------


def test_build_task_create_payload_sends_block_workflow_ids_only():
    """Test block workflows read with a name and category are sent by ID only."""
    task = PropertyTask(
        name="Task",
        blocks=[
            {
                "Datatemplate": [{"id": "DAT1"}],
                "Workflow": [{"id": "WFL2", "name": "Cure", "category": "FINAL"}],
            }
        ],
    )

    payload = build_task_create_payload(task=task)

    assert payload == {
        "name": "Task",
        "category": "Property",
        "Metadata": {},
        "Sources": [],
        "Blocks": [{"Datatemplate": [{"id": "DAT1"}], "Workflow": [{"id": "WFL2"}]}],
    }


def test_build_task_create_payload_sends_task_workflow_ids_only():
    """Test batch task workflows read with a name and category are sent by ID only."""
    task = BatchTask(
        name="Batch",
        workflows=[{"id": "WFL3", "name": "Mix", "category": "FINAL"}],
        blocks=[
            {"Datatemplate": [{"id": "DAT1"}], "Workflow": [Workflow(id="WFL2", name="Cure")]}
        ],
    )

    payload = build_task_create_payload(task=task)

    assert payload == {
        "name": "Batch",
        "category": "Batch",
        "Metadata": {},
        "Sources": [],
        "Workflow": [{"id": "WFL3"}],
        "Blocks": [{"Datatemplate": [{"id": "DAT1"}], "Workflow": [{"id": "WFL2"}]}],
    }


def test_build_task_create_payload_keeps_every_workflow_entry_in_order():
    """Test both workflow entries of a task read back are still sent, in order."""
    task = BatchTask(
        name="Batch",
        workflows=[
            {"id": "WFL1", "category": "FINAL"},
            {"id": "WFL1", "category": "INITIAL"},
        ],
        blocks=[
            {
                "Datatemplate": [{"id": "DAT1"}],
                "Workflow": [
                    {"id": "WFL4", "name": "Cure v2", "category": "FINAL"},
                    {"id": "WFL2", "name": "Cure", "category": "INITIAL"},
                ],
            }
        ],
    )

    payload = build_task_create_payload(task=task)

    assert (payload["Workflow"], payload["Blocks"][0]["Workflow"]) == (
        [{"id": "WFL1"}, {"id": "WFL1"}],
        [{"id": "WFL4"}, {"id": "WFL2"}],
    )


def test_build_task_create_payload_links_project_parent():
    """Test a task created under a project is linked to that project."""
    task = PropertyTask(
        name="Task",
        parent_id="PRO1",
        blocks=[{"Datatemplate": [{"id": "DAT1"}], "Workflow": [EntityLink(id="WFL1")]}],
    )

    payload = build_task_create_payload(task=task)

    assert payload == {
        "name": "Task",
        "category": "Property",
        "Metadata": {},
        "Sources": [],
        "parentId": "PRO1",
        "Project": {"id": "PRO1"},
        "Blocks": [{"Datatemplate": [{"id": "DAT1"}], "Workflow": [{"id": "WFL1"}]}],
    }


def test_build_task_create_payload_leaves_task_without_workflows_unchanged():
    """Test a task with no workflows or blocks is sent as dumped."""
    task = GeneralTask(name="Calibrate")

    payload = build_task_create_payload(task=task)

    assert payload == task.model_dump(mode="json", by_alias=True, exclude_none=True)


# ---------------------------------------------------------------------------
# resolve_unassigned_task_state
# ---------------------------------------------------------------------------


def test_resolve_unassigned_task_state_defaults_missing_state_to_unclaimed():
    """Test that an absent state resolves to Unclaimed."""
    assert resolve_unassigned_task_state(state=None) is TaskState.UNCLAIMED


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(TaskState.NOT_STARTED, id="not-started"),
        pytest.param(TaskState.IN_PROGRESS, id="in-progress"),
    ],
)
def test_resolve_unassigned_task_state_rejects_ownership_states(state):
    """Test that ownership states are rejected without an assignee."""
    with pytest.raises(AlbertException, match="requires an assignee"):
        resolve_unassigned_task_state(state=state)


@pytest.mark.parametrize(
    "state",
    [
        pytest.param(TaskState.UNCLAIMED, id="unclaimed"),
        pytest.param(TaskState.COMPLETED, id="completed"),
        pytest.param(TaskState.CLOSED, id="closed"),
        pytest.param(TaskState.CANCELLED, id="cancelled"),
    ],
)
def test_resolve_unassigned_task_state_preserves_allowed_explicit_states(state):
    """Test that explicit Unclaimed and terminal states pass through unchanged."""
    assert resolve_unassigned_task_state(state=state) is state


# ---------------------------------------------------------------------------
# child_workflow_block_ids
# ---------------------------------------------------------------------------


def test_child_workflow_block_ids_keeps_child_workflow_blocks_in_order():
    """Test that only child-workflow blocks are selected, in the order given."""
    modes = {
        "BLK3": "child_workflows",
        "BLK1": "legacy",
        "BLK2": "child_workflows",
        "BLK4": None,
        "BLK5": "future",
    }

    assert child_workflow_block_ids(modes=modes) == ["BLK3", "BLK2"]


@pytest.mark.parametrize(
    "mode",
    [
        pytest.param("legacy", id="legacy"),
        pytest.param(None, id="unreported"),
        pytest.param("future", id="unknown"),
    ],
)
def test_child_workflow_block_ids_treats_other_modes_as_legacy(mode):
    """Test that a legacy, unreported, or unknown mode needs no generation."""
    assert child_workflow_block_ids(modes={"BLK1": mode}) == []


# ---------------------------------------------------------------------------
# added_block_modes
# ---------------------------------------------------------------------------


def test_added_block_modes_maps_blocks_in_order_added():
    """Test that each added block maps to its combinations mode, in the order added."""
    data = {
        "blocks": [
            {"id": "BLK3", "taskId": "TAS1", "combinationsMode": "child_workflows", "jobId": None},
            {"id": "BLK2", "taskId": "TAS1", "combinationsMode": "legacy", "jobId": None},
            {"id": "BLK4", "taskId": "TAS1"},
        ]
    }

    modes = added_block_modes(data=data, task_id="TAS1")

    assert list(modes.items()) == [
        ("BLK3", "child_workflows"),
        ("BLK2", "legacy"),
        ("BLK4", None),
    ]


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(None, id="no-body"),
        pytest.param({}, id="no-blocks-key"),
        pytest.param({"blocks": []}, id="empty-blocks"),
        pytest.param([], id="not-an-object"),
    ],
)
def test_added_block_modes_raises_when_blocks_not_reported(data):
    """Test that a missing list of added blocks raises a clear error."""
    with pytest.raises(AlbertException, match="Blocks were added to task TAS1"):
        added_block_modes(data=data, task_id="TAS1")


# ---------------------------------------------------------------------------
# interleave_task_blocks
# ---------------------------------------------------------------------------


def test_interleave_task_blocks_alternates_tasks():
    """Test that blocks are ordered round robin across tasks, keeping each task's order."""
    block_ids = {"TAS1": ["BLK1", "BLK2", "BLK3"], "TAS2": ["BLK1"], "TAS3": ["BLK2", "BLK1"]}

    assert interleave_task_blocks(block_ids=block_ids) == [
        ("TAS1", "BLK1"),
        ("TAS2", "BLK1"),
        ("TAS3", "BLK2"),
        ("TAS1", "BLK2"),
        ("TAS3", "BLK1"),
        ("TAS1", "BLK3"),
    ]


def test_interleave_task_blocks_keeps_a_single_task_in_order():
    """Test that a single task's blocks keep their order."""
    assert interleave_task_blocks(block_ids={"TAS1": ["BLK2", "BLK1"]}) == [
        ("TAS1", "BLK2"),
        ("TAS1", "BLK1"),
    ]


def test_interleave_task_blocks_returns_empty_for_no_tasks():
    """Test that no tasks give no blocks."""
    assert interleave_task_blocks(block_ids={}) == []


# ---------------------------------------------------------------------------
# wait_for_block_jobs
# ---------------------------------------------------------------------------


def _job(job_id: str, state: WorkerJobState) -> WorkerJob:
    return WorkerJob(albert_id=job_id, job_type="createChildWorkflows", metadata={}, state=state)


def test_wait_for_block_jobs_returns_finished_jobs_in_order():
    """Test that each block maps to its finished job, in the order given."""
    started = {
        ("TAS1", "BLK1"): _job("JOB1", WorkerJobState.SUBMITTED),
        ("TAS1", "BLK2"): _job("JOB2", WorkerJobState.SUBMITTED),
    }
    done = {
        "JOB1": _job("JOB1", WorkerJobState.SUCCESSFUL),
        "JOB2": _job("JOB2", WorkerJobState.FAILED),
    }

    finished = wait_for_block_jobs(jobs=started, wait=lambda key, job: done[job.albert_id])

    assert list(finished.items()) == [
        (("TAS1", "BLK1"), done["JOB1"]),
        (("TAS1", "BLK2"), done["JOB2"]),
    ]


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(TimeoutError("still running"), id="timeout"),
        pytest.param(AlbertException("not found"), id="albert-error"),
        pytest.param(requests.ConnectionError("connection dropped"), id="connection-error"),
    ],
)
def test_wait_for_block_jobs_keeps_waiting_after_a_block_raises(error: Exception):
    """Test that a block whose wait raises maps to None and later blocks are still waited for."""
    started = {
        ("TAS1", "BLK1"): _job("JOB1", WorkerJobState.SUBMITTED),
        ("TAS1", "BLK2"): _job("JOB2", WorkerJobState.SUBMITTED),
    }
    done = _job("JOB2", WorkerJobState.SUCCESSFUL)

    def wait(key: tuple[str, str], job: WorkerJob) -> WorkerJob:
        if job.albert_id == "JOB1":
            raise error
        return done

    finished = wait_for_block_jobs(jobs=started, wait=wait)

    assert finished == {("TAS1", "BLK1"): None, ("TAS1", "BLK2"): done}


def _payload(offline_session, *, existing: GeneralTask, updated: GeneralTask):
    return generate_adv_patch_payload(
        collection=TaskCollection(session=offline_session),
        existing=existing,
        updated=updated,
    )


# ---------------------------------------------------------------------------
# generate_adv_patch_payload -- assigned_to
# ---------------------------------------------------------------------------


def test_assigned_to_unset_emits_no_op(offline_session):
    """Test that an omitted assigned_to on the caller's update object is left untouched."""
    existing = GeneralTask(
        id="TAS1", name="Task", assigned_to=EntityLinkWithName(id="USR1", name="Alice")
    )
    updated = GeneralTask(id="TAS1", name="Task")

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


def test_assigned_to_explicit_none_emits_delete(offline_session):
    """Test that explicitly clearing assigned_to emits a delete op with the old value."""
    existing = GeneralTask(
        id="TAS1", name="Task", assigned_to=EntityLinkWithName(id="USR1", name="Alice")
    )
    updated = GeneralTask(id="TAS1", name="Task", assigned_to=None)

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {
            "operation": PatchOperation.DELETE,
            "attribute": "AssignedTo",
            "oldValue": EntityLinkWithName(id="USR1", name="Alice"),
        }
    ]


def test_assigned_to_add_when_previously_unset(offline_session):
    """Test that setting assigned_to when there was none emits an add op."""
    existing = GeneralTask(id="TAS1", name="Task")
    updated = GeneralTask(
        id="TAS1", name="Task", assigned_to=EntityLinkWithName(id="USR2", name="Bob")
    )

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {
            "operation": PatchOperation.ADD,
            "attribute": "AssignedTo",
            "newValue": EntityLinkWithName(id="USR2", name="Bob"),
        }
    ]


def test_assigned_to_update_when_id_changes(offline_session):
    """Test that reassigning to a different user emits an update op with a bare-id old value."""
    existing = GeneralTask(
        id="TAS1", name="Task", assigned_to=EntityLinkWithName(id="USR1", name="Alice")
    )
    updated = GeneralTask(
        id="TAS1", name="Task", assigned_to=EntityLinkWithName(id="USR2", name="Bob")
    )

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {
            "operation": PatchOperation.UPDATE,
            "attribute": "AssignedTo",
            "oldValue": EntityLink(id="USR1"),
            "newValue": EntityLinkWithName(id="USR2", name="Bob"),
        }
    ]


def test_assigned_to_unchanged_id_with_different_name_is_no_op(offline_session):
    """Test that a name-only difference on the same assignee id emits no op."""
    existing = GeneralTask(
        id="TAS1", name="Task", assigned_to=EntityLinkWithName(id="USR1", name="Alice")
    )
    updated = GeneralTask(
        id="TAS1", name="Task", assigned_to=EntityLinkWithName(id="USR1", name="Alice B.")
    )

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


def test_assigned_to_explicit_none_when_already_unset_is_no_op(offline_session):
    """Test that explicitly setting assigned_to to None when it was already unset is a no-op."""
    existing = GeneralTask(id="TAS1", name="Task")
    updated = GeneralTask(id="TAS1", name="Task", assigned_to=None)

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


# ---------------------------------------------------------------------------
# generate_adv_patch_payload -- inventory_information
# ---------------------------------------------------------------------------


def test_inventory_information_unset_emits_no_op(offline_session):
    """Test that an omitted inventory_information is left untouched."""
    existing = GeneralTask(
        id="TAS1",
        name="Task",
        inventory_information=[TaskInventoryInformation(inventory_id="INV1")],
    )
    updated = GeneralTask(id="TAS1", name="Task")

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


def test_inventory_information_explicit_empty_clears_existing(offline_session):
    """Test that clearing inventory_information to [] deletes every existing entry."""
    existing = GeneralTask(
        id="TAS1",
        name="Task",
        inventory_information=[
            TaskInventoryInformation(inventory_id="INV1", lot_id="LOT1"),
            TaskInventoryInformation(inventory_id="INV2"),
        ],
    )
    updated = GeneralTask(id="TAS1", name="Task", inventory_information=[])

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {
            "operation": PatchOperation.DELETE,
            "attribute": "inventory",
            "oldValue": [{"id": "INV1", "lotId": "LOT1"}, {"id": "INV2"}],
        }
    ]


def test_inventory_information_add_and_remove_by_key(offline_session):
    """Test that add/remove are keyed on inventory_id#lot_id, in add-then-delete order."""
    existing = GeneralTask(
        id="TAS1",
        name="Task",
        inventory_information=[
            TaskInventoryInformation(inventory_id="INV1", lot_id="LOT1"),
            TaskInventoryInformation(inventory_id="INV2"),
        ],
    )
    updated = GeneralTask(
        id="TAS1",
        name="Task",
        inventory_information=[
            TaskInventoryInformation(inventory_id="INV2"),
            TaskInventoryInformation(inventory_id="INV3", lot_id="LOT3"),
        ],
    )

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {
            "operation": PatchOperation.ADD,
            "attribute": "inventory",
            "newValue": [{"id": "INV3", "lotId": "LOT3"}],
        },
        {
            "operation": PatchOperation.DELETE,
            "attribute": "inventory",
            "oldValue": [{"id": "INV1", "lotId": "LOT1"}],
        },
    ]


def test_inventory_information_replacing_only_item_adds_before_deleting(offline_session):
    """Test that swapping a task's only inventory item adds the new one before removing the old."""
    existing = GeneralTask(
        id="TAS1",
        name="Task",
        inventory_information=[TaskInventoryInformation(inventory_id="INV1")],
    )
    updated = GeneralTask(
        id="TAS1",
        name="Task",
        inventory_information=[TaskInventoryInformation(inventory_id="INV2")],
    )

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {
            "operation": PatchOperation.ADD,
            "attribute": "inventory",
            "newValue": [{"id": "INV2"}],
        },
        {
            "operation": PatchOperation.DELETE,
            "attribute": "inventory",
            "oldValue": [{"id": "INV1"}],
        },
    ]


def test_inventory_information_unchanged_is_no_op(offline_session):
    """Test that an identical inventory_id/lot_id list emits no operations."""
    items = [TaskInventoryInformation(inventory_id="INV1", lot_id="LOT1")]
    existing = GeneralTask(id="TAS1", name="Task", inventory_information=list(items))
    updated = GeneralTask(id="TAS1", name="Task", inventory_information=list(items))

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


def _item(
    inventory_id: str, batch_size: float | None = None, **kwargs
) -> TaskInventoryInformation:
    return TaskInventoryInformation(
        inventory_id=inventory_id, lot_id=f"LOT{inventory_id[-1]}", batch_size=batch_size, **kwargs
    )


def _batch_size_tasks(
    *, new_items: list[TaskInventoryInformation], task_cls: type[BaseTask] = BatchTask, **fields
) -> tuple[BaseTask, BaseTask]:
    """Build an existing task (in Kg by default) with two items at 1.0 and 2.0, and its update."""
    unit = fields.pop("existing_unit", BatchSizeUnit.KILOGRAMS)
    if "batch_size_unit" in task_cls.model_fields:
        fields_existing = {"batch_size_unit": unit}
    else:
        fields_existing = {}
    existing = task_cls(
        id="TAS1",
        name="Task",
        state=fields.pop("existing_state", TaskState.IN_PROGRESS),
        **fields_existing,
        inventory_information=[
            _item("INV1", 1.0, inv_lot_unique_id="INV1#LOT1#1"),
            _item("INV2", 2.0, inv_lot_unique_id="INV2#LOT2#1"),
        ],
    )
    updated = task_cls(id="TAS1", name="Task", inventory_information=new_items, **fields)
    return existing, updated


def _batch_size_op(unique_id: str, old: float, new: float) -> dict:
    return {
        "operation": PatchOperation.UPDATE,
        "attribute": "batchSize",
        "invLotUniqueId": unique_id,
        "oldValue": old,
        "newValue": new,
    }


def test_inventory_information_changed_batch_size_emits_update(offline_session):
    """Test that only kept items whose batch size changed get a batch size update."""
    existing, updated = _batch_size_tasks(
        new_items=[
            _item("INV1", 5.0),
            _item("INV2", 2.0),
        ]
    )

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [_batch_size_op("INV1#LOT1#1", 1.0, 5.0)]


def test_inventory_information_changed_batch_size_on_every_item(offline_session):
    """Test that each kept item with a changed batch size gets its own update."""
    existing, updated = _batch_size_tasks(new_items=[_item("INV1", 5.0), _item("INV2", 7.0)])

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        _batch_size_op("INV1#LOT1#1", 1.0, 5.0),
        _batch_size_op("INV2#LOT2#1", 2.0, 7.0),
    ]


def test_batch_size_update_keeps_inv_lot_unique_id_when_sent(offline_session):
    """Test that a batch size update keeps the item's invLotUniqueId in the sent body."""
    existing, updated = _batch_size_tasks(new_items=[_item("INV1", 5.0), _item("INV2", 2.0)])
    [datum] = _payload(offline_session, existing=existing, updated=updated).data

    body = TaskPatchPayload(data=[datum], id="TAS1").model_dump(
        mode="json", by_alias=True, exclude_none=True
    )

    assert body == {
        "data": [
            {
                "operation": "update",
                "attribute": "batchSize",
                "invLotUniqueId": "INV1#LOT1#1",
                "oldValue": 1.0,
                "newValue": 5.0,
            }
        ],
        "id": "TAS1",
    }


def _duplicate_row_tasks(
    *, new_items: list[TaskInventoryInformation]
) -> tuple[BatchTask, BatchTask]:
    """Build an existing task holding INV1/LOT1 twice (1.0 and 2.0), and its update."""
    existing = BatchTask(
        id="TAS1",
        name="Task",
        state=TaskState.IN_PROGRESS,
        batch_size_unit=BatchSizeUnit.KILOGRAMS,
        inventory_information=[
            _item("INV1", 1.0, inv_lot_unique_id="INV1#LOT1#1"),
            _item("INV1", 2.0, inv_lot_unique_id="INV1#LOT1#2"),
        ],
    )
    updated = BatchTask(id="TAS1", name="Task", inventory_information=new_items)
    return existing, updated


@pytest.mark.parametrize(
    ("new_items", "expected"),
    [
        (
            [
                _item("INV1", 5.0, inv_lot_unique_id="INV1#LOT1#1"),
                _item("INV1", 2.0, inv_lot_unique_id="INV1#LOT1#2"),
            ],
            [_batch_size_op("INV1#LOT1#1", 1.0, 5.0)],
        ),
        (
            [
                _item("INV1", 1.0, inv_lot_unique_id="INV1#LOT1#1"),
                _item("INV1", 7.0, inv_lot_unique_id="INV1#LOT1#2"),
            ],
            [_batch_size_op("INV1#LOT1#2", 2.0, 7.0)],
        ),
        (
            [
                _item("INV1", 2.0, inv_lot_unique_id="INV1#LOT1#2"),
                _item("INV1", 1.0, inv_lot_unique_id="INV1#LOT1#1"),
            ],
            [],
        ),
    ],
    ids=["first-occurrence", "second-occurrence", "reordered-unchanged"],
)
def test_batch_size_change_targets_the_matching_occurrence(offline_session, new_items, expected):
    """Test that a batch size change on a repeated inventory and lot targets the edited row."""
    existing, updated = _duplicate_row_tasks(new_items=new_items)

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == expected


def test_batch_size_change_on_repeated_item_without_unique_id_raises(offline_session):
    """Test that changing a repeated inventory and lot without naming the row raises."""
    existing, updated = _duplicate_row_tasks(new_items=[_item("INV1", 5.0)])

    with pytest.raises(ValueError, match="appears more than once"):
        _payload(offline_session, existing=existing, updated=updated)


@pytest.mark.parametrize(
    "new_items",
    [
        [_item("INV1", 1.0), _item("INV2", 2.0)],
        [
            TaskInventoryInformation(inventory_id="INV1", lot_id="LOT1"),
            TaskInventoryInformation(inventory_id="INV2", lot_id="LOT2"),
        ],
    ],
    ids=["unchanged", "unset"],
)
def test_inventory_information_batch_size_unchanged_or_unset_is_no_op(offline_session, new_items):
    """Test that equal or omitted batch sizes on kept inventory items emit no operations."""
    existing, updated = _batch_size_tasks(new_items=new_items)

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


_REFUSED_BATCH_SIZE_CASES = pytest.mark.parametrize(
    ("task_cls", "fields", "new_batch_size", "match"),
    [
        (BatchTask, {}, None, "cannot be cleared"),
        (BatchTask, {}, 0.0, "between 0.001 and 999999"),
        (BatchTask, {}, -5.0, "between 0.001 and 999999"),
        (BatchTask, {}, 0.0009, "between 0.001 and 999999 on a task in Kg"),
        (BatchTask, {}, 999999.5, "between 0.001 and 999999 on a task in Kg"),
        (BatchTask, {}, 1_000_000.0, "between 0.001 and 999999 on a task in Kg"),
        (BatchTask, {"existing_unit": BatchSizeUnit.GRAMS}, 0.000009, "in g"),
        (BatchTask, {"existing_unit": BatchSizeUnit.GRAMS}, 1_000_000.0, "in g"),
        (BatchTask, {"existing_unit": BatchSizeUnit.POUNDS}, 0.0009, "in lbs"),
        (BatchTask, {"existing_unit": BatchSizeUnit.POUNDS}, 1_000_000.0, "in lbs"),
        (
            BatchTask,
            {"batch_size_unit": BatchSizeUnit.GRAMS},
            0.0005,
            "in Kg",
        ),
        (BatchTask, {"existing_unit": None}, 5.0, "without a batch size unit"),
        (ReactionBatchTask, {}, 5.0, "not ReactionBatch"),
        (GeneralTask, {}, 5.0, "not General"),
        (BatchTask, {"existing_state": TaskState.COMPLETED}, 5.0, "Completed"),
        (BatchTask, {"existing_state": TaskState.CLOSED}, 5.0, "Closed"),
        (BatchTask, {"existing_state": TaskState.CANCELLED}, 5.0, "Cancelled"),
        (BatchTask, {"state": TaskState.COMPLETED}, 5.0, "Completed"),
    ],
    ids=[
        "explicit-none",
        "zero",
        "negative",
        "kg-below-min",
        "kg-above-max",
        "kg-one-million",
        "g-below-min",
        "g-above-max",
        "lbs-below-min",
        "lbs-above-max",
        "unit-changed-to-g-checks-stored-kg",
        "no-unit",
        "reaction-batch",
        "general",
        "completed",
        "closed",
        "cancelled",
        "moving-to-completed",
    ],
)


@pytest.mark.parametrize(
    ("fields", "new_batch_size"),
    [
        ({}, 0.001),
        ({}, 999999.0),
        ({"existing_unit": BatchSizeUnit.GRAMS}, 0.00001),
        ({"existing_unit": BatchSizeUnit.GRAMS}, 999999.0),
        ({"existing_unit": BatchSizeUnit.POUNDS}, 0.001),
        ({"existing_unit": BatchSizeUnit.POUNDS}, 999999.0),
        (
            {"existing_unit": BatchSizeUnit.GRAMS, "batch_size_unit": BatchSizeUnit.KILOGRAMS},
            0.0005,
        ),
    ],
    ids=[
        "kg-min",
        "kg-max",
        "g-min",
        "g-max",
        "lbs-min",
        "lbs-max",
        "unit-changed-to-kg-checks-stored-g",
    ],
)
def test_batch_size_at_accepted_bounds_emits_update(offline_session, fields, new_batch_size):
    """Test that a batch size inside the accepted range for the task's unit is sent."""
    existing, updated = _batch_size_tasks(
        new_items=[_item("INV1", new_batch_size), _item("INV2", 2.0)], **fields
    )

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert _batch_size_op("INV1#LOT1#1", 1.0, new_batch_size) in payload.data


@_REFUSED_BATCH_SIZE_CASES
def test_refused_batch_size_change_raises_before_any_operation(
    offline_session, task_cls, fields, new_batch_size, match
):
    """Test that a batch size change the platform refuses raises, even alongside a name change."""
    existing, updated = _batch_size_tasks(
        new_items=[_item("INV1", new_batch_size), _item("INV2", 2.0)],
        task_cls=task_cls,
        **fields,
    )
    updated.name = "Renamed"

    with pytest.raises(ValueError, match=match):
        _payload(offline_session, existing=existing, updated=updated)


@_REFUSED_BATCH_SIZE_CASES
def test_check_batch_size_changes_raises_for_refused_change(
    task_cls, fields, new_batch_size, match
):
    """Test that the standalone batch size check refuses the same changes, with no session."""
    existing, updated = _batch_size_tasks(
        new_items=[_item("INV1", new_batch_size), _item("INV2", 2.0)],
        task_cls=task_cls,
        **fields,
    )

    with pytest.raises(ValueError, match=match):
        check_batch_size_changes(existing=existing, updated=updated)


def test_check_batch_size_changes_ignores_unset_inventory():
    """Test that the batch size check passes when the caller did not set inventory items."""
    existing, _ = _batch_size_tasks(new_items=[], existing_state=TaskState.COMPLETED)

    check_batch_size_changes(existing=existing, updated=BatchTask(id="TAS1", name="Renamed"))


# ---------------------------------------------------------------------------
# generate_adv_patch_payload -- tags
# ---------------------------------------------------------------------------


def test_tags_unset_emits_no_op(offline_session):
    """Test that an omitted tags list is left untouched."""
    existing = GeneralTask(id="TAS1", name="Task", tags=[Tag(id="TAG1", tag="A")])
    updated = GeneralTask(id="TAS1", name="Task")

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


def test_tags_explicit_empty_clears_existing(offline_session):
    """Test that clearing tags to [] deletes every existing tag id."""
    existing = GeneralTask(
        id="TAS1",
        name="Task",
        tags=[Tag(id="TAG1", tag="A"), Tag(id="TAG2", tag="B")],
    )
    updated = GeneralTask(id="TAS1", name="Task", tags=[])

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert len(payload.data) == 2
    assert all(
        op["operation"] == PatchOperation.DELETE and op["attribute"] == "tagId"
        for op in payload.data
    )
    assert {op["oldValue"][0] for op in payload.data} == {"TAG1", "TAG2"}


def test_tags_add_and_remove(offline_session):
    """Test that a tag swap emits one add op and one delete op, add first."""
    existing = GeneralTask(id="TAS1", name="Task", tags=[Tag(id="TAG1", tag="A")])
    updated = GeneralTask(id="TAS1", name="Task", tags=[Tag(id="TAG2", tag="B")])

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {"operation": PatchOperation.ADD, "attribute": "tagId", "newValue": ["TAG2"]},
        {"operation": PatchOperation.DELETE, "attribute": "tagId", "oldValue": ["TAG1"]},
    ]


def test_tags_unchanged_by_id_is_no_op_even_if_text_differs(offline_session):
    """Test that tags are diffed by id only; a text-only difference is a no-op."""
    existing = GeneralTask(id="TAS1", name="Task", tags=[Tag(id="TAG1", tag="A")])
    updated = GeneralTask(id="TAS1", name="Task", tags=[Tag(id="TAG1", tag="A-renamed")])

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


# ---------------------------------------------------------------------------
# generate_adv_patch_payload -- project
# ---------------------------------------------------------------------------


def test_project_unset_emits_no_op(offline_session):
    """Test that an omitted project is left untouched."""
    existing = GeneralTask(id="TAS1", name="Task", project=EntityLink(id="PRO1"))
    updated = GeneralTask(id="TAS1", name="Task")

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


def test_project_explicit_none_emits_delete(offline_session):
    """Test that clearing project emits a delete op with the old project id."""
    existing = GeneralTask(id="TAS1", name="Task", project=EntityLink(id="PRO1"))
    updated = GeneralTask(id="TAS1", name="Task", project=None)

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {"operation": PatchOperation.DELETE, "attribute": "projectId", "oldValue": "PRO1"}
    ]


def test_project_add_when_previously_unset(offline_session):
    """Test that setting a project when there was none emits an add op."""
    existing = GeneralTask(id="TAS1", name="Task")
    updated = GeneralTask(id="TAS1", name="Task", project=EntityLink(id="PRO1"))

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {"operation": PatchOperation.ADD, "attribute": "projectId", "newValue": "PRO1"}
    ]


def test_project_update_when_id_changes(offline_session):
    """Test that reassigning to a different project emits an update op."""
    existing = GeneralTask(id="TAS1", name="Task", project=EntityLink(id="PRO1"))
    updated = GeneralTask(id="TAS1", name="Task", project=EntityLink(id="PRO2"))

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == [
        {
            "operation": PatchOperation.UPDATE,
            "attribute": "projectId",
            "oldValue": "PRO1",
            "newValue": "PRO2",
        }
    ]


def test_project_unchanged_is_no_op(offline_session):
    """Test that an unchanged project id emits no operation."""
    existing = GeneralTask(id="TAS1", name="Task", project=EntityLink(id="PRO1"))
    updated = GeneralTask(id="TAS1", name="Task", project=EntityLink(id="PRO1"))

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.data == []


def test_project_raises_when_existing_has_multiple_projects(offline_session):
    """Test that updating project is rejected when the task has multiple projects."""
    existing = GeneralTask(
        id="TAS1", name="Task", project=[EntityLink(id="PRO1"), EntityLink(id="PRO2")]
    )
    updated = GeneralTask(id="TAS1", name="Task", project=EntityLink(id="PRO3"))

    with pytest.raises(ValueError, match="multiple associated projects"):
        _payload(offline_session, existing=existing, updated=updated)


# ---------------------------------------------------------------------------
# generate_adv_patch_payload -- combined with base fields
# ---------------------------------------------------------------------------


def test_base_and_special_fields_combine_in_one_payload(offline_session):
    """Test that a base field diff and a special-attribute diff both land in one payload."""
    existing = GeneralTask(id="TAS1", name="Old Name", tags=[Tag(id="TAG1", tag="A")])
    updated = GeneralTask(id="TAS1", name="New Name", tags=[])

    payload = _payload(offline_session, existing=existing, updated=updated)

    assert payload.id == "TAS1"
    assert len(payload.data) == 2
    name_op, tags_op = payload.data
    assert name_op.attribute == "name"
    assert name_op.operation == PatchOperation.UPDATE
    assert name_op.old_value == "Old Name"
    assert name_op.new_value == "New Name"
    assert tags_op == {
        "operation": PatchOperation.DELETE,
        "attribute": "tagId",
        "oldValue": ["TAG1"],
    }


# ---------------------------------------------------------------------------
# determine_extension
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "filename,expected",
    [
        pytest.param(None, None, id="none"),
        pytest.param("report.CSV", "csv", id="uppercase-extension-lowered"),
        pytest.param("archive.tar.gz", "gz", id="only-last-suffix"),
        pytest.param("README", "", id="no-extension"),
        pytest.param(".hidden", "", id="dotfile-has-no-suffix"),
    ],
)
def test_determine_extension(filename, expected):
    """Test extension extraction across filenames with and without a suffix."""
    assert determine_extension(filename=filename) == expected


# ---------------------------------------------------------------------------
# extract_extensions_from_attachment
# ---------------------------------------------------------------------------


def test_extract_extensions_returns_empty_set_for_none_attachment():
    """Test that a None attachment yields an empty extension set."""
    assert extract_extensions_from_attachment(attachment=None) == set()


def test_extract_extensions_returns_empty_set_when_metadata_missing():
    """Test that an attachment with no metadata yields an empty extension set."""
    attachment = types.SimpleNamespace(metadata=None)
    assert extract_extensions_from_attachment(attachment=attachment) == set()


def test_extract_extensions_returns_empty_set_when_extensions_missing_or_empty():
    """Test that missing or empty metadata.extensions yields an empty extension set."""
    attachment = types.SimpleNamespace(metadata=AttachmentMetadata(extensions=None))
    assert extract_extensions_from_attachment(attachment=attachment) == set()

    attachment = types.SimpleNamespace(metadata=AttachmentMetadata(extensions=[]))
    assert extract_extensions_from_attachment(attachment=attachment) == set()


def test_extract_extensions_lowercases_and_strips_leading_dot():
    """Test that extension names are lowercased and stripped of a leading dot."""
    attachment = types.SimpleNamespace(
        metadata=AttachmentMetadata(
            extensions=[
                EntityLinkWithName(id="X", name=".CSV"),
                EntityLinkWithName(id="Y", name="TXT"),
            ]
        )
    )

    assert extract_extensions_from_attachment(attachment=attachment) == {"csv", "txt"}


def test_extract_extensions_skips_entries_with_non_string_name():
    """Test that an extension entry without a string name is skipped, not raised."""
    metadata = AttachmentMetadata.model_construct(
        extensions=[
            types.SimpleNamespace(name=123),
            EntityLinkWithName(id="Y", name="csv"),
        ]
    )
    attachment = types.SimpleNamespace(metadata=metadata)

    assert extract_extensions_from_attachment(attachment=attachment) == {"csv"}


# ---------------------------------------------------------------------------
# is_metadata_item_list
# ---------------------------------------------------------------------------


def test_is_metadata_item_list_false_for_non_metadata_field():
    """Test that a field not prefixed with 'Metadata.' is never list-typed."""
    existing = GeneralTask(id="TAS1", name="Task")
    updated = GeneralTask(id="TAS1", name="Task")

    assert (
        is_metadata_item_list(
            existing_object=existing, updated_object=updated, metadata_field="name"
        )
        is False
    )


def test_is_metadata_item_list_true_when_existing_value_is_a_list():
    """Test that a list-valued existing metadata entry is detected."""
    existing = GeneralTask(id="TAS1", name="Task", metadata={"colors": [EntityLink(id="LST1")]})
    updated = GeneralTask(id="TAS1", name="Task", metadata={})

    assert (
        is_metadata_item_list(
            existing_object=existing, updated_object=updated, metadata_field="Metadata.colors"
        )
        is True
    )


def test_is_metadata_item_list_true_when_updated_value_is_a_list():
    """Test that a list-valued updated metadata entry is detected even if existing is not."""
    existing = GeneralTask(id="TAS1", name="Task", metadata={"colors": "red"})
    updated = GeneralTask(id="TAS1", name="Task", metadata={"colors": [EntityLink(id="LST1")]})

    assert (
        is_metadata_item_list(
            existing_object=existing, updated_object=updated, metadata_field="Metadata.colors"
        )
        is True
    )


def test_is_metadata_item_list_false_when_neither_value_is_a_list():
    """Test that scalar metadata values on both sides are not list-typed."""
    existing = GeneralTask(id="TAS1", name="Task", metadata={"colors": "red"})
    updated = GeneralTask(id="TAS1", name="Task", metadata={"colors": "blue"})

    assert (
        is_metadata_item_list(
            existing_object=existing, updated_object=updated, metadata_field="Metadata.colors"
        )
        is False
    )


def test_is_metadata_item_list_initializes_none_metadata_to_empty_dict():
    """Test that a None metadata dict is coerced to {} rather than raising."""
    existing = GeneralTask.model_construct(id="TAS1", name="Task", metadata=None)
    updated = GeneralTask.model_construct(id="TAS1", name="Task", metadata=None)

    result = is_metadata_item_list(
        existing_object=existing, updated_object=updated, metadata_field="Metadata.colors"
    )

    assert result is False
    assert existing.metadata == {}
    assert updated.metadata == {}


# ---------------------------------------------------------------------------
# build_property_payload
# ---------------------------------------------------------------------------


def _column(data_column_id: str, sequence: str) -> DataColumnValue:
    return DataColumnValue(data_column_id=data_column_id, sequence=sequence)


def test_build_property_payload_creates_one_property_per_mapped_value():
    """Test that each mapped CSV value becomes a TaskPropertyCreate for its column."""
    columns = [_column("DAC1", "1"), _column("DAC2", "2")]
    rows = [{"col0": "12.5", "col1": "red"}]
    mapping = {"DAC1": "col0", "DAC2": "col1"}

    properties = build_property_payload(
        data_rows=rows,
        column_to_csv_key=mapping,
        data_columns=columns,
        interval="default",
        data_template_id="DAT1",
    )

    assert len(properties) == 2
    prop = next(p for p in properties if p.data_column.data_column_id == "DAC1")
    assert prop.value == "12.5"
    assert prop.visible_trial_number == 1
    assert prop.interval_combination == "default"
    assert prop.data_template == EntityLink(id="DAT1")
    assert prop.data_column.column_sequence == "1"


@pytest.mark.parametrize("value", [None, ""], ids=["none", "empty-string"])
def test_build_property_payload_skips_missing_values(value):
    """Test that a None or empty-string cell value produces no property."""
    properties = build_property_payload(
        data_rows=[{"col0": value}],
        column_to_csv_key={"DAC1": "col0"},
        data_columns=[_column("DAC1", "1")],
        interval="default",
        data_template_id="DAT1",
    )

    assert properties == []


def test_build_property_payload_skips_mapping_with_no_matching_column():
    """Test that a mapping entry pointing at an unknown column id produces no property."""
    properties = build_property_payload(
        data_rows=[{"col0": "5"}],
        column_to_csv_key={"DAC-unknown": "col0"},
        data_columns=[_column("DAC1", "1")],
        interval="default",
        data_template_id="DAT1",
    )

    assert properties == []


def test_build_property_payload_ignores_falsy_columns():
    """Test that a None entry in data_columns does not break lookup construction."""
    properties = build_property_payload(
        data_rows=[{"col0": "5"}],
        column_to_csv_key={"DAC1": "col0"},
        data_columns=[None],
        interval="default",
        data_template_id="DAT1",
    )

    assert properties == []


def test_build_property_payload_multiple_rows_increment_trial_number():
    """Test that visible_trial_number increments per row, starting at 1."""
    properties = build_property_payload(
        data_rows=[{"col0": "1"}, {"col0": "2"}, {"col0": "3"}],
        column_to_csv_key={"DAC1": "col0"},
        data_columns=[_column("DAC1", "1")],
        interval="default",
        data_template_id="DAT1",
    )

    assert [p.visible_trial_number for p in properties] == [1, 2, 3]
    assert [p.value for p in properties] == ["1", "2", "3"]


# ---------------------------------------------------------------------------
# build_task_metadata
# ---------------------------------------------------------------------------


def test_build_task_metadata_builds_inventories_and_blockdata():
    """Test that task metadata rolls up inventories, data templates, and workflows."""
    block = Block(
        id="BLK1",
        workflow=[EntityLink(id="WFL1", name="Workflow A")],
        data_template=[EntityLink(id="DAT1", name="Data Template A")],
    )
    task = PropertyTask(
        id="TAS1",
        name="Task",
        blocks=[block],
        inventory_information=[TaskInventoryInformation(inventory_id="INV1", lot_id="LOT1")],
    )

    metadata = build_task_metadata(task=task, block_id="BLK1", filename="results.csv")

    assert metadata.filename == "results.csv"
    assert metadata.task_id == "TAS1"
    assert metadata.block_id == "BLK1"
    assert len(metadata.inventories) == 1
    assert metadata.inventories[0].inventory_id == "INV1"
    assert metadata.inventories[0].lot_id == "LOT1"
    assert metadata.blockdata.id == "BLK1"
    assert [dt.id for dt in metadata.blockdata.datatemplate] == ["DAT1"]
    assert [dt.name for dt in metadata.blockdata.datatemplate] == ["Data Template A"]
    assert [wf.albert_id for wf in metadata.blockdata.workflow] == ["WFL1"]
    assert [wf.name for wf in metadata.blockdata.workflow] == ["Workflow A"]


def test_build_task_metadata_raises_when_block_not_found():
    """Test that requesting metadata for a missing block id raises ValueError."""
    task = PropertyTask(id="TAS1", name="Task", blocks=[])

    with pytest.raises(ValueError, match="not found"):
        build_task_metadata(task=task, block_id="BLK1", filename=None)


def test_build_task_metadata_defaults_inventories_to_empty_list():
    """Test that a task with no inventory_information produces an empty inventories list."""
    block = Block(
        id="BLK1",
        workflow=[EntityLink(id="WFL1", name="Workflow A")],
        data_template=[EntityLink(id="DAT1", name="Data Template A")],
    )
    task = PropertyTask(id="TAS1", name="Task", blocks=[block])

    metadata = build_task_metadata(task=task, block_id="BLK1", filename=None)

    assert metadata.inventories == []


def test_build_task_metadata_v2_autodetect_from_intervals_start_from():
    """Test that a block with intervals_start_from defaults to schemaVersion=2."""
    block = Block(
        id="BLK1",
        workflow=[EntityLink(id="WFL1", name="Workflow A")],
        data_template=[EntityLink(id="DAT1", name="Data Template A")],
        intervals_start_from="all",
    )
    task = PropertyTask(
        id="TAS1",
        name="Task",
        blocks=[block],
        inventory_information=[TaskInventoryInformation(inventory_id="INV1", lot_id="LOT1")],
    )

    metadata = build_task_metadata(task=task, block_id="BLK1", filename="results.csv")

    assert metadata.schema_version == 2
    assert metadata.data_template_id == "DAT1"
    assert metadata.blockdata is None
    assert metadata.intervals is not None
    assert metadata.intervals.columns == []
    assert metadata.intervals.combos == []
    assert len(metadata.inventories) == 1
    assert metadata.inventories[0].id == "INV1"
    assert metadata.inventories[0].inventory_id == "INV1"

    payload_dict = metadata.to_payload_dict()
    assert payload_dict["schemaVersion"] == 2
    assert payload_dict["dataTemplateId"] == "DAT1"
    assert "inventories" in payload_dict
    assert "Blockdata" not in payload_dict


def test_build_task_metadata_v2_autodetect_from_combinations_mode():
    """Test that a child-workflow block with no other interval markers uses schemaVersion=2."""
    block = Block(
        id="BLK1",
        workflow=[EntityLink(id="WFL1", name="Workflow A")],
        data_template=[EntityLink(id="DAT1", name="Data Template A")],
        combinationsMode="child_workflows",
    )
    task = PropertyTask(id="TAS1", name="Task", blocks=[block])

    metadata = build_task_metadata(task=task, block_id="BLK1", filename="results.csv")

    assert (metadata.schema_version, metadata.blockdata) == (2, None)


def test_build_task_metadata_v1_populates_intervals_and_workflow_json_with_session():
    """Test that build_task_metadata queries workflow endpoints for v1."""
    block = Block(
        id="BLK1",
        workflow=[EntityLink(id="WFL100", name="Workflow 100")],
        data_template=[EntityLink(id="DAT100", name="Data Template 100")],
    )
    task = PropertyTask(
        id="TAS100",
        name="Task 100",
        blocks=[block],
        inventory_information=[TaskInventoryInformation(inventory_id="INV100", lot_id="LOT100")],
    )

    class FakeResponse:
        def __init__(self, data, status_code=200):
            self._data = data
            self.status_code = status_code

        def json(self):
            return self._data

    class FakeSession:
        def get(self, path, params=None):
            if path == "/api/v3/workflows/intervals" and params == {"id": "WFL100"}:
                return FakeResponse(
                    [
                        {
                            "albertId": "WFL100",
                            "Intervals": [
                                {
                                    "interval": "ROW1XROW2",
                                    "intervalParams": "INT1XINT1",
                                    "intervalString": "Temp: 25",
                                    "sequence": 1,
                                    "intervalDetails": [
                                        {"name": "Temp", "value": "25", "unitName": "C"}
                                    ],
                                }
                            ],
                        }
                    ]
                )
            if path == "/api/v3/workflows/WFL100":
                return FakeResponse(
                    {
                        "albertId": "WFL100",
                        "name": "Workflow 100",
                        "ParameterGroups": [
                            {
                                "id": "PRG1",
                                "name": "Group 1",
                                "prgSequence": 1,
                                "rowId": "ROW1",
                                "Parameters": [
                                    {
                                        "id": "PRM1",
                                        "name": "Temp",
                                        "rowId": "ROW2",
                                    }
                                ],
                            }
                        ],
                    }
                )
            return FakeResponse({}, 404)

    metadata = build_task_metadata(
        task=task, block_id="BLK1", filename="results.csv", session=FakeSession()
    )

    assert metadata.schema_version == 1
    assert metadata.blockdata is not None
    assert metadata.blockdata.id == "BLK1"
    assert len(metadata.blockdata.workflow) == 1
    wf = metadata.blockdata.workflow[0]
    assert wf.albert_id == "WFL100"
    assert len(wf.intervals) == 1
    assert wf.intervals[0].interval == "ROW1XROW2"
    assert wf.intervals[0].interval_details[0].name == "Temp"
    assert wf.intervals[0].interval_details[0].value == "25"
    assert metadata.blockdata.workflow_json.albert_id == "WFL100"

    payload = metadata.to_payload_dict()
    assert "schemaVersion" not in payload
    assert "dataTemplateId" not in payload
    assert "Blockdata" in payload
    assert "Inventories" in payload


def test_build_task_metadata_v2_populates_columns_and_combos_with_session():
    """Test that build_task_metadata queries combinations for v2."""
    block = Block(
        id="BLK2",
        workflow=[EntityLink(id="WFL200", name="Workflow 200")],
        data_template=[EntityLink(id="DAT200", name="Data Template 200")],
        intervals_start_from="all",
    )
    task = PropertyTask(
        id="TAS200",
        name="Task 200",
        blocks=[block],
        inventory_information=[TaskInventoryInformation(inventory_id="INV200", lot_id="LOT200")],
    )

    class FakeResponse:
        def __init__(self, data, status_code=200):
            self._data = data
            self.status_code = status_code

        def json(self):
            return self._data

    class FakeSession:
        def get(self, path, params=None):
            if path == "/api/v3/workflows/intervals":
                return FakeResponse(
                    [
                        {
                            "albertId": "WFL200",
                            "Intervals": [
                                {
                                    "interval": "ROW5XROW9",
                                    "intervalDetails": [
                                        {"name": "Cure Box", "value": "C13582"},
                                        {"name": "Strain", "value": "45"},
                                    ],
                                }
                            ],
                        }
                    ]
                )
            if path == "/api/v3/tasks/TAS200/blocks/BLK2/combinations":
                return FakeResponse(
                    {
                        "combinations": [
                            {
                                "id": "WFL900001",
                                "intervalRowKey": "ROW5XROW9",
                            }
                        ]
                    }
                )
            return FakeResponse({}, 404)

    metadata = build_task_metadata(
        task=task, block_id="BLK2", filename="test.csv", session=FakeSession()
    )

    assert metadata.schema_version == 2
    assert metadata.data_template_id == "DAT200"
    assert metadata.intervals is not None
    assert metadata.intervals.columns == ["Cure Box", "Strain"]
    assert len(metadata.intervals.combos) == 1
    assert metadata.intervals.combos[0].id == "WFL900001"
    assert metadata.intervals.combos[0].values == ["C13582", "45"]


# ---------------------------------------------------------------------------
# resolve_attachment
# ---------------------------------------------------------------------------


class _FakeAttachmentCollection:
    """Narrow stand-in exposing only the one method resolve_attachment calls."""

    def __init__(self, note: Note | None):
        self._note = note
        self.calls: list[dict] = []

    def upload_and_attach_file_as_note(
        self,
        parent_id,
        file_data,
        note_text="",
        file_name="",
        upload_key=None,
        content_type=None,
    ):
        self.calls.append(
            {
                "parent_id": parent_id,
                "note_text": note_text,
                "file_name": file_name,
                "upload_key": upload_key,
                "content_type": content_type,
            }
        )
        return self._note


def test_resolve_attachment_uploads_file_and_returns_new_attachment_id(tmp_path):
    """Test that a valid file path is uploaded and its first attachment id is returned."""
    file_path = tmp_path / "results.csv"
    file_path.write_text("a,b\n1,2\n")
    note = Note(
        parent_id="TAS1",
        note="uploaded",
        attachments=[NoteAttachmentEntityLink(id="ATT1", name="results.csv")],
    )
    fake_collection = _FakeAttachmentCollection(note)

    attachment_id = resolve_attachment(
        attachment_collection=fake_collection,
        task_id="TAS1",
        file_path=file_path,
        attachment_id=None,
        allowed_extensions={"csv"},
        note_text="Attaching results",
    )

    assert attachment_id == "ATT1"
    assert fake_collection.calls == [
        {
            "parent_id": "TAS1",
            "note_text": "Attaching results",
            "file_name": "results.csv",
            "upload_key": None,
            "content_type": None,
        }
    ]


def test_resolve_attachment_missing_file_raises_file_not_found_error(tmp_path):
    """Test that a nonexistent file path raises FileNotFoundError."""
    missing_path = tmp_path / "missing.csv"

    with pytest.raises(FileNotFoundError):
        resolve_attachment(
            attachment_collection=_FakeAttachmentCollection(None),
            task_id="TAS1",
            file_path=missing_path,
            attachment_id=None,
            allowed_extensions={"csv"},
            note_text=None,
        )


def test_resolve_attachment_disallowed_extension_raises_value_error(tmp_path):
    """Test that a file with a disallowed extension raises ValueError."""
    file_path = tmp_path / "results.txt"
    file_path.write_text("data")

    with pytest.raises(ValueError, match="not permitted"):
        resolve_attachment(
            attachment_collection=_FakeAttachmentCollection(None),
            task_id="TAS1",
            file_path=file_path,
            attachment_id=None,
            allowed_extensions={"csv"},
            note_text=None,
        )


def test_resolve_attachment_empty_allowed_extensions_skips_check(tmp_path):
    """Test that an empty allowed_extensions set skips the extension check entirely."""
    file_path = tmp_path / "results.txt"
    file_path.write_text("data")
    note = Note(
        parent_id="TAS1",
        note="uploaded",
        attachments=[NoteAttachmentEntityLink(id="ATT1", name="results.txt")],
    )

    attachment_id = resolve_attachment(
        attachment_collection=_FakeAttachmentCollection(note),
        task_id="TAS1",
        file_path=file_path,
        attachment_id=None,
        allowed_extensions=set(),
        note_text=None,
    )

    assert attachment_id == "ATT1"


def test_resolve_attachment_no_file_path_returns_given_attachment_id():
    """Test that omitting file_path returns the caller-supplied attachment_id as-is."""
    attachment_id = resolve_attachment(
        attachment_collection=_FakeAttachmentCollection(None),
        task_id="TAS1",
        file_path=None,
        attachment_id="ATT9",
        allowed_extensions={"csv"},
        note_text=None,
    )

    assert attachment_id == "ATT9"


def test_resolve_attachment_neither_file_path_nor_attachment_id_raises():
    """Test that omitting both file_path and attachment_id raises ValueError."""
    with pytest.raises(ValueError, match="attachment_id must be provided"):
        resolve_attachment(
            attachment_collection=_FakeAttachmentCollection(None),
            task_id="TAS1",
            file_path=None,
            attachment_id=None,
            allowed_extensions={"csv"},
            note_text=None,
        )


def test_resolve_attachment_upload_without_attachments_raises_value_error(tmp_path):
    """Test that an upload response with no attachments raises ValueError."""
    file_path = tmp_path / "results.csv"
    file_path.write_text("a,b\n1,2\n")
    note = Note(parent_id="TAS1", note="uploaded", attachments=[])

    with pytest.raises(ValueError, match="Failed to upload attachment"):
        resolve_attachment(
            attachment_collection=_FakeAttachmentCollection(note),
            task_id="TAS1",
            file_path=file_path,
            attachment_id=None,
            allowed_extensions={"csv"},
            note_text=None,
        )


# ---------------------------------------------------------------------------
# fetch_csv_table_rows
# ---------------------------------------------------------------------------


@responses.activate
def test_fetch_csv_table_rows_returns_rows_under_first_key(offline_session):
    """Test that the rows under the response's first key are returned."""
    responses.get(
        f"{UNIT_BASE_URL}/api/v3/csvtables/ATT1",
        json={"rows": [{"col0": "a"}, {"col0": "b"}]},
    )

    rows = fetch_csv_table_rows(session=offline_session, attachment_id="ATT1")

    assert rows == [{"col0": "a"}, {"col0": "b"}]


@responses.activate
def test_fetch_csv_table_rows_headers_only_hits_headers_endpoint(offline_session):
    """Test that headers_only=True queries the dedicated headers endpoint."""
    responses.get(
        f"{UNIT_BASE_URL}/api/v3/csvtables/ATT1/headers",
        json={"rows": [{"col0": "Header A"}]},
    )

    rows = fetch_csv_table_rows(session=offline_session, attachment_id="ATT1", headers_only=True)

    assert rows == [{"col0": "Header A"}]


@responses.activate
def test_fetch_csv_table_rows_empty_response_raises_value_error(offline_session):
    """Test that an empty CSV preview response raises ValueError."""
    responses.get(f"{UNIT_BASE_URL}/api/v3/csvtables/ATT1", json={})

    with pytest.raises(ValueError, match="empty"):
        fetch_csv_table_rows(session=offline_session, attachment_id="ATT1")


@responses.activate
def test_fetch_csv_table_rows_non_list_rows_raises_value_error(offline_session):
    """Test that a non-list value under the first key raises ValueError."""
    responses.get(f"{UNIT_BASE_URL}/api/v3/csvtables/ATT1", json={"rows": "not-a-list"})

    with pytest.raises(ValueError, match="header row"):
        fetch_csv_table_rows(session=offline_session, attachment_id="ATT1")


# ---------------------------------------------------------------------------
# map_csv_headers_to_columns
# ---------------------------------------------------------------------------


def _col(data_column_id: str, name: str | None, *, hidden: bool = False) -> DataColumnValue:
    return DataColumnValue(data_column_id=data_column_id, name=name, hidden=hidden)


def test_auto_matches_case_insensitive_header_to_column_name():
    """Test that a CSV header is matched to a column name case-insensitively."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "viscosity")],
        data_columns=[_col("DAC1", "Viscosity")],
    )

    assert mapping == {"DAC1": "col0"}


def test_hidden_columns_are_excluded_from_matching():
    """Test that a hidden column is never auto-matched to a CSV header."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "Viscosity")],
        data_columns=[_col("DAC1", "Viscosity", hidden=True)],
    )

    assert mapping == {}


def test_duplicate_column_names_only_first_is_mapped(caplog):
    """Test that only the first of two same-named columns is eligible for matching."""
    with caplog.at_level("WARNING"):
        mapping = map_csv_headers_to_columns(
            header_sequence=[("col0", "Viscosity")],
            data_columns=[_col("DAC1", "Viscosity"), _col("DAC2", "Viscosity")],
        )

    assert mapping == {"DAC1": "col0"}
    assert any("Viscosity" in record.message for record in caplog.records)


def test_columns_without_name_or_id_are_ignored():
    """Test that columns missing a name or an id never participate in matching."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "Foo")],
        data_columns=[
            DataColumnValue(data_column_id="DAC1", name=None),
            DataColumnValue.model_construct(data_column_id=None, name="Foo"),
        ],
    )

    assert mapping == {}


def test_field_mapping_overrides_auto_detection():
    """Test that explicit field_mapping entries (csv_to_column) drive the result."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "Visc (cP)"), ("col1", "Dens (g/mL)")],
        data_columns=[_col("DAC1", "Viscosity"), _col("DAC2", "Density")],
        field_mapping={"Visc (cP)": "Viscosity", "Dens (g/mL)": "Density"},
    )

    assert mapping == {"DAC1": "col0", "DAC2": "col1"}


def test_field_mapping_column_to_csv_direction_is_inverted():
    """Test that mapping_direction='column_to_csv' interprets field_mapping in reverse."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "Visc (cP)")],
        data_columns=[_col("DAC1", "Viscosity")],
        field_mapping={"Viscosity": "Visc (cP)"},
        mapping_direction="column_to_csv",
    )

    assert mapping == {"DAC1": "col0"}


def test_field_mapping_non_string_entries_raise_value_error():
    """Test that a non-string field_mapping key or value raises ValueError."""
    with pytest.raises(ValueError, match="strings"):
        map_csv_headers_to_columns(
            header_sequence=[("col0", "Viscosity")],
            data_columns=[_col("DAC1", "Viscosity")],
            field_mapping={"Viscosity": 123},
        )


def test_field_mapping_unmatched_header_falls_back_to_auto_match():
    """Test that a field_mapping entry for a missing CSV header is skipped, not fatal."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "Viscosity")],
        data_columns=[_col("DAC1", "Viscosity")],
        field_mapping={"Missing Header": "Viscosity"},
    )

    assert mapping == {"DAC1": "col0"}


def test_field_mapping_unmatched_column_falls_back_to_auto_match():
    """Test that a field_mapping entry for a missing column is skipped, not fatal."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "Viscosity")],
        data_columns=[_col("DAC1", "Viscosity")],
        field_mapping={"Viscosity": "Missing Column"},
    )

    assert mapping == {"DAC1": "col0"}


def test_field_mapping_second_entry_for_already_mapped_column_is_skipped():
    """Test that once a column is mapped, a later field_mapping entry cannot remap it."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "H1"), ("col1", "H2")],
        data_columns=[_col("DAC1", "Viscosity")],
        field_mapping={"H1": "Viscosity", "H2": "Viscosity"},
    )

    assert mapping == {"DAC1": "col0"}


def test_auto_match_skips_header_already_consumed_by_field_mapping():
    """Test that a header already mapped explicitly is not reconsidered in auto-match."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "Viscosity")],
        data_columns=[_col("DAC1", "Viscosity")],
        field_mapping={"Viscosity": "Viscosity"},
    )

    assert mapping == {"DAC1": "col0"}


def test_auto_match_no_matching_column_is_skipped():
    """Test that a CSV header with no matching column name is simply skipped."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "Unrelated Header")],
        data_columns=[_col("DAC1", "Viscosity")],
    )

    assert mapping == {}


def test_auto_match_skips_when_column_already_used():
    """Test that a second header matching an already-mapped column name is skipped."""
    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "Viscosity"), ("col1", "viscosity")],
        data_columns=[_col("DAC1", "Viscosity")],
    )

    assert mapping == {"DAC1": "col0"}


def test_curve_mode_maps_by_curve_entry_name():
    """Test that use_curve_data_ids maps against curve_data entries, not the column name."""
    column = DataColumnValue(
        data_column_id="DAC1",
        name="Curve Col",
        curve_data=[
            CurveDataEntityLink(id="DAC2", name="X Values"),
            CurveDataEntityLink(id="DAC3", name="Y Values"),
        ],
    )

    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "x values"), ("col1", "y values")],
        data_columns=[column],
        use_curve_data_ids=True,
    )

    assert mapping == {"DAC2": "col0", "DAC3": "col1"}


def test_curve_mode_duplicate_curve_names_only_first_mapped():
    """Test that two curve entries sharing a name only map the first one seen."""
    column_a = DataColumnValue(
        data_column_id="DAC1", curve_data=[CurveDataEntityLink(id="DAC2", name="X")]
    )
    column_b = DataColumnValue(
        data_column_id="DAC4", curve_data=[CurveDataEntityLink(id="DAC5", name="X")]
    )

    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "X")],
        data_columns=[column_a, column_b],
        use_curve_data_ids=True,
    )

    assert mapping == {"DAC2": "col0"}


def test_curve_mode_entries_missing_name_or_id_are_skipped():
    """Test that a curve_data entry missing an id or name is ignored, not matched."""
    column = DataColumnValue(
        data_column_id="DAC1",
        curve_data=[
            CurveDataEntityLink.model_construct(id=None, name="X"),
            CurveDataEntityLink(id="DAC2", name="Y"),
        ],
    )

    mapping = map_csv_headers_to_columns(
        header_sequence=[("col0", "X"), ("col1", "Y")],
        data_columns=[column],
        use_curve_data_ids=True,
    )

    assert mapping == {"DAC2": "col1"}


# ---------------------------------------------------------------------------
# resolve_task_block
# ---------------------------------------------------------------------------


def test_resolve_task_block_returns_matching_block():
    """Test that the block with the requested ID is returned."""
    block = Block(
        id="BLK1",
        workflow=[EntityLink(id="WFL1")],
        data_template=[EntityLink(id="DAT1")],
    )
    task = PropertyTask(id="TAS1", name="Task", blocks=[block])

    assert resolve_task_block(task=task, block_id="BLK1") is block


def test_resolve_task_block_raises_when_block_missing():
    """Test that an unknown block ID raises a descriptive error."""
    task = PropertyTask(id="TAS1", name="Task", blocks=[])

    with pytest.raises(AlbertException, match="Block 'BLK9' not found on task 'TAS1'"):
        resolve_task_block(task=task, block_id="BLK9")


def test_resolve_task_block_raises_when_task_has_no_blocks():
    """Test that a task without any blocks raises instead of returning None."""
    task = GeneralTask(id="TAS2", name="General")

    with pytest.raises(AlbertException, match="Block 'BLK1' not found on task 'TAS2'"):
        resolve_task_block(task=task, block_id="BLK1")


# ---------------------------------------------------------------------------
# get_current_workflow_id
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("workflows", [None, []])
def test_get_current_workflow_id_returns_none_without_workflows(workflows):
    """Test that an empty or missing workflow list yields no current workflow."""
    assert get_current_workflow_id(workflows=workflows) is None


@pytest.mark.parametrize(
    "categories",
    [["FINAL", "INITIAL"], ["INITIAL", "FINAL"]],
)
def test_get_current_workflow_id_prefers_final_over_initial(categories):
    """Test that the final workflow wins over the initial one in any order."""
    workflows = [
        Workflow(id=f"WFL{i + 1}", category=category) for i, category in enumerate(categories)
    ]

    result = get_current_workflow_id(workflows=workflows)

    assert result == next(w.id for w in workflows if w.category == "FINAL")


def test_get_current_workflow_id_prefers_final_placeholder_over_real_initial():
    """Test that a final placeholder still wins when the initial workflow is real."""
    workflows = [
        Workflow(id="WFL1", name="No Parameter Group", category="FINAL"),
        Workflow(id="WFL7108", category="INITIAL"),
    ]

    assert get_current_workflow_id(workflows=workflows) == "WFL1"


def test_get_current_workflow_id_skips_uncategorized_placeholder():
    """Test that the placeholder is skipped for a real workflow when no categories exist."""
    workflows = [
        Workflow(id="WFL1", name="No Parameter Group"),
        Workflow(id="WFL2"),
    ]

    assert get_current_workflow_id(workflows=workflows) == "WFL2"


def test_get_current_workflow_id_keeps_placeholder_when_it_is_the_only_workflow():
    """Test that a lone placeholder is returned rather than skipped."""
    workflows = [Workflow(id="WFL1", name="No Parameter Group")]

    assert get_current_workflow_id(workflows=workflows) == "WFL1"


def test_get_current_workflow_id_falls_back_to_initial():
    """Test that an initial-only list resolves to the initial workflow."""
    workflows = [Workflow(id="WFL7108", category="INITIAL")]

    assert get_current_workflow_id(workflows=workflows) == "WFL7108"


def test_get_current_workflow_id_returns_first_when_nothing_is_categorized():
    """Test that the first workflow wins when no categories or placeholder apply."""
    workflows = [Workflow(id="WFL2"), Workflow(id="WFL3")]

    assert get_current_workflow_id(workflows=workflows) == "WFL2"


def test_get_current_workflow_id_reads_entity_links():
    """Test that plain entity-link entries resolve by their category marker."""
    workflows = [
        EntityLink(id="WFL9591", category="INITIAL"),
        EntityLink(id="WFL11206", category="FINAL"),
    ]

    assert get_current_workflow_id(workflows=workflows) == "WFL11206"


# ---------------------------------------------------------------------------
# resolve_parameter_row_id
# ---------------------------------------------------------------------------


def _allocation_workflow() -> Workflow:
    """Workflow with one intervalized and one fixed special parameter."""
    return Workflow.model_validate(
        {
            "albertId": "WFL416155",
            "ParameterGroups": [
                {
                    "id": "PRG3549",
                    "name": "UV Bonding",
                    "prgSequence": 1,
                    "rowId": "ROW28",
                    "Parameters": [
                        {
                            "id": "PRM432",
                            "name": "Equipment",
                            "rowId": "ROW34",
                            "shortName": "Light Source",
                            "category": "Special",
                            "Intervals": [
                                {"id": "INT1", "rowId": "ROW35"},
                                {
                                    "id": "INT2",
                                    "value": "INVC237902",
                                    "name": "Lamp",
                                    "rowId": "ROW36",
                                },
                            ],
                        },
                        {
                            "id": "PRM432",
                            "name": "Equipment",
                            "rowId": "ROW37",
                            "shortName": "Radiometer",
                            "category": "Special",
                            "value": None,
                        },
                        {
                            "id": "PRM1368",
                            "name": "Height",
                            "rowId": "ROW39",
                            "category": "Normal",
                            "value": "6.35",
                        },
                    ],
                },
                {
                    "id": "PRG3579",
                    "name": "Block Shear",
                    "prgSequence": 2,
                    "rowId": "ROW109",
                    "Parameters": [
                        {
                            "id": "PRM432",
                            "name": "Equipment",
                            "rowId": "ROW110",
                            "shortName": "Equipment",
                            "category": "Special",
                            "value": {"id": "INVC239794", "name": "Instron"},
                        }
                    ],
                },
            ],
        }
    )


def _ambiguous_workflow() -> Workflow:
    """Workflow selecting the same item on two different special parameters."""
    return Workflow.model_validate(
        {
            "albertId": "WFL9",
            "ParameterGroups": [
                {
                    "id": "PRG3547",
                    "name": "Substrate Preparation",
                    "prgSequence": 1,
                    "rowId": "ROW8",
                    "Parameters": [
                        {
                            "id": "PRM431",
                            "name": "Consumables",
                            "rowId": "ROW9",
                            "shortName": "Substrate 1",
                            "category": "Special",
                            "Intervals": [{"id": "INT1", "value": "INVB258689", "rowId": "ROW10"}],
                        },
                        {
                            "id": "PRM431",
                            "name": "Consumables",
                            "rowId": "ROW15",
                            "shortName": "Substrate 2",
                            "category": "Special",
                            "Intervals": [{"id": "INT1", "value": "INVB258689", "rowId": "ROW16"}],
                        },
                    ],
                }
            ],
        }
    )


def test_resolve_parameter_row_id_intervalized_parameter_uses_interval_row():
    """Test that an intervalized special parameter resolves to the matching interval row."""
    row_id = resolve_parameter_row_id(workflow=_allocation_workflow(), inventory_id="INVC237902")

    assert row_id == "ROW36"


def test_resolve_parameter_row_id_fixed_parameter_uses_parameter_row():
    """Test that a fixed special parameter resolves to its own row ID."""
    row_id = resolve_parameter_row_id(workflow=_allocation_workflow(), inventory_id="INVC239794")

    assert row_id == "ROW110"


def test_resolve_parameter_row_id_entity_link_value_matches():
    """Test that an EntityLink value on a fixed special parameter is matched by ID."""
    workflow = Workflow(
        id="WFL3",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(
                id="PRG1",
                parameter_setpoints=[
                    ParameterSetpoint(
                        parameter_id="PRM2",
                        category=ParameterCategory.SPECIAL,
                        value=EntityLink(id="INVC1"),
                        row_id="ROW7",
                    )
                ],
            )
        ],
    )

    assert resolve_parameter_row_id(workflow=workflow, inventory_id="INVC1") == "ROW7"


def test_resolve_parameter_row_id_parameter_selector_disambiguates():
    """Test that the parameter selector picks one row when an item sits on several."""
    row_id = resolve_parameter_row_id(
        workflow=_ambiguous_workflow(), inventory_id="INVB258689", parameter="Substrate 2"
    )

    assert row_id == "ROW16"


def test_resolve_parameter_row_id_raises_when_not_selected():
    """Test that an item absent from all special parameters raises."""
    with pytest.raises(AlbertException, match="not selected on any special parameter"):
        resolve_parameter_row_id(workflow=_allocation_workflow(), inventory_id="INV9")


def test_resolve_parameter_row_id_raise_mentions_parameter_selector():
    """Test that the no-match error names the parameter selector that filtered everything out."""
    with pytest.raises(AlbertException, match="matching 'Nope'"):
        resolve_parameter_row_id(
            workflow=_allocation_workflow(), inventory_id="INVC237902", parameter="Nope"
        )


def test_resolve_parameter_row_id_raises_when_ambiguous():
    """Test that an item on several rows raises and lists the candidate rows."""
    with pytest.raises(AlbertException, match="multiple parameter rows.*ROW10.*ROW16"):
        resolve_parameter_row_id(workflow=_ambiguous_workflow(), inventory_id="INVB258689")


# ---------------------------------------------------------------------------
# resolve_task_lot_target
# ---------------------------------------------------------------------------


def _task_with_lots(*infos: TaskInventoryInformation) -> PropertyTask:
    return PropertyTask(id="TAS679481", name="Task", inventory_information=list(infos))


def test_resolve_task_lot_target_returns_tuple_and_current_quantity():
    """Test that a matching inventory row resolves its tuple ID and quantity used."""
    task = _task_with_lots(
        TaskInventoryInformation(
            inventory_id="INVB258493",
            lot_id="LOT218913",
            inv_lot_unique_id="INVB258493#LOT218913#1",
            quantity_used=1.5,
        )
    )

    assert resolve_task_lot_target(task=task, inventory_id="INVB258493", lot_id="LOT218913") == (
        "INVB258493#LOT218913#1",
        1.5,
    )


def test_resolve_task_lot_target_missing_quantity_reads_as_zero():
    """Test that a row without a recorded quantity resolves to a current quantity of 0."""
    task = _task_with_lots(
        TaskInventoryInformation(
            inventory_id="INVB258493",
            lot_id="LOT218913",
            inv_lot_unique_id="INVB258493#LOT218913#1",
        )
    )

    assert resolve_task_lot_target(task=task, inventory_id="INVB258493", lot_id="LOT218913") == (
        "INVB258493#LOT218913#1",
        0,
    )


def test_resolve_task_lot_target_raises_when_not_on_task():
    """Test that an inventory + lot pair absent from the task raises."""
    task = _task_with_lots(TaskInventoryInformation(inventory_id="INV1", lot_id="LOT1"))

    with pytest.raises(AlbertException, match="is not on task 'TAS679481'"):
        resolve_task_lot_target(task=task, inventory_id="INV2", lot_id="LOT1")


def test_resolve_task_lot_target_raises_on_duplicate_rows_without_occurrence():
    """Test that duplicated inventory + lot rows raise without an occurrence."""
    task = _task_with_lots(
        TaskInventoryInformation(
            inventory_id="INV1", lot_id="LOT1", inv_lot_unique_id="INV1#LOT1#1"
        ),
        TaskInventoryInformation(
            inventory_id="INV1", lot_id="LOT1", inv_lot_unique_id="INV1#LOT1#2"
        ),
    )

    with pytest.raises(AlbertException, match="appears 2 times"):
        resolve_task_lot_target(task=task, inventory_id="INV1", lot_id="LOT1")


def test_resolve_task_lot_target_occurrence_disambiguates():
    """Test that the occurrence selects among duplicated inventory + lot rows."""
    task = _task_with_lots(
        TaskInventoryInformation(
            inventory_id="INV1", lot_id="LOT1", inv_lot_unique_id="INV1#LOT1#1"
        ),
        TaskInventoryInformation(
            inventory_id="INV1",
            lot_id="LOT1",
            inv_lot_unique_id="INV1#LOT1#2",
            quantity_used=3.0,
        ),
    )

    assert resolve_task_lot_target(
        task=task, inventory_id="INV1", lot_id="LOT1", occurrence=2
    ) == ("INV1#LOT1#2", 3.0)


def test_resolve_task_lot_target_raises_without_tuple_identifier():
    """Test that a matching row with no tuple identifier raises."""
    task = _task_with_lots(TaskInventoryInformation(inventory_id="INV1", lot_id="LOT1"))

    with pytest.raises(AlbertException, match="no tuple identifier"):
        resolve_task_lot_target(task=task, inventory_id="INV1", lot_id="LOT1")


# ---------------------------------------------------------------------------
# build_quantity_used_data
# ---------------------------------------------------------------------------


def _dump_data(data) -> list[dict]:
    return [datum.model_dump(exclude_none=True, by_alias=True, mode="json") for datum in data]


def test_build_quantity_used_data_task_level_allocation_updates_tuple():
    """Test that a task-level allocation becomes an update datum on the inventory tuple."""
    task = _task_with_lots(
        TaskInventoryInformation(
            inventory_id="INVB258493",
            lot_id="LOT218913",
            inv_lot_unique_id="INVB258493#LOT218913#1",
        )
    )

    data = build_quantity_used_data(
        task=task,
        allocations=[
            TaskLotAllocation(inventory_id="INVB258493", lot_id="LOT218913", quantity=0.5)
        ],
        block_id=None,
        workflow=None,
        workflow_id=None,
    )

    assert _dump_data(data) == [
        {
            "operation": "update",
            "attribute": "quantityUsed",
            "newValue": 0.5,
            "oldValue": 0,
            "invLotUniqueId": "INVB258493#LOT218913#1",
        }
    ]


def test_build_quantity_used_data_groups_parameter_allocations_into_one_add():
    """Test that special-parameter allocations combine into one add datum of row entries."""
    data = build_quantity_used_data(
        task=PropertyTask(id="TAS1", name="Task"),
        allocations=[
            TaskParameterAllocation(
                inventory_id="INVC237902",
                lots=[AllocatedLot(lot_id="LOT150566", quantity=1.5)],
            ),
            TaskParameterAllocation(
                inventory_id="INVC239794",
                lots=[AllocatedLot(lot_id="LOT7", quantity=0)],
            ),
        ],
        block_id="BLK2",
        workflow=_allocation_workflow(),
        workflow_id="WFL416155",
    )

    assert _dump_data(data) == [
        {
            "operation": "add",
            "attribute": "quantityUsed",
            "newValue": [
                {
                    "rowId": "ROW36",
                    "workflowId": "WFL416155",
                    "invId": "INVC237902",
                    "blockId": "BLK2",
                    "lot": [{"id": "LOT150566", "quantity": 1.5}],
                },
                {
                    "rowId": "ROW110",
                    "workflowId": "WFL416155",
                    "invId": "INVC239794",
                    "blockId": "BLK2",
                    "lot": [{"id": "LOT7", "quantity": 0}],
                },
            ],
        }
    ]


def test_build_quantity_used_data_mixed_allocations_produce_both_shapes():
    """Test that task-level and special-parameter allocations produce their own datums."""
    task = _task_with_lots(
        TaskInventoryInformation(
            inventory_id="INVB258493",
            lot_id="LOT218913",
            inv_lot_unique_id="INVB258493#LOT218913#1",
        )
    )

    data = build_quantity_used_data(
        task=task,
        allocations=[
            TaskLotAllocation(inventory_id="INVB258493", lot_id="LOT218913", quantity=0.5),
            TaskParameterAllocation(
                inventory_id="INVC237902",
                lots=[AllocatedLot(lot_id="LOT150566", quantity=1.5)],
            ),
        ],
        block_id="BLK2",
        workflow=_allocation_workflow(),
        workflow_id="WFL416155",
    )

    dumped = _dump_data(data)
    assert [datum["operation"] for datum in dumped] == ["update", "add"]
    assert dumped[0]["invLotUniqueId"] == "INVB258493#LOT218913#1"
    assert dumped[1]["newValue"][0]["rowId"] == "ROW36"


def test_build_quantity_used_data_row_id_override_skips_resolution():
    """Test that an explicit row_id is used directly, without consulting the workflow."""
    data = build_quantity_used_data(
        task=PropertyTask(id="TAS1", name="Task"),
        allocations=[
            TaskParameterAllocation(
                inventory_id="INVC237902",
                lots=[AllocatedLot(lot_id="LOT150566", quantity=1.5)],
                row_id="ROW99",
            )
        ],
        block_id="BLK2",
        workflow=None,
        workflow_id="WFL416155",
    )

    assert _dump_data(data)[0]["newValue"][0]["rowId"] == "ROW99"


def test_build_quantity_used_data_raises_without_block_id_for_parameter_row():
    """Test that a special-parameter allocation without a block ID raises."""
    with pytest.raises(AlbertException, match="block_id is required"):
        build_quantity_used_data(
            task=PropertyTask(id="TAS1", name="Task"),
            allocations=[
                TaskParameterAllocation(
                    inventory_id="INVC237902",
                    lots=[AllocatedLot(lot_id="LOT150566", quantity=1.5)],
                )
            ],
            block_id=None,
            workflow=_allocation_workflow(),
            workflow_id="WFL416155",
        )


def test_build_quantity_used_data_raises_without_workflow_for_unresolved_row():
    """Test that a special-parameter allocation without row_id or workflow raises."""
    with pytest.raises(AlbertException, match="A workflow is required"):
        build_quantity_used_data(
            task=PropertyTask(id="TAS1", name="Task"),
            allocations=[
                TaskParameterAllocation(
                    inventory_id="INVC237902",
                    lots=[AllocatedLot(lot_id="LOT150566", quantity=1.5)],
                )
            ],
            block_id="BLK2",
            workflow=None,
            workflow_id="WFL416155",
        )
