"""Unit tests for the design-model-evaluation resource models: wire round-trips and tolerance."""

from copy import deepcopy

import pytest
from pydantic import ValidationError

from albert.resources.design_model_evaluations import (
    CreateDesignModelEvaluationRequest,
    CrossValidationSettings,
    DesignModelEvaluation,
    DesignModelEvaluationNames,
    DesignModelEvaluationPredictions,
    DesignModelEvaluationSettings,
    DesignModelEvaluationSettingsRead,
    DesignModelEvaluationState,
    EvaluationMetricsSettings,
    EvaluationTargetResult,
    FeatureImportanceSettings,
    NumericEvaluationMetric,
)
from albert.resources.design_operands import (
    IngredientAmountOperand,
    LabelFractionOperand,
    ParameterOperand,
    PropertyAggregationOperand,
    UnknownDescriptor,
)

_AUDIT = {"at": "2026-12-14T15:02:10Z", "by": "USR12", "byName": "Jane Doe"}

# The contract's completed-evaluation example.
COMPLETE_WIRE = {
    "id": "DME7c2d4e6f-1a3b-4c5d-9e7f-8a9b0c1d2e3f",
    "albertId": "DME7c2d4e6f-1a3b-4c5d-9e7f-8a9b0c1d2e3f",
    "schemaVersion": 1,
    "name": "Hardness, v2 features",
    "description": None,
    "parentId": "PRO3",
    "modelConfigId": "DMC12",
    "smartDatasetId": "SDT7",
    "state": "complete",
    "stage": None,
    "violations": [],
    "startedAt": "2026-12-14T15:02:11Z",
    "endedAt": "2026-12-14T15:03:40Z",
    "settings": {
        "crossValidation": {"numFolds": 10, "numReplicates": 3, "randomSeed": 42},
        "metrics": {
            "numeric": ["amp", "r2_unclipped", "rmse", "mae"],
            "categorical": ["precision", "recall", "f1"],
        },
        "featureImportance": {"numRepeats": 5, "maxNumSamples": None},
    },
    "results": {
        "targets": [
            {
                "targetId": "TAR9",
                "dataType": "numeric",
                "nSamples": 4200,
                "metrics": [
                    {"name": "amp", "mean": 0.3, "std": 0.05},
                    {"name": "r2_unclipped", "mean": 0.68, "std": 0.09},
                    {"name": "rmse", "mean": 4.2, "std": 0.6},
                    {"name": "mae", "mean": 3.1, "std": 0.4},
                ],
                "baseline": [
                    {"name": "amp", "mean": 0.0, "std": 0.0},
                    {"name": "r2_unclipped", "mean": -0.02, "std": 0.01},
                    {"name": "rmse", "mean": 6.0, "std": 0.2},
                    {"name": "mae", "mean": 5.0, "std": 0.2},
                ],
                "calibration": {"coverage1Sigma": 0.71},
                "featureImportances": [
                    {
                        "key": "property/mean/Viscosity",
                        "family": "ingredient_property",
                        "descriptor": {
                            "type": "propertyAggregation",
                            "basis": "mean",
                            "property": "Viscosity",
                        },
                        "origin": "default",
                        "importance": 0.31,
                    },
                    {
                        "key": "ingredient/INV12",
                        "family": "ingredient_amount",
                        "descriptor": {"type": "ingredientAmount", "ingredient": "INV12"},
                        "origin": "default",
                        "importance": 0.22,
                    },
                    {
                        "key": "parameter/PRG02#PRM09",
                        "family": "parameter",
                        "descriptor": {"type": "parameter", "parameter": "PRG02#PRM09"},
                        "origin": "default",
                        "importance": 0.09,
                    },
                ],
                "warnings": [
                    {
                        "code": "estimator_downgraded",
                        "message": "Estimator for target TAR9 was downgraded from "
                        "transformer to random forest: the training row count 4200 "
                        "exceeds the transformer limit of 3000 rows.",
                        "targetId": "TAR9",
                        "components": ["outputs/TAR9"],
                    }
                ],
            },
            {
                "targetId": "TAR11",
                "dataType": "categorical",
                "nSamples": 40,
                "metrics": [
                    {"name": "precision", "mean": 0.84, "std": 0.06},
                    {"name": "recall", "mean": 0.8, "std": 0.07},
                    {"name": "f1", "mean": 0.82, "std": 0.05},
                ],
                "baseline": [
                    {"name": "precision", "mean": 0.52, "std": 0.08},
                    {"name": "recall", "mean": 0.5, "std": 0.09},
                    {"name": "f1", "mean": 0.5, "std": 0.08},
                ],
                "featureImportances": [
                    {
                        "key": "parameter/DAT01#PRM07#UNI12/Oven",
                        "family": "parameter",
                        "descriptor": {"type": "parameter", "parameter": "DAT01#PRM07#UNI12"},
                        "value": "Oven",
                        "origin": "default",
                        "importance": 0.18,
                    },
                    {
                        "key": "label/TAG5",
                        "family": "label_fraction",
                        "descriptor": {"type": "labelFraction", "label": "TAG5"},
                        "origin": "default",
                        "importance": 0.12,
                    },
                ],
                "warnings": [],
            },
        ]
    },
    "status": "active",
    "version": 4,
    "created": _AUDIT,
    "updated": {"at": "2026-12-14T15:03:40Z", "by": "USR12", "byName": "Jane Doe"},
}


def _drop_nones(value):
    """Drop ``None`` values recursively, as ``exclude_none`` does on serialization."""
    if isinstance(value, dict):
        return {k: _drop_nones(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_drop_nones(item) for item in value]
    return value


def test_design_model_evaluation_round_trips_the_complete_example():
    """Test that the completed-evaluation example parses and re-serializes unchanged."""
    evaluation = DesignModelEvaluation.model_validate(COMPLETE_WIRE)

    # The ID is read once, as ``id`` (not ``albertId``); null fields are dropped by
    # ``exclude_none``.
    assert evaluation.model_dump(by_alias=True, mode="json", exclude_none=True) == _drop_nones(
        {k: v for k, v in COMPLETE_WIRE.items() if k != "albertId"}
    )


def test_results_carry_warnings_baseline_and_calibration():
    """Test the per-target warnings, the optional baseline and the calibration coverage."""
    target = DesignModelEvaluation.model_validate(COMPLETE_WIRE).results.targets[0]

    assert target.warnings[0].code == "estimator_downgraded"
    assert target.warnings[0].target_id == "TAR9"
    assert target.baseline[1].name == "r2_unclipped"
    assert target.baseline[1].mean == -0.02
    assert target.calibration.coverage1_sigma == 0.71


def test_target_result_defaults_warnings_and_tolerates_absent_optional_fields():
    """Test that a target result without warnings, baseline or calibration still parses."""
    target = EvaluationTargetResult.model_validate(
        {
            "targetId": "TAR9",
            "dataType": "numeric",
            "nSamples": 48,
            "metrics": [{"name": "r2", "mean": 0.71, "std": 0.08}],
            "featureImportances": [],
        }
    )

    assert target.warnings == []
    assert target.baseline is None
    assert target.calibration is None
    assert target.estimator is None


def test_unknown_result_values_are_kept_as_strings():
    """Test that metric names, families and codes this version does not know pass through."""
    target = EvaluationTargetResult.model_validate(
        {
            "targetId": "TAR9",
            "dataType": "future_type",
            "nSamples": 1,
            "metrics": [{"name": "brand_new_metric", "mean": 1.0, "std": 0.0}],
            "featureImportances": [
                {
                    "key": "molecularDescriptor/m1/2",
                    "family": "molecular_descriptor",
                    "descriptor": {"type": "molecularDescriptor", "molecule": "m1", "index": 2},
                    "origin": "default",
                    "importance": 0.5,
                }
            ],
            "warnings": [{"code": "brand_new_code", "message": "Something to know."}],
        }
    )

    assert target.metrics[0].name == "brand_new_metric"
    assert target.feature_importances[0].family == "molecular_descriptor"
    assert isinstance(target.feature_importances[0].descriptor, UnknownDescriptor)
    assert target.warnings[0].code == "brand_new_code"
    assert target.data_type == "future_type"


@pytest.mark.parametrize(
    ("descriptor", "expected_type"),
    [
        ({"type": "ingredientAmount", "ingredient": "INV1"}, IngredientAmountOperand),
        ({"type": "labelFraction", "label": "TAG1"}, LabelFractionOperand),
        ({"type": "parameter", "parameter": "PRG02#PRM09"}, ParameterOperand),
        (
            {"type": "propertyAggregation", "basis": "mean", "property": "Viscosity"},
            PropertyAggregationOperand,
        ),
    ],
)
def test_feature_importance_descriptor_discriminates_on_type(descriptor, expected_type):
    """Test that each descriptor kind parses to its operand model."""
    target = EvaluationTargetResult.model_validate(
        {
            "targetId": "TAR9",
            "dataType": "numeric",
            "nSamples": 1,
            "featureImportances": [
                {
                    "key": "k",
                    "family": "parameter",
                    "descriptor": descriptor,
                    "origin": "default",
                    "importance": 1.0,
                }
            ],
        }
    )

    assert isinstance(target.feature_importances[0].descriptor, expected_type)


def test_an_unknown_state_is_kept_as_a_string():
    """Test that a lifecycle state this version does not know parses without failing."""
    evaluation = DesignModelEvaluation.model_validate({"id": "DME123", "state": "paused"})

    assert evaluation.state == "paused"
    assert not isinstance(evaluation.state, DesignModelEvaluationState)


def test_id_normalizes_a_bare_uuid():
    """Test that a bare uuid is read as a prefixed evaluation id."""
    uuid = "0b7e2c1a-4f3d-4c8e-9a51-2d6f8b9e1c47"

    assert DesignModelEvaluation.model_validate({"id": uuid}).id == f"DME{uuid}"


def test_create_request_uses_wire_field_names():
    """Test that the create body serializes with the wire's camelCase names."""
    request = CreateDesignModelEvaluationRequest(
        model_config_id="DMC12",
        smart_dataset_id="SDT7",
        parent_id="PRO3",
        name="Hardness, v2 features",
        settings=DesignModelEvaluationSettings(
            cross_validation=CrossValidationSettings(num_folds=5),
            feature_importance=FeatureImportanceSettings(num_repeats=10, max_num_samples=100),
        ),
        session={
            "sourceSessionId": "6f1c2a9e-0d4b-4d8e-9b8f-1c0e5d2a7b31",
            "chatSessionId": "SES118",
        },
    )

    assert request.model_dump(by_alias=True, mode="json", exclude_none=True) == {
        "modelConfigId": "DMC12",
        "smartDatasetId": "SDT7",
        "parentId": "PRO3",
        "name": "Hardness, v2 features",
        "settings": {
            "crossValidation": {"numFolds": 5},
            "featureImportance": {"numRepeats": 10, "maxNumSamples": 100},
        },
        "session": {
            "sourceSessionId": "6f1c2a9e-0d4b-4d8e-9b8f-1c0e5d2a7b31",
            "chatSessionId": "SES118",
        },
    }


def test_create_request_rejects_unknown_fields():
    """Test that a field the create body does not declare fails validation."""
    with pytest.raises(ValidationError):
        CreateDesignModelEvaluationRequest(
            model_config_id="DMC12", smart_dataset_id="SDT7", timeout=60
        )


@pytest.mark.parametrize(
    "settings",
    [
        pytest.param({"unknownKnob": True}, id="settings"),
        pytest.param({"crossValidation": {"numFold": 5}}, id="cross-validation"),
        pytest.param({"metrics": {"numeric": ["rmse"], "unknownKnob": True}}, id="metrics"),
        pytest.param({"featureImportance": {"numRepeat": 5}}, id="feature-importance"),
    ],
)
def test_create_request_rejects_unknown_settings_fields_at_each_level(settings):
    """Test that an unknown field in any settings section fails validation."""
    with pytest.raises(ValidationError):
        CreateDesignModelEvaluationRequest(
            model_config_id="DMC12", smart_dataset_id="SDT7", settings=settings
        )


def test_create_request_revalidates_a_read_settings_instance():
    """Test that resolved settings holding a newer metric are refused on create, not dropped."""
    resolved = DesignModelEvaluationSettingsRead.model_validate(
        {"metrics": {"numeric": ["amp", "brand_new_metric"]}}
    )

    with pytest.raises(ValidationError):
        CreateDesignModelEvaluationRequest(
            model_config_id="DMC12", smart_dataset_id="SDT7", settings=resolved
        )


def test_settings_round_trip_the_resolved_wire_shape():
    """Test that resolved settings read back and re-serialize unchanged."""
    settings = DesignModelEvaluationSettingsRead.model_validate(
        {
            "crossValidation": {"numFolds": 10, "numReplicates": 3, "randomSeed": 42},
            "metrics": {"numeric": ["amp", "r2_unclipped", "rmse", "mae"]},
            "featureImportance": {"numRepeats": 5, "maxNumSamples": None},
        }
    )

    assert settings.model_dump(by_alias=True, mode="json", exclude_none=True) == {
        "crossValidation": {"numFolds": 10, "numReplicates": 3, "randomSeed": 42},
        "metrics": {"numeric": ["amp", "r2_unclipped", "rmse", "mae"]},
        "featureImportance": {"numRepeats": 5},
    }


def test_resolved_settings_keep_a_field_this_version_does_not_know():
    """Test that a future settings section parses on read and is kept."""
    settings = DesignModelEvaluationSettingsRead.model_validate(
        {"crossValidation": {"numFolds": 10, "foldStrategy": "grouped"}}
    )

    assert settings.cross_validation.num_folds == 10
    assert settings.model_dump(by_alias=True, mode="json", exclude_none=True) == {
        "crossValidation": {"numFolds": 10, "foldStrategy": "grouped"}
    }


def test_metrics_settings_reject_an_unknown_metric():
    """Test that a metric outside the allowed set fails validation."""
    with pytest.raises(ValidationError):
        EvaluationMetricsSettings(numeric=["brand_new_metric"])


def test_complete_record_with_a_future_metric_parses():
    """Test that a metric this version does not know parses in settings and results."""
    wire = deepcopy(COMPLETE_WIRE)
    wire["settings"]["metrics"]["numeric"].append("brand_new_metric")
    wire["results"]["targets"][0]["metrics"].append(
        {"name": "brand_new_metric", "mean": 12.3, "std": 0.1}
    )

    evaluation = DesignModelEvaluation.model_validate(wire)

    setting = evaluation.settings.metrics.numeric[-1]
    assert setting == "brand_new_metric"
    assert not isinstance(setting, NumericEvaluationMetric)
    assert evaluation.results.targets[0].metrics[-1].name == "brand_new_metric"


def test_predictions_parse_numeric_and_categorical_rows():
    """Test that the predictions example parses with its per-row shapes."""
    predictions = DesignModelEvaluationPredictions.model_validate(
        {
            "modelEvaluationId": "DME7c2d4e6f-1a3b-4c5d-9e7f-8a9b0c1d2e3f",
            "targets": [
                {
                    "targetId": "TAR9",
                    "dataType": "numeric",
                    "rows": [
                        {
                            "experimentId": "exp-0021",
                            "fold": 0,
                            "replicate": 0,
                            "actual": 61.0,
                            "predicted": 58.4,
                            "uncertainty": 3.9,
                        }
                    ],
                },
                {
                    "targetId": "TAR11",
                    "dataType": "categorical",
                    "rows": [
                        {
                            "experimentId": "exp-0021",
                            "fold": 1,
                            "replicate": 0,
                            "actual": "High",
                            "predicted": "High",
                            "probability": 0.81,
                        }
                    ],
                },
            ],
        }
    )

    numeric_row = predictions.targets[0].rows[0]
    categorical_row = predictions.targets[1].rows[0]
    assert numeric_row.uncertainty == 3.9
    assert numeric_row.probability is None
    assert categorical_row.actual == "High"
    assert categorical_row.probability == 0.81


def test_names_parse_the_names_map():
    """Test that the names example parses into a plain id-to-name map."""
    names = DesignModelEvaluationNames.model_validate(
        {"names": {"INV12": "Acrylic resin A-200", "TAR9": "Shore A hardness"}}
    )

    assert names.names == {"INV12": "Acrylic resin A-200", "TAR9": "Shore A hardness"}
