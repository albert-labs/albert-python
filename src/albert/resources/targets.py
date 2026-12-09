from __future__ import annotations

from enum import Enum

from pydantic import Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import (
    DataColumnId,
    DataTemplateId,
    LabelId,
    ParameterGroupId,
    ParameterId,
    ProjectId,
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
        At least the target value; the platform treats ``gt`` like ``gte``.
    GTE : str
        Greater than or equal to the target value.
    LT : str
        At most the target value; the platform treats ``lt`` like ``lte``.
    LTE : str
        Less than or equal to the target value.
    BETWEEN : str
        Within an inclusive range; pairs with a [`NumericRange`][albert.resources.targets.NumericRange] value.
    IN_SET : str
        Among a set of allowed values; pairs with a list value.
    """

    EQ = "eq"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    BETWEEN = "between"
    IN_SET = "in-set"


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

    value: NumericRange | str | float | list
    """The value being compared against. Use a [`NumericRange`][albert.resources.targets.NumericRange] with the ``between`` operator, a list with the ``in-set`` operator, or a single number/string for the scalar operators."""


class TargetType(str, Enum):
    """The kind of target.

    Attributes
    ----------
    PERFORMANCE : str
        A performance target: a desired value or range for a measured property.
    """

    PERFORMANCE = "performance"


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


class Target(BaseResource):
    """A desired value or acceptable range for a measured property (🧪 Beta).

    A target links a data template and data column (the property being measured)
    to a target value constraint, optionally scoped to a project and to specific
    parameter conditions. Managed through
    [`TargetCollection`][albert.collections.targets.TargetCollection] (``client.targets``).

    !!! example
        ```python
        from albert.resources.targets import (
            Target,
            TargetType,
            Criterion,
            ComparisonOperator,
        )
        target = Target(
            name="Viscosity spec",
            type=TargetType.PERFORMANCE,
            data_template_id="DAT9999999",
            data_column_id="DAC9999999",
            target_value=Criterion(operator=ComparisonOperator.BETWEEN, value={"min": 10, "max": 20}),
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

    data_template_id: DataTemplateId = Field(alias="dataTemplateId")
    """The ID of the data template (format ``DAT...``) whose property is targeted."""

    data_column_id: DataColumnId = Field(alias="dataColumnId")
    """The ID of the data column (format ``DAC...``) being targeted."""

    unit_id: UnitId | None = Field(default=None, alias="unitId")
    """The unit ID (format ``UNI...``) for the target value."""

    parameters: list[TargetParameter] | None = Field(default=None)
    """Parameter conditions under which the target applies."""

    target_value: Criterion = Field(alias="targetValue")
    """The target value constraint (operator plus value)."""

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
