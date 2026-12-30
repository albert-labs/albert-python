import warnings
from collections.abc import Iterator
from decimal import Decimal
from typing import Any, Literal

import requests
from pydantic import validate_call

from albert.collections.base import BaseCollection
from albert.collections.users import UserCollection
from albert.core.logging import logger
from albert.core.pagination import AlbertPaginator, warn_deprecated_offset
from albert.core.session import AlbertSession
from albert.core.shared.enums import OrderBy, PaginationMode
from albert.core.shared.identifiers import (
    InventoryId,
    LotId,
    StorageLocationId,
    TaskId,
    UserId,
)
from albert.core.shared.models.patch import PatchDatum, PatchOperation, PatchPayload
from albert.core.utils import ensure_list, find_stack_level, with_required_fields
from albert.exceptions import AlbertPartialError
from albert.resources.inventory import InventoryCategory
from albert.resources.lots import InventoryOnHandFilter, Lot, LotAdjustmentAction, LotSearchItem

# 14 decimal places for inventory on hand delta calculations
DECIMAL_DELTA_QUANTIZE = Decimal("0.00000000000000")

# Maximum items accepted in one bulk update; the bulk update schema caps
# each call at 300 items (maxItems).
_BULK_UPDATE_MAX_ITEMS = 300

# Maximum IDs accepted per delete call; the delete operation rejects more
# than 5 IDs.
_DELETE_MAX_IDS = 5

# Maximum field changes accepted per lot in one bulk update; the bulk update
# schema caps each lot's change list at 4 entries (data maxItems).
_BULK_UPDATE_MAX_ATTRIBUTES = 4

# Attributes bulk update can apply, limited to fields the lot diff can emit.
# update() supports more fields; anything outside this set must go through
# single-lot update.
_BULK_UPDATABLE_ATTRIBUTES = frozenset(
    {
        "storageLocation",
        "inventoryOnHand",
        "status",
        "expirationDate",
        "cost",
    }
)

# Attributes bulk update can set on a lot where no value exists yet. Setting
# any other supported field for the first time must go through single-lot
# update.
_BULK_ADDABLE_ATTRIBUTES = frozenset({"cost", "storageLocation"})


class LotCollection(BaseCollection):
    """Manage Lots in the Albert platform.

    A Lot is a specific physical batch or quantity of an Inventory Item, for
    example a received shipment or a produced amount. Each lot tracks
    lot-specific details such as how much is currently on hand, where it is
    stored, its cost, and who owns it. Every lot belongs to exactly one
    Inventory Item (its parent), referenced by the parent Inventory ID
    (format ``INV...``); a lot's own ID has the format ``LOT...``.

    Lots are referenced throughout property data: a ``lot_id`` scopes results to
    a specific physical batch. Some lots are produced by a Task and carry a
    ``task_id`` linking them back to that Task.

    Inventory Items themselves are managed through the Inventory collection
    ([`InventoryCollection`][albert.collections.inventory.InventoryCollection]).

    This collection is accessed as ``client.lots``.

    !!! example
        ```python
        from albert import Albert
        client = Albert()
        # Look up all lots of a given inventory item
        lots = client.lots.get_all(parent_id="INVA9999999")
        for lot in lots:
            print(lot.id, lot.inventory_on_hand)
        ```

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for lot requests.

    Methods
    -------
    create(lots) -> list[Lot]
        Create one or more new lots.
    get_by_id(id) -> Lot
        Get a single lot by its ID.
    get_by_ids(ids) -> list[Lot]
        Get many lots by their IDs.
    search(...) -> Iterator[LotSearchItem]
        Fast, lightweight search returning partial lots (best for lookups/counts).
    get_all(...) -> Iterator[Lot]
        Return fully populated lots matching the given filters.
    adjust(lot_id, action, quantity=None, description=None) -> Lot
        Adjust a lot's inventory on hand (add, subtract, set, or zero).
    transfer(lot_id, quantity, storage_location_id, owner=None) -> Lot
        Move some or all of a lot's quantity to another storage location.
    update(lot) -> Lot
        Update an existing lot.
    update_many(lots, notes) -> list[Lot]
        Update multiple lots, for the subset of fields listed in its Notes.
    delete(id) -> None
        Delete a lot by its ID.
    delete_many(ids) -> None
        Delete multiple lots by their IDs.
    reactivate(id) -> Lot
        Reactivate a deleted lot by its ID.
    """

    _api_version = "v3"
    _updatable_attributes = {
        "metadata",
        "storage_location",
        "manufacturer_lot_number",
        "expiration_date",
        "initial_quantity",
        "inventory_on_hand",
        "cost",
        "cost_l",
        "status",
        "pack_size",
        "barcode_id",
        "external_barcode_id",
        "owner",
        "workflow_id",
    }

    def __init__(self, *, session: AlbertSession):
        """Initialize a LotCollection.

        Parameters
        ----------
        session : AlbertSession
            The authenticated Albert session used for API calls.
        """
        super().__init__(session=session)
        self.base_path = f"/api/{LotCollection._api_version}/lots"

    @staticmethod
    def _inventory_id_search_variants(
        inventory_id: InventoryId | list[InventoryId] | None,
    ) -> list[str] | None:
        """Return each Inventory ID with and without the ``INV`` prefix.

        Lot search indexes the parent inventory ID without the ``INV`` prefix,
        so a standard ID alone would match nothing; supplying both forms keeps
        the filter correct regardless of the stored format.
        """
        ids = ensure_list(inventory_id)
        if ids is None:
            return None
        variants: list[str] = []
        for value in ids:
            variants.append(value)
            stripped = value.removeprefix("INV")
            if stripped != value:
                variants.append(stripped)
        return variants

    def create(self, *, lots: list[Lot]) -> list[Lot]:
        """Create one or more new lots.

        Use this to register physical batches against an existing Inventory Item
        (each lot's ``inventory_id`` must point at its parent item). Both regular
        lots and Task-produced lots can be created here.

        !!! example
            ```python
            from albert import Albert
            from albert.core.shared.models.base import EntityLink
            from albert.resources.lots import Lot
            client = Albert()
            new_lot = Lot(
                inventory_id="INVA9999999",
                storage_location=EntityLink(id="STL9999999"),
                initial_quantity=10.0,
                inventory_on_hand=10.0,
                cost=50.0,
                manufacturer_lot_number="MLN-001",
            )
            created = client.lots.create(lots=[new_lot])
            created[0].id
            # 'LOTA1'
            ```

        Parameters
        ----------
        lots : list[Lot]
            The lots to create. Each lot requires ``inventory_id`` (the parent
            Inventory ID). For a regular lot (no ``task_id``), ``storage_location``,
            ``initial_quantity``, and ``inventory_on_hand`` are required
            (``inventory_on_hand`` is usually the same as ``initial_quantity``).
            When the parent Inventory Item is ``RawMaterials``, ``cost`` and
            ``manufacturer_lot_number`` are also required. For a task lot (with a
            ``task_id``, batch / ``Formulas`` path), ``location`` is required
            instead of ``storage_location``.

        Returns
        -------
        list[Lot]
            The created lots, each populated with its assigned Lot ID.

        Raises
        ------
        ValueError
            If a regular lot is missing ``storage_location`` or
            ``initial_quantity``, or a task lot is missing ``location``.

        Notes
        -----
        The SDK validates ``storage_location``, ``initial_quantity``, and
        ``location`` (task lots) before POST. ``cost`` and
        ``manufacturer_lot_number`` are enforced by the API for ``RawMaterials``
        parents but are not yet checked in the SDK. For volume-based lots,
        callers must still supply mass ``initial_quantity`` and ``inventory_on_hand``;
        litres are not automatically derived from mass or density. See field
        docstrings on [`Lot`][albert.resources.lots.Lot] for the full create matrix.

        ``notes`` and ``workflow_id`` are not saved on create. Assign a workflow
        after creation via [`update`][albert.collections.lots.LotCollection.update];
        lot notes are managed through the Notes collection
        ([`NotesCollection`][albert.collections.notes.NotesCollection]).

        If the API reports a partial success (some lots failed to create), a
        warning is logged and only the successfully created lots are returned.
        """
        for lot in lots:
            if lot.task_id is None:
                if lot.storage_location is None:
                    raise ValueError("storage_location is required when creating a non-task lot.")
                if lot.initial_quantity is None:
                    raise ValueError("initial_quantity is required when creating a non-task lot.")
            else:
                if lot.location is None:
                    raise ValueError("location is required when creating a task lot.")

        payload = [lot.model_dump(by_alias=True, exclude_none=True, mode="json") for lot in lots]
        response = self.session.post(self.base_path, json=payload)
        data = response.json()

        if isinstance(data, list):
            created_raw, failed = data, []
        else:
            created_raw = data.get("CreatedLots") or data.get("CreatedItems") or []
            failed = data.get("FailedItems") or []

        if (response.status_code == 206 or failed) and failed:
            logger.warning("Partial success creating lots", extra={"failed": failed})

        return [Lot(**lot) for lot in created_raw]

    @validate_call
    def get_by_id(self, *, id: LotId) -> Lot:
        """Get a single, fully populated lot by its ID.

        To retrieve many lots at once, use [`get_by_ids`][albert.collections.lots.LotCollection.get_by_ids]. To find lots
        without knowing their IDs, use [`search`][albert.collections.lots.LotCollection.search] or [`get_all`][albert.collections.lots.LotCollection.get_all].

        !!! example
            ```python
            from albert import Albert
            client = Albert()
            lot = client.lots.get_by_id(id="LOTA1")
            lot.inventory_on_hand
            # 10.0
            ```

        Parameters
        ----------
        id : LotId
            The Lot ID to retrieve (format ``LOT...``).

        Returns
        -------
        Lot
            The fully populated lot.
        """
        url = f"{self.base_path}/{id}"
        response = self.session.get(url)
        return Lot(**response.json())

    @validate_call
    def get_by_ids(self, *, ids: list[LotId]) -> list[Lot]:
        """Get many fully populated lots by their IDs.

        Use this instead of repeated [`get_by_id`][albert.collections.lots.LotCollection.get_by_id] calls when you already
        have several Lot IDs to fetch. Arbitrarily long ID lists are supported.
        Lots not found are omitted from the result.

        !!! example
            ```python
            from albert import Albert
            client = Albert()
            lots = client.lots.get_by_ids(ids=["LOTA1", "LOTA2"])
            ```

        Parameters
        ----------
        ids : list[LotId]
            The Lot IDs to retrieve (format ``LOT...``).

        Returns
        -------
        list[Lot]
            The lots matching the provided IDs. Order is not guaranteed to match
            the input list.
        """
        url = f"{self.base_path}/ids"
        batches = [ids[i : i + 300] for i in range(0, len(ids), 300)]
        return [
            Lot(**lot)
            for batch in batches
            for lot in self.session.get(url, params={"id": batch}).json()["Items"]
        ]

    @validate_call
    def delete(self, *, id: LotId) -> None:
        """Delete (soft-retire) a lot by its ID.

        The lot becomes inactive and remains retrievable by ID. This is the supported
        way to retire a lot, including an empty parent after a split. Split and transfer
        history is preserved, and child lots are not affected. Use
        [`reactivate`][albert.collections.lots.LotCollection.reactivate] to restore the lot.

        !!! example
            ```python
            from albert import Albert
            client = Albert()
            client.lots.delete(id="LOTA1")
            ```

        Parameters
        ----------
        id : LotId
            The Lot ID to soft-retire (format ``LOT...``).

        Returns
        -------
        None
        """
        url = f"{self.base_path}?id={id}"
        self.session.delete(url)

    @validate_call
    def delete_many(self, *, ids: list[LotId]) -> None:
        """Delete (soft-retire) multiple lots by their IDs.

        Each lot becomes inactive and remains retrievable by ID. Split and transfer
        history is preserved, and child lots are not affected. Use
        [`reactivate`][albert.collections.lots.LotCollection.reactivate] to restore a lot.

        !!! example
            ```python
            from albert import Albert
            client = Albert()
            client.lots.delete_many(ids=["LOTA1", "LOTA2"])
            ```

        Parameters
        ----------
        ids : list[LotId]
            The Lot IDs to soft-retire (format ``LOT...``).

        Returns
        -------
        None

        Notes
        -----
        At most five lots can be deleted at a time. If a failure occurs partway
        through a longer list, earlier deletions are not rolled back and the
        remaining lots are not attempted.
        """
        if not ids:
            return
        for i in range(0, len(ids), _DELETE_MAX_IDS):
            self.session.delete(self.base_path, params={"id": ids[i : i + _DELETE_MAX_IDS]})

    @validate_call
    def reactivate(self, *, id: LotId) -> Lot:
        """Reactivate a soft-retired lot by its ID.

        Restores a lot previously soft-retired with
        [`delete`][albert.collections.lots.LotCollection.delete].

        !!! example
            ```python
            lot = client.lots.reactivate(id="LOTA1")
            lot.status
            # 'active'
            ```

        Parameters
        ----------
        id : LotId
            The Lot ID to reactivate (format ``LOT...``).

        Returns
        -------
        Lot
            The fully populated reactivated Lot.
        """
        self.session.patch(f"{self.base_path}/reactivate", params={"id": id})
        return self.get_by_id(id=id)

    @validate_call
    def search(
        self,
        *,
        text: str | None = None,
        inventory_id: InventoryId | list[InventoryId] | None = None,
        location_id: str | list[str] | None = None,
        storage_location_id: str | list[str] | None = None,
        task_id: TaskId | list[TaskId] | None = None,
        category: InventoryCategory | str | list[InventoryCategory | str] | None = None,
        external_barcode_id: str | list[str] | None = None,
        search_field: str | list[str] | None = None,
        source_field: str | list[str] | None = None,
        additional_field: str | list[str] | None = None,
        contains_field: list[str] | None = None,
        contains_text: list[str] | None = None,
        created_by: list[str] | None = None,
        custom_fields: dict[str, Any] | None = None,
        facet_field: str | None = None,
        facet_text: str | None = None,
        inventory: list[str] | None = None,
        location: list[str] | None = None,
        storage_location: list[str] | None = None,
        metadata_filters: dict[str, Any] | None = None,
        owner: list[str] | None = None,
        status: list[str] | None = None,
        to_expiration_date: str | None = None,
        from_on_hand: float | None = None,
        is_drop_down: bool | None = None,
        order_by: OrderBy = OrderBy.DESCENDING,
        sort_by: str | None = None,
        offset: int | None = None,
        max_items: int | None = None,
    ) -> Iterator[LotSearchItem]:
        """Search for lots matching the given filters.

        This is the fast way to look up lots or count matches. It returns partial
        (unhydrated) lots ([`LotSearchItem`][albert.resources.lots.LotSearchItem]) rather
        than full ones, so it is well suited to lookups. When you need every field
        of each lot, use [`get_all`][albert.collections.lots.LotCollection.get_all] instead, or hydrate individual results.

        All filters are optional and combined together (AND). With no filters, all
        lots are returned.

        !!! example
            ```python
            from albert import Albert
            client = Albert()
            # Find lots of a given inventory item that are running low
            for lot in client.lots.search(inventory_id="INVA9999999", max_items=50):
                print(lot.id, lot.parent_name)
            ```

        Parameters
        ----------
        text : str, optional
            Free-text query matched against lot fields. Truncated to 50 characters.
        inventory_id : InventoryId or list[InventoryId], optional
            Filter by parent Inventory ID(s) (format ``INV...``).
        location_id : str or list[str], optional
            Filter by location ID(s).
        storage_location_id : str or list[str], optional
            Filter by storage location ID(s) (format ``STL...``).
        task_id : TaskId or list[TaskId], optional
            Filter by the source Task ID(s) that produced the lots.
        category : InventoryCategory or list[str], optional
            Filter by the parent inventory category (e.g. ``RawMaterials``).
        external_barcode_id : str or list[str], optional
            Filter by external barcode ID(s).
        search_field : str or list[str], optional
            Restrict which fields the ``text`` query searches.
        source_field : str or list[str], optional
            Limit the fields filled in on each result. The fields every result needs
            (such as its ID) are always included.
        additional_field : str or list[str], optional
            Request additional columns from the search index.
        contains_field : list[str], optional
            Fields to search inside.
        contains_text : list[str], optional
            Values to search for within ``contains_field``.
        created_by : list[str], optional
            Filter by creator display name(s) or UserId(s).
        custom_fields : dict[str, Any], optional
            Filter by custom field values.
        facet_field : str, optional
            Facet field to filter on.
        facet_text : str, optional
            Facet text to search for.
        inventory : list[str], optional
            Filter by parent inventory name(s).
        location : list[str], optional
            Filter by location name(s).
        storage_location : list[str], optional
            Filter by storage location name(s).
        metadata_filters : dict[str, Any], optional
            Filter by custom field (metadata) values. Keys are custom field names.
            For string-type custom fields, map the name to a list of values, e.g.
            ``{"batchCode": ["B-100", "B-200"]}``. For list-type custom fields, map
            the name to a ``{"name": [...]}`` dict of list item names, e.g.
            ``{"grade": {"name": ["Premium"]}}``. Multiple values on one field match
            any of them (OR); different fields must all match (AND).
        owner : list[str], optional
            Filter by lot owner display name(s) or UserId(s).
        status : list[str], optional
            Filter by lot status values.
        to_expiration_date : str, optional
            Only include lots expiring on or before this date (ISO 8601).
        from_on_hand : float, optional
            Only include lots with inventory on hand strictly greater than this
            value. Pass ``0`` to exclude zeroed-out lots.
        is_drop_down : bool, optional
            Apply dropdown sanitization to the search text when True.
        order_by : OrderBy, optional
            Sort direction for the results. Defaults to ``OrderBy.DESCENDING``.
        sort_by : str, optional
            Attribute to sort by.
        offset : int, optional
            Deprecated and will be removed in SDK 2.0. Number of results to skip
            before the first one returned.
        max_items : int, optional
            Maximum number of lots to return in total. If None, returns all
            matching lots.

        Returns
        -------
        Iterator[LotSearchItem]
            An iterator over matching partial (unhydrated) lots.
        """
        warn_deprecated_offset(offset)

        search_text = text if (text is None or len(text) < 50) else text[:50]

        params: dict[str, Any] = {
            "offset": offset,
            "order": order_by,
            "text": search_text,
            "sortBy": sort_by,
            "isDropDown": is_drop_down,
            "inventoryId": self._inventory_id_search_variants(inventory_id),
            "locationId": ensure_list(location_id),
            "storageLocationId": ensure_list(storage_location_id),
            "taskId": ensure_list(task_id),
            "category": ensure_list(category),
            "externalBarcodeId": ensure_list(external_barcode_id),
            "searchField": ensure_list(search_field),
            "sourceField": with_required_fields(source_field, model=LotSearchItem),
            "additionalField": ensure_list(additional_field),
            "fromOnHand": from_on_hand,
        }

        post_only_params: dict[str, Any] = {
            "containsField": contains_field,
            "containsText": contains_text,
            "createdBy": created_by,
            "facetField": facet_field,
            "facetText": facet_text,
            "inventory": inventory,
            "location": location,
            "storageLocation": storage_location,
            "owner": owner,
            "status": status,
            "toExpirationDate": to_expiration_date,
        }

        deserialize = lambda items: [
            LotSearchItem(**item)._bind_collection(self) for item in items
        ]

        payload: dict[str, Any] = {**params, **post_only_params}
        if metadata_filters is not None:
            payload["metadataFilters"] = {"metadata": metadata_filters}
        if custom_fields is not None:
            payload["customFields"] = {"metadata": custom_fields}

        return AlbertPaginator(
            mode=PaginationMode.SEARCH_AFTER,
            path=f"{self.base_path}/search",
            session=self.session,
            max_items=max_items,
            deserialize=deserialize,
            method="POST",
            retry_safe=True,
            json=payload,
        )

    @validate_call
    def get_all(
        self,
        *,
        parent_id: InventoryId | None = None,
        inventory_id: InventoryId | None = None,
        barcode_id: str | None = None,
        parent_id_category: str | None = None,
        inventory_on_hand: InventoryOnHandFilter | None = None,
        location_id: str | None = None,
        exact_match: bool = False,
        begins_with: bool = False,
        start_key: str | None = None,
        max_items: int | None = None,
    ) -> Iterator[Lot]:
        """Get fully populated lots matching the given filters.

        Same purpose as [`search`][albert.collections.lots.LotCollection.search], but returns fully populated
        [`Lot`][albert.resources.lots.Lot] objects (every field populated), which
        is slower. Use [`search`][albert.collections.lots.LotCollection.search] when a lightweight result is enough.

        All filters are optional and combined together (AND). A common use is
        passing ``parent_id`` to list every lot of one Inventory Item.

        !!! example
            ```python
            from albert import Albert
            client = Albert()
            # List only lots of an item that still have stock
            from albert.resources.lots import InventoryOnHandFilter
            for lot in client.lots.get_all(
                parent_id="INVA9999999", inventory_on_hand=InventoryOnHandFilter.GT_ZERO
            ):
                print(lot.id, lot.inventory_on_hand)
            ```

        Parameters
        ----------
        parent_id : InventoryId, optional
            Fetch lots whose parent is this Inventory ID (format ``INV...``).
        inventory_id : InventoryId, optional
            Fetch lots for the given inventory ID.
        barcode_id : str, optional
            Fetch lots with the given barcode ID.
        parent_id_category : str, optional
            Filter by the parent inventory category (e.g. ``RawMaterials``,
            ``Consumables``).
        inventory_on_hand : InventoryOnHandFilter, optional
            Filter by inventory on hand relative to zero. Requires ``parent_id``,
            ``barcode_id``, or ``parent_id_category``.
        location_id : str, optional
            Filter by location ID.
        exact_match : bool, optional
            Match ``barcode_id`` exactly. Defaults to False.
        begins_with : bool, optional
            Match ``barcode_id`` as a prefix. Defaults to False.
        start_key : str, optional
            Pagination key to continue listing from.
        max_items : int, optional
            Maximum number of lots to return in total. If None, returns all
            matching lots.

        Returns
        -------
        Iterator[Lot]
            An iterator over the fully populated lots matching the filters.
        """
        params = {
            "parentId": parent_id,
            "inventoryId": inventory_id,
            "barcodeId": barcode_id,
            "parentIdCategory": parent_id_category,
            "inventoryOnHand": inventory_on_hand,
            "locationId": location_id,
            "startKey": start_key,
            "exactMatch": exact_match,
            "beginsWith": begins_with,
        }

        return AlbertPaginator(
            mode=PaginationMode.KEY,
            path=self.base_path,
            session=self.session,
            params=params,
            max_items=max_items,
            deserialize=lambda items: [Lot(**item) for item in items],
        )

    def _generate_lots_patch_payload(self, *, existing: Lot, updated: Lot) -> PatchPayload:
        """Generate patch request data for a lot, handling inventory_on_hand separately."""
        patch_data = super()._generate_patch_payload(
            existing=existing, updated=updated, generate_metadata_diff=True
        )
        # inventory on hand is a special case, where the API expects a delta
        if (
            updated.inventory_on_hand is not None
            and updated.inventory_on_hand != existing.inventory_on_hand
        ):
            patch_data.data = [d for d in patch_data.data if d.attribute != "inventoryOnHand"]
            delta = Decimal(str(updated.inventory_on_hand)) - Decimal(
                str(existing.inventory_on_hand)
            )
            delta = delta.quantize(DECIMAL_DELTA_QUANTIZE)  # 14 decimal places
            patch_data.data.append(
                PatchDatum(
                    attribute="inventoryOnHand",
                    operation=PatchOperation.UPDATE,
                    new_value=format(delta, "f"),
                    old_value=str(existing.inventory_on_hand),
                )
            )

        # cost, costL, and initialQuantity are stored as strings by the API and
        # strict-compared against oldValue, so both values must be decimal strings.
        # costL only supports the update operation; an unset old value is sent as "0".
        for datum in patch_data.data:
            if datum.attribute in {"cost", "costL", "initialQuantity"}:
                if datum.attribute == "costL":
                    datum.operation = PatchOperation.UPDATE
                    if datum.old_value is None:
                        datum.old_value = "0"
                if datum.old_value is not None:
                    datum.old_value = (
                        Lot._format_decimal(datum.old_value)
                        if isinstance(datum.old_value, (int, float))
                        else str(datum.old_value)
                    )
                if datum.new_value is not None:
                    datum.new_value = (
                        Lot._format_decimal(datum.new_value)
                        if isinstance(datum.new_value, (int, float))
                        else str(datum.new_value)
                    )

        # Handle StorageLocation field name differences
        # API expects only the ID for the new and old values
        for datum in patch_data.data:
            if datum.attribute == "StorageLocation":
                datum.attribute = "storageLocation"
                datum.new_value = datum.new_value.id if datum.new_value else None
                datum.old_value = datum.old_value.id if datum.old_value else None

        # Owner is a list of users, but the API expects a single user ID string
        for datum in patch_data.data:
            if datum.attribute == "Owner":
                if datum.new_value and len(datum.new_value) > 1:
                    raise ValueError("A lot can only have one owner.")
                datum.new_value = datum.new_value[0].id if datum.new_value else None
                datum.old_value = datum.old_value[0].id if datum.old_value else None

        # Drop no-op owner updates where old and new values are identical after ID extraction
        patch_data.data = [
            d
            for d in patch_data.data
            if not (d.attribute == "Owner" and d.old_value == d.new_value)
        ]

        # workflowId only supports UPDATE (set-once); the base diff emits ADD when unset.
        patch_data.data = [
            PatchDatum(
                operation=PatchOperation.UPDATE,
                attribute="workflowId",
                new_value=d.new_value,
            )
            if d.attribute in {"workflowId", "WorkflowId"} and d.operation == PatchOperation.ADD
            else d
            for d in patch_data.data
        ]

        return patch_data

    @staticmethod
    def _format_inventory_value(value: float) -> str:
        """Format inventory values without truncating decimal precision."""
        return format(Decimal(str(value)), "f")

    @staticmethod
    def _format_inventory_delta(value: Decimal) -> str:
        """Format inventory deltas to the API-required 14 decimal places."""
        return format(value.quantize(DECIMAL_DELTA_QUANTIZE), "f")

    @validate_call
    def adjust(
        self,
        *,
        lot_id: LotId,
        action: LotAdjustmentAction,
        quantity: float | None = None,
        description: str | None = None,
    ) -> Lot:
        """Adjust a lot's inventory on hand.

        Use this to change how much of a lot is currently in stock, for example
        to record consumption, restocking, or a physical recount. To move
        quantity to a different storage location instead, use [`transfer`][albert.collections.lots.LotCollection.transfer].

        !!! example
            ```python
            from albert import Albert
            from albert.resources.lots import LotAdjustmentAction
            client = Albert()
            # Record that 2.5 units were consumed
            lot = client.lots.adjust(
                lot_id="LOTA1",
                action=LotAdjustmentAction.SUBTRACT,
                quantity=2.5,
                description="Used in experiment",
            )
            ```

        Parameters
        ----------
        lot_id : LotId
            The lot to adjust (format ``LOT...``).
        action : LotAdjustmentAction
            How to apply ``quantity`` to the current inventory on hand:

            - ``ADD``: increase on hand by ``quantity``.
            - ``SUBTRACT``: decrease on hand by ``quantity``.
            - ``SET``: set on hand to exactly ``quantity``.
            - ``ZERO``: set on hand to zero (no ``quantity``).
        quantity : float, optional
            The amount to apply. Required and must be greater than zero for
            ``ADD``, ``SUBTRACT``, and ``SET``; must be omitted for ``ZERO``.
        description : str, optional
            Free-text note recorded with the adjustment.

        Returns
        -------
        Lot
            The refreshed lot after the adjustment.

        Notes
        -----
        For volume-based lots, ``quantity`` is always expressed in mass units.
        The server automatically recalculates ``inventory_on_hand_l`` using the
        lot's locked density.

        Raises
        ------
        ValueError
            If ``quantity`` is supplied for ``ZERO``, or missing/non-positive for
            ``ADD``, ``SUBTRACT``, or ``SET``.
        """
        if action == LotAdjustmentAction.ZERO and quantity is not None:
            raise ValueError("quantity must be omitted for ZERO action.")

        if action != LotAdjustmentAction.ZERO and (quantity is None or quantity <= 0):
            raise ValueError("quantity must be greater than zero for ADD, SUBTRACT, and SET.")

        existing_lot = self.get_by_id(id=lot_id)
        current = Decimal(str(existing_lot.inventory_on_hand))
        requested_quantity = Decimal(str(quantity)) if quantity is not None else None

        if action == LotAdjustmentAction.ADD:
            delta = requested_quantity
        elif action == LotAdjustmentAction.SUBTRACT:
            delta = -requested_quantity
        elif action == LotAdjustmentAction.SET:
            delta = requested_quantity - current
        else:
            delta = -current

        if delta != 0:
            patch_payload = PatchPayload(
                data=[
                    PatchDatum(
                        operation=PatchOperation.UPDATE,
                        attribute="inventoryOnHand",
                        old_value=str(existing_lot.inventory_on_hand),
                        new_value=self._format_inventory_delta(delta),
                    )
                ]
            )
            payload = patch_payload.model_dump(mode="json", by_alias=True)
            if description is not None:
                payload["notes"] = description

            self.session.patch(f"{self.base_path}/{lot_id}", json=payload)
        return self.get_by_id(id=lot_id)

    @validate_call
    def transfer(
        self,
        *,
        lot_id: LotId,
        quantity: float | Literal["ALL"],
        storage_location_id: StorageLocationId,
        owner: UserId | None = None,
    ) -> Lot:
        """Transfer some or all of a lot's quantity to another storage location.

        Use this to physically relocate stock. Transferring ``"ALL"`` simply
        moves the source lot to the new storage location. Transferring a partial
        amount splits the source lot: the requested quantity is removed from the
        source and a new lot is created at the destination.

        To change how much is in stock (rather than where it is), use
        [`adjust`][albert.collections.lots.LotCollection.adjust].

        !!! example
            ```python
            from albert import Albert
            client = Albert()
            # Split 5 units off into a different storage location
            new_lot = client.lots.transfer(
                lot_id="LOTA1",
                quantity=5.0,
                storage_location_id="STLA2",
            )
            ```

        Parameters
        ----------
        lot_id : LotId
            The source lot to transfer from (format ``LOT...``).
        quantity : float or Literal["ALL"]
            The amount to transfer, or ``"ALL"`` to move the full current
            inventory on hand. A numeric quantity must be greater than zero.
        storage_location_id : StorageLocationId
            Destination storage location ID (format ``STL...``). Must differ
            from the lot's current storage location when ``quantity`` is
            ``"ALL"``.
        owner : UserId, optional
            User ID (format ``USR...``) to own the destination lot. Defaults to
            the current user.

        Returns
        -------
        Lot
            The updated source lot for an ``"ALL"`` transfer; otherwise the new
            lot created by the split.

        Raises
        ------
        ValueError
            If a numeric ``quantity`` is not greater than zero, or the current
            user cannot be resolved when ``owner`` is omitted.

        Warns
        -----
        UserWarning
            If ``quantity`` is ``"ALL"`` and ``storage_location_id`` matches the
            lot's current storage location. Full Transfer is not allowed for the
            same storage location (matching the Albert UI), so the transfer is
            skipped and the lot is returned unchanged.
        """
        if quantity == "ALL":
            source_lot = self.get_by_id(id=lot_id)
            current_location_id = (
                source_lot.storage_location.id if source_lot.storage_location else None
            )
            if current_location_id == storage_location_id:
                warnings.warn(
                    "Full Transfer is not allowed for the same storage location; "
                    "the lot was not changed.",
                    UserWarning,
                    stacklevel=find_stack_level(),
                )
            else:
                patch_payload = PatchPayload(
                    data=[
                        PatchDatum(
                            operation=PatchOperation.UPDATE,
                            attribute="storageLocation",
                            old_value=current_location_id,
                            new_value=storage_location_id,
                        )
                    ]
                )
                self.session.patch(
                    f"{self.base_path}/{lot_id}",
                    json=patch_payload.model_dump(mode="json", by_alias=True),
                )
            return self.get_by_id(id=lot_id)

        transfer_quantity = quantity
        if transfer_quantity <= 0:
            raise ValueError("quantity must be greater than zero for transfer.")

        if owner is None:
            current_user = UserCollection(session=self.session).get_current_user()
            owner = current_user.id
            if owner is None:
                raise ValueError("Current user lookup failed to return a valid user id.")

        payload = {
            "action": "splitted",
            "inventoryOnHand": self._format_inventory_value(transfer_quantity),
            "StorageLocation": {"id": storage_location_id},
            "Owner": [{"id": owner}],
        }
        response = self.session.post(f"{self.base_path}/{lot_id}/split", json=payload)
        return Lot(**response.json())

    def update(self, *, lot: Lot) -> Lot:
        """Update an existing lot.

        Fetch the lot (e.g. with [`get_by_id`][albert.collections.lots.LotCollection.get_by_id]), modify the updatable fields
        on the returned object, then pass it here. Only the fields listed in Notes
        are applied. The lot is matched by its ``id``.

        For quantity changes, prefer [`adjust`][albert.collections.lots.LotCollection.adjust]; for relocations, prefer
        [`transfer`][albert.collections.lots.LotCollection.transfer]. Both handle the inventory-on-hand bookkeeping for you.

        !!! example
            ```python
            from albert import Albert
            client = Albert()
            lot = client.lots.get_by_id(id="LOTA1")
            lot.cost = 42.0
            updated = client.lots.update(lot=lot)
            ```

        Parameters
        ----------
        lot : Lot
            The lot carrying the desired changes. Its ``id`` identifies the lot to
            update.

        Returns
        -------
        Lot
            The refreshed lot after the update.

        Notes
        -----
        The following fields can be updated: ``barcode_id``, ``cost``,
        ``cost_l``, ``expiration_date``, ``external_barcode_id``,
        ``initial_quantity``, ``inventory_on_hand``, ``manufacturer_lot_number``,
        ``metadata``, ``owner``, ``pack_size``, ``status``, ``storage_location``,
        ``workflow_id``.
        ``density``, ``initial_quantity_l``, and ``inventory_on_hand_l`` are
        fixed at creation and cannot be updated.

        The platform supports changing ``status`` from active to quarantined and
        from quarantined to active. It rejects changing status to inactive. Use
        [`delete`][albert.collections.lots.LotCollection.delete] to soft-retire a lot.
        Soft-retired lots remain retrievable by ID and can be restored with
        [`reactivate`][albert.collections.lots.LotCollection.reactivate]. Inactive lots
        cannot be edited.

        Clearing a field (setting it to ``None``) is only supported for
        ``expiration_date``, ``pack_size``, ``external_barcode_id``, and
        individual ``metadata`` keys; clearing any other field is rejected.
        """
        existing_lot = self.get_by_id(id=lot.id)
        patch_data = self._generate_lots_patch_payload(existing=existing_lot, updated=lot)
        url = f"{self.base_path}/{lot.id}"
        if patch_data.data:
            self.session.patch(url, json=patch_data.model_dump(mode="json", by_alias=True))

        return self.get_by_id(id=lot.id)

    @staticmethod
    def _raise_on_partial_update(response: requests.Response) -> None:
        """Raise AlbertPartialError when a bulk update partially succeeds."""
        if response.status_code != 206:
            return
        # The bulk update partial-success envelope carries UpdatedItems and FailedItems.
        data = response.json()
        raise AlbertPartialError(
            "Lot bulk update partially succeeded: "
            f"{len(data.get('FailedItems') or [])} item(s) failed.",
            created_items=data.get("UpdatedItems") or [],
            failed_items=data.get("FailedItems") or [],
        )

    def _generate_bulk_update_item(
        self, *, existing: Lot, updated: Lot, notes: str
    ) -> dict | None:
        """Build one entry for a bulk lot update, or None when nothing changed.

        Raises ValueError when the diff carries a change bulk update cannot
        apply, so those changes are never silently dropped.
        """
        patch_data = self._generate_lots_patch_payload(existing=existing, updated=updated)
        if not patch_data.data:
            return None
        unsupported = sorted({d.attribute for d in patch_data.data} - _BULK_UPDATABLE_ATTRIBUTES)
        if unsupported:
            raise ValueError(
                f"Lot {updated.id}: update_many cannot apply changes to "
                f"{', '.join(unsupported)}; use update() for those fields instead."
            )
        for datum in patch_data.data:
            if datum.operation == PatchOperation.DELETE:
                raise ValueError(
                    f"Lot {updated.id}: update_many cannot clear {datum.attribute}; "
                    "use update() to clear fields instead."
                )
            if (
                datum.operation == PatchOperation.ADD
                and datum.attribute not in _BULK_ADDABLE_ATTRIBUTES
            ):
                raise ValueError(
                    f"Lot {updated.id}: update_many cannot set {datum.attribute} on a lot "
                    "that does not already have one; use update() instead."
                )
        if len(patch_data.data) > _BULK_UPDATE_MAX_ATTRIBUTES:
            raise ValueError(
                f"Lot {updated.id}: update_many accepts at most "
                f"{_BULK_UPDATE_MAX_ATTRIBUTES} changed fields per lot; "
                "use update() for larger changes instead."
            )
        return {
            "id": updated.id,
            "notes": notes,
            "data": [d.model_dump(mode="json", by_alias=True) for d in patch_data.data],
        }

    @validate_call
    def update_many(self, *, lots: list[Lot], notes: str = "Bulk update") -> list[Lot]:
        """Update multiple lots.

        Each lot is changed to match the given state, and lots submitted without
        changes are left untouched. Only the fields listed in Notes can be
        changed this way; anything else raises ValueError rather than being
        silently dropped.

        !!! example
            ```python
            from albert import Albert
            client = Albert()
            lots = client.lots.get_by_ids(ids=["LOTA1", "LOTA2"])
            for lot in lots:
                lot.cost = 42.0
            updated = client.lots.update_many(lots=lots)
            ```

        Parameters
        ----------
        lots : list[Lot]
            The lots carrying the desired changes. Each ``id`` identifies the lot
            to update.
        notes : str, optional
            A note recorded against each changed lot. Defaults to "Bulk update".

        Returns
        -------
        list[Lot]
            The refreshed lots. Order is not guaranteed to match the input list.

        Raises
        ------
        AlbertPartialError
            If only some changes were applied. The error carries the applied
            (``created_items``) and rejected (``failed_items``) entries.
        NotFoundError
            If a lot ID does not exist.
        ValueError
            If a lot carries changes update_many cannot apply: an unsupported
            field, a cleared field, a first-time ``expiration_date``, or more
            than four changed fields on one lot. Update those lots one at a
            time with [`update`][albert.collections.lots.LotCollection.update]
            instead.

        Notes
        -----
        The following fields can be updated: ``cost``, ``expiration_date``,
        ``inventory_on_hand``, ``status``, ``storage_location``. For any other
        field, use [`update`][albert.collections.lots.LotCollection.update].

        Unlike [`update`][albert.collections.lots.LotCollection.update], a field
        cannot be cleared here; setting a field to ``None`` raises ValueError.
        ``expiration_date`` can only be changed on lots that already have one,
        and ``status`` can only be changed to active or quarantined (use
        [`delete_many`][albert.collections.lots.LotCollection.delete_many] to
        soft-retire lots). One lot can carry at most four field changes.

        If an error occurs partway through, earlier changes are not rolled back.
        """
        if not lots:
            return []
        ids = [lot.id for lot in lots]
        existing_by_id = {lot.id: lot for lot in self.get_by_ids(ids=ids)}
        items = []
        for lot in lots:
            existing_lot = existing_by_id.get(lot.id)
            if existing_lot is None:
                # Raises NotFoundError, matching update() on an unknown ID.
                existing_lot = self.get_by_id(id=lot.id)
            entry = self._generate_bulk_update_item(
                existing=existing_lot, updated=lot, notes=notes
            )
            if entry is not None:
                items.append(entry)
        for i in range(0, len(items), _BULK_UPDATE_MAX_ITEMS):
            response = self.session.patch(
                self.base_path, json=items[i : i + _BULK_UPDATE_MAX_ITEMS]
            )
            self._raise_on_partial_update(response)
        return self.get_by_ids(ids=ids)
