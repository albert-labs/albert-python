import pytest
from pydantic import ValidationError

from albert.resources.product_design import UnpackedInventoryListItem, UnpackedProductDesign


def _make_unpack_payload(function_values: list) -> dict:
    """Build a minimal unpack result with one inventoryList entry per given value."""
    return {
        "inventoryList": [
            {"rowInventoryId": f"INV{i}", "value": 1.0, "functionValue": value}
            for i, value in enumerate(function_values)
        ],
        "Inventories": [
            {
                "id": "INV100",
                "rowInventoryId": "INV100",
                "value": 1.0,
                "functionValue": ["LST1", "LST2"],
            }
        ],
    }


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        pytest.param("LST123", ["LST123"], id="single-string"),
        pytest.param(None, None, id="none"),
        pytest.param(["LST1", "LST2"], ["LST1", "LST2"], id="list"),
    ],
)
def test_unpacked_inventory_list_function_value(raw, expected):
    """Test that a single Function value parses into a one-item list."""
    unpacked = UnpackedProductDesign.model_validate(_make_unpack_payload([raw]))

    assert unpacked.inventory_list[0].function_value == expected


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(5, id="number"),
        pytest.param({"id": "LST123"}, id="mapping"),
    ],
)
def test_unpacked_inventory_list_function_value_rejects_non_list(raw):
    """Test that a Function value that is neither a string nor a list is rejected."""
    with pytest.raises(ValidationError):
        UnpackedProductDesign.model_validate(_make_unpack_payload([raw]))


def test_unpacked_inventory_list_function_value_round_trip():
    """Test that a wrapped Function value dumps as a list and validates back."""
    item = UnpackedInventoryListItem.model_validate(
        {"rowInventoryId": "INV1", "value": 1.0, "functionValue": "LST123"}
    )

    dumped = item.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert dumped["functionValue"] == ["LST123"]
    assert UnpackedInventoryListItem.model_validate(dumped) == item


def test_unpacked_inventory_function_value_stays_a_list():
    """Test that unpacked ingredients keep their Function values as a list."""
    unpacked = UnpackedProductDesign.model_validate(_make_unpack_payload([]))

    assert unpacked.inventories[0].function_value == ["LST1", "LST2"]
