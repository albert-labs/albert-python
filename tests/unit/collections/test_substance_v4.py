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
