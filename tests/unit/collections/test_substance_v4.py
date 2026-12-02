"""Unit tests for SubstanceV4Collection patch batching."""

from albert.collections.substance_v4 import _MAX_PATCH_OPERATIONS, SubstanceV4Collection


def _op(index: int) -> dict:
    return {"operation": "add", "attribute": f"field{index}", "newValue": f"value{index}"}


def test_metadata_patch_batches_empty_operations_produce_no_batches(offline_session) -> None:
    """Test that no operations produce no batches."""
    collection = SubstanceV4Collection(session=offline_session)

    assert collection._metadata_patch_batches([]) == []


def test_metadata_patch_batches_under_limit_stays_single_batch(offline_session) -> None:
    """Test that fewer operations than the platform limit stay in one batch, in order."""
    collection = SubstanceV4Collection(session=offline_session)
    operations = [_op(i) for i in range(_MAX_PATCH_OPERATIONS - 1)]

    batches = collection._metadata_patch_batches(operations)

    assert batches == [operations]


def test_metadata_patch_batches_at_limit_stays_single_batch(offline_session) -> None:
    """Test that exactly the platform limit of operations stays in one batch, in order."""
    collection = SubstanceV4Collection(session=offline_session)
    operations = [_op(i) for i in range(_MAX_PATCH_OPERATIONS)]

    batches = collection._metadata_patch_batches(operations)

    assert batches == [operations]


def test_metadata_patch_batches_over_limit_splits_at_boundary(offline_session) -> None:
    """Test that the platform limit plus one operation splits into a full batch and a remainder."""
    collection = SubstanceV4Collection(session=offline_session)
    operations = [_op(i) for i in range(_MAX_PATCH_OPERATIONS + 1)]

    batches = collection._metadata_patch_batches(operations)

    assert batches == [operations[:_MAX_PATCH_OPERATIONS], operations[_MAX_PATCH_OPERATIONS:]]


def test_metadata_patch_batches_multiple_full_batches_keep_order(offline_session) -> None:
    """Test that operations spanning several batches split on the limit and keep order."""
    collection = SubstanceV4Collection(session=offline_session)
    operations = [_op(i) for i in range(2 * _MAX_PATCH_OPERATIONS + 2)]

    batches = collection._metadata_patch_batches(operations)

    assert batches == [
        operations[:_MAX_PATCH_OPERATIONS],
        operations[_MAX_PATCH_OPERATIONS : 2 * _MAX_PATCH_OPERATIONS],
        operations[2 * _MAX_PATCH_OPERATIONS :],
    ]


def _dump_create(**kwargs):
    from albert.resources.substance_v4 import (
        SubstanceV4Attribute,
        SubstanceV4Create,
        SubstanceV4Identifier,
    )

    substance = SubstanceV4Create(
        identifiers=[SubstanceV4Identifier(attributeName="ts", value="trade-secret")],
        attributes=[
            SubstanceV4Attribute(
                attributeName="name",
                region="global",
                data=[{"name": "Example", "language_code": "EN"}],
                **(
                    {"classification_type": kwargs.pop("classification_type")}
                    if "classification_type" in kwargs
                    else {}
                ),
            ),
        ],
        **kwargs,
    )
    return substance.model_dump(by_alias=True, mode="json", exclude_none=True)


def test_create_serializes_skip_identifiers() -> None:
    """Test that skip_identifiers is serialized as skipIdentifiers for linking."""
    payload = _dump_create(substance_id="SUB123", skip_identifiers=True)

    assert payload["substanceId"] == "SUB123"
    assert payload["skipIdentifiers"] is True


def test_create_omits_unset_skip_identifiers() -> None:
    """Test that an unset skip_identifiers is not sent."""
    payload = _dump_create()

    assert "skipIdentifiers" not in payload


def test_attribute_serializes_classification_type() -> None:
    """Test that classification_type is serialized as classificationType for hazard attributes."""
    payload = _dump_create(classification_type="Self Classified")

    assert payload["attributes"][0]["classificationType"] == "Self Classified"


def test_attribute_omits_unset_classification_type() -> None:
    """Test that an unset classification_type is not sent."""
    payload = _dump_create()

    assert "classificationType" not in payload["attributes"][0]


def test_identifier_accepts_inciname() -> None:
    """Test that inciname is a valid identifier type for creating substances."""
    from albert.resources.substance_v4 import SubstanceV4Identifier

    identifier = SubstanceV4Identifier(attributeName="inciname", value="Aqua")

    assert identifier.model_dump(by_alias=True) == {"attributeName": "inciname", "value": "Aqua"}
