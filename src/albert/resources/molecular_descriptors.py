from enum import Enum

from pydantic import Field

from albert.core.base import BaseAlbertModel


class MolecularDescriptorMixingBasis(str, Enum):
    """Averaging basis for combining the descriptor values of an item's constituents.

    ``mass`` averages by mass fraction. ``mole`` averages by mole fraction,
    converting with each constituent's average molar mass.
    """

    MASS = "mass"
    MOLE = "mole"


class MolecularDescriptorItemReason(str, Enum):
    """Why nothing could be calculated for an inventory item.

    ``noStructure``: no constituent has a structure, which includes consumables
    and equipment. ``formulaNotSupported``: the item is a formula whose
    composition is not calculated. ``tooManyComponents``: the composition has
    more rows than one calculation averages. ``invalidStructure``: a stored
    structure does not parse. ``moleculeTooLarge``: a constituent is over the
    atom limit. ``molarMassUnavailable``: the mole basis cannot convert a
    constituent.
    """

    NO_STRUCTURE = "noStructure"
    FORMULA_NOT_SUPPORTED = "formulaNotSupported"
    TOO_MANY_COMPONENTS = "tooManyComponents"
    INVALID_STRUCTURE = "invalidStructure"
    MOLECULE_TOO_LARGE = "moleculeTooLarge"
    MOLAR_MASS_UNAVAILABLE = "molarMassUnavailable"


class MolecularDescriptorOmittedReason(str, Enum):
    """Why one descriptor has no value for an inventory item.

    ``notMixable``: the descriptor cannot be averaged over a composition.
    ``componentFailed``: the calculation failed for a constituent.
    """

    NOT_MIXABLE = "notMixable"
    COMPONENT_FAILED = "componentFailed"


class MolecularDescriptorValue(BaseAlbertModel):
    """One averaged descriptor value of an inventory item."""

    descriptor_id: str = Field(alias="descriptorId")
    """Descriptor id, as the descriptor catalog names it (for example ``MolecularWeight``)."""

    value: float | list[float]
    """The averaged value: a number, or a list of numbers for a small vector descriptor."""

    unit: str | None = Field(default=None)
    """Unit of ``value``, or null when the descriptor has no unit."""


class OmittedMolecularDescriptor(BaseAlbertModel):
    """A descriptor that has no value for an inventory item, with the reason."""

    descriptor_id: str = Field(alias="descriptorId")
    """Descriptor id, as the descriptor catalog names it."""

    reason: MolecularDescriptorOmittedReason
    """Why the descriptor has no value."""


class MolecularDescriptorValuesResult(BaseAlbertModel):
    """The descriptor values of one inventory item."""

    inventory_id: str = Field(alias="inventoryId")
    """The inventory item these values belong to (format ``INV...``)."""

    coverage: float
    """Fraction of the item's mass that resolved to a structure, 0 to 1. Values average over the resolved part only."""

    values: list[MolecularDescriptorValue]
    """The averaged descriptor values. Empty when nothing could be calculated."""

    omitted: list[OmittedMolecularDescriptor]
    """Descriptors with no value, each with its reason."""

    reason: MolecularDescriptorItemReason | None = Field(default=None)
    """Set when nothing could be calculated for the item; ``values`` and ``omitted`` are then empty."""

    failed_cas_ids: list[str] | None = Field(default=None, alias="failedCasIds")
    """The CAS ids of the constituents that caused ``reason``, when the calculation names them."""


class MolecularDescriptorMixing(BaseAlbertModel):
    """The mixing a calculation applied."""

    basis: MolecularDescriptorMixingBasis
    """The averaging basis."""


class MolecularDescriptorValues(BaseAlbertModel):
    """The descriptor values of the requested inventory items."""

    results: list[MolecularDescriptorValuesResult]
    """One entry per requested inventory item, in the order requested."""

    mixing: MolecularDescriptorMixing
    """The mixing the calculation applied."""
