import pytest
from pydantic import ValidationError

from albert.core.shared.enums import Status
from albert.resources.custom_templates import (
    BatchData,
    CustomTemplate,
    DataTemplateInventory,
    GeneralData,
    JobStatus,
    NotebookData,
    PropertyData,
    QCBatchData,
    SamConfig,
    TemplateCategory,
)


def _make_sam_wire(status):
    return {"configurationName": "Mixer run", "configurationId": "CFG1", "status": status}


def test_custom_template_backfills_category_into_nested_data():
    """Test that a missing 'category' on nested Data is filled from the template's top-level category."""
    template = CustomTemplate.model_validate(
        {
            "name": "Standard Property Task",
            "category": "Property",
            "Data": {"name": "some task", "priority": "Low"},
        }
    )
    assert isinstance(template.data, PropertyData)
    assert template.data.category is TemplateCategory.PROPERTY


def test_custom_template_does_not_override_explicit_nested_category():
    """Test that an explicit category on nested Data is left untouched."""
    template = CustomTemplate.model_validate(
        {
            "name": "General template",
            "category": "Property",
            "Data": {"category": "General", "name": "some task"},
        }
    )
    assert isinstance(template.data, GeneralData)
    assert template.data.category is TemplateCategory.GENERAL


def test_custom_template_without_nested_data_is_unaffected():
    """Test that constructing without a 'Data' payload does not raise."""
    template = CustomTemplate(name="No data template", category=TemplateCategory.GENERAL)
    assert template.data is None


def test_custom_template_non_dict_data_payload_raises():
    """Test that a non-dict 'Data' value is left for normal field validation to reject."""
    with pytest.raises(ValidationError):
        CustomTemplate.model_validate(
            {
                "name": "raw",
                "category": "General",
                "Data": "not-a-dict",
            }
        )


def test_custom_template_non_dict_top_level_payload_raises():
    """Test that a non-dict top-level payload skips category backfill and fails validation."""
    with pytest.raises(ValidationError):
        CustomTemplate.model_validate("not-a-dict")


def test_custom_template_revalidating_an_instance_is_a_no_op():
    """Test that model_validate on an existing CustomTemplate instance does not re-run the dict-only backfill."""
    template = CustomTemplate(name="No data template", category=TemplateCategory.GENERAL)
    revalidated = CustomTemplate.model_validate(template)
    assert revalidated.data is None
    assert revalidated.name == "No data template"


def test_notebook_data_serializes_notebook_id_as_id():
    """Test that NotebookData serializes the notebook ID as id."""
    data = NotebookData(id="NTB123")

    serialized = data.model_dump(mode="json", by_alias=True, exclude_none=True)

    assert serialized == {"id": "NTB123", "category": "Notebook"}


@pytest.mark.parametrize("wire_key", ["id", "albertId"])
def test_notebook_data_accepts_current_and_legacy_id_keys(wire_key):
    """Test that NotebookData accepts both current and legacy notebook ID keys."""
    data = NotebookData.model_validate({wire_key: "NTB123", "category": "Notebook"})

    assert data.id == "NTB123"


@pytest.mark.parametrize(
    ("model_class", "category"),
    [
        (PropertyData, "Property"),
        (BatchData, "Batch"),
        (QCBatchData, "BatchWithQC"),
    ],
)
def test_task_template_data_priority_is_optional(model_class, category):
    """Test that task template data accepts a missing priority."""
    data = model_class.model_validate({"category": category})

    assert data.priority is None


@pytest.mark.parametrize(
    ("model_class", "category"),
    [
        (PropertyData, "Property"),
        (BatchData, "Batch"),
        (QCBatchData, "BatchWithQC"),
    ],
)
def test_task_template_data_drops_inventory_rows_without_ids(model_class, category):
    """Test that empty inventory rows are ignored without dropping valid rows."""
    data = model_class.model_validate(
        {
            "category": category,
            "Inventories": [
                {"batchSize": None},
                {"id": "INV123", "batchSize": 2},
            ],
        }
    )

    assert [inventory.id for inventory in data.inventories] == ["INV123"]
    assert data.inventories[0].batch_size == 2


@pytest.mark.parametrize(
    ("model_class", "category"),
    [
        (PropertyData, "Property"),
        (BatchData, "Batch"),
        (QCBatchData, "BatchWithQC"),
    ],
)
def test_task_template_data_keeps_inventory_rows_with_values_but_no_id(model_class, category):
    """Test that an inventory row with a batch size and no item keeps its batch size."""
    data = model_class.model_validate(
        {
            "category": category,
            "Inventories": [{"batchSize": 5}, {"id": "INV123", "batchSize": 2}],
        }
    )

    assert [(row.id, row.batch_size) for row in data.inventories] == [(None, 5), ("INV123", 2)]
    assert data.model_dump(mode="json", by_alias=True, exclude_none=True)["Inventories"] == [
        {"batchSize": 5.0},
        {"id": "INV123", "batchSize": 2.0},
    ]


def test_inventory_edit_with_values_but_no_id_is_kept() -> None:
    """Test that an inventory edit with a batch size and no item replaces the rows, not clears them."""
    template = CustomTemplate.model_validate(
        {
            "name": "tpl",
            "category": "Batch",
            "Data": {
                "category": "Batch",
                "Inventories": [{"id": "INV123"}],
            },
        }
    )

    template.data.inventories = [{"batchSize": 2}]

    assert [(row.id, row.batch_size) for row in template.data.inventories] == [(None, 2)]


def test_data_template_inventory_serializes_albert_id_as_id():
    """Test that an inventory ID accepted as albertId is serialized as id."""
    inventory = DataTemplateInventory.model_validate({"albertId": "INV123", "batchSize": 2})

    assert inventory.model_dump(mode="json", by_alias=True, exclude_none=True) == {
        "id": "INV123",
        "batchSize": 2.0,
    }


def test_data_template_inventory_wraps_a_single_sheet_id():
    """Test that a scalar sheet ID parses as a one-item sheet list."""
    inventory = DataTemplateInventory.model_validate({"id": "INV123", "sheet": "WKS840"})

    assert [sheet.id for sheet in inventory.sheet] == ["WKS840"]
    assert inventory.model_dump(mode="json", by_alias=True, exclude_none=True) == {
        "id": "INV123",
        "sheet": [{"id": "WKS840"}],
    }


def test_data_template_inventory_preserves_a_sheet_list():
    """Test that sheet lists retain their existing values."""
    inventory = DataTemplateInventory.model_validate(
        {"id": "INV123", "sheet": [{"id": "WKS840"}, {"id": "WKS841"}]}
    )

    assert [sheet.id for sheet in inventory.sheet] == ["WKS840", "WKS841"]


def test_data_template_inventory_preserves_missing_sheet():
    """Test that an omitted sheet remains unset."""
    inventory = DataTemplateInventory.model_validate({"id": "INV123"})

    assert inventory.sheet is None


def test_data_template_inventory_rejects_an_invalid_sheet_scalar():
    """Test that a non-string scalar sheet value is rejected."""
    with pytest.raises(ValidationError):
        DataTemplateInventory.model_validate({"id": "INV123", "sheet": 123})


def test_sam_config_reads_a_queued_job_into_job_status_only():
    """Test that a queued SAM job sets job_status and leaves status unset."""
    sam = SamConfig.model_validate(_make_sam_wire("queued"))

    assert (sam.status, sam.job_status) == (None, JobStatus.QUEUED)


@pytest.mark.parametrize(
    ("wire_status", "status", "job_status"),
    [
        ("active", Status.ACTIVE, JobStatus.ACTIVE),
        ("inactive", Status.INACTIVE, JobStatus.INACTIVE),
    ],
)
def test_sam_config_reads_active_and_inactive_into_both_fields(wire_status, status, job_status):
    """Test that an active or inactive SAM job sets both status and job_status."""
    sam = SamConfig.model_validate(_make_sam_wire(wire_status))

    assert (sam.status, sam.job_status) == (status, job_status)
    assert type(sam.status) is Status


@pytest.mark.parametrize("exclude_none", [True, False], ids=["exclude-none", "keep-none"])
def test_sam_config_writes_a_queued_job_status(exclude_none):
    """Test that a queued SAM job serializes its status as queued."""
    sam = SamConfig.model_validate(_make_sam_wire("queued"))

    dumped = sam.model_dump(mode="json", by_alias=True, exclude_none=exclude_none)

    assert dumped["status"] == "queued"


def test_sam_config_rejects_an_unknown_status():
    """Test that a SAM status outside the known job states is rejected."""
    with pytest.raises(ValidationError):
        SamConfig.model_validate(_make_sam_wire("archived"))


def test_property_template_reads_a_queued_sam_config():
    """Test that a Property template whose workflow carries a queued SAM configuration parses."""
    template = CustomTemplate.model_validate(
        {
            "name": "tpl",
            "category": "Property",
            "Data": {
                "category": "Property",
                "Blocks": [
                    {
                        "Workflow": [
                            {
                                "id": "WFL1",
                                "SamConfig": [
                                    {
                                        "configurationId": "CFG1",
                                        "configurationName": "Mixer run",
                                        "machineId": "MCH1",
                                        "status": "queued",
                                        "input": [{"Name": "Speed", "Value": "10", "Unit": "rpm"}],
                                    }
                                ],
                            }
                        ],
                        "Datatemplate": [{"id": "DAT1"}],
                    }
                ],
            },
        }
    )

    sam = template.data.blocks[0].workflow[0].sam_config[0]
    assert sam.job_status is JobStatus.QUEUED
