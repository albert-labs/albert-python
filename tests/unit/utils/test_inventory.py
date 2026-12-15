"""Unit tests for the inventory patch builders.

Allowed under the patch-builder exception in OPINIONS.md: these guard non-obvious
diff behavior in ``_build_cas_patch_operations`` and ``_split_bulk_patch_operations``
with no I/O to fake.
"""

import warnings

import pytest

from albert.core.shared.enums import SecurityClass
from albert.core.shared.models.base import EntityLink
from albert.resources.cas import Cas
from albert.resources.companies import Company
from albert.resources.inventory import (
    CasAmount,
    InventoryCategory,
    InventoryItem,
    InventoryMinimum,
    InventoryUnitCategory,
)
from albert.resources.lists import ListItem
from albert.resources.tags import Tag
from albert.utils.inventory import (
    _build_bulk_create_item_payload,
    _build_cas_add_operation,
    _build_cas_delete_operation,
    _build_cas_patch_operations,
    _build_cas_scalar_operation,
    _build_cas_update_operations,
    _build_inventory_function_operations,
    _cas_identifier,
    _ensure_unique_cas_amounts,
    _normalize_inventory_function_ids,
    _offset_bulk_result_indices,
    _split_bulk_create_results,
    _split_bulk_patch_operations,
    _warn_unclassified_cas,
)

# ---------------------------------------------------------------------------
# _cas_identifier
# ---------------------------------------------------------------------------


def test_cas_identifier_prefers_direct_id():
    """Test that a CasAmount.id is preferred over a nested cas.id."""
    amount = CasAmount(min=1.0, max=2.0, id="CAS1")

    assert _cas_identifier(amount) == "CAS1"


def test_cas_identifier_falls_back_to_nested_cas_id():
    """Test that the nested cas.id is used when CasAmount.id is not set.

    ``model_construct`` bypasses the ``set_cas_attributes`` validator (which
    normally copies ``cas.id`` onto ``id``), isolating the fallback branch.
    """
    amount = CasAmount.model_construct(
        min=1.0, max=2.0, id=None, cas=Cas(id="CAS2", number="123-45-6")
    )

    assert _cas_identifier(amount) == "CAS2"


def test_cas_identifier_raises_without_any_identifier():
    """Test that a CasAmount with neither id nor cas raises ValueError."""
    amount = CasAmount.model_construct(min=1.0, max=2.0, id=None, cas=None)

    with pytest.raises(ValueError, match="identifier"):
        _cas_identifier(amount)


# ---------------------------------------------------------------------------
# _ensure_unique_cas_amounts
# ---------------------------------------------------------------------------


def test_ensure_unique_cas_amounts_passes_for_distinct_ids():
    """Test that distinct CAS identifiers do not raise."""
    amounts = [CasAmount(min=1.0, max=2.0, id="CAS1"), CasAmount(min=1.0, max=2.0, id="CAS2")]

    _ensure_unique_cas_amounts(amounts)


def test_ensure_unique_cas_amounts_raises_on_duplicate_id():
    """Test that a duplicate CAS identifier raises ValueError."""
    amounts = [CasAmount(min=1.0, max=2.0, id="CAS1"), CasAmount(min=3.0, max=4.0, id="CAS1")]

    with pytest.raises(ValueError, match="duplicate CAS"):
        _ensure_unique_cas_amounts(amounts)


# ---------------------------------------------------------------------------
# _build_cas_add_operation
# ---------------------------------------------------------------------------


def test_build_cas_add_operation_includes_required_min_max_and_identifier():
    """Test that an add operation always carries the identifier and min/max."""
    amount = CasAmount(min=1.0, max=2.0, id="CAS1")

    operation = _build_cas_add_operation(amount)

    assert operation == {
        "operation": "add",
        "attribute": "casId",
        "newValue": "CAS1",
        "min": 1.0,
        "max": 2.0,
    }


def test_build_cas_add_operation_includes_optional_fields_when_set():
    """Test that casCategory, type, and classificationType are added when set."""
    amount = CasAmount(
        min=1.0,
        max=2.0,
        id="CAS1",
        cas_category="TradeSecret",
        type="component",
        classification_type="REACH",
    )

    operation = _build_cas_add_operation(amount)

    assert operation["casCategory"] == "TradeSecret"
    assert operation["type"] == "component"
    assert operation["classificationType"] == "REACH"


def test_build_cas_add_operation_omits_optional_fields_when_unset():
    """Test that casCategory, type, and classificationType are absent when unset."""
    amount = CasAmount(min=1.0, max=2.0, id="CAS1")

    operation = _build_cas_add_operation(amount)

    assert "casCategory" not in operation
    assert "type" not in operation
    assert "classificationType" not in operation


@pytest.mark.parametrize(
    "kwargs,expect_substance_id",
    [
        pytest.param({}, False, id="unset"),
        pytest.param({"substance_id": None}, False, id="explicit-none"),
        pytest.param({"substance_id": ""}, False, id="explicit-empty-string"),
        pytest.param({"substance_id": "SUB1"}, True, id="explicit-value"),
    ],
)
def test_build_cas_add_operation_substance_id_requires_set_and_truthy(kwargs, expect_substance_id):
    """Test that substanceId is only added when explicitly set to a truthy value."""
    amount = CasAmount(min=1.0, max=2.0, id="CAS1", **kwargs)

    operation = _build_cas_add_operation(amount)

    assert ("substanceId" in operation) == expect_substance_id
    if expect_substance_id:
        assert operation["substanceId"] == "SUB1"


# ---------------------------------------------------------------------------
# _build_cas_delete_operation
# ---------------------------------------------------------------------------


def test_build_cas_delete_operation():
    """Test that a delete operation only carries the casId attribute and oldValue."""
    operation = _build_cas_delete_operation("CAS1")

    assert operation == {
        "operation": "delete",
        "attribute": "casId",
        "oldValue": "CAS1",
    }


# ---------------------------------------------------------------------------
# _normalize_inventory_function_ids
# ---------------------------------------------------------------------------


def test_normalize_inventory_function_ids_none_returns_empty_list():
    """Test that a None inventory_function value normalizes to an empty list."""
    assert _normalize_inventory_function_ids(None) == []


def test_normalize_inventory_function_ids_empty_list_returns_empty_list():
    """Test that an empty inventory_function value normalizes to an empty list."""
    assert _normalize_inventory_function_ids([]) == []


def test_normalize_inventory_function_ids_handles_mixed_types():
    """Test that str, BaseResource, and EntityLink entries all yield their id."""
    value = [
        "LST1",
        ListItem(id="LST2", name="Function 2"),
        EntityLink(id="LST3"),
    ]

    assert _normalize_inventory_function_ids(value) == ["LST1", "LST2", "LST3"]


def test_normalize_inventory_function_ids_filters_falsy_entries():
    """Test that empty strings and BaseResource entries without an id are dropped."""
    value = [
        "",
        ListItem(name="No id"),
        EntityLink(id="LST1"),
    ]

    assert _normalize_inventory_function_ids(value) == ["LST1"]


def test_normalize_inventory_function_ids_ignores_unsupported_types():
    """Test that entries which are neither str, BaseResource, nor EntityLink are skipped."""
    value = ["LST1", 42, None]

    assert _normalize_inventory_function_ids(value) == ["LST1"]


# ---------------------------------------------------------------------------
# _build_inventory_function_operations
# ---------------------------------------------------------------------------


def test_build_inventory_function_operations_add_and_delete():
    """Test that added and removed function ids each emit their own operation."""
    operations = _build_inventory_function_operations(
        entity_id="CAS1",
        existing=["LST1", "LST2"],
        updated=["LST2", "LST3"],
    )

    assert operations == [
        {
            "attribute": "inventoryFunction",
            "entityId": "CAS1",
            "operation": "add",
            "newValue": ["LST3"],
        },
        {
            "attribute": "inventoryFunction",
            "entityId": "CAS1",
            "operation": "delete",
            "oldValue": ["LST1"],
        },
    ]


def test_build_inventory_function_operations_no_diff_returns_empty_list():
    """Test that identical existing and updated function ids emit no operations."""
    operations = _build_inventory_function_operations(
        entity_id="CAS1",
        existing=["LST1"],
        updated=["LST1"],
    )

    assert operations == []


# ---------------------------------------------------------------------------
# _build_cas_scalar_operation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "old_value,new_value,expected",
    [
        pytest.param(5.0, 5.0, None, id="unchanged"),
        pytest.param(None, None, None, id="both-none"),
        pytest.param(
            5.0,
            None,
            {
                "attribute": "inventoryValue",
                "entityId": "CAS1",
                "operation": "delete",
                "oldValue": 5.0,
            },
            id="cleared",
        ),
        pytest.param(
            None,
            10.0,
            {
                "attribute": "inventoryValue",
                "entityId": "CAS1",
                "operation": "add",
                "newValue": 10.0,
            },
            id="newly-set",
        ),
        pytest.param(
            5.0,
            10.0,
            {
                "attribute": "inventoryValue",
                "entityId": "CAS1",
                "operation": "update",
                "oldValue": 5.0,
                "newValue": 10.0,
            },
            id="changed",
        ),
    ],
)
def test_build_cas_scalar_operation_matrix(old_value, new_value, expected):
    """Test the add/update/delete/no-op matrix for a single scalar CAS attribute."""
    operation = _build_cas_scalar_operation(
        attribute="inventoryValue", entity_id="CAS1", old_value=old_value, new_value=new_value
    )

    assert operation == expected


# ---------------------------------------------------------------------------
# _build_cas_update_operations
# ---------------------------------------------------------------------------


def test_build_cas_update_operations_no_op_when_nothing_changed():
    """Test that an update with all fields unchanged emits no operations."""
    existing = CasAmount(min=1.0, max=2.0, id="CAS1", target=5.0, cas_category="TradeSecret")
    updated = CasAmount(min=1.0, max=2.0, id="CAS1", target=5.0, cas_category="TradeSecret")

    assert _build_cas_update_operations(existing, updated) == []


def test_build_cas_update_operations_required_fields_diffed_when_changed():
    """Test that min/max are diffed as update ops since they are always set."""
    existing = CasAmount(min=1.0, max=2.0, id="CAS1")
    updated = CasAmount(min=1.5, max=2.0, id="CAS1")

    operations = _build_cas_update_operations(existing, updated)

    assert operations == [
        {
            "attribute": "min",
            "entityId": "CAS1",
            "operation": "update",
            "oldValue": 1.0,
            "newValue": 1.5,
        }
    ]


def test_build_cas_update_operations_optional_field_unset_on_updated_is_no_op():
    """Test that an optional scalar field left unset on ``updated`` is left untouched.

    Even though ``existing`` has a target value, omitting ``target`` from the
    caller-built ``updated`` object must not emit a delete operation.
    """
    existing = CasAmount(min=1.0, max=2.0, id="CAS1", target=5.0)
    updated = CasAmount(min=1.0, max=2.0, id="CAS1")

    operations = _build_cas_update_operations(existing, updated)

    assert operations == []


def test_build_cas_update_operations_optional_field_explicit_change():
    """Test that an explicitly-changed optional scalar field emits an update op."""
    existing = CasAmount(min=1.0, max=2.0, id="CAS1", cas_category="TradeSecret")
    updated = CasAmount(min=1.0, max=2.0, id="CAS1", cas_category="Public")

    operations = _build_cas_update_operations(existing, updated)

    assert operations == [
        {
            "attribute": "casCategory",
            "entityId": "CAS1",
            "operation": "update",
            "oldValue": "TradeSecret",
            "newValue": "Public",
        }
    ]


def test_build_cas_update_operations_inventory_function_only_emitted_when_set():
    """Test that inventory_function is diffed only when explicitly set on updated."""
    existing = CasAmount(min=1.0, max=2.0, id="CAS1", inventory_function=["LST1"])
    unset_updated = CasAmount(min=1.0, max=2.0, id="CAS1")

    assert _build_cas_update_operations(existing, unset_updated) == []

    set_updated = CasAmount(min=1.0, max=2.0, id="CAS1", inventory_function=["LST2"])
    operations = _build_cas_update_operations(existing, set_updated)

    assert operations == [
        {
            "attribute": "inventoryFunction",
            "entityId": "CAS1",
            "operation": "add",
            "newValue": ["LST2"],
        },
        {
            "attribute": "inventoryFunction",
            "entityId": "CAS1",
            "operation": "delete",
            "oldValue": ["LST1"],
        },
    ]


def test_build_cas_update_operations_never_emits_substance_id_op():
    """Test that a changed substance_id is never diffed by the update builder.

    Regression guard for OPINIONS.md: substanceId is set on add, preserved on
    min/max update, and removed only when the whole CAS entry is deleted, never
    via a standalone substanceId update/delete operation.
    """
    existing = CasAmount(min=1.0, max=2.0, id="CAS1", substance_id="SUB1")
    updated = CasAmount(min=1.5, max=2.0, id="CAS1", substance_id="SUB2")

    operations = _build_cas_update_operations(existing, updated)

    assert all(op["attribute"] != "substanceId" for op in operations)


# ---------------------------------------------------------------------------
# _split_bulk_patch_operations
# ---------------------------------------------------------------------------


def test_split_bulk_patch_operations_empty_input():
    """Test that no patch operations produce no bulk and no remaining operations."""
    assert _split_bulk_patch_operations([]) == ([], [])


def test_split_bulk_patch_operations_merges_tag_adds_into_one_operation():
    """Test that per-tag add operations merge into one bulk add with id entries."""
    patch_data = [
        {"operation": "add", "attribute": "tagId", "newValue": "TAG1", "entityId": "TAG1"},
        {"operation": "add", "attribute": "tagId", "newValue": "TAG2"},
    ]

    bulk_operations, remaining = _split_bulk_patch_operations(patch_data)

    assert bulk_operations == [
        {
            "operation": "add",
            "attribute": "tagId",
            "newValue": [{"id": "TAG1"}, {"id": "TAG2"}],
        }
    ]
    assert remaining == []


def test_split_bulk_patch_operations_merges_tag_deletes_into_one_operation():
    """Test that per-tag delete operations merge into one bulk delete with id entries."""
    patch_data = [
        {"operation": "delete", "attribute": "tagId", "oldValue": "TAG1"},
        {"operation": "delete", "attribute": "tagId", "oldValue": "TAG2"},
    ]

    bulk_operations, remaining = _split_bulk_patch_operations(patch_data)

    assert bulk_operations == [
        {
            "operation": "delete",
            "attribute": "tagId",
            "oldValue": [{"id": "TAG1"}, {"id": "TAG2"}],
        }
    ]
    assert remaining == []


def test_split_bulk_patch_operations_company_update_with_name_goes_to_bulk():
    """Test that a companyId update carrying the company name is bulk-eligible."""
    patch_data = [
        {
            "operation": "update",
            "attribute": "companyId",
            "oldValue": "COM1",
            "newValue": "COM2",
            "name": "Acme Chemicals",
        }
    ]

    bulk_operations, remaining = _split_bulk_patch_operations(patch_data)

    assert bulk_operations == patch_data
    assert remaining == []


def test_split_bulk_patch_operations_company_update_without_name_stays_per_item():
    """Test that a companyId update without a name stays on the per-item route."""
    patch_data = [
        {
            "operation": "update",
            "attribute": "companyId",
            "oldValue": "COM1",
            "newValue": "COM2",
        }
    ]

    bulk_operations, remaining = _split_bulk_patch_operations(patch_data)

    assert bulk_operations == []
    assert remaining == patch_data


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(
            {"operation": "add", "attribute": "companyId", "newValue": "COM1"},
            id="company-add",
        ),
        pytest.param(
            {"operation": "delete", "attribute": "companyId", "entityId": "COM1"},
            id="company-delete",
        ),
        pytest.param(
            {"operation": "update", "attribute": "name", "oldValue": "a", "newValue": "b"},
            id="scalar-attribute",
        ),
        pytest.param(
            {"operation": "add", "attribute": "Metadata.IDH", "newValue": "LST1"},
            id="metadata-attribute",
        ),
        pytest.param(
            {"operation": "add", "attribute": "casId", "newValue": "CAS1"},
            id="cas-attribute",
        ),
    ],
)
def test_split_bulk_patch_operations_unsupported_attributes_stay_per_item(operation):
    """Test that operations the bulk update does not accept stay on the per-item route."""
    bulk_operations, remaining = _split_bulk_patch_operations([operation])

    assert bulk_operations == []
    assert remaining == [operation]


def test_split_bulk_patch_operations_mixed_operations_preserve_remaining_order():
    """Test that remaining operations keep their order around merged bulk operations."""
    name_operation = {
        "operation": "update",
        "attribute": "name",
        "oldValue": "a",
        "newValue": "b",
    }
    metadata_operation = {"operation": "add", "attribute": "Metadata.IDH", "newValue": "LST1"}
    patch_data = [
        name_operation,
        {"operation": "add", "attribute": "tagId", "newValue": "TAG1"},
        metadata_operation,
        {"operation": "delete", "attribute": "tagId", "oldValue": "TAG2"},
    ]

    bulk_operations, remaining = _split_bulk_patch_operations(patch_data)

    assert bulk_operations == [
        {"operation": "add", "attribute": "tagId", "newValue": [{"id": "TAG1"}]},
        {"operation": "delete", "attribute": "tagId", "oldValue": [{"id": "TAG2"}]},
    ]
    assert remaining == [name_operation, metadata_operation]


# ---------------------------------------------------------------------------
# _build_cas_patch_operations
# ---------------------------------------------------------------------------


def test_build_cas_patch_operations_empty_inputs_return_empty_list():
    """Test that no existing and no updated CAS amounts produce no operations."""
    assert _build_cas_patch_operations(existing=None, updated=None) == []


def test_build_cas_patch_operations_add_new_cas():
    """Test that a CAS present only in updated emits an add operation."""
    operations = _build_cas_patch_operations(
        existing=[],
        updated=[CasAmount(min=1.0, max=2.0, id="CAS1")],
    )

    assert operations == [
        {
            "operation": "add",
            "attribute": "casId",
            "newValue": "CAS1",
            "min": 1.0,
            "max": 2.0,
        }
    ]


def test_build_cas_patch_operations_add_new_cas_with_target_and_category():
    """Test that a newly added CAS also emits inventoryValue/casCategory add ops."""
    operations = _build_cas_patch_operations(
        existing=[],
        updated=[CasAmount(min=1.0, max=2.0, id="CAS1", target=5.0, cas_category="TradeSecret")],
    )

    assert {
        "attribute": "inventoryValue",
        "entityId": "CAS1",
        "operation": "add",
        "newValue": 5.0,
    } in (operations)
    assert {
        "attribute": "casCategory",
        "entityId": "CAS1",
        "operation": "add",
        "newValue": "TradeSecret",
    } in operations


def test_build_cas_patch_operations_add_new_cas_with_inventory_function():
    """Test that a newly added CAS with inventory_function also emits an add op for it."""
    operations = _build_cas_patch_operations(
        existing=[],
        updated=[CasAmount(min=1.0, max=2.0, id="CAS1", inventory_function=["LST1"])],
    )

    assert {
        "attribute": "inventoryFunction",
        "entityId": "CAS1",
        "operation": "add",
        "newValue": ["LST1"],
    } in operations


def test_build_cas_patch_operations_delete_removed_cas():
    """Test that a CAS present only in existing emits a delete operation."""
    operations = _build_cas_patch_operations(
        existing=[CasAmount(min=1.0, max=2.0, id="CAS1")],
        updated=[],
    )

    assert operations == [
        {
            "operation": "delete",
            "attribute": "casId",
            "oldValue": "CAS1",
        }
    ]


def test_build_cas_patch_operations_delete_never_includes_substance_id():
    """Test that removing a CAS with a substance_id never emits a substanceId op.

    Regression guard: substanceId is only removed implicitly, by deleting the
    whole CAS entry via casId, never as its own delete operation.
    """
    operations = _build_cas_patch_operations(
        existing=[CasAmount(min=1.0, max=2.0, id="CAS1", substance_id="SUB1")],
        updated=[],
    )

    assert operations == [
        {
            "operation": "delete",
            "attribute": "casId",
            "oldValue": "CAS1",
        }
    ]
    assert all(op["attribute"] != "substanceId" for op in operations)


def test_build_cas_patch_operations_update_existing_cas():
    """Test that a CAS present in both is diffed via the update path."""
    operations = _build_cas_patch_operations(
        existing=[CasAmount(min=1.0, max=2.0, id="CAS1")],
        updated=[CasAmount(min=1.5, max=2.0, id="CAS1")],
    )

    assert operations == [
        {
            "attribute": "min",
            "entityId": "CAS1",
            "operation": "update",
            "oldValue": 1.0,
            "newValue": 1.5,
        }
    ]


def test_build_cas_patch_operations_unchanged_cas_emits_no_operations():
    """Test that a CAS with identical existing and updated values emits nothing."""
    operations = _build_cas_patch_operations(
        existing=[CasAmount(min=1.0, max=2.0, id="CAS1")],
        updated=[CasAmount(min=1.0, max=2.0, id="CAS1")],
    )

    assert operations == []


def test_build_cas_patch_operations_raises_on_duplicate_updated_cas():
    """Test that duplicate CAS identifiers in updated raise before any diffing."""
    with pytest.raises(ValueError, match="duplicate CAS"):
        _build_cas_patch_operations(
            existing=[],
            updated=[
                CasAmount(min=1.0, max=2.0, id="CAS1"),
                CasAmount(min=3.0, max=4.0, id="CAS1"),
            ],
        )


# ---------------------------------------------------------------------------
# _build_bulk_create_item_payload
# ---------------------------------------------------------------------------


def test_build_bulk_create_item_payload_maps_supported_fields():
    """Test that the bulk payload carries every supported field in wire format."""
    item = InventoryItem(
        name="Titanium Dioxide",
        alias="TiO2",
        description="White pigment",
        security_class=SecurityClass.SHARED,
        category=InventoryCategory.RAW_MATERIALS,
        unit_category=InventoryUnitCategory.VOLUME,
        density=1.26,
        company=Company(id="COM1", name="Acme Chemicals"),
        tags=[Tag(id="TAG1", tag="pigment")],
        cas=[CasAmount(id="CAS1", min=0.5, max=1.0)],
        minimum=[InventoryMinimum(id="LOC1", minimum=10.0)],
        metadata={"articleNumber": "ART-1"},
    )

    assert _build_bulk_create_item_payload(item) == {
        "name": "Titanium Dioxide",
        "alias": "TiO2",
        "description": "White pigment",
        "class": "shared",
        "category": "RawMaterials",
        "unitCategory": "volume",
        "density": 1.26,
        "Company": {"id": "COM1"},
        "Tags": [{"id": "TAG1"}],
        "Cas": [{"id": "CAS1", "min": 0.5, "max": 1.0}],
        "Minimum": [{"id": "LOC1", "minimum": 10.0}],
        "Metadata": {"articleNumber": "ART-1"},
    }


def test_build_bulk_create_item_payload_omits_unset_fields():
    """Test that a minimal item emits only the keys bulk create requires."""
    item = InventoryItem(
        name="Nitrile Gloves",
        category=InventoryCategory.CONSUMABLES,
        company=Company(id="COM1", name="Acme Chemicals"),
    )

    assert _build_bulk_create_item_payload(item) == {
        "name": "Nitrile Gloves",
        "category": "Consumables",
        "unitCategory": "units",
        "Company": {"id": "COM1"},
    }


def test_build_bulk_create_item_payload_drops_formula_and_server_fields():
    """Test that ids, ACLs, and the formula parent are never sent to bulk create."""
    item = InventoryItem(
        id="INV1",
        name="A formula",
        category=InventoryCategory.FORMULAS,
        project_id="PRO1",
        company=Company(id="COM1", name="Acme Chemicals"),
    )

    payload = _build_bulk_create_item_payload(item)

    assert payload == {
        "name": "A formula",
        "category": "Formulas",
        "unitCategory": "mass",
        "Company": {"id": "COM1"},
    }


def test_build_bulk_create_item_payload_slims_cas_entries():
    """Test that CAS entries use the supported slim shape."""
    item = InventoryItem(
        name="Hydrochloric Acid",
        category=InventoryCategory.RAW_MATERIALS,
        company=Company(id="COM1", name="Acme Chemicals"),
        cas=[
            CasAmount(
                id="CAS1",
                min=0.3,
                max=0.6,
                target=0.45,
                cas_category="trade_secret",
                type="Notified C&L",
                classification_type="Notified C&L",
                substance_id="SUB1",
            ),
            CasAmount(id="CAS2", min=0.1, max=0.2),
        ],
    )

    assert _build_bulk_create_item_payload(item)["Cas"] == [
        {
            "id": "CAS1",
            "min": 0.3,
            "max": 0.6,
            "type": "Notified C&L",
            "classificationType": "Notified C&L",
        },
        {"id": "CAS2", "min": 0.1, "max": 0.2},
    ]


def test_build_bulk_create_item_payload_omits_empty_child_lists():
    """Test that empty tag, CAS, and minimum lists are not sent."""
    item = InventoryItem.model_construct(
        name="Sodium Chloride",
        category=InventoryCategory.RAW_MATERIALS,
        unit_category=InventoryUnitCategory.MASS,
        company=Company(id="COM1", name="Acme Chemicals"),
        tags=[],
        cas=[],
        minimum=[],
    )

    payload = _build_bulk_create_item_payload(item)

    assert "Tags" not in payload
    assert "Cas" not in payload
    assert "Minimum" not in payload


# ---------------------------------------------------------------------------
# _offset_bulk_result_indices
# ---------------------------------------------------------------------------


def test_offset_bulk_result_indices_shifts_indices_by_offset():
    """Test that result indices are shifted by the given offset."""
    entries = [{"index": 0, "id": "INVA1"}, {"index": 2, "message": "Failed"}]

    assert _offset_bulk_result_indices(entries, 300) == [
        {"index": 300, "id": "INVA1"},
        {"index": 302, "message": "Failed"},
    ]


def test_offset_bulk_result_indices_returns_copies():
    """Test that the input entries are not mutated."""
    entries = [{"index": 0, "id": "INVA1"}]

    shifted = _offset_bulk_result_indices(entries, 300)

    assert entries == [{"index": 0, "id": "INVA1"}]
    assert shifted[0] is not entries[0]


# ---------------------------------------------------------------------------
# _split_bulk_create_results
# ---------------------------------------------------------------------------


def test_split_bulk_create_results_separates_flagged_failures():
    """Test that failed entries are split from created records, order preserved."""
    results = [
        {"index": 0, "albertId": "INVA1"},
        {"index": 1, "name": "Bad", "message": "Failed", "failed": True},
        {"index": 2, "albertId": "INVA2"},
    ]

    created, failed = _split_bulk_create_results(results)

    assert created == [{"index": 0, "albertId": "INVA1"}, {"index": 2, "albertId": "INVA2"}]
    assert failed == [{"index": 1, "name": "Bad", "message": "Failed", "failed": True}]


def test_split_bulk_create_results_all_created():
    """Test that a fully successful result list yields no failures."""
    results = [{"index": 0, "albertId": "INVA1"}]

    assert _split_bulk_create_results(results) == (results, [])


def test_split_bulk_create_results_empty():
    """Test that an empty result list yields empty created and failed lists."""
    assert _split_bulk_create_results([]) == ([], [])


def test_split_bulk_create_results_unwraps_wrapped_all_created():
    """Test that a wrapped all-created result yields created entries and no failures."""
    results = {"CreatedItems": [{"index": 0, "albertId": "INVA1"}]}

    assert _split_bulk_create_results(results) == ([{"index": 0, "albertId": "INVA1"}], [])


def test_split_bulk_create_results_unwraps_wrapped_partial():
    """Test that a wrapped partial result yields its created and failed entries."""
    results = {
        "CreatedItems": [{"index": 0, "albertId": "INVA1"}],
        "FailedItems": [{"index": 1, "name": "Bad", "message": "Failed"}],
    }

    created, failed = _split_bulk_create_results(results)

    assert created == [{"index": 0, "albertId": "INVA1"}]
    assert failed == [{"index": 1, "name": "Bad", "message": "Failed"}]


# ---------------------------------------------------------------------------
# _warn_unclassified_cas
# ---------------------------------------------------------------------------


def test_warn_unclassified_cas_names_item_cas_and_missing_fields():
    """Test that an unclassified CAS entry warns with the item, CAS, and fields to set."""
    results = [
        {
            "albertId": "INVA1",
            "warnings": [
                {"label": "Cas", "casId": "CAS1", "fields": ["type", "classificationType"]}
            ],
        }
    ]

    with pytest.warns(UserWarning) as record:
        _warn_unclassified_cas(results)

    assert len(record) == 1
    assert str(record[0].message) == (
        "Some CAS entries were saved without a classification: "
        "item INVA1, CAS CAS1 (missing type and classification_type). "
        "Set type and classification_type on each CasAmount to the values "
        "on the chosen CAS record."
    )
    assert record[0].filename == __file__


def test_warn_unclassified_cas_lists_every_entry_in_one_warning():
    """Test that unclassified CAS entries across several items share one warning."""
    results = [
        {
            "albertId": "INVA1",
            "warnings": [{"label": "Cas", "casId": "CAS1", "fields": ["classificationType"]}],
        },
        {"albertId": "INVA2"},
        {
            "albertId": "INVA3",
            "warnings": [{"label": "Cas", "casId": "CAS3", "fields": ["type"]}],
        },
    ]

    with pytest.warns(UserWarning) as record:
        _warn_unclassified_cas(results)

    assert len(record) == 1
    assert str(record[0].message) == (
        "Some CAS entries were saved without a classification: "
        "item INVA1, CAS CAS1 (missing classification_type); "
        "item INVA3, CAS CAS3 (missing type). "
        "Set type and classification_type on each CasAmount to the values "
        "on the chosen CAS record."
    )


def test_warn_unclassified_cas_reads_item_id_from_id_key():
    """Test that an item identified by ``id`` instead of ``albertId`` is named."""
    results = [
        {
            "id": "INVA1",
            "warnings": [{"label": "Cas", "casId": "CAS1", "fields": ["type"]}],
        }
    ]

    with pytest.warns(UserWarning, match=r"item INVA1, CAS CAS1 \(missing type\)"):
        _warn_unclassified_cas(results)


@pytest.mark.parametrize(
    "results",
    [
        pytest.param([], id="no-results"),
        pytest.param([{"albertId": "INVA1"}], id="no-warnings-key"),
        pytest.param([{"albertId": "INVA1", "warnings": []}], id="empty-warnings"),
        pytest.param([{"albertId": "INVA1", "warnings": None}], id="null-warnings"),
    ],
)
def test_warn_unclassified_cas_silent_when_nothing_unclassified(results):
    """Test that no warning is raised when every CAS entry was saved with a classification."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")

        _warn_unclassified_cas(results)
