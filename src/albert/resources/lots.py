from enum import Enum
from typing import Any

from pydantic import Field, NonNegativeFloat, field_serializer, field_validator, model_validator

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import InventoryId, LotId, WorkflowId
from albert.core.shared.models.base import BaseResource
from albert.core.shared.types import MetadataItem, SerializeAsEntityLink
from albert.resources._mixins import HydrationMixin
from albert.resources.inventory import InventoryCategory, InventoryDensity
from albert.resources.locations import Location
from albert.resources.storage_locations import StorageLocation
from albert.resources.users import User


class LotStatus(str, Enum):
    """The lifecycle status of a lot.

    Attributes
    ----------
    ACTIVE
        The lot is in normal use.
    INACTIVE
        The lot is no longer in use.
    QUARANTINED
        The lot is held back from use (e.g. pending inspection).
    """

    ACTIVE = "active"
    INACTIVE = "inactive"
    QUARANTINED = "quarantined"


class LotAdjustmentAction(str, Enum):
    """How a quantity adjustment is applied to a lot's inventory on hand.

    Used with [`adjust`][albert.collections.lots.LotCollection.adjust].

    Attributes
    ----------
    ADD
        Increase inventory on hand by the given quantity.
    SUBTRACT
        Decrease inventory on hand by the given quantity.
    SET
        Set inventory on hand to exactly the given quantity.
    ZERO
        Set inventory on hand to zero.
    """

    ADD = "ADD"
    SUBTRACT = "SUBTRACT"
    SET = "SET"
    ZERO = "ZERO"


class InventoryOnHandFilter(str, Enum):
    """Filter lots by inventory on hand relative to zero.

    Used with [`get_all`][albert.collections.lots.LotCollection.get_all].

    Attributes
    ----------
    LTE_ZERO
        On hand is less than or equal to zero.
    GT_ZERO
        On hand is greater than zero.
    EQ_ZERO
        On hand equals zero.
    """

    LTE_ZERO = "lteZero"
    GT_ZERO = "gtZero"
    EQ_ZERO = "eqZero"


class LotVolumeUnit(str, Enum):
    """The volume unit used when entering lot quantities.

    Attributes
    ----------
    MILLILITER
        Milliliters (mL).
    LITER
        Liters (L).
    GALLON
        Gallons (Gal).
    """

    MILLILITER = "mL"
    LITER = "L"
    GALLON = "Gal"


class LotWorkflowLink(BaseAlbertModel):
    """A workflow associated with a lot."""

    id: str
    """The workflow ID (format ``WFL...``)."""

    category: str | None = None
    """Workflow category (e.g. ``FINAL``)."""


class Lot(BaseResource):
    """A specific physical batch or quantity of an Inventory Item.

    A Lot represents one received shipment or produced amount of a parent
    Inventory Item (identified by ``inventory_id``), tracking batch-specific
    details such as how much is currently on hand, where it is stored, its cost,
    and who owns it. Lots are managed through the Lot collection
    ([`LotCollection`][albert.collections.lots.LotCollection], accessed as
    ``client.lots``); their parent items live in the Inventory collection
    ([`InventoryCollection`][albert.collections.inventory.InventoryCollection]). A ``lot_id``
    is used throughout property data to scope results to a single batch.

    A lot's own ID has the format ``LOT...``; its parent ``inventory_id`` has the
    format ``INV...``.

    !!! example
        ```python
        from albert import Albert
        from albert.core.shared.models.base import EntityLink
        from albert.resources.lots import Lot, LotVolumeUnit

        client = Albert()

        # Regular mass-based lot
        lot = Lot(
            inventory_id="INVA9999999",
            storage_location=EntityLink(id="STL9999999"),
            initial_quantity=10.0,
            inventory_on_hand=10.0,
            cost=50.0,
            manufacturer_lot_number="MLN-001",
        )
        created = client.lots.create(lots=[lot])

        # Volume-based lot
        volume_lot = Lot(
            inventory_id="INVA8888888",
            storage_location=EntityLink(id="STL9999999"),
            initial_quantity=100.0,
            inventory_on_hand=100.0,
            initial_quantity_l=127.39,
            entry_unit=LotVolumeUnit.LITER,
            cost=80.0,
            cost_l=62.8,
            manufacturer_lot_number="MLN-002",
        )
        created_volume = client.lots.create(lots=[volume_lot])
        ```

    Notes
    -----
    Fields required when creating a lot via
    [`create`][albert.collections.lots.LotCollection.create] depend on the path:

    - **Regular lot** (no ``task_id``): ``inventory_id``, ``storage_location``,
      ``initial_quantity``, and ``inventory_on_hand`` (usually the same value as
      ``initial_quantity``). When the parent Inventory Item is ``RawMaterials``,
      ``cost`` and ``manufacturer_lot_number`` are also required.
    - **Task lot** (``task_id`` set, batch / ``Formulas`` path): ``inventory_id``
      and ``location`` (not ``storage_location``).
    - **Volume lot** (parent item has ``unit_category="volume"``): caller must
      still provide mass ``initial_quantity`` and ``inventory_on_hand``;
      ``initial_quantity_l``, ``entry_unit``, ``cost_l``, and ``density`` are
      optional extensions. Neither the SDK nor the server converts between mass
      and volume units; callers must ensure mass equals volume multiplied by density.
    """

    action: str | None = Field(default=None)
    """Internal marker for the operation that produced the lot (e.g. a split). Not typically set by callers."""

    id: LotId | None = Field(None, alias="albertId")
    """The lot's Albert ID (format ``LOT...``). Assigned by Albert; present on lots retrieved from the platform."""

    inventory_id: InventoryId = Field(alias="parentId")
    """The Albert ID of the parent Inventory Item this lot is a batch of.

    Required when creating a lot.
    """

    task_id: str | None = Field(default=None, alias="taskId")
    """The Albert ID of the Task that produced this lot, if it came from one.

    When set, creation follows the task / batch (``Formulas``) path: provide
    ``location`` instead of ``storage_location``.
    """

    workflow_id: WorkflowId | None = Field(default=None, alias="workflowId")
    """The Albert ID of the workflow associated with this lot (format ``WFL...``).

    Ignored when creating a lot. Can be set via
    [`update`][albert.collections.lots.LotCollection.update].
    """

    workflows: list[LotWorkflowLink] | None = Field(
        default=None, alias="Workflows", exclude=True, frozen=True
    )
    """Workflow associations for this lot. Read-only; use ``workflow_id``."""

    expiration_date: str | None = Field(None, alias="expirationDate")
    """The date the lot expires, in ``YYYY-MM-DD`` format."""

    manufacturer_lot_number: str | None = Field(None, alias="manufacturerLotNumber")
    """The manufacturer's own lot number for this batch.

    Required when creating a lot whose parent Inventory Item is ``RawMaterials``
    (and ``task_id`` is not set). Optional on read and update.
    """

    storage_location: SerializeAsEntityLink[StorageLocation] | None = Field(
        alias="StorageLocation", default=None
    )
    """The specific place within a location where the lot is stored (e.g. a bin, cabinet, or hood).

    When creating or updating, pass an [`EntityLink`][albert.core.shared.models.base.EntityLink]
    with the storage location ID (format ``STL...``), or a fully populated
    [`StorageLocation`][albert.resources.storage_locations.StorageLocation].
    Do not construct ``StorageLocation`` with only ``id``/``name``; ``location`` is required
    on that model.
    """

    pack_size: str | None = Field(None, alias="packSize")
    """The pack size of the lot, used to calculate cost per unit."""

    initial_quantity: float | None = Field(default=None, alias="initialQuantity")
    """The quantity the lot started with, in the parent item's units.

    For mass items (``parent_unit="mass"``) this is in **kilograms**: 10 kg is
    ``10`` and 500 g is ``0.5``. Required when creating a non-task lot (no
    ``task_id``).
    """

    cost: NonNegativeFloat | None = Field(default=None)
    """The cost of the lot.

    Required when creating a lot whose parent Inventory Item is ``RawMaterials``
    (and ``task_id`` is not set). Optional on read and update.
    """

    inventory_on_hand: float = Field(alias="inventoryOnHand")
    """The quantity currently in stock, in the parent item's units.

    For mass items (``parent_unit="mass"``) this is in **kilograms** (10 kg is
    ``10``, not ``10000``). Required when creating a non-task lot; set to the
    starting stock (usually the same value as ``initial_quantity``). After creation, change it with
    [`adjust`][albert.collections.lots.LotCollection.adjust] rather than by
    editing directly.
    """

    initial_quantity_l: NonNegativeFloat | None = Field(default=None, alias="initialQuantityL")
    """The initial quantity in litres for a volume-based lot.

    Optional. Only honoured when the parent inventory item has ``unit_category="volume"``.
    No conversion is performed by the SDK or server; the value must already be in litres.
    Mass ``initial_quantity`` and ``inventory_on_hand`` are still required.
    """

    entry_unit: LotVolumeUnit | None = Field(default=None, alias="entryUnit")
    """The unit in which quantity was entered at creation (mL, L, or Gal).

    Label only; neither the SDK nor the server converts values based on this field.
    """

    entry_cost_unit: str | None = Field(default=None, alias="entryCostUnit")
    """The unit in which cost was entered at creation (e.g. ``"$/L"``, ``"$/Gal"``).

    Label only; neither the SDK nor the server converts values based on this field.
    """

    cost_l: NonNegativeFloat | None = Field(default=None, alias="costL")
    """The volume-primary cost in $/L for a volume-based lot.

    Optional. Only honoured when the parent inventory item has ``unit_category="volume"``.
    No conversion is performed by the SDK or server; the value must already be in $/L.
    Mass ``cost`` ($/kg) is still required.
    """

    density: InventoryDensity | None = Field(default=None)
    """The density in g/mL for this lot.

    Optional. When omitted, falls back to the parent inventory item's density.
    Fixed at creation and cannot be changed afterward.
    """

    owner: list[SerializeAsEntityLink[User]] | None = Field(default=None, alias="Owner")
    """The user(s) who own the lot. A lot may have at most one owner."""

    lot_number: str | None = Field(None, alias="lotNumber")
    """The lot's number within Albert."""

    external_barcode_id: str | None = Field(None, alias="externalBarcodeId")
    """An external barcode ID for the lot."""

    metadata: dict[str, MetadataItem] | None = Field(alias="Metadata", default=None)
    """Custom field values for the lot. Allowed keys and values are defined by the Custom Fields configuration."""

    notes: str | None = Field(default=None)
    """Free-text notes on the lot.

    Not saved when creating a lot; manage lot notes through the Notes collection
    ([`NotesCollection`][albert.collections.notes.NotesCollection], accessed as
    ``client.notes``).
    """
    # because quarantined is an allowed Lot status, we need to extend the normal status

    status: LotStatus | None = Field(default=None, exclude=True)
    """The lot's lifecycle status.

    The platform supports changing active lots to quarantined and quarantined lots to
    active through [`update`][albert.collections.lots.LotCollection.update] and
    [`update_many`][albert.collections.lots.LotCollection.update_many]. It rejects
    changing status to inactive through either method. Use
    [`delete`][albert.collections.lots.LotCollection.delete] to soft-retire a lot.
    Soft-retired lots remain retrievable by ID and can be restored with
    [`reactivate`][albert.collections.lots.LotCollection.reactivate]. Inactive lots cannot
    be edited.
    """

    location: SerializeAsEntityLink[Location] | None = Field(
        default=None,
        alias="Location",
    )
    """The site/campus the lot is at (may contain multiple buildings, each with many storage locations).

    Required when creating a task lot (``task_id`` set). Read-only on lots returned
    from GET; use ``storage_location`` for regular (non-task) lot creation.
    """

    has_notes: bool | None = Field(default=None, alias="hasNotes", exclude=True, frozen=True)
    """Whether the lot has notes. Read-only."""

    has_attachments: bool | None = Field(
        default=None,
        alias="hasAttachments",
        exclude=True,
        frozen=True,
    )
    """Whether the lot has attachments. Read-only."""

    parent_name: str | None = Field(default=None, alias="parentName", exclude=True, frozen=True)
    """The name of the parent Inventory Item. Read-only."""

    parent_unit: str | None = Field(default=None, alias="parentUnit", exclude=True, frozen=True)
    """The unit of measure of the parent Inventory Item. Read-only."""

    parent_category: InventoryCategory | None = Field(
        default=None,
        alias="parentIdCategory",
        exclude=True,
        frozen=True,
    )
    """The category of the parent Inventory Item (e.g. ``RawMaterials``). Read-only."""

    barcode_id: str | None = Field(default=None, alias="barcodeId", exclude=True, frozen=True)
    """The barcode ID assigned by Albert. Read-only."""

    task_completion_date: str | None = Field(
        default=None, alias="taskCompletionDate", exclude=True, frozen=True
    )
    """The completion date of the Task that produced the lot. Read-only."""

    inventory_on_hand_l: float | None = Field(
        default=None, alias="inventoryOnHandL", exclude=True, frozen=True
    )
    """The quantity currently in stock in litres for volume-based lots. Read-only."""

    supports_l_gal_toggle: bool | None = Field(
        default=None, alias="supportsLGalToggle", exclude=True, frozen=True
    )
    """Whether the UI offers an L / Gal display toggle. Read-only."""

    @model_validator(mode="before")
    @classmethod
    def populate_workflow_id_from_workflows(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        if data.get("workflowId") or data.get("workflow_id"):
            return data
        workflows = data.get("Workflows") or data.get("workflows")
        if not workflows:
            return data
        final = next(
            (
                w
                for w in workflows
                if (w.get("category") if isinstance(w, dict) else w.category) == "FINAL"
            ),
            None,
        )
        link = final or workflows[0]
        workflow_id = link.get("id") if isinstance(link, dict) else link.id
        return {**data, "workflowId": workflow_id}

    @field_validator("has_notes", mode="before")
    def validate_has_notes(cls, value: Any) -> Any:
        if value == "1":
            return True
        elif value == "0":
            return False
        return value

    @field_validator("has_attachments", mode="before")
    def validate_has_attachments(cls, value: Any) -> Any:
        if value == "1":
            return True
        elif value == "0":
            return False
        return value

    @field_validator("density", mode="before")
    @classmethod
    def coerce_density(cls, value: Any) -> Any:
        if isinstance(value, (int, float, str)) and not isinstance(value, bool):
            return InventoryDensity(value=value)
        return value

    @staticmethod
    def _format_decimal(value: NonNegativeFloat) -> str:
        formatted = format(value, "f")
        if "." in formatted:
            formatted = formatted.rstrip("0").rstrip(".")
        return formatted

    @field_serializer("initial_quantity", return_type=str | None)
    def serialize_initial_quantity(self, initial_quantity: NonNegativeFloat):
        return self._format_decimal(initial_quantity) if initial_quantity is not None else None

    @field_serializer("initial_quantity_l", return_type=str | None)
    def serialize_initial_quantity_l(self, initial_quantity_l: NonNegativeFloat | None):
        return self._format_decimal(initial_quantity_l) if initial_quantity_l is not None else None

    @field_serializer("cost", return_type=str | None)
    def serialize_cost(self, cost: NonNegativeFloat):
        return self._format_decimal(cost) if cost is not None else None

    @field_serializer("cost_l", return_type=str | None)
    def serialize_cost_l(self, cost_l: NonNegativeFloat | None):
        return self._format_decimal(cost_l) if cost_l is not None else None

    @field_serializer("density", return_type=str | None)
    def serialize_density(self, density: InventoryDensity | None):
        return self._format_decimal(density.value) if density is not None else None

    @field_serializer("inventory_on_hand", return_type=str)
    def serialize_inventory_on_hand(self, inventory_on_hand: NonNegativeFloat):
        return self._format_decimal(inventory_on_hand)


class LotSearchItem(BaseAlbertModel, HydrationMixin[Lot]):
    """Lightweight, partial view of a [`Lot`][albert.resources.lots.Lot] returned by search.

    Returned by [`search`][albert.collections.lots.LotCollection.search]. It carries
    only the most commonly needed fields for fast lookups; call
    `hydrate()` to fetch the full [`Lot`][albert.resources.lots.Lot] when you need every field."""

    id: LotId = Field(alias="albertId")
    """The lot's Albert ID (format ``LOT...``)."""

    inventory_id: InventoryId | None = Field(default=None, alias="parentId")
    """The Albert ID of the parent Inventory Item."""

    parent_name: str | None = Field(default=None, alias="parentName")
    """The name of the parent Inventory Item."""

    parent_unit: str | None = Field(default=None, alias="parentUnit")
    """The unit of measure of the parent Inventory Item."""

    parent_category: InventoryCategory | None = Field(default=None, alias="parentIdCategory")
    """The category of the parent Inventory Item (e.g. ``RawMaterials``)."""

    task_id: str | None = Field(default=None, alias="taskId")
    """The Albert ID of the Task that produced this lot, if any."""

    barcode_id: str | None = Field(default=None, alias="barcodeId")
    """The barcode ID assigned by Albert."""

    expiration_date: str | None = Field(default=None, alias="expirationDate")
    """The date the lot expires, in ``YYYY-MM-DD`` format."""

    manufacturer_lot_number: str | None = Field(default=None, alias="manufacturerLotNumber")
    """The manufacturer's own lot number for this batch."""

    lot_number: str | None = Field(default=None, alias="number")
    """The lot's number within Albert."""
