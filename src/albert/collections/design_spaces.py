from collections.abc import Iterator

from pydantic import validate_call

from albert.collections.base import BaseCollection
from albert.core.pagination import LastKeyCursorPaginator, PaginationMode
from albert.core.session import AlbertSession
from albert.core.shared.identifiers import DesignSpaceId, ProjectId, SmartDatasetId
from albert.resources.design_spaces import (
    CreateDesignSpaceRequest,
    DesignSpace,
    DesignSpaceApplyResponse,
    DesignSpaceCreated,
    DesignSpaceDescriptions,
    DesignSpaceForkRequest,
    DesignSpaceInventory,
    DesignSpaceOperation,
    DesignSpaceOperationsRequest,
    DesignSpacePreviewRequest,
    DesignSpaceReferences,
    DesignSpaceSample,
    DesignSpaceSampleRequest,
    DesignSpaceState,
    DesignSpaceValidationRequest,
    DesignSpaceValidationResponse,
)
from albert.utils.design_references import references_params


class DesignSpaceCollection(BaseCollection):
    """Manage Design Spaces in the Albert platform (🧪 Beta).

    A design space is the bounded envelope (also called the search space) that a design
    run samples formulations from: which ingredients may or must appear, the fraction
    bounds on each, the allowed values of parameters, and how many ingredients one
    formulation may carry.

    A space is created as a draft, edited with builder operations, checked for
    feasibility, and published. A published space is frozen; editing one means forking
    it into a new draft.

    This collection is accessed as ``client.design_spaces``.

    !!! warning "Beta Feature!"
        Please do not use in production or without explicit guidance from Albert. You might otherwise have a bad experience.
        This feature currently falls outside of the Albert support contract, but we'd love your feedback!

    !!! example
        ```python
        from albert import Albert

        client = Albert()
        space = client.design_spaces.create(
            name="Low-VOC clearcoat envelope",
            parent_id="PRO123",
        )
        space.state
        # <DesignSpaceState.DRAFT: 'draft'>
        ```

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for design-space requests.

    Methods
    -------
    create(name, parent_id, description=None, smart_dataset_id=None) -> DesignSpaceCreated
        Create a draft design space, empty or seeded from a smart dataset.
    get_by_id(id) -> DesignSpace
        Get a single design space by its ID.
    get_all(parent_id, state=None, max_items=None) -> Iterator[DesignSpace]
        Get all design spaces in a project.
    update(design_space) -> DesignSpace
        Update the name or description of a draft design space.
    apply(id, operations, validate=False, preview=None, dry_run=False) -> DesignSpaceApplyResponse
        Apply builder operations to a draft design space.
    check_feasibility(id, smart_dataset_id=None, design_model_config_id=None) -> DesignSpaceValidationResponse
        Check whether a design space can produce valid formulations.
    get_sample(id, num_samples=10) -> DesignSpaceSample
        Get a sample of the formulations a design space would produce.
    publish(id) -> DesignSpace
        Publish a draft design space, freezing it for use by design runs.
    fork(id, parent_id=None) -> DesignSpace
        Fork a published design space into a new editable draft.
    get_references(id, key, component) -> DesignSpaceReferences
        Get what references a component of a design space.
    get_descriptions(id) -> DesignSpaceDescriptions
        Get the plain-language constraint descriptions and the display names of a design space.
    get_inventory(id) -> DesignSpaceInventory
        Get the effective inventory of a design space: its groups, properties and prices.
    delete(id) -> None
        Delete a design space by its ID.
    """

    _api_version = "v4"
    _updatable_attributes = {"name", "description"}
    _non_deletable_attributes = {"name"}

    def __init__(self, *, session: AlbertSession):
        super().__init__(session=session)
        self.base_path = f"/api/{DesignSpaceCollection._api_version}/design/spaces"

    @validate_call
    def create(
        self,
        *,
        name: str,
        parent_id: ProjectId,
        description: str | None = None,
        smart_dataset_id: SmartDatasetId | None = None,
    ) -> DesignSpaceCreated:
        """Create a draft design space.

        A design space (also called an envelope or search space) bounds what a design
        run may propose: the ingredients and their fraction bounds, the allowed
        parameter values, and the ingredient-count bounds.

        Pass ``smart_dataset_id`` to pre-populate the draft from a smart dataset's
        observed dimensions; omit it to start empty and add dimensions with
        [`apply`][albert.collections.design_spaces.DesignSpaceCollection.apply].

        !!! example
            ```python
            space = client.design_spaces.create(
                name="Low-VOC clearcoat envelope",
                parent_id="PRO123",
                description="Regulatory envelope for the 2027 EU clearcoat line.",
            )
            ```

        Parameters
        ----------
        name : str
            Display name of the design space.
        parent_id : ProjectId
            The project (format ``PRO...``) that owns the space and controls access to it.
        description : str, optional
            Free-text description of the space's intent.
        smart_dataset_id : SmartDatasetId, optional
            Smart dataset (format ``SDT...``) whose contents seed the first draft. Omit
            for an empty draft. The dataset must be ready: one that is still building or
            failed is rejected, and one that does not exist is not found.

        Returns
        -------
        DesignSpaceCreated
            The created draft design space. Its ``warnings`` list each dataset variable
            that could not become a dimension (``variable_not_derived``) and why.
        """
        body = CreateDesignSpaceRequest(
            name=name,
            parent_id=parent_id,
            description=description,
            smart_dataset_id=smart_dataset_id,
        ).model_dump(by_alias=True, mode="json", exclude_none=True)
        response = self.session.post(self.base_path, json=body)
        return DesignSpaceCreated(**response.json())

    @validate_call
    def get_by_id(self, *, id: DesignSpaceId) -> DesignSpace:
        """Get a single design space by its ID.

        !!! example
            ```python
            space = client.design_spaces.get_by_id(id="DSP123")
            space.name
            # 'Low-VOC clearcoat envelope'
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The design space ID (format ``DSP...``).

        Returns
        -------
        DesignSpace
            The fully populated design space.
        """
        response = self.session.get(f"{self.base_path}/{id}")
        return DesignSpace(**response.json())

    @validate_call
    def get_all(
        self,
        *,
        parent_id: ProjectId,
        state: DesignSpaceState | None = None,
        max_items: int | None = None,
    ) -> Iterator[DesignSpace]:
        """Get all design spaces in a project.

        Results are returned as a lazily paginated iterator.

        !!! example
            ```python
            for space in client.design_spaces.get_all(parent_id="PRO123"):
                print(space.id, space.name, space.state)
            ```

        Parameters
        ----------
        parent_id : ProjectId
            The project (format ``PRO...``) whose spaces to list.
        state : DesignSpaceState, optional
            Limit to drafts or to published spaces.
        max_items : int, optional
            Stop after this many spaces.

        Returns
        -------
        Iterator[DesignSpace]
            A lazily paginated iterator over the project's design spaces.
        """
        params = {"parentId": parent_id}
        if state is not None:
            params["state"] = state
        return LastKeyCursorPaginator(
            mode=PaginationMode.KEY,
            path=self.base_path,
            session=self.session,
            params=params,
            max_items=max_items,
            deserialize=lambda items: [DesignSpace(**item) for item in items],
        )

    @validate_call
    def update(self, *, design_space: DesignSpace) -> DesignSpace:
        """Update the name or description of a draft design space.

        Retrieve the space with
        [`get_by_id`][albert.collections.design_spaces.DesignSpaceCollection.get_by_id],
        modify ``name`` and/or ``description``, then pass it here. Only changed fields
        are applied.

        A published space is frozen and cannot be updated;
        [`fork`][albert.collections.design_spaces.DesignSpaceCollection.fork] it into a
        new draft instead.

        !!! example
            ```python
            space = client.design_spaces.get_by_id(id="DSP123")
            space.description = "Regulatory envelope for the 2027 EU clearcoat line, rev B"
            updated = client.design_spaces.update(design_space=space)
            ```

        Parameters
        ----------
        design_space : DesignSpace
            The design space carrying the desired changes. Its ``id`` identifies which
            space to update.

        Returns
        -------
        DesignSpace
            The updated design space.

        Notes
        -----
        The following fields can be updated: ``name``, ``description``.
        """
        existing = self.get_by_id(id=design_space.id)
        patch_payload = self._generate_patch_payload(
            existing=existing, updated=design_space
        ).model_dump(mode="json", by_alias=True)
        if not patch_payload["data"]:
            return existing
        response = self.session.patch(f"{self.base_path}/{design_space.id}", json=patch_payload)
        return DesignSpace(**response.json())

    @validate_call
    def apply(
        self,
        *,
        id: DesignSpaceId,
        operations: list[DesignSpaceOperation],
        validate: bool = False,
        preview: int | None = None,
        dry_run: bool = False,
        version: int | None = None,
    ) -> DesignSpaceApplyResponse:
        """Apply builder operations to a draft design space.

        Operations apply atomically and in the order given; if one cannot apply (for
        example an unknown reference or an invalid constraint) nothing is applied. The
        seven operations:

        - [`SetIngredientOperation`][albert.resources.design_spaces.SetIngredientOperation]:
          upsert an ingredient. Its value carries the three-way action (must include,
          may include, or exclude) and the ingredient's fraction bounds.
        - [`SetParameterOperation`][albert.resources.design_spaces.SetParameterOperation]:
          upsert a parameter with its allowed values.
        - [`SetCountBoundsOperation`][albert.resources.design_spaces.SetCountBoundsOperation]:
          set or clear the ingredient-count bounds.
        - [`RemoveComponentOperation`][albert.resources.design_spaces.RemoveComponentOperation]:
          remove an ingredient, parameter, label or constraint by its path.
        - [`UpdateComponentOperation`][albert.resources.design_spaces.UpdateComponentOperation]:
          change one field of a component in place.
        - [`SetLabelOperation`][albert.resources.design_spaces.SetLabelOperation]:
          define or replace a local label (a named group of ingredients, keyed
          ``local:...``). Every member must be an existing inventory item.
        - [`SetConstraintOperation`][albert.resources.design_spaces.SetConstraintOperation]:
          create a constraint (label, ratio, property, property ratio, price, or weighted
          sum), or replace one by its key. A new constraint's key (``CONLB001``,
          ``CONRT001``, ...) is in the result's ``design_space.constraints``. A kind of
          operand the service does not support yet is refused (``unsupported_operand``),
          and a second constraint on the same thing is applied with a
          ``duplicate_constraint_subject`` warning.

        Ingredient bounds are checked as they are applied: ``min`` greater than ``max``
        is rejected for any action, and ``mustInclude`` with a ``max`` of 0 is rejected.
        Changing ``min`` or ``max`` of an excluded ingredient with an
        ``UpdateComponentOperation`` is also rejected; change its action first. Both
        changes can be applied together, since operations apply in order.

        !!! example
            ```python
            from albert.resources.design_spaces import IngredientEntry, SetIngredientOperation

            result = client.design_spaces.apply(
                id="DSP123",
                operations=[
                    SetIngredientOperation(
                        key="INV004",
                        value=IngredientEntry(action="mayInclude", min=0.0, max=0.03),
                    )
                ],
                validate=True,
            )
            result.validation.valid
            # True
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The design space ID (format ``DSP...``).
        operations : list[DesignSpaceOperation]
            The operations to apply, in order.
        validate : bool, optional
            Fold a feasibility check into the result. An infeasible outcome is a normal
            result with ``validation.valid == False``, not an exception.
        preview : int, optional
            Fold a sample preview of this many formulations (1 to 25) into the result.
        dry_run : bool, optional
            Compute the would-be result without saving it.
        version : int, optional
            The ``version`` of the design space as you last read it. When given, the
            operations apply only if the space is still at that version; if it has
            changed since, a ``ConflictError`` is raised and nothing is applied. Read the
            space again and retry. Leave it out to apply regardless of other edits.

        Returns
        -------
        DesignSpaceApplyResponse
            The resulting design space, any non-blocking findings, and the feasibility
            check and sample preview when asked for.

        Raises
        ------
        ConflictError
            The space is published, or ``version`` is given and the space has changed
            since that version.
        AlbertClientError
            An operation could not apply (unknown reference, invalid constraint, or
            invalid ingredient bounds).
        AlbertHTTPError
            Other failures.
        """
        # An unset version must stay unset: a null would be read as a stale version.
        version_arg = {} if version is None else {"version": version}
        body = DesignSpaceOperationsRequest(
            operations=operations,
            validate_=validate,
            preview=(
                DesignSpacePreviewRequest(num_samples=preview) if preview is not None else None
            ),
            dry_run=dry_run,
            **version_arg,
        ).model_dump(
            by_alias=True,
            mode="json",
            # setCountBounds clears a bound with an explicit None, so unset fields
            # (leave unchanged) must be dropped while explicit Nones survive.
            exclude_unset=True,
        )
        response = self.session.post(f"{self.base_path}/{id}/operations", json=body)
        return DesignSpaceApplyResponse(**response.json())

    @validate_call
    def check_feasibility(
        self,
        *,
        id: DesignSpaceId,
        smart_dataset_id: SmartDatasetId | None = None,
        design_model_config_id: str | None = None,
    ) -> DesignSpaceValidationResponse:
        """Check whether a design space can produce valid formulations.

        Feasibility needs no dataset. ``smart_dataset_id`` and ``design_model_config_id``
        are accepted for checking the space against that context, but that check is not
        applied yet: today the result reflects the space's own feasibility only.
        ``valid=False`` with populated ``violations`` is a normal result, not an
        exception. A solver timeout is reported as the ``feasibility_indeterminate``
        violation, meaning the answer is unknown rather than infeasible.

        !!! example
            ```python
            result = client.design_spaces.check_feasibility(id="DSP123")
            if not result.valid:
                for violation in result.violations:
                    print(violation.code, violation.message)
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The design space ID (format ``DSP...``).
        smart_dataset_id : SmartDatasetId, optional
            Smart dataset (format ``SDT...``) to check the space against. Accepted, but
            not applied yet.
        design_model_config_id : str, optional
            Design model config to check the space against. Accepted, but not applied
            yet.

        Returns
        -------
        DesignSpaceValidationResponse
            The feasibility result with ``valid`` and ``violations``.
        """
        body = DesignSpaceValidationRequest(
            smart_dataset_id=smart_dataset_id,
            design_model_config_id=design_model_config_id,
        ).model_dump(by_alias=True, mode="json", exclude_none=True)
        response = self.session.post(f"{self.base_path}/{id}/validation", json=body)
        return DesignSpaceValidationResponse(**response.json())

    @validate_call
    def get_sample(
        self,
        *,
        id: DesignSpaceId,
        num_samples: int = 10,
    ) -> DesignSpaceSample:
        """Get a sample of the formulations a design space would produce.

        A quick look at the envelope (search space), for inspecting what the bounds
        allow before committing a design run to them. The space is checked for
        feasibility before any formulation is drawn, so the call can take up to about a
        minute for a hard space.

        !!! example
            ```python
            sample = client.design_spaces.get_sample(id="DSP123", num_samples=5)
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The design space ID (format ``DSP...``).
        num_samples : int, optional
            Number of formulations to draw (1 to 25, default 10).

        Returns
        -------
        DesignSpaceSample
            The drawn sample.

        Raises
        ------
        AlbertClientError
            The space is not valid (infeasible, or its feasibility could not be
            determined in time); the violations are listed.
        AlbertHTTPError
            Other failures.
        """
        body = DesignSpaceSampleRequest(num_samples=num_samples).model_dump(
            by_alias=True, mode="json", exclude_none=True
        )
        response = self.session.post(f"{self.base_path}/{id}/samples", json=body)
        return DesignSpaceSample(**response.json())

    @validate_call
    def publish(self, *, id: DesignSpaceId) -> DesignSpace:
        """Publish a draft design space, freezing it for use by design runs.

        The space is validated first: an infeasible space cannot be published, and an
        already-published space conflicts. Published spaces are immutable; to change
        one, [`fork`][albert.collections.design_spaces.DesignSpaceCollection.fork] it
        into a new draft.

        !!! example
            ```python
            published = client.design_spaces.publish(id="DSP123")
            published.state
            # <DesignSpaceState.PUBLISHED: 'published'>
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The design space ID (format ``DSP...``).

        Returns
        -------
        DesignSpace
            The published design space.

        Raises
        ------
        AlbertClientError
            The space is infeasible (the blocking violations are listed) or already
            published.
        AlbertHTTPError
            Other failures.
        """
        response = self.session.post(f"{self.base_path}/{id}/publication")
        return DesignSpace(**response.json())

    @validate_call
    def fork(self, *, id: DesignSpaceId, parent_id: ProjectId | None = None) -> DesignSpace:
        """Fork a published design space into a new editable draft.

        The new draft remembers which published space it came from
        (``forked_from_id``). Forking a draft conflicts; only published spaces can be
        forked.

        !!! example
            ```python
            draft = client.design_spaces.fork(id="DSP123")
            draft.state
            # <DesignSpaceState.DRAFT: 'draft'>
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The published design space ID (format ``DSP...``).
        parent_id : ProjectId, optional
            Target project (format ``PRO...``) for the fork. Omit to keep the source's
            project.

        Returns
        -------
        DesignSpace
            The new draft design space.
        """
        body = DesignSpaceForkRequest(parent_id=parent_id).model_dump(
            by_alias=True, mode="json", exclude_none=True
        )
        response = self.session.post(f"{self.base_path}/{id}/forks", json=body)
        return DesignSpace(**response.json())

    @validate_call
    def get_references(
        self,
        *,
        id: DesignSpaceId,
        key: str | None = None,
        component: str | None = None,
    ) -> DesignSpaceReferences:
        """Get what references an ID in a design space (what uses it).

        Powers safe removal: check whether anything still uses the ID before removing it
        with [`apply`][albert.collections.design_spaces.DesignSpaceCollection.apply].
        Check ``present`` before treating an empty ``references`` as unused: it is False
        for a typo or an ID that is not in the design space. ``defined_at`` says where the
        ID itself lives. If you already hold the current design space, read its
        ``component_index`` instead; this method is for when you have only the ID or your
        copy may be out of date.

        !!! example
            ```python
            refs = client.design_spaces.get_references(id="DSP123", key="INV004")
            refs.present, refs.defined_at, refs.references
            ```

        !!! example
            ```python
            refs = client.design_spaces.get_references(id="DSP123", key="TAG001")
            ```

        !!! example
            ```python
            refs = client.design_spaces.get_references(id="DSP123", key="DAT01#PRM07#UNI12")
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The design space ID (format ``DSP...``).
        key : str, optional
            Any ID in the design space: an ingredient (``INV...``), a tag (``TAG...``),
            a parameter key (``DAT01#PRM07#UNI12``), a local label (``local:...``) or a
            constraint key (``CON...``). Non-empty, without ``/``. Pass exactly one of
            ``key`` and ``component``.
        component : str, optional
            Deprecated, use ``key``. Component path, ``<collection>/<key>``. A key that
            is not in that collection is reported as not found.

        Returns
        -------
        DesignSpaceReferences
            The key, whether it is present, where it is defined and what references it.
        """
        params = references_params(key=key, component=component)
        response = self.session.get(f"{self.base_path}/{id}/references", params=params)
        return DesignSpaceReferences(**response.json())

    @validate_call
    def get_descriptions(self, *, id: DesignSpaceId) -> DesignSpaceDescriptions:
        """Get the plain-language constraint descriptions and display names of a design space.

        Read this when opening a space to find the constraint a user means by matching
        their words against ``descriptions`` (after substituting ``names``): constraint
        keys are generated, so nobody says them.
        [`apply`][albert.collections.design_spaces.DesignSpaceCollection.apply],
        [`check_feasibility`][albert.collections.design_spaces.DesignSpaceCollection.check_feasibility]
        and [`get_sample`][albert.collections.design_spaces.DesignSpaceCollection.get_sample]
        return the same two fields.

        !!! example
            ```python
            described = client.design_spaces.get_descriptions(id="DSP123")
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The design space ID (format ``DSP...``).

        Returns
        -------
        DesignSpaceDescriptions
            One sentence per constraint, keyed by component path, and the display name
            of every platform id the space references.
        """
        response = self.session.get(f"{self.base_path}/{id}/descriptions")
        return DesignSpaceDescriptions(**response.json())

    @validate_call
    def get_inventory(self, *, id: DesignSpaceId) -> DesignSpaceInventory:
        """Get the effective inventory of a design space.

        The inventory is what a rule can reference: the space's groups (the platform
        tags its ingredients carry, plus its local labels) with their member
        ingredients, the numeric properties its ingredients carry, and its price
        columns, one per location plus the mean price. Properties and prices carry
        ``coverage``: how many of the space's ingredients have a value. ``names``
        gives the display name of every key.

        !!! example
            ```python
            inventory = client.design_spaces.get_inventory(id="DSP123")
            for group in inventory.groups:
                print(group.key, group.members)
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The design space ID (format ``DSP...``).

        Returns
        -------
        DesignSpaceInventory
            The space's groups, numeric properties and price columns, and the display
            names of their keys.
        """
        response = self.session.get(f"{self.base_path}/{id}/inventory")
        return DesignSpaceInventory(**response.json())

    @validate_call
    def delete(self, *, id: DesignSpaceId) -> None:
        """Delete a design space by its ID.

        A published space that a design run still references cannot be deleted.

        !!! example
            ```python
            client.design_spaces.delete(id="DSP123")
            ```

        Parameters
        ----------
        id : DesignSpaceId
            The design space ID (format ``DSP...``).

        Returns
        -------
        None
        """
        self.session.delete(f"{self.base_path}/{id}")
