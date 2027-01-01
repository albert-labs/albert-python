import pytest
from pydantic import TypeAdapter, ValidationError

from albert.resources.targets import (
    ComparisonOperator,
    Criterion,
    NumericRange,
    Target,
    TargetCategory,
    TargetIntentSource,
    TargetParameter,
    TargetSubject,
    TargetType,
    TargetWhen,
)


class TestTargetParameterCoercion:
    """Test that TargetParameter.value tolerantly coerces legacy bare scalars."""

    def _validate_target(self, param_value: object) -> Target:
        """Build a minimal Target payload with a parameter carrying the given value."""
        return Target.model_validate(
            {
                "id": "TAR1",
                "name": "test",
                "type": "performance",
                "dataTemplateId": "DAT1",
                "dataColumnId": "DAC1",
                "targetValue": {"operator": "gte", "value": 0},
                "isRequired": True,
                "parameters": [
                    {
                        "id": "PRM1",
                        "category": "Normal",
                        "sequence": "ROW1",
                        "value": param_value,
                    }
                ],
            }
        )

    def test_numeric_scalar_coerces_to_eq(self):
        """Test that a legacy numeric scalar is coerced to operator=eq."""
        target = self._validate_target(25.0)
        pf = target.parameters[0].value
        assert pf.operator == ComparisonOperator.EQ
        assert pf.value == 25.0

    def test_integer_scalar_coerces_to_eq(self):
        """Test that a legacy integer scalar is coerced to operator=eq."""
        target = self._validate_target(80)
        pf = target.parameters[0].value
        assert pf.operator == ComparisonOperator.EQ
        assert pf.value == 80

    def test_string_scalar_coerces_to_in_set(self):
        """Test that a legacy string scalar is coerced to operator=in-set with a single-item list."""
        target = self._validate_target("high")
        pf = target.parameters[0].value
        assert pf.operator == ComparisonOperator.IN_SET
        assert pf.value == ["high"]

    def test_bool_scalar_coerces_to_in_set_not_eq(self):
        """Test that a bool is not mistaken for a numeric and becomes operator=in-set."""
        target = self._validate_target(True)
        pf = target.parameters[0].value
        assert pf.operator == ComparisonOperator.IN_SET

    def test_none_passes_through(self):
        """Test that None is preserved as None (no filter)."""
        target = self._validate_target(None)
        assert target.parameters[0].value is None

    def test_dict_passes_through_as_new_shape(self):
        """Test that an already-structured dict is accepted as the new shape."""
        target = self._validate_target({"operator": "between", "value": {"min": 20, "max": 30}})
        pf = target.parameters[0].value
        assert pf.operator == ComparisonOperator.BETWEEN
        assert isinstance(pf.value, NumericRange)
        assert pf.value.min == 20
        assert pf.value.max == 30

    def test_in_set_list_passes_through(self):
        """Test that a new-shape in-set dict passes through correctly."""
        target = self._validate_target({"operator": "in-set", "value": ["A", "B"]})
        pf = target.parameters[0].value
        assert pf.operator == ComparisonOperator.IN_SET
        assert pf.value == ["A", "B"]

    def test_raw_list_bypasses_coercion_and_fails_criterion_validation(self):
        """Test that a bare list (not the in-set dict shape) is left unchanged and rejected downstream."""
        with pytest.raises(ValidationError):
            self._validate_target([1, 2, 3])


class TestTargetLabelId:
    """Test that Target round-trips managed and legacy free-text labels."""

    def test_label_id_is_serialized_on_create_payload(self):
        """Test that label_id is included as labelId when dumping a create payload."""
        target = Target(
            name="Viscosity spec",
            type=TargetType.PERFORMANCE,
            data_template_id="DAT1",
            data_column_id="DAC1",
            target_value=Criterion(operator=ComparisonOperator.GTE, value=90),
            is_required=True,
            label_id="LBL1",
        )

        payload = target.model_dump(by_alias=True, exclude_none=True, mode="json")

        assert payload["labelId"] == "LBL1"
        assert "label" not in payload

    def test_label_id_is_normalized_from_bare_numeric(self):
        """Test that a bare numeric label id is prefixed to LBL… on validation."""
        target = Target.model_validate(
            {
                "name": "Viscosity spec",
                "type": "performance",
                "dataTemplateId": "DAT1",
                "dataColumnId": "DAC1",
                "targetValue": {"operator": "gte", "value": 90},
                "isRequired": True,
                "labelId": "1",
            }
        )

        assert target.label_id == "LBL1"

    def test_legacy_label_string_is_accepted(self):
        """Test that the deprecated free-text label field is still accepted on read."""
        target = Target.model_validate(
            {
                "name": "Viscosity spec",
                "type": "performance",
                "dataTemplateId": "DAT1",
                "dataColumnId": "DAC1",
                "targetValue": {"operator": "gte", "value": 90},
                "isRequired": True,
                "label": "Needs",
            }
        )

        assert target.label == "Needs"
        assert target.label_id is None


def test_target_parameter_special_type_parses_but_is_not_serialized():
    """Test that special_type is read from a payload but excluded when saving (AI-3305)."""
    parameter = TargetParameter.model_validate(
        {"id": "PRM4", "category": "Special", "specialType": "Equipment", "sequence": "ROW1"}
    )

    assert parameter.special_type == "Equipment"
    assert parameter.model_dump(by_alias=True, exclude_none=True, mode="json") == {
        "id": "PRM4",
        "category": "Special",
        "sequence": "ROW1",
    }


def test_target_parameter_special_type_not_in_json_schema():
    """Test that specialType is hidden from the model schema."""
    assert "specialType" not in TargetParameter.model_json_schema(by_alias=True)["properties"]


# --- new target types ---

_INGREDIENT = {"type": "ingredientAmount", "ingredient": "INV1"}
_LABEL_FRACTION = {"type": "labelFraction", "label": "TAG1"}
_PROPERTY = {"type": "propertyAggregation", "basis": "mean", "property": "density"}


def _wire(**overrides) -> dict:
    return {"name": "Spec", "isRequired": False, **overrides}


def _dump(model) -> dict:
    return model.model_dump(by_alias=True, exclude_none=True, mode="json")


def test_performance_target_wire_round_trips_unchanged():
    """Test that a performance target from before the new types dumps the same wire body."""
    wire = {
        "name": "Viscosity spec",
        "type": "performance",
        "dataTemplateId": "DAT1",
        "dataColumnId": "DAC1",
        "targetValue": {"operator": "between", "value": {"min": 10.0, "max": 20.0}},
        "isRequired": True,
        "parameters": [{"id": "PRM1", "category": "Normal", "sequence": "ROW1"}],
    }

    assert _dump(Target.model_validate(wire)) == wire


def test_calculated_target_wire_round_trips():
    """Test that a calculated target with a subject, condition and optimize operator round-trips."""
    wire = _wire(
        type="calculated",
        Subject={"type": "ratio", "numerator": _INGREDIENT, "denominator": _INGREDIENT},
        targetValue={"operator": "maximize"},
        When={"subject": _LABEL_FRACTION, "targetValue": {"operator": "gte", "value": 0.5}},
        category="commercial",
        supersedes="TAR9",
        tagIds=["TAG2"],
    )

    target = Target.model_validate(wire)

    assert target.category == TargetCategory.COMMERCIAL
    assert _dump(target) == wire


def test_unstructured_target_wire_round_trips():
    """Test that an unstructured target with intent and its source round-trips."""
    wire = _wire(
        type="unstructured",
        intent="Safe for food contact.",
        IntentSource={"origin": "agent", "chatSessionId": "CHAT1"},
    )

    assert _dump(Target.model_validate(wire)) == wire


@pytest.mark.parametrize(
    "subject",
    [
        pytest.param(_INGREDIENT, id="ingredient-amount"),
        pytest.param({"type": "parameter", "parameter": "DAT1#PRM2#UNI3"}, id="parameter"),
        pytest.param(_LABEL_FRACTION, id="label-fraction"),
        pytest.param({"type": "labelCount"}, id="label-count-without-label"),
        pytest.param({"type": "labelCount", "label": "TAG1"}, id="label-count-with-label"),
        pytest.param(
            {
                "type": "propertyAggregation",
                "basis": "sum",
                "property": "density",
                "label": "TAG1",
                "impute": True,
                "useReciprocal": False,
            },
            id="property-aggregation",
        ),
        pytest.param(
            {
                "type": "priceAggregation",
                "basis": "mean",
                "location": "LOC1",
                "currency": "USD",
                "impute": False,
            },
            id="price-aggregation",
        ),
        pytest.param(
            {"type": "ratio", "numerator": _PROPERTY, "denominator": _PROPERTY, "constant": 100.0},
            id="ratio-with-constant",
        ),
        pytest.param(
            {"type": "ratio", "numerator": _INGREDIENT, "denominator": _LABEL_FRACTION},
            id="ratio-without-constant",
        ),
        pytest.param(
            {
                "type": "linearCombination",
                "terms": [
                    {"coefficient": 2.0, "operand": _INGREDIENT},
                    {"coefficient": -1.0, "operand": {**_PROPERTY, "basis": "sum"}},
                ],
            },
            id="linear-combination",
        ),
        pytest.param(
            {
                "type": "count",
                "of": [
                    {"subject": _INGREDIENT, "targetValue": {"operator": "gt", "value": 1.0}},
                    {"subject": _LABEL_FRACTION, "targetValue": {"operator": "lt", "value": 0.5}},
                ],
            },
            id="count",
        ),
    ],
)
def test_target_subject_variant_round_trips(subject):
    """Test that each subject variant parses into its model and dumps its wire shape."""
    parsed = TypeAdapter(TargetSubject).validate_python(subject)

    assert parsed.model_dump(by_alias=True, exclude_none=True, mode="json") == subject


def test_ratio_constant_has_no_default():
    """Test that a ratio without a constant leaves it out of the wire shape."""
    ratio = TypeAdapter(TargetSubject).validate_python(
        {"type": "ratio", "numerator": _INGREDIENT, "denominator": _INGREDIENT}
    )

    assert ratio.constant is None


def test_target_subject_rejects_unknown_type():
    """Test that a subject type the SDK does not know is rejected."""
    with pytest.raises(ValidationError):
        TypeAdapter(TargetSubject).validate_python({"type": "mystery"})


def test_ratio_operand_rejects_a_nested_ratio():
    """Test that a ratio side must be one of the six base measures."""
    nested = {"type": "ratio", "numerator": _INGREDIENT, "denominator": _INGREDIENT}

    with pytest.raises(ValidationError):
        TypeAdapter(TargetSubject).validate_python(
            {"type": "ratio", "numerator": nested, "denominator": _INGREDIENT}
        )


def test_condition_subject_rejects_count():
    """Test that a count cannot be the subject of a condition."""
    count = {"type": "count", "of": []}

    with pytest.raises(ValidationError):
        TargetWhen.model_validate(
            {"subject": count, "targetValue": {"operator": "gt", "value": 1}}
        )


def test_when_tree_of_depth_three_round_trips():
    """Test that all, any and not nest three levels deep and round-trip."""
    condition = {"subject": _INGREDIENT, "targetValue": {"operator": "in-set", "value": [1, "a"]}}
    other = {"subject": _LABEL_FRACTION, "targetValue": {"operator": "eq", "value": "x"}}
    wire = {"all": [{"any": [condition, other]}, {"not": other}]}

    assert _dump(TargetWhen.model_validate(wire)) == wire


@pytest.mark.parametrize(
    "when",
    [
        pytest.param({}, id="empty"),
        pytest.param({"subject": _INGREDIENT}, id="condition-without-target-value"),
        pytest.param(
            {"targetValue": {"operator": "gt", "value": 1}}, id="condition-without-subject"
        ),
        pytest.param(
            {"all": [], "any": []},
            id="two-groups",
        ),
        pytest.param(
            {"subject": _INGREDIENT, "targetValue": {"operator": "gt", "value": 1}, "not": {}},
            id="condition-and-group",
        ),
    ],
)
def test_when_rejects_anything_but_exactly_one_form(when):
    """Test that a When needs exactly one of a condition, all, any or not."""
    with pytest.raises(ValidationError):
        TargetWhen.model_validate(when)


@pytest.mark.parametrize(
    "source",
    [
        pytest.param({"origin": "user"}, id="user"),
        pytest.param({"origin": "document", "attachmentId": "ATT1"}, id="document"),
        pytest.param(
            {"origin": "agent", "chatSessionId": "CHAT1", "automationId": "AUT1"}, id="agent"
        ),
    ],
)
def test_intent_source_variant_round_trips(source):
    """Test that each intent source variant round-trips on its origin."""
    parsed = TypeAdapter(TargetIntentSource).validate_python(source)

    assert parsed.model_dump(by_alias=True, exclude_none=True, mode="json") == source


def test_document_intent_source_requires_attachment():
    """Test that a document intent source without an attachment is rejected."""
    with pytest.raises(ValidationError):
        TypeAdapter(TargetIntentSource).validate_python({"origin": "document"})


def test_criterion_minimize_dumps_without_value():
    """Test that minimize and maximize need no value and send none."""
    criterion = Criterion(operator=ComparisonOperator.MINIMIZE)

    assert _dump(criterion) == {"operator": "minimize"}


@pytest.mark.parametrize(
    "operator",
    [ComparisonOperator.EQ, ComparisonOperator.GT, ComparisonOperator.BETWEEN],
)
def test_criterion_requires_value_unless_optimizing(operator):
    """Test that every operator but minimize and maximize needs a value."""
    with pytest.raises(ValidationError, match="value is required"):
        Criterion(operator=operator)


@pytest.mark.parametrize(
    "wire",
    [
        pytest.param(
            _wire(type="performance", dataTemplateId="DAT1", dataColumnId="DAC1"),
            id="performance-without-value",
        ),
        pytest.param(
            _wire(
                type="performance", dataColumnId="DAC1", targetValue={"operator": "gt", "value": 1}
            ),
            id="performance-without-template",
        ),
        pytest.param(
            _wire(type="calculated", targetValue={"operator": "gt", "value": 1}),
            id="calculated-without-subject",
        ),
        pytest.param(_wire(type="calculated", Subject=_INGREDIENT), id="calculated-without-value"),
        pytest.param(_wire(type="unstructured"), id="unstructured-without-intent"),
    ],
)
def test_target_requires_the_fields_of_its_type(wire):
    """Test that each type rejects a body missing one of the fields it needs."""
    with pytest.raises(ValidationError, match="required for a"):
        Target.model_validate(wire)


def test_target_json_schema_builds():
    """Test that the schema builds with the recursive When and the subject unions."""
    properties = Target.model_json_schema(by_alias=True)["properties"]

    assert {"Subject", "When", "IntentSource", "tagIds"} <= set(properties)


def test_target_category_tolerates_unlisted_value():
    """Test that a category the SDK does not list parses as a plain string."""
    target = Target.model_validate(
        _wire(type="unstructured", intent="Safe.", category="sustainability")
    )

    assert target.category == "sustainability"
