import pytest

from albert.collections.data_columns import DataColumnCollection


def test_build_merge_payload_accepts_single_child_id():
    """Test that one child ID can be merged into a parent data column."""
    payload = DataColumnCollection._build_merge_payload(parent_id="DAC1", child_ids="DAC2")

    assert payload == {"parentId": "DAC1", "ChildDACs": [{"id": "DAC2"}]}


def test_build_merge_payload_accepts_multiple_child_ids():
    """Test that multiple child IDs can be merged into a parent data column."""
    payload = DataColumnCollection._build_merge_payload(
        parent_id="DAC1", child_ids=["DAC2", "DAC3"]
    )

    assert payload == {
        "parentId": "DAC1",
        "ChildDACs": [{"id": "DAC2"}, {"id": "DAC3"}],
    }


def test_build_merge_payload_rejects_empty_child_ids():
    """Test that a merge without child IDs is rejected."""
    with pytest.raises(ValueError, match="At least one child data column ID"):
        DataColumnCollection._build_merge_payload(parent_id="DAC1", child_ids=[])
