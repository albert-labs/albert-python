"""Unit tests for the design-model-evaluation collection's private helpers.

Covers the list-query builder and the update patch matrix. End-to-end behavior against
the platform is covered by the integration suite (tests/unit/TESTING.md).
"""

import pytest

from albert.collections.design_model_evaluations import DesignModelEvaluationCollection
from albert.resources.design_model_evaluations import DesignModelEvaluation


@pytest.fixture
def evaluations(offline_session) -> DesignModelEvaluationCollection:
    return DesignModelEvaluationCollection(session=offline_session)


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, {"parentId": "PRO3"}),
        ({"model_config_id": "DMC12"}, {"parentId": "PRO3", "modelConfigId": "DMC12"}),
        ({"smart_dataset_id": "SDT7"}, {"parentId": "PRO3", "smartDatasetId": "SDT7"}),
        (
            {"model_config_id": "DMC12", "smart_dataset_id": "SDT7"},
            {"parentId": "PRO3", "modelConfigId": "DMC12", "smartDatasetId": "SDT7"},
        ),
    ],
)
def test_list_params_send_the_optional_filters_only_when_given(filters, expected):
    """Test that the list query carries the project and the given filters."""
    params = {"model_config_id": None, "smart_dataset_id": None, **filters}

    assert DesignModelEvaluationCollection._list_params(parent_id="PRO3", **params) == expected


def test_patch_payload_carries_only_the_changed_description(evaluations):
    """Test that an edited description becomes the one update operation."""
    existing = DesignModelEvaluation(id="DME123", name="Hardness", description="old")
    updated = DesignModelEvaluation(id="DME123", name="Hardness", description="new")

    payload = evaluations._generate_patch_payload(existing=existing, updated=updated)

    assert payload.model_dump(mode="json", by_alias=True)["data"] == [
        {"operation": "update", "attribute": "description", "oldValue": "old", "newValue": "new"}
    ]


def test_patch_payload_never_deletes_the_name(evaluations):
    """Test that clearing the name emits no delete operation."""
    existing = DesignModelEvaluation(id="DME123", name="Hardness")
    updated = DesignModelEvaluation(id="DME123", name=None)

    assert evaluations._generate_patch_payload(existing=existing, updated=updated).data == []


def test_patch_payload_ignores_fields_that_cannot_be_updated(evaluations):
    """Test that registry fields such as state are never patched by a rename."""
    existing = DesignModelEvaluation(id="DME123", name="Hardness", state="running")
    updated = DesignModelEvaluation(id="DME123", name="Hardness", state="complete")

    assert evaluations._generate_patch_payload(existing=existing, updated=updated).data == []
