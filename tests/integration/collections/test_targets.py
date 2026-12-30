import re
from contextlib import contextmanager, suppress

import pytest

from albert.client import Albert
from albert.core.shared.enums import Status
from albert.exceptions import BadRequestError, NotFoundError
from albert.resources.data_templates import DataTemplate
from albert.resources.parameter_groups import ParameterCategory
from albert.resources.parameters import Parameter, SpecialParameterType
from albert.resources.targets import (
    ComparisonOperator,
    Criterion,
    LabelCountSubject,
    NumericRange,
    Target,
    TargetCategory,
    TargetParameter,
    TargetType,
    TargetWhen,
    UserIntentSource,
)

pytestmark = pytest.mark.xdist_group("datatemplates")


# The wire fields that the extended target types add: the top-level fields, and the
# nested ones of ``Subject``, ``When`` and ``IntentSource``.
_EXTENDED_TARGET_FIELDS = (
    "Subject",
    "When",
    "category",
    "intent",
    "IntentSource",
    "supersedes",
    "tagIds",
    "useReciprocal",
    "all",
    "any",
    "not",
    "attachmentId",
    "chatSessionId",
    "automationId",
)


@contextmanager
def skip_when_extended_types_off():
    """Skip the test when the extended target types are not available.

    Skips when the feature is not enabled for the tenant, or when the environment
    rejects one of the fields that the extended types add. An error about any other
    property still fails the test, so a wrong field name sent by the SDK is not hidden.
    """
    try:
        yield
    except BadRequestError as e:
        if "not enabled" in str(e):
            pytest.skip(f"extended target types are not enabled on this tenant: {e}")
        if "additional properties" in str(e) and any(
            re.search(rf"\b{field}\b", str(e)) for field in _EXTENDED_TARGET_FIELDS
        ):
            pytest.skip(f"this environment does not know the new target fields: {e}")
        raise


def test_target_create(
    client: Albert, seed_prefix: str, seeded_data_templates: list[DataTemplate]
):
    """Test creating a new performance target."""

    number_template = [
        x for x in seeded_data_templates if x.name == f"{seed_prefix} - Number Validation Template"
    ].pop()
    number_data_column = number_template.data_column_values[0]

    name = f"{seed_prefix} - Test Target"
    target = Target(
        name=name,
        data_template_id=number_template.id,
        data_column_id=number_data_column.data_column_id,
        type=TargetType.PERFORMANCE,
        target_value=Criterion(operator=ComparisonOperator.LTE, value=100),
        is_required=True,
    )
    created = client.targets.create(target=target)
    assert isinstance(created, Target)
    assert created.id.startswith("TAR")
    assert created.name == name
    assert created.data_template_id == number_template.id
    assert created.data_column_id == number_data_column.data_column_id
    assert created.type == TargetType.PERFORMANCE
    assert created.target_value.operator == ComparisonOperator.LTE
    assert created.target_value.value == 100
    assert created.is_required is True

    # cleanup
    client.targets.delete(id=created.id)


def test_target_get_by_id(client: Albert, seeded_targets: list[Target]):
    """Test retrieving a target by its ID."""
    target = seeded_targets[0]
    fetched = client.targets.get_by_id(id=target.id)
    assert isinstance(fetched, Target)
    assert fetched.id == target.id
    assert fetched.name == target.name


def test_target_get_by_ids(client: Albert, seeded_targets: list[Target]):
    """Test bulk fetching targets by IDs."""
    ids = [t.id for t in seeded_targets[:2]]
    results = client.targets.get_by_ids(ids=ids)
    assert isinstance(results, list)
    assert len(results) == 2
    fetched_ids = {t.id for t in results}
    for target_id in ids:
        assert target_id in fetched_ids


def test_target_delete(client: Albert, seed_prefix: str, seeded_targets: list[Target]):
    """Test creating and deleting a target."""

    # create a new target
    target = Target(
        name=f"{seed_prefix} - Test Target",
        data_template_id=seeded_targets[0].data_template_id,
        data_column_id=seeded_targets[0].data_column_id,
        type=TargetType.PERFORMANCE,
        target_value=Criterion(operator=ComparisonOperator.EQ, value=42),
        is_required=False,
    )
    created = client.targets.create(target=target)
    assert created.id.startswith("TAR")
    assert created.status == Status.ACTIVE

    # delete the target and verify it is inactive
    client.targets.delete(id=created.id)

    with pytest.raises(NotFoundError):
        client.targets.get_by_id(id=created.id)


@pytest.mark.xfail(
    strict=False,
    reason="Requires api-targets backend to accept operator/value-pair TargetParameter.value (ML-1207). Remove decorator once deployed.",
)
def test_target_create_with_between_parameter_filter(
    client: Albert,
    seed_prefix: str,
    seeded_data_templates: list[DataTemplate],
    seeded_parameters: list[Parameter],
):
    """Test creating a target with a between parameter filter and reading it back."""

    params_template = next(
        x for x in seeded_data_templates if x.name == f"{seed_prefix} - Parameters Data Template"
    )
    params_col = params_template.data_column_values[0]

    target = Target(
        name=f"{seed_prefix} - Test Target With Between Param",
        data_template_id=params_template.id,
        data_column_id=params_col.data_column_id,
        type=TargetType.PERFORMANCE,
        target_value=Criterion(operator=ComparisonOperator.GTE, value=0),
        is_required=False,
        parameters=[
            TargetParameter(
                id=seeded_parameters[0].id,
                category=seeded_parameters[0].category,
                value=Criterion(
                    operator=ComparisonOperator.BETWEEN,
                    value=NumericRange(min=20, max=30),
                ),
                sequence="ROW1",
            )
        ],
    )
    created = client.targets.create(target=target)
    assert isinstance(created, Target)
    assert created.parameters is not None
    assert len(created.parameters) == 1
    pf = created.parameters[0].value
    assert pf is not None
    assert pf.operator == ComparisonOperator.BETWEEN
    assert isinstance(pf.value, NumericRange)
    assert pf.value.min == 20
    assert pf.value.max == 30

    # cleanup
    client.targets.delete(id=created.id)


def test_target_create_with_special_type_parameter(
    client: Albert,
    seed_prefix: str,
    seeded_data_templates: list[DataTemplate],
    static_consumeable_parameter: Parameter,
):
    """Test that creating a target with a special_type parameter saves that parameter (AI-3305)."""
    number_template = next(
        x for x in seeded_data_templates if x.name == f"{seed_prefix} - Number Validation Template"
    )
    created = client.targets.create(
        target=Target(
            name=f"{seed_prefix} - Test Target With Special Type",
            data_template_id=number_template.id,
            data_column_id=number_template.data_column_values[0].data_column_id,
            type=TargetType.PERFORMANCE,
            target_value=Criterion(operator=ComparisonOperator.LTE, value=100),
            is_required=False,
            parameters=[
                TargetParameter(
                    id=static_consumeable_parameter.id,
                    category=ParameterCategory.SPECIAL,
                    special_type=SpecialParameterType.CONSUMABLES,
                    sequence="ROW1",
                )
            ],
        )
    )
    try:
        fetched = client.targets.get_by_id(id=created.id)

        assert [(p.id, p.category, p.sequence) for p in fetched.parameters] == [
            (static_consumeable_parameter.id, ParameterCategory.SPECIAL, "ROW1")
        ]
    finally:
        with suppress(NotFoundError):
            client.targets.delete(id=created.id)


def test_target_create_calculated(client: Albert, seed_prefix: str):
    """Test creating a calculated target with a subject and a condition, then reading it back."""
    with skip_when_extended_types_off():
        created = client.targets.create(
            target=Target(
                name=f"{seed_prefix} - Calculated Target",
                type=TargetType.CALCULATED,
                subject=LabelCountSubject(),
                target_value=Criterion(operator=ComparisonOperator.MINIMIZE),
                when=TargetWhen(
                    not_=TargetWhen(
                        subject=LabelCountSubject(),
                        target_value=Criterion(operator=ComparisonOperator.GT, value=5),
                    )
                ),
                category=TargetCategory.COMMERCIAL,
                is_required=False,
            )
        )
    try:
        fetched = client.targets.get_by_id(id=created.id)

        assert fetched.type == TargetType.CALCULATED
        assert fetched.subject == LabelCountSubject()
        assert fetched.target_value.operator == ComparisonOperator.MINIMIZE
        assert fetched.target_value.value is None
        assert fetched.when.not_.target_value.value == 5
        assert fetched.category == TargetCategory.COMMERCIAL
    finally:
        with suppress(NotFoundError):
            client.targets.delete(id=created.id)


def test_target_create_unstructured(client: Albert, seed_prefix: str):
    """Test creating an unstructured target with its intent and source, then reading it back."""
    with skip_when_extended_types_off():
        created = client.targets.create(
            target=Target(
                name=f"{seed_prefix} - Unstructured Target",
                type=TargetType.UNSTRUCTURED,
                intent="The coating must be safe for food contact.",
                intent_source=UserIntentSource(),
                is_required=True,
            )
        )
    try:
        fetched = client.targets.get_by_id(id=created.id)

        assert fetched.type == TargetType.UNSTRUCTURED
        assert fetched.intent == "The coating must be safe for food contact."
        assert fetched.intent_source == UserIntentSource()
        assert fetched.target_value is None
    finally:
        with suppress(NotFoundError):
            client.targets.delete(id=created.id)
