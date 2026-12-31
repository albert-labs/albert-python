from collections.abc import Callable

import pytest
from pydantic import validate_call

from albert.core.shared.identifiers import (
    InventoryId,
    TagId,
    UserId,
    ensure_block_id,
    ensure_data_column_id,
    ensure_datatemplate_id,
    ensure_design_candidate_id,
    ensure_design_candidate_set_id,
    ensure_design_model_config_id,
    ensure_design_model_evaluation_id,
    ensure_design_run_id,
    ensure_design_space_id,
    ensure_interval_id,
    ensure_inventory_id,
    ensure_label_id,
    ensure_lot_id,
    ensure_parameter_id,
    ensure_paramter_group_id,
    ensure_project_id,
    ensure_project_search_id,
    ensure_propertydata_id,
    ensure_report_id,
    ensure_row_id,
    ensure_search_inventory_id,
    ensure_storage_location_id,
    ensure_tag_id,
    ensure_task_id,
    ensure_unit_family_id,
    ensure_unit_family_v4_id,
    ensure_unit_id,
    ensure_unit_v4_id,
    ensure_view_id,
    ensure_workflow_id,
    ensure_worksheet_id,
)
from albert.resources.worker_jobs import WorkerJobMetadata
from albert.resources.workflows import Interval, IntervalCombination


@pytest.mark.parametrize(
    "ensure_func,prefix,entity_code,error_msg",
    [
        (ensure_inventory_id, "INV", "A", "InventoryId cannot be empty"),
        (ensure_tag_id, "TAG", "", "TagId cannot be empty"),
        (ensure_data_column_id, "DAC", "", "DataColumnId cannot be empty"),
        (ensure_datatemplate_id, "DAT", "", "DataTemplateId cannot be empty"),
        (ensure_design_model_config_id, "DMC", "", "DesignModelConfigId cannot be empty"),
        (
            ensure_design_model_evaluation_id,
            "DME",
            "",
            "DesignModelEvaluationId cannot be empty",
        ),
        (ensure_design_space_id, "DSP", "", "DesignSpaceId cannot be empty"),
        (ensure_design_run_id, "DSR", "", "DesignRunId cannot be empty"),
        (ensure_design_candidate_set_id, "DCS", "", "DesignCandidateSetId cannot be empty"),
        (ensure_design_candidate_id, "DCN", "", "DesignCandidateId cannot be empty"),
        (ensure_propertydata_id, "PTD", "", "PropertyDataId cannot be empty"),
        (ensure_block_id, "BLK", "", "BlockId cannot be empty"),
        (ensure_row_id, "ROW", "", "RowId cannot be empty"),
        (ensure_task_id, "TAS", "", "TaskId cannot be empty"),
        (ensure_storage_location_id, "STL", "", "StorageLocationId cannot be empty"),
        (ensure_project_id, "PRO", "P", "ProjectId cannot be empty"),
        (ensure_lot_id, "LOT", "", "LotId cannot be empty"),
        (ensure_label_id, "LBL", "", "LabelId cannot be empty"),
        (ensure_parameter_id, "PRM", "", "ParameterId cannot be empty"),
        (ensure_paramter_group_id, "PRG", "", "ParameterGroupId cannot be empty"),
        (ensure_unit_id, "UNI", "", "UnitId cannot be empty"),
        (ensure_unit_family_id, "UNF", "", "UnitFamilyId cannot be empty"),
        (ensure_workflow_id, "WFL", "", "WorkflowId cannot be empty"),
        (ensure_worksheet_id, "WKS", "", "WorksheetId cannot be empty"),
        (ensure_view_id, "VEW", "", "ViewId cannot be empty"),
    ],
)
def test_ensure_id_functions(
    ensure_func: Callable[[str], str], prefix: str, entity_code: str, error_msg: str
):
    # Test with Simple ID
    assert ensure_func(f"{entity_code}123") == f"{prefix}{entity_code}123"

    # Test with prefixed ID (uppercase)
    assert ensure_func(f"{prefix}{entity_code}123") == f"{prefix}{entity_code}123"

    # Test with prefixed ID (lowercase)
    assert ensure_func(f"{prefix.lower()}{entity_code}123") == f"{prefix}{entity_code}123"

    # Test empty strings
    with pytest.raises(ValueError, match=error_msg):
        ensure_func("")
    with pytest.raises(ValueError, match=error_msg):
        ensure_func(None)


def test_ensure_design_space_id_keeps_the_uuid_case():
    uuid = "0b7e2c1a-4f3d-4c8e-9a51-2d6f8b9e1c47"
    assert ensure_design_space_id(f"DSP{uuid}") == f"DSP{uuid}"
    assert ensure_design_space_id(f"dsp{uuid}") == f"DSP{uuid}"
    assert ensure_design_space_id(uuid) == f"DSP{uuid}"
    with pytest.raises(ValueError, match="invalid prefix"):
        ensure_design_space_id(f"INV{uuid}")


def test_ensure_design_model_config_id_keeps_the_uuid_case():
    uuid = "0b7e2c1a-4f3d-4c8e-9a51-2d6f8b9e1c47"
    assert ensure_design_model_config_id(f"DMC{uuid}") == f"DMC{uuid}"
    assert ensure_design_model_config_id(f"dmc{uuid}") == f"DMC{uuid}"
    assert ensure_design_model_config_id(uuid) == f"DMC{uuid}"
    with pytest.raises(ValueError, match="invalid prefix"):
        ensure_design_model_config_id(f"DSP{uuid}")


@pytest.mark.parametrize(
    ("ensure_func", "prefix"),
    [
        (ensure_design_run_id, "DSR"),
        (ensure_design_candidate_set_id, "DCS"),
        (ensure_design_candidate_id, "DCN"),
        (ensure_design_model_evaluation_id, "DME"),
    ],
)
def test_design_run_and_candidate_ids_keep_the_uuid_case(ensure_func, prefix):
    uuid = "0b7e2c1a-4f3d-4c8e-9a51-2d6f8b9e1c47"
    assert ensure_func(f"{prefix}{uuid}") == f"{prefix}{uuid}"
    assert ensure_func(f"{prefix.lower()}{uuid}") == f"{prefix}{uuid}"
    assert ensure_func(uuid) == f"{prefix}{uuid}"
    with pytest.raises(ValueError, match="invalid prefix"):
        ensure_func(f"INV{uuid}")


def test_ensure_unit_id_keeps_the_uuid_case():
    uuid = "550e8400-e29b-41d4-a716-446655440000"
    dac_uuid = "dac84400-e29b-41d4-a716-446655440000"
    assert ensure_unit_id(uuid) == uuid
    assert ensure_unit_id(f"UNI{uuid}") == f"UNI{uuid}"
    assert ensure_unit_id(f"uni{uuid}") == f"UNI{uuid}"
    assert ensure_unit_id(f"UNI{dac_uuid}") == f"UNI{dac_uuid}"
    assert ensure_unit_id("uni42") == "UNI42"
    with pytest.raises(ValueError, match="invalid prefix"):
        ensure_unit_id(f"INV{uuid}")


def test_ensure_lot_id_display_format():
    # Test non-batch display format: {lot_number}-{lot_id} → LOT{lot_id}
    assert ensure_lot_id("100000-3") == "LOT3"
    assert ensure_lot_id("100000-71193") == "LOT71193"

    # Test batch display format: B{lot_number}-{lot_id} → LOTB{lot_id}
    assert ensure_lot_id("B187513-88954") == "LOTB88954"
    assert ensure_lot_id("B187509-88950") == "LOTB88950"

    # Lowercase b prefix is also accepted
    assert ensure_lot_id("b187513-88954") == "LOTB88954"

    # Standard format still works unchanged
    assert ensure_lot_id("LOT3") == "LOT3"
    assert ensure_lot_id("LOTB88954") == "LOTB88954"
    assert ensure_lot_id("lot3") == "LOT3"


def test_ensure_report_id():
    # Bare and prefixed forms
    assert ensure_report_id("14") == "REP14"
    assert ensure_report_id("REP14") == "REP14"
    assert ensure_report_id("rep14") == "REP14"

    # Fully qualified ids keep the report id, not a doubled prefix
    assert ensure_report_id("ALB#REP14") == "REP14"
    assert ensure_report_id("alb#rep14") == "REP14"

    with pytest.raises(ValueError, match="ReportId cannot be empty"):
        ensure_report_id("")
    with pytest.raises(ValueError, match="ReportId cannot be empty"):
        ensure_report_id(None)


def test_ensure_interval_id():
    assert ensure_interval_id("ROW123") == "ROW123"
    assert ensure_interval_id("ROW123XROW456") == "ROW123XROW456"
    assert ensure_interval_id("ROW123XROW456XROW789") == "ROW123XROW456XROW789"
    assert ensure_interval_id("row123") == "ROW123"
    assert ensure_interval_id("default") == "default"
    assert ensure_interval_id("WFL375962") == "WFL375962"
    assert ensure_interval_id("V1a9Km2xL") == "V1a9Km2xL"

    with pytest.raises(ValueError, match="IntervalId cannot be empty"):
        ensure_interval_id("")

    assert ensure_row_id("row123") == "ROW123"

    assert ensure_row_id("row123Xrow456") == "ROW123XROW456"


@pytest.mark.parametrize("interval_id", ["INNR4wxUsM0", "123", "123X456", "ROW123XROW456X"])
def test_ensure_interval_id_passes_unrecognized_forms_through_unchanged(interval_id):
    """Test that interval IDs in a form the SDK does not recognize are kept as given."""
    assert ensure_interval_id(interval_id) == interval_id


@pytest.mark.parametrize(
    "ensure_func,prefix,optional_code,error_msg",
    [
        (ensure_search_inventory_id, "INV", "N", "SearchInventoryId cannot be empty"),
        (ensure_project_search_id, "PRO", "P", "ProjectSearchId cannot be empty"),
    ],
)
def test_ensure_search_inventory_id(ensure_func, prefix, optional_code, error_msg):
    # Test with Simple ID
    assert ensure_func(f"{optional_code}123") == f"{optional_code}123"

    # Test with prefixed ID (uppercase)
    assert ensure_func(f"{prefix}{optional_code}123") == f"{optional_code}123"

    # Test with prefixed ID (lowercase)
    assert ensure_func(f"{prefix.lower()}{optional_code}123") == f"{optional_code}123"

    # Test empty string
    with pytest.raises(ValueError, match=error_msg):
        ensure_func("")

    if not optional_code:
        assert ensure_func(123) == "123"


# Test functions with and without decorator
def test_validate_call_decorator():
    # Function with decorator
    @validate_call
    def decorated_func(inventory_id: InventoryId, tag_id: TagId):
        return inventory_id, tag_id

    # Function without decorator
    def undecorated_func(inventory_id: InventoryId, tag_id: TagId):
        return inventory_id, tag_id

    # Test decorated function
    inv_id, tag_id = decorated_func(inventory_id="A123", tag_id="456")
    assert inv_id == "INVA123"
    assert tag_id == "TAG456"

    # Test undecorated function - should not validate/transform
    inv_id, tag_id = undecorated_func(inventory_id="A123", tag_id="456")
    assert inv_id == "A123"
    assert tag_id == "456"


def test_validate_call_with_mixed_params():
    @validate_call
    def mixed_func(inventory_id: InventoryId, name: str, tag_id: TagId):
        return inventory_id, name, tag_id

    result = mixed_func(inventory_id="A123", name="test", tag_id="456")
    assert result == ("INVA123", "test", "TAG456")


def test_validate_call_with_empty_iterables():
    @validate_call
    def list_func(inventory_ids: list[InventoryId]):
        return inventory_ids

    result = list_func([])
    assert result == []


def test_validate_call_with_list_input():
    @validate_call
    def list_func(inventory_ids: list[InventoryId]):
        return inventory_ids

    result = list_func(["A123", "A456"])
    assert result == ["INVA123", "INVA456"]

    with pytest.raises(
        ValueError,
        match="InventoryId requires a type code e.g. 'A' for raw materials as in 'A1425'",
    ):
        list_func(["123", "456"])


def test_validate_call_with_union_list_and_type():
    @validate_call
    def union_list_func(inventory_ids: list[InventoryId] | InventoryId | None):
        return inventory_ids

    result = union_list_func(["A123", "A456"])
    assert result == ["INVA123", "INVA456"]

    result = union_list_func("A123")
    assert result == "INVA123"

    result = union_list_func(None)
    assert result is None


def test_validate_call_with_optional_parameter():
    @validate_call
    def optional_func(name: str, tag_id: TagId | None = None):
        return name, tag_id

    # Should work with None value for optional parameter
    assert optional_func("test") == ("test", None)
    assert optional_func("test", "123") == ("test", "TAG123")


def test_validate_call_with_optional_type():
    @validate_call
    def optional_func(inventory_id: InventoryId | None):
        return inventory_id

    assert optional_func(None) == None
    assert optional_func("A123") == "INVA123"


def test_validate_call_with_multiple_types():
    # TODO: Think about if there is a way to do this using
    # just pydantic...
    @validate_call
    def union_func(
        other_valid_id: TagId | None,
        multi_id_field: InventoryId | UserId | None,
    ):
        return multi_id_field, other_valid_id

    result = union_func(multi_id_field="A123", other_valid_id="456")
    assert result == ("INVA123", "TAG456")

    result = union_func(multi_id_field=None, other_valid_id="456")
    assert result == (None, "TAG456")

    result = union_func(multi_id_field="INVA123", other_valid_id=None)
    assert result == ("INVA123", None)

    # Note that this
    result = union_func(multi_id_field="USR111", other_valid_id=None)
    assert result == ("USR111", None)

    # Show that single type with optional None is still valid
    @validate_call
    def valid_func(tag_id: TagId | None):
        return tag_id

    assert valid_func(None) is None
    assert valid_func("TAG123") == "TAG123"
    assert valid_func("123") == "TAG123"


def test_validate_call_required_id():
    @validate_call
    def error_func(inventory_id: InventoryId):
        return inventory_id

    # Should handle None
    with pytest.raises(ValueError, match="should be a valid string"):
        error_func(inventory_id=None)


def test_validate_call_with_return_types():
    @validate_call
    def return_func(inventory_id: InventoryId) -> InventoryId:
        return inventory_id

    assert return_func("A123") == "INVA123"


def test_interval_accepts_object_value_and_empty():
    empty = Interval.model_validate({})
    assert empty.value is None

    empty_str = Interval(value="")
    assert empty_str.value == ""

    special = Interval.model_validate(
        {"value": {"id": "INVC89189", "name": "C89189 || BUL3"}, "name": "C89189 || BUL3"}
    )
    assert special.value == {"id": "INVC89189", "name": "C89189 || BUL3"}
    assert special.name == "C89189 || BUL3"


def test_interval_combination_accepts_three_segment_id():
    combo = IntervalCombination.model_validate({"interval": "ROW3XROW8XROW13"})
    assert combo.interval_id == "ROW3XROW8XROW13"


_UUID = "3643d5a5-32c1-43c3-9f3e-aea810d21fc9"


@pytest.mark.parametrize(
    "ensure_func,prefix,error_msg",
    [
        (ensure_unit_v4_id, "UNI", "UnitId cannot be empty"),
        (ensure_unit_family_v4_id, "UNF", "UnitFamilyId cannot be empty"),
    ],
)
def test_ensure_v4_id_accepts_uuid_or_prefixed_id(
    ensure_func: Callable[[str], str], prefix: str, error_msg: str
):
    """v4 master-data IDs are bare UUIDs or prefixed IDs; UUID case is preserved."""
    assert ensure_func(_UUID) == _UUID
    assert ensure_func(_UUID.upper()) == _UUID.upper()
    assert ensure_func(f"{prefix}{_UUID}") == f"{prefix}{_UUID}"
    assert ensure_func(f"{prefix.lower()}{_UUID}") == f"{prefix}{_UUID}"
    assert ensure_func("123") == f"{prefix}123"
    assert ensure_func(f"{prefix.lower()}123") == f"{prefix}123"
    assert ensure_func(f"{prefix.lower()}kGg") == f"{prefix}KGG"

    with pytest.raises(ValueError, match=error_msg):
        ensure_func("")
    with pytest.raises(ValueError, match="invalid prefix"):
        ensure_func("TAG123")


def test_unit_v4_id_rejects_unit_family_prefix():
    """Test that a unit family ID is not normalized into a different unit ID."""
    with pytest.raises(ValueError, match="invalid prefix"):
        ensure_unit_v4_id("UNF123")


def test_v4_family_prefix_preserves_existing_id_normalization():
    """Test that v4 family support does not change existing ID normalization."""
    assert ensure_unit_id("UNF123") == "UNF123"
    assert ensure_tag_id("UNF123") == "TAGUNF123"


def test_worker_job_metadata_preserves_child_workflow_fields():
    metadata = WorkerJobMetadata.model_validate(
        {
            "albertId": "TASFOR361819",
            "parentType": "TAS",
            "blockId": "BLK1",
            "s3Url": "intervalcombinations/TASFOR361819/BLK1/ufo-ExDhXV.json",
            "newWorkflowId": "WFL383358",
            "oldWorkflowId": "WFL375193",
        }
    )
    dumped = metadata.model_dump(by_alias=True, exclude_none=True)
    assert dumped["albertId"] == "TASFOR361819"
    assert dumped["blockId"] == "BLK1"
    assert dumped["s3Url"] == "intervalcombinations/TASFOR361819/BLK1/ufo-ExDhXV.json"
    assert dumped["newWorkflowId"] == "WFL383358"
    assert dumped["oldWorkflowId"] == "WFL375193"
    assert dumped["parentType"] == "TAS"


_UUID_ID_FUNCTIONS = [
    (ensure_design_space_id, "DSP"),
    (ensure_design_model_config_id, "DMC"),
    (ensure_design_model_evaluation_id, "DME"),
    (ensure_design_run_id, "DSR"),
    (ensure_design_candidate_set_id, "DCS"),
    (ensure_design_candidate_id, "DCN"),
]


@pytest.mark.parametrize(("ensure_func", "prefix"), _UUID_ID_FUNCTIONS)
def test_uuid_ids_prefix_a_bare_uuid_that_starts_like_another_prefix(ensure_func, prefix):
    """Test that a bare uuid starting with another entity's prefix is still read as bare."""
    uuid = "dac84400-e29b-41d4-a716-446655440000"

    assert ensure_func(uuid) == f"{prefix}{uuid}"


@pytest.mark.parametrize(("ensure_func", "prefix"), _UUID_ID_FUNCTIONS)
def test_uuid_ids_still_reject_another_entitys_id(ensure_func, prefix):
    """Test that an ID carrying another entity's prefix is rejected."""
    with pytest.raises(ValueError, match="invalid prefix"):
        ensure_func("INV123")
