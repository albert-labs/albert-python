"""Unit tests for the smart dataset collection's private pure helpers.

Allowed under the patch-builder exception in OPINIONS.md: these guard that a
changed ``build_error`` is sent under its wire name ``buildError``, that an
explicit None clears the stored reason, and that an unset or unchanged
``build_error`` sends nothing. The ``_query_body`` tests guard what the target
summary, associations and contrast methods send.
"""

import pytest

from albert.collections.smart_datasets import SmartDatasetCollection
from albert.resources.smart_datasets import (
    SmartDataset,
    SmartDatasetAggregateBy,
    SmartDatasetBuildState,
    SmartDatasetObjective,
)
from albert.resources.targets import ComparisonOperator, NumericRange


def _existing() -> SmartDataset:
    return SmartDataset(
        id="SDT1",
        build_state=SmartDatasetBuildState.FAILED,
        build_error="You don't have permission to sync. Contact your admin.",
    )


def _patches(
    offline_session, *, updated: SmartDataset, existing: SmartDataset | None
) -> list[dict]:
    payload = SmartDatasetCollection(session=offline_session)._generate_patch_payload(
        existing=existing, updated=updated
    )
    return payload.model_dump(mode="json", by_alias=True, exclude_none=False)["data"]


def test_build_error_unset_emits_no_op(offline_session):
    """Test that a build_error the caller never set produces no patch operation."""
    updated = SmartDataset(id="SDT1", build_state=SmartDatasetBuildState.FAILED)

    assert _patches(offline_session, updated=updated, existing=_existing()) == []


def test_build_error_unchanged_emits_no_op(offline_session):
    """Test that an unchanged build_error produces no patch operation."""
    updated = SmartDataset(
        id="SDT1",
        build_error="You don't have permission to sync. Contact your admin.",
    )

    assert _patches(offline_session, updated=updated, existing=_existing()) == []


def test_build_error_changed_emits_update(offline_session):
    """Test that a changed build_error is patched under its wire name buildError."""
    updated = SmartDataset(id="SDT1", build_error="Sync failed because of a server error.")

    assert _patches(offline_session, updated=updated, existing=_existing()) == [
        {
            "operation": "update",
            "attribute": "buildError",
            "oldValue": "You don't have permission to sync. Contact your admin.",
            "newValue": "Sync failed because of a server error.",
        }
    ]


def test_build_error_set_on_dataset_without_one_emits_update(offline_session):
    """Test that setting build_error where none was stored sends only the new value."""
    existing = SmartDataset(id="SDT1", build_state=SmartDatasetBuildState.FAILED)
    updated = SmartDataset(id="SDT1", build_error="Sync failed because of a server error.")

    assert _patches(offline_session, updated=updated, existing=existing) == [
        {
            "operation": "update",
            "attribute": "buildError",
            "oldValue": None,
            "newValue": "Sync failed because of a server error.",
        }
    ]


def test_build_error_explicit_none_clears(offline_session):
    """Test that an explicit None build_error clears the stored failure reason."""
    updated = SmartDataset(id="SDT1", build_error=None)

    assert _patches(offline_session, updated=updated, existing=_existing()) == [
        {
            "operation": "update",
            "attribute": "buildError",
            "oldValue": "You don't have permission to sync. Contact your admin.",
            "newValue": None,
        }
    ]


@pytest.mark.parametrize(
    "raw",
    [
        {"id": "SDT1", "buildState": "failed", "buildError": "Target 'TAR1' not found."},
        {"id": "SDT1", "buildState": "ready"},
    ],
)
def test_build_error_wire_round_trip(raw):
    """Test buildError parses from the wire shape and serializes back under the same key."""
    dataset = SmartDataset(**raw)

    assert dataset.build_error == raw.get("buildError")
    dumped = dataset.model_dump(by_alias=True, mode="json", exclude_none=True)
    assert dumped.get("buildError") == raw.get("buildError")


def test_query_body_leaves_out_unset_fields():
    """Test that unset fields are left out and only the aggregation level is sent."""
    body = SmartDatasetCollection._query_body(
        aggregate_by=SmartDatasetAggregateBy.WFL, target_ids=None, objectives=None
    )

    assert body == {"aggregate_by": "workflow"}


def test_query_body_serializes_objectives_by_operator():
    """Test that between, in-set and text eq objectives are sent in their wire shape."""
    body = SmartDatasetCollection._query_body(
        aggregate_by=SmartDatasetAggregateBy.WFL,
        objectives=[
            SmartDatasetObjective(
                target_id="TAR1",
                operator=ComparisonOperator.BETWEEN,
                value=NumericRange(min=1, max=4),
            ),
            SmartDatasetObjective(
                target_id="TAR2", operator=ComparisonOperator.IN_SET, value=["ENM1", "red"]
            ),
            SmartDatasetObjective(target_id="TAR3", operator=ComparisonOperator.EQ, value="7"),
            SmartDatasetObjective(target_id="TAR4", operator=ComparisonOperator.GTE, value=85),
        ],
    )

    assert body["objectives"] == [
        {"target_id": "TAR1", "operator": "between", "value": {"min": 1.0, "max": 4.0}},
        {"target_id": "TAR2", "operator": "in-set", "value": ["ENM1", "red"]},
        {"target_id": "TAR3", "operator": "eq", "value": "7"},
        {"target_id": "TAR4", "operator": "gte", "value": 85.0},
    ]


@pytest.mark.parametrize(
    "parent_id, expected",
    [
        ("PRO1", {"aggregate_by": "workflow", "parentId": "PRO1"}),
        (None, {"aggregate_by": "workflow"}),
    ],
)
def test_query_body_sends_the_parent_id_only_when_set(parent_id, expected):
    """Test that the parent project ID is sent as parentId, and left out when unset."""
    body = SmartDatasetCollection._query_body(
        aggregate_by=SmartDatasetAggregateBy.WFL, parent_id=parent_id
    )

    assert body == expected


def test_query_body_sends_set_fields_as_given():
    """Test that every set field (targets, sample groups, dimension cap) is sent unchanged."""
    body = SmartDatasetCollection._query_body(
        aggregate_by=SmartDatasetAggregateBy.LOT,
        target_ids=["TAR1", "TAR2"],
        primary_samples=["K1", "K2"],
        reference_samples=["K3"],
        max_dimensions=5,
    )

    assert body == {
        "aggregate_by": "lot",
        "target_ids": ["TAR1", "TAR2"],
        "primary_samples": ["K1", "K2"],
        "reference_samples": ["K3"],
        "max_dimensions": 5,
    }


def test_query_body_keeps_an_empty_list():
    """Test that an explicit empty list is sent, so the platform judges it, not dropped."""
    body = SmartDatasetCollection._query_body(
        aggregate_by=SmartDatasetAggregateBy.WFL, primary_samples=[], reference_samples=["K1"]
    )

    assert body == {"aggregate_by": "workflow", "primary_samples": [], "reference_samples": ["K1"]}
