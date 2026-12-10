from collections.abc import Iterator

from pydantic import TypeAdapter, validate_call

from albert.collections.base import BaseCollection
from albert.core.pagination import AlbertPaginator
from albert.core.session import AlbertSession
from albert.core.shared.enums import PaginationMode
from albert.core.shared.identifiers import ProjectId, SmartDatasetId, TargetId
from albert.core.shared.models.patch import PatchDatum, PatchOperation, PatchPayload
from albert.resources.smart_datasets import (
    SmartDataset,
    SmartDatasetAggregateBy,
    SmartDatasetBuildState,
    SmartDatasetCompareAcrossOptions,
    SmartDatasetComparison,
    SmartDatasetContrast,
    SmartDatasetData,
    SmartDatasetMeasureOption,
    SmartDatasetMeasureOptions,
    SmartDatasetObjective,
    SmartDatasetScope,
    SmartDatasetTargetAssociations,
    SmartDatasetTargetSummary,
)


class SmartDatasetCollection(BaseCollection):
    """Manage Smart Datasets in the Albert platform (🧪 Beta).

    A Smart Dataset assembles experiment data from a defined scope (projects,
    targets, and worksheets) into a single record-by-variable matrix ready for
    analysis and modeling. Records are the experiments (or materials,
    lots, or measurements, depending on the aggregation level), and variables are
    the material amounts, parameters, molecules, and measured properties observed
    across those experiments.

    A Smart Dataset is built asynchronously: after [`create`][albert.collections.smart_datasets.SmartDatasetCollection.create]
    the dataset moves through a build state
    ([`SmartDatasetBuildState`][albert.resources.smart_datasets.SmartDatasetBuildState]) and only
    exposes its data once it is ``ready``. Use [`get_data`][albert.collections.smart_datasets.SmartDatasetCollection.get_data] to pull the built
    matrix, choosing how rows are aggregated with
    [`SmartDatasetAggregateBy`][albert.resources.smart_datasets.SmartDatasetAggregateBy].
    Note that [`update`][albert.collections.smart_datasets.SmartDatasetCollection.update] does not rebuild the
    dataset: changing the ``scope`` updates the stored definition only, and
    [`get_data`][albert.collections.smart_datasets.SmartDatasetCollection.get_data] keeps returning the matrix from the last build.

    Smart Datasets are referenced by their Smart Dataset ID (format ``SDT...``).
    They aggregate the same experiment Property Data managed through
    [`PropertyDataCollection`][albert.collections.property_data.PropertyDataCollection].

    A [`SmartDataset`][albert.resources.smart_datasets.SmartDataset] and a
    [`BTDataset`][albert.resources.btdataset.BTDataset] are distinct entities that share
    an ETL engine (Zeus stored procedures) but are not interchangeable: a
    ``BTDataset`` is a Breakthrough pointer record (its dataset rows are stored in
    S3), while a ``SmartDataset`` is a Smart Projects entity (also S3-backed, via
    ``storage_key`` and ``schema_``). A SmartDataset is not itself an input to
    Albert Breakthrough.

    This collection is accessed as ``client.smart_datasets``.

    !!! warning "Beta Feature!"
        Please do not use in production or without explicit guidance from Albert. You might otherwise have a bad experience.
        This feature currently falls outside of the Albert support contract, but we'd love your feedback!

    !!! example
        ```python
        from albert import Albert
        from albert.resources.smart_datasets import SmartDatasetScope

        client = Albert()
        # Build a smart dataset scoped to a single project
        ds = client.smart_datasets.create(
            scope=SmartDatasetScope(project_ids=["PRO123"]),
        )
        # Once ready, pull the experiment data matrix
        data = client.smart_datasets.get_data(id=ds.id)
        print(data.data)
        ```

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for smart dataset requests.

    Methods
    -------
    create(scope, parent_id=None, build=True) -> SmartDataset
        Create a new smart dataset from a scope and (optionally) build it.
    get_all(max_items=None) -> Iterator[SmartDataset]
        Iterate over all smart datasets for the tenant.
    get_by_id(id, parent_id=None) -> SmartDataset
        Get a single smart dataset by its ID.
    update(smart_dataset) -> SmartDataset
        Update an existing smart dataset.
    delete(id) -> None
        Delete a smart dataset by its ID.
    get_data(id, parent_id=None, aggregate_by=..., ids=None, variables=None) -> SmartDatasetData
        Get the built experiment data matrix for a smart dataset.
    get_target_summary(id, aggregate_by=..., target_ids=None, objectives=None, parent_id=None) -> SmartDatasetTargetSummary
        Get how the dataset's samples compare to each target's goal.
    get_target_associations(id, aggregate_by=..., target_ids=None, objectives=None, max_dimensions=10, parent_id=None) -> SmartDatasetTargetAssociations
        Get the features that move each target toward its goal.
    contrast_experiments(id, primary_samples, reference_samples, aggregate_by=..., max_dimensions=10, parent_id=None) -> SmartDatasetContrast
        Get the features that tell one group of samples from another.
    get_measure_options(id, parent_id=None) -> SmartDatasetMeasureOptions
        Get the measures available for comparing the dataset's experiments.
    get_compare_across_options(id, aggregate_by=..., parent_id=None) -> SmartDatasetCompareAcrossOptions
        Get the dimensions available to split the dataset's experiments by.
    compare_experiments(id, measure, compare_across, aggregate_by=..., parent_id=None) -> SmartDatasetComparison
        Compare a measure across a dimension of the dataset's experiments.
    """

    _api_version = "v3"

    _updatable_attributes = {"scope", "build_state", "build_error", "storage_key", "schema_"}

    def __init__(self, *, session: AlbertSession):
        """Initialize a SmartDatasetCollection.

        Parameters
        ----------
        session : AlbertSession
            The authenticated Albert session used for API calls.
        """
        super().__init__(session=session)
        self.base_path = f"/api/{SmartDatasetCollection._api_version}/smartdatasets"

    @validate_call
    def create(
        self,
        *,
        scope: SmartDatasetScope,
        parent_id: ProjectId | None = None,
        build: bool = True,
    ) -> SmartDataset:
        """Create a new smart dataset.

        The ``scope`` defines which experiments feed the dataset (by project,
        target, and optionally worksheet). When ``build`` is True the dataset is
        populated asynchronously from Albert; poll its
        [`build_state`][albert.resources.smart_datasets.SmartDataset.build_state] (or
        re-fetch with [`get_by_id`][albert.collections.smart_datasets.SmartDatasetCollection.get_by_id]) until it reaches ``ready`` before calling
        [`get_data`][albert.collections.smart_datasets.SmartDatasetCollection.get_data].

        !!! example
            ```python
            from albert import Albert
            from albert.resources.smart_datasets import SmartDatasetScope

            client = Albert()
            ds = client.smart_datasets.create(
                scope=SmartDatasetScope(project_ids=["PRO123"]),
            )
            print(ds.id, ds.build_state)
            ```

        Parameters
        ----------
        scope : SmartDatasetScope
            The scope defining which projects, targets, and worksheets the dataset
            draws its experiment data from.
        parent_id : ProjectId, optional
            The ID of the parent project to inherit the ACL policy from. When set,
            the smart dataset inherits its ACL policy from the referenced project.
        build : bool, optional
            Whether to populate the smart dataset with data from Albert. Defaults
            to True.

        Returns
        -------
        SmartDataset
            The created smart dataset, populated with its assigned Smart Dataset ID.
        """
        body = {"scope": scope.model_dump(by_alias=True, exclude_none=False, mode="json")}
        if parent_id is not None:
            body["parentId"] = parent_id
        response = self.session.post(
            self.base_path,
            json=body,
            params={"build": build},
        )
        return SmartDataset(**response.json())

    @validate_call
    def get_all(
        self,
        *,
        max_items: int | None = None,
    ) -> Iterator[SmartDataset]:
        """Iterate over all smart datasets for the tenant.

        !!! example
            ```python
            for ds in client.smart_datasets.get_all(max_items=10):
                print(ds.id, ds.build_state)
            ```

        Parameters
        ----------
        max_items : int, optional
            Maximum number of datasets to return. If None, returns all available
            datasets, fetching additional pages as the iterator is consumed.

        Returns
        -------
        Iterator[SmartDataset]
            An iterator over the tenant's smart datasets.
        """
        return AlbertPaginator(
            mode=PaginationMode.KEY,
            path=self.base_path,
            session=self.session,
            max_items=max_items,
            deserialize=lambda items: [SmartDataset(**item) for item in items],
        )

    @validate_call
    def get_by_id(self, *, id: SmartDatasetId, parent_id: ProjectId | None = None) -> SmartDataset:
        """Get a single smart dataset by its ID.

        !!! example
            ```python
            ds = client.smart_datasets.get_by_id(id="SDT123")
            print(ds.build_state)
            ```

        Parameters
        ----------
        id : SmartDatasetId
            The Smart Dataset ID (format ``SDT...``) of the dataset to retrieve.
        parent_id : ProjectId, optional
            The ID of the parent project to inherit the ACL policy from when
            the caller does not own the smart dataset record.

        Returns
        -------
        SmartDataset
            The fully populated smart dataset.
        """
        url = f"{self.base_path}/{id}"
        params = {"parentId": parent_id} if parent_id is not None else None
        response = self.session.get(url, params=params)
        return SmartDataset(**response.json())

    @validate_call
    def update(
        self,
        *,
        smart_dataset: SmartDataset,
    ) -> SmartDataset:
        """Update an existing smart dataset.

        Fetch the smart dataset (e.g. with [`get_by_id`][albert.collections.smart_datasets.SmartDatasetCollection.get_by_id]), modify the
        updatable fields on the returned object, then pass it here. Only the fields
        listed in Notes are applied; changes to other fields are ignored.

        !!! example
            ```python
            from albert.resources.smart_datasets import SmartDatasetScope

            ds = client.smart_datasets.get_by_id(id="SDT123")
            ds.scope = SmartDatasetScope(project_ids=["PRO123", "PRO456"])
            updated = client.smart_datasets.update(smart_dataset=ds)
            ```

        Parameters
        ----------
        smart_dataset : SmartDataset
            The smart dataset with updated fields. Its ``id`` must be set.

        Returns
        -------
        SmartDataset
            The updated smart dataset.

        Notes
        -----
        Only the following fields are updatable: ``scope``, ``build_state``,
        ``build_error``, ``storage_key``, and ``schema_``. Changes to any other
        field are ignored. Setting ``build_error`` to None clears the stored
        failure reason.

        Updating ``scope`` stores the new definition but does not rebuild the
        dataset: [`get_data`][albert.collections.smart_datasets.SmartDatasetCollection.get_data] keeps returning the
        matrix assembled by the last build.
        """
        existing = self.get_by_id(id=smart_dataset.id, parent_id=smart_dataset.parent_id)
        payload = self._generate_patch_payload(existing=existing, updated=smart_dataset)
        if payload.data:
            self.session.patch(
                url=f"{self.base_path}/{smart_dataset.id}",
                json=payload.model_dump(mode="json", by_alias=True, exclude_none=False),
            )
        return self.get_by_id(id=smart_dataset.id, parent_id=smart_dataset.parent_id)

    def _generate_patch_payload(
        self,
        *,
        existing: SmartDataset,
        updated: SmartDataset,
    ) -> PatchPayload:
        data = []
        for attribute in self._updatable_attributes:
            if attribute not in updated.model_fields_set:
                continue
            old_value = getattr(existing, attribute, None)
            new_value = getattr(updated, attribute, None)

            # Get the serialization alias name for the attribute, if it exists
            field_info = existing.__class__.model_fields[attribute]
            alias = (
                getattr(field_info, "serialization_alias", None) or field_info.alias or attribute
            )

            if new_value != old_value:
                # Update existing attribute
                data.append(
                    PatchDatum(
                        attribute=alias,
                        operation=PatchOperation.UPDATE,
                        old_value=old_value,
                        new_value=new_value,
                    )
                )

        return PatchPayload(data=data)

    @validate_call
    def delete(self, *, id: SmartDatasetId) -> None:
        """Delete a smart dataset by its ID.

        !!! example
            ```python
            client.smart_datasets.delete(id="SDT123")
            ```

        Parameters
        ----------
        id : SmartDatasetId
            The Smart Dataset ID (format ``SDT...``) of the dataset to delete.

        Returns
        -------
        None
        """
        url = f"{self.base_path}/{id}"
        self.session.delete(url)

    @validate_call
    def get_data(
        self,
        *,
        id: SmartDatasetId,
        parent_id: ProjectId | None = None,
        aggregate_by: SmartDatasetAggregateBy = SmartDatasetAggregateBy.PTD,
        ids: list[str] | None = None,
        variables: list[str] | None = None,
    ) -> SmartDatasetData:
        """Get the built experiment data matrix for a smart dataset.

        Returns the record-by-variable matrix assembled by the dataset, along with
        the identifier metadata for each row and the variable metadata for each
        column. The dataset must be built and ``ready`` before its data can be
        retrieved.

        !!! example
            ```python
            from albert.resources.smart_datasets import SmartDatasetAggregateBy

            data = client.smart_datasets.get_data(
                id="SDT123",
                aggregate_by=SmartDatasetAggregateBy.WFL,
            )
            print(data.data)
            ```

        Parameters
        ----------
        id : SmartDatasetId
            The Smart Dataset ID (format ``SDT...``) of the dataset.
        parent_id : ProjectId, optional
            The ID of the parent project to inherit the ACL policy from when
            the caller does not own the smart dataset record.
        aggregate_by : SmartDatasetAggregateBy, optional
            The aggregation level for the returned records (rows). Defaults to
            ``SmartDatasetAggregateBy.PTD`` (per measurement / property data point).
        ids : list[str], optional
            Restrict the returned rows to these record identifier keys.
        variables : list[str], optional
            Restrict the returned columns to these variable keys.

        Returns
        -------
        SmartDatasetData
            The experiment data matrix with its identifiers and variable metadata.

        Raises
        ------
        ValueError
            If the smart dataset's build state is not ``ready``.
        """
        smart_dataset = self.get_by_id(id=id, parent_id=parent_id)
        if smart_dataset.build_state != SmartDatasetBuildState.READY:
            raise ValueError("Smart dataset is not ready")
        params: dict = {"aggregate_by": aggregate_by.to_api_value()}
        if parent_id is not None:
            params["parentId"] = parent_id
        if ids is not None:
            params["id"] = ids
        if variables is not None:
            params["variable"] = variables
        response = self.session.get(
            f"{self.base_path}/{id}/experiments/data",
            params=params,
        )
        data = response.json()
        data["aggregate_by"] = aggregate_by.from_api_value(data["aggregate_by"])
        return SmartDatasetData(**data)

    @staticmethod
    def _query_body(
        *,
        aggregate_by: SmartDatasetAggregateBy,
        parent_id: ProjectId | None = None,
        objectives: list[SmartDatasetObjective] | None = None,
        **fields: object,
    ) -> dict:
        """Build a dataset query: the platform aggregation name, then every set field."""
        body: dict = {"aggregate_by": aggregate_by.to_api_value()}
        if objectives is not None:
            body["objectives"] = [
                o.model_dump(by_alias=True, mode="json", exclude_none=True) for o in objectives
            ]
        body.update({name: value for name, value in fields.items() if value is not None})
        if parent_id is not None:
            body["parentId"] = parent_id
        return body

    @validate_call
    def get_target_summary(
        self,
        *,
        id: SmartDatasetId,
        aggregate_by: SmartDatasetAggregateBy = SmartDatasetAggregateBy.WFL,
        target_ids: list[TargetId] | None = None,
        objectives: list[SmartDatasetObjective] | None = None,
        parent_id: ProjectId | None = None,
    ) -> SmartDatasetTargetSummary:
        """Get how a smart dataset's samples compare to each target's goal (summary, gap).

        For each target: its goal, the samples with a value, how many meet the goal, the
        value statistics (numeric) or category counts (categorical), and the best sample with
        its gap to the goal. Also lists the samples that meet every goal and those that miss
        at least one. Each target is evaluated against its stored goal unless ``objectives``
        overrides it. The dataset must be built and ``ready``.

        !!! example
            ```python
            from albert.resources.smart_datasets import SmartDatasetObjective
            from albert.resources.targets import ComparisonOperator

            summary = client.smart_datasets.get_target_summary(
                id="SDT123",
                objectives=[
                    SmartDatasetObjective(
                        target_id="TAR123", operator=ComparisonOperator.GTE, value=85
                    )
                ],
            )
            entry = summary.targets["TAR123"]
            print(entry.num_meets_target, entry.gap)
            ```

        Parameters
        ----------
        id : SmartDatasetId
            The Smart Dataset ID (format ``SDT...``) of the dataset.
        aggregate_by : SmartDatasetAggregateBy, optional
            The aggregation level of a sample. Defaults to ``SmartDatasetAggregateBy.WFL``
            (one sample per experiment).
        target_ids : list[TargetId], optional
            The targets to summarize. Defaults to every target in the dataset's scope.
        objectives : list[SmartDatasetObjective], optional
            Goals to use in place of the targets' stored goals.
        parent_id : ProjectId, optional
            The ID of the parent project to inherit the ACL policy from when
            the caller does not own the smart dataset record.

        Returns
        -------
        SmartDatasetTargetSummary
            The summary per target, and the samples that meet or miss every goal.
        """
        response = self.session.post(
            f"{self.base_path}/{id}/targets/summary:query",
            json=self._query_body(
                aggregate_by=aggregate_by,
                parent_id=parent_id,
                objectives=objectives,
                target_ids=target_ids,
            ),
            retry_safe=True,
        )
        return SmartDatasetTargetSummary.model_validate(response.json())

    @validate_call
    def get_target_associations(
        self,
        *,
        id: SmartDatasetId,
        aggregate_by: SmartDatasetAggregateBy = SmartDatasetAggregateBy.WFL,
        target_ids: list[TargetId] | None = None,
        objectives: list[SmartDatasetObjective] | None = None,
        max_dimensions: int = 10,
        parent_id: ProjectId | None = None,
    ) -> SmartDatasetTargetAssociations:
        """Get the features that move each target toward its goal (drivers, feature ranking).

        Ranks the dataset's features (ingredient amounts, label fractions, parameters,
        property aggregations) by how strongly they move each target toward its goal,
        strongest first. Each target is ranked against its stored goal unless ``objectives``
        overrides it. A target without a goal, or with too few samples, has no ranking and
        says why in ``skipped_reason``. The dataset must be built and ``ready``.

        !!! example
            ```python
            rankings = client.smart_datasets.get_target_associations(
                id="SDT123", target_ids=["TAR123"], max_dimensions=5
            )
            for dimension in rankings.targets["TAR123"].dimensions:
                print(dimension.feature.key, dimension.association)
            ```

        Parameters
        ----------
        id : SmartDatasetId
            The Smart Dataset ID (format ``SDT...``) of the dataset.
        aggregate_by : SmartDatasetAggregateBy, optional
            The aggregation level of a sample. Defaults to ``SmartDatasetAggregateBy.WFL``
            (one sample per experiment).
        target_ids : list[TargetId], optional
            The targets to rank. Defaults to every target in the dataset's scope.
        objectives : list[SmartDatasetObjective], optional
            Goals to use in place of the targets' stored goals.
        max_dimensions : int, optional
            The most features returned per target, from 1 to 50. Defaults to 10.
        parent_id : ProjectId, optional
            The ID of the parent project to inherit the ACL policy from when
            the caller does not own the smart dataset record.

        Returns
        -------
        SmartDatasetTargetAssociations
            The ranked features per target.
        """
        response = self.session.post(
            f"{self.base_path}/{id}/targets/associations:query",
            json=self._query_body(
                aggregate_by=aggregate_by,
                parent_id=parent_id,
                objectives=objectives,
                target_ids=target_ids,
                max_dimensions=max_dimensions,
            ),
            retry_safe=True,
        )
        return SmartDatasetTargetAssociations.model_validate(response.json())

    @validate_call
    def contrast_experiments(
        self,
        *,
        id: SmartDatasetId,
        primary_samples: list[str],
        reference_samples: list[str],
        aggregate_by: SmartDatasetAggregateBy = SmartDatasetAggregateBy.WFL,
        max_dimensions: int = 10,
        parent_id: ProjectId | None = None,
    ) -> SmartDatasetContrast:
        """Get the features that tell one group of samples from another (contrast, compare groups).

        Ranks the dataset's features by how well they separate the primary group (for
        example, the successes) from the reference group, strongest first. Sample keys are
        the record identifier keys at the same ``aggregate_by``. Both groups must be
        non-empty, with no key repeated and no key in both. The dataset must be built and
        ``ready``.

        !!! example
            ```python
            contrast = client.smart_datasets.contrast_experiments(
                id="SDT123",
                primary_samples=["INV123#LOT123#WFL1"],
                reference_samples=["INV124#LOT124#WFL1", "INV125#LOT125#WFL1"],
            )
            for dimension in contrast.dimensions:
                print(dimension.feature.key, dimension.separation)
            ```

        Parameters
        ----------
        id : SmartDatasetId
            The Smart Dataset ID (format ``SDT...``) of the dataset.
        primary_samples : list[str]
            The record identifier keys of the group being explained.
        reference_samples : list[str]
            The record identifier keys of the group it is compared against.
        aggregate_by : SmartDatasetAggregateBy, optional
            The aggregation level of a sample. Defaults to ``SmartDatasetAggregateBy.WFL``
            (one sample per experiment).
        max_dimensions : int, optional
            The most features returned, from 1 to 50. Defaults to 10.
        parent_id : ProjectId, optional
            The ID of the parent project to inherit the ACL policy from when
            the caller does not own the smart dataset record.

        Returns
        -------
        SmartDatasetContrast
            The ranked features and each group's size.
        """
        response = self.session.post(
            f"{self.base_path}/{id}/experiments/contrast:query",
            json=self._query_body(
                aggregate_by=aggregate_by,
                parent_id=parent_id,
                primary_samples=primary_samples,
                reference_samples=reference_samples,
                max_dimensions=max_dimensions,
            ),
            retry_safe=True,
        )
        return SmartDatasetContrast.model_validate(response.json())

    @validate_call
    def get_measure_options(
        self, *, id: SmartDatasetId, parent_id: ProjectId | None = None
    ) -> SmartDatasetMeasureOptions:
        """Get the measures available for comparing a smart dataset's experiments (🧪 Beta).

        Lists the numeric variables and target statistics that can serve as the
        measured value (y-axis) in
        [`compare_experiments`][albert.collections.smart_datasets.SmartDatasetCollection.compare_experiments].
        The dataset must be built and ``ready``.

        !!! example
            ```python
            options = client.smart_datasets.get_measure_options(id="SDT123")
            for measure in options.numeric_targets:
                print(measure.name, measure.key)
            ```

        Parameters
        ----------
        id : SmartDatasetId
            The Smart Dataset ID (format ``SDT...``) of the dataset.
        parent_id : ProjectId, optional
            The ID of the parent project to inherit the ACL policy from when
            the caller does not own the smart dataset record.

        Returns
        -------
        SmartDatasetMeasureOptions
            The available measures, grouped by kind.
        """
        params = {"parentId": parent_id} if parent_id is not None else None
        response = self.session.get(
            f"{self.base_path}/{id}/experiments/measure-options", params=params
        )
        return SmartDatasetMeasureOptions.model_validate(response.json())

    @validate_call
    def get_compare_across_options(
        self,
        *,
        id: SmartDatasetId,
        aggregate_by: SmartDatasetAggregateBy = SmartDatasetAggregateBy.WFL,
        parent_id: ProjectId | None = None,
    ) -> SmartDatasetCompareAcrossOptions:
        """Get the dimensions available to split a smart dataset's experiments by (🧪 Beta).

        Lists the choices for the ``compare_across`` (x-axis) of
        [`compare_experiments`][albert.collections.smart_datasets.SmartDatasetCollection.compare_experiments]:
        the aggregation index, the numeric and categorical variables, the per-target
        met flags, and the target statistics. The dataset must be built and ``ready``.

        !!! example
            ```python
            options = client.smart_datasets.get_compare_across_options(id="SDT123")
            for dimension in options.categorical_parameters.options:
                print(dimension.name, dimension.key)
            ```

        Parameters
        ----------
        id : SmartDatasetId
            The Smart Dataset ID (format ``SDT...``) of the dataset.
        aggregate_by : SmartDatasetAggregateBy, optional
            The aggregation level of a sample. Defaults to ``SmartDatasetAggregateBy.WFL``
            (one sample per experiment).
        parent_id : ProjectId, optional
            The ID of the parent project to inherit the ACL policy from when
            the caller does not own the smart dataset record.

        Returns
        -------
        SmartDatasetCompareAcrossOptions
            The available dimensions, grouped by kind.
        """
        params: dict = {"aggregate_by": aggregate_by.to_api_value()}
        if parent_id is not None:
            params["parentId"] = parent_id
        response = self.session.get(
            f"{self.base_path}/{id}/experiments/compare-across-options", params=params
        )
        return SmartDatasetCompareAcrossOptions.model_validate(response.json())

    @staticmethod
    def _compare_body(
        *,
        measure: SmartDatasetMeasureOption,
        compare_across: SmartDatasetMeasureOption | SmartDatasetAggregateBy,
        aggregate_by: SmartDatasetAggregateBy,
        parent_id: ProjectId | None = None,
    ) -> dict:
        """Build a comparison query: the option wire shapes, then the aggregation level."""
        body: dict = {
            "measure": measure.model_dump(by_alias=True, mode="json", exclude_none=True),
            "compare_across": (
                compare_across.to_api_value()
                if isinstance(compare_across, SmartDatasetAggregateBy)
                else compare_across.model_dump(by_alias=True, mode="json", exclude_none=True)
            ),
            "aggregate_by": aggregate_by.to_api_value(),
        }
        if parent_id is not None:
            body["parentId"] = parent_id
        return body

    @validate_call
    def compare_experiments(
        self,
        *,
        id: SmartDatasetId,
        measure: SmartDatasetMeasureOption,
        compare_across: SmartDatasetMeasureOption | SmartDatasetAggregateBy,
        aggregate_by: SmartDatasetAggregateBy = SmartDatasetAggregateBy.WFL,
        parent_id: ProjectId | None = None,
    ) -> SmartDatasetComparison:
        """Compare a measure across a dimension of a smart dataset's experiments (🧪 Beta).

        Splitting by an aggregation level or by a categorical/boolean option groups
        the samples into bins and compares the per-bin means (a discrete comparison);
        splitting by a numeric option pairs the two values per record (a continuous
        comparison). Pass ``measure`` and ``compare_across`` unchanged from
        [`get_measure_options`][albert.collections.smart_datasets.SmartDatasetCollection.get_measure_options]
        and
        [`get_compare_across_options`][albert.collections.smart_datasets.SmartDatasetCollection.get_compare_across_options].
        The dataset must be built and ``ready``.

        !!! example
            ```python
            from albert.resources.smart_datasets import SmartDatasetAggregateBy

            options = client.smart_datasets.get_measure_options(id="SDT123")
            comparison = client.smart_datasets.compare_experiments(
                id="SDT123",
                measure=options.numeric_targets[0],
                compare_across=SmartDatasetAggregateBy.INV,
            )
            for label, value in zip(comparison.labels, comparison.data):
                print(label.key, value)
            ```

        Parameters
        ----------
        id : SmartDatasetId
            The Smart Dataset ID (format ``SDT...``) of the dataset.
        measure : SmartDatasetMeasureOption
            The measured value (y-axis), one of the options from
            [`get_measure_options`][albert.collections.smart_datasets.SmartDatasetCollection.get_measure_options].
        compare_across : SmartDatasetMeasureOption | SmartDatasetAggregateBy
            The dimension to split the samples by (x-axis): an aggregation level, or one
            of the options from
            [`get_compare_across_options`][albert.collections.smart_datasets.SmartDatasetCollection.get_compare_across_options].
        aggregate_by : SmartDatasetAggregateBy, optional
            The aggregation level of a sample. Defaults to ``SmartDatasetAggregateBy.WFL``
            (one sample per experiment).
        parent_id : ProjectId, optional
            The ID of the parent project to inherit the ACL policy from when
            the caller does not own the smart dataset record.

        Returns
        -------
        SmartDatasetComparison
            The comparison: a
            [`SmartDatasetDiscreteComparison`][albert.resources.smart_datasets.SmartDatasetDiscreteComparison]
            when the samples are grouped into bins, or a
            [`SmartDatasetContinuousComparison`][albert.resources.smart_datasets.SmartDatasetContinuousComparison]
            when both the measure and the dimension are numeric.
        """
        response = self.session.post(
            f"{self.base_path}/{id}/experiments/compare",
            json=self._compare_body(
                measure=measure,
                compare_across=compare_across,
                aggregate_by=aggregate_by,
                parent_id=parent_id,
            ),
            retry_safe=True,
        )
        return TypeAdapter(SmartDatasetComparison).validate_python(response.json())
