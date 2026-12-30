"""Offline tests for task resource wire shapes."""

import pytest
from pydantic import ValidationError
from pydantic_core import PydanticSerializationError

from albert.core.shared.models.base import EntityLink
from albert.resources.tasks import (
    BatchTask,
    GeneralTask,
    PropertyTask,
    ReactionBatchTask,
    ReactionUnitOverride,
    TaskAdapter,
    TaskCategory,
)
from albert.resources.workflows import Workflow
from albert.utils.tasks import build_task_create_payload

# Mirrors GET /api/v3/tasks/multi/{id} for a reaction batch task (api-task
# getMultiTaskById.js: reaction fields, hydrated output-lot inventory rows).
REACTION_BATCH_TASK_PAYLOAD = {
    "albertId": "TASREA123",
    "name": "Reaction batch task",
    "category": "ReactionBatch",
    "parentId": "PROMO136511",
    "Metadata": {},
    "state": "Unclaimed",
    "class": "private",
    "priority": "Low",
    "reactionId": "RXN1826",
    "reactionName": "Suzuki coupling",
    "worksheetId": "WKS123456",
    "reagentsDesignId": "DES44101",
    "productsDesignId": "DES44102",
    "inventoryId": "INVMO137265-003",
    "defaultUnit": "kg",
    "Units": [{"sttId": "STT1f13", "unit": "g"}],
    "Inventories": [
        {
            "id": "INVMO137265-003",
            "lotId": "LOT116285",
            "lotNumber": "12323-23232",
            "batchSize": 0.5,
            "inventoryOnHand": 1.5,
            "parentUnit": "mass",
            "Location": {"id": "LOC1", "name": "Warehouse"},
        }
    ],
    "Project": {"id": "PROMO136511"},
    "Location": {"id": "LOC1"},
    "Tags": [],
}


def test_task_adapter_parses_reaction_batch_task():
    """Test a ReactionBatch task payload parses into ReactionBatchTask with reaction fields."""
    task = TaskAdapter.validate_python(REACTION_BATCH_TASK_PAYLOAD)

    assert isinstance(task, ReactionBatchTask)
    assert task.category == TaskCategory.REACTION_BATCH
    assert task.reaction_id == "RXN1826"
    assert task.reaction_name == "Suzuki coupling"
    assert task.worksheet_id == "WKS123456"
    assert task.reagents_design_id == "DES44101"
    assert task.products_design_id == "DES44102"
    assert task.inventory_id == "INVMO137265-003"
    assert task.default_unit == "kg"
    assert task.units == [ReactionUnitOverride(stt_id="STT1f13", unit="g")]


def test_reaction_batch_task_output_lot_fields_parse():
    """Test hydrated output-lot fields on the inventory rows are kept."""
    task = TaskAdapter.validate_python(REACTION_BATCH_TASK_PAYLOAD)

    row = task.inventory_information[0]
    assert row.inventory_on_hand == 1.5
    assert row.parent_unit == "mass"
    assert row.location.id == "LOC1"
    assert row.location.name == "Warehouse"


def test_reaction_batch_task_sparse_payload_parses():
    """Test a reaction batch task with only required fields parses."""
    task = TaskAdapter.validate_python(
        {"albertId": "TASREA124", "name": "Minimal", "category": "ReactionBatch"}
    )

    assert isinstance(task, ReactionBatchTask)
    assert task.reaction_id is None
    assert task.units is None
    assert task.inventory_information is None


def test_reaction_batch_task_is_a_batch_task():
    """Test ReactionBatchTask stays a BatchTask for isinstance checks by callers."""
    task = TaskAdapter.validate_python(REACTION_BATCH_TASK_PAYLOAD)

    assert isinstance(task, BatchTask)


def test_existing_task_categories_still_parse():
    """Test the existing union members are unaffected by the new category."""
    assert isinstance(
        TaskAdapter.validate_python({"name": "p", "category": "Property"}), PropertyTask
    )
    assert isinstance(TaskAdapter.validate_python({"name": "b", "category": "Batch"}), BatchTask)
    assert not isinstance(
        TaskAdapter.validate_python({"name": "b", "category": "Batch"}), ReactionBatchTask
    )
    assert isinstance(
        TaskAdapter.validate_python({"name": "g", "category": "General"}), GeneralTask
    )


def test_unknown_task_category_still_rejected():
    """Test an unrecognized category fails validation instead of guessing a type."""
    with pytest.raises(ValidationError):
        TaskAdapter.validate_python({"name": "x", "category": "NotARealCategory"})


def test_reaction_read_only_fields_excluded_from_dump():
    """Test reaction and output-lot fields never serialize into create or patch payloads."""
    task = TaskAdapter.validate_python(REACTION_BATCH_TASK_PAYLOAD)

    dumped = task.model_dump(mode="json", by_alias=True, exclude_none=True)
    for key in (
        "reactionId",
        "reactionName",
        "worksheetId",
        "reagentsDesignId",
        "productsDesignId",
        "inventoryId",
        "defaultUnit",
        "Units",
    ):
        assert key not in dumped
    row_dump = task.inventory_information[0].model_dump(
        mode="json", by_alias=True, exclude_none=True
    )
    assert "inventoryOnHand" not in row_dump
    assert "parentUnit" not in row_dump
    assert "Location" not in row_dump


# Mirrors task-block data returned by the platform with increased intervals enabled.
CHILD_WORKFLOWS_BLOCK_PAYLOAD = {
    "id": "BLK1",
    "Datatemplate": [{"id": "DAT1", "name": "Viscosity"}],
    "Workflow": [{"id": "WFL2", "name": "Cure", "category": "FINAL"}],
    "combinationsMode": "child_workflows",
    "previousWorkflowId": "WFL1",
    "jobId": "JOB1",
    "jobState": "successful",
}


def test_block_parses_combinations_mode_and_previous_workflow():
    """Test a block read from a task carries its combinations mode and previous workflow."""
    task = PropertyTask(name="Task", blocks=[CHILD_WORKFLOWS_BLOCK_PAYLOAD])

    block = task.blocks[0]

    assert (block.combinations_mode, block.previous_workflow_id) == ("child_workflows", "WFL1")


def test_block_parses_unknown_combinations_mode():
    """Test a combinations mode the SDK does not know still parses."""
    task = PropertyTask(
        name="Task", blocks=[{**CHILD_WORKFLOWS_BLOCK_PAYLOAD, "combinationsMode": "future"}]
    )

    assert task.blocks[0].combinations_mode == "future"


def test_block_read_only_interval_fields_excluded_from_create_payload():
    """Test combinations mode and previous workflow never serialize into a create payload."""
    task = PropertyTask(name="Task", blocks=[CHILD_WORKFLOWS_BLOCK_PAYLOAD])

    dumped = build_task_create_payload(task=task)

    assert dumped["Blocks"] == [
        {
            "id": "BLK1",
            "Datatemplate": [{"id": "DAT1", "name": "Viscosity"}],
            "Workflow": [{"id": "WFL2"}],
        }
    ]


# A task read from the platform lists each workflow twice: the current one (FINAL) and
# the one the task started from (INITIAL). Both share an ID until the workflow changes.
WORKFLOW_SLOTS_BLOCK_PAYLOAD = {
    "id": "BLK1",
    "Datatemplate": [{"id": "DAT1"}],
    "Workflow": [
        {"id": "WFL2", "name": "Cure", "category": "FINAL"},
        {"id": "WFL2", "name": "Cure", "category": "INITIAL"},
    ],
}


def test_block_dump_keeps_workflow_name_and_category():
    """Test a block dump tells its FINAL and INITIAL workflow entries apart."""
    task = PropertyTask(name="Task", blocks=[WORKFLOW_SLOTS_BLOCK_PAYLOAD])

    dumped = task.model_dump(mode="json", by_alias=True, exclude_none=True)

    assert dumped["Blocks"] == [
        {
            "id": "BLK1",
            "Datatemplate": [{"id": "DAT1"}],
            "Workflow": [
                {"id": "WFL2", "name": "Cure", "category": "FINAL"},
                {"id": "WFL2", "name": "Cure", "category": "INITIAL"},
            ],
        }
    ]


def test_batch_task_dump_keeps_workflow_category():
    """Test a batch task dump tells its FINAL and INITIAL workflow entries apart."""
    task = BatchTask(
        name="Batch",
        workflows=[
            {"id": "WFL1", "name": None, "category": "FINAL"},
            {"id": "WFL1", "name": None, "category": "INITIAL"},
        ],
    )

    dumped = task.model_dump(mode="json", by_alias=True, exclude_none=True)

    assert dumped["Workflow"] == [
        {"id": "WFL1", "category": "FINAL"},
        {"id": "WFL1", "category": "INITIAL"},
    ]


@pytest.mark.parametrize(
    ("workflow", "expected"),
    [
        pytest.param(EntityLink(id="WFL1"), {"id": "WFL1"}, id="entity-link"),
        pytest.param(
            Workflow(id="WFL2", name="Cure"), {"id": "WFL2", "name": "Cure"}, id="named-workflow"
        ),
        pytest.param(
            {"id": "WFL1", "name": None, "category": "FINAL"},
            {"id": "WFL1", "category": "FINAL"},
            id="unnamed-read-entry",
        ),
    ],
)
def test_block_dump_omits_unset_workflow_name_and_category(workflow, expected):
    """Test a block workflow entry dumps only the name and category it has."""
    task = PropertyTask(
        name="Task", blocks=[{"Datatemplate": [{"id": "DAT1"}], "Workflow": [workflow]}]
    )

    dumped = task.model_dump(mode="json", by_alias=True, exclude_none=True)

    assert dumped["Blocks"][0]["Workflow"] == [expected]


def test_block_dump_raises_for_unsaved_workflow():
    """Test a block whose workflow has no ID cannot be dumped."""
    task = PropertyTask(
        name="Task",
        blocks=[{"Datatemplate": [{"id": "DAT1"}], "Workflow": [Workflow(name="New")]}],
    )

    with pytest.raises(PydanticSerializationError, match="non-null 'id' is required"):
        task.model_dump(mode="json", by_alias=True, exclude_none=True)


def test_task_dump_round_trips_workflow_categories():
    """Test a dumped task parses back with the same FINAL and INITIAL workflow entries."""
    task = TaskAdapter.validate_python(
        {
            "albertId": "TASBT1",
            "name": "Batch",
            "category": "Batch",
            "Workflow": [
                {"id": "WFL1", "category": "FINAL"},
                {"id": "WFL1", "category": "INITIAL"},
            ],
            "Blocks": [WORKFLOW_SLOTS_BLOCK_PAYLOAD],
        }
    )
    dumped = task.model_dump(mode="json", by_alias=True, exclude_none=True)

    reparsed = TaskAdapter.validate_python(dumped)

    assert (reparsed.workflows, reparsed.blocks) == (task.workflows, task.blocks)
