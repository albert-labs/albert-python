from enum import Enum
from typing import Annotated, Literal

from pydantic import Field

from albert.core.base import BaseAlbertModel


class DescriptorFamily(str, Enum):
    """Feature family a descriptor belongs to.

    A family is a way to ask for a group of descriptors by what they measure.
    ``fingerprints_ml`` is 2214 values per molecule; prefer one fingerprint by
    name. ``shape_3d`` embeds a 3D conformer, which is slower and can fail.
    """

    PHYSICOCHEMICAL = "physicochemical"
    COMPOSITION = "composition"
    FUNCTIONAL_GROUPS = "functional_groups"
    FINGERPRINTS_ML = "fingerprints_ml"
    SHAPE_3D = "shape_3d"


class NumericDescriptorValue(BaseAlbertModel):
    """One numeric descriptor result."""

    type: Literal["numeric"] = "numeric"
    """Value kind. Always ``numeric``."""

    value: float | None
    """The number, or null when the descriptor could not be calculated."""


class NumericListDescriptorValue(BaseAlbertModel):
    """A list of numeric descriptor results, such as a fingerprint."""

    type: Literal["numeric_list"] = "numeric_list"
    """Value kind. Always ``numeric_list``."""

    value: list[float | None]
    """One number per bit or component. An entry is null when it could not be calculated."""


class IntegerDescriptorValue(BaseAlbertModel):
    """One integer descriptor result."""

    type: Literal["integer"] = "integer"
    """Value kind. Always ``integer``."""

    value: int | None
    """The integer, or null when it could not be calculated."""


class IntegerListDescriptorValue(BaseAlbertModel):
    """A list of integer descriptor results."""

    type: Literal["integer_list"] = "integer_list"
    """Value kind. Always ``integer_list``."""

    value: list[int | None]
    """One integer per component. An entry is null when it could not be calculated."""


class BooleanDescriptorValue(BaseAlbertModel):
    """One boolean descriptor result."""

    type: Literal["boolean"] = "boolean"
    """Value kind. Always ``boolean``."""

    value: bool | None
    """The flag, or null when it could not be calculated."""


class StringDescriptorValue(BaseAlbertModel):
    """One string descriptor result."""

    type: Literal["string"] = "string"
    """Value kind. Always ``string``."""

    value: str | None
    """The text, or null when it could not be calculated."""


DescriptorNumber = Annotated[
    NumericDescriptorValue
    | NumericListDescriptorValue
    | IntegerDescriptorValue
    | IntegerListDescriptorValue
    | BooleanDescriptorValue
    | StringDescriptorValue,
    Field(discriminator="type"),
]


class DescriptorInfo(BaseAlbertModel):
    """Catalog entry for one molecular descriptor."""

    name: str
    """Registered descriptor name, used in ``calculate``."""

    dimension: int
    """Number of values this descriptor returns for one molecule."""

    default: bool
    """Whether this descriptor is in the default calculate set."""

    description: str | None
    """What the descriptor measures."""

    families: list[str] = Field(default_factory=list)
    """Feature families this descriptor belongs to. Pass one to ``calculate``."""

    presets: list[str] = Field(default_factory=list)
    """Application preset tags this descriptor belongs to (for example ``surface_asd``).

    Presets are curated task bundles. To apply one, filter the catalog on this field
    and pass the matching names to ``calculate``. They are not valid family values.
    """

    unit: str | None = Field(default=None)
    """Unit shared by every value this descriptor returns."""

    requires_3d: bool = Field(default=False)
    """True when the descriptor embeds a 3D conformer. That is slower and can return null."""


class DescriptorValue(BaseAlbertModel):
    """One calculated descriptor for one molecule."""

    name: str
    """Registered descriptor name."""

    value: DescriptorNumber
    """The calculated value. A null scalar or list component means it could not be calculated."""

    unit: str | None = Field(default=None)
    """Unit of ``value``, the same as the catalog entry for this descriptor."""


class MoleculeDescriptors(BaseAlbertModel):
    """Descriptor values for one molecule."""

    smiles: str
    """The submitted SMILES for this result."""

    descriptors: list[DescriptorValue]
    """One entry per calculated descriptor."""


class DescriptorInfoList(BaseAlbertModel):
    """Catalog response."""

    items: list[DescriptorInfo]
    """The descriptors in the catalog."""


class CalculateDescriptorsResponse(BaseAlbertModel):
    """Calculate response."""

    results: list[MoleculeDescriptors]
    """One entry per input SMILES."""


class MixtureBasis(str, Enum):
    """How a mixture's constituent weights are turned into averaging fractions.

    ``MASS`` (the default) averages by weight fraction, matching how formulation
    features are conventionally mixed. ``MOLE`` averages by number fraction: what
    fraction of molecules is each constituent. It needs each constituent's molecular
    weight, which the service calculates from the SMILES.
    """

    MASS = "mass"
    MOLE = "mole"


class MixtureComponent(BaseAlbertModel):
    """One constituent of a mixture."""

    smiles: str
    """SMILES of the constituent."""

    weight: float = Field(gt=0, allow_inf_nan=False)
    """Relative amount on any consistent scale, such as the percent composition of a raw material."""


class MixtureInput(BaseAlbertModel):
    """One mixture to average descriptors for."""

    id: str | None = Field(default=None)
    """Caller-chosen label for the mixture, such as an InventoryItem ID. Passed back on the result."""

    composition: list[MixtureComponent] = Field(min_length=1)
    """The constituents and their weights."""


class MixtureOmissionReason(str, Enum):
    """Why a descriptor is left out of a mixture's averaged results."""

    NOT_MIXABLE = "notMixable"
    """The descriptor is a ratio or other intensive quantity and cannot be averaged over a mixture."""

    COMPONENT_FAILED = "componentFailed"
    """The value could not be calculated for at least one constituent."""


class MixtureFailureReason(str, Enum):
    """Why no values could be calculated for a mixture."""

    INVALID_STRUCTURE = "invalidStructure"
    """A constituent SMILES is not a valid structure."""

    MOLECULE_TOO_LARGE = "moleculeTooLarge"
    """A constituent molecule is too large to calculate."""

    MOLAR_MASS_UNAVAILABLE = "molarMassUnavailable"
    """On the mole basis, a constituent's molar mass could not be calculated."""


class OmittedDescriptor(BaseAlbertModel):
    """A descriptor left out of a mixture's averaged results, with the reason."""

    name: str
    """The descriptor's catalog name."""

    reason: MixtureOmissionReason
    """Why the descriptor was omitted."""


class MixtureDescriptors(BaseAlbertModel):
    """Averaged descriptor values for one mixture."""

    id: str | None
    """The label submitted with the mixture."""

    basis: MixtureBasis
    """The averaging basis that was used."""

    fractions: list[float]
    """The fractions used for averaging, in the order the constituents were submitted. They sum to 1."""

    descriptors: list[DescriptorValue]
    """One entry per averaged descriptor."""

    omitted: list[OmittedDescriptor] = Field(default_factory=list)
    """Descriptors left out of ``descriptors``, each with its reason."""

    reason: MixtureFailureReason | None = None
    """Set when no values could be calculated for this mixture.

    ``fractions``, ``descriptors`` and ``omitted`` are then empty. Other mixtures in the
    same call are unaffected. When a mixture has more than one kind of failure,
    ``INVALID_STRUCTURE`` is reported.
    """

    failed_components: list[int] = Field(default_factory=list)
    """Positions, starting at 0, of the constituents behind ``reason``, in submitted order."""


class CalculateMixturesResponse(BaseAlbertModel):
    """Mixture calculate response."""

    results: list[MixtureDescriptors]
    """One entry per input mixture."""
