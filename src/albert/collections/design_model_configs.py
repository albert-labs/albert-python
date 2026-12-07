from collections.abc import Iterator
from typing import Any

from pydantic import validate_call

from albert.collections.base import BaseCollection
from albert.core.pagination import LastKeyCursorPaginator, PaginationMode
from albert.core.session import AlbertSession
from albert.core.shared.identifiers import DesignModelConfigId, ProjectId, SmartDatasetId
from albert.resources.design_model_configs import (
    CreateDesignModelConfigRequest,
    DesignModelConfig,
    DesignModelConfigApplyResponse,
    DesignModelConfigCreated,
    DesignModelConfigFeaturePreview,
    DesignModelConfigForkRequest,
    DesignModelConfigOperation,
    DesignModelConfigOperationsRequest,
    DesignModelConfigPreviewRequest,
    DesignModelConfigReferences,
    DesignModelConfigResolvedFeatures,
    DesignModelConfigState,
    DesignModelConfigValidationRequest,
    DesignModelConfigValidationResponse,
    PreviewCount,
)
from albert.utils.design_references import references_params


class DesignModelConfigCollection(BaseCollection):
    """Manage Design Model Configs in the Albert platform (🧪 Beta).

    A design model config says how a design run models a smart dataset: which targets
    to predict (its outputs), how to transform each one, and which of the default
    features each one uses.

    A config is created as a draft, edited with builder operations, checked against a
    smart dataset, and published. A published config is frozen; editing one means
    forking it into a new draft. Publishing validates and freezes; it trains nothing.

    This collection is accessed as ``client.design_model_configs``.

    !!! warning "Beta Feature!"
        Please do not use in production or without explicit guidance from Albert. You might otherwise have a bad experience.
        This feature currently falls outside of the Albert support contract, but we'd love your feedback!

    !!! example
        ```python
        from albert import Albert

        client = Albert()
        config = client.design_model_configs.create(
            name="Clearcoat surrogate",
            parent_id="PRO123",
            smart_dataset_id="SDT123",
        )
        config.state
        # <DesignModelConfigState.DRAFT: 'draft'>
        ```

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for design-model-config requests.

    Methods
    -------
    create(name, parent_id, description=None, smart_dataset_id=None) -> DesignModelConfigCreated
        Create a draft design model config, empty or derived from a smart dataset.
    get_by_id(id) -> DesignModelConfig
        Get a single design model config by its ID.
    get_all(parent_id, state=None, max_items=None) -> Iterator[DesignModelConfig]
        Get all design model configs in a project.
    update(design_model_config) -> DesignModelConfig
        Update the name or description of a draft design model config.
    apply(id, operations, validate=False, resolve=False, preview_rows=None, preview_max_columns=None, dry_run=False, smart_dataset_id=None) -> DesignModelConfigApplyResponse
        Apply builder operations to a draft design model config.
    check_compatibility(id, smart_dataset_id) -> DesignModelConfigValidationResponse
        Check a design model config against a smart dataset.
    get_resolved_features(id, smart_dataset_id) -> DesignModelConfigResolvedFeatures
        Get the features a config resolves to against a smart dataset.
    get_feature_values(id, smart_dataset_id, num_rows=None, max_columns=None) -> DesignModelConfigFeaturePreview
        Preview a few dataset rows run through the config's features.
    publish(id) -> DesignModelConfig
        Publish a draft design model config, freezing it.
    fork(id, parent_id=None) -> DesignModelConfig
        Fork a published design model config into a new editable draft.
    get_references(id, key, component) -> DesignModelConfigReferences
        Get what references a component of a design model config.
    delete(id) -> None
        Delete a design model config by its ID.
    """

    _api_version = "v4"
    _updatable_attributes = {"name", "description"}
    _non_deletable_attributes = {"name"}

    def __init__(self, *, session: AlbertSession):
        super().__init__(session=session)
        self.base_path = f"/api/{DesignModelConfigCollection._api_version}/design/model-configs"

    @validate_call
    def create(
        self,
        *,
        name: str,
        parent_id: ProjectId,
        description: str | None = None,
        smart_dataset_id: SmartDatasetId | None = None,
    ) -> DesignModelConfigCreated:
        """Create a draft design model config.

        Pass ``smart_dataset_id`` to derive the draft from a smart dataset: one bare
        output per target, with no feature masks. Omit it to start empty and add outputs
        with
        [`apply`][albert.collections.design_model_configs.DesignModelConfigCollection.apply].

        !!! example
            ```python
            config = client.design_model_configs.create(
                name="Clearcoat surrogate",
                parent_id="PRO123",
                description="Feature choices for the 2027 EU clearcoat line.",
                smart_dataset_id="SDT123",
            )
            ```

        Parameters
        ----------
        name : str
            Display name of the config.
        parent_id : ProjectId
            The project (format ``PRO...``) that owns the config and controls access to it.
        description : str, optional
            Free-text description of the config's intent.
        smart_dataset_id : SmartDatasetId, optional
            Smart dataset (format ``SDT...``) to derive the first draft from. Omit for an
            empty draft.

        Returns
        -------
        DesignModelConfigCreated
            The created draft design model config, with any ``warnings``.
        """
        body = CreateDesignModelConfigRequest(
            name=name,
            parent_id=parent_id,
            description=description,
            smart_dataset_id=smart_dataset_id,
        ).model_dump(by_alias=True, mode="json", exclude_none=True)
        response = self.session.post(self.base_path, json=body)
        return DesignModelConfigCreated(**response.json())

    @validate_call
    def get_by_id(self, *, id: DesignModelConfigId) -> DesignModelConfig:
        """Get a single design model config by its ID.

        !!! example
            ```python
            config = client.design_model_configs.get_by_id(id="DMC123")
            config.name
            # 'Clearcoat surrogate'
            ```

        Parameters
        ----------
        id : DesignModelConfigId
            The design model config ID (format ``DMC...``).

        Returns
        -------
        DesignModelConfig
            The fully populated design model config.
        """
        response = self.session.get(f"{self.base_path}/{id}")
        return DesignModelConfig(**response.json())

    @validate_call
    def get_all(
        self,
        *,
        parent_id: ProjectId,
        state: DesignModelConfigState | None = None,
        max_items: int | None = None,
    ) -> Iterator[DesignModelConfig]:
        """Get all design model configs in a project.

        Results are returned as a lazily paginated iterator.

        !!! example
            ```python
            for config in client.design_model_configs.get_all(parent_id="PRO123"):
                print(config.id, config.name, config.state)
            ```

        Parameters
        ----------
        parent_id : ProjectId
            The project (format ``PRO...``) whose configs to list.
        state : DesignModelConfigState, optional
            Limit to drafts or to published configs.
        max_items : int, optional
            Stop after this many configs.

        Returns
        -------
        Iterator[DesignModelConfig]
            A lazily paginated iterator over the project's design model configs.
        """
        return LastKeyCursorPaginator(
            mode=PaginationMode.KEY,
            path=self.base_path,
            session=self.session,
            params=self._list_params(parent_id=parent_id, state=state),
            max_items=max_items,
            deserialize=lambda items: [DesignModelConfig(**item) for item in items],
        )

    @validate_call
    def update(self, *, design_model_config: DesignModelConfig) -> DesignModelConfig:
        """Update the name or description of a draft design model config.

        Retrieve the config with
        [`get_by_id`][albert.collections.design_model_configs.DesignModelConfigCollection.get_by_id],
        modify ``name`` and/or ``description``, then pass it here. Only changed fields
        are applied. Outputs are edited with
        [`apply`][albert.collections.design_model_configs.DesignModelConfigCollection.apply].

        A published config is frozen and cannot be updated;
        [`fork`][albert.collections.design_model_configs.DesignModelConfigCollection.fork]
        it into a new draft instead.

        !!! example
            ```python
            config = client.design_model_configs.get_by_id(id="DMC123")
            config.description = "Feature choices for the 2027 EU clearcoat line, rev B"
            updated = client.design_model_configs.update(design_model_config=config)
            ```

        Parameters
        ----------
        design_model_config : DesignModelConfig
            The config carrying the desired changes. Its ``id`` identifies which config
            to update.

        Returns
        -------
        DesignModelConfig
            The updated design model config.

        Notes
        -----
        The following fields can be updated: ``name``, ``description``.
        """
        existing = self.get_by_id(id=design_model_config.id)
        patch_payload = self._generate_patch_payload(
            existing=existing, updated=design_model_config
        ).model_dump(mode="json", by_alias=True)
        if not patch_payload["data"]:
            return existing
        response = self.session.patch(
            f"{self.base_path}/{design_model_config.id}", json=patch_payload
        )
        return DesignModelConfig(**response.json())

    @validate_call
    def apply(
        self,
        *,
        id: DesignModelConfigId,
        operations: list[DesignModelConfigOperation],
        validate: bool = False,
        resolve: bool = False,
        preview_rows: PreviewCount | None = None,
        preview_max_columns: PreviewCount | None = None,
        dry_run: bool = False,
        smart_dataset_id: SmartDatasetId | None = None,
    ) -> DesignModelConfigApplyResponse:
        """Apply builder operations to a draft design model config.

        Operations apply atomically and in the order given: if any one cannot apply,
        nothing is applied and the call fails with the violations listed. The operations:

        - [`SetOutputOperation`][albert.resources.design_model_configs.SetOutputOperation]:
          upsert one target's whole wiring (data type, estimator, transform and feature mask).
        - [`SetExtraFeatureOperation`][albert.resources.design_model_configs.SetExtraFeatureOperation]:
          create or replace an extra feature (a property aggregation). Without a key, a new
          ``MDF...`` key is assigned. A mask can name it with an ``ExtraFeatureRef``.
        - [`SetLabelOperation`][albert.resources.design_spaces.SetLabelOperation]:
          define or replace a local label (``local:<name>``) that extra features and masks
          can use.
        - [`RemoveComponentOperation`][albert.resources.design_spaces.RemoveComponentOperation]:
          remove a component by its path, such as ``outputs/<target id>``.
        - [`UpdateComponentOperation`][albert.resources.design_spaces.UpdateComponentOperation]:
          change one field of a component in place (for example ``outputTransform``).

        A transform other than ``none`` on a categorical output is rejected
        (``invalid_settings``), and fields the service does not accept are rejected
        (``invalid_constraint``).

        ``resolve`` and ``preview_rows`` need ``smart_dataset_id`` (the call fails
        otherwise). With ``validate``, a dataset adds the dataset checks to the
        structural ones; without one, ``validate`` runs the structural checks only.

        !!! example
            ```python
            from albert.resources.design_model_configs import (
                ExtraFeatureRef,
                FeatureMask,
                OutputEntry,
                PropertyAggregationExtra,
                SetExtraFeatureOperation,
                SetOutputOperation,
            )
            from albert.resources.design_spaces import LabelDefinition, SetLabelOperation

            result = client.design_model_configs.apply(
                id="DMC123",
                operations=[
                    SetLabelOperation(
                        key="local:thickeners",
                        value=LabelDefinition(name="Thickeners", members=["INV009"]),
                    ),
                    SetExtraFeatureOperation(
                        key="MDF1",
                        value=PropertyAggregationExtra(
                            basis="sum", property="Viscosity", label="local:thickeners"
                        ),
                    ),
                    SetOutputOperation(
                        key="TAR046",
                        value=OutputEntry(
                            data_type="numeric",
                            estimator="randomForest",
                            features=FeatureMask(include=[ExtraFeatureRef(ref="MDF1")]),
                        ),
                    ),
                ],
                validate=True,
                resolve=True,
                smart_dataset_id="SDT123",
            )
            result.validation.valid
            # True
            ```

        Parameters
        ----------
        id : DesignModelConfigId
            The design model config ID (format ``DMC...``).
        operations : list[DesignModelConfigOperation]
            The operations to apply, in order.
        validate : bool, optional
            Fold a check into the result. An invalid outcome is a normal result with
            ``validation.valid == False``, not an exception.
        resolve : bool, optional
            Fold the resolved features into the result. Needs ``smart_dataset_id``.
        preview_rows : int or "all", optional
            Fold a feature preview of this many dataset rows into the result (``"all"``
            for every row; 10 when only ``preview_max_columns`` is given). Needs
            ``smart_dataset_id``.
        preview_max_columns : int or "all", optional
            Keyed feature columns whose values the folded preview returns (``"all"`` for
            every column; 50 when only ``preview_rows`` is given). Needs
            ``smart_dataset_id``.
        dry_run : bool, optional
            Compute the would-be result without saving it.
        smart_dataset_id : SmartDatasetId, optional
            Smart dataset (format ``SDT...``) for ``resolve``, ``preview_rows`` and the
            dataset checks of ``validate``.

        Returns
        -------
        DesignModelConfigApplyResponse
            The resulting design model config (``design_model_config``), any non-blocking
            findings, and the validation, resolved features and preview when asked for.

        Raises
        ------
        AlbertClientError
            An operation could not apply (the violations are listed), ``resolve`` or
            a preview was asked for without ``smart_dataset_id``, or the config is
            published.
        AlbertHTTPError
            Other failures.
        """
        body = self._operations_body(
            operations=operations,
            validate=validate,
            resolve=resolve,
            preview_rows=preview_rows,
            preview_max_columns=preview_max_columns,
            dry_run=dry_run,
            smart_dataset_id=smart_dataset_id,
        )
        response = self.session.post(f"{self.base_path}/{id}/operations", json=body)
        return DesignModelConfigApplyResponse(**response.json())

    @validate_call
    def check_compatibility(
        self, *, id: DesignModelConfigId, smart_dataset_id: SmartDatasetId
    ) -> DesignModelConfigValidationResponse:
        """Check a design model config against a smart dataset.

        ``valid=False`` with populated ``violations`` is a normal result, not an
        exception.

        !!! example
            ```python
            result = client.design_model_configs.check_compatibility(
                id="DMC123", smart_dataset_id="SDT123"
            )
            if not result.valid:
                for violation in result.violations:
                    print(violation.code, violation.message)
            ```

        Parameters
        ----------
        id : DesignModelConfigId
            The design model config ID (format ``DMC...``).
        smart_dataset_id : SmartDatasetId
            Smart dataset (format ``SDT...``) to check the config against.

        Returns
        -------
        DesignModelConfigValidationResponse
            The result with ``valid`` and ``violations``.
        """
        body = DesignModelConfigValidationRequest(smart_dataset_id=smart_dataset_id).model_dump(
            by_alias=True, mode="json"
        )
        response = self.session.post(
            f"{self.base_path}/{id}/validation", json=body, retry_safe=True
        )
        return DesignModelConfigValidationResponse(**response.json())

    @validate_call
    def get_resolved_features(
        self, *, id: DesignModelConfigId, smart_dataset_id: SmartDatasetId
    ) -> DesignModelConfigResolvedFeatures:
        """Get the features a config resolves to against a smart dataset.

        Returns every concrete feature (with a stable ``key``, its family and the
        quantity it computes) and, per output, the keys of the features that output's
        mask routes.

        !!! example
            ```python
            resolved = client.design_model_configs.get_resolved_features(
                id="DMC123", smart_dataset_id="SDT123"
            )
            resolved.outputs["TAR046"]
            # ['ingredient/INV001', 'parameter/DAT1#PRM1#UNI1']
            ```

        Parameters
        ----------
        id : DesignModelConfigId
            The design model config ID (format ``DMC...``).
        smart_dataset_id : SmartDatasetId
            Smart dataset (format ``SDT...``) to resolve against.

        Returns
        -------
        DesignModelConfigResolvedFeatures
            The resolved feature set, per-output routing and warnings.
        """
        response = self.session.get(
            f"{self.base_path}/{id}/features", params={"smartDatasetId": smart_dataset_id}
        )
        return DesignModelConfigResolvedFeatures(**response.json())

    @validate_call
    def get_feature_values(
        self,
        *,
        id: DesignModelConfigId,
        smart_dataset_id: SmartDatasetId,
        num_rows: PreviewCount | None = None,
        max_columns: PreviewCount | None = None,
    ) -> DesignModelConfigFeaturePreview:
        """Preview dataset rows run through the config's features.

        Every dataset row is featurized with the config's resolved features; no model is
        fit. ``rows`` carry the first ``num_rows`` rows (``rows_truncated`` says when) and
        the first ``max_columns`` keyed feature columns (``columns_truncated`` says when),
        while ``summary`` covers every keyed feature over every row.
        Features without a stable key (for example molecular descriptors) are always
        used and are reported under ``automatic_features``, not as values.

        !!! example
            ```python
            preview = client.design_model_configs.get_feature_values(
                id="DMC123", smart_dataset_id="SDT123"
            )
            preview.rows[0].values
            ```

        Parameters
        ----------
        id : DesignModelConfigId
            The design model config ID (format ``DMC...``).
        smart_dataset_id : SmartDatasetId
            Smart dataset (format ``SDT...``) to featurize rows from.
        num_rows : int or "all", optional
            Rows to return; ``"all"`` for every row. Defaults to 10.
        max_columns : int or "all", optional
            Keyed feature columns whose values are returned; ``"all"`` for every column.
            Defaults to 50.

        Returns
        -------
        DesignModelConfigFeaturePreview
            The previewed rows, per-feature summary and automatic features.
        """
        response = self.session.get(
            f"{self.base_path}/{id}/feature-values",
            params=self._feature_values_params(
                smart_dataset_id=smart_dataset_id, num_rows=num_rows, max_columns=max_columns
            ),
        )
        return DesignModelConfigFeaturePreview(**response.json())

    @validate_call
    def publish(self, *, id: DesignModelConfigId) -> DesignModelConfig:
        """Publish a draft design model config, freezing it.

        The config is validated first, without a dataset: one with blocking violations
        cannot be published, and an already-published config conflicts. Publishing trains
        nothing. Published configs are immutable; to change one,
        [`fork`][albert.collections.design_model_configs.DesignModelConfigCollection.fork]
        it into a new draft.

        !!! example
            ```python
            published = client.design_model_configs.publish(id="DMC123")
            published.state
            # <DesignModelConfigState.PUBLISHED: 'published'>
            ```

        Parameters
        ----------
        id : DesignModelConfigId
            The design model config ID (format ``DMC...``).

        Returns
        -------
        DesignModelConfig
            The published design model config.

        Raises
        ------
        AlbertClientError
            The config has blocking violations (they are listed) or is already published.
        AlbertHTTPError
            Other failures.
        """
        response = self.session.post(f"{self.base_path}/{id}/publication")
        return DesignModelConfig(**response.json())

    @validate_call
    def fork(
        self, *, id: DesignModelConfigId, parent_id: ProjectId | None = None
    ) -> DesignModelConfig:
        """Fork a published design model config into a new editable draft.

        The new draft remembers which published config it came from
        (``forked_from_id``). Forking a draft conflicts; only published configs can be
        forked.

        !!! example
            ```python
            draft = client.design_model_configs.fork(id="DMC123")
            draft.state
            # <DesignModelConfigState.DRAFT: 'draft'>
            ```

        Parameters
        ----------
        id : DesignModelConfigId
            The published design model config ID (format ``DMC...``).
        parent_id : ProjectId, optional
            Target project (format ``PRO...``) for the fork. Omit to keep the source's
            project.

        Returns
        -------
        DesignModelConfig
            The new draft design model config.
        """
        body = DesignModelConfigForkRequest(parent_id=parent_id).model_dump(
            by_alias=True, mode="json", exclude_none=True
        )
        response = self.session.post(f"{self.base_path}/{id}/forks", json=body)
        return DesignModelConfig(**response.json())

    @validate_call
    def get_references(
        self,
        *,
        id: DesignModelConfigId,
        key: str | None = None,
        component: str | None = None,
    ) -> DesignModelConfigReferences:
        """Get what references an ID in a design model config (what uses it).

        Powers safe removal: check whether anything still uses the ID before removing it
        with
        [`apply`][albert.collections.design_model_configs.DesignModelConfigCollection.apply].
        Check ``present`` before treating an empty ``references`` as unused: it is False
        for a typo or an ID that is not in the design model config. ``defined_at`` says
        where the ID itself lives. If you already hold the current design model config,
        read its ``component_index`` instead.

        !!! example
            ```python
            refs = client.design_model_configs.get_references(id="DMC123", key="INV004")
            refs.present, refs.defined_at, refs.references
            ```

        !!! example
            ```python
            refs = client.design_model_configs.get_references(id="DMC123", key="TAG001")
            ```

        !!! example
            ```python
            refs = client.design_model_configs.get_references(
                id="DMC123", key="DAT01#PRM07#UNI12"
            )
            ```

        Parameters
        ----------
        id : DesignModelConfigId
            The design model config ID (format ``DMC...``).
        key : str, optional
            Any ID in the design model config: an ingredient (``INV...``), a tag
            (``TAG...``), a parameter key (``DAT01#PRM07#UNI12``), a local label
            (``local:...``), an extra feature key (``MDF...``) or a target ID
            (``TAR...``). Non-empty, without ``/``. Pass exactly one of ``key`` and
            ``component``.
        component : str, optional
            Deprecated, use ``key``. Component path, ``<collection>/<key>``. A key that
            is not in that collection is reported as not found.

        Returns
        -------
        DesignModelConfigReferences
            The key, whether it is present, where it is defined and what references it.
        """
        params = references_params(key=key, component=component)
        response = self.session.get(f"{self.base_path}/{id}/references", params=params)
        return DesignModelConfigReferences(**response.json())

    @validate_call
    def delete(self, *, id: DesignModelConfigId) -> None:
        """Delete a design model config by its ID.

        A published config that a design run still references cannot be deleted.

        !!! example
            ```python
            client.design_model_configs.delete(id="DMC123")
            ```

        Parameters
        ----------
        id : DesignModelConfigId
            The design model config ID (format ``DMC...``).

        Returns
        -------
        None
        """
        self.session.delete(f"{self.base_path}/{id}")

    @staticmethod
    def _list_params(
        *, parent_id: ProjectId, state: DesignModelConfigState | None
    ) -> dict[str, str]:
        """The list query: the project, plus the state when one is given."""
        params = {"parentId": parent_id}
        if state is not None:
            params["state"] = state
        return params

    @staticmethod
    def _operations_body(
        *,
        operations: list[DesignModelConfigOperation],
        validate: bool,
        resolve: bool,
        preview_rows: PreviewCount | None,
        preview_max_columns: PreviewCount | None,
        dry_run: bool,
        smart_dataset_id: SmartDatasetId | None,
    ) -> dict[str, Any]:
        """The ``apply`` request body.

        Serialized with ``exclude_unset``, as design spaces' ``apply`` is: what the caller set
        is sent, nulls included, so an operation can clear a field with ``value=None`` and a
        preview count of ``"all"`` is sent as a null. A preview is sent only when a count is
        given, and the dataset only when one is given.
        """
        options: dict[str, Any] = {"validate_": validate, "resolve": resolve, "dry_run": dry_run}
        counts = {"num_rows": preview_rows, "max_columns": preview_max_columns}
        if any(v is not None for v in counts.values()):
            options["preview"] = DesignModelConfigPreviewRequest(
                **{k: None if v == "all" else v for k, v in counts.items() if v is not None}
            )
        if smart_dataset_id is not None:
            options["smart_dataset_id"] = smart_dataset_id
        return DesignModelConfigOperationsRequest(operations=operations, **options).model_dump(
            by_alias=True, mode="json", exclude_unset=True
        )

    @staticmethod
    def _feature_values_params(
        *,
        smart_dataset_id: SmartDatasetId,
        num_rows: PreviewCount | None,
        max_columns: PreviewCount | None,
    ) -> dict[str, str | int]:
        """The feature-values query: the dataset, plus the counts that were given."""
        params = {
            "smartDatasetId": smart_dataset_id,
            "numRows": num_rows,
            "maxColumns": max_columns,
        }
        return {k: v for k, v in params.items() if v is not None}
