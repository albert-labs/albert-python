from __future__ import annotations

import sys
from datetime import datetime
from typing import Annotated, Any, ClassVar, Literal

from pydantic import ConfigDict, Field, model_serializer, model_validator

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import (
    AttributeId,
    DataTemplateId,
    DesignSpaceId,
    InventoryId,
    ParameterGroupId,
    ParameterId,
    ProjectId,
    SmartDatasetId,
    UnitId,
)
from albert.core.shared.models.base import AuditFields, BaseResource
from albert.resources.design_operands import (
    LinearTerm,
    PropertyAggregation,
    TypedDesignModel,
    _kinds,
    _ReadLinearTerm,
    _ReadPropertyAggregation,
    _UnknownKind,
)

if sys.version_info >= (3, 11):  # pragma: no cover (py311+)
    from enum import StrEnum
else:  # pragma: no cover (py311+)
    from enum import Enum

    class StrEnum(str, Enum):
        pass


class DesignSpaceState(StrEnum):
    """Lifecycle of a design space. Orthogonal to its soft-delete ``status``."""

    DRAFT = "draft"
    PUBLISHED = "published"


class IngredientAction(StrEnum):
    """How an ingredient participates in formulations drawn from a design space."""

    MUST_INCLUDE = "mustInclude"
    MAY_INCLUDE = "mayInclude"
    EXCLUDE = "exclude"


class ParameterDataType(StrEnum):
    """The kind of values a design-space parameter takes."""

    NUMERIC = "numeric"
    CATEGORICAL = "categorical"


class DesignSpaceViolationCode(StrEnum):
    """Machine-readable category of a design-space validation finding."""

    INFEASIBLE_DESIGN_SPACE = "infeasible_design_space"
    UNKNOWN_REFERENCE = "unknown_reference"
    INVALID_CONSTRAINT = "invalid_constraint"
    FEASIBILITY_INDETERMINATE = "feasibility_indeterminate"
    DIMENSION_NOT_IN_DATASET = "dimension_not_in_dataset"
    DIMENSION_NOT_MODELLED = "dimension_not_modelled"
    DUPLICATE_CONSTRAINT_SUBJECT = "duplicate_constraint_subject"
    VARIABLE_NOT_DERIVED = "variable_not_derived"
    INTERNAL = "internal"
    UNSUPPORTED_OPERAND = "unsupported_operand"
    EMPTY_LABEL = "empty_label"


class _ParameterConstraintBase(BaseAlbertModel):
    """Base for parameter constraints, keeping ``type`` when serialized with unset-field exclusion.

    Operations are serialized with ``exclude_unset=True``, which would drop the defaulted
    ``type`` discriminator of a constraint built without passing it, and the service
    cannot read a constraint that does not say which kind it is. Re-adding it here
    covers a constraint nested in an operation or passed as an update value.
    """

    # A lenient read instance (a subclass) passed into a request is checked against this
    # strict model again, so content this version does not model is refused, not dropped.
    model_config = ConfigDict(extra="forbid", revalidate_instances="subclass-instances")

    @model_serializer(mode="wrap")
    def _keep_type_discriminator(self, handler):
        """Re-add the defaulted ``type`` field after standard serialization."""
        return {"type": self.type, **handler(self)}


class ContinuousConstraint(_ParameterConstraintBase):
    """A numeric parameter restricted to a range. Either bound may be omitted."""

    type: Literal["continuous"] = "continuous"
    """Constraint kind; fixed to ``continuous``."""

    min: float | None = Field(default=None)
    """Smallest allowed value. Omit for no lower bound."""

    max: float | None = Field(default=None)
    """Largest allowed value. Omit for no upper bound."""


class DiscreteConstraint(_ParameterConstraintBase):
    """A numeric parameter restricted to an explicit set of numbers."""

    type: Literal["discrete"] = "discrete"
    """Constraint kind; fixed to ``discrete``."""

    values: list[float] = Field(min_length=1)
    """The allowed values."""


class CategoricalConstraint(_ParameterConstraintBase):
    """A parameter restricted to an explicit set of category labels."""

    type: Literal["categorical"] = "categorical"
    """Constraint kind; fixed to ``categorical``."""

    values: list[str] = Field(min_length=1)
    """The allowed category labels."""


ParameterConstraint = Annotated[
    ContinuousConstraint | DiscreteConstraint | CategoricalConstraint,
    Field(discriminator="type"),
]
"""The allowed values of a design-space parameter: a continuous range, a discrete set
of numbers, or a set of categories."""


class UnknownParameterConstraint(_UnknownKind):
    """A parameter constraint of a kind this SDK version does not know yet.

    Only appears in design spaces read from the service: a space written by a newer
    release parses with this model in place of the constraint instead of failing, and the
    constraint keeps every key it carried. Requests never accept it.
    """

    _known_kinds: ClassVar[frozenset[str]] = _kinds(ParameterConstraint)
    _noun: ClassVar[str] = "constraint"


class _ReadContinuousConstraint(ContinuousConstraint):
    """A continuous constraint read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")


class _ReadDiscreteConstraint(DiscreteConstraint):
    """A discrete constraint read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")


class _ReadCategoricalConstraint(CategoricalConstraint):
    """A categorical constraint read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")


ParameterConstraintRead = Annotated[
    Annotated[
        _ReadContinuousConstraint | _ReadDiscreteConstraint | _ReadCategoricalConstraint,
        Field(discriminator="type"),
    ]
    | UnknownParameterConstraint,
    Field(union_mode="left_to_right"),
]
"""A parameter constraint as read from the service. A known kind parses to its model (an
instance of ``ContinuousConstraint``, ``DiscreteConstraint`` or ``CategoricalConstraint``)
and keeps fields this version does not model; an unknown kind parses to
``UnknownParameterConstraint``."""


class IngredientEntry(BaseAlbertModel):
    """An ingredient dimension of a design space: its action plus fraction bounds."""

    action: IngredientAction
    """``mustInclude`` pins the ingredient into every formulation, ``mayInclude`` leaves
    it optional, and ``exclude`` bans it. An excluded ingredient keeps its ``min`` and
    ``max``, but they are not applied while it is excluded; they apply again once the
    action changes back to ``mayInclude`` or ``mustInclude``."""

    min: float | None = Field(default=None, ge=0, le=1)
    """Fraction lower bound (0 to 1)."""

    max: float | None = Field(default=None, ge=0, le=1)
    """Fraction upper bound (0 to 1)."""

    rationale: str | None = Field(default=None)
    """Why the ingredient is bounded this way, in the author's words."""


class ParameterRef(BaseAlbertModel):
    """The structured identity of a parameter: where it lives, and in what unit."""

    parameter_id: ParameterId = Field(alias="parameterId")
    """The parameter (format ``PRM...``)."""

    data_template_id: DataTemplateId | None = Field(default=None, alias="dataTemplateId")
    """The data template (format ``DAT...``) the parameter belongs to. Exactly one of
    ``data_template_id`` / ``parameter_group_id`` is set."""

    parameter_group_id: ParameterGroupId | None = Field(default=None, alias="parameterGroupId")
    """The parameter group (format ``PRG...``) the parameter belongs to. Exactly one of
    ``data_template_id`` / ``parameter_group_id`` is set."""

    unit_id: UnitId | None = Field(default=None, alias="unitId")
    """The unit (format ``UNI...``) the parameter is expressed in; ``None`` when the
    parameter is unit-less."""


class ParameterEntry(BaseAlbertModel):
    """A parameter dimension of a design space: its identity plus allowed values.

    Read from the service only (requests use ``ParameterAssignment``). Fields this version
    does not model are kept as extra fields.
    """

    model_config = ConfigDict(extra="allow")

    ref: ParameterRef
    """The parameter's structured identity."""

    data_type: ParameterDataType = Field(alias="dataType")
    """Whether the parameter is numeric or categorical."""

    constraint: ParameterConstraintRead
    """The values the parameter may take inside the space. A kind this version does not
    know yet parses to ``UnknownParameterConstraint``."""

    rationale: str | None = Field(default=None)
    """Why the parameter is bounded this way, in the author's words."""


class LabelDefinition(BaseAlbertModel):
    """A local label: a named group of ingredients defined on the design space itself.

    Keyed by a ``local:...`` ID in ``labels``. Constraints and descriptors name it in
    place of a platform tag (``TAG...``).
    """

    model_config = ConfigDict(extra="forbid", revalidate_instances="subclass-instances")

    name: str = Field(min_length=1)
    """Display name of the label."""

    members: list[InventoryId]
    """The inventory IDs (format ``INV...``) in the label. An empty label is allowed and
    reported as an ``empty_label`` warning."""


class _ReadLabelDefinition(LabelDefinition):
    """A local label read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")


class _DesignSpaceConstraintBase(TypedDesignModel):
    """Fields every design-space constraint carries."""

    name: str | None = Field(default=None)
    """Optional display name of the constraint."""

    rationale: str | None = Field(default=None)
    """Why the constraint exists, in the author's words."""


class LabelConstraint(_DesignSpaceConstraintBase):
    """Fraction and count bounds on a label's members. Keyed ``CONLB...``.

    At most one label constraint may name a given label.
    """

    type: Literal["label"] = "label"
    """Constraint kind; fixed to ``label``."""

    label: str
    """A platform tag (format ``TAG...``) or a local label key (``local:...``)."""

    action: IngredientAction
    """How the label's members participate, as on an ingredient."""

    min_fraction: float | None = Field(default=None, ge=0, le=1, alias="minFraction")
    """Smallest combined fraction of the members (0 to 1)."""

    max_fraction: float | None = Field(default=None, ge=0, le=1, alias="maxFraction")
    """Largest combined fraction of the members (0 to 1)."""

    min_count: int | None = Field(default=None, ge=0, alias="minCount")
    """Fewest members in one formulation."""

    max_count: int | None = Field(default=None, ge=0, alias="maxCount")
    """Most members in one formulation."""


class RatioSide(BaseAlbertModel):
    """One side of an ingredient ratio: exactly one of an ingredient or a label."""

    model_config = ConfigDict(extra="forbid", revalidate_instances="subclass-instances")

    ingredient: InventoryId | None = Field(default=None)
    """The inventory ID (format ``INV...``) of the ingredient."""

    label: str | None = Field(default=None)
    """A platform tag (format ``TAG...``) or a local label key (``local:...``)."""

    @model_validator(mode="after")
    def _exactly_one(self) -> RatioSide:
        """Require exactly one of ``ingredient`` and ``label``."""
        if (self.ingredient is None) == (self.label is None):
            raise ValueError("RatioSide needs exactly one of ingredient or label.")
        return self


class RatioConstraint(_DesignSpaceConstraintBase):
    """Bounds on ``numerator / (constant * denominator)``. Keyed ``CONRT...``."""

    type: Literal["ratio"] = "ratio"
    """Constraint kind; fixed to ``ratio``."""

    numerator: RatioSide
    """The ingredient or label on top."""

    denominator: RatioSide
    """The ingredient or label below."""

    constant: float = Field(default=1.0)
    """Scales the denominator."""

    min: float | None = Field(default=None)
    """Smallest allowed ratio."""

    max: float | None = Field(default=None)
    """Largest allowed ratio."""


class PropertyConstraint(_DesignSpaceConstraintBase):
    """Bounds on one aggregated inventory property of the formulation. Keyed ``CONPR...``."""

    type: Literal["property"] = "property"
    """Constraint kind; fixed to ``property``."""

    aggregation: PropertyAggregation
    """The property aggregation to bound."""

    min: float | None = Field(default=None)
    """Smallest allowed value."""

    max: float | None = Field(default=None)
    """Largest allowed value."""


class PropertyRatioConstraint(_DesignSpaceConstraintBase):
    """Bounds on a ratio of two property aggregations. Keyed ``CONPT...``."""

    type: Literal["propertyRatio"] = "propertyRatio"
    """Constraint kind; fixed to ``propertyRatio``."""

    numerator: PropertyAggregation
    """The aggregation on top."""

    denominator: PropertyAggregation
    """The aggregation below."""

    constant: float = Field(default=1.0)
    """Scales the denominator."""

    min: float | None = Field(default=None)
    """Smallest allowed ratio."""

    max: float | None = Field(default=None)
    """Largest allowed ratio."""


class PriceConstraint(_DesignSpaceConstraintBase):
    """Bounds on the formulation's mean ingredient price. Keyed ``CONPC...``."""

    type: Literal["price"] = "price"
    """Constraint kind; fixed to ``price``."""

    location: str | None = Field(default=None)
    """Pricing location. Omit for any location."""

    impute: bool | float | None = Field(default=None)
    """How missing prices are handled: ``True`` fills the mean, a number fills that
    constant, ``False`` fails when a price is missing. Omit to leave it unstated."""

    min: float | None = Field(default=None)
    """Smallest allowed price."""

    max: float | None = Field(default=None)
    """Largest allowed price."""


class LinearCombinationConstraint(_DesignSpaceConstraintBase):
    """Bounds on a weighted sum of quantities. Keyed ``CONLC...``."""

    type: Literal["linearCombination"] = "linearCombination"
    """Constraint kind; fixed to ``linearCombination``."""

    terms: list[LinearTerm] = Field(min_length=1)
    """The ``coefficient * operand`` terms that are summed."""

    min: float | None = Field(default=None)
    """Smallest allowed sum."""

    max: float | None = Field(default=None)
    """Largest allowed sum."""


DesignSpaceConstraint = Annotated[
    LabelConstraint
    | RatioConstraint
    | PropertyConstraint
    | PropertyRatioConstraint
    | PriceConstraint
    | LinearCombinationConstraint,
    Field(discriminator="type"),
]
"""A design-space constraint: bounds that span ingredients, labels or properties."""


class UnknownDesignSpaceConstraint(_UnknownKind):
    """A design-space constraint of a kind this SDK version does not know yet.

    Only appears in design spaces read from the service, and keeps every key it carried.
    Operations never accept it.
    """

    _known_kinds: ClassVar[frozenset[str]] = _kinds(DesignSpaceConstraint)
    _noun: ClassVar[str] = "constraint"


class _ReadRatioSide(RatioSide):
    """A ratio side read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")


class _ReadLabelConstraint(LabelConstraint):
    """A label constraint read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")


class _ReadRatioConstraint(RatioConstraint):
    """A ratio constraint read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")

    numerator: _ReadRatioSide
    """The ingredient or label on top."""

    denominator: _ReadRatioSide
    """The ingredient or label below."""


class _ReadPropertyConstraint(PropertyConstraint):
    """A property constraint read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")

    aggregation: _ReadPropertyAggregation
    """The property aggregation to bound."""


class _ReadPropertyRatioConstraint(PropertyRatioConstraint):
    """A property-ratio constraint read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")

    numerator: _ReadPropertyAggregation
    """The aggregation on top."""

    denominator: _ReadPropertyAggregation
    """The aggregation below."""


class _ReadPriceConstraint(PriceConstraint):
    """A price constraint read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")


class _ReadLinearCombinationConstraint(LinearCombinationConstraint):
    """A weighted-sum constraint read from the service, keeping unknown fields."""

    model_config = ConfigDict(extra="allow")

    terms: list[_ReadLinearTerm] = Field(min_length=1)
    """The ``coefficient * operand`` terms that are summed."""


DesignSpaceConstraintRead = Annotated[
    Annotated[
        _ReadLabelConstraint
        | _ReadRatioConstraint
        | _ReadPropertyConstraint
        | _ReadPropertyRatioConstraint
        | _ReadPriceConstraint
        | _ReadLinearCombinationConstraint,
        Field(discriminator="type"),
    ]
    | UnknownDesignSpaceConstraint,
    Field(union_mode="left_to_right"),
]
"""A design-space constraint as read from the service. A known kind parses to its model
(an instance of ``LabelConstraint``, ``RatioConstraint`` and so on) and keeps fields this
version does not model; an unknown kind parses to ``UnknownDesignSpaceConstraint``."""


class _DesignRecord(BaseResource):
    """A stored design record read from the service, keeping fields this version does not
    model as extra fields."""

    model_config = ConfigDict(extra="allow")

    @model_validator(mode="before")
    @classmethod
    def _keep_the_id_once(cls, data: Any) -> Any:
        """Keep the ID once, as ``id``: the service sends it as both ``id`` and ``albertId``.

        Without this, ``albertId`` would be kept as an extra field. A record that carries
        only ``albertId`` gets it as ``id``.
        """
        if isinstance(data, dict) and "albertId" in data:
            data = dict(data)
            albert_id = data.pop("albertId")
            data.setdefault("id", albert_id)
        return data


class DesignSpace(_DesignRecord):
    """A design space: the bounded envelope a design run samples formulations from.

    Also called the search space or simply the bounds: which ingredients may or must
    appear, the fraction range of each, the allowed values of parameters, and how many
    ingredients one formulation may carry.

    A space is created as a draft, edited with builder operations, checked for
    feasibility, and published. A published space is frozen; editing one means forking
    it into a new draft.

    Fields this version does not model are kept as extra fields when a space is read.
    """

    id: DesignSpaceId | None = Field(default=None)
    """The unique identifier of the design space (format ``DSP...``)."""

    schema_version: int | None = Field(default=None, alias="schemaVersion")
    """Which document shape the record follows. Not a concurrency counter."""

    name: str | None = Field(default=None, min_length=1)
    """Display name of the design space."""

    description: str | None = Field(default=None)
    """Free-text description of the space's intent."""

    parent_id: ProjectId | None = Field(default=None, alias="parentId")
    """The project (format ``PRO...``) that owns the space and controls access to it."""

    state: DesignSpaceState | None = Field(default=None)
    """Lifecycle state: ``draft`` (editable) or ``published`` (frozen)."""

    published_at: datetime | None = Field(default=None, alias="publishedAt")
    """When the space was published; ``None`` while it is a draft."""

    forked_from_id: DesignSpaceId | None = Field(default=None, alias="forkedFromId")
    """The published design space this draft was forked from, if any."""

    derived_from_id: SmartDatasetId | None = Field(default=None, alias="derivedFromId")
    """The smart dataset (format ``SDT...``) that seeded the first draft, if any.
    Provenance only; the space does not track the dataset afterwards."""

    min_count: int | None = Field(default=None, ge=0, alias="minCount")
    """Least ingredients in one formulation. ``None`` leaves the count unbounded below."""

    max_count: int | None = Field(default=None, ge=0, alias="maxCount")
    """Most ingredients in one formulation. ``None`` leaves the count unbounded above."""

    ingredients: dict[InventoryId, IngredientEntry] | None = Field(default=None)
    """Ingredient dimensions, keyed by inventory ID (format ``INV...``). Empty when absent."""

    parameters: dict[str, ParameterEntry] | None = Field(default=None)
    """Parameter dimensions, keyed by the composite parameter key. Empty when absent."""

    labels: dict[str, _ReadLabelDefinition] | None = Field(default=None)
    """Local labels, keyed by a ``local:...`` ID. Absent on spaces written before beta."""

    constraints: dict[str, DesignSpaceConstraintRead] | None = Field(default=None)
    """Constraints, keyed by a type-prefixed ID the service assigns (``CONLB001``,
    ``CONRT001``, ...). Absent on spaces written before beta."""

    component_index: dict[str, list[str]] | None = Field(
        default=None, alias="componentIndex", frozen=True
    )
    """What references what: each referenced ID (an ingredient, label or parameter) maps
    to the component paths (``<collection>/<key>``) that point at it. Kept up to date by
    the service on every edit; read only."""

    version: int | None = Field(default=None)
    """Optimistic-concurrency counter, checked on every write. Pass it as ``version`` to
    [`apply`][albert.collections.design_spaces.DesignSpaceCollection.apply] to refuse the
    edit if the space has changed since it was read."""

    created: AuditFields | None = Field(default=None, alias="created", frozen=True)
    """Audit fields for the creation of the design space."""

    updated: AuditFields | None = Field(default=None, alias="updated", frozen=True)
    """Audit fields for the last update of the design space."""


class DesignSpaceViolation(BaseAlbertModel):
    """A single design-space validation finding."""

    code: DesignSpaceViolationCode | str = Field(union_mode="left_to_right")
    """Machine-readable category of the finding. A code this version does not know yet is
    kept as a plain string."""

    message: str
    """Human-readable explanation of the finding."""

    target_id: str | None = Field(default=None, alias="targetId")
    """The component or dimension the finding is scoped to, when applicable."""

    components: list[str] | None = Field(default=None)
    """Component paths (``<collection>/<key>``) the finding is attributed to."""

    op_index: int | None = Field(default=None, alias="opIndex")
    """Position, in the ``operations`` passed to ``apply``, of the operation behind the finding.

    Set on findings from [`apply`][albert.collections.design_spaces.DesignSpaceCollection.apply];
    ``None`` when the finding is not tied to an operation.
    """


class DesignSpaceCreated(DesignSpace):
    """A newly created draft design space, with any findings from seeding it."""

    warnings: list[DesignSpaceViolation] = Field(default_factory=list)
    """Non-blocking findings from seeding the draft from a smart dataset: one
    ``variable_not_derived`` per dataset variable left out, with the reason in
    ``message``. Always present; empty for an empty draft."""


class DesignSpaceDescriptions(BaseAlbertModel):
    """Plain-language constraint descriptions and the display names of the ids they use.

    Computed by the platform on every call and never stored. An agent matches a user's
    phrase against ``descriptions`` (after substituting ``names``) to find the constraint
    to edit, since constraint keys are generated and nobody says them.
    """

    descriptions: dict[str, str]
    """One sentence per constraint, keyed by component path (``constraints/<key>``).
    Sentences carry raw platform ids; ``names`` resolves them. Empty when the space has
    no constraints; a constraint the engine cannot read has no entry."""

    names: dict[str, str]
    """The display name of every platform id the design space references, keyed by id.
    An id the platform no longer returns is absent."""


class DesignSpaceValidationResult(BaseAlbertModel):
    """The feasibility check as folded into an apply result."""

    valid: bool
    """Whether the space can produce valid formulations."""

    violations: list[DesignSpaceViolation] = Field(default_factory=list)
    """Blocking and non-blocking findings. Empty when the space is feasible."""


class DesignSpaceValidationResponse(DesignSpaceValidationResult, DesignSpaceDescriptions):
    """Feasibility result for a design space, with the constraint descriptions and names."""


class DesignSpaceSample(DesignSpaceDescriptions):
    """A preview sample of formulations drawn from a design space, with the constraint
    descriptions and names."""

    model_config = ConfigDict(extra="allow")


class DesignReferences(BaseAlbertModel):
    """What uses an ID in a design document, shared by design spaces and model configs."""

    model_config = ConfigDict(extra="allow")

    key: str | None = Field(default=None)
    """The ID that was looked up."""

    present: bool | None = Field(default=None)
    """Whether the document contains the key at all. False for a typo or an ID that is
    not in the document, so check it before reading an empty ``references`` as unused."""

    defined_at: list[str] = Field(default_factory=list, alias="definedAt")
    """Entries (``<collection>/<key>``) where the document itself holds the key, usually
    zero or one."""

    references: list[str] = Field(default_factory=list)
    """Entries (``<collection>/<key>``) that name the key, sorted. Empty when nothing
    does."""


class DesignSpaceReferences(DesignReferences):
    """What references an ID in a design space. Powers safe removal."""


class DesignSpaceInventoryGroup(BaseAlbertModel):
    """A group of ingredients in a design space's effective inventory."""

    key: str
    """The group key: a platform tag (format ``TAG...``) or a local label
    (``local:...``)."""

    members: list[InventoryId]
    """The group's member ingredients (format ``INV...``), limited to the space's own
    ingredients. Empty for a tag a rule references but no ingredient in the space
    carries."""


class DesignSpaceInventoryProperty(BaseAlbertModel):
    """A numeric property carried by a design space's ingredients."""

    key: AttributeId
    """The property's attribute ID (format ``ATR...``). Only numeric properties are
    listed; a property rule cannot use a categorical one."""

    coverage: int
    """How many of the space's ingredients carry a value for the property."""


class DesignSpaceInventoryPrice(BaseAlbertModel):
    """A price column carried by a design space's ingredients."""

    location: str | None = Field(default=None)
    """The price location (format ``LOC...``). ``None`` is the location-independent
    mean price."""

    coverage: int
    """How many of the space's ingredients carry a value for the price."""


class DesignSpaceInventory(BaseAlbertModel):
    """The effective inventory of a design space: its groups, properties and prices.

    Computed by the platform on every call from the live inventory table, so it matches
    what feasibility checks and samples see. These are the options a rule can draw on:
    ``groups`` for label rules, ``properties`` for property rules and ``prices`` for
    price rules.
    """

    groups: list[DesignSpaceInventoryGroup]
    """The space's groups: the platform tags its ingredients carry and its local
    labels, each with its member ingredients."""

    properties: list[DesignSpaceInventoryProperty]
    """The numeric properties the space's ingredients carry, with coverage."""

    prices: list[DesignSpaceInventoryPrice]
    """The space's price columns, one per location plus the mean price, with
    coverage."""

    names: dict[str, str]
    """The display name of every key in the inventory and every id the document
    references, including group members, keyed by id. A property's name carries its
    unit."""


class DesignSpaceApplyResponse(DesignSpaceDescriptions):
    """The result of applying builder operations to a draft design space, with the
    constraint descriptions and names of the result."""

    design_space: DesignSpace = Field(alias="designSpace")
    """The resulting design space."""

    validation: DesignSpaceValidationResult | None = Field(default=None)
    """The feasibility check, present when one was asked for."""

    warnings: list[DesignSpaceViolation] = Field(default_factory=list)
    """Non-blocking findings. Always present; empty when there are none."""

    preview: dict[str, Any] | None = Field(default=None)
    """A sample of formulations, present when a preview was asked for. It carries no
    ``descriptions`` or ``names``; this result carries them once."""


class _DesignSpaceOperationBase(BaseAlbertModel):
    """Base for builder operations, keeping ``op`` when serialized with unset-field exclusion.

    Operations are serialized with ``exclude_unset=True`` so that an explicit ``None``
    (for example a ``setCountBounds`` bound to clear) survives while unset fields are
    dropped. That rule would also drop the defaulted ``op`` discriminator, so it is
    re-added here.
    """

    model_config = ConfigDict(extra="forbid")

    @model_serializer(mode="wrap")
    def _keep_op_discriminator(self, handler):
        """Re-add the defaulted ``op`` field after standard serialization."""
        return {"op": self.op, **handler(self)}


class SetIngredientOperation(_DesignSpaceOperationBase):
    """Upsert an ingredient dimension, carrying its action and fraction bounds."""

    op: Literal["setIngredient"] = "setIngredient"
    """Operation kind; fixed to ``setIngredient``."""

    key: InventoryId
    """The inventory ID (format ``INV...``) of the ingredient to upsert."""

    value: IngredientEntry
    """The ingredient's action and fraction bounds."""


class ParameterAssignment(BaseAlbertModel):
    """The values a ``setParameter`` operation allows on a parameter."""

    model_config = ConfigDict(extra="forbid")

    data_type: ParameterDataType = Field(alias="dataType")
    """Whether the parameter is numeric or categorical."""

    constraint: ParameterConstraint
    """The values the parameter may take inside the space."""

    rationale: str | None = Field(default=None)
    """Why the parameter is bounded this way, in the author's words."""


class SetParameterOperation(_DesignSpaceOperationBase):
    """Upsert a parameter dimension, taking the parts of its identity as fields.

    Exactly one of ``data_template_id`` / ``parameter_group_id`` is set.
    """

    op: Literal["setParameter"] = "setParameter"
    """Operation kind; fixed to ``setParameter``."""

    parameter_id: ParameterId = Field(alias="parameterId")
    """The parameter (format ``PRM...``) to upsert."""

    data_template_id: DataTemplateId | None = Field(alias="dataTemplateId")
    """The data template (format ``DAT...``) the parameter belongs to, or ``None``."""

    parameter_group_id: ParameterGroupId | None = Field(alias="parameterGroupId")
    """The parameter group (format ``PRG...``) the parameter belongs to, or ``None``."""

    unit_id: UnitId | None = Field(alias="unitId")
    """The unit (format ``UNI...``) the parameter is expressed in, or ``None``."""

    value: ParameterAssignment
    """The parameter's data type and allowed values."""


class SetCountBoundsOperation(_DesignSpaceOperationBase):
    """Set or clear a design space's ingredient-count bounds.

    Pass ``None`` for a bound to clear it; leave a bound unset to keep it unchanged.
    """

    op: Literal["setCountBounds"] = "setCountBounds"
    """Operation kind; fixed to ``setCountBounds``."""

    min_count: int | None = Field(default=None, ge=0, alias="minCount")
    """Least ingredients in one formulation; ``None`` clears the bound."""

    max_count: int | None = Field(default=None, ge=0, alias="maxCount")
    """Most ingredients in one formulation; ``None`` clears the bound."""

    @model_validator(mode="after")
    def _at_least_one_bound(self) -> SetCountBoundsOperation:
        """Require at least one bound, since an empty operation changes nothing."""
        if not ({"min_count", "max_count"} & self.model_fields_set):
            raise ValueError(
                "SetCountBoundsOperation needs min_count or max_count "
                "(pass None to clear a bound)."
            )
        return self


class RemoveComponentOperation(_DesignSpaceOperationBase):
    """Remove a component (an ingredient, parameter, label or constraint) from a design space
    by its path."""

    op: Literal["removeComponent"] = "removeComponent"
    """Operation kind; fixed to ``removeComponent``."""

    path: str
    """Component path, ``<collection>/<key>``: ``ingredients``, ``parameters``, ``labels`` or
    ``constraints`` (e.g. ``"ingredients/INV004"``, ``"constraints/CONLB001"``)."""


class UpdateComponentOperation(_DesignSpaceOperationBase):
    """Change one field of a design-space component in place."""

    op: Literal["updateComponent"] = "updateComponent"
    """Operation kind; fixed to ``updateComponent``."""

    path: str
    """Component path, ``<collection>/<key>`` (e.g. ``"ingredients/INV004"``)."""

    field: str
    """The component field to change (e.g. ``"max"``)."""

    value: Any
    """The new value for the field."""


class SetLabelOperation(_DesignSpaceOperationBase):
    """Define or replace a local label: a named group of ingredients."""

    op: Literal["setLabel"] = "setLabel"
    """Operation kind; fixed to ``setLabel``."""

    key: str = Field(pattern=r"^local:.+")
    """The label's local ID, ``local:<name>`` (e.g. ``"local:thickeners"``)."""

    value: LabelDefinition
    """The label's display name and members."""


class SetConstraintOperation(_DesignSpaceOperationBase):
    """Create a constraint, or replace one by its key.

    Leave ``key`` unset to create: the service assigns a type-prefixed key
    (``CONLB001``, ``CONRT001``, ...), returned in the space's ``constraints``. Pass the
    key of an existing constraint of the same kind to replace it.
    """

    op: Literal["setConstraint"] = "setConstraint"
    """Operation kind; fixed to ``setConstraint``."""

    key: str | None = Field(default=None, min_length=1)
    """The constraint to replace. Leave unset to create a new one."""

    value: DesignSpaceConstraint
    """The constraint."""


DesignSpaceOperation = Annotated[
    SetIngredientOperation
    | SetParameterOperation
    | SetCountBoundsOperation
    | RemoveComponentOperation
    | UpdateComponentOperation
    | SetLabelOperation
    | SetConstraintOperation,
    Field(discriminator="op"),
]
"""A builder operation on a draft design space."""


class CreateDesignSpaceRequest(BaseAlbertModel):
    """The details needed to create a draft design space."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    """Display name of the design space."""

    parent_id: ProjectId = Field(alias="parentId")
    """The project (format ``PRO...``) that owns the space."""

    description: str | None = Field(default=None)
    """Free-text description of the space's intent."""

    smart_dataset_id: SmartDatasetId | None = Field(default=None, alias="smartDatasetId")
    """Smart dataset (format ``SDT...``) whose contents seed the first draft."""


class DesignSpaceForkRequest(BaseAlbertModel):
    """The details of a design-space fork."""

    model_config = ConfigDict(extra="forbid")

    parent_id: ProjectId | None = Field(default=None, alias="parentId")
    """Target project (format ``PRO...``) for the fork. ``None`` keeps the source's project."""


class DesignSpaceValidationRequest(BaseAlbertModel):
    """Optional extra context for a design-space feasibility check."""

    model_config = ConfigDict(extra="forbid")

    smart_dataset_id: SmartDatasetId | None = Field(default=None, alias="smartDatasetId")
    """Smart dataset (format ``SDT...``) to check the space against; not applied yet."""

    design_model_config_id: str | None = Field(default=None, alias="designModelConfigId")
    """Design model config to check the space against; not applied yet."""


class DesignSpaceSampleRequest(BaseAlbertModel):
    """The size of a design-space sample preview."""

    model_config = ConfigDict(extra="forbid")

    num_samples: int = Field(default=10, ge=1, le=25, alias="numSamples")
    """Number of formulations to draw (1 to 25)."""


class DesignSpacePreviewRequest(BaseAlbertModel):
    """A sample preview folded into an apply result."""

    model_config = ConfigDict(extra="forbid")

    num_samples: int = Field(default=10, ge=1, le=25, alias="numSamples")
    """Number of formulations to draw (1 to 25)."""


class DesignSpaceOperationsRequest(BaseAlbertModel):
    """An ordered list of builder operations to apply to a draft design space."""

    model_config = ConfigDict(extra="forbid")

    operations: list[DesignSpaceOperation] = Field(min_length=1)
    """The operations to apply, in order. Applied atomically."""

    validate_: bool = Field(default=False, alias="validate")
    """Whether to fold a feasibility check into the result."""

    preview: DesignSpacePreviewRequest | None = Field(default=None)
    """A sample preview to fold into the result."""

    dry_run: bool = Field(default=False, alias="dryRun")
    """Compute the would-be result without saving it."""

    version: int | None = Field(default=None, ge=1)
    """The ``version`` of the space the caller last read. When set, a space that has changed
    since is refused and nothing is applied."""
