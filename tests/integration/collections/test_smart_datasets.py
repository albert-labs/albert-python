import pytest

from albert.client import Albert
from albert.core.shared.models.base import Status
from albert.exceptions import BadRequestError, NotFoundError
from albert.resources.projects import Project
from albert.resources.smart_datasets import (
    SmartDataset,
    SmartDatasetAggregateBy,
    SmartDatasetBuildState,
    SmartDatasetCompareAcrossOptions,
    SmartDatasetContrast,
    SmartDatasetData,
    SmartDatasetDiscreteComparison,
    SmartDatasetMeasureOptions,
    SmartDatasetScope,
    SmartDatasetTargetAssociations,
    SmartDatasetTargetSummary,
)
from albert.resources.targets import Target
from tests.integration.seeding import generate_smart_dataset_seed

pytestmark = pytest.mark.xdist_group("datatemplates")

ignore_in_ten0 = pytest.mark.skip(
    reason="A data warehouse is not available in the TEN0 test environment.",
)


@pytest.fixture(scope="session")
def seeded_smart_dataset_scope(
    seeded_projects: list[Project],
    seeded_targets: list[Target],
) -> SmartDatasetScope:
    return generate_smart_dataset_seed(
        seeded_projects=seeded_projects,
        seeded_targets=seeded_targets,
    )


def test_smart_dataset_create(client: Albert, seeded_smart_dataset_scope: SmartDatasetScope):
    """Test creating a new smart dataset."""

    created = client.smart_datasets.create(scope=seeded_smart_dataset_scope, build=False)
    assert isinstance(created, SmartDataset)
    assert created.id is not None
    assert created.type == "smart"
    assert created.scope.project_ids == seeded_smart_dataset_scope.project_ids
    assert created.scope.target_ids == seeded_smart_dataset_scope.target_ids

    # cleanup
    client.smart_datasets.delete(id=created.id)


@ignore_in_ten0
def test_smart_dataset_create_with_build(
    client: Albert, seeded_smart_dataset_scope: SmartDatasetScope
):
    """Test creating a smart dataset with build=True triggers an async build."""

    created = client.smart_datasets.create(scope=seeded_smart_dataset_scope, build=True)
    assert isinstance(created, SmartDataset)
    assert created.id is not None
    assert created.build_state in (SmartDatasetBuildState.BUILDING, SmartDatasetBuildState.READY)

    # cleanup
    client.smart_datasets.delete(id=created.id)


def test_smart_dataset_get_all(client: Albert, seeded_smart_dataset: SmartDataset):
    """Test listing smart datasets returns an iterator of SmartDataset entities."""
    results = list(client.smart_datasets.get_all())
    assert seeded_smart_dataset.id in {result.id for result in results}
    assert all(isinstance(r, SmartDataset) for r in results)


def test_smart_dataset_get_all_max_items(client: Albert, seeded_smart_dataset: SmartDataset):
    """Test that max_items limits the number of results returned."""
    results = list(client.smart_datasets.get_all(max_items=1))
    assert len(results) == 1
    assert isinstance(results[0], SmartDataset)


def test_smart_dataset_get_by_id(client: Albert, seeded_smart_dataset: SmartDataset):
    """Test retrieving a smart dataset by its ID."""
    fetched = client.smart_datasets.get_by_id(id=seeded_smart_dataset.id)
    assert isinstance(fetched, SmartDataset)
    assert fetched.id == seeded_smart_dataset.id


def test_smart_dataset_update(client: Albert, seeded_smart_dataset: SmartDataset):
    """Test updating a smart dataset scope."""
    fetched = client.smart_datasets.get_by_id(id=seeded_smart_dataset.id)

    # update the build state
    fetched.build_state = SmartDatasetBuildState.FAILED

    # update the storage key
    fetched.storage_key = f"smart/datasets/{fetched.id}.json"

    # update the schema
    new_schema = {"experiments": {"variables": ["x", "z"]}}
    fetched.schema_ = new_schema

    updated = client.smart_datasets.update(smart_dataset=fetched)
    assert isinstance(updated, SmartDataset)
    assert updated.id == seeded_smart_dataset.id
    assert updated.build_state == SmartDatasetBuildState.FAILED
    assert updated.storage_key == f"smart/datasets/{fetched.id}.json"
    assert updated.schema_ == new_schema


@pytest.mark.xfail(
    reason="The platform does not yet accept build_error updates; support is rolling out separately.",
    strict=False,
)
def test_smart_dataset_update_build_error(client: Albert, seeded_smart_dataset: SmartDataset):
    """Test setting and clearing a smart dataset's build failure reason."""
    fetched = client.smart_datasets.get_by_id(id=seeded_smart_dataset.id)
    fetched.build_state = SmartDatasetBuildState.FAILED
    fetched.build_error = "Sync failed because of a server error. Try syncing again."

    updated = client.smart_datasets.update(smart_dataset=fetched)
    assert updated.build_error == "Sync failed because of a server error. Try syncing again."

    updated.build_error = None
    cleared = client.smart_datasets.update(smart_dataset=updated)
    assert cleared.build_error is None


def test_smart_dataset_delete(
    client: Albert,
    seeded_smart_dataset_scope: SmartDatasetScope,
):
    """Test creating and deleting a smart dataset."""
    created = client.smart_datasets.create(scope=seeded_smart_dataset_scope)
    assert created.id is not None
    assert created.status == Status.ACTIVE

    # delete and verify
    client.smart_datasets.delete(id=created.id)
    with pytest.raises(NotFoundError):
        client.smart_datasets.get_by_id(id=created.id)


@ignore_in_ten0
def test_smart_dataset_get_data(client: Albert, seeded_built_smart_dataset: SmartDataset):
    """Test retrieving the experiment data matrix for a smart dataset."""
    result = client.smart_datasets.get_data(id=seeded_built_smart_dataset.id)
    assert isinstance(result, SmartDatasetData)
    assert result.aggregate_by == SmartDatasetAggregateBy.PTD


@ignore_in_ten0
def test_smart_dataset_get_data_with_filters(
    client: Albert, seeded_built_smart_dataset: SmartDataset
):
    """Test retrieving experiment data with aggregation and identifier/variable filters."""
    result = client.smart_datasets.get_data(
        id=seeded_built_smart_dataset.id,
        aggregate_by=SmartDatasetAggregateBy.WFL,
    )
    assert isinstance(result, SmartDatasetData)
    assert result.aggregate_by == SmartDatasetAggregateBy.WFL

    identifier_keys = [i.key for i in result.identifiers[:1]]
    variable_keys = [v.key for v in result.variables[:1]]
    filtered = client.smart_datasets.get_data(
        id=seeded_built_smart_dataset.id,
        aggregate_by=SmartDatasetAggregateBy.WFL,
        ids=identifier_keys,
        variables=variable_keys,
    )
    assert isinstance(filtered, SmartDatasetData)
    if identifier_keys:
        assert {i.key for i in filtered.identifiers} <= set(identifier_keys)
    if variable_keys:
        assert {v.key for v in filtered.variables} <= set(variable_keys)


@ignore_in_ten0
def test_smart_dataset_get_target_summary(
    client: Albert, seeded_built_smart_dataset: SmartDataset
):
    """Test summarizing each scope target against its goal, per experiment by default."""
    summary = client.smart_datasets.get_target_summary(id=seeded_built_smart_dataset.id)

    assert isinstance(summary, SmartDatasetTargetSummary)
    assert summary.aggregate_by == SmartDatasetAggregateBy.WFL
    assert set(summary.targets) <= set(seeded_built_smart_dataset.scope.target_ids)


@ignore_in_ten0
def test_smart_dataset_get_target_associations(
    client: Albert, seeded_built_smart_dataset: SmartDataset
):
    """Test ranking the features that move each scope target toward its goal."""
    rankings = client.smart_datasets.get_target_associations(
        id=seeded_built_smart_dataset.id, max_dimensions=2
    )

    assert isinstance(rankings, SmartDatasetTargetAssociations)
    assert rankings.aggregate_by == SmartDatasetAggregateBy.WFL
    assert all(len(ranking.dimensions) <= 2 for ranking in rankings.targets.values())


@ignore_in_ten0
def test_smart_dataset_contrast_experiments(
    client: Albert, seeded_built_smart_dataset: SmartDataset
):
    """Test contrasting two groups of experiments, and rejecting an empty group."""
    data = client.smart_datasets.get_data(
        id=seeded_built_smart_dataset.id, aggregate_by=SmartDatasetAggregateBy.WFL
    )
    keys = sorted({i.key for i in data.identifiers if i.key})
    if len(keys) < 2:
        with pytest.raises(BadRequestError):
            client.smart_datasets.contrast_experiments(
                id=seeded_built_smart_dataset.id, primary_samples=keys, reference_samples=[]
            )
        return

    half = len(keys) // 2
    contrast = client.smart_datasets.contrast_experiments(
        id=seeded_built_smart_dataset.id,
        primary_samples=keys[:half],
        reference_samples=keys[half:],
    )

    assert isinstance(contrast, SmartDatasetContrast)
    assert (contrast.num_primary_samples, contrast.num_reference_samples) == (
        half,
        len(keys) - half,
    )


@ignore_in_ten0
def test_smart_dataset_get_measure_options(
    client: Albert, seeded_built_smart_dataset: SmartDataset
):
    """Test listing the measures available for comparing a smart dataset's experiments."""
    options = client.smart_datasets.get_measure_options(id=seeded_built_smart_dataset.id)

    assert isinstance(options, SmartDatasetMeasureOptions)
    assert len(options.target_statistics) > 0


@ignore_in_ten0
def test_smart_dataset_get_compare_across_options(
    client: Albert, seeded_built_smart_dataset: SmartDataset
):
    """Test listing the dimensions available to split a smart dataset's experiments by."""
    options = client.smart_datasets.get_compare_across_options(
        id=seeded_built_smart_dataset.id, aggregate_by=SmartDatasetAggregateBy.WFL
    )

    assert isinstance(options, SmartDatasetCompareAcrossOptions)
    assert options.indices.options == [SmartDatasetAggregateBy.WFL]


@ignore_in_ten0
def test_smart_dataset_compare_experiments(
    client: Albert, seeded_built_smart_dataset: SmartDataset
):
    """Test comparing a target statistic across the aggregation index."""
    options = client.smart_datasets.get_measure_options(id=seeded_built_smart_dataset.id)

    comparison = client.smart_datasets.compare_experiments(
        id=seeded_built_smart_dataset.id,
        measure=options.target_statistics[0],
        compare_across=SmartDatasetAggregateBy.WFL,
        aggregate_by=SmartDatasetAggregateBy.WFL,
    )

    assert isinstance(comparison, SmartDatasetDiscreteComparison)
    assert comparison.aggregate_by == SmartDatasetAggregateBy.WFL
    assert len(comparison.labels) == len(comparison.data) == len(comparison.counts)
