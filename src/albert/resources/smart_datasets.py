from enum import Enum
from typing import Annotated, Literal

from pydantic import BeforeValidator, ConfigDict, Field, field_validator

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import (
    ProjectId,
    SmartDatasetId,
    TargetId,
    WorksheetId,
)
from albert.core.shared.models.base import BaseResource
from albert.resources.design_model_configs import ResolvedFeature
from albert.resources.targets import ComparisonOperator, NumericRange
from albert.utils.dataframes import OrientTightDataFrame


class SmartDatasetBuildState(str, Enum):
    """The build state of a smart dataset.

    A smart dataset is populated asynchronously; its build state reports where it
    is in that process. Data can only be retrieved once the state is ``READY``.

    Attributes
    ----------
    BUILDING : str
        The dataset is still being assembled from its scope; data is not yet
        available.
    READY : str
        The dataset has finished building and its experiment data matrix can be
        retrieved.
    FAILED : str
        The build did not complete successfully.
    """

    BUILDING = "building"
    READY = "ready"
    FAILED = "failed"


class SmartDatasetScope(BaseAlbertModel):
    """The scope defining which experiment data a smart dataset draws from.

    The scope selects the source of the dataset's records: the projects to
    include, any specific targets, and optionally the worksheets to restrict to.
    It is the main input supplied when creating or re-scoping a dataset.

    !!! example
        ```python
        from albert.resources.smart_datasets import SmartDatasetScope

        scope = SmartDatasetScope(
            project_ids=["PRO123"],
            sheet_ids=["WKS456"],
        )
        ```"""

    project_ids: list[ProjectId] = Field(default_factory=list, alias="projectIds")
    """The projects whose experiments feed the dataset."""

    target_ids: list[TargetId] = Field(default_factory=list, alias="targetIds")
    """Specific targets to include."""

    sheet_ids: list[WorksheetId] | None = Field(default=None, alias="sheetIds")
    """The worksheets to restrict to. If None, all worksheets in the selected projects are used."""

    target_parent_ids: dict[TargetId, ProjectId] | None = Field(
        default_factory=dict, alias="targetParentIds"
    )
    """Optional mapping from target ID to a parent project ID. When set, the target inherits its ACL policy from the referenced project."""

    # NOTE: temporary filter to remove invalid sheet IDs due to invalid legacy data
    @field_validator("sheet_ids", mode="before")
    @classmethod
    def filter_invalid_sheet_ids(cls, v):
        if v is None:
            return v
        valid = [sid for sid in v if isinstance(sid, str) and sid.upper().startswith("WKS")]
        return valid or None


class SmartDataset(BaseResource):
    """A smart dataset: a scoped, built matrix of experiment data.

    A smart dataset is created from a [`SmartDatasetScope`][albert.resources.smart_datasets.SmartDatasetScope] and built
    asynchronously by Albert. Its experiment data matrix is retrieved separately
    (see
    [`get_data`][albert.collections.smart_datasets.SmartDatasetCollection.get_data])
    rather than being carried on this object.

    A ``SmartDataset`` and a [`BTDataset`][albert.resources.btdataset.BTDataset] are
    distinct entities that share an ETL engine (Zeus stored procedures) but are not
    interchangeable: a ``SmartDataset`` is a Smart Projects entity (S3-backed, via
    ``storage_key`` and ``schema_``), while a ``BTDataset`` is a Breakthrough
    pointer record. A SmartDataset is not itself an input to Albert Breakthrough."""

    type: Literal["smart"] = "smart"
    id: SmartDatasetId | None = Field(default=None)
    """The unique identifier of the smart dataset (format ``SDT...``)."""

    parent_id: ProjectId | None = Field(default=None, alias="parentId")
    """The ID of the parent project this smart dataset belongs to. When set, the smart dataset inherits its ACL policy from the referenced project."""

    build_state: SmartDatasetBuildState | None = Field(default=None, alias="buildState")
    """Where the dataset is in its build lifecycle. Data is available once this is ``ready``."""

    build_error: str | None = Field(default=None, alias="buildError")
    """Why the build failed, in words a user can act on. Only set on some failed datasets."""

    scope: SmartDatasetScope | None = Field(default=None)
    """The scope defining which projects, targets, and worksheets the dataset draws its experiment data from."""

    schema_: dict | None = Field(default=None, alias="schema")
    """Serialized dataset schema (from the dataset's ``get_schema()``): variable metadata for the experiments/mixtures/inventory tables."""

    storage_key: str | None = Field(default=None, alias="storageKey")
    """S3 key for the built dataset JSON."""


class SmartDatasetAggregateBy(str, Enum):
    """The aggregation level for smart dataset experiment data.

    Controls what each row (record) in the returned matrix represents, from the
    coarsest (one row per inventory item) to the finest (one row per measurement).

    Attributes
    ----------
    INV : str
        Aggregate to one record per inventory item.
    LOT : str
        Aggregate to one record per lot.
    WFL : str
        Aggregate to one record per workflow (experiment).
    PTD : str
        Finest granularity: one record per measurement (API value ``measurement``);
        record identifiers at this level include ``property_data_id``.
    """

    INV = "inv"
    LOT = "lot"
    WFL = "wfl"
    PTD = "ptd"

    def to_api_value(self) -> str:
        return {
            SmartDatasetAggregateBy.INV: "inventory",
            SmartDatasetAggregateBy.LOT: "lot",
            SmartDatasetAggregateBy.WFL: "workflow",
            SmartDatasetAggregateBy.PTD: "measurement",
        }[self.value]

    @staticmethod
    def from_api_value(value: str) -> "SmartDatasetAggregateBy":
        return {
            "inventory": SmartDatasetAggregateBy.INV,
            "lot": SmartDatasetAggregateBy.LOT,
            "workflow": SmartDatasetAggregateBy.WFL,
            "measurement": SmartDatasetAggregateBy.PTD,
        }[value]


class SmartDatasetVariableDataType(str, Enum):
    """The data type of a smart dataset variable (column).

    Attributes
    ----------
    NUMERIC : str
        Continuous or discrete numeric values.
    CATEGORICAL : str
        Discrete, unordered category labels.
    MOLECULAR : str
        Molecular structure values (e.g. a molecule column).
    BOOLEAN : str
        True/false values.
    """

    NUMERIC = "numeric"
    CATEGORICAL = "categorical"
    MOLECULAR = "molecular"
    BOOLEAN = "boolean"


class SmartDatasetRecordIdentifier(BaseAlbertModel):
    """
    An identifier for a record in a smart dataset experiment data matrix.

    The same shape is used across all aggregation levels (inventory, material,
    experiment, measurement); fields that don't apply at a given level are left
    unset."""

    type: str
    """The identifier type (e.g., ``albert_inventory``, ``albert_material``)."""

    inventory_id: str
    """The inventory ID of the record."""

    key: str | None = Field(default=None)
    """The unique key of the identifier."""

    lot_id: str | None = Field(default=None)
    """The lot ID, if applicable."""

    workflow_interval: str | None = Field(default=None)
    """The workflow interval, if applicable."""

    task_id: str | None = Field(default=None)
    """The task ID, if applicable."""

    property_data_id: str | None = Field(default=None)
    """The property data ID, if applicable."""

    project_id: ProjectId | None = Field(default=None)
    """The ID of the project the record belongs to, if applicable."""


class _BaseVariable(BaseAlbertModel):
    key: str
    name: str


class MaterialAmountVariable(_BaseVariable):
    """A dataset column for the amount of a material used in an experiment."""

    type: Literal["material_amount"] = "material_amount"
    """The variable type discriminator; always ``material_amount``."""

    data_type: Literal[SmartDatasetVariableDataType.NUMERIC] = SmartDatasetVariableDataType.NUMERIC
    """The value type; always ``NUMERIC`` for material amounts."""


class ParameterVariable(_BaseVariable):
    """A dataset column for an experiment parameter."""

    type: Literal["parameter"] = "parameter"
    """The variable type discriminator; always ``parameter``."""

    data_type: SmartDatasetVariableDataType
    """The value type of the parameter."""

    sources: list[Literal["property", "batch", "process_design"]] = Field(default_factory=list)
    """Which RET48 origins contributed the parameter values: ``"property"``, ``"batch"``, or ``"process_design"`` (overlaps resolved by the ETL, with batch taking precedence over process-design)."""


class MoleculeVariable(_BaseVariable):
    """A dataset column for a molecular structure."""

    type: Literal["molecule"] = "molecule"
    """The variable type discriminator; always ``molecule``."""

    data_type: Literal[SmartDatasetVariableDataType.MOLECULAR] = (
        SmartDatasetVariableDataType.MOLECULAR
    )
    """The value type; always ``MOLECULAR`` for molecule variables."""


class PropertyVariable(_BaseVariable):
    """A dataset column for a measured property."""

    type: Literal["property"] = "property"
    """The variable type discriminator; always ``property``."""

    data_type: SmartDatasetVariableDataType
    """The value type of the measured property."""


SmartDatasetVariable = Annotated[
    MaterialAmountVariable | ParameterVariable | MoleculeVariable | PropertyVariable,
    Field(discriminator="type"),
]


class SmartDatasetData(BaseAlbertModel):
    """The built experiment data matrix for a smart dataset.

    Rows are records (experiments, materials, lots, or measurements, depending on
    ``aggregate_by``) and columns are variables (material amounts, parameters,
    molecules, and measured properties). ``identifiers`` describes each row and
    ``variables`` describes each column, aligned with ``data``."""

    aggregate_by: SmartDatasetAggregateBy
    """The aggregation level of the returned rows."""

    identifiers: list[SmartDatasetRecordIdentifier] = Field(default_factory=list)
    """The identifier metadata for each row, aligned with the rows of ``data``."""

    variables: list[SmartDatasetVariable] = Field(default_factory=list)
    """The variable metadata for each column, aligned with the columns of ``data``."""

    data: OrientTightDataFrame
    """The experiment data values as a record-by-variable matrix."""

    uncertainty: OrientTightDataFrame | None = Field(default=None)
    """The associated uncertainty values, if available."""

    counts: OrientTightDataFrame | None = Field(default=None)
    """The associated observation counts, if available."""


def _aggregate_by_from_platform_name(value: object) -> object:
    """Map a platform aggregation name (``workflow``) to its member; pass anything else on."""
    if isinstance(value, str) and not isinstance(value, SmartDatasetAggregateBy):
        try:
            return SmartDatasetAggregateBy.from_api_value(value)
        except KeyError:
            return value
    return value


_ReportedAggregateBy = Annotated[
    SmartDatasetAggregateBy, BeforeValidator(_aggregate_by_from_platform_name)
]

_ObjectiveValue = NumericRange | float | str | list[float | str]


class SmartDatasetObjective(BaseAlbertModel):
    """A goal override for one target, used in place of the target's stored goal.

    ``gt`` and ``gte`` both mean "at least" the value; ``lt`` and ``lte`` both mean
    "at most". A text ``eq`` matches like a one-value ``in-set``. Enum option IDs and
    option text match each other.

    !!! example
        ```python
        from albert.resources.smart_datasets import SmartDatasetObjective
        from albert.resources.targets import ComparisonOperator, NumericRange

        at_least = SmartDatasetObjective(
            target_id="TAR123", operator=ComparisonOperator.GTE, value=85
        )
        in_range = SmartDatasetObjective(
            target_id="TAR456",
            operator=ComparisonOperator.BETWEEN,
            value=NumericRange(min=1, max=4),
        )
        ```
    """

    target_id: TargetId
    """The target the goal applies to (format ``TAR...``). It must be in the dataset's scope."""

    operator: ComparisonOperator
    """How a sample's value is compared against ``value``."""

    value: _ObjectiveValue
    """The goal value: a ``NumericRange`` for ``between``, a non-empty list of numbers or text
    for ``in-set``, and a single number (or text for ``eq``) for the other operators."""


class SmartDatasetObjectiveSource(str, Enum):
    """Where the goal a target was evaluated against comes from.

    Attributes
    ----------
    TARGET : str
        The target's stored goal.
    OVERRIDE : str
        A goal override given with the query.
    """

    TARGET = "target"
    OVERRIDE = "override"


class SmartDatasetEvaluatedObjective(BaseAlbertModel):
    """The goal a target was evaluated against, and where it comes from."""

    operator: ComparisonOperator
    """How a sample's value is compared against ``value``."""

    value: _ObjectiveValue | None
    """The goal value. ``None`` for a stored goal that has an operator but no value."""

    source: SmartDatasetObjectiveSource | str = Field(union_mode="left_to_right")
    """``target`` for the stored goal, ``override`` for a query override. A source this
    version does not know yet is kept as plain text."""


class SmartDatasetNumericValue(BaseAlbertModel):
    """A numeric target's value for one sample: the mean of its measurements."""

    type: Literal["mean"] = "mean"
    """The value kind; always ``mean``."""

    mean: float
    """The mean of the sample's measurements."""

    std: float | None = Field(default=None)
    """The standard deviation of the measurements, if known."""

    count: int
    """The number of measurements."""


class SmartDatasetCategoricalValue(BaseAlbertModel):
    """A categorical target's value for one sample: its most frequent category."""

    type: Literal["mode"] = "mode"
    """The value kind; always ``mode``."""

    mode: str
    """The most frequent category, as recorded (an enum option ID or text)."""

    frequency: float | None = Field(default=None)
    """The share of measurements with that category, if known."""

    count: int
    """The number of measurements."""


_SmartDatasetTargetValue = Annotated[
    SmartDatasetNumericValue | SmartDatasetCategoricalValue, Field(discriminator="type")
]


class SmartDatasetTargetStats(BaseAlbertModel):
    """Statistics over a numeric target's per-sample means."""

    min: float
    """The smallest sample mean."""

    max: float
    """The largest sample mean."""

    mean: float
    """The mean of the sample means."""

    std: float
    """The population standard deviation of the sample means."""

    range: float
    """``max - min``."""


class SmartDatasetTargetBest(BaseAlbertModel):
    """The sample closest to (or furthest past) a numeric goal."""

    identifier: str
    """The sample's record identifier key."""

    value: float
    """The sample's mean value."""


class SmartDatasetTargetReach(str, Enum):
    """Whether a target's past samples reach its goal.

    Attributes
    ----------
    IN_REACH : str
        At least one past sample meets the goal.
    NEARLY_IN_REACH : str
        No past sample meets the goal, but the best past value is within 20% of the
        target's historical range from it.
    OUT_OF_REACH : str
        The best past value misses the goal by more than 20% of the historical range,
        or no past sample's value is in the goal's set.
    NOT_ASSESSED : str
        The goal was not assessed: no goal, a text equals goal, no samples, or no gap.

    An in-set goal reads only ``IN_REACH`` (a past sample's value is in the set) or
    ``OUT_OF_REACH`` (none is): there is no gap to measure, so it is never nearly in
    reach and carries no proposed objective.
    """

    IN_REACH = "in_reach"
    NEARLY_IN_REACH = "nearly_in_reach"
    OUT_OF_REACH = "out_of_reach"
    NOT_ASSESSED = "not_assessed"


class SmartDatasetProposedObjective(BaseAlbertModel):
    """A proposed, more conservative goal for an out-of-reach target."""

    operator: Literal["gt", "gte", "lt", "lte"]
    """The goal's operator: the same as the target's at least (``gt``, ``gte``) or at most
    (``lt``, ``lte``) goal."""

    value: float
    """The proposed goal value: 10% past the best past value, rounded toward it."""


class SmartDatasetTargetSummaryEntry(BaseAlbertModel):
    """How one target's samples compare to its goal."""

    objective: SmartDatasetEvaluatedObjective | None = Field(default=None)
    """The goal the target was evaluated against, or ``None`` when it has no goal."""

    data_type: Literal["numeric", "categorical"]
    """The experiments table variable type determines ``numeric`` versus ``categorical``.
    An ``in-set`` or text ``eq`` goal is the fallback when variable metadata is unavailable."""

    num_samples: int
    """The samples with a value for this target."""

    num_meets_target: int
    """The samples that meet the goal."""

    stats: SmartDatasetTargetStats | None = Field(default=None)
    """Statistics over the sample means. ``None`` for a categorical target or when no
    sample has a finite mean."""

    value_counts: dict[str, int] | None = Field(default=None)
    """The number of samples per category, as recorded (enum option IDs or text).
    Categorical targets only; ``None`` otherwise."""

    best: SmartDatasetTargetBest | None = Field(default=None)
    """The sample with the smallest signed gap to the goal (ties go to the smaller key).
    ``None`` for a categorical target, a target without a goal, a goal value that is not a
    number, or when no sample has a finite mean."""

    gap: float | None = Field(default=None)
    """The best sample's signed gap to the goal; negative when the value beats the goal.
    ``None`` when ``best`` is ``None``."""

    relative_gap: float | None = Field(default=None)
    """``gap`` divided by ``stats.range``. ``None`` when the range is 0 or ``gap`` is ``None``."""

    reach: SmartDatasetTargetReach | str | None = Field(union_mode="left_to_right", default=None)
    """Whether the target's past samples reach its goal. ``None`` on summaries from before
    this field existed; a reach this version does not know yet is kept as plain text."""

    proposed_objective: SmartDatasetProposedObjective | None = Field(default=None)
    """A proposed, more conservative goal. Set only for an out-of-reach at least
    (``gt``/``gte``) or at most (``lt``/``lte``) goal; ``None`` otherwise."""


class SmartDatasetMeetsAllTargets(BaseAlbertModel):
    """A sample that meets every requested target that has a goal."""

    identifiers: SmartDatasetRecordIdentifier
    """The sample's record identifier."""

    targets: dict[str, _SmartDatasetTargetValue]
    """Target ID to the sample's value for that target."""


class SmartDatasetTargetSummary(BaseAlbertModel):
    """How a smart dataset's samples compare to each target's goal (🧪 Beta).

    Categorical values (``value_counts``, ``mode``, ``in-set`` goal values) are kept as
    recorded: enum option IDs or text."""

    schema_version: int
    """The version of this summary's shape."""

    aggregate_by: _ReportedAggregateBy
    """The aggregation level of the samples."""

    num_samples: int
    """The distinct samples across the requested targets."""

    targets: dict[str, SmartDatasetTargetSummaryEntry]
    """Target ID to its summary."""

    num_meets_all_targets: int
    """The number of samples in ``meets_all_targets``."""

    meets_all_targets: list[SmartDatasetMeetsAllTargets] = Field(default_factory=list)
    """The samples that have a value for, and meet, every requested target with a goal,
    sorted by key. Empty when no target has a goal."""

    num_does_not_meet_all_targets: int
    """The number of samples in ``does_not_meet_all_targets``."""

    does_not_meet_all_targets: list[str] = Field(default_factory=list)
    """Keys of the samples that have a value for every requested target with a goal but miss
    at least one goal, sorted. A sample missing one of those targets is in neither list."""


class SmartDatasetTargetAssociation(BaseAlbertModel):
    """One feature's association with a target's goal."""

    model_config = ConfigDict(extra="allow")

    feature: ResolvedFeature
    """The feature."""

    association: float
    """From -1 to 1; positive values move the target toward its goal."""

    q_value: float
    """The adjusted p-value (Benjamini-Hochberg), from 0 to 1."""

    correlated_with: list[str] = Field(default_factory=list)
    """Keys of the features folded into this one because they correlate with it."""

    conflicts_with: list[str] = Field(default_factory=list)
    """Other target IDs this feature significantly moves away from their goal."""


class SmartDatasetTargetRanking(BaseAlbertModel):
    """The features ranked for one target, strongest first."""

    num_samples: int | None = Field(default=None)
    """The samples with a value for the target. ``None`` for a target without a goal."""

    low_confidence: bool
    """Whether fewer than 10 samples back the ranking."""

    skipped_reason: str | None = Field(default=None)
    """Why the target has no ranking; ``None`` when it has one."""

    dimensions: list[SmartDatasetTargetAssociation] = Field(default_factory=list)
    """The ranked features, strongest first. Empty when the target was skipped."""

    objective: SmartDatasetEvaluatedObjective | None = Field(default=None)
    """The goal the target was ranked against, or ``None`` when it has no goal."""


class SmartDatasetTargetAssociations(BaseAlbertModel):
    """The features that move each target toward its goal (🧪 Beta)."""

    model_config = ConfigDict(extra="allow")

    schema_version: int
    """The version of this ranking's shape."""

    aggregate_by: _ReportedAggregateBy
    """The aggregation level of the samples."""

    targets: dict[str, SmartDatasetTargetRanking]
    """Target ID to its ranking."""


class SmartDatasetGroupStatistics(BaseAlbertModel):
    """A feature's values in one sample group."""

    mean: float | None = Field(default=None)
    """The mean value in the group, if any."""

    min: float | None = Field(default=None)
    """The smallest value in the group, if any."""

    max: float | None = Field(default=None)
    """The largest value in the group, if any."""

    num_present: int
    """The samples in the group where the feature is not zero."""


class SmartDatasetContrastDimension(BaseAlbertModel):
    """How well one feature tells the primary group from the reference group."""

    model_config = ConfigDict(extra="allow")

    feature: ResolvedFeature
    """The feature."""

    separation: float
    """From -1 to 1; positive values are higher in the primary group."""

    effect_size: float | None = Field(default=None)
    """Hedges' g, primary minus reference. ``None`` when both groups are constant."""

    q_value: float
    """The adjusted p-value (Benjamini-Hochberg), from 0 to 1."""

    primary: SmartDatasetGroupStatistics
    """The feature's values in the primary group."""

    reference: SmartDatasetGroupStatistics
    """The feature's values in the reference group."""

    correlated_with: list[str] = Field(default_factory=list)
    """Keys of the features folded into this one because they correlate with it."""


class SmartDatasetContrast(BaseAlbertModel):
    """The features that tell one group of samples from another, strongest first (🧪 Beta)."""

    model_config = ConfigDict(extra="allow")

    schema_version: int
    """The version of this contrast's shape."""

    aggregate_by: _ReportedAggregateBy
    """The aggregation level of the samples."""

    num_primary_samples: int
    """The samples in the primary group."""

    num_reference_samples: int
    """The samples in the reference group."""

    low_confidence: bool
    """Whether the smaller group has fewer than 3 samples."""

    dimensions: list[SmartDatasetContrastDimension] = Field(default_factory=list)
    """The ranked features, strongest first."""


class SmartDatasetMeasureOption(BaseAlbertModel):
    """A measure or grouping option for comparing a smart dataset's experiments (🧪 Beta).

    One entry from the option lists returned by
    [`get_measure_options`][albert.collections.smart_datasets.SmartDatasetCollection.get_measure_options]
    and
    [`get_compare_across_options`][albert.collections.smart_datasets.SmartDatasetCollection.get_compare_across_options].
    Pass it back unchanged as the ``measure`` or ``compare_across`` of
    [`compare_experiments`][albert.collections.smart_datasets.SmartDatasetCollection.compare_experiments]."""

    model_config = ConfigDict(extra="allow")

    type: str
    """The option kind (e.g. ``property``, ``material_amount``, ``parameter``, ``target_met``, ``targets_met_count``)."""

    data_type: SmartDatasetVariableDataType
    """The value type of the option."""

    name: str | None = Field(default=None)
    """The display name. Not set for target statistics and target-met flags."""

    key: str | None = Field(default=None)
    """The key identifying the underlying variable or statistic."""


class SmartDatasetMeasureOptions(BaseAlbertModel):
    """The measures available as the measured value when comparing a smart dataset's
    experiments (🧪 Beta)."""

    numeric_targets: list[SmartDatasetMeasureOption] = Field(default_factory=list)
    """Numeric measured properties (targets)."""

    inventory_amounts: list[SmartDatasetMeasureOption] = Field(default_factory=list)
    """Material amount variables."""

    numeric_parameters: list[SmartDatasetMeasureOption] = Field(default_factory=list)
    """Numeric experiment parameters."""

    target_statistics: list[SmartDatasetMeasureOption] = Field(default_factory=list)
    """Target statistics (targets-met count and fraction)."""


class SmartDatasetCompareAcrossOptionSet(BaseAlbertModel):
    """One group of dimensions a smart dataset's experiments can be split by (🧪 Beta)."""

    options: list[SmartDatasetMeasureOption | _ReportedAggregateBy] = Field(default_factory=list)
    """The options in the group: measure options, or aggregation levels for ``indices``."""

    data_type: SmartDatasetVariableDataType | None = Field(default=None)
    """The value type shared by the group's options. ``None`` only when the group is empty; the platform reports index groups as ``CATEGORICAL``."""


class SmartDatasetCompareAcrossOptions(BaseAlbertModel):
    """The dimensions available to split a smart dataset's experiments by when comparing
    them (🧪 Beta)."""

    indices: SmartDatasetCompareAcrossOptionSet
    """The aggregation index the comparison can split on."""

    numeric_targets: SmartDatasetCompareAcrossOptionSet
    """Numeric measured properties (targets)."""

    categorical_targets: SmartDatasetCompareAcrossOptionSet
    """Categorical measured properties (targets)."""

    inventory_amounts: SmartDatasetCompareAcrossOptionSet
    """Material amount variables."""

    numeric_parameters: SmartDatasetCompareAcrossOptionSet
    """Numeric experiment parameters."""

    categorical_parameters: SmartDatasetCompareAcrossOptionSet
    """Categorical experiment parameters."""

    targets_met: SmartDatasetCompareAcrossOptionSet
    """Per-target met flags (whether each sample meets the target's goal)."""

    target_statistics: SmartDatasetCompareAcrossOptionSet
    """Target statistics (targets-met count and fraction)."""


class SmartDatasetCategoricalBinLabel(BaseAlbertModel):
    """A discrete comparison bin grouping the samples in one category (🧪 Beta)."""

    type: Literal["categorical_value"] = "categorical_value"
    """The bin kind; always ``categorical_value``."""

    data_type: Literal[SmartDatasetVariableDataType.CATEGORICAL] = (
        SmartDatasetVariableDataType.CATEGORICAL
    )
    """The value type of the binned variable; always ``CATEGORICAL``."""

    key: str
    """The computed identifier of the bin (``<variable key>#<category>``)."""

    variable: SmartDatasetMeasureOption | None = Field(default=None)
    """The categorical variable the bin splits on."""

    value: str | None = Field(default=None)
    """The category this bin groups."""


class SmartDatasetBooleanBinLabel(BaseAlbertModel):
    """A discrete comparison bin grouping the samples with one boolean value (🧪 Beta)."""

    type: Literal["boolean_value"] = "boolean_value"
    """The bin kind; always ``boolean_value``."""

    data_type: Literal[SmartDatasetVariableDataType.BOOLEAN] = SmartDatasetVariableDataType.BOOLEAN
    """The value type of the binned variable; always ``BOOLEAN``."""

    key: str
    """The computed identifier of the bin (``<variable key>#True``/``False``)."""

    variable: SmartDatasetMeasureOption | None = Field(default=None)
    """The boolean variable the bin splits on."""

    value: bool | None = Field(default=None)
    """The boolean value this bin groups."""


class SmartDatasetIndexBinLabel(BaseAlbertModel):
    """A discrete comparison bin grouping the samples under one record of the aggregation
    index (🧪 Beta)."""

    type: Literal["index_value"] = "index_value"
    """The bin kind; always ``index_value``."""

    data_type: Literal[SmartDatasetVariableDataType.CATEGORICAL] = (
        SmartDatasetVariableDataType.CATEGORICAL
    )
    """The value type reported for index bins; always ``CATEGORICAL``."""

    key: str
    """The record identifier key this bin groups."""

    aggregate_by: _ReportedAggregateBy | None = Field(default=None)
    """The aggregation level of the index."""

    identifiers: SmartDatasetRecordIdentifier | None = Field(default=None)
    """The record identifiers that define the bin."""


SmartDatasetBinLabel = Annotated[
    SmartDatasetCategoricalBinLabel | SmartDatasetBooleanBinLabel | SmartDatasetIndexBinLabel,
    Field(discriminator="type"),
]


class SmartDatasetDiscreteComparison(BaseAlbertModel):
    """A measure compared across the bins of an index or a categorical/boolean variable
    (🧪 Beta)."""

    type: Literal["discrete"] = "discrete"
    """The comparison kind; always ``discrete``."""

    measure: SmartDatasetMeasureOption
    """The measured value (y-axis)."""

    compare_across: SmartDatasetMeasureOption | _ReportedAggregateBy
    """The dimension the samples are split by: an aggregation level or a variable option."""

    aggregate_by: _ReportedAggregateBy
    """The aggregation level of the compared samples."""

    labels: list[SmartDatasetBinLabel]
    """The bin labels, aligned with ``data``."""

    data: list[float]
    """The mean (or representative) measure value per bin."""

    uncertainties: list[float | None]
    """The uncertainty (standard deviation) per bin. Entries are ``None`` when unavailable."""

    counts: list[int]
    """The number of observations per bin."""


class SmartDatasetContinuousComparison(BaseAlbertModel):
    """A measure compared against a numeric variable, as value pairs per record (🧪 Beta)."""

    type: Literal["continuous"] = "continuous"
    """The comparison kind; always ``continuous``."""

    measure: SmartDatasetMeasureOption
    """The measured value (y-axis)."""

    compare_across: SmartDatasetMeasureOption | _ReportedAggregateBy
    """The numeric variable the measure is plotted against (x-axis)."""

    aggregate_by: _ReportedAggregateBy
    """The aggregation level of the compared samples."""

    labels: list[SmartDatasetRecordIdentifier]
    """The record identifiers, aligned with ``data``."""

    data: list[tuple[float | None, float | None]]
    """The ``(compare-across, measure)`` value pair per record. Either element is ``None`` when no data is available."""

    uncertainties: list[tuple[float | None, float | None]]
    """The ``(compare-across, measure)`` uncertainty pair per record. Either element is ``None`` when unavailable."""

    counts: list[tuple[float | None, float | None]]
    """The ``(compare-across, measure)`` observation count pair per record. Either element is ``None`` when unavailable."""


SmartDatasetComparison = Annotated[
    SmartDatasetDiscreteComparison | SmartDatasetContinuousComparison,
    Field(discriminator="type"),
]
