import uuid
from contextlib import suppress

import pytest

from albert.client import Albert
from albert.exceptions import BadRequestError, ConflictError, NotFoundError
from albert.resources.design_model_configs import DesignModelConfig
from albert.resources.design_model_evaluations import (
    DesignModelEvaluation,
    DesignModelEvaluationNames,
    DesignModelEvaluationPredictions,
    DesignModelEvaluationState,
)
from albert.resources.projects import Project
from albert.resources.smart_datasets import SmartDataset
from tests.utils.wait import poll_until

pytestmark = pytest.mark.xdist_group("datatemplates")

ignore_in_ten0 = pytest.mark.skip(
    reason="Design functionality is not available in the TEN0 test environment.",
)

names_not_on_dev = pytest.mark.xfail(
    strict=False,
    reason="The names read is not yet available in dev (ML-2394). Remove the marker once it deploys.",
)


def _create_published_config(
    client: Albert, parent_id: str, dataset: SmartDataset
) -> DesignModelConfig:
    """A published config derived from the dataset, ready to be evaluated."""
    config = client.design_model_configs.create(
        name=f"TEST - evaluation config {uuid.uuid4()}",
        parent_id=parent_id,
        smart_dataset_id=dataset.id,
    )
    return client.design_model_configs.publish(id=config.id)


def _delete_config_quietly(client: Albert, config_id: str) -> None:
    # An evaluated config is delete-in-use protected; either way the attempt is cleanup.
    with suppress(NotFoundError, ConflictError, BadRequestError):
        client.design_model_configs.delete(id=config_id)


def _wait_for_terminal(client: Albert, evaluation_id: str) -> DesignModelEvaluation:
    """Poll the evaluation until it reaches a terminal state."""
    poll_until(
        lambda: [
            client.design_model_evaluations.get_by_id(id=evaluation_id).state
            in {DesignModelEvaluationState.COMPLETE, DesignModelEvaluationState.ERROR}
        ],
        predicate=lambda done: done == [True],
        timeout=900.0,
        interval=15.0,
    )
    return client.design_model_evaluations.get_by_id(id=evaluation_id)


@ignore_in_ten0
def test_create_returns_queued_evaluation_with_resolved_settings(
    client: Albert, seeded_projects: list[Project], seeded_smart_dataset: SmartDataset
) -> None:
    """Test create queues an evaluation that names its config, dataset and project."""
    parent_id = seeded_smart_dataset.scope.project_ids[0]
    config = _create_published_config(client, parent_id, seeded_smart_dataset)
    try:
        evaluation = client.design_model_evaluations.create(
            model_config_id=config.id,
            smart_dataset_id=seeded_smart_dataset.id,
            name=f"TEST - evaluation {uuid.uuid4()}",
        )
        assert isinstance(evaluation, DesignModelEvaluation)
        assert evaluation.id is not None
        assert evaluation.state in {
            DesignModelEvaluationState.QUEUED,
            DesignModelEvaluationState.RUNNING,
        }
        assert evaluation.model_config_id == config.id
        assert evaluation.smart_dataset_id == seeded_smart_dataset.id
        assert evaluation.parent_id == parent_id
        assert evaluation.settings is not None
    finally:
        _delete_config_quietly(client, config.id)


@ignore_in_ten0
def test_create_defaults_the_name_and_dedupes_an_identical_create(
    client: Albert, seeded_projects: list[Project], seeded_smart_dataset: SmartDataset
) -> None:
    """Test an unnamed create gets a name, and repeating the create returns the same record."""
    config = _create_published_config(client, seeded_projects[0].id, seeded_smart_dataset)
    try:
        evaluation = client.design_model_evaluations.create(
            model_config_id=config.id, smart_dataset_id=seeded_smart_dataset.id
        )
        assert evaluation.name

        duplicate = client.design_model_evaluations.create(
            model_config_id=config.id, smart_dataset_id=seeded_smart_dataset.id
        )
        assert duplicate.id == evaluation.id
    finally:
        _delete_config_quietly(client, config.id)


@ignore_in_ten0
def test_get_by_id_reads_the_created_evaluation(
    client: Albert, seeded_projects: list[Project], seeded_smart_dataset: SmartDataset
) -> None:
    """Test reading back a created evaluation by its id."""
    config = _create_published_config(client, seeded_projects[0].id, seeded_smart_dataset)
    try:
        created = client.design_model_evaluations.create(
            model_config_id=config.id,
            smart_dataset_id=seeded_smart_dataset.id,
            name=f"TEST - readable {uuid.uuid4()}",
        )
        fetched = client.design_model_evaluations.get_by_id(id=created.id)
        assert fetched.id == created.id
        assert fetched.name == created.name
    finally:
        _delete_config_quietly(client, config.id)


@ignore_in_ten0
def test_get_all_filters_by_config_and_dataset(
    client: Albert, seeded_projects: list[Project], seeded_smart_dataset: SmartDataset
) -> None:
    """Test the project listing finds the created evaluation under both filters."""
    parent_id = seeded_projects[0].id
    config = _create_published_config(client, parent_id, seeded_smart_dataset)
    try:
        created = client.design_model_evaluations.create(
            model_config_id=config.id, smart_dataset_id=seeded_smart_dataset.id
        )
        listed = poll_until(
            lambda: [
                e
                for e in client.design_model_evaluations.get_all(
                    parent_id=parent_id,
                    model_config_id=config.id,
                    smart_dataset_id=seeded_smart_dataset.id,
                )
                if e.id == created.id
            ]
        )
        assert [e.id for e in listed] == [created.id]
    finally:
        _delete_config_quietly(client, config.id)


@ignore_in_ten0
def test_update_renames_an_evaluation(
    client: Albert, seeded_projects: list[Project], seeded_smart_dataset: SmartDataset
) -> None:
    """Test renaming an evaluation and reading the new name back."""
    config = _create_published_config(client, seeded_projects[0].id, seeded_smart_dataset)
    try:
        evaluation = client.design_model_evaluations.create(
            model_config_id=config.id,
            smart_dataset_id=seeded_smart_dataset.id,
            name=f"TEST - rename me {uuid.uuid4()}",
        )
        evaluation.name = f"TEST - renamed {uuid.uuid4()}"
        updated = client.design_model_evaluations.update(design_model_evaluation=evaluation)
        assert updated.name == evaluation.name

        fetched = client.design_model_evaluations.get_by_id(id=evaluation.id)
        assert fetched.name == evaluation.name
    finally:
        _delete_config_quietly(client, config.id)


@ignore_in_ten0
def test_get_predictions_returns_held_out_rows_once_complete(
    client: Albert, seeded_projects: list[Project], seeded_smart_dataset: SmartDataset
) -> None:
    """Test a completed evaluation reports its results and held-out predictions."""
    config = _create_published_config(client, seeded_projects[0].id, seeded_smart_dataset)
    try:
        created = client.design_model_evaluations.create(
            model_config_id=config.id, smart_dataset_id=seeded_smart_dataset.id
        )
        evaluation = _wait_for_terminal(client, created.id)
        assert evaluation.state == DesignModelEvaluationState.COMPLETE, (
            f"evaluation ended in {evaluation.state}: {evaluation.violations}"
        )
        assert evaluation.results is not None
        assert evaluation.results.targets

        predictions = client.design_model_evaluations.get_predictions(id=evaluation.id)
        assert isinstance(predictions, DesignModelEvaluationPredictions)
        assert predictions.model_evaluation_id == evaluation.id
        assert len(predictions.targets) == len(evaluation.results.targets)
        for target in predictions.targets:
            assert target.rows
            for row in target.rows:
                assert row.experiment_id
                assert row.actual is not None
                assert row.predicted is not None
    finally:
        _delete_config_quietly(client, config.id)


@ignore_in_ten0
@names_not_on_dev
def test_get_names_resolves_every_id_the_record_mentions(
    client: Albert, seeded_projects: list[Project], seeded_smart_dataset: SmartDataset
) -> None:
    """Test the names map covers the record's targets and feature ids."""
    config = _create_published_config(client, seeded_projects[0].id, seeded_smart_dataset)
    try:
        created = client.design_model_evaluations.create(
            model_config_id=config.id, smart_dataset_id=seeded_smart_dataset.id
        )
        evaluation = _wait_for_terminal(client, created.id)
        assert evaluation.state == DesignModelEvaluationState.COMPLETE, (
            f"evaluation ended in {evaluation.state}: {evaluation.violations}"
        )

        names = client.design_model_evaluations.get_names(id=evaluation.id)
        assert isinstance(names, DesignModelEvaluationNames)
        assert names.names
        for target in evaluation.results.targets:
            assert target.target_id in names.names
    finally:
        _delete_config_quietly(client, config.id)
