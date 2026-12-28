import pytest
from pydantic import TypeAdapter, ValidationError

from albert.resources.design_operands import (
    IngredientAmountOperand,
    LabelFractionOperand,
    UnknownDescriptor,
)
from albert.resources.smart_datasets import (
    SmartDatasetAggregateBy,
    SmartDatasetBooleanBinLabel,
    SmartDatasetCategoricalBinLabel,
    SmartDatasetCategoricalValue,
    SmartDatasetCompareAcrossOptions,
    SmartDatasetComparison,
    SmartDatasetContinuousComparison,
    SmartDatasetContrast,
    SmartDatasetDiscreteComparison,
    SmartDatasetIndexBinLabel,
    SmartDatasetMeasureOption,
    SmartDatasetMeasureOptions,
    SmartDatasetNumericValue,
    SmartDatasetObjectiveSource,
    SmartDatasetProposedObjective,
    SmartDatasetScope,
    SmartDatasetTargetAssociations,
    SmartDatasetTargetReach,
    SmartDatasetTargetSummary,
    SmartDatasetVariableDataType,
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
            "reach": "in_reach",
            "proposed_objective": None,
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
            "reach": "not_assessed",
            "proposed_objective": None,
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


def test_target_summary_parses_reach_and_proposed_objective():
    """Test that a target's reach and proposed objective parse, when present."""
    summary = SmartDatasetTargetSummary.model_validate(SUMMARY)

    assert summary.targets["TAR1"].reach == SmartDatasetTargetReach.IN_REACH
    assert summary.targets["TAR1"].proposed_objective is None
    assert summary.targets["TAR2"].reach == SmartDatasetTargetReach.NOT_ASSESSED


def test_target_summary_parses_an_out_of_reach_proposal():
    """Test that an out-of-reach target's proposed objective keeps operator and value."""
    raw = {
        **SUMMARY,
        "targets": {
            "TAR9": {
                **SUMMARY["targets"]["TAR1"],
                "num_meets_target": 0,
                "reach": "out_of_reach",
                "proposed_objective": {"operator": "gte", "value": 55},
            }
        },
    }

    entry = SmartDatasetTargetSummary.model_validate(raw).targets["TAR9"]

    assert entry.reach == SmartDatasetTargetReach.OUT_OF_REACH
    assert entry.proposed_objective == SmartDatasetProposedObjective(operator="gte", value=55)


def test_target_summary_without_reach_fields_parses_as_none():
    """Test that a summary from before the reach fields still parses, as None."""
    entry = SmartDatasetTargetSummary.model_validate(SUMMARY).targets["TAR3"]

    assert entry.reach is None
    assert entry.proposed_objective is None


def test_target_summary_keeps_an_unknown_reach_as_text():
    """Test that a reach this version does not know yet is kept as plain text."""
    raw = {
        **SUMMARY,
        "targets": {"TAR9": {**SUMMARY["targets"]["TAR1"], "reach": "nearly_there"}},
    }

    entry = SmartDatasetTargetSummary.model_validate(raw).targets["TAR9"]

    assert entry.reach == "nearly_there"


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


MEASURE_OPTIONS = {
    "numeric_targets": [
        {
            "data_type": "numeric",
            "type": "property",
            "name": "TAR1",
            "key": "PropertyVariable#TAR1",
        }
    ],
    "inventory_amounts": [
        {
            "data_type": "numeric",
            "type": "material_amount",
            "name": "INV1",
            "key": "MaterialAmountVariable#INV1",
        }
    ],
    "numeric_parameters": [
        {
            "data_type": "numeric",
            "type": "parameter",
            "name": "PRG1#PRM1",
            "sources": ["property"],
            "key": "ParameterVariable#PRG1#PRM1",
        }
    ],
    "target_statistics": [
        {"data_type": "numeric", "type": "targets_met_count", "key": "TargetsMetCount"},
        {"data_type": "numeric", "type": "targets_met_fraction", "key": "TargetsMetFraction"},
    ],
}


def test_measure_options_parse_by_group():
    """Test that measure options parse grouped by kind, statistics without a name."""
    options = SmartDatasetMeasureOptions.model_validate(MEASURE_OPTIONS)

    assert options.numeric_targets[0].key == "PropertyVariable#TAR1"
    assert options.target_statistics[0].name is None
    assert options.target_statistics[1].type == "targets_met_fraction"


def test_measure_option_keeps_extra_keys_on_the_wire_round_trip():
    """Test that an option's extra keys (e.g. sources) survive a wire round trip."""
    raw = MEASURE_OPTIONS["numeric_parameters"][0]

    option = SmartDatasetMeasureOption.model_validate(raw)

    assert option.model_dump(by_alias=True, mode="json", exclude_none=True) == raw


COMPARE_ACROSS_OPTIONS = {
    "indices": {"options": ["inventory"], "data_type": "categorical"},
    "numeric_targets": {
        "options": [MEASURE_OPTIONS["numeric_targets"][0]],
        "data_type": "numeric",
    },
    "categorical_targets": {"options": [], "data_type": None},
    "inventory_amounts": {
        "options": [MEASURE_OPTIONS["inventory_amounts"][0]],
        "data_type": "numeric",
    },
    "numeric_parameters": {
        "options": [MEASURE_OPTIONS["numeric_parameters"][0]],
        "data_type": "numeric",
    },
    "categorical_parameters": {
        "options": [
            {
                "data_type": "categorical",
                "type": "parameter",
                "name": "PRG1#PRM2",
                "sources": ["property"],
                "key": "ParameterVariable#PRG1#PRM2",
            }
        ],
        "data_type": "categorical",
    },
    "targets_met": {
        "options": [
            {
                "type": "target_met",
                "data_type": "boolean",
                "target": "TAR1",
                "key": "TargetMet#TAR1",
            }
        ],
        "data_type": "boolean",
    },
    "target_statistics": {
        "options": [MEASURE_OPTIONS["target_statistics"][0]],
        "data_type": "numeric",
    },
}


def test_compare_across_options_parse_index_levels_as_aggregation_members():
    """Test that index options parse as aggregation levels, reported as categorical."""
    options = SmartDatasetCompareAcrossOptions.model_validate(COMPARE_ACROSS_OPTIONS)

    assert options.indices.options == [SmartDatasetAggregateBy.INV]
    assert options.indices.data_type is SmartDatasetVariableDataType.CATEGORICAL


def test_compare_across_options_parse_variable_options():
    """Test that variable options parse as measure options, target-met flags included."""
    options = SmartDatasetCompareAcrossOptions.model_validate(COMPARE_ACROSS_OPTIONS)

    assert (
        options.categorical_parameters.options[0].data_type
        is SmartDatasetVariableDataType.CATEGORICAL
    )
    assert options.targets_met.options[0].model_dump(mode="json")["target"] == "TAR1"
    assert options.categorical_targets.options == []


COMPARE_DISCRETE = {
    "type": "discrete",
    "measure": MEASURE_OPTIONS["numeric_targets"][0],
    "compare_across": "inventory",
    "aggregate_by": "inventory",
    "labels": [
        {
            "type": "index_value",
            "data_type": "categorical",
            "aggregate_by": "inventory",
            "identifiers": {
                "type": "albert_inventory",
                "key": "INV1-001",
                "inventory_id": "INV1-001",
            },
            "key": "INV1-001",
        },
        {
            "type": "index_value",
            "data_type": "categorical",
            "aggregate_by": "inventory",
            "identifiers": {
                "type": "albert_inventory",
                "key": "INV1-002",
                "inventory_id": "INV1-002",
            },
            "key": "INV1-002",
        },
    ],
    "data": [1.25, 2.75],
    "uncertainties": [0.12, None],
    "counts": [5, 1],
}

COMPARE_DISCRETE_OVER_VARIABLE = {
    **COMPARE_DISCRETE,
    "compare_across": {
        "data_type": "categorical",
        "type": "property",
        "name": "TAR2",
        "key": "PropertyVariable#TAR2",
    },
    "labels": [
        {
            "type": "categorical_value",
            "data_type": "categorical",
            "variable": {
                "type": "property",
                "data_type": "categorical",
                "name": "TAR2",
                "key": "PropertyVariable#TAR2",
            },
            "value": "A",
            "key": "PropertyVariable#TAR2#A",
        },
        {
            "type": "boolean_value",
            "data_type": "boolean",
            "variable": {
                "type": "target_met",
                "data_type": "boolean",
                "target": "TAR1",
                "key": "TargetMet#TAR1",
            },
            "value": True,
            "key": "TargetMet#TAR1#True",
        },
    ],
}

COMPARE_CONTINUOUS = {
    "type": "continuous",
    "measure": MEASURE_OPTIONS["numeric_targets"][0],
    "compare_across": MEASURE_OPTIONS["inventory_amounts"][0],
    "aggregate_by": "workflow",
    "labels": [
        {"type": "albert_inventory", "key": "INV1-001", "inventory_id": "INV1-001"},
        {"type": "albert_inventory", "key": "INV1-002", "inventory_id": "INV1-002"},
        {"type": "albert_inventory", "key": "INV1-003", "inventory_id": "INV1-003"},
    ],
    "data": [[0.8, 1.25], [2.1, 2.75], [None, 0.98]],
    "uncertainties": [[0.05, 0.12], [None, 0.3], [None, None]],
    "counts": [[3.0, 5.0], [None, 1.0], [None, 3.0]],
}


def test_compare_parses_a_discrete_comparison_over_the_index():
    """Test that a discrete comparison over the index parses its bins and series."""
    comparison = TypeAdapter(SmartDatasetComparison).validate_python(COMPARE_DISCRETE)

    assert isinstance(comparison, SmartDatasetDiscreteComparison)
    assert comparison.compare_across == SmartDatasetAggregateBy.INV
    assert comparison.aggregate_by == SmartDatasetAggregateBy.INV
    assert [label.key for label in comparison.labels] == ["INV1-001", "INV1-002"]
    assert isinstance(comparison.labels[0], SmartDatasetIndexBinLabel)
    assert comparison.labels[0].identifiers.inventory_id == "INV1-001"
    assert (comparison.data, comparison.uncertainties, comparison.counts) == (
        [1.25, 2.75],
        [0.12, None],
        [5, 1],
    )


def test_compare_parses_discrete_bin_labels_by_kind():
    """Test that categorical and boolean bins parse by their kind with their value."""
    comparison = TypeAdapter(SmartDatasetComparison).validate_python(
        COMPARE_DISCRETE_OVER_VARIABLE
    )

    category, flag = comparison.labels
    assert isinstance(category, SmartDatasetCategoricalBinLabel)
    assert (category.value, category.variable.key) == ("A", "PropertyVariable#TAR2")
    assert isinstance(flag, SmartDatasetBooleanBinLabel)
    assert (flag.value, flag.variable.type) == (True, "target_met")
    assert comparison.compare_across.key == "PropertyVariable#TAR2"


def test_compare_parses_a_continuous_comparison():
    """Test that a continuous comparison parses its identifier labels and value pairs."""
    comparison = TypeAdapter(SmartDatasetComparison).validate_python(COMPARE_CONTINUOUS)

    assert isinstance(comparison, SmartDatasetContinuousComparison)
    assert comparison.aggregate_by == SmartDatasetAggregateBy.WFL
    assert comparison.labels[0].key == "INV1-001"
    assert comparison.data == [(0.8, 1.25), (2.1, 2.75), (None, 0.98)]
    assert comparison.uncertainties[2] == (None, None)
    assert comparison.counts[0] == (3.0, 5.0)


def test_compare_discrete_over_a_variable_wire_round_trip():
    """Test that a comparison over a variable serializes its option and bin labels back to their wire shape."""
    comparison = TypeAdapter(SmartDatasetComparison).validate_python(
        COMPARE_DISCRETE_OVER_VARIABLE
    )

    dumped = comparison.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert dumped["type"] == "discrete"
    assert dumped["compare_across"] == COMPARE_DISCRETE_OVER_VARIABLE["compare_across"]
    assert dumped["labels"] == COMPARE_DISCRETE_OVER_VARIABLE["labels"]


def test_compare_rejects_an_unknown_comparison_kind():
    """Test that a comparison of a kind this version does not know fails to parse."""
    with pytest.raises(ValidationError):
        TypeAdapter(SmartDatasetComparison).validate_python(
            {**COMPARE_DISCRETE, "type": "unknown"}
        )
