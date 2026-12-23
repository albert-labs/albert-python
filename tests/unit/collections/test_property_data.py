"""Unit tests for PropertyDataCollection search parameters."""

from urllib.parse import parse_qs, urlparse

import pytest
import responses

from albert.collections.property_data import PropertyDataCollection
from albert.core.shared.models.patch import PatchOperation
from albert.resources.property_data import InventoryDataColumn, PropertyDataPatchDatum
from tests.unit.conftest import UNIT_BASE_URL

_SEARCH_URL = f"{UNIT_BASE_URL}/api/v3/propertydata/search"


def test_inventory_property_patch_unset_value_is_no_op() -> None:
    """Test that an omitted property value leaves the stored value untouched."""
    patch = PropertyDataCollection._generate_inventory_property_patch(
        property_data=InventoryDataColumn(data_column_id="DAC1"),
        existing_id="PTD1",
        existing_value="1",
    )

    assert patch is None


def test_inventory_property_patch_explicit_none_clears_existing_value() -> None:
    """Test that an explicit null value fully clears the stored value."""
    patch = PropertyDataCollection._generate_inventory_property_patch(
        property_data=InventoryDataColumn(data_column_id="DAC1", value=None),
        existing_id="PTD1",
        existing_value="1",
    )

    assert patch == PropertyDataPatchDatum(
        operation=PatchOperation.UPDATE,
        id="PTD1",
        attribute="value",
        old_value="1",
    )


def test_inventory_property_patch_explicit_none_without_existing_value_is_no_op() -> None:
    """Test that clearing an already empty value does nothing."""
    patch = PropertyDataCollection._generate_inventory_property_patch(
        property_data=InventoryDataColumn(data_column_id="DAC1", value=None),
        existing_id="PTD1",
        existing_value=None,
    )

    assert patch is None


def test_inventory_property_patch_changed_value_emits_update() -> None:
    """Test that a changed property value emits an update."""
    patch = PropertyDataCollection._generate_inventory_property_patch(
        property_data=InventoryDataColumn(data_column_id="DAC1", value="2"),
        existing_id="PTD1",
        existing_value="1",
    )

    assert patch == PropertyDataPatchDatum(
        operation=PatchOperation.UPDATE,
        id="PTD1",
        attribute="value",
        old_value="1",
        new_value="2",
    )


def test_inventory_property_patch_unchanged_value_is_no_op() -> None:
    """Test that rewriting the stored value does nothing."""
    patch = PropertyDataCollection._generate_inventory_property_patch(
        property_data=InventoryDataColumn(data_column_id="DAC1", value="1"),
        existing_id="PTD1",
        existing_value="1",
    )

    assert patch is None


def test_inventory_property_patch_new_value_emits_add() -> None:
    """Test that setting an empty property emits an add."""
    patch = PropertyDataCollection._generate_inventory_property_patch(
        property_data=InventoryDataColumn(data_column_id="DAC1", value="2"),
        existing_id="PTD1",
        existing_value=None,
    )

    assert patch == PropertyDataPatchDatum(
        operation=PatchOperation.ADD,
        id="PTD1",
        attribute="value",
        new_value="2",
    )


def _query(call: responses.Call) -> dict[str, list[str]]:
    return parse_qs(urlparse(call.request.url).query)


@responses.activate
def test_search_sends_no_void_filter_by_default(offline_session) -> None:
    """Test that a default search omits ``void``, which some platforms reject with a 400."""
    responses.get(_SEARCH_URL, json={"Items": []})

    list(PropertyDataCollection(session=offline_session).search(project_ids="PRO1"))

    assert "void" not in _query(responses.calls[0])


@pytest.mark.parametrize(("void", "sent"), [(False, "false"), (True, "true")])
@responses.activate
def test_search_sends_void_when_set(offline_session, void: bool, sent: str) -> None:
    """Test that an explicit ``void`` is passed through to the platform."""
    responses.get(_SEARCH_URL, json={"Items": []})

    list(PropertyDataCollection(session=offline_session).search(project_ids="PRO1", void=void))

    assert _query(responses.calls[0])["void"] == [sent]


def test_inventory_property_patch_empty_string_on_empty_property_is_rejected() -> None:
    """Test that adding an empty string to an empty property is rejected locally."""
    with pytest.raises(ValueError, match="A value is required when adding or updating"):
        PropertyDataCollection._generate_inventory_property_patch(
            property_data=InventoryDataColumn(data_column_id="DAC1", value=""),
            existing_id="PTD1",
            existing_value=None,
        )


def test_inventory_property_patch_empty_string_over_existing_value_is_update() -> None:
    """Test that replacing a stored value with an empty string remains an update."""
    patch = PropertyDataCollection._generate_inventory_property_patch(
        property_data=InventoryDataColumn(data_column_id="DAC1", value=""),
        existing_id="PTD1",
        existing_value="1",
    )

    assert patch is not None
    assert patch.operation == PatchOperation.UPDATE
    assert patch.old_value == "1"
