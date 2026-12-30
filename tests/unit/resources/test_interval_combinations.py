import pytest
from pydantic import ValidationError

from albert.exceptions import AlbertException
from albert.resources.interval_combinations import (
    BlockRules,
    CombinationOverride,
    Condition,
    ExclusionRule,
    InventoryExclusion,
    OverrideAction,
    RuleCondition,
    RuleOperator,
)
from albert.resources.tasks import Block
from albert.resources.workflows import (
    Interval,
    ParameterGroupSetpoints,
    ParameterSetpoint,
    Workflow,
)


def test_rule_condition_serialization():
    """Test RuleCondition serialization to camelCase wire format."""
    condition = RuleCondition(
        parameter_group_id="PRG247776",
        parameter_id="PRM100",
        row_id="ROW2",
        operator=RuleOperator.GTE,
        value="90",
        unit_id="UNI1",
        name="Temperature",
    )
    wire = condition.model_dump(by_alias=True, mode="json", exclude_none=True)
    assert wire == {
        "prgId": "PRG247776",
        "prmId": "PRM100",
        "rowId": "ROW2",
        "operator": "gte",
        "value": "90",
        "unitId": "UNI1",
        "name": "Temperature",
    }


def test_rule_condition_deserialization():
    """Test RuleCondition deserialization from wire camelCase format."""
    wire = {
        "prgId": "PRG247776",
        "prmId": "PRM100",
        "rowId": "ROW2",
        "operator": "gte",
        "value": 90,
    }
    condition = RuleCondition.model_validate(wire)
    assert condition.parameter_group_id == "PRG247776"
    assert condition.parameter_id == "PRM100"
    assert condition.row_id == "ROW2"
    assert condition.operator == RuleOperator.GTE
    assert condition.value == 90
    assert condition.unit_id is None


def test_combination_override_serialization():
    """Test CombinationOverride serialization."""
    override = CombinationOverride(
        key="PRG247776#PRM100#ROW4-PRG247776#PRM200#ROW9",
        action=OverrideAction.SKIP,
    )
    wire = override.model_dump(by_alias=True, mode="json", exclude_none=True)
    assert wire == {
        "key": "PRG247776#PRM100#ROW4-PRG247776#PRM200#ROW9",
        "action": "skip",
    }


def test_inventory_exclusion_serialization():
    """Test InventoryExclusion serialization to camelCase wire format."""
    exclusion = InventoryExclusion(
        inv_lot_unique_id="INV123#LOT456#1",
        interval_row_key="ROW3XROW7",
    )
    wire = exclusion.model_dump(by_alias=True, mode="json", exclude_none=True)
    assert wire == {
        "invLotUniqueId": "INV123#LOT456#1",
        "intervalRowKey": "ROW3XROW7",
    }


def test_inventory_exclusion_deserialization():
    """Test InventoryExclusion deserialization from wire camelCase format."""
    wire = {
        "id": "exc-uuid-1",
        "invLotUniqueId": "INV123#LOT456#1",
        "intervalRowKey": "ROW3XROW7",
    }
    exclusion = InventoryExclusion.model_validate(wire)
    assert exclusion.id == "exc-uuid-1"
    assert exclusion.inv_lot_unique_id == "INV123#LOT456#1"
    assert exclusion.interval_row_key == "ROW3XROW7"


@pytest.mark.parametrize(
    "missing_field",
    ["invLotUniqueId", "intervalRowKey"],
    ids=["missing-invLotUniqueId", "missing-intervalRowKey"],
)
def test_inventory_exclusion_requires_pair_fields(missing_field):
    """Test InventoryExclusion rejects a wire payload missing either pair field."""
    wire = {
        "invLotUniqueId": "INV123#LOT456#1",
        "intervalRowKey": "ROW3XROW7",
    }
    del wire[missing_field]
    with pytest.raises(ValidationError):
        InventoryExclusion.model_validate(wire)


def test_block_rules_parses_inventory_exclusions():
    """Test BlockRules parses inventoryExclusions from the wire envelope."""
    payload = {
        "taskId": "TASFOR123",
        "blockId": "BLK1",
        "rules": {"items": [], "lastKey": None},
        "overrides": [],
        "inventoryExclusions": [
            {
                "id": "exc-uuid-1",
                "invLotUniqueId": "INV123#LOT456#1",
                "intervalRowKey": "ROW3XROW7",
            }
        ],
    }
    block_rules = BlockRules.model_validate(payload)
    assert len(block_rules.inventory_exclusions) == 1
    assert block_rules.inventory_exclusions[0].id == "exc-uuid-1"
    assert block_rules.inventory_exclusions[0].inv_lot_unique_id == "INV123#LOT456#1"
    assert block_rules.inventory_exclusions[0].interval_row_key == "ROW3XROW7"


def test_block_rules_inventory_exclusions_default_empty():
    """Test BlockRules defaults inventoryExclusions to empty when the key is absent."""
    block_rules = BlockRules.model_validate({"taskId": "TASFOR123", "blockId": "BLK1"})
    assert block_rules.inventory_exclusions == []


def test_block_rules_unwrap_response():
    """Test BlockRules unwraps paginated rules envelope."""
    payload = {
        "taskId": "TASFOR123",
        "blockId": "BLK1",
        "rules": {
            "items": [
                {
                    "id": "rule-uuid-1",
                    "name": "High temp cutoff",
                    "conditions": [
                        {
                            "prgId": "PRG1",
                            "prmId": "PRM1",
                            "rowId": "ROW2",
                            "operator": "gt",
                            "value": 100,
                        }
                    ],
                }
            ],
            "lastKey": None,
        },
        "overrides": [
            {
                "id": "override-uuid-1",
                "key": "PRG1#PRM1#ROW2",
                "action": "unskip",
            }
        ],
    }
    block_rules = BlockRules.model_validate(payload)
    assert block_rules.task_id == "TASFOR123"
    assert block_rules.block_id == "BLK1"
    assert len(block_rules.rules) == 1
    assert block_rules.rules[0].id == "rule-uuid-1"
    assert block_rules.rules[0].name == "High temp cutoff"
    assert len(block_rules.rules[0].conditions) == 1
    assert block_rules.rules[0].conditions[0].parameter_group_id == "PRG1"
    assert len(block_rules.overrides) == 1
    assert block_rules.overrides[0].id == "override-uuid-1"
    assert block_rules.overrides[0].action == OverrideAction.UNSKIP


def test_block_rules_accepts_already_unwrapped_rules_list():
    """Test BlockRules accepts rules already given as a plain list (not the paginated envelope)."""
    payload = {
        "taskId": "TASFOR123",
        "blockId": "BLK1",
        "rules": [
            {
                "id": "rule-uuid-1",
                "name": "High temp cutoff",
                "conditions": [],
            }
        ],
        "overrides": [],
    }
    block_rules = BlockRules.model_validate(payload)
    assert len(block_rules.rules) == 1
    assert block_rules.rules[0].id == "rule-uuid-1"


def test_block_rules_unwrap_rules_ignores_non_dict_input():
    """Test the rules-unwrap validator leaves non-dict input for downstream validation to reject."""
    with pytest.raises(ValidationError):
        BlockRules.model_validate(["not", "a", "dict"])


def test_workflow_get_override_key():
    """Test Workflow.get_override_key builds compound keys in canonical order."""
    wf = Workflow(
        name="Screening Workflow",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(
                id="PRG247776",
                parameter_setpoints=[
                    ParameterSetpoint(
                        parameter_id="PRM100",
                        short_name="Temp",
                        intervals=[
                            Interval(value="25", unit={"id": "UNI1"}, row_id="ROW4"),
                            Interval(value="60", unit={"id": "UNI1"}, row_id="ROW5"),
                        ],
                    ),
                    ParameterSetpoint(
                        parameter_id="PRM200",
                        short_name="Speed",
                        intervals=[
                            Interval(value="500", unit={"id": "UNI2"}, row_id="ROW8"),
                            Interval(value="1500", unit={"id": "UNI2"}, row_id="ROW9"),
                        ],
                    ),
                ],
            )
        ],
    )

    # Normal order (keyword-only parameter_values)
    key1 = wf.get_override_key(parameter_values={"Temp": 25, "Speed": 500})
    assert key1 == "PRG247776#PRM100#ROW4-PRG247776#PRM200#ROW8"

    # Enforces keyword-only call via validate_call
    with pytest.raises((TypeError, ValidationError)):
        wf.get_override_key({"Temp": 25, "Speed": 500})  # type: ignore[misc]

    # Inverted caller arg order -> same canonical order in key
    key2 = wf.get_override_key(parameter_values={"Speed": 1500, "Temp": 60})
    assert key2 == "PRG247776#PRM100#ROW5-PRG247776#PRM200#ROW9"

    # Missing interval raises AlbertException
    with pytest.raises(AlbertException, match="No matching interval found"):
        wf.get_override_key(parameter_values={"Temp": 999})


def test_workflow_get_override_key_unassigned_row_id():
    """Test get_override_key raises when row IDs have not been assigned yet."""
    wf = Workflow(
        name="Unsaved Workflow",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(
                id="PRG1",
                parameter_setpoints=[
                    ParameterSetpoint(
                        parameter_id="PRM1",
                        name="Temp",
                        intervals=[
                            Interval(value="25"),
                        ],
                    ),
                ],
            )
        ],
    )
    with pytest.raises(AlbertException, match="not been assigned interval row IDs"):
        wf.get_override_key(parameter_values={"Temp": 25})


def test_block_rules_and_overrides_excluded_from_dump():
    """Test Block excludes rules and overrides from model_dump payload."""
    rule = ExclusionRule(
        conditions=[
            RuleCondition(
                parameter_group_id="PRG1",
                parameter_id="PRM1",
                row_id="ROW2",
                operator=RuleOperator.EQ,
                value="25",
            )
        ]
    )
    override = CombinationOverride(key="PRG1#PRM1#ROW2", action=OverrideAction.SKIP)
    block = Block(
        workflow=[{"id": "WFL1"}],
        data_template=[{"id": "DAT1"}],
        rules=[rule],
        overrides=[override],
    )
    assert block.rules == [rule]
    assert block.overrides == [override]

    dumped = block.model_dump(by_alias=True, mode="json", exclude_none=True)
    assert "rules" not in dumped
    assert "overrides" not in dumped
    assert "Workflow" in dumped
    assert "Datatemplate" in dumped


def test_block_model_dump_does_not_double_wrap_lists():
    """Test a direct Block model_dump keeps Workflow and Datatemplate as flat lists."""
    block = Block(workflow=[{"id": "WFL1"}], data_template=[{"id": "DAT1"}])

    dumped = block.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert dumped["Workflow"] == [{"id": "WFL1"}]
    assert dumped["Datatemplate"] == [{"id": "DAT1"}]


def test_block_combinations_count_warns_once():
    """Test Block.combinations_count emits exactly one DeprecationWarning per access."""
    block = Block(workflow=[{"id": "WFL1"}], data_template=[{"id": "DAT1"}])

    with pytest.warns(DeprecationWarning) as record:
        _ = block.combinations_count

    assert len(record) == 1


def test_block_combinations_count_reads_from_final_workflow():
    """Test the deprecated Block.combinations_count reflects the final workflow's count."""
    block = Block(
        workflow=[{"id": "WFL1", "category": "FINAL", "combinationsCount": 7}],
        data_template=[{"id": "DAT1"}],
    )

    with pytest.warns(DeprecationWarning):
        assert block.combinations_count == 7

    empty_block = Block(workflow=[{"id": "WFL1"}], data_template=[{"id": "DAT1"}])
    with pytest.warns(DeprecationWarning):
        assert empty_block.combinations_count is None


def test_workflow_build_rule_condition():
    """Test Workflow.build_rule_condition resolves IDs, unit, and operator correctly."""
    wf = Workflow(
        name="Screening Workflow",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(
                id="PRG247776",
                parameter_setpoints=[
                    ParameterSetpoint(
                        parameter_id="PRM100",
                        name="Temperature",
                        short_name="Temp",
                        row_id="ROW1",
                        unit={"id": "UNI1", "name": "C"},
                        intervals=[
                            Interval(value="25", unit={"id": "UNI1"}, row_id="ROW4"),
                            Interval(value="60", unit={"id": "UNI1"}, row_id="ROW5"),
                        ],
                    ),
                    ParameterSetpoint(
                        parameter_id="PRM200",
                        short_name="Speed",
                        row_id="ROW2",
                        unit={"id": "UNI2", "name": "RPM"},
                        intervals=[
                            Interval(value="500", unit={"id": "UNI2"}, row_id="ROW8"),
                            Interval(value="1500", unit={"id": "UNI2"}, row_id="ROW9"),
                        ],
                    ),
                ],
            )
        ],
    )

    cond = wf.build_rule_condition(parameter="Temp", operator=">=", value=90)
    assert cond.parameter_group_id == "PRG247776"
    assert cond.parameter_id == "PRM100"
    assert cond.row_id == "ROW1"
    assert cond.operator == RuleOperator.GTE
    assert cond.value == 90
    assert cond.unit_id == "UNI1"
    assert cond.name == "Temperature"

    # Parameter can be specified by full name, short name, or parameter ID (case-insensitive)
    cond_name = wf.build_rule_condition(parameter="Temperature", operator=">=", value=90)
    assert cond_name.parameter_id == "PRM100"

    cond_short = wf.build_rule_condition(parameter="temp", operator=">=", value=90)
    assert cond_short.parameter_id == "PRM100"

    cond_id = wf.build_rule_condition(parameter="prm100", operator=">=", value=90)
    assert cond_id.parameter_id == "PRM100"

    # Enforces keyword-only arguments via validate_call
    with pytest.raises((TypeError, ValidationError)):
        wf.build_rule_condition("Temp", ">=", 90)  # type: ignore[misc]

    # Operator string variations
    assert wf.build_rule_condition(parameter="Temp", operator="=").operator == RuleOperator.EQ
    assert wf.build_rule_condition(parameter="Temp", operator="==").operator == RuleOperator.EQ
    assert wf.build_rule_condition(parameter="Temp", operator="!=").operator == RuleOperator.NE
    assert wf.build_rule_condition(parameter="Temp", operator="<").operator == RuleOperator.LT
    assert wf.build_rule_condition(parameter="Temp", operator="<=").operator == RuleOperator.LTE
    assert wf.build_rule_condition(parameter="Temp", operator=">").operator == RuleOperator.GT

    # Explicit unit override
    cond_unit = wf.build_rule_condition(parameter="Speed", operator=">", value=1000, unit="UNI99")
    assert cond_unit.unit_id == "UNI99"

    # Invalid operator
    with pytest.raises(ValueError, match="Invalid rule operator"):
        wf.build_rule_condition(parameter="Temp", operator="INVALID_OP")

    # Missing parameter
    with pytest.raises(AlbertException, match="No parameter matching 'MissingParam'"):
        wf.build_rule_condition(parameter="MissingParam", operator="=")


def test_workflow_build_rule_condition_disambiguation_and_unsaved():
    """Test build_rule_condition disambiguation with group and error on unsaved workflow."""
    # Workflow with same param name in two groups
    wf_multi = Workflow(
        name="Multi-group Workflow",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(
                id="PRG1",
                parameter_group_name="Group One",
                parameter_setpoints=[
                    ParameterSetpoint(parameter_id="PRM10", name="Viscosity", row_id="ROW1"),
                ],
            ),
            ParameterGroupSetpoints(
                id="PRG2",
                parameter_group_name="Group Two",
                parameter_setpoints=[
                    ParameterSetpoint(parameter_id="PRM20", name="Viscosity", row_id="ROW2"),
                ],
            ),
        ],
    )

    # Ambiguous when group not specified
    with pytest.raises(AlbertException, match="is ambiguous"):
        wf_multi.build_rule_condition(parameter="Viscosity", operator="=")

    # Disambiguated by group ID
    c1 = wf_multi.build_rule_condition(parameter="Viscosity", operator="=", value=10, group="PRG1")
    assert c1.parameter_group_id == "PRG1"
    assert c1.parameter_id == "PRM10"
    assert c1.row_id == "ROW1"

    # Disambiguated by group name
    c2 = wf_multi.build_rule_condition(
        parameter="Viscosity", operator="=", value=20, group="Group Two"
    )
    assert c2.parameter_group_id == "PRG2"
    assert c2.parameter_id == "PRM20"
    assert c2.row_id == "ROW2"

    # Unsaved workflow (missing row_id on setpoint)
    wf_unsaved = Workflow(
        name="Unsaved",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(
                id="PRG1",
                parameter_setpoints=[
                    ParameterSetpoint(parameter_id="PRM1", name="Temp"),
                ],
            )
        ],
    )
    with pytest.raises(AlbertException, match="not been assigned row IDs"):
        wf_unsaved.build_rule_condition(parameter="Temp", operator="=")


def test_workflow_build_rule():
    """Test Workflow.build_rule handles single condition kwargs, tuples, Condition, and RuleCondition."""
    wf = Workflow(
        name="Screening Workflow",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(
                id="PRG247776",
                parameter_setpoints=[
                    ParameterSetpoint(
                        parameter_id="PRM100",
                        short_name="Temp",
                        row_id="ROW1",
                        unit={"id": "UNI1"},
                        intervals=[
                            Interval(value="25", unit={"id": "UNI1"}, row_id="ROW4"),
                        ],
                    ),
                    ParameterSetpoint(
                        parameter_id="PRM200",
                        short_name="Speed",
                        row_id="ROW2",
                        unit={"id": "UNI2"},
                        intervals=[
                            Interval(value="500", unit={"id": "UNI2"}, row_id="ROW8"),
                        ],
                    ),
                ],
            )
        ],
    )

    # 1. Single condition directly via kwargs
    rule1 = wf.build_rule(
        name="Exclude cold",
        parameter="Temp",
        operator="<",
        value=15,
    )
    assert rule1.name == "Exclude cold"
    assert len(rule1.conditions) == 1
    assert rule1.conditions[0].parameter_id == "PRM100"
    assert rule1.conditions[0].operator == RuleOperator.LT
    assert rule1.conditions[0].value == 15

    # 2. Multi-condition via tuples
    rule2 = wf.build_rule(
        name="Crosslinking risk",
        conditions=[
            ("Temp", ">=", 90),
            ("Speed", ">=", 1500),
        ],
    )
    assert rule2.name == "Crosslinking risk"
    assert len(rule2.conditions) == 2
    assert rule2.conditions[0].parameter_id == "PRM100"
    assert rule2.conditions[0].operator == RuleOperator.GTE
    assert rule2.conditions[1].parameter_id == "PRM200"
    assert rule2.conditions[1].operator == RuleOperator.GTE

    # 3. Multi-condition via Condition NamedTuple
    rule_named = wf.build_rule(
        name="Named Condition",
        conditions=[
            Condition(parameter="Temp", operator=">=", value=90),
            Condition(parameter="Speed", operator=">=", value=1500),
        ],
    )
    assert rule_named.name == "Named Condition"
    assert len(rule_named.conditions) == 2

    # 4. Multi-condition via RuleCondition instances
    c1 = wf.build_rule_condition(parameter="Temp", operator=">=", value=90)
    c2 = wf.build_rule_condition(parameter="Speed", operator=">=", value=1500)
    rule3 = wf.build_rule(name="Rule 3", conditions=[c1, c2])
    assert len(rule3.conditions) == 2

    # Error when neither conditions nor parameter/operator provided
    with pytest.raises(ValueError, match="Provide either 'conditions'"):
        wf.build_rule(name="Empty")


def test_workflow_build_override():
    """Test Workflow.build_override creates CombinationOverride with canonical key."""
    wf = Workflow(
        name="Screening Workflow",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(
                id="PRG247776",
                parameter_setpoints=[
                    ParameterSetpoint(
                        parameter_id="PRM100",
                        short_name="Temp",
                        intervals=[
                            Interval(value="25", unit={"id": "UNI1"}, row_id="ROW4"),
                            Interval(value="60", unit={"id": "UNI1"}, row_id="ROW5"),
                        ],
                    ),
                    ParameterSetpoint(
                        parameter_id="PRM200",
                        short_name="Speed",
                        intervals=[
                            Interval(value="500", unit={"id": "UNI2"}, row_id="ROW8"),
                            Interval(value="1500", unit={"id": "UNI2"}, row_id="ROW9"),
                        ],
                    ),
                ],
            )
        ],
    )

    # Default action (skip) with keyword-only argument
    override_skip = wf.build_override(parameter_values={"Temp": 25, "Speed": 500})
    assert isinstance(override_skip, CombinationOverride)
    assert override_skip.key == "PRG247776#PRM100#ROW4-PRG247776#PRM200#ROW8"
    assert override_skip.action == OverrideAction.SKIP
    assert override_skip.is_manual is None

    # Enforces keyword-only arguments via validate_call
    with pytest.raises((TypeError, ValidationError)):
        wf.build_override({"Temp": 25, "Speed": 500})  # type: ignore[misc]

    # Unskip with is_manual
    override_unskip = wf.build_override(
        parameter_values={"Speed": 1500, "Temp": 60},
        action="unskip",
        is_manual=True,
    )
    assert override_unskip.key == "PRG247776#PRM100#ROW5-PRG247776#PRM200#ROW9"
    assert override_unskip.action == OverrideAction.UNSKIP
    assert override_unskip.is_manual is True

    # Invalid action
    with pytest.raises(ValueError, match="Invalid override action"):
        wf.build_override(parameter_values={"Temp": 25, "Speed": 500}, action="invalid")


def test_workflow_combinations_deserialization_and_exclusion():
    """Test that Workflow.combinations deserializes from both aliases and is excluded on dump."""
    payload1 = {
        "name": "W1",
        "Combinations": [{"id": "WFL101", "name": "Combo 1", "intervalBarcode": "OhI8ap0HY"}],
    }
    wf1 = Workflow.model_validate(payload1)
    assert wf1.combinations is not None
    assert len(wf1.combinations) == 1
    assert wf1.combinations[0].id == "WFL101"
    assert wf1.combinations[0].interval_barcode == "OhI8ap0HY"

    # Also validates from singular 'Combination'
    payload2 = {
        "name": "W2",
        "Combination": [{"id": "WFL102", "name": "Combo 2", "intervalBarcode": "V1a9Km2xL"}],
    }
    wf2 = Workflow.model_validate(payload2)
    assert wf2.combinations is not None
    assert wf2.combinations[0].id == "WFL102"

    # Verifies it is excluded from model_dump
    dumped1 = wf1.model_dump(by_alias=True, mode="json", exclude_none=True)
    assert "Combinations" not in dumped1
    assert "Combination" not in dumped1


def _resolved_enum_workflow() -> Workflow:
    return Workflow(
        name="Resolved enum",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(
                id="PRG1",
                parameter_setpoints=[
                    ParameterSetpoint(
                        parameter_id="PRM1",
                        short_name="Direction",
                        intervals=[
                            Interval(value={"id": "ENM1", "value": "Northwest"}, row_id="ROW4"),
                        ],
                    )
                ],
            )
        ],
    )


@pytest.mark.parametrize("value", ["ENM1", "Northwest"])
def test_workflow_interval_helpers_match_resolved_enum_value(value):
    """Test that interval helpers match a resolved enum by its ID or display value."""
    wf = _resolved_enum_workflow()

    assert wf.get_interval_id(parameter_values={"Direction": value}) == "ROW4"
    key = wf.get_override_key(parameter_values={"Direction": value})
    assert key == "PRG1#PRM1#ROW4"
    assert wf.build_override(parameter_values={"Direction": value}).key == key


def _enum_workflow_with_options(interval_value) -> Workflow:
    setpoint = ParameterSetpoint.model_validate(
        {
            "id": "PRM1",
            "shortName": "Direction",
            "Validation": [
                {
                    "datatype": "enum",
                    "value": [
                        {"id": "ENM1", "text": "NW", "originalText": "Northwest"},
                        {"id": "ENM2", "text": "SE", "originalText": "Southeast"},
                    ],
                }
            ],
        }
    )
    setpoint.intervals = [Interval(value=interval_value, row_id="ROW4")]
    return Workflow(
        name="Enum with options",
        parameter_group_setpoints=[
            ParameterGroupSetpoints(id="PRG1", parameter_setpoints=[setpoint])
        ],
    )


@pytest.mark.parametrize("value", ["NW", "Northwest", "ENM1"])
@pytest.mark.parametrize(
    "interval_value",
    [{"id": "ENM1", "value": "Northwest"}, "NW"],
    ids=["resolved", "raw-text"],
)
def test_workflow_interval_lookup_matches_every_enum_spelling(interval_value, value):
    """Test that lookups accept an enum option's display text, original text or ID."""
    wf = _enum_workflow_with_options(interval_value)

    assert wf.get_interval_id(parameter_values={"Direction": value}) == "ROW4"
    assert wf.get_override_key(parameter_values={"Direction": value}) == "PRG1#PRM1#ROW4"


def test_workflow_interval_lookup_rejects_other_enum_option():
    """Test that a spelling of a different option does not match."""
    wf = _enum_workflow_with_options({"id": "ENM1", "value": "Northwest"})

    with pytest.raises(AlbertException):
        wf.get_interval_id(parameter_values={"Direction": "SE"})


def test_workflow_interval_lookup_without_options_matches_stored_value_only():
    """Test that a resolved enum without option metadata still matches by ID and value."""
    wf = _resolved_enum_workflow()

    assert wf.get_interval_id(parameter_values={"Direction": "Northwest"}) == "ROW4"
    with pytest.raises(AlbertException):
        wf.get_interval_id(parameter_values={"Direction": "NW"})


@pytest.mark.parametrize(
    "value",
    [{"id": "ENM1403", "value": "Northwest"}, {"id": "EQP1", "name": "Mixer"}],
    ids=["enum-option", "special-parameter"],
)
def test_rule_condition_round_trips_object_values(value):
    """Test that enum and special parameter condition values parse and serialize unchanged."""
    wire = {"prgId": "PRG1", "prmId": "PRM1", "rowId": "ROW1", "operator": "eq", "value": value}

    condition = RuleCondition.model_validate(wire)

    assert condition.value == value
    assert condition.model_dump(mode="json", by_alias=True, exclude_none=True) == wire


def test_block_rules_parses_an_enum_condition_value():
    """Test that task block rules with an enum option condition value parse."""
    rules = BlockRules.model_validate(
        {
            "taskId": "TAS1",
            "blockId": "BLK1",
            "rules": {
                "items": [
                    {
                        "name": "Northwest only",
                        "conditions": [
                            {
                                "prgId": "PRG1",
                                "prmId": "PRM1",
                                "operator": "eq",
                                "value": {"id": "ENM1403", "value": "Northwest"},
                            }
                        ],
                    }
                ]
            },
        }
    )

    assert rules.rules[0].conditions[0].value == {"id": "ENM1403", "value": "Northwest"}
