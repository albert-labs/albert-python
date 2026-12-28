"""Unit tests for the design-model-evaluation collection.

The route tests guard what each method sends (path, query, body) and how it parses the
reply; the rest cover the collection's private helpers and the update patch matrix.
End-to-end behavior against the platform is covered by the integration suite
(tests/unit/TESTING.md).
"""

import json
from urllib.parse import parse_qs, urlparse

import pytest
import responses

from albert.collections.design_model_evaluations import DesignModelEvaluationCollection
from albert.resources.design_model_evaluations import (
    CrossValidationSettings,
    DesignModelEvaluation,
    DesignModelEvaluationSettings,
    EvaluationMetricsSettings,
    FeatureImportanceSettings,
)
from tests.unit.conftest import UNIT_BASE_URL

BASE = "/api/v4/design/model-evaluations"

QUEUED = {
    "id": "DME3f8a1c2e-9b4d-4e7a-8c5f-2a1b3d4e5f60",
    "albertId": "DME3f8a1c2e-9b4d-4e7a-8c5f-2a1b3d4e5f60",
    "schemaVersion": 1,
    "name": "Hardness, v2 features",
    "parentId": "PRO3",
    "modelConfigId": "DMC12",
    "smartDatasetId": "SDT7",
    "state": "queued",
    "status": "active",
    "version": 1,
}


@pytest.fixture
def evaluations(offline_session) -> DesignModelEvaluationCollection:
    return DesignModelEvaluationCollection(session=offline_session)


@responses.activate
def test_create_posts_the_wire_body_to_the_collection_route(evaluations):
    """Test that create sends the camelCase create body and parses the queued record."""
    responses.post(f"{UNIT_BASE_URL}{BASE}", json=QUEUED)

    evaluation = evaluations.create(
        model_config_id="DMC12",
        smart_dataset_id="SDT7",
        parent_id="PRO3",
        name="Hardness, v2 features",
        settings=DesignModelEvaluationSettings(
            cross_validation=CrossValidationSettings(num_folds=5),
            metrics=EvaluationMetricsSettings(numeric=["r2_unclipped", "rmse"]),
            feature_importance=FeatureImportanceSettings(num_repeats=10),
        ),
    )

    assert len(responses.calls) == 1
    assert json.loads(responses.calls[0].request.body) == {
        "modelConfigId": "DMC12",
        "smartDatasetId": "SDT7",
        "parentId": "PRO3",
        "name": "Hardness, v2 features",
        "settings": {
            "crossValidation": {"numFolds": 5},
            "metrics": {"numeric": ["r2_unclipped", "rmse"]},
            "featureImportance": {"numRepeats": 10},
        },
    }
    assert evaluation.id == QUEUED["id"]
    assert evaluation.state == "queued"


@responses.activate
def test_create_omits_unset_fields(evaluations):
    """Test that a minimal create sends only the two ids."""
    responses.post(f"{UNIT_BASE_URL}{BASE}", json=QUEUED)

    evaluations.create(model_config_id="DMC12", smart_dataset_id="SDT7")

    assert json.loads(responses.calls[0].request.body) == {
        "modelConfigId": "DMC12",
        "smartDatasetId": "SDT7",
    }


@responses.activate
def test_get_by_id_reads_the_record_route(evaluations):
    """Test that get_by_id reads the record by id and parses it."""
    responses.get(f"{UNIT_BASE_URL}{BASE}/{QUEUED['id']}", json=QUEUED)

    evaluation = evaluations.get_by_id(id=QUEUED["id"])

    assert evaluation.id == QUEUED["id"]
    assert evaluation.name == "Hardness, v2 features"


@responses.activate
def test_get_all_sends_the_project_and_filters_as_query(evaluations):
    """Test that get_all scopes the listing by project and the optional filters."""
    responses.get(
        f"{UNIT_BASE_URL}{BASE}",
        json={"items": [QUEUED], "count": 1, "limit": 20},
    )

    listed = list(
        evaluations.get_all(parent_id="PRO3", model_config_id="DMC12", smart_dataset_id="SDT7")
    )

    query = parse_qs(urlparse(responses.calls[0].request.url).query)
    assert query == {
        "parentId": ["PRO3"],
        "modelConfigId": ["DMC12"],
        "smartDatasetId": ["SDT7"],
    }
    assert [e.id for e in listed] == [QUEUED["id"]]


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


@responses.activate
def test_get_predictions_reads_the_predictions_route(evaluations):
    """Test that get_predictions reads the predictions and parses the rows."""
    wire = {
        "modelEvaluationId": QUEUED["id"],
        "targets": [
            {
                "targetId": "TAR9",
                "dataType": "numeric",
                "rows": [
                    {
                        "experimentId": "exp-0021",
                        "fold": 0,
                        "replicate": 0,
                        "actual": 61.0,
                        "predicted": 58.4,
                        "uncertainty": 3.9,
                    }
                ],
            }
        ],
    }
    responses.get(f"{UNIT_BASE_URL}{BASE}/{QUEUED['id']}/predictions", json=wire)

    predictions = evaluations.get_predictions(id=QUEUED["id"])

    assert predictions.model_evaluation_id == QUEUED["id"]
    assert predictions.targets[0].rows[0].actual == 61.0


@responses.activate
def test_get_names_reads_the_names_route(evaluations):
    """Test that get_names reads the names map and parses it."""
    responses.get(
        f"{UNIT_BASE_URL}{BASE}/{QUEUED['id']}/names",
        json={"names": {"TAR9": "Shore A hardness", "INV12": "Acrylic resin A-200"}},
    )

    names = evaluations.get_names(id=QUEUED["id"])

    assert names.names["TAR9"] == "Shore A hardness"


@responses.activate
def test_update_patches_only_the_changed_fields(evaluations):
    """Test that update sends the one rename operation and parses the reply."""
    renamed = {**QUEUED, "name": "Hardness, v2 features, rev B"}
    responses.get(f"{UNIT_BASE_URL}{BASE}/{QUEUED['id']}", json=QUEUED)
    responses.patch(f"{UNIT_BASE_URL}{BASE}/{QUEUED['id']}", json=renamed)

    evaluation = evaluations.get_by_id(id=QUEUED["id"])
    evaluation.name = "Hardness, v2 features, rev B"
    updated = evaluations.update(design_model_evaluation=evaluation)

    assert json.loads(responses.calls[-1].request.body) == {
        "data": [
            {
                "operation": "update",
                "attribute": "name",
                "oldValue": "Hardness, v2 features",
                "newValue": "Hardness, v2 features, rev B",
            }
        ]
    }
    assert updated.name == "Hardness, v2 features, rev B"


@responses.activate
def test_update_without_changes_sends_no_write(evaluations):
    """Test that passing back an unmodified record leaves it untouched."""
    responses.get(f"{UNIT_BASE_URL}{BASE}/{QUEUED['id']}", json=QUEUED)

    evaluation = evaluations.get_by_id(id=QUEUED["id"])
    unchanged = evaluations.update(design_model_evaluation=evaluation)

    assert all(call.request.method != "PATCH" for call in responses.calls)
    assert unchanged.id == QUEUED["id"]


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
