from collections.abc import Iterator

from pydantic import validate_call

from albert.collections.base import BaseCollection
from albert.core.pagination import LastKeyCursorPaginator, PaginationMode
from albert.core.session import AlbertSession
from albert.core.shared.identifiers import (
    DesignModelConfigId,
    DesignModelEvaluationId,
    ProjectId,
    SmartDatasetId,
)
from albert.resources.chats import ChatSessionRef
from albert.resources.design_model_evaluations import (
    CreateDesignModelEvaluationRequest,
    DesignModelEvaluation,
    DesignModelEvaluationNames,
    DesignModelEvaluationPredictions,
    DesignModelEvaluationSettings,
)


class DesignModelEvaluationCollection(BaseCollection):
    """Manage Design Model Evaluations in the Albert platform (🧪 Beta).

    A design model evaluation measures one published design model config against one
    Smart Dataset: cross-validation metrics, held-out predictions and feature
    importances, so a model's quality can be judged before it is trusted as a
    surrogate. An evaluation runs asynchronously; poll
    [`get_by_id`][albert.collections.design_model_evaluations.DesignModelEvaluationCollection.get_by_id]
    until its ``state`` is ``complete``.

    This collection is accessed as ``client.design_model_evaluations``.

    !!! warning "Beta Feature!"
        Please do not use in production or without explicit guidance from Albert. You might otherwise have a bad experience.
        This feature currently falls outside of the Albert support contract, but we'd love your feedback!

    !!! example
        ```python
        from albert import Albert

        client = Albert()
        evaluation = client.design_model_evaluations.create(
            model_config_id="DMC123",
            smart_dataset_id="SDT123",
        )
        evaluation.state
        # <DesignModelEvaluationState.QUEUED: 'queued'>
        ```

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for design-model-evaluation requests.

    Methods
    -------
    create(model_config_id, smart_dataset_id, parent_id=None, name=None, settings=None, session=None) -> DesignModelEvaluation
        Evaluate a published design model config against a Smart Dataset.
    get_by_id(id) -> DesignModelEvaluation
        Get a single design model evaluation by its ID.
    get_all(parent_id, model_config_id=None, smart_dataset_id=None, max_items=None) -> Iterator[DesignModelEvaluation]
        Get all design model evaluations in a project.
    get_predictions(id) -> DesignModelEvaluationPredictions
        Get an evaluation's held-out predictions.
    get_names(id) -> DesignModelEvaluationNames
        Get the display names of every platform id an evaluation mentions.
    update(design_model_evaluation) -> DesignModelEvaluation
        Update the name or description of a design model evaluation.
    """

    _api_version = "v4"
    _updatable_attributes = {"name", "description"}
    _non_deletable_attributes = {"name"}

    def __init__(self, *, session: AlbertSession):
        super().__init__(session=session)
        self.base_path = (
            f"/api/{DesignModelEvaluationCollection._api_version}/design/model-evaluations"
        )

    @validate_call
    def create(
        self,
        *,
        model_config_id: DesignModelConfigId,
        smart_dataset_id: SmartDatasetId,
        parent_id: ProjectId | None = None,
        name: str | None = None,
        settings: DesignModelEvaluationSettings | None = None,
        session: ChatSessionRef | None = None,
    ) -> DesignModelEvaluation:
        """Evaluate a published design model config against a Smart Dataset.

        Scores how well the config's model predicts the dataset's targets:
        cross-validation metrics, per-feature importances and held-out predictions.
        Use this to judge whether a model has enough signal to trust as a surrogate.

        The evaluation runs asynchronously. Poll the returned record with
        [`get_by_id`][albert.collections.design_model_evaluations.DesignModelEvaluationCollection.get_by_id]
        until its ``state`` is ``complete``, then read its ``results`` and
        [`get_predictions`][albert.collections.design_model_evaluations.DesignModelEvaluationCollection.get_predictions].

        Creating the same evaluation again (same config, dataset and settings) returns
        the existing record instead of running it again, so the record can already be
        ``running`` or ``complete``.

        !!! example
            ```python
            evaluation = client.design_model_evaluations.create(
                model_config_id="DMC123",
                smart_dataset_id="SDT123",
                name="Hardness, v2 features",
            )
            ```

        Parameters
        ----------
        model_config_id : DesignModelConfigId
            The published design model config (format ``DMC...``) to evaluate. A draft
            config is rejected.
        smart_dataset_id : SmartDatasetId
            The Smart Dataset (format ``SDT...``) to evaluate against.
        parent_id : ProjectId, optional
            The project (format ``PRO...``) that owns the evaluation and controls
            access to it. Defaults to the dataset's project.
        name : str, optional
            Display name of the evaluation. A name is generated when ``None``.
        settings : DesignModelEvaluationSettings, optional
            Evaluation sizing: cross-validation folds and replicates, the metrics
            computed per target data type, and permutation-importance repeats. See
            [`DesignModelEvaluationSettings`][albert.resources.design_model_evaluations.DesignModelEvaluationSettings].
            Omitted knobs take the platform defaults.
        session : ChatSessionRef, optional
            Chat session to notify when the evaluation reaches a terminal state. See
            [`ChatSessionRef`][albert.resources.chats.ChatSessionRef]. Omit for no
            notification.

        Returns
        -------
        DesignModelEvaluation
            The evaluation. A new evaluation starts ``queued``; repeating an identical
            create returns the existing record in the state it has reached.

        Raises
        ------
        AlbertClientError
            The evaluation was rejected, for example the config is a draft, the
            dataset is not ready, or a setting is out of range.
        AlbertHTTPError
            Other failures.
        """
        body = CreateDesignModelEvaluationRequest(
            model_config_id=model_config_id,
            smart_dataset_id=smart_dataset_id,
            parent_id=parent_id,
            name=name,
            settings=settings,
            session=session,
        ).model_dump(by_alias=True, mode="json", exclude_none=True)
        response = self.session.post(self.base_path, json=body)
        return DesignModelEvaluation(**response.json())

    @validate_call
    def get_by_id(self, *, id: DesignModelEvaluationId) -> DesignModelEvaluation:
        """Get a single design model evaluation by its ID.

        !!! example
            ```python
            evaluation = client.design_model_evaluations.get_by_id(id="DME123")
            evaluation.state
            # <DesignModelEvaluationState.COMPLETE: 'complete'>
            ```

        Parameters
        ----------
        id : DesignModelEvaluationId
            The design model evaluation ID (format ``DME...``).

        Returns
        -------
        DesignModelEvaluation
            The fully populated design model evaluation.
        """
        response = self.session.get(f"{self.base_path}/{id}")
        return DesignModelEvaluation(**response.json())

    @validate_call
    def get_all(
        self,
        *,
        parent_id: ProjectId,
        model_config_id: DesignModelConfigId | None = None,
        smart_dataset_id: SmartDatasetId | None = None,
        max_items: int | None = None,
    ) -> Iterator[DesignModelEvaluation]:
        """Get all design model evaluations in a project.

        Results are returned as a lazily paginated iterator.

        !!! example
            ```python
            for evaluation in client.design_model_evaluations.get_all(parent_id="PRO123"):
                print(evaluation.id, evaluation.name, evaluation.state)
            ```

        Parameters
        ----------
        parent_id : ProjectId
            The project (format ``PRO...``) whose evaluations to list.
        model_config_id : DesignModelConfigId, optional
            Limit to evaluations of this design model config (format ``DMC...``).
        smart_dataset_id : SmartDatasetId, optional
            Limit to evaluations against this Smart Dataset (format ``SDT...``).
        max_items : int, optional
            Stop after this many evaluations.

        Returns
        -------
        Iterator[DesignModelEvaluation]
            A lazily paginated iterator over the project's design model evaluations.
        """
        return LastKeyCursorPaginator(
            mode=PaginationMode.KEY,
            path=self.base_path,
            session=self.session,
            params=self._list_params(
                parent_id=parent_id,
                model_config_id=model_config_id,
                smart_dataset_id=smart_dataset_id,
            ),
            max_items=max_items,
            deserialize=lambda items: [DesignModelEvaluation(**item) for item in items],
        )

    @validate_call
    def get_predictions(self, *, id: DesignModelEvaluationId) -> DesignModelEvaluationPredictions:
        """Get an evaluation's held-out predictions.

        One row per held-out prediction, for drawing predicted-vs-actual comparisons.
        Numeric rows carry ``uncertainty``; categorical rows carry ``probability``.
        Available once the evaluation's ``state`` is ``complete``.

        !!! example
            ```python
            predictions = client.design_model_evaluations.get_predictions(id="DME123")
            for target in predictions.targets:
                print(target.target_id, len(target.rows))
            ```

        Parameters
        ----------
        id : DesignModelEvaluationId
            The design model evaluation ID (format ``DME...``).

        Returns
        -------
        DesignModelEvaluationPredictions
            The held-out predictions, one entry per target.
        """
        response = self.session.get(f"{self.base_path}/{id}/predictions")
        return DesignModelEvaluationPredictions(**response.json())

    @validate_call
    def get_names(self, *, id: DesignModelEvaluationId) -> DesignModelEvaluationNames:
        """Get the display names of every platform id an evaluation mentions.

        The display name of each ingredient, tag, local label, parameter part and
        target the record references, keyed by id. Resolved on every read, so a rename
        shows on the next read. Use this to present results in words a user recognizes
        instead of raw platform ids.

        !!! example
            ```python
            names = client.design_model_evaluations.get_names(id="DME123")
            names.names["TAR9"]
            # 'Shore A hardness'
            ```

        Parameters
        ----------
        id : DesignModelEvaluationId
            The design model evaluation ID (format ``DME...``).

        Returns
        -------
        DesignModelEvaluationNames
            The display name of every platform id the evaluation mentions, keyed by id.
        """
        response = self.session.get(f"{self.base_path}/{id}/names")
        return DesignModelEvaluationNames(**response.json())

    @validate_call
    def update(self, *, design_model_evaluation: DesignModelEvaluation) -> DesignModelEvaluation:
        """Update the name or description of a design model evaluation.

        Retrieve the evaluation with
        [`get_by_id`][albert.collections.design_model_evaluations.DesignModelEvaluationCollection.get_by_id],
        modify ``name`` and/or ``description``, then pass it here. Only changed fields
        are applied. This works in every state.

        !!! example
            ```python
            evaluation = client.design_model_evaluations.get_by_id(id="DME123")
            evaluation.name = "Hardness, v2 features, rev B"
            updated = client.design_model_evaluations.update(design_model_evaluation=evaluation)
            ```

        Parameters
        ----------
        design_model_evaluation : DesignModelEvaluation
            The evaluation carrying the desired changes. Its ``id`` identifies which
            evaluation to update.

        Returns
        -------
        DesignModelEvaluation
            The updated design model evaluation.

        Notes
        -----
        The following fields can be updated: ``name``, ``description``.
        """
        existing = self.get_by_id(id=design_model_evaluation.id)
        patch_payload = self._generate_patch_payload(
            existing=existing, updated=design_model_evaluation
        ).model_dump(mode="json", by_alias=True)
        if not patch_payload["data"]:
            return existing
        response = self.session.patch(
            f"{self.base_path}/{design_model_evaluation.id}", json=patch_payload
        )
        return DesignModelEvaluation(**response.json())

    @staticmethod
    def _list_params(
        *,
        parent_id: ProjectId,
        model_config_id: DesignModelConfigId | None,
        smart_dataset_id: SmartDatasetId | None,
    ) -> dict[str, str]:
        """The list query: the project, plus the optional filters when given."""
        params = {"parentId": parent_id}
        if model_config_id is not None:
            params["modelConfigId"] = model_config_id
        if smart_dataset_id is not None:
            params["smartDatasetId"] = smart_dataset_id
        return params
