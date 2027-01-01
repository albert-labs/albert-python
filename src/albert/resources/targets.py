from __future__ import annotations

from enum import Enum
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import (
    AttachmentId,
    DataColumnId,
    DataTemplateId,
    InventoryId,
    LabelId,
    ParameterGroupId,
    ParameterId,
    ProjectId,
    TagId,
    TargetId,
    UnitId,
)
from albert.core.shared.models.base import BaseResource
from albert.resources.parameter_groups import ParameterCategory
from albert.resources.parameters import SpecialParameterType


class ComparisonOperator(str, Enum):
    """How a measured value is compared against a target value.

    Attributes
    ----------
    EQ : str
        Equal to the target value.
    GT : str
        Greater than the value. As a target value, the platform treats ``gt`` like
        ``gte``. As a parameter filter, the comparison is strict.
    GTE : str
        Greater than or equal to the target value.
    LT : str
        Less than the value. As a target value, the platform treats ``lt`` like
        ``lte``. As a parameter filter, the comparison is strict.
    LTE : str
        Less than or equal to the target value.
    BETWEEN : str
        Within an inclusive range; pairs with a [`NumericRange`][albert.resources.targets.NumericRange] value.
    IN_SET : str
        Among a set of allowed values; pairs with a list value.
    MINIMIZE : str
        Make the value as small as possible (🧪 Beta). Takes no value.
    MAXIMIZE : str
        Make the value as large as possible (🧪 Beta). Takes no value.
    """

    EQ = "eq"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    BETWEEN = "between"
    IN_SET = "in-set"
    MINIMIZE = "minimize"
    MAXIMIZE = "maximize"


class NumericRange(BaseAlbertModel):
    """An inclusive numeric range, used with the ``between`` operator."""

    min: float
    """The lower bound of the range."""

    max: float
    """The upper bound of the range."""


class Criterion(BaseAlbertModel):
    """A target value constraint: an operator paired with a value to compare against."""

    operator: ComparisonOperator
    """How the measured value is compared against ``value``."""

    value: NumericRange | str | float | list | None = None
    """The value being compared against. Use a [`NumericRange`][albert.resources.targets.NumericRange] with the ``between`` operator, a list with the ``in-set`` operator, or a single number/string for the scalar operators. Leave it out for ``minimize`` and ``maximize``; every other operator needs it."""

    @model_validator(mode="after")
    def _require_value_unless_optimizing(self) -> Criterion:
        optimizing = self.operator in (ComparisonOperator.MINIMIZE, ComparisonOperator.MAXIMIZE)
        if self.value is None and not optimizing:
            raise ValueError(f"value is required for operator {self.operator.value}")
        return self


class TargetType(str, Enum):
    """The kind of target.

    Attributes
    ----------
    PERFORMANCE : str
        A performance target: a desired value or range for a measured property.
    CALCULATED : str
        A target on a value computed from formulation data, described by a
        subject (🧪 Beta).
    UNSTRUCTURED : str
        A requirement written in words, with no machine-readable value (🧪 Beta).
    """

    PERFORMANCE = "performance"
    CALCULATED = "calculated"
    UNSTRUCTURED = "unstructured"


class TargetCategory(str, Enum):
    """The business area a target belongs to (🧪 Beta).

    Attributes
    ----------
    PERFORMANCE : str
        Performance of the product.
    COMMERCIAL : str
        Cost and supply.
    REGULATORY : str
        Compliance and regulation.
    """

    PERFORMANCE = "performance"
    COMMERCIAL = "commercial"
    REGULATORY = "regulatory"


class TargetParameter(BaseAlbertModel):
    """A parameter condition under which a target is measured.

    Targets can be scoped to specific parameter settings (for example, "at 25 °C").
    Each ``TargetParameter`` names a parameter and, optionally, the value it must
    take for the target to apply."""

    id: ParameterId
    """The parameter ID (format ``PRM...``)."""

    parameter_group_id: ParameterGroupId | None = Field(default=None, alias="parameterGroupId")
    """The parameter group ID (format ``PRG...``) this parameter belongs to."""

    category: ParameterCategory
    """The category of the parameter."""

    special_type: SkipJsonSchema[SpecialParameterType | None] = Field(
        alias="specialType", default=None, exclude=True
    )
    """The specific entity type for a ``Special`` parameter. ``None`` for ``Normal`` parameters. Parsed on read and excluded when saving."""

    unit_id: UnitId | None = Field(default=None, alias="unitId")
    """The unit ID (format ``UNI...``) for this parameter's value."""

    value: Criterion | None = Field(default=None)
    """The value condition. Accepts an operator/value pair using one of the operators ``eq``, ``gte``, ``lte``, ``between``, ``in-set``. For ``between``, the value must be ``{"min": ..., "max": ...}``. For ``in-set``, the value must be a list. Legacy bare scalars (numeric or string) are coerced on read: a numeric scalar becomes ``{"operator": "eq", "value": <n>}`` and a string becomes ``{"operator": "in-set", "value": [<s>]}``."""

    sequence: str
    """The ordering position of this parameter."""

    @field_validator("value", mode="before")
    @classmethod
    def _coerce_legacy_value(cls, v: object) -> object:
        # Tolerant reader: legacy parameter values stored a bare scalar before the
        # operator/value-pair migration (lazy backfill may not have run yet).
        if v is None:
            return v
        if isinstance(v, dict | Criterion):
            return v
        if isinstance(v, bool):  # guard: bool is a subclass of int
            return {"operator": "in-set", "value": [v]}
        if isinstance(v, int | float):
            return {"operator": "eq", "value": v}
        if isinstance(v, str):
            return {"operator": "in-set", "value": [v]}
        return v


class AggregationBasis(str, Enum):
    """How values are combined across the formulation (🧪 Beta).

    Attributes
    ----------
    MEAN : str
        The average.
    SUM : str
        The total.
    """

    MEAN = "mean"
    SUM = "sum"


class IngredientAmountSubject(BaseAlbertModel):
    """The amount of one ingredient in the formulation (🧪 Beta)."""

    type: Literal["ingredientAmount"] = "ingredientAmount"
    """The kind of subject."""

    ingredient: InventoryId
    """The inventory ID (format ``INV...``) of the ingredient."""


class ParameterSubject(BaseAlbertModel):
    """The value of a process parameter (🧪 Beta)."""

    type: Literal["parameter"] = "parameter"
    """The kind of subject."""

    parameter: str
    """The parameter key: a data template ID (``DAT...``) or parameter group ID (``PRG...``), a parameter ID (``PRM...``) and an optional unit ID (``UNI...``), joined with ``#``, for example ``DAT1#PRM2#UNI3``."""


class LabelFractionSubject(BaseAlbertModel):
    """The share of the formulation that carries a label (🧪 Beta)."""

    type: Literal["labelFraction"] = "labelFraction"
    """The kind of subject."""

    label: TagId
    """The tag ID (format ``TAG...``) of the label."""


class LabelCountSubject(BaseAlbertModel):
    """The number of ingredients that carry a label (🧪 Beta)."""

    type: Literal["labelCount"] = "labelCount"
    """The kind of subject."""

    label: TagId | None = None
    """The tag ID (format ``TAG...``) of the label. Leave it out to count every ingredient."""


class PropertyAggregationSubject(BaseAlbertModel):
    """A property of the ingredients, combined across the formulation (🧪 Beta)."""

    type: Literal["propertyAggregation"] = "propertyAggregation"
    """The kind of subject."""

    basis: AggregationBasis
    """How the property values are combined."""

    property: str
    """The name of the ingredient property."""

    label: TagId | None = None
    """Only count ingredients that carry this tag (format ``TAG...``)."""

    impute: bool | None = None
    """Whether to fill in missing property values."""

    use_reciprocal: bool | None = Field(default=None, alias="useReciprocal")
    """Whether to combine the reciprocal of the property values."""


class PriceAggregationSubject(BaseAlbertModel):
    """The price of the formulation, combined across its ingredients (🧪 Beta)."""

    type: Literal["priceAggregation"] = "priceAggregation"
    """The kind of subject."""

    basis: AggregationBasis
    """How the prices are combined."""

    location: str | None = None
    """The location ID (format ``LOC...``) that prices apply to."""

    currency: str | None = None
    """The currency code of the price."""

    impute: bool | None = None
    """Whether to fill in missing prices."""


TargetOperand = Annotated[
    IngredientAmountSubject
    | ParameterSubject
    | LabelFractionSubject
    | LabelCountSubject
    | PropertyAggregationSubject
    | PriceAggregationSubject,
    Field(discriminator="type"),
]
"""A single measure that can be the side of a ratio or a term of a linear combination (🧪 Beta)."""


class RatioSubject(BaseAlbertModel):
    """One measure divided by another (🧪 Beta).

    Use the same family on both sides: ``IngredientAmountSubject`` or
    ``LabelFractionSubject`` on both, or ``PropertyAggregationSubject`` on both.
    """

    type: Literal["ratio"] = "ratio"
    """The kind of subject."""

    numerator: TargetOperand
    """The measure on top."""

    denominator: TargetOperand
    """The measure on the bottom."""

    constant: float | None = None
    """A factor applied to the ratio. Without it the ratio is used as is."""


class LinearCombinationTerm(BaseAlbertModel):
    """One weighted measure in a linear combination (🧪 Beta)."""

    coefficient: float
    """The weight applied to the operand."""

    operand: TargetOperand
    """The measure being weighted. A property or price aggregation here must use the ``sum`` basis."""


class LinearCombinationSubject(BaseAlbertModel):
    """A weighted sum of measures (🧪 Beta)."""

    type: Literal["linearCombination"] = "linearCombination"
    """The kind of subject."""

    terms: list[LinearCombinationTerm]
    """The weighted measures to add up."""


TargetConditionSubject = Annotated[
    IngredientAmountSubject
    | ParameterSubject
    | LabelFractionSubject
    | LabelCountSubject
    | PropertyAggregationSubject
    | PriceAggregationSubject
    | RatioSubject
    | LinearCombinationSubject,
    Field(discriminator="type"),
]
"""A subject that a condition can test. Every subject except a count (🧪 Beta)."""


class TargetCondition(BaseAlbertModel):
    """A test on one subject (🧪 Beta).

    !!! example
        ```python
        from albert.resources.targets import (
            ComparisonOperator,
            Criterion,
            IngredientAmountSubject,
            TargetCondition,
        )

        condition = TargetCondition(
            subject=IngredientAmountSubject(ingredient="INV123"),
            target_value=Criterion(operator=ComparisonOperator.GTE, value=5),
        )
        ```
    """

    subject: TargetConditionSubject
    """The measure being tested."""

    target_value: Criterion = Field(alias="targetValue")
    """The constraint the subject must meet. Use a comparison, ``between`` or ``in-set`` operator."""


class CountSubject(BaseAlbertModel):
    """The number of conditions that hold (🧪 Beta)."""

    type: Literal["count"] = "count"
    """The kind of subject."""

    of: list[TargetCondition]
    """The conditions to count."""


TargetSubject = Annotated[
    IngredientAmountSubject
    | ParameterSubject
    | LabelFractionSubject
    | LabelCountSubject
    | PropertyAggregationSubject
    | PriceAggregationSubject
    | RatioSubject
    | LinearCombinationSubject
    | CountSubject,
    Field(discriminator="type"),
]
"""What a calculated target measures (🧪 Beta)."""


class TargetWhen(BaseAlbertModel):
    """When a calculated target applies (🧪 Beta).

    Set exactly one form: a condition (``subject`` with ``target_value``), ``all_``
    (every entry holds), ``any_`` (at least one entry holds) or ``not_`` (the entry
    does not hold). Entries are themselves ``TargetWhen`` values.

    !!! example
        ```python
        from albert.resources.targets import (
            ComparisonOperator,
            Criterion,
            IngredientAmountSubject,
            TargetWhen,
        )

        when = TargetWhen(
            not_=TargetWhen(
                subject=IngredientAmountSubject(ingredient="INV123"),
                target_value=Criterion(operator=ComparisonOperator.LT, value=1),
            )
        )
        ```
    """

    subject: TargetConditionSubject | None = None
    """The measure being tested, for the condition form."""

    target_value: Criterion | None = Field(default=None, alias="targetValue")
    """The constraint the subject must meet, for the condition form."""

    all_: list[TargetWhen] | None = Field(default=None, alias="all")
    """Entries that must all hold."""

    any_: list[TargetWhen] | None = Field(default=None, alias="any")
    """Entries of which at least one must hold."""

    not_: TargetWhen | None = Field(default=None, alias="not")
    """An entry that must not hold."""

    @model_validator(mode="after")
    def _require_exactly_one_form(self) -> TargetWhen:
        has_condition = self.subject is not None or self.target_value is not None
        forms = [
            has_condition,
            self.all_ is not None,
            self.any_ is not None,
            self.not_ is not None,
        ]
        if sum(forms) != 1:
            raise ValueError(
                "Set exactly one of: a condition (subject and target_value), all_, any_ or not_."
            )
        if has_condition and (self.subject is None or self.target_value is None):
            raise ValueError("A condition needs both subject and target_value.")
        return self


class UserIntentSource(BaseAlbertModel):
    """The intent was written by a person (🧪 Beta)."""

    origin: Literal["user"] = "user"
    """Where the intent came from."""


class DocumentIntentSource(BaseAlbertModel):
    """The intent was taken from a document (🧪 Beta)."""

    origin: Literal["document"] = "document"
    """Where the intent came from."""

    attachment_id: AttachmentId = Field(alias="attachmentId")
    """The attachment ID (format ``ATT...``) of the document."""


class AgentIntentSource(BaseAlbertModel):
    """The intent was written by Ask Albert (🧪 Beta)."""

    origin: Literal["agent"] = "agent"
    """Where the intent came from."""

    chat_session_id: str | None = Field(default=None, alias="chatSessionId")
    """The chat session the intent came from."""

    automation_id: str | None = Field(default=None, alias="automationId")
    """The automation the intent came from."""


TargetIntentSource = Annotated[
    UserIntentSource | DocumentIntentSource | AgentIntentSource,
    Field(discriminator="origin"),
]
"""Where a target's ``intent`` came from (🧪 Beta)."""


class Target(BaseResource):
    """A desired value, acceptable range or requirement for a formulation (🧪 Beta).

    A target comes in three types. Managed through
    [`TargetCollection`][albert.collections.targets.TargetCollection] (``client.targets``).

    - ``performance``: links a data template and data column (the property being
      measured) to a target value constraint, optionally scoped to a project and to
      specific parameter conditions.
    - ``calculated`` (🧪 Beta): a constraint on a value computed from the formulation,
      described by a ``subject``. A ``when`` can limit when it applies.
    - ``unstructured`` (🧪 Beta): a requirement written in words in ``intent``, with no
      target value.

    The ``calculated`` and ``unstructured`` types, and the ``minimize`` and ``maximize``
    operators, must be enabled for the tenant.

    !!! example
        ```python
        from albert.resources.targets import (
            ComparisonOperator,
            Criterion,
            IngredientAmountSubject,
            Target,
            TargetType,
        )

        # Performance
        performance = Target(
            name="Viscosity spec",
            type=TargetType.PERFORMANCE,
            data_template_id="DAT9999999",
            data_column_id="DAC9999999",
            target_value=Criterion(operator=ComparisonOperator.BETWEEN, value={"min": 10, "max": 20}),
            is_required=True,
        )

        # Calculated: keep the amount of one ingredient as low as possible
        calculated = Target(
            name="Minimize surfactant",
            type=TargetType.CALCULATED,
            subject=IngredientAmountSubject(ingredient="INV123"),
            target_value=Criterion(operator=ComparisonOperator.MINIMIZE),
            is_required=False,
        )

        # Unstructured: a requirement in words
        unstructured = Target(
            name="Food contact",
            type=TargetType.UNSTRUCTURED,
            intent="The coating must be safe for food contact.",
            is_required=True,
        )
        ```"""

    id: str | None = Field(default=None)
    """The Albert ID of the target (format ``TAR...``). Set when the target is retrieved from or created in Albert."""

    name: str
    """The name of the target."""

    type: TargetType
    """The kind of target (e.g. performance)."""

    parent_id: ProjectId | None = Field(default=None, alias="parentId")
    """The ID of the project (format ``PRO...``) this target belongs to. When set, the target inherits its ACL (access control) policy from that project.

    ``parent_id`` is stored when supplied (e.g. on create) but is never returned
    on reads, so it always comes back as ``None`` even when set."""

    data_template_id: DataTemplateId | None = Field(default=None, alias="dataTemplateId")
    """The ID of the data template (format ``DAT...``) whose property is targeted. Required for performance targets."""

    data_column_id: DataColumnId | None = Field(default=None, alias="dataColumnId")
    """The ID of the data column (format ``DAC...``) being targeted. Required for performance targets."""

    unit_id: UnitId | None = Field(default=None, alias="unitId")
    """The unit ID (format ``UNI...``) for the target value."""

    parameters: list[TargetParameter] | None = Field(default=None)
    """Parameter conditions under which the target applies."""

    target_value: Criterion | None = Field(default=None, alias="targetValue")
    """The target value constraint (operator plus value). Required for performance and calculated targets; not used by unstructured targets."""

    is_required: bool = Field(alias="isRequired")
    """Whether meeting this target is required."""

    label_id: LabelId | None = Field(default=None, alias="labelId")
    """Optional ID of the managed label (format ``LBL...``) for this target.

    Must reference an existing, active target label; unknown ids are rejected.
    """

    label: str | None = Field(
        default=None,
        deprecated="Use label_id instead of the free-text label.",
    )
    """Optional free-text label. Deprecated in favor of ``label_id``; prefer ``label_id`` on create."""

    validation: list[dict] | None = Field(default=None)
    """Validation rules applied to the target value."""

    subject: TargetSubject | None = Field(default=None, alias="Subject")
    """What a calculated target measures (🧪 Beta). Required for calculated targets."""

    when: TargetWhen | None = Field(default=None, alias="When")
    """When a calculated target applies (🧪 Beta). Without it the target always applies."""

    category: TargetCategory | str | None = Field(default=None, union_mode="left_to_right")
    """The business area of the target (🧪 Beta)."""

    intent: str | None = None
    """The requirement in words, 1 to 2000 characters (🧪 Beta). Required for unstructured targets."""

    intent_source: TargetIntentSource | None = Field(default=None, alias="IntentSource")
    """Where ``intent`` came from (🧪 Beta). Only together with ``intent``."""

    supersedes: TargetId | None = None
    """The ID (format ``TAR...``) of an active target that this target replaces (🧪 Beta)."""

    tag_ids: list[TagId] | None = Field(default=None, alias="tagIds")
    """Tag IDs (format ``TAG...``) to attach when the target is created. Not returned on reads."""

    @model_validator(mode="after")
    def _require_fields_for_type(self) -> Target:
        required = {
            TargetType.PERFORMANCE: ("data_template_id", "data_column_id", "target_value"),
            TargetType.CALCULATED: ("subject", "target_value"),
            TargetType.UNSTRUCTURED: ("intent",),
        }[self.type]
        missing = [field for field in required if getattr(self, field) is None]
        if missing:
            raise ValueError(f"{', '.join(missing)} required for a {self.type.value} target.")
        return self
