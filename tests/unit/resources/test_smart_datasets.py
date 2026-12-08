import pytest
from pydantic import ValidationError

from albert.resources.design_operands import (
    IngredientAmountOperand,
    LabelFractionOperand,
    UnknownDescriptor,
)
from albert.resources.smart_datasets import (
    SmartDatasetAggregateBy,
    SmartDatasetCategoricalValue,
    SmartDatasetContrast,
    SmartDatasetNumericValue,
    SmartDatasetObjectiveSource,
    SmartDatasetScope,
    SmartDatasetTargetAssociations,
    SmartDatasetTargetSummary,
)
from albert.resources.targets import ComparisonOperator, NumericRange


@pytest.mark.parametrize(
    "raw, expected",
    [
        (None, None),
        (["WKS1", "WKS2"], ["WKS1", "WKS2"]),
        (["wks3"], ["WKS3"]),
        (["WKS1", "invalid", 123, None], ["WKS1"]),
        (["invalid", 42], None),
        ([], None),
    ],
)
def test_sheet_ids_filters_invalid_entries(raw, expected):
    """Test sheet_ids keeps only WKS-prefixed strings, coercing to None when none remain."""
    scope = SmartDatasetScope(sheet_ids=raw)
    assert scope.sheet_ids == expected


@pytest.mark.parametrize(
    "member, api_value",
    [
        (SmartDatasetAggregateBy.INV, "inventory"),
        (SmartDatasetAggregateBy.LOT, "lot"),
        (SmartDatasetAggregateBy.WFL, "workflow"),
        (SmartDatasetAggregateBy.PTD, "measurement"),
    ],
)
def test_aggregate_by_to_api_value(member, api_value):
    """Test SmartDatasetAggregateBy.to_api_value maps each member to its API string."""
    assert member.to_api_value() == api_value


@pytest.mark.parametrize(
    "api_value, member",
    [
        ("inventory", SmartDatasetAggregateBy.INV),
        ("lot", SmartDatasetAggregateBy.LOT),
        ("workflow", SmartDatasetAggregateBy.WFL),
        ("measurement", SmartDatasetAggregateBy.PTD),
    ],
)
def test_aggregate_by_from_api_value(api_value, member):
    """Test SmartDatasetAggregateBy.from_api_value maps each API string back to its member."""
    assert SmartDatasetAggregateBy.from_api_value(api_value) == member


def test_aggregate_by_from_api_value_rejects_unknown():
    """Test SmartDatasetAggregateBy.from_api_value raises for an unrecognized API value."""
    with pytest.raises(KeyError):
        SmartDatasetAggregateBy.from_api_value("unknown")


def _feature(key: str, descriptor: dict, family: str = "ingredient_amount") -> dict:
    return {
        "key": key,
        "family": family,
        "descriptor": descriptor,
        "value": None,
        "origin": "default",
    }


SUMMARY = {
    "schema_version": 1,
    "aggregate_by": "workflow",
    "num_samples": 3,
    "targets": {
        "TAR1": {
            "objective": {"operator": "gte", "value": 85, "source": "override"},
            "data_type": "numeric",
            "num_samples": 3,
            "num_meets_target": 1,
            "stats": {"min": 61.0, "max": 88.4, "mean": 73.8, "std": 11.26, "range": 27.4},
            "value_counts": None,
            "best": {"identifier": "INV1#LOT2#WFL3", "value": 88.4},
            "gap": -3.4,
            "relative_gap": -0.124,
        },
        "TAR2": {
            "objective": {"operator": "in-set", "value": ["ENM1"], "source": "target"},
            "data_type": "categorical",
            "num_samples": 3,
            "num_meets_target": 2,
            "stats": None,
            "value_counts": {"Pass": 2, "Fail": 1},
            "best": None,
            "gap": None,
            "relative_gap": None,
        },
        "TAR3": {
            "objective": None,
            "data_type": "numeric",
            "num_samples": 0,
            "num_meets_target": 0,
            "stats": None,
            "value_counts": None,
            "best": None,
            "gap": None,
            "relative_gap": None,
        },
    },
    "num_meets_all_targets": 1,
    "meets_all_targets": [
        {
            "identifiers": {
                "type": "albert_experiment",
                "key": "INV1#LOT2#WFL3",
                "inventory_id": "INV1",
                "lot_id": "LOT2",
                "workflow_interval": "WFL3",
                "project_id": "PRO1",
            },
            "targets": {
                "TAR1": {"type": "mean", "mean": 88.4, "std": 1.1, "count": 3},
                "TAR2": {"type": "mode", "mode": "Pass", "frequency": 1.0, "count": 3},
            },
        }
    ],
    "num_does_not_meet_all_targets": 2,
    "does_not_meet_all_targets": ["INV4#LOT1#WFL3", "INV5#LOT1#WFL3"],
}


def test_target_summary_parses_a_numeric_target():
    """Test that a numeric target keeps its goal, statistics, best sample and gaps."""
    entry = SmartDatasetTargetSummary.model_validate(SUMMARY).targets["TAR1"]

    assert entry.objective.source == SmartDatasetObjectiveSource.OVERRIDE
    assert (entry.objective.operator, entry.objective.value) == (ComparisonOperator.GTE, 85)
    assert (entry.stats.range, entry.best.identifier) == (27.4, "INV1#LOT2#WFL3")
    assert (entry.gap, entry.relative_gap) == (-3.4, -0.124)


def test_target_summary_parses_a_categorical_target_with_null_gaps():
    """Test that a categorical target keeps its category counts and has no gaps."""
    entry = SmartDatasetTargetSummary.model_validate(SUMMARY).targets["TAR2"]

    assert entry.value_counts == {"Pass": 2, "Fail": 1}
    assert (entry.stats, entry.best, entry.gap, entry.relative_gap) == (None, None, None, None)


def test_target_summary_parses_a_target_without_a_goal():
    """Test that a target without a goal parses with no objective."""
    entry = SmartDatasetTargetSummary.model_validate(SUMMARY).targets["TAR3"]

    assert entry.objective is None


def test_target_summary_parses_sample_values_by_kind():
    """Test that each sample's target values parse as a mean or a mode by their kind."""
    (entry,) = SmartDatasetTargetSummary.model_validate(SUMMARY).meets_all_targets

    assert entry.targets == {
        "TAR1": SmartDatasetNumericValue(mean=88.4, std=1.1, count=3),
        "TAR2": SmartDatasetCategoricalValue(mode="Pass", frequency=1.0, count=3),
    }


def test_target_summary_keeps_every_identifier_field():
    """Test that each sample's identifiers keep every platform field, project_id included."""
    (entry,) = SmartDatasetTargetSummary.model_validate(SUMMARY).meets_all_targets

    assert entry.identifiers.project_id == "PRO1"
    assert (
        entry.identifiers.model_dump(mode="json", exclude_none=True)
        == SUMMARY["meets_all_targets"][0]["identifiers"]
    )


def test_target_summary_parses_empty_sample_lists():
    """Test that a summary with no sample meeting or missing every goal parses."""
    raw = {
        **SUMMARY,
        "num_meets_all_targets": 0,
        "meets_all_targets": [],
        "num_does_not_meet_all_targets": 0,
        "does_not_meet_all_targets": [],
    }

    summary = SmartDatasetTargetSummary.model_validate(raw)

    assert (summary.meets_all_targets, summary.does_not_meet_all_targets) == ([], [])


@pytest.mark.parametrize(
    "objective, value",
    [
        (
            {"operator": "between", "value": {"min": 1, "max": 4}, "source": "target"},
            NumericRange(min=1, max=4),
        ),
        ({"operator": "eq", "value": "7", "source": "target"}, "7"),
        ({"operator": "gte", "value": None, "source": "target"}, None),
    ],
)
def test_objective_value_parses_by_shape(objective, value):
    """Test that a goal value parses as a range, text, or nothing for a stored goal without one."""
    raw = {**SUMMARY, "targets": {"TAR1": {**SUMMARY["targets"]["TAR1"], "objective": objective}}}

    summary = SmartDatasetTargetSummary.model_validate(raw)

    assert summary.targets["TAR1"].objective.value == value


def test_objective_keeps_an_unknown_source_as_text():
    """Test that a goal source this version does not know is kept as plain text."""
    objective = {"operator": "gte", "value": 1, "source": "recommended"}
    raw = {**SUMMARY, "targets": {"TAR1": {**SUMMARY["targets"]["TAR1"], "objective": objective}}}

    summary = SmartDatasetTargetSummary.model_validate(raw)

    assert summary.targets["TAR1"].objective.source == "recommended"


@pytest.mark.parametrize(
    "raw, member",
    [
        ("workflow", SmartDatasetAggregateBy.WFL),
        ("measurement", SmartDatasetAggregateBy.PTD),
        ("lot", SmartDatasetAggregateBy.LOT),
        (SmartDatasetAggregateBy.INV, SmartDatasetAggregateBy.INV),
    ],
)
def test_aggregate_by_parses_from_the_platform_name(raw, member):
    """Test that the aggregation level parses from its platform name or the enum member."""
    assert (
        SmartDatasetContrast.model_validate({**CONTRAST, "aggregate_by": raw}).aggregate_by
        == member
    )


def test_aggregate_by_rejects_an_unknown_level():
    """Test that an aggregation level that is not a known name fails to parse."""
    with pytest.raises(ValidationError):
        SmartDatasetContrast.model_validate({**CONTRAST, "aggregate_by": "sample"})


ASSOCIATIONS = {
    "schema_version": 1,
    "aggregate_by": "workflow",
    "targets": {
        "TAR1": {
            "num_samples": 24,
            "low_confidence": False,
            "skipped_reason": None,
            "objective": {"operator": "gt", "value": 12, "source": "target"},
            "dimensions": [
                {
                    "feature": _feature(
                        "ingredient/INVA1", {"type": "ingredientAmount", "ingredient": "INVA1"}
                    ),
                    "association": 0.54,
                    "q_value": 0.32,
                    "correlated_with": ["label/TAG1"],
                    "conflicts_with": ["TAR2"],
                    "rank_stability": 0.9,
                },
                {
                    "feature": _feature(
                        "label/TAG1", {"type": "labelFraction", "label": "TAG1"}, "label_fraction"
                    ),
                    "association": -0.25,
                    "q_value": 0.42,
                    "correlated_with": [],
                    "conflicts_with": [],
                },
                {
                    "feature": _feature(
                        "shape/1", {"type": "moleculeShape", "smiles": "CCO"}, "molecule"
                    ),
                    "association": 0.1,
                    "q_value": 1,
                    "correlated_with": [],
                    "conflicts_with": [],
                },
            ],
        },
        "TAR2": {
            "num_samples": 0,
            "low_confidence": True,
            "skipped_reason": "Fewer than 10 samples have a value for this target.",
            "objective": {"operator": "lt", "value": 12, "source": "target"},
            "dimensions": [],
        },
        "TAR3": {
            "num_samples": None,
            "low_confidence": False,
            "skipped_reason": "The target has no goal.",
            "dimensions": [],
            "objective": None,
        },
    },
}


def _ranked_features() -> list:
    rankings = SmartDatasetTargetAssociations.model_validate(ASSOCIATIONS)
    return [d.feature for d in rankings.targets["TAR1"].dimensions]


def test_ranked_feature_parses_a_known_descriptor_kind():
    """Test that a ranked feature's descriptor parses into its typed model."""
    ingredient, label, _ = _ranked_features()

    assert isinstance(ingredient.descriptor, IngredientAmountOperand)
    assert ingredient.descriptor.ingredient == "INVA1"
    assert isinstance(label.descriptor, LabelFractionOperand)


def test_ranked_feature_keeps_a_new_descriptor_kind_as_unknown():
    """Test that a descriptor kind this version does not know parses as unknown."""
    *_, new_kind = _ranked_features()

    assert isinstance(new_kind.descriptor, UnknownDescriptor)
    assert (new_kind.descriptor.type, new_kind.family) == ("moleculeShape", "molecule")


@pytest.mark.parametrize(
    "target_id, num_samples, objective_set, reason",
    [
        ("TAR2", 0, True, "Fewer than 10 samples have a value for this target."),
        ("TAR3", None, False, "The target has no goal."),
    ],
)
def test_target_ranking_parses_a_skipped_target(target_id, num_samples, objective_set, reason):
    """Test that a skipped target parses with its reason, sample count and no dimensions."""
    ranking = SmartDatasetTargetAssociations.model_validate(ASSOCIATIONS).targets[target_id]

    assert (ranking.skipped_reason, ranking.num_samples) == (reason, num_samples)
    assert (ranking.objective is not None, ranking.dimensions) == (objective_set, [])


def test_target_association_keeps_new_ranking_fields():
    """Test that a ranking field this version does not model is kept on the dimension."""
    rankings = SmartDatasetTargetAssociations.model_validate(ASSOCIATIONS)

    dimension = rankings.targets["TAR1"].dimensions[0]
    assert dimension.model_extra == {"rank_stability": 0.9}
    assert (dimension.association, dimension.conflicts_with) == (0.54, ["TAR2"])


CONTRAST = {
    "schema_version": 1,
    "aggregate_by": "workflow",
    "num_primary_samples": 5,
    "num_reference_samples": 7,
    "low_confidence": False,
    "dimensions": [
        {
            "feature": _feature(
                "ingredient/INVA2", {"type": "ingredientAmount", "ingredient": "INVA2"}
            ),
            "separation": 1,
            "effect_size": None,
            "q_value": 0.026,
            "primary": {"mean": 0.33, "min": 0.3, "max": 0.35, "num_present": 5},
            "reference": {"mean": None, "min": None, "max": None, "num_present": 0},
            "correlated_with": [],
        }
    ],
}


def test_contrast_dimension_parses_an_empty_group_without_an_effect_size():
    """Test that a group with no values and a missing effect size parse as None."""
    (dimension,) = SmartDatasetContrast.model_validate(CONTRAST).dimensions

    assert dimension.effect_size is None
    assert dimension.reference.model_dump() == {
        "mean": None,
        "min": None,
        "max": None,
        "num_present": 0,
    }
