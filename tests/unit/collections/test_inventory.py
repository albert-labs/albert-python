"""Unit tests for InventoryCollection PATCH payload generation and parameter prep.

Allowed under the patch-builder exception in OPINIONS.md: these guard
non-obvious diff behavior in ``_generate_inventory_patch_payload`` (the
company/tags/cas/acls special cases and the formula-override normalization)
and pure parameter-mapping behavior in ``_prepare_parameters``, with no I/O to
fake. ``_apply_inventory_patch_payload`` batching and ``get_by_ids`` handling of
missing IDs are covered with ``responses`` since they only assert on the requests
the SDK sends and how it reacts to errors.
"""

import json
import warnings
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from albert.collections.inventory import InventoryCollection
from albert.core.shared.models.base import EntityLink
from albert.exceptions import AlbertHTTPError, AlbertPartialError
from albert.resources.acls import ACL, AccessControlLevel
from albert.resources.cas import Cas
from albert.resources.companies import Company
from albert.resources.inventory import (
    CasAmount,
    InventoryCategory,
    InventoryItem,
    InventoryMinimum,
)
from albert.resources.locations import Location
from albert.resources.storage_locations import StorageLocationFilter
from albert.resources.tags import Tag
from albert.resources.users import User
from tests.unit.conftest import UNIT_BASE_URL


def _item(**kwargs) -> InventoryItem:
    defaults = {"id": "INVA1", "category": InventoryCategory.RAW_MATERIALS}
    defaults.update(kwargs)
    return InventoryItem(**defaults)


def _collection(offline_session) -> InventoryCollection:
    return InventoryCollection(session=offline_session)


# --- symbols cannot be updated ---


def test_changed_symbols_warn(offline_session) -> None:
    """Test that changing symbols warns instead of being dropped silently."""
    existing = _item(symbols=[{"id": "SYM1"}])
    updated = _item(symbols=[{"id": "SYM2"}])

    with pytest.warns(UserWarning, match="symbols"):
        payload = _collection(offline_session)._generate_inventory_patch_payload(
            existing=existing, updated=updated
        )

    assert payload["data"] == []


def test_unchanged_symbols_in_any_order_emit_no_op(offline_session) -> None:
    """Test that symbols carried along unchanged, in any order, do not warn."""
    existing = _item(symbols=[{"id": "SYM1"}, {"id": "SYM2"}])
    updated = _item(symbols=[{"id": "SYM2"}, {"id": "SYM1"}])

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        payload = _collection(offline_session)._generate_inventory_patch_payload(
            existing=existing, updated=updated
        )

    assert payload["data"] == []


# --- calculated properties are read-only ---


def test_changed_calculated_properties_emit_no_op(offline_session) -> None:
    """Test that calculated property values are never patched, even when set and changed."""
    existing = _item(calculated_properties={"ATR1": {"value": 1.0}})
    updated = _item(calculated_properties={"ATR1": {"value": 2.0}, "ATR2": {"value": 3.0}})

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


# --- base scalar attributes pass through _generate_patch_payload unmodified ---


def test_unset_scalar_attribute_emits_no_op(offline_session) -> None:
    """Test that a scalar attribute the caller never set produces no patch operation."""
    existing = _item(alias="Old Alias")
    updated = _item()  # alias never set

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_explicit_none_scalar_attribute_emits_delete(offline_session) -> None:
    """Test that explicitly clearing a scalar attribute emits a delete op."""
    existing = _item(alias="Old Alias")
    updated = _item(alias=None)

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {"attribute": "alias", "operation": "delete", "oldValue": "Old Alias"}
    ]


def test_changed_scalar_attribute_emits_update(offline_session) -> None:
    """Test that a changed scalar attribute emits an update op with the old value."""
    existing = _item(description="old desc")
    updated = _item(description="new desc")

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "description",
            "operation": "update",
            "oldValue": "old desc",
            "newValue": "new desc",
        }
    ]


def test_unchanged_scalar_attribute_emits_no_op(offline_session) -> None:
    """Test that an unchanged scalar attribute emits no patch operation."""
    existing = _item(description="same")
    updated = _item(description="same")

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


# --- per-location minimums ---


def test_unset_minimum_emits_no_op(offline_session) -> None:
    """Test that an unset minimum leaves existing location values untouched."""
    existing = _item(minimum=[InventoryMinimum(id="LOC1", minimum=10)])
    updated = _item()

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_added_minimum_emits_add(offline_session) -> None:
    """Test that a new location minimum emits an add operation."""
    existing = _item(minimum=[])
    updated = _item(minimum=[InventoryMinimum(id="LOC1", minimum=10)])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "minimum",
            "entityId": "LOC1",
            "operation": "add",
            "newValue": "10.0",
        }
    ]


def test_changed_minimum_emits_update(offline_session) -> None:
    """Test that a changed location minimum emits an update with both values."""
    existing = _item(minimum=[InventoryMinimum(id="LOC1", minimum=10)])
    updated = _item(minimum=[InventoryMinimum(id="LOC1", minimum=15)])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "minimum",
            "entityId": "LOC1",
            "operation": "update",
            "oldValue": "10.0",
            "newValue": "15.0",
        }
    ]


def test_removed_minimum_emits_delete(offline_session) -> None:
    """Test that removing one location minimum leaves the other locations unchanged."""
    existing = _item(
        minimum=[
            InventoryMinimum(id="LOC1", minimum=10),
            InventoryMinimum(id="LOC2", minimum=20),
        ]
    )
    updated = _item(minimum=[InventoryMinimum(id="LOC2", minimum=20)])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [{"attribute": "minimum", "entityId": "LOC1", "operation": "delete"}]


@pytest.mark.parametrize("updated_minimum", [None, []], ids=["none", "empty-list"])
def test_explicitly_empty_minimum_deletes_all_locations(offline_session, updated_minimum) -> None:
    """Test that explicitly clearing minimums deletes every existing location."""
    existing = _item(
        minimum=[
            InventoryMinimum(id="LOC1", minimum=10),
            InventoryMinimum(id="LOC2", minimum=20),
        ]
    )
    updated = _item(minimum=updated_minimum)

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {"attribute": "minimum", "entityId": "LOC1", "operation": "delete"},
        {"attribute": "minimum", "entityId": "LOC2", "operation": "delete"},
    ]


def test_unchanged_minimum_emits_no_op(offline_session) -> None:
    """Test that unchanged location minimums emit no operations."""
    existing = _item(minimum=[InventoryMinimum(id="LOC1", minimum=10)])
    updated = _item(minimum=[InventoryMinimum(id="LOC1", minimum=10)])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_partial_metadata_none_deletes_only_explicit_key(offline_session) -> None:
    """Test that clearing one metadata key preserves every omitted key."""
    existing = _item(
        metadata={
            "agw_comment": "old comment",
            "sap_no": "SAP-123",
            "CMR_Flag_List": "flag",
            "sap_characteristic_data": "characteristics",
        }
    )
    updated = _item(metadata={"agw_comment": None})

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "Metadata.agw_comment",
            "operation": "delete",
            "oldValue": "old comment",
        }
    ]


@pytest.mark.parametrize(
    ("updated_metadata", "expected"),
    [
        pytest.param(
            {"sap_no": "SAP-456"},
            [
                {
                    "attribute": "Metadata.sap_no",
                    "operation": "update",
                    "oldValue": "SAP-123",
                    "newValue": "SAP-456",
                }
            ],
            id="changed",
        ),
        pytest.param(
            {"new_field": "new value"},
            [{"attribute": "Metadata.new_field", "operation": "add", "newValue": "new value"}],
            id="added",
        ),
        pytest.param({"sap_no": "SAP-123"}, [], id="unchanged"),
        pytest.param(
            {"list_field": []},
            [
                {
                    "attribute": "Metadata.list_field",
                    "operation": "delete",
                    "oldValue": ["LST1", "LST2"],
                }
            ],
            id="empty-list",
        ),
    ],
)
def test_partial_metadata_changes_preserve_omitted_keys(
    offline_session, updated_metadata, expected
) -> None:
    """Test that partial metadata changes preserve every omitted key."""
    existing = _item(
        metadata={
            "sap_no": "SAP-123",
            "other_field": "keep",
            "list_field": [EntityLink(id="LST1"), EntityLink(id="LST2")],
        }
    )
    updated = _item(metadata=updated_metadata)

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == expected


@pytest.mark.parametrize(
    "metadata",
    [pytest.param(None, id="none"), pytest.param({}, id="empty-dict")],
)
def test_explicitly_empty_metadata_clears_all_existing_keys(offline_session, metadata) -> None:
    """Test that explicitly empty metadata clears every existing key."""
    existing = _item(metadata={"first": "one", "second": "two"})
    updated = _item(metadata=metadata)

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {"attribute": "Metadata.first", "operation": "delete", "oldValue": "one"},
        {"attribute": "Metadata.second", "operation": "delete", "oldValue": "two"},
    ]


def test_unset_metadata_emits_no_op(offline_session) -> None:
    """Test that an unset metadata field produces no patch operation."""
    existing = _item(metadata={"field": "value"})
    updated = _item()

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


# --- is_formula_override normalization (FORMULAS category only) ---


def test_is_formula_override_normalization_skipped_for_non_formula_category(
    offline_session,
) -> None:
    """Test that non-FORMULAS items get the plain add op, with no normalization applied."""
    existing = _item(category=InventoryCategory.RAW_MATERIALS)
    updated = _item(category=InventoryCategory.RAW_MATERIALS, is_formula_override=True)

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {"attribute": "isFormulaOverride", "operation": "add", "newValue": True}
    ]


def test_is_formula_override_true_on_formula_becomes_update_from_false(offline_session) -> None:
    """Test that first-time True on a formula is normalized from add to update(False->True)."""
    existing = _item(id="INVF1", category=InventoryCategory.FORMULAS, project_id="PRO1")
    updated = _item(
        id="INVF1",
        category=InventoryCategory.FORMULAS,
        project_id="PRO1",
        is_formula_override=True,
    )

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "isFormulaOverride",
            "operation": "update",
            "oldValue": False,
            "newValue": True,
        }
    ]


def test_is_formula_override_false_on_formula_drops_the_add_op(offline_session) -> None:
    """Test that first-time False on a formula is dropped entirely (implicit default)."""
    existing = _item(id="INVF1", category=InventoryCategory.FORMULAS, project_id="PRO1")
    updated = _item(
        id="INVF1",
        category=InventoryCategory.FORMULAS,
        project_id="PRO1",
        is_formula_override=False,
    )

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_is_formula_override_changed_update_op_passes_through_unmodified(offline_session) -> None:
    """Test that an update op (not add) on is_formula_override is left untouched."""
    existing = _item(
        id="INVF1",
        category=InventoryCategory.FORMULAS,
        project_id="PRO1",
        is_formula_override=True,
    )
    updated = _item(
        id="INVF1",
        category=InventoryCategory.FORMULAS,
        project_id="PRO1",
        is_formula_override=False,
    )

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "isFormulaOverride",
            "operation": "update",
            "oldValue": True,
            "newValue": False,
        }
    ]


def test_is_formula_override_unset_on_formula_skips_normalization(offline_session) -> None:
    """Test that an unset is_formula_override on a formula item emits no patch operation."""
    existing = _item(id="INVF1", category=InventoryCategory.FORMULAS, project_id="PRO1")
    updated = _item(id="INVF1", category=InventoryCategory.FORMULAS, project_id="PRO1")

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_is_formula_override_unchanged_on_formula_finds_no_entry_to_normalize(
    offline_session,
) -> None:
    """Test that setting is_formula_override to its existing value normalizes a no-op patch.

    Normalization still runs (is_formula_override is not None), but the base diff
    produced no ``isFormulaOverride`` entry to rewrite, so it falls through untouched.
    """
    existing = _item(
        id="INVF1",
        category=InventoryCategory.FORMULAS,
        project_id="PRO1",
        is_formula_override=True,
    )
    updated = _item(
        id="INVF1",
        category=InventoryCategory.FORMULAS,
        project_id="PRO1",
        is_formula_override=True,
    )

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_is_formula_override_normalization_skips_unrelated_changes(offline_session) -> None:
    """Test that normalization only rewrites the isFormulaOverride entry, leaving others intact."""
    existing = _item(
        id="INVF1", category=InventoryCategory.FORMULAS, project_id="PRO1", description="old"
    )
    updated = _item(
        id="INVF1",
        category=InventoryCategory.FORMULAS,
        project_id="PRO1",
        description="new",
        is_formula_override=True,
    )

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    by_attribute = {op["attribute"]: op for op in payload["data"]}
    assert by_attribute["description"] == {
        "attribute": "description",
        "operation": "update",
        "oldValue": "old",
        "newValue": "new",
    }
    assert by_attribute["isFormulaOverride"] == {
        "attribute": "isFormulaOverride",
        "operation": "update",
        "oldValue": False,
        "newValue": True,
    }


# --- company special case ---


def test_company_unset_emits_no_op(offline_session) -> None:
    """Test that an unset company produces no patch operation."""
    existing = _item(company=Company(id="COM1", name="Acme"))
    updated = _item()  # company never set

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_company_added_emits_add_with_bare_id(offline_session) -> None:
    """Test that assigning a company for the first time emits an add op with a bare id."""
    existing = _item()  # company unset -> None
    updated = _item(company=Company(id="COM1", name="Acme"))

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [{"operation": "add", "attribute": "companyId", "newValue": "COM1"}]


def test_company_cleared_emits_delete_with_entity_id(offline_session) -> None:
    """Test that clearing company emits a delete op keyed by entityId (not oldValue)."""
    existing = _item(company=Company(id="COM1", name="Acme"))
    updated = _item(company=None)

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {"operation": "delete", "attribute": "companyId", "entityId": "COM1"}
    ]


def test_company_changed_emits_update_with_bare_ids(offline_session) -> None:
    """Test that changing company emits an update op with bare old/new ids and the new name."""
    existing = _item(company=Company(id="COM1", name="Acme"))
    updated = _item(company=Company(id="COM2", name="Beta"))

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "operation": "update",
            "attribute": "companyId",
            "oldValue": "COM1",
            "newValue": "COM2",
            "name": "Beta",
        }
    ]


def test_company_changed_without_name_emits_update_without_name(offline_session) -> None:
    """Test that a nameless new company emits an update op without a name key."""
    existing = _item(company=Company(id="COM1", name="Acme"))
    updated = _item(company=Company.model_construct(id="COM2"))

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "operation": "update",
            "attribute": "companyId",
            "oldValue": "COM1",
            "newValue": "COM2",
        }
    ]


def test_company_unchanged_emits_no_op(offline_session) -> None:
    """Test that assigning the same company (same id) emits no patch operation."""
    existing = _item(company=Company(id="COM1", name="Acme"))
    updated = _item(company=Company(id="COM1", name="Acme"))

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_company_explicit_none_with_no_existing_company_emits_no_op(offline_session) -> None:
    """Test that clearing company when none was ever set emits no patch operation."""
    existing = _item()  # company never set -> None
    updated = _item(company=None)

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


# --- tags special case ---


def test_tags_unset_emits_no_op(offline_session) -> None:
    """Test that unset tags produce no patch operation."""
    existing = _item(tags=[Tag(id="TAG1", tag="alpha")])
    updated = _item()  # tags never set

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_tags_cleared_to_none_deletes_each_existing_tag(offline_session) -> None:
    """Test that clearing tags to None deletes every existing tag by id."""
    existing = _item(
        tags=[Tag(id="TAG1", tag="alpha"), Tag(id="TAG2", tag="beta")],
    )
    updated = _item(tags=None)

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert {op["oldValue"] for op in payload["data"]} == {"TAG1", "TAG2"}
    assert all(
        op["operation"] == "delete" and op["attribute"] == "tagId" for op in payload["data"]
    )


def test_tags_added_from_empty_uses_entity_id_shape(offline_session) -> None:
    """Test that adding tags to a previously tag-less item wraps each op with entityId."""
    existing = _item(tags=[])
    updated = _item(tags=[Tag(id="TAG1", tag="alpha")])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "operation": "add",
            "attribute": "tagId",
            "newValue": "TAG1",
            "entityId": "TAG1",
        }
    ]


def test_tags_added_from_empty_deduplicates_by_id(offline_session) -> None:
    """Test that a duplicate tag ID in the new list emits only one add op."""
    existing = _item(tags=[])
    updated = _item(
        tags=[
            Tag(id="TAG1", tag="alpha"),
            Tag(id="TAG1", tag="alpha"),
            Tag(id="TAG2", tag="beta"),
        ]
    )

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {"operation": "add", "attribute": "tagId", "newValue": "TAG1", "entityId": "TAG1"},
        {"operation": "add", "attribute": "tagId", "newValue": "TAG2", "entityId": "TAG2"},
    ]


def test_tags_mixed_add_and_delete_uses_bare_id_shape(offline_session) -> None:
    """Test a mixed tag diff (existing non-empty) emits per-id add/delete without entityId."""
    existing = _item(tags=[Tag(id="TAG1", tag="alpha"), Tag(id="TAG2", tag="beta")])
    updated = _item(tags=[Tag(id="TAG1", tag="alpha"), Tag(id="TAG3", tag="gamma")])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    add_ops = [op for op in payload["data"] if op["operation"] == "add"]
    del_ops = [op for op in payload["data"] if op["operation"] == "delete"]
    assert add_ops == [{"operation": "add", "attribute": "tagId", "newValue": "TAG3"}]
    assert del_ops == [{"operation": "delete", "attribute": "tagId", "oldValue": "TAG2"}]


def test_tags_unchanged_emits_no_op(offline_session) -> None:
    """Test that an unchanged tag list emits no patch operation."""
    existing = _item(tags=[Tag(id="TAG1", tag="alpha")])
    updated = _item(tags=[Tag(id="TAG1", tag="alpha")])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


# --- cas special case (delegated to _build_cas_patch_operations; wiring only) ---


def test_cas_unset_emits_no_op(offline_session) -> None:
    """Test that unset cas amounts produce no patch operation."""
    existing = _item(cas=[CasAmount(id="CAS1", min=1.0, max=2.0)])
    updated = _item()  # cas never set

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_cas_new_entry_emits_add_operation(offline_session) -> None:
    """Test that adding a new CAS entry wires through to a casId add op."""
    existing = _item(cas=[])
    updated = _item(cas=[CasAmount(id="CAS1", min=1.0, max=2.0)])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {"operation": "add", "attribute": "casId", "newValue": "CAS1", "min": 1.0, "max": 2.0}
    ]


def test_cas_removed_entry_emits_delete_operation(offline_session) -> None:
    """Test that removing a CAS entry wires through to a casId delete op."""
    existing = _item(cas=[CasAmount(id="CAS1", min=1.0, max=2.0)])
    updated = _item(cas=[])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [{"operation": "delete", "attribute": "casId", "oldValue": "CAS1"}]


def test_cas_changed_min_emits_scalar_update_operation(offline_session) -> None:
    """Test that changing an existing CAS entry's min wires through to a scalar update op."""
    existing = _item(cas=[CasAmount(id="CAS1", min=1.0, max=2.0)])
    updated = _item(cas=[CasAmount(id="CAS1", min=1.5, max=2.0)])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "min",
            "entityId": "CAS1",
            "operation": "update",
            "oldValue": 1.0,
            "newValue": 1.5,
        }
    ]


# --- acls special case ---


def test_acls_unset_emits_no_op(offline_session) -> None:
    """Test that unset acls produce no patch operation."""
    existing = _item(acls=[ACL(id="USR1", fgc=AccessControlLevel.INVENTORY_VIEWER)])
    updated = _item()  # acls never set

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


def test_acls_added_from_empty_emits_single_add_op(offline_session) -> None:
    """Test that assigning acls from empty emits one add op with the full dumped entries."""
    existing = _item(acls=[])
    updated = _item(acls=[ACL(id="USR1", fgc=AccessControlLevel.INVENTORY_VIEWER)])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "ACL",
            "operation": "add",
            "newValue": [{"id": "USR1", "fgc": "InventoryViewer"}],
        }
    ]


def test_acls_cleared_emits_single_delete_op(offline_session) -> None:
    """Test that clearing acls emits one delete op with the full dumped entries."""
    existing = _item(acls=[ACL(id="USR1", fgc=AccessControlLevel.INVENTORY_VIEWER)])
    updated = _item(acls=[])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "ACL",
            "operation": "delete",
            "oldValue": [{"id": "USR1", "fgc": "InventoryViewer"}],
        }
    ]


def test_acls_fgc_changed_emits_per_id_update(offline_session) -> None:
    """Test that changing an existing acl entry's fgc emits a per-id fgc update op."""
    existing = _item(acls=[ACL(id="USR1", fgc=AccessControlLevel.INVENTORY_VIEWER)])
    updated = _item(acls=[ACL(id="USR1", fgc=AccessControlLevel.INVENTORY_OWNER)])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == [
        {
            "attribute": "fgc",
            "id": "USR1",
            "operation": "update",
            "oldValue": "InventoryViewer",
            "newValue": "InventoryOwner",
        }
    ]


def test_acls_unchanged_emits_no_op(offline_session) -> None:
    """Test that identical acl entries emit no patch operation."""
    existing = _item(acls=[ACL(id="USR1", fgc=AccessControlLevel.INVENTORY_VIEWER)])
    updated = _item(acls=[ACL(id="USR1", fgc=AccessControlLevel.INVENTORY_VIEWER)])

    payload = _collection(offline_session)._generate_inventory_patch_payload(
        existing=existing, updated=updated
    )

    assert payload["data"] == []


# --- _prepare_parameters ---


def test_prepare_parameters_defaults_are_all_none(offline_session) -> None:
    """Test that calling with no filters returns every param key set to None."""
    params = _collection(offline_session)._prepare_parameters()

    expected_keys = {
        "text",
        "order",
        "sortBy",
        "category",
        "tags",
        "manufacturer",
        "cas",
        "location",
        "storageLocation",
        "lotOwner",
        "createdBy",
        "sheetId",
        "projectId",
        "offset",
        "fromCreatedAt",
        "toCreatedAt",
        "updatedBy",
        "fromUpdatedAt",
        "toUpdatedAt",
        "albertId",
        "attributeId",
        "casSmile",
        "collaboratorPopUp",
        "containsField",
        "containsText",
        "createdById",
        "details",
        "dropDownText",
        "dropDownTextProp",
        "dupDetection",
        "facetField",
        "facetText",
        "fromExpirationDate",
        "fromLotCreatedAt",
        "fromOnHand",
        "gsloGroup",
        "idh",
        "isPopUp",
        "lotCreatedBy",
        "materialCategory",
        "packSize",
        "pictogramName",
        "result",
        "rsn",
        "sourceField",
        "status",
        "subCategory",
        "synthesisProductCreated",
        "toExpirationDate",
        "toLotCreatedAt",
        "toOnHand",
    }

    assert set(params) == expected_keys
    assert params == dict.fromkeys(expected_keys)


def test_prepare_parameters_wraps_single_instances_into_lists(offline_session) -> None:
    """Test that a single cas/category/company/location/storage_location/lot_owner is wrapped."""
    params = _collection(offline_session)._prepare_parameters(
        cas=Cas(number="7727-37-9"),
        category=InventoryCategory.RAW_MATERIALS,
        company=Company(name="Acme"),
        location=Location(name="Boston Lab", latitude=0, longitude=0, address="1 Main St"),
        storage_location=StorageLocationFilter(name="Freezer A"),
        lot_owner=User(name="Jane Doe", id="USR1"),
    )

    assert params["cas"] == ["7727-37-9"]
    assert params["category"] == [InventoryCategory.RAW_MATERIALS]
    assert params["manufacturer"] == ["Acme"]
    assert params["location"] == ["Boston Lab"]
    assert params["storageLocation"] == ["Freezer A"]
    assert params["lotOwner"] == ["Jane Doe"]


def test_prepare_parameters_resolves_created_by_user_objects(offline_session) -> None:
    """Test that created_by resolves User objects to their name, falling back to id."""
    params = _collection(offline_session)._prepare_parameters(
        created_by=[
            User(name="Jane Doe", id="USR2"),
            User.model_construct(id="USR3", name=None),
        ],
    )

    assert params["createdBy"] == ["Jane Doe", "USR3"]


def test_prepare_parameters_resolves_created_by_strings(offline_session) -> None:
    """Test that a list of created_by strings passes through as-is."""
    params = _collection(offline_session)._prepare_parameters(created_by=["USR1", "USR2"])

    assert params["createdBy"] == ["USR1", "USR2"]


def test_prepare_parameters_filters_empty_string_created_by(offline_session) -> None:
    """Test that an empty-string created_by entry is dropped, not passed through as ''."""
    params = _collection(offline_session)._prepare_parameters(created_by=["", "USR1"])

    assert params["createdBy"] == ["USR1"]


def test_prepare_parameters_created_by_all_empty_returns_none(offline_session) -> None:
    """Test that created_by resolving to no usable values returns None, not an empty list."""
    params = _collection(offline_session)._prepare_parameters(created_by=[""])

    assert params["createdBy"] is None


def test_prepare_parameters_lot_created_by_drops_unnamed_userless_entries(offline_session) -> None:
    """Test that a User with neither name nor id is dropped, and others are kept."""
    params = _collection(offline_session)._prepare_parameters(
        lot_created_by=[
            User.model_construct(id=None, name=None),
            User(name="Jane Doe", id="USR2"),
        ],
    )

    assert params["lotCreatedBy"] == ["Jane Doe"]


def test_prepare_parameters_wraps_single_string_list_filters(offline_session) -> None:
    """Test that a bare string filter is wrapped into a single-item list via ensure_list."""
    params = _collection(offline_session)._prepare_parameters(albert_id="INVA1")

    assert params["albertId"] == ["INVA1"]


def test_prepare_parameters_leaves_list_filters_untouched(offline_session) -> None:
    """Test that a list filter is passed through unwrapped."""
    params = _collection(offline_session)._prepare_parameters(albert_id=["INVA1", "INVA2"])

    assert params["albertId"] == ["INVA1", "INVA2"]


# --- search pagination ---


@responses.activate
def test_search_match_all_conditions_follows_search_after_cursor(offline_session) -> None:
    """Test that match_all_conditions searches send searchAfter and follow the cursor."""
    pages = [
        {
            "Items": [{"albertId": "INVA1", "category": "RawMaterials", "unit": "mass"}],
            "nextSearchAfter": ["2026-01-02", "INVA1"],
            "prevSearchAfter": None,
        },
        {
            "Items": [{"albertId": "INVA2", "category": "Consumables", "unit": "volume"}],
            "nextSearchAfter": None,
            "prevSearchAfter": ["2026-01-02", "INVA1"],
        },
    ]
    served = []

    def serve_page(request):
        served.append(request)
        return 200, {}, json.dumps(pages[len(served) - 1])

    responses.add_callback(
        responses.GET, f"{UNIT_BASE_URL}/api/v3/inventories/llmsearch", callback=serve_page
    )

    results = list(_collection(offline_session).search(match_all_conditions=True))

    assert [r.id for r in results] == ["INVA1", "INVA2"]
    queries = [parse_qs(urlparse(call.request.url).query) for call in responses.calls]
    assert [q["searchAfter"] for q in queries] == [["[]"], [json.dumps(["2026-01-02", "INVA1"])]]
    assert all("offset" not in q for q in queries)


# --- _apply_inventory_patch_payload batching ---


@responses.activate
def test_apply_batches_metadata_changes_into_one_trailing_request(offline_session) -> None:
    """Test that Metadata.* changes are batched into a single trailing PATCH request."""
    url = "/api/v3/inventories/INVA1"
    responses.patch(f"{UNIT_BASE_URL}{url}", json={})

    patch_payload = {
        "data": [
            {"attribute": "alias", "operation": "update", "oldValue": "a", "newValue": "b"},
            {"attribute": "Metadata.field1", "operation": "add", "newValue": "x"},
            {"attribute": "description", "operation": "add", "newValue": "d"},
            {"attribute": "Metadata.field2", "operation": "add", "newValue": "y"},
        ]
    }

    _collection(offline_session)._apply_inventory_patch_payload(
        url=url, patch_payload=patch_payload
    )

    assert len(responses.calls) == 3
    import json as _json

    bodies = [_json.loads(c.request.body) for c in responses.calls]
    assert bodies[0] == {"data": [patch_payload["data"][0]]}
    assert bodies[1] == {"data": [patch_payload["data"][2]]}
    assert bodies[2] == {"data": [patch_payload["data"][1], patch_payload["data"][3]]}


@responses.activate
def test_apply_sends_no_trailing_batch_when_no_metadata_changes(offline_session) -> None:
    """Test that no extra request is sent when there are no Metadata.* changes."""
    url = "/api/v3/inventories/INVA1"
    responses.patch(f"{UNIT_BASE_URL}{url}", json={})

    patch_payload = {
        "data": [
            {"attribute": "alias", "operation": "update", "oldValue": "a", "newValue": "b"},
            {"attribute": "description", "operation": "add", "newValue": "d"},
        ]
    }

    _collection(offline_session)._apply_inventory_patch_payload(
        url=url, patch_payload=patch_payload
    )

    assert len(responses.calls) == 2


@responses.activate
def test_apply_sends_single_batch_when_only_metadata_changes(offline_session) -> None:
    """Test that an all-metadata patch payload is sent as a single batched request."""
    url = "/api/v3/inventories/INVA1"
    responses.patch(f"{UNIT_BASE_URL}{url}", json={})

    patch_payload = {
        "data": [
            {"attribute": "Metadata.field1", "operation": "add", "newValue": "x"},
            {"attribute": "Metadata.field2", "operation": "add", "newValue": "y"},
        ]
    }

    _collection(offline_session)._apply_inventory_patch_payload(
        url=url, patch_payload=patch_payload
    )

    assert len(responses.calls) == 1
    import json as _json

    assert _json.loads(responses.calls[0].request.body) == patch_payload


@responses.activate
def test_apply_sends_nothing_when_no_changes(offline_session) -> None:
    """Test that an empty patch payload sends no requests at all."""
    url = "/api/v3/inventories/INVA1"

    _collection(offline_session)._apply_inventory_patch_payload(
        url=url, patch_payload={"data": []}
    )

    assert len(responses.calls) == 0


# --- _apply_inventory_patch_payloads bulk batching ---


@responses.activate
def test_apply_many_routes_tag_and_company_ops_to_bulk_endpoint(offline_session) -> None:
    """Test that tag and company changes go to the bulk route after per-item changes."""
    responses.patch(f"{UNIT_BASE_URL}/api/v3/inventories", json={})
    responses.patch(f"{UNIT_BASE_URL}/api/v3/inventories/INVA1", json={})

    patch_payloads = [
        (
            "INVA1",
            {
                "data": [
                    {
                        "attribute": "alias",
                        "operation": "update",
                        "oldValue": "a",
                        "newValue": "b",
                    },
                    {"operation": "add", "attribute": "tagId", "newValue": "TAG1"},
                    {"operation": "delete", "attribute": "tagId", "oldValue": "TAG2"},
                    {
                        "operation": "update",
                        "attribute": "companyId",
                        "oldValue": "COM1",
                        "newValue": "COM2",
                        "name": "Beta",
                    },
                ]
            },
        )
    ]

    _collection(offline_session)._apply_inventory_patch_payloads(patch_payloads=patch_payloads)

    assert len(responses.calls) == 2
    per_item_call, bulk_call = responses.calls
    assert per_item_call.request.url == f"{UNIT_BASE_URL}/api/v3/inventories/INVA1"
    assert json.loads(per_item_call.request.body) == {"data": [patch_payloads[0][1]["data"][0]]}
    assert bulk_call.request.url == f"{UNIT_BASE_URL}/api/v3/inventories"
    assert json.loads(bulk_call.request.body) == [
        {
            "id": "INVA1",
            "data": [
                {"operation": "add", "attribute": "tagId", "newValue": [{"id": "TAG1"}]},
                {"operation": "delete", "attribute": "tagId", "oldValue": [{"id": "TAG2"}]},
                {
                    "operation": "update",
                    "attribute": "companyId",
                    "oldValue": "COM1",
                    "newValue": "COM2",
                    "name": "Beta",
                },
            ],
        }
    ]


@responses.activate
def test_apply_many_merges_bulk_ops_for_duplicate_ids(offline_session) -> None:
    """Test that two payloads for one item merge into a single bulk entry."""
    responses.patch(f"{UNIT_BASE_URL}/api/v3/inventories", json={})

    patch_payloads = [
        ("INVA1", {"data": [{"operation": "add", "attribute": "tagId", "newValue": "TAG1"}]}),
        ("INVA1", {"data": [{"operation": "add", "attribute": "tagId", "newValue": "TAG2"}]}),
    ]

    _collection(offline_session)._apply_inventory_patch_payloads(patch_payloads=patch_payloads)

    assert len(responses.calls) == 1
    assert json.loads(responses.calls[0].request.body) == [
        {
            "id": "INVA1",
            "data": [
                {"operation": "add", "attribute": "tagId", "newValue": [{"id": "TAG1"}]},
                {"operation": "add", "attribute": "tagId", "newValue": [{"id": "TAG2"}]},
            ],
        }
    ]


@responses.activate
def test_apply_many_chunks_bulk_entries_at_300(offline_session) -> None:
    """Test that bulk entries are sent in chunks of at most 300 items."""
    responses.patch(f"{UNIT_BASE_URL}/api/v3/inventories", json={})

    patch_payloads = [
        (f"INVA{i}", {"data": [{"operation": "add", "attribute": "tagId", "newValue": "TAG1"}]})
        for i in range(301)
    ]

    _collection(offline_session)._apply_inventory_patch_payloads(patch_payloads=patch_payloads)

    assert len(responses.calls) == 2
    assert len(json.loads(responses.calls[0].request.body)) == 300
    assert len(json.loads(responses.calls[1].request.body)) == 1


@responses.activate
def test_apply_many_raises_on_partial_success(offline_session) -> None:
    """Test that a partial success with failed items raises AlbertPartialError."""
    responses.patch(
        f"{UNIT_BASE_URL}/api/v3/inventories",
        status=206,
        json={"FailedItems": [{"id": "INVA1", "message": "boom"}], "CreatedItems": []},
    )

    patch_payloads = [
        ("INVA1", {"data": [{"operation": "add", "attribute": "tagId", "newValue": "TAG1"}]})
    ]

    with pytest.raises(AlbertPartialError, match="partially succeeded"):
        _collection(offline_session)._apply_inventory_patch_payloads(patch_payloads=patch_payloads)


@responses.activate
def test_apply_many_ignores_206_without_failed_items(offline_session) -> None:
    """Test that a partial-success status with no failed items does not raise."""
    responses.patch(
        f"{UNIT_BASE_URL}/api/v3/inventories",
        status=206,
        json={"FailedItems": [], "CreatedItems": [{"id": "INVA1"}]},
    )

    patch_payloads = [
        ("INVA1", {"data": [{"operation": "add", "attribute": "tagId", "newValue": "TAG1"}]})
    ]

    _collection(offline_session)._apply_inventory_patch_payloads(patch_payloads=patch_payloads)

    assert len(responses.calls) == 1


# --- _dedup_applies_to ---


def test_dedup_applies_to_formula_is_false() -> None:
    """Test that duplicate matching is skipped for Formulas."""
    assert InventoryCollection._dedup_applies_to(category=InventoryCategory.FORMULAS) is False


@pytest.mark.parametrize(
    "category",
    [InventoryCategory.RAW_MATERIALS, InventoryCategory.CONSUMABLES, InventoryCategory.EQUIPMENT],
)
def test_dedup_applies_to_non_formula_categories(category: InventoryCategory) -> None:
    """Test that duplicate matching applies to non-Formula categories."""
    assert InventoryCollection._dedup_applies_to(category=category) is True


_IDS_URL = f"{UNIT_BASE_URL}/api/v3/inventories/ids"
_NOT_FOUND = {"errors": [{"msg": "No Record Found"}]}


def _ids_item(item_id: str) -> dict:
    return {"albertId": item_id, "name": item_id, "category": "RawMaterials"}


@responses.activate
def test_get_by_ids_empty_minimum_is_not_marked_as_set(offline_session) -> None:
    """Test that an empty bulk minimum does not become an explicit clear operation."""
    item = {**_ids_item("INVA1"), "Minimum": []}
    responses.get(_IDS_URL, json={"Items": [item]})

    result = InventoryCollection(session=offline_session).get_by_ids(ids=["INVA1"])

    assert result[0].minimum is None
    assert "minimum" not in result[0].model_fields_set


@responses.activate
def test_get_by_ids_deserializes_populated_minimum(offline_session) -> None:
    """Test that populated bulk minimums are preserved when available."""
    item = {**_ids_item("INVA1"), "Minimum": [{"id": "LOC1", "minimum": 10}]}
    responses.get(_IDS_URL, json={"Items": [item]})

    result = InventoryCollection(session=offline_session).get_by_ids(ids=["INVA1"])

    assert result[0].minimum == [InventoryMinimum(id="LOC1", minimum=10)]


@responses.activate
def test_get_by_ids_omits_batch_where_every_id_is_missing(offline_session) -> None:
    """Test that a batch of only missing IDs is omitted instead of raising."""
    found = [_ids_item(f"INVA{i}") for i in range(300)]
    responses.get(_IDS_URL, json={"Items": found})
    responses.get(_IDS_URL, status=404, json=_NOT_FOUND)
    ids = [f"INVA{i}" for i in range(301)]

    result = InventoryCollection(session=offline_session).get_by_ids(ids=ids)

    assert [item.id for item in result] == ids[:300]
    assert len(responses.calls) == 2


@responses.activate
def test_get_by_ids_returns_empty_when_all_ids_missing(offline_session) -> None:
    """Test that looking up only missing IDs returns an empty list."""
    responses.get(_IDS_URL, status=404, json=_NOT_FOUND)

    result = InventoryCollection(session=offline_session).get_by_ids(ids=["INVZ1"])

    assert result == []


@responses.activate
def test_get_by_ids_warns_with_ids_dropped_from_a_partial_batch(offline_session, caplog) -> None:
    """Test that IDs missing from an otherwise found batch are named in a warning."""
    responses.get(_IDS_URL, json={"Items": [_ids_item("INVA1")]})

    with caplog.at_level("WARNING", logger="albert"):
        InventoryCollection(session=offline_session).get_by_ids(ids=["INVA1", "INVZ1"])

    assert [r.message for r in caplog.records] == ["Skipped 1 inventory IDs not found: INVZ1"]


@responses.activate
def test_get_by_ids_warns_with_ids_from_a_fully_missing_batch(offline_session, caplog) -> None:
    """Test that every ID in a batch that was entirely missing is counted in the warning."""
    responses.get(_IDS_URL, json={"Items": [_ids_item(f"INVA{i}") for i in range(300)]})
    responses.get(_IDS_URL, status=404, json=_NOT_FOUND)
    missing = [f"INVZ{i}" for i in range(12)]

    with caplog.at_level("WARNING", logger="albert"):
        InventoryCollection(session=offline_session).get_by_ids(
            ids=[*(f"INVA{i}" for i in range(300)), *missing]
        )

    assert [r.message for r in caplog.records] == [
        f"Skipped 12 inventory IDs not found: {', '.join(missing[:10])} (and 2 more)"
    ]


@responses.activate
def test_get_by_ids_does_not_warn_when_all_ids_found(offline_session, caplog) -> None:
    """Test that no warning is logged when every ID is found, with or without the prefix."""
    responses.get(_IDS_URL, json={"Items": [_ids_item("INVA1"), _ids_item("A2")]})

    with caplog.at_level("WARNING", logger="albert"):
        InventoryCollection(session=offline_session).get_by_ids(ids=["INVA1", "INVA2"])

    assert caplog.records == []


@responses.activate
def test_get_by_ids_still_raises_other_errors(offline_session) -> None:
    """Test that errors other than not-found still propagate."""
    responses.get(_IDS_URL, status=403, json={"errors": [{"msg": "Forbidden"}]})

    with pytest.raises(AlbertHTTPError):
        InventoryCollection(session=offline_session).get_by_ids(ids=["INVA1"])
