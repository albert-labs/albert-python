"""Resources for design model evaluations (🧪 Beta).

A design model evaluation measures one published design model config against one Smart
Dataset: cross-validation metrics, held-out predictions and feature importances. It is
its own platform resource, decoupled from candidate generation.
"""

import sys
from datetime import datetime
from typing import Annotated

from pydantic import ConfigDict, Field

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import (
    DesignModelConfigId,
    DesignModelEvaluationId,
    ProjectId,
    SmartDatasetId,
)
from albert.core.shared.models.base import AuditFields, BaseResource
from albert.resources.chats import ChatSessionRef
from albert.resources.design import DesignRunViolation
from albert.resources.design_model_configs import FeatureFamily, OutputDataType
from albert.resources.design_operands import QuantityOperandRead

if sys.version_info >= (3, 11):  # pragma: no cover (py311+)
    from enum import StrEnum
else:  # pragma: no cover (py311+)
    from enum import Enum

    class StrEnum(str, Enum):
        pass


class DesignModelEvaluationState(StrEnum):
    """Lifecycle of a design model evaluation. Orthogonal to its soft-delete ``status``."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETE = "complete"
    ERROR = "error"


class DesignModelEvaluationStage(StrEnum):
    """Detail on what a ``running`` evaluation is doing."""

    BUILDING_MODELS = "building_models"
    EVALUATING = "evaluating"


class NumericEvaluationMetric(StrEnum):
    """A metric available for numeric targets."""

    AMP = "amp"
    AMP_ROBUST = "amp_robust"
    R2 = "r2"
    R2_UNCLIPPED = "r2_unclipped"
    RMSE = "rmse"
    LOG_RMSE = "log_rmse"
    MAE = "mae"


class CategoricalEvaluationMetric(StrEnum):
    """A metric available for categorical targets."""

    PRECISION = "precision"
    RECALL = "recall"
    F1 = "f1"
    LOG_LOSS = "log_loss"


class EvaluationMetricName(StrEnum):
    """Every metric name an evaluation result can report, across target data types."""

    AMP = "amp"
    AMP_ROBUST = "amp_robust"
    R2 = "r2"
    R2_UNCLIPPED = "r2_unclipped"
    RMSE = "rmse"
    LOG_RMSE = "log_rmse"
    MAE = "mae"
    PRECISION = "precision"
    RECALL = "recall"
    F1 = "f1"
    LOG_LOSS = "log_loss"


class CrossValidationSettings(BaseAlbertModel):
    """Cross-validation sizing for a design model evaluation.

    All fields are optional; omit a field (or pass ``None``) to use the platform
    default for that knob. Values outside the allowed ranges are rejected before the
    evaluation is submitted.
    """

    # A lenient read instance (a subclass) passed into a request is checked against this
    # strict model again, so content this version does not model is refused, not dropped.
    model_config = ConfigDict(extra="forbid", revalidate_instances="subclass-instances")

    num_folds: int | None = Field(default=None, alias="numFolds")
    """Folds per replicate (default ``10``, range ``2``–``20``). A dataset with fewer
    rows than folds is cross-validated leave-one-out."""

    num_replicates: int | None = Field(default=None, alias="numReplicates")
    """Replicates of the whole cross-validation (default ``3``, range ``1``–``10``)."""

    random_seed: int | None = Field(default=None, alias="randomSeed")
    """Seed for the fold assignment (default ``42``, range ``0``–``4294967295``)."""


class EvaluationMetricsSettings(BaseAlbertModel):
    """The metrics an evaluation computes, per target data type.

    Each list must name at least one metric. Omit a list (or pass ``None``) to use the
    platform default for that data type. Metric names outside the documented sets are
    rejected.
    """

    # A lenient read instance (a subclass) passed into a request is checked against this
    # strict model again, so content this version does not model is refused, not dropped.
    model_config = ConfigDict(extra="forbid", revalidate_instances="subclass-instances")

    numeric: list[NumericEvaluationMetric] | None = Field(default=None)
    """Metrics for numeric targets (default ``amp``, ``r2_unclipped``, ``rmse``,
    ``mae``). ``r2`` is clipped at 0; ``r2_unclipped`` is not, so a model worse than
    predicting the mean reads as negative."""

    categorical: list[CategoricalEvaluationMetric] | None = Field(default=None)
    """Metrics for categorical targets (default ``precision``, ``recall``, ``f1``)."""


class FeatureImportanceSettings(BaseAlbertModel):
    """Permutation-importance sizing for a design model evaluation.

    All fields are optional; omit a field (or pass ``None``) to use the platform
    default for that knob. Values outside the allowed ranges are rejected before the
    evaluation is submitted.
    """

    # A lenient read instance (a subclass) passed into a request is checked against this
    # strict model again, so content this version does not model is refused, not dropped.
    model_config = ConfigDict(extra="forbid", revalidate_instances="subclass-instances")

    num_repeats: int | None = Field(default=None, alias="numRepeats")
    """Permutation repeats per feature (default ``5``, range ``1``–``20``)."""

    max_num_samples: int | None = Field(default=None, alias="maxNumSamples")
    """Cap on rows scored for importance (range ``10`` and up). ``None`` keeps the
    platform default."""


class DesignModelEvaluationSettings(BaseAlbertModel):
    """The settings to create a design model evaluation with.

    Every section is optional; omit a section (or pass ``None``) to use the platform
    defaults. Unknown fields are rejected. The record stores the resolved values with
    the defaults filled in; read them as
    [`DesignModelEvaluationSettingsRead`][albert.resources.design_model_evaluations.DesignModelEvaluationSettingsRead].
    """

    # A lenient read instance (a subclass) passed into a request is checked against this
    # strict model again, so content this version does not model is refused, not dropped.
    model_config = ConfigDict(extra="forbid", revalidate_instances="subclass-instances")

    cross_validation: CrossValidationSettings | None = Field(default=None, alias="crossValidation")
    """Cross-validation sizing."""

    metrics: EvaluationMetricsSettings | None = Field(default=None)
    """The metrics computed, per target data type."""

    feature_importance: FeatureImportanceSettings | None = Field(
        default=None, alias="featureImportance"
    )
    """Permutation-importance sizing."""


NumericEvaluationMetricRead = Annotated[
    NumericEvaluationMetric | str, Field(union_mode="left_to_right")
]
"""A numeric metric as read from the service. A name this version does not know yet is
kept as a plain string."""


CategoricalEvaluationMetricRead = Annotated[
    CategoricalEvaluationMetric | str, Field(union_mode="left_to_right")
]
"""A categorical metric as read from the service. A name this version does not know yet
is kept as a plain string."""


class CrossValidationSettingsRead(CrossValidationSettings):
    """Cross-validation sizing as stored on an evaluation record.

    Keeps fields this version does not know yet.
    """

    model_config = ConfigDict(extra="allow")


class EvaluationMetricsSettingsRead(EvaluationMetricsSettings):
    """The metrics an evaluation computes, as stored on the record.

    A metric name this version does not know yet is kept as a plain string. Keeps
    fields this version does not know yet.
    """

    model_config = ConfigDict(extra="allow")

    numeric: list[NumericEvaluationMetricRead] | None = Field(default=None)
    """Metrics for numeric targets. A name this version does not know yet is kept as a
    plain string."""

    categorical: list[CategoricalEvaluationMetricRead] | None = Field(default=None)
    """Metrics for categorical targets. A name this version does not know yet is kept
    as a plain string."""


class FeatureImportanceSettingsRead(FeatureImportanceSettings):
    """Permutation-importance sizing as stored on an evaluation record.

    Keeps fields this version does not know yet.
    """

    model_config = ConfigDict(extra="allow")


class DesignModelEvaluationSettingsRead(DesignModelEvaluationSettings):
    """The settings an evaluation ran with, as stored on the record.

    The resolved values with the platform defaults filled in. Keeps sections and
    fields this version does not know yet.
    """

    model_config = ConfigDict(extra="allow")

    cross_validation: CrossValidationSettingsRead | None = Field(
        default=None, alias="crossValidation"
    )
    """Cross-validation sizing."""

    metrics: EvaluationMetricsSettingsRead | None = Field(default=None)
    """The metrics computed, per target data type."""

    feature_importance: FeatureImportanceSettingsRead | None = Field(
        default=None, alias="featureImportance"
    )
    """Permutation-importance sizing."""


class EvaluationMetric(BaseAlbertModel):
    """One metric computed for a target."""

    name: EvaluationMetricName | str = Field(union_mode="left_to_right")
    """The metric. A name this version does not know yet is kept as a plain string."""

    mean: float
    """Mean across folds and replicates."""

    std: float
    """Standard error of the metric over the held-out predictions."""


class EvaluationCalibration(BaseAlbertModel):
    """Uncertainty calibration of the predictive distribution. Numeric targets only."""

    coverage1_sigma: float = Field(alias="coverage1Sigma")
    """Share of held-out actuals inside the central 68.27% predictive interval (the
    ±1 sigma band of a normal); about ``0.68`` when calibrated, for any predictive
    shape."""


class FeatureImportance(BaseAlbertModel):
    """One feature's permutation importance for a target.

    Sorted by importance descending within its target. Joins to the config's resolved
    features by ``key``.
    """

    key: str
    """Stable feature key, such as ``ingredient/<INV id>`` or
    ``parameter/<composite key>/<category>``. Treat a key as opaque."""

    family: FeatureFamily | str = Field(union_mode="left_to_right")
    """The feature family. A family this version does not know yet is kept as a plain
    string."""

    descriptor: QuantityOperandRead
    """The quantity the feature computes. A kind this version does not know yet parses
    to ``UnknownDescriptor``."""

    value: str | None = Field(default=None)
    """The category a one-hot parameter feature encodes; ``None`` otherwise."""

    origin: str = Field(default="default")
    """``default`` for an always-computed feature; otherwise the key of the extra
    feature that authored it."""

    importance: float
    """Permutation importance, clipped at 0 and normalized to sum to 1 across this
    target's features."""


class EvaluationTargetResult(BaseAlbertModel):
    """One model output's results, in the config's output order.

    Two evaluations are comparable only on the same dataset with matching
    ``n_samples``.
    """

    target_id: str = Field(alias="targetId")
    """The performance target (format ``TAR...``) these results measure."""

    data_type: OutputDataType | str = Field(alias="dataType", union_mode="left_to_right")
    """``numeric`` or ``categorical``. A data type this version does not know yet is
    kept as a plain string."""

    n_samples: int = Field(alias="nSamples")
    """Measured rows used for this target."""

    estimator: str | None = Field(default=None)
    """The learner trained for this target, by its engine name. Can differ from the
    config's choice; ``warnings`` says when. Absent on records written before it was
    captured."""

    metrics: list[EvaluationMetric] = Field(default_factory=list)
    """The requested metrics."""

    baseline: list[EvaluationMetric] | None = Field(default=None)
    """Categorical targets only: the same metrics computed for the training-fold
    majority class. On imbalanced classes a majority-class guess can score well, so a
    target whose metrics only match the baseline has no signal. Absent on numeric
    targets, where ``r2_unclipped`` and ``amp`` already compare the model with
    predicting the mean, and on records written before it was captured."""

    calibration: EvaluationCalibration | None = Field(default=None)
    """Uncertainty calibration. Numeric targets only; absent otherwise and on records
    written before it was captured."""

    feature_importances: list[FeatureImportance] = Field(
        default_factory=list, alias="featureImportances"
    )
    """Permutation importances of this target's features, sorted descending."""

    warnings: list[DesignRunViolation] = Field(default_factory=list)
    """Notes about this target's result that the reader should weigh, such as the
    estimator being downgraded. Empty when there are none."""


class DesignModelEvaluationResults(BaseAlbertModel):
    """An evaluation's per-target results. Present once the record is ``complete``."""

    targets: list[EvaluationTargetResult] = Field(default_factory=list)
    """One result per model output, in the config's output order."""


class PredictionRow(BaseAlbertModel):
    """One held-out prediction; a row appears once per replicate."""

    experiment_id: str = Field(alias="experimentId")
    """The Smart Dataset experiment key."""

    fold: int
    """The cross-validation fold the row was held out in."""

    replicate: int
    """The replicate of that fold."""

    actual: float | str
    """The measured value; a number on a numeric target, the class on a categorical one."""

    predicted: float | str
    """The predicted value, in the same shape as ``actual``."""

    uncertainty: float | None = Field(default=None)
    """Predictive spread: the standard deviation for a normal predictive, the
    normal-equivalent IQR/1.349 otherwise. Numeric rows only."""

    probability: float | None = Field(default=None)
    """Probability of the predicted class. Categorical rows only."""


class PredictionTargetResults(BaseAlbertModel):
    """The held-out predictions for one target."""

    target_id: str = Field(alias="targetId")
    """The performance target (format ``TAR...``) predicted."""

    data_type: OutputDataType | str = Field(alias="dataType", union_mode="left_to_right")
    """``numeric`` or ``categorical``. A data type this version does not know yet is
    kept as a plain string."""

    rows: list[PredictionRow] = Field(default_factory=list)
    """One row per held-out prediction."""


class DesignModelEvaluationPredictions(BaseAlbertModel):
    """An evaluation's held-out predictions, available once the record is ``complete``."""

    model_evaluation_id: DesignModelEvaluationId = Field(alias="modelEvaluationId")
    """The evaluation (format ``DME...``) the predictions belong to."""

    targets: list[PredictionTargetResults] = Field(default_factory=list)
    """The predictions, one entry per target."""


class DesignModelEvaluationNames(BaseAlbertModel):
    """The display names of every platform id an evaluation mentions.

    Resolved on every read and never stored, so a rename shows on the next read.
    """

    names: dict[str, str] = Field(default_factory=dict)
    """Display name per platform id the record mentions: ingredients, tags, local
    labels, parameter parts and targets, keyed by id."""


class DesignModelEvaluation(BaseResource, protected_namespaces=()):
    """A stored design model evaluation and its status.

    An evaluation measures one published design model config against one Smart
    Dataset. Poll ``state`` until it is ``complete``, then read ``results`` and the
    held-out predictions.
    """

    id: DesignModelEvaluationId | None = Field(default=None)
    """The unique identifier of the evaluation (format ``DME...``)."""

    schema_version: int | None = Field(default=None, alias="schemaVersion")
    """The version of the evaluation record layout."""

    name: str | None = Field(default=None, min_length=1)
    """Display name of the evaluation."""

    description: str | None = Field(default=None)
    """Free-text description of the evaluation."""

    parent_id: ProjectId | None = Field(default=None, alias="parentId")
    """The project (format ``PRO...``) that owns the evaluation and controls access to it."""

    model_config_id: DesignModelConfigId | None = Field(default=None, alias="modelConfigId")
    """The published design model config (format ``DMC...``) under evaluation."""

    smart_dataset_id: SmartDatasetId | None = Field(default=None, alias="smartDatasetId")
    """The Smart Dataset (format ``SDT...``) evaluated against."""

    state: DesignModelEvaluationState | str | None = Field(
        default=None, union_mode="left_to_right"
    )
    """Lifecycle state: ``queued``, ``running``, ``complete`` or ``error``. A state this
    version does not know yet is kept as a plain string."""

    stage: DesignModelEvaluationStage | str | None = Field(
        default=None, union_mode="left_to_right"
    )
    """What the evaluation is doing while ``running``. A stage this version does not
    know yet is kept as a plain string."""

    violations: list[DesignRunViolation] | None = Field(default=None)
    """Why the evaluation failed. Populated when ``state`` is ``error``."""

    started_at: datetime | None = Field(default=None, alias="startedAt")
    """When the evaluation started."""

    ended_at: datetime | None = Field(default=None, alias="endedAt")
    """When the evaluation reached a terminal state."""

    settings: DesignModelEvaluationSettingsRead | None = Field(default=None)
    """The settings the evaluation runs with, with the platform defaults filled in."""

    results: DesignModelEvaluationResults | None = Field(default=None)
    """Per-target metrics, baselines and feature importances. ``None`` until the record
    is ``complete``."""

    version: int | None = Field(default=None)
    """Version counter of the record."""

    created: AuditFields | None = Field(default=None, alias="created", frozen=True)
    """Audit fields for the creation of the evaluation."""

    updated: AuditFields | None = Field(default=None, alias="updated", frozen=True)
    """Audit fields for the last update of the evaluation."""


class CreateDesignModelEvaluationRequest(BaseAlbertModel):
    """The details needed to evaluate a published design model config."""

    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    model_config_id: DesignModelConfigId = Field(alias="modelConfigId")
    """The published design model config (format ``DMC...``) to evaluate."""

    smart_dataset_id: SmartDatasetId = Field(alias="smartDatasetId")
    """The Smart Dataset (format ``SDT...``) to evaluate against."""

    parent_id: ProjectId | None = Field(default=None, alias="parentId")
    """The project (format ``PRO...``) that owns the evaluation. Defaults to the
    dataset's project."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    """Display name of the evaluation. A name is generated when omitted."""

    settings: DesignModelEvaluationSettings | None = Field(default=None)
    """Evaluation sizing. Omitted knobs take the platform defaults. Unknown fields and
    metric names are rejected."""

    session: ChatSessionRef | None = Field(default=None)
    """Chat session to notify when the evaluation reaches a terminal state."""
