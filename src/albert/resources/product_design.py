from typing import Any

from pydantic import Field, field_validator

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import InventoryId


class CasLevelSubstance(BaseAlbertModel):
    """A single CAS-level substance in an unpacked product's composition."""

    cas_primary_key_id: str | None = Field(default=None, alias="casPrimaryKeyId")
    """Internal key identifying the CAS record for this substance."""

    cas_id: str | None = Field(default=None, alias="casID")
    """The CAS identifier for the substance (registry number or ``CAS...`` id)."""

    substance_id: str | None = Field(default=None, alias="substanceId")
    """The Regulatory DB substance identifier for this CAS entry.

    Prefer this over ``cas_id`` when looking a substance up in the Regulatory DB
    (see [`SubstanceV4Collection`][albert.collections.substance_v4.SubstanceV4Collection]):
    a single CAS number can map to more than one substance record, so the substance
    ID is the precise key."""

    albert_id: str | None = Field(default=None, alias="albertId")
    """The Inventory ID of the ingredient this substance was unpacked from."""

    amount: float | None = Field(default=None)
    """The amount of this substance in the unpacked composition."""

    min: float | None = Field(default=None)
    """The minimum proportion of this substance in the unpacked composition."""

    target: float | None = Field(default=None)
    """The target proportion of this substance in the unpacked composition."""

    aggregated_func: list[Any] | None = Field(default=None, alias="aggregatedFunc")
    """Aggregated function values associated with this substance, when present."""


class NormalizedCAS(BaseAlbertModel):
    """A CAS entry with its normalized proportion in the unpacked product."""

    name: str | None = Field(default=None)
    """The name of the CAS substance."""

    value: float | None = Field(default=None)
    """The normalized amount of this CAS substance in the product."""

    albert_id: str | None = Field(default=None, alias="albertId")
    """The Albert identifier for the CAS record."""

    smiles: str | None = Field(default=None)
    """The SMILES string describing the substance's chemical structure."""


class UnpackedInventorySDS(BaseAlbertModel):
    """Safety data sheet (SDS) and regulatory details for an unpacked ingredient."""

    albert_id: str | None = Field(default=None, alias="albertId")
    """The Albert identifier this SDS information belongs to."""

    value: float | None = Field(default=None)
    """The amount associated with this SDS entry."""

    sds_class: str | None = Field(default=None, alias="class")
    """The SDS hazard classification."""

    un_number: str | None = Field(default=None, alias="unNumber")
    """The UN number used for transport / regulatory classification."""


class UnpackedCasInfo(BaseAlbertModel):
    """CAS composition detail for an ingredient in an unpacked product."""

    id: str | None = Field(default=None)
    """The Albert identifier for the CAS record."""

    cas_id: str | None = Field(default=None, alias="casID")
    """The CAS identifier for this row, when distinct from ``id`` (e.g. unknown CAS placeholders)."""

    substance_id: str | None = Field(default=None, alias="substanceId")
    """The Regulatory DB substance identifier for this CAS entry."""

    name: str | None = Field(default=None)
    """The name of the CAS substance."""

    min: float | None = Field(default=None)
    """The minimum proportion of this substance in the ingredient."""

    max: float | None = Field(default=None)
    """The maximum proportion of this substance in the ingredient."""

    number: str | None = Field(default=None)
    """The CAS registry number (e.g. ``"7732-18-5"``)."""

    cas_average: float | None = Field(default=None, alias="casAvg")
    """The averaged CAS proportion."""

    cas_min_average: float | None = Field(default=None, alias="casMinAvg")
    """The minimum averaged CAS proportion."""

    cas_target_average: float | None = Field(default=None, alias="casTargetAvg")
    """The target averaged CAS proportion."""

    cas_sum: float | None = Field(default=None, alias="casSum")
    """The summed CAS proportion."""

    min_sum: float | None = Field(default=None, alias="minSum")
    """The summed minimum CAS proportion."""

    target_sum: float | None = Field(default=None, alias="targetSum")
    """The summed target CAS proportion."""

    cas_smiles: str | None = Field(default=None, alias="casSmiles")
    """The SMILES string for this CAS constituent."""

    aggregated_func: list[Any] | None = Field(default=None, alias="aggregatedFunc")
    """Aggregated function values associated with this CAS constituent."""


class UnpackedInventoryListItem(BaseAlbertModel):
    """A single direct ingredient entry linking a formula cell to an item.

    Represents one row/column position in the unpacked formula together with the
    inventory item at that position and its amount. Entries describe one level of
    the formula only; an entry whose item is itself a formula is not expanded, so
    summing entries does not give an ingredient's total amount across nested
    formulas."""

    row_inventory_id: str | None = Field(default=None, alias="rowInventoryId")
    """The Inventory ID of the item on this row."""

    value: float | None = Field(default=None)
    """The amount contributed by this entry."""

    function_value: list[Any] | None = Field(default=None, alias="functionValue")
    """Function values associated with this formula cell, when present.

    The platform may send a single value instead of a list for a formula cell; a
    single value is wrapped into a one-item list."""

    column_id: str | None = Field(default=None, alias="colId")
    """The identifier of the formula column this entry belongs to."""

    column_inventory_id: str | None = Field(default=None, alias="colInventoryId")
    """The Inventory ID associated with the column."""

    parent_id: str | None = Field(default=None, alias="parentId")
    """The identifier of the parent formula this entry was unpacked from."""

    row_id: str | None = Field(default=None, alias="rowId")
    """The identifier of the row this entry belongs to."""

    @field_validator("function_value", mode="before")
    @classmethod
    def _wrap_single_function_value(cls, v: Any) -> Any:
        if isinstance(v, str):
            return [v]
        return v


class UnpackedInventory(UnpackedInventoryListItem):
    """A fully unpacked ingredient (inventory item) within a product.

    Extends [`UnpackedInventoryListItem`][albert.resources.product_design.UnpackedInventoryListItem] with the item's identity plus its
    resolved SDS information and CAS-level breakdown."""

    id: str | None = Field(default=None)
    """The Inventory ID of the ingredient (format ``INV...``)."""

    name: str | None = Field(default=None)
    """The name of the ingredient."""

    rsn_number: str | None = Field(default=None, alias="rsnNumber")
    """The RSN (registered substance) number for the ingredient."""

    total_cas_sum: float | None = Field(default=None, alias="totalCasSum")
    """The summed CAS proportion across the ingredient's constituents."""

    sds_info: UnpackedInventorySDS | None = Field(default=None, alias="sdsInfo")
    """The SDS / regulatory details for the ingredient."""

    cas_info: list[UnpackedCasInfo] | None = Field(default=None, alias="casInfo")
    """The CAS-level composition breakdown for the ingredient."""

    child_cas: list[UnpackedCasInfo] | None = Field(default=None, alias="childCas")
    """Child CAS rows for the ingredient, including unknown-CAS placeholders."""


class UnpackedProductDesign(BaseAlbertModel):
    """The full unpacked composition of a single formulated product.

    Returned by
    [`get_unpacked_products`][albert.collections.product_design.ProductDesignCollection.get_unpacked_products],
    one per formula that was unpacked. Unpacking recursively resolves the
    formulation's ingredient tree into two views: a row-level inventory list (the
    direct worksheet ingredients, some of which may be sub-formulations) and a flat
    CAS-level substance list (fully resolved raw materials with combined weight
    fractions). This object gathers the recursively resolved ingredients
    (``inventories``), the direct ingredient list (``inventory_list``), SDS
    details, and the CAS-level substance rollup."""

    inventories: list[UnpackedInventory] | None = Field(default=None, alias="Inventories")
    """The fully unpacked ingredients making up the product, each with its SDS and CAS breakdown.

    Nested formulas are resolved recursively, so each entry's ``value`` is that
    ingredient's total amount in the product across every level. Use this list to
    answer "how much of ingredient X is in product Y"."""

    inventory_list: list[UnpackedInventoryListItem] | None = Field(
        default=None, alias="inventoryList"
    )
    """The direct (one-level) ingredient entries by formula position.

    Not recursive: sub-formulations appear as single entries and are not expanded.
    For an ingredient's total amount across nested formulas, read
    [`inventories`][albert.resources.product_design.UnpackedProductDesign.inventories]."""

    inventory_sds_list: list[UnpackedInventorySDS] | None = Field(
        default=None, alias="inventorySDSList"
    )
    """The SDS / regulatory details collected across the ingredients."""

    substances: list[CasLevelSubstance] | None = Field(default=None)
    """The formula's substance rows (CAS identifiers, amounts, and related fields)."""

    cas_level_substances: list[CasLevelSubstance] | None = Field(
        default=None, alias="casLevelSubstances"
    )
    """The product's composition expressed as individual CAS-level substances and their amounts."""

    normalized_cas_list: list[NormalizedCAS] | None = Field(
        default=None, alias="normalizedCasList"
    )
    """The CAS substances with their normalized proportions in the product.

    Proportions are adjusted for the purity of each ingredient's CAS constituents,
    so they can differ from the ingredient amounts in
    [`inventories`][albert.resources.product_design.UnpackedProductDesign.inventories]."""


class ProductDesignSearchInventoryLine(BaseAlbertModel):
    """A single ingredient row on a [`ProductDesignSearchItem`][albert.resources.product_design.ProductDesignSearchItem]."""

    id: InventoryId | None = Field(default=None)
    """The Inventory ID of the ingredient (format ``INV...``)."""

    name: str | None = Field(default=None)
    """The name of the ingredient."""


class ProductDesignSearchTag(BaseAlbertModel):
    """A tag attached to a formula hit on the product design grid."""

    tag_id: str | None = Field(default=None, alias="tagId")
    """The Tag ID (format ``TAG...``)."""

    tag_name: str | None = Field(default=None, alias="tagName")
    """The name of the tag."""


class ProductDesignSearchItem(BaseAlbertModel):
    """A lightweight formula hit returned by product design grid search.

    Returned by
    [`search`][albert.collections.product_design.ProductDesignCollection.search],
    this carries only summary fields for fast listing rather than the full
    formula. To retrieve the complete formula, pass ``id`` to
    [`get_by_id`][albert.collections.inventory.InventoryCollection.get_by_id]."""

    id: InventoryId | None = Field(default=None, alias="albertId")
    """The Inventory ID of the formula (format ``INV...``)."""

    name: str | None = Field(default=None)
    """The display name of the formula."""

    inventory: list[ProductDesignSearchInventoryLine] | None = Field(default=None)
    """The ingredient rows of the formula, when returned."""

    tags: list[ProductDesignSearchTag] | None = Field(default=None)
    """The tags attached to the formula, when returned."""
