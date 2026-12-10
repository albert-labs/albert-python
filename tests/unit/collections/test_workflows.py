from albert.collections.workflows import WorkflowCollection
from albert.resources.parameter_groups import EnumValidationValue, ParameterValue, ValueValidation
from albert.resources.workflows import Interval, ParameterSetpoint


def _enum_parameter(sequence: str, option_id: str, text: str) -> ParameterValue:
    return ParameterValue(
        id="PRM1",
        sequence=sequence,
        validation=[
            ValueValidation(
                datatype="enum",
                value=[EnumValidationValue(id=option_id, text=text)],
            )
        ],
    )


def test_hydrate_explicit_setpoints_distinguishes_repeated_parameter_rows():
    """Test that repeated parameter rows use their own enum validation options."""
    parameters = [
        _enum_parameter("SEQ1", "ENM1", "First"),
        _enum_parameter("SEQ2", "ENM2", "Second"),
    ]
    setpoints = [
        ParameterSetpoint(parameter_id="PRM1", intervals=[Interval(value="First")]),
        ParameterSetpoint(parameter_id="PRM1", intervals=[Interval(value="Second")]),
    ]

    WorkflowCollection._hydrate_explicit_setpoints(setpoints=setpoints, parameters=parameters)

    assert [setpoint.sequence for setpoint in setpoints] == ["SEQ1", "SEQ2"]
    assert [setpoint.intervals[0].value for setpoint in setpoints] == [
        {"id": "ENM1", "value": "First"},
        {"id": "ENM2", "value": "Second"},
    ]


def test_hydrate_explicit_setpoints_uses_explicit_sequence():
    """Test that an explicit sequence selects validation from its matching row."""
    parameters = [
        _enum_parameter("SEQ1", "ENM1", "First"),
        _enum_parameter("SEQ2", "ENM2", "Second"),
    ]
    setpoints = [
        ParameterSetpoint(
            parameter_id="PRM1",
            sequence="SEQ2",
            intervals=[Interval(value="Second")],
        )
    ]

    WorkflowCollection._hydrate_explicit_setpoints(setpoints=setpoints, parameters=parameters)

    assert setpoints[0].intervals[0].value == {"id": "ENM2", "value": "Second"}


def test_hydrate_explicit_setpoints_reserves_explicitly_sequenced_rows():
    """Test that unsequenced setpoints do not reuse explicitly matched rows."""
    parameters = [
        _enum_parameter("SEQ1", "ENM1", "First"),
        _enum_parameter("SEQ2", "ENM2", "Second"),
    ]
    setpoints = [
        ParameterSetpoint(
            parameter_id="PRM1",
            sequence="SEQ1",
            intervals=[Interval(value="First")],
        ),
        ParameterSetpoint(parameter_id="PRM1", intervals=[Interval(value="Second")]),
    ]

    WorkflowCollection._hydrate_explicit_setpoints(setpoints=setpoints, parameters=parameters)

    assert [setpoint.sequence for setpoint in setpoints] == ["SEQ1", "SEQ2"]
    assert [setpoint.intervals[0].value for setpoint in setpoints] == [
        {"id": "ENM1", "value": "First"},
        {"id": "ENM2", "value": "Second"},
    ]
