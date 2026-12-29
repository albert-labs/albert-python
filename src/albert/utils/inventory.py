import warnings
from collections.abc import Iterable
from typing import Any

from albert.core.shared.models.base import BaseResource, EntityLink
from albert.core.utils import find_stack_level
from albert.resources.inventory import CasAmount, InventoryItem, InventoryMinimum


def _cas_identifier(cas_amount: CasAmount) -> str | None:
    """Return the identifier used for CAS patch operations."""
    if cas_amount.id:
        return cas_amount.id
    if cas_amount.cas is not None and cas_amount.cas.id:
        return cas_amount.cas.id
    raise ValueError("CasAmount must include an identifier.")


def _raise_duplicate_cas_error(*, identifier: str | None = None) -> None:
    raise ValueError(f"Can't add duplicate CAS {identifier}")


def _ensure_unique_cas_amounts(cas_amounts: Iterable[CasAmount]) -> None:
    """Ensure there are no duplicate CAS identifiers in a collection of `CasAmount` entries."""
    seen: set[str] = set()
    for cas_amount in cas_amounts:
        identifier = _cas_identifier(cas_amount)
        if identifier in seen:
            _raise_duplicate_cas_error(identifier=identifier)
        seen.add(identifier)


def _build_cas_add_operation(cas_amount: CasAmount) -> dict[str, Any]:
    identifier = _cas_identifier(cas_amount)

    operation: dict[str, Any] = {
        "operation": "add",
        "attribute": "casId",
        "newValue": identifier,
    }
    if cas_amount.min is not None:
        operation["min"] = cas_amount.min
    if cas_amount.max is not None:
        operation["max"] = cas_amount.max
    if cas_amount.cas_category is not None:
        operation["casCategory"] = cas_amount.cas_category
    if cas_amount.type:
        operation["type"] = cas_amount.type
    if cas_amount.classification_type:
        operation["classificationType"] = cas_amount.classification_type
    if "substance_id" in cas_amount.model_fields_set and cas_amount.substance_id:
        operation["substanceId"] = cas_amount.substance_id
    return operation


def _build_cas_delete_operation(identifier: str) -> dict[str, Any]:
    return {
        "operation": "delete",
        "attribute": "casId",
        "oldValue": identifier,
    }


def _normalize_inventory_function_ids(
    value: list[BaseResource | EntityLink | str] | None,
) -> list[str]:
    if not value:
        return []
    ids: list[str] = []
    for item in value:
        if isinstance(item, str):
            if item:
                ids.append(item)
            continue
        if isinstance(item, BaseResource):
            if item.id:
                ids.append(item.id)
            continue
        if isinstance(item, EntityLink):
            if item.id:
                ids.append(item.id)
            continue
    return ids


def _build_inventory_function_operations(
    *,
    entity_id: str,
    existing: list[BaseResource | EntityLink | str] | None,
    updated: list[BaseResource | EntityLink | str] | None,
) -> list[dict[str, Any]]:
    existing_ids = set(_normalize_inventory_function_ids(existing))
    updated_ids = set(_normalize_inventory_function_ids(updated))
    to_add = sorted(updated_ids - existing_ids)
    to_delete = sorted(existing_ids - updated_ids)

    operations: list[dict[str, Any]] = []
    if to_add:
        operations.append(
            {
                "attribute": "inventoryFunction",
                "entityId": entity_id,
                "operation": "add",
                "newValue": to_add,
            }
        )
    if to_delete:
        operations.append(
            {
                "attribute": "inventoryFunction",
                "entityId": entity_id,
                "operation": "delete",
                "oldValue": to_delete,
            }
        )
    return operations


def _build_cas_scalar_operation(
    *,
    attribute: str,
    entity_id: str,
    old_value: Any,
    new_value: Any,
) -> dict[str, Any] | None:
    if old_value == new_value:
        return None

    payload: dict[str, Any] = {
        "attribute": attribute,
        "entityId": entity_id,
    }

    if new_value is None:
        if old_value is None:
            return None
        payload.update(
            {
                "operation": "delete",
                "oldValue": old_value,
            }
        )
        return payload

    payload["newValue"] = new_value
    if old_value is None:
        payload["operation"] = "add"
        return payload

    payload.update(
        {
            "operation": "update",
            "oldValue": old_value,
        }
    )
    return payload


_CAS_REQUIRED_SCALAR_FIELDS: tuple[tuple[str, str], ...] = (
    ("min", "min"),
    ("max", "max"),
)
_CAS_OPTIONAL_SCALAR_FIELDS: tuple[tuple[str, str], ...] = (
    ("target", "inventoryValue"),
    ("cas_category", "casCategory"),
)


def _build_cas_update_operations(existing: CasAmount, updated: CasAmount) -> list[dict[str, Any]]:
    identifier = _cas_identifier(updated) or _cas_identifier(existing)

    scalar_operations: list[tuple[str, Any, Any]] = [
        (attribute, getattr(existing, field), getattr(updated, field))
        for field, attribute in _CAS_REQUIRED_SCALAR_FIELDS
    ]
    for field, attribute in _CAS_OPTIONAL_SCALAR_FIELDS:
        if field not in updated.model_fields_set:
            continue
        scalar_operations.append((attribute, getattr(existing, field), getattr(updated, field)))

    operations: list[dict[str, Any]] = []
    for attribute, old_value, new_value in scalar_operations:
        operation = _build_cas_scalar_operation(
            attribute=attribute,
            entity_id=identifier,
            old_value=old_value,
            new_value=new_value,
        )
        if operation is not None:
            operations.append(operation)

    if "inventory_function" in updated.model_fields_set:
        operations.extend(
            _build_inventory_function_operations(
                entity_id=identifier,
                existing=existing.inventory_function,
                updated=updated.inventory_function,
            )
        )

    return operations


# Fields of the single-create wire shape that bulk create also accepts. Bulk create
# takes a slimmer per-item shape, so everything else (albertId, ACL, parentId,
# read-only fields) is dropped.
_BULK_CREATE_SCALAR_KEYS = (
    "name",
    "alias",
    "description",
    "class",
    "category",
    "unitCategory",
    "density",
    "Company",
    "Metadata",
)


def _build_bulk_create_item_payload(item: InventoryItem) -> dict[str, Any]:
    """Build the wire shape for one item of a bulk inventory create.

    Company and tags must already be resolved (carry ids); the bulk route looks
    them up by id only. CAS entries are slimmed to the keys bulk create reads
    (``id``, ``min``, ``max``, ``type``, ``classificationType``), and minimums
    are sent under the ``Minimum`` key.
    """
    dump = item.model_dump(by_alias=True, exclude_none=True, mode="json")
    payload: dict[str, Any] = {key: dump[key] for key in _BULK_CREATE_SCALAR_KEYS if key in dump}
    if dump.get("Tags"):
        payload["Tags"] = dump["Tags"]
    if item.cas:
        cas_payloads = []
        for cas in item.cas:
            cas_payload: dict[str, Any] = {"id": cas.id, "min": cas.min, "max": cas.max}
            if cas.type is not None:
                cas_payload["type"] = cas.type
            if cas.classification_type is not None:
                cas_payload["classificationType"] = cas.classification_type
            cas_payloads.append(cas_payload)
        payload["Cas"] = cas_payloads
    if item.minimum:
        payload["Minimum"] = [
            {"id": minimum.id, "minimum": minimum.minimum} for minimum in item.minimum
        ]
    return payload


def _offset_bulk_result_indices(items: list[dict[str, Any]], offset: int) -> list[dict[str, Any]]:
    """Return copies of bulk create result entries with ``index`` shifted by ``offset``.

    Result indices are positions within the group that produced them; shifting
    maps them back to positions in the caller's full item list.
    """
    return [{**entry, "index": entry["index"] + offset} for entry in items]


def _split_bulk_create_results(
    results: list[dict[str, Any]] | dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split one group of bulk create results into created entries and failures.

    Both wire shapes are accepted while the operation rolls out: a bare mixed
    array in request order (failed entries flagged ``failed: true``) or an
    object carrying ``CreatedItems`` and ``FailedItems`` lists.
    """
    if isinstance(results, dict):
        return results.get("CreatedItems") or [], results.get("FailedItems") or []
    created = [entry for entry in results if not entry.get("failed")]
    failed = [entry for entry in results if entry.get("failed")]
    return created, failed


# Wire names of the CAS classification fields, mapped to their CasAmount names.
_CAS_CLASSIFICATION_FIELD_NAMES = {"type": "type", "classificationType": "classification_type"}


def _warn_unclassified_cas(results: list[dict[str, Any]]) -> None:
    """Warn about CAS entries that created items saved without a classification.

    The platform still creates an item whose CAS entry lacks ``type`` or
    ``classificationType`` and lists each such entry under the created record's
    ``warnings``. All entries are reported in one warning, named by their
    ``CasAmount`` field names.
    """
    entries = []
    for result in results:
        item_id = result.get("albertId") or result.get("id")
        for warning in result.get("warnings") or []:
            fields = " and ".join(
                _CAS_CLASSIFICATION_FIELD_NAMES.get(field, field)
                for field in warning.get("fields") or []
            )
            entries.append(f"item {item_id}, CAS {warning.get('casId')} (missing {fields})")
    if entries:
        warnings.warn(
            "Some CAS entries were saved without a classification: "
            + "; ".join(entries)
            + ". Set type and classification_type on each CasAmount to the values "
            "on the chosen CAS record.",
            UserWarning,
            stacklevel=find_stack_level(),
        )


def _split_bulk_patch_operations(
    patch_data: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split one item's patch operations into bulk-update operations and per-item operations.

    The bulk inventory update accepts ``tagId`` adds and deletes (each as a single
    operation carrying an array of ``{"id": ...}`` entries) and ``companyId`` updates
    that carry the new company's ``name``. All other operations stay on the per-item
    update route.

    Parameters
    ----------
    patch_data : list[dict[str, Any]]
        One item's generated patch operations.

    Returns
    -------
    tuple[list[dict[str, Any]], list[dict[str, Any]]]
        The bulk-update operations and the remaining per-item operations.
    """
    tag_ids_to_add: list[str] = []
    tag_ids_to_delete: list[str] = []
    company_updates: list[dict[str, Any]] = []
    remaining: list[dict[str, Any]] = []
    for operation in patch_data:
        attribute = operation.get("attribute")
        if attribute == "tagId" and operation.get("operation") == "add":
            tag_ids_to_add.append(operation["newValue"])
        elif attribute == "tagId" and operation.get("operation") == "delete":
            tag_ids_to_delete.append(operation["oldValue"])
        elif (
            attribute == "companyId"
            and operation.get("operation") == "update"
            and operation.get("name")
        ):
            company_updates.append(operation)
        else:
            remaining.append(operation)

    bulk_operations: list[dict[str, Any]] = []
    if tag_ids_to_add:
        bulk_operations.append(
            {
                "operation": "add",
                "attribute": "tagId",
                "newValue": [{"id": tag_id} for tag_id in tag_ids_to_add],
            }
        )
    if tag_ids_to_delete:
        bulk_operations.append(
            {
                "operation": "delete",
                "attribute": "tagId",
                "oldValue": [{"id": tag_id} for tag_id in tag_ids_to_delete],
            }
        )
    bulk_operations.extend(company_updates)
    return bulk_operations, remaining


def _build_cas_patch_operations(
    *,
    existing: list[CasAmount] | None,
    updated: list[CasAmount] | None,
) -> list[dict[str, Any]]:
    existing = existing or []
    updated = updated or []

    _ensure_unique_cas_amounts(updated)

    existing_lookup = {
        identifier: cas_amount
        for cas_amount in existing
        if (identifier := _cas_identifier(cas_amount)) is not None
    }
    updated_lookup = {
        identifier: cas_amount
        for cas_amount in updated
        if (identifier := _cas_identifier(cas_amount)) is not None
    }

    operations: list[dict[str, Any]] = []

    for cas_amount in [
        updated_lookup[key] for key in updated_lookup.keys() - existing_lookup.keys()
    ]:
        identifier = _cas_identifier(cas_amount)
        if identifier is None:
            continue
        operations.append(_build_cas_add_operation(cas_amount))
        if "target" in cas_amount.model_fields_set and cas_amount.target is not None:
            target_operation = _build_cas_scalar_operation(
                attribute="inventoryValue",
                entity_id=identifier,
                old_value=None,
                new_value=cas_amount.target,
            )
            if target_operation is not None:
                operations.append(target_operation)
        if "cas_category" in cas_amount.model_fields_set and cas_amount.cas_category is not None:
            cas_category_operation = _build_cas_scalar_operation(
                attribute="casCategory",
                entity_id=identifier,
                old_value=None,
                new_value=cas_amount.cas_category,
            )
            if cas_category_operation is not None:
                operations.append(cas_category_operation)
        if "inventory_function" in cas_amount.model_fields_set:
            operations.extend(
                _build_inventory_function_operations(
                    entity_id=identifier,
                    existing=None,
                    updated=cas_amount.inventory_function,
                )
            )

    removals = [existing_lookup[key] for key in existing_lookup.keys() - updated_lookup.keys()]
    for cas_amount in removals:
        identifier = _cas_identifier(cas_amount)
        if identifier is None:
            continue
        operations.append(_build_cas_delete_operation(identifier))

    for identifier in existing_lookup.keys() & updated_lookup.keys():
        operations.extend(
            _build_cas_update_operations(
                existing=existing_lookup[identifier],
                updated=updated_lookup[identifier],
            )
        )

    return operations


def _build_minimum_patch_operations(
    *,
    existing: list[InventoryMinimum] | None,
    updated: list[InventoryMinimum] | None,
) -> list[dict[str, Any]]:
    """Build per-location operations for changed inventory minimums."""
    existing_by_location = {minimum.id: minimum for minimum in existing or []}
    updated_by_location = {minimum.id: minimum for minimum in updated or []}

    operations: list[dict[str, Any]] = []
    for location_id, updated_minimum in updated_by_location.items():
        existing_minimum = existing_by_location.get(location_id)
        if existing_minimum is None:
            operations.append(
                {
                    "attribute": "minimum",
                    "entityId": location_id,
                    "operation": "add",
                    "newValue": str(updated_minimum.minimum),
                }
            )
        elif existing_minimum.minimum != updated_minimum.minimum:
            operations.append(
                {
                    "attribute": "minimum",
                    "entityId": location_id,
                    "operation": "update",
                    "oldValue": str(existing_minimum.minimum),
                    "newValue": str(updated_minimum.minimum),
                }
            )

    for location_id in existing_by_location:
        if location_id not in updated_by_location:
            operations.append(
                {"attribute": "minimum", "entityId": location_id, "operation": "delete"}
            )

    return operations
