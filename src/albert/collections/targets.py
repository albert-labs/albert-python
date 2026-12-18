from pydantic import validate_call

from albert.collections.base import BaseCollection
from albert.core.session import AlbertSession
from albert.core.shared.identifiers import ProjectId, TargetId
from albert.resources.targets import Target

# No documented cap on the targets /ids id[] param; 300 matches the documented
# cap of the peer lots/inventory/workflow collections.
_IDS_CHUNK_SIZE = 300


class TargetCollection(BaseCollection):
    """Manage Targets in the Albert platform (🧪 Beta).

    A Target is a desired value, acceptable range or requirement for a formulation.
    A ``performance`` target ties a data template and data column (the property
    being measured) to a target value constraint
    ([`Criterion`][albert.resources.targets.Criterion], e.g. "greater than or equal
    to 90" or "between 10 and 20"), optionally scoped to a project and to specific
    parameter conditions. A ``calculated`` target (🧪 Beta) sets a constraint on a
    value computed from the formulation. An ``unstructured`` target (🧪 Beta) states
    a requirement in words. Targets let you express what a formulation is aiming
    for and compare results against it.

    Targets are referenced by their Target ID (format ``TAR...``, e.g. ``"TAR1"``).

    This collection is accessed as ``client.targets``.

    !!! warning "Beta Feature!"
        Please do not use in production or without explicit guidance from Albert. You might otherwise have a bad experience.
        This feature currently falls outside of the Albert support contract, but we'd love your feedback!

    !!! example
        ```python
        from albert import Albert
        client = Albert()
        target = client.targets.get_by_id(id="TAR1")
        print(target.name, target.target_value)
        ```

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for target requests.

    Methods
    -------
    create(target) -> Target
        Create a new target.
    get_by_id(id, parent_id=None) -> Target
        Get a single target by its ID.
    get_by_ids(ids) -> list[Target]
        Get many targets by their IDs.
    delete(id) -> None
        Delete a target by its ID.
    """

    _api_version = "v3"

    def __init__(self, *, session: AlbertSession):
        """Initialize a TargetCollection.

        Parameters
        ----------
        session : AlbertSession
            The authenticated Albert session used for API calls.
        """
        super().__init__(session=session)
        self.base_path = f"/api/{TargetCollection._api_version}/targets"

    def create(self, *, target: Target) -> Target:
        """Create a new target.

        Performance, calculated (🧪 Beta) and unstructured (🧪 Beta) targets are
        supported. The calculated and unstructured types, and the ``minimize`` and
        ``maximize`` operators, must be enabled for the tenant. Which fields each
        type needs is described on [`Target`][albert.resources.targets.Target].

        !!! example
            ```python
            from albert.resources.targets import (
                Target,
                TargetType,
                Criterion,
                ComparisonOperator,
            )
            target = client.targets.create(
                target=Target(
                    name="Viscosity spec",
                    type=TargetType.PERFORMANCE,
                    data_template_id="DAT9999999",
                    data_column_id="DAC9999999",
                    target_value=Criterion(operator=ComparisonOperator.GTE, value=90),
                    is_required=True,
                )
            )
            ```

        Parameters
        ----------
        target : Target
            The target to create.

        Returns
        -------
        Target
            The newly created target, including its assigned Target ID.
        """
        response = self.session.post(
            self.base_path,
            json=target.model_dump(by_alias=True, exclude_none=True, mode="json"),
        )
        return Target(**response.json())

    @validate_call
    def get_by_id(self, *, id: TargetId, parent_id: ProjectId | None = None) -> Target:
        """Get a single target by its ID.

        !!! example
            ```python
            target = client.targets.get_by_id(id="TAR1")
            ```

        Parameters
        ----------
        id : TargetId
            The Target ID to retrieve (format ``TAR...``).
        parent_id : ProjectId, optional
            The ID of a parent project to inherit the ACL (access control) policy
            from when the caller does not own the target record. Supply this if a
            plain lookup is denied for permission reasons. The returned target
            never includes ``parent_id`` (it is stored but not returned on reads).

        Returns
        -------
        Target
            The fully populated target.
        """
        url = f"{self.base_path}/{id}"
        params = {"parentId": parent_id} if parent_id is not None else None
        response = self.session.get(url, params=params)
        return Target(**response.json())

    def get_by_ids(self, *, ids: list[TargetId]) -> list[Target]:
        """Get many targets by their IDs.

        Arbitrarily long ID lists are supported.

        !!! example
            ```python
            targets = client.targets.get_by_ids(ids=["TAR1", "TAR2"])
            ```

        Parameters
        ----------
        ids : list[TargetId]
            The Target IDs to retrieve.

        Returns
        -------
        list[Target]
            The matching targets. Targets not found are omitted. Order is not
            guaranteed to match the input list.
        """
        url = f"{self.base_path}/ids"
        batches = [ids[i : i + _IDS_CHUNK_SIZE] for i in range(0, len(ids), _IDS_CHUNK_SIZE)]
        return [
            Target(**item)
            for batch in batches
            for item in self.session.get(url, params={"id": batch}).json().get("Items", [])
        ]

    def delete(self, *, id: TargetId) -> None:
        """Delete a target by its ID.

        !!! example
            ```python
            client.targets.delete(id="TAR1")
            ```

        Parameters
        ----------
        id : TargetId
            The Target ID to delete.

        Returns
        -------
        None
        """
        url = f"{self.base_path}/{id}"
        self.session.delete(url)
