import json
from collections.abc import Iterator
from typing import Any

from pydantic import validate_call

from albert.collections.base import BaseCollection
from albert.collections.lists import ListsCollection
from albert.core.pagination import AlbertPaginator
from albert.core.session import AlbertSession
from albert.core.shared.enums import PaginationMode
from albert.core.shared.models.base import EntityLink
from albert.core.shared.types import _UNSET, MetadataItem, _UnsetType
from albert.resources.substance_v4 import (
    SubstanceV4Create,
    SubstanceV4CreateResult,
    SubstanceV4Info,
    SubstanceV4Metadata,
    SubstanceV4Response,
    SubstanceV4SearchItem,
)

_SEARCH_PAGE_SIZE = 20  # maximum page size accepted by the v4 search endpoint

# The platform accepts at most 9 patch operations per substance metadata write.
_MAX_PATCH_OPERATIONS = 9


class SubstanceV4SearchPaginator(AlbertPaginator):
    """Paginator for substance v4 search using self-managed integer offset pagination."""

    def __init__(
        self,
        *,
        path: str,
        session: AlbertSession,
        params: dict[str, Any] | None = None,
        max_items: int | None = None,
    ):
        params = dict(params or {})
        params["startKey"] = self._offset = int(params.get("startKey", 0))
        params["limit"] = _SEARCH_PAGE_SIZE
        super().__init__(
            path=path,
            mode=PaginationMode.OFFSET,
            session=session,
            deserialize=lambda items: [SubstanceV4SearchItem.model_validate(i) for i in items],
            params=params,
            max_items=max_items,
        )

    def _record_total(self, data: dict[str, Any]) -> None:
        pagination = data.get("pagination") or {}
        raw = pagination.get("total")
        if raw is None:
            return
        try:
            self._total = int(raw)
        except (TypeError, ValueError):
            return

    def _response_items(self, data: dict[str, Any]) -> list:
        return data.get("substances") or []

    def _update_params(self, *, data: dict[str, Any], count: int) -> bool:
        pagination = data.get("pagination") or {}
        last_key = pagination.get("lastKey")
        if last_key is not None:
            self._last_key = str(last_key)

        if count == 0:
            return False

        # Follow the API's pagination.nextKey (offset + limit) instead of
        # self-advancing by the received item count: on under-filled pages
        # count < limit, so offset += count drifts behind nextKey and
        # re-requests the previous page's tail (duplicate items). The API
        # omits nextKey on the final page.
        next_key = pagination.get("nextKey")
        if next_key is None:
            return False

        self._offset = int(next_key)
        self.params["startKey"] = self._offset
        return True


class SubstanceV4Collection(BaseCollection):
    """Manage substances in the Albert platform (🧪 Beta).

    This collection is accessed as ``client.substances_v4``.

    !!! warning "Beta Feature!"
        Please do not use in production or without explicit guidance from Albert. You might otherwise have a bad experience.
        This feature currently falls outside of the Albert support contract, but we'd love your feedback!

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for substance requests.

    Methods
    -------
    get_by_ids(...) -> SubstanceV4Response
        Get substances by CAS IDs, substance IDs, or external IDs.
    get_by_id(...) -> SubstanceV4Info | None
        Get a single substance by CAS ID, substance ID, or external ID.
    search(...) -> Iterator[SubstanceV4SearchItem]
        Search for substances matching the given filters.
    create(substance) -> SubstanceV4CreateResult
        Create a new substance record.
    update_metadata(id, ...) -> None
        Update metadata fields on a substance.
    """

    _api_version = "v4"

    def __init__(self, *, session: AlbertSession):
        """Initialize a SubstanceV4Collection.

        Parameters
        ----------
        session : AlbertSession
            The authenticated Albert session used for API calls.
        """
        super().__init__(session=session)
        self.base_path = f"/api/{SubstanceV4Collection._api_version}/substances"

    # Substance v4 list-type metadata is a special case. The v4 metadata PATCH
    # endpoint expects {"id", "value"} objects and merges/removes list items by
    # `id`, unlike services that accept bare list IDs: a bare string is stored
    # literally on add (corrupting the list field) and is rejected with a 400 on
    # delete. Values are therefore always sent as lists of {"id", "value"}
    # objects, hydrating an omitted value via lists.get_by_id.

    def _list_metadata_value_payload(self, link: EntityLink) -> dict[str, str]:
        """Build a list metadata {"id", "value"} payload, hydrating value when omitted."""
        value = link.name or ListsCollection(session=self.session).get_by_id(id=link.id).name
        return {"id": link.id, "value": value}

    def _metadata_list_patch_value(self, links: list[EntityLink], *, as_list: bool = False) -> Any:
        """Serialize list metadata for PATCH as a list of {"id", "value"} objects."""
        return [self._list_metadata_value_payload(link) for link in links]

    @staticmethod
    def _metadata_patch_batches(operations: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
        """Split patch operations into batches of at most ``_MAX_PATCH_OPERATIONS``."""
        return [
            operations[start : start + _MAX_PATCH_OPERATIONS]
            for start in range(0, len(operations), _MAX_PATCH_OPERATIONS)
        ]

    @validate_call
    def get_by_ids(
        self,
        *,
        cas_ids: list[str] | None = None,
        sub_ids: list[str] | None = None,
        external_ids: list[str] | None = None,
        region: str = "global",
        catch_errors: bool | None = None,
        language: str | None = None,
        classification_type: str | None = None,
    ) -> SubstanceV4Response:
        """Get substances by their identifiers.

        At least one of ``cas_ids``, ``sub_ids``, or ``external_ids`` must be
        provided. ``external_ids`` cannot be combined with ``cas_ids`` or
        ``sub_ids``; the API rejects such requests.

        Parameters
        ----------
        cas_ids : list[str] | None
            CAS numbers to look up.
        sub_ids : list[str] | None
            Substance IDs to look up.
        external_ids : list[str] | None
            External IDs to look up. Cannot be combined with ``cas_ids`` or
            ``sub_ids``.
        region : str, optional
            Region for hazard data. Common values: ``"global"``, ``"EU"``, ``"US"``,
            ``"UK"``. Defaults to ``"global"``.
        catch_errors : bool | None, optional
            When ``False``, substances with incomplete hazard data are still
            returned alongside any per-substance errors. When ``True`` or omitted,
            the request fails if any substance has incomplete hazard data.
            Does not affect whether not-found identifiers are included in the
            results. By default ``None``.
        language : str | None, optional
            BCP-47 language code for name translation (e.g. ``"EN"``, ``"DE"``,
            ``"FR"``), by default None.
        classification_type : str | None, optional
            Filter by classification type. Accepted values: ``"HARMONISED"``,
            ``"NOTIFIED"``, ``"SELF_CLASSIFIED"``; or their display labels
            ``"Harmonised C&L"``, ``"Notified C&L"``, ``"Self Classified"``,
            by default None.

        Returns
        -------
        SubstanceV4Response
            The matching substances and any per-substance errors.
        """
        if not any([cas_ids, sub_ids, external_ids]):
            raise ValueError("At least one of cas_ids, sub_ids, or external_ids must be provided.")
        if external_ids and (cas_ids or sub_ids):
            raise ValueError("external_ids cannot be combined with cas_ids or sub_ids.")

        params: dict = {"region": region}
        if cas_ids:
            params["casIDs"] = ",".join(cas_ids)
        if sub_ids:
            params["subIDs"] = ",".join(sub_ids)
        if external_ids:
            params["externalIDs"] = ",".join(external_ids)
        if catch_errors is not None:
            params["catchErrors"] = json.dumps(catch_errors)
        if language:
            params["language"] = language
        if classification_type:
            params["classificationType"] = classification_type

        response = self.session.get(self.base_path, params=params)
        return SubstanceV4Response.model_validate(response.json())

    @validate_call
    def get_by_id(
        self,
        *,
        cas_id: str | None = None,
        sub_id: str | None = None,
        external_id: str | None = None,
        region: str = "global",
        catch_errors: bool | None = None,
        language: str | None = None,
        classification_type: str | None = None,
    ) -> SubstanceV4Info | None:
        """Get a single substance by its identifier.

        Provide exactly one of ``cas_id``, ``sub_id``, or ``external_id``.

        Parameters
        ----------
        cas_id : str | None
            The CAS number.
        sub_id : str | None
            The substance ID.
        external_id : str | None
            The external ID.
        region : str, optional
            Region for hazard data. Common values: ``"global"``, ``"EU"``, ``"US"``,
            ``"UK"``. Defaults to ``"global"``.
        catch_errors : bool | None, optional
            When ``False``, substances with incomplete hazard data are still
            returned alongside any per-substance errors. When ``True`` or omitted,
            the request fails if any substance has incomplete hazard data.
            Does not affect whether not-found identifiers are included in the
            results. By default ``None``.
        language : str | None, optional
            BCP-47 language code for name translation (e.g. ``"EN"``, ``"DE"``,
            ``"FR"``), by default None.
        classification_type : str | None, optional
            Filter by classification type. Accepted values: ``"HARMONISED"``,
            ``"NOTIFIED"``, ``"SELF_CLASSIFIED"``; or their display labels
            ``"Harmonised C&L"``, ``"Notified C&L"``, ``"Self Classified"``,
            by default None.

        Returns
        -------
        SubstanceV4Info | None
            The fully populated substance, or ``None`` if not found.
        """
        provided = sum([cas_id is not None, sub_id is not None, external_id is not None])
        if provided != 1:
            raise ValueError("Exactly one of cas_id, sub_id, or external_id must be provided.")

        response = self.get_by_ids(
            cas_ids=[cas_id] if cas_id else None,
            sub_ids=[sub_id] if sub_id else None,
            external_ids=[external_id] if external_id else None,
            region=region,
            catch_errors=catch_errors,
            language=language,
            classification_type=classification_type,
        )
        if not response.substances:
            return None
        return response.substances[0]

    @validate_call
    def search(
        self,
        *,
        search_key: str | None = None,
        cas: str | None = None,
        ec: str | None = None,
        name: str | None = None,
        inciname: str | None = None,
        cas_ids: str | None = None,
        region: str = "global",
        classification_type: str | None = None,
        catch_errors: bool | None = None,
        language: str | None = None,
        fetch_structures: bool | None = None,
        start_key: int = 0,
        max_items: int | None = None,
    ) -> Iterator[SubstanceV4SearchItem]:
        """Search for substances by keyword or advanced filters.

        At least one of ``search_key``, ``cas``, ``ec``, ``name``, ``inciname``, or
        ``cas_ids`` must be provided.

        Parameters
        ----------
        search_key : str | None
            Free-text search term. When provided, takes precedence over ``cas``, ``ec``,
            ``name``, and ``inciname``.
        cas : str | None
            Filter by CAS identifier.
        ec : str | None
            Filter by EC identifier.
        name : str | None
            Filter by substance name.
        inciname : str | None
            Filter by INCI name identifier.
        cas_ids : str | None
            Comma-separated CAS IDs to filter by (for example ``"7732-18-5,50-00-0"``).
        region : str, optional
            Region for hazard data. Common values: ``"global"``, ``"EU"``, ``"US"``,
            ``"UK"``. Defaults to ``"global"``.
        classification_type : str | None, optional
            Filter by classification type. Accepted values: ``"HARMONISED"``,
            ``"NOTIFIED"``, ``"SELF_CLASSIFIED"``; or their display labels
            ``"Harmonised C&L"``, ``"Notified C&L"``, ``"Self Classified"``,
            by default None.
        catch_errors : bool | None, optional
            When ``False``, substances with incomplete hazard data are still
            returned alongside any per-substance errors. When ``True`` or omitted,
            the request fails if any substance has incomplete hazard data.
            Does not affect whether not-found identifiers are included in the
            results. By default ``None``.
        language : str | None, optional
            BCP-47 language code for name translation (e.g. ``"EN"``, ``"DE"``,
            ``"FR"``), by default None.
        fetch_structures : bool | None, optional
            Not currently supported by the search endpoint: the flag is ignored
            on ``search_key`` and ``cas_ids`` queries and rejected with an error
            on advanced-filter queries (``cas``, ``ec``, ``name``, ``inciname``).
            Leave as ``None`` until endpoint support lands. By default ``None``.
        start_key : int, optional
            Offset to resume pagination from, by default 0.
        max_items : int, optional
            Maximum number of items to yield. Defaults to ``None`` (all results).

        Yields
        ------
        SubstanceV4SearchItem
            Matching substance search records.
        """
        if not any([search_key, cas, ec, name, inciname, cas_ids]):
            raise ValueError(
                "At least one of search_key, cas, ec, name, inciname, or cas_ids must be provided."
            )

        params: dict = {"region": region, "startKey": start_key}
        if search_key:
            params["searchKey"] = search_key
        if cas_ids:
            params["casIDs"] = cas_ids
        if not search_key:
            if cas:
                params["cas"] = cas
            if ec:
                params["ec"] = ec
            if name:
                params["name"] = name
            if inciname:
                params["inciname"] = inciname
        if classification_type:
            params["classificationType"] = classification_type
        if catch_errors is not None:
            # Serialize as lowercase JSON ("true"/"false"), matching get_by_ids:
            # the endpoint compares against a real boolean false.
            params["catchErrors"] = json.dumps(catch_errors)
        if language:
            params["language"] = language
        if fetch_structures is not None:
            params["fetchStructures"] = fetch_structures

        return SubstanceV4SearchPaginator(
            path=f"{self.base_path}/search",
            session=self.session,
            params=params,
            max_items=max_items,
        )

    @validate_call
    def create(self, *, substance: SubstanceV4Create) -> SubstanceV4CreateResult:
        """Create a new substance record.

        Parameters
        ----------
        substance : SubstanceV4Create
            The substance data to create.

        Returns
        -------
        SubstanceV4CreateResult
            The result containing created, failed, and existing items.
        """
        payload = [substance.model_dump(by_alias=True, mode="json", exclude_none=True)]
        response = self.session.post(self.base_path, json=payload)
        return SubstanceV4CreateResult.model_validate(response.json())

    @validate_call
    def update_metadata(
        self,
        *,
        id: str,
        notes: str | _UnsetType = _UNSET,
        description: str | _UnsetType = _UNSET,
        cas_smiles: str | _UnsetType = _UNSET,
        inchi_key: str | _UnsetType = _UNSET,
        iupac_name: str | _UnsetType = _UNSET,
        cactus_status: str | _UnsetType = _UNSET,
        metadata: dict[str, MetadataItem | None] | _UnsetType = _UNSET,
    ) -> None:
        """Update metadata fields on a substance.

        Only the keyword arguments you pass are updated; omitted arguments are left
        unchanged.

        !!! example
            ```python
            client.substances_v4.update_metadata(
                id="SUB123",
                notes="new notes",
                metadata={"solubility": "5 mg/mL"},
            )
            ```

        Parameters
        ----------
        id : str
            The substance ID to update.
        notes : str, optional
            Free-text notes.
        description : str, optional
            Substance description.
        cas_smiles : str, optional
            SMILES notation for the structure.
        inchi_key : str, optional
            InChIKey identifier.
        iupac_name : str, optional
            IUPAC name.
        cactus_status : str, optional
            CACTUS resolver status.
        metadata : dict[str, MetadataItem | None], optional
            Custom tenant metadata fields to update. Only the keys listed in this dict
            are touched; all other custom fields on the substance are left unchanged.

            Value types by field kind:

            - **String / number fields**: pass the value directly (``"5 mg/mL"``, ``42``).
            - **Single-select fields**: pass an ``EntityLink``; use
              [`get_matching_item`][albert.collections.lists.ListsCollection.get_matching_item]
              to look up the ID.
            - **Multi-select fields**: pass a list of ``EntityLink`` objects; only the
              changed items are sent.
            - **Delete a field**: pass ``None`` as the value (works for all field types).

        Notes
        -----
        The following fields can be updated: ``notes``, ``description``, ``cas_smiles``,
        ``inchi_key``, ``iupac_name``, ``cactus_status``, and any custom metadata fields
        configured for the tenant.
        """
        scalar_kwargs = {
            "notes": notes,
            "description": description,
            "cas_smiles": cas_smiles,
            "inchi_key": inchi_key,
            "iupac_name": iupac_name,
            "cactus_status": cactus_status,
        }
        if all(v is _UNSET for v in scalar_kwargs.values()) and metadata is _UNSET:
            return

        sub_id = id if id.startswith("SUB") else f"SUB{id}"
        response = self.get_by_ids(sub_ids=[sub_id], catch_errors=False)
        substance = response.substances[0] if response.substances else None
        operations = []

        for attr, wire_name in [
            ("notes", "notes"),
            ("description", "description"),
            ("cas_smiles", "casSmiles"),
            ("inchi_key", "inchiKey"),
            ("iupac_name", "iUpacName"),
            ("cactus_status", "cactusStatus"),
        ]:
            new = scalar_kwargs[attr]
            if new is _UNSET:
                continue
            old = getattr(substance, attr, None) if substance is not None else None
            if old == new:
                continue
            if old is None:
                operations.append({"operation": "add", "attribute": wire_name, "newValue": new})
            else:
                operations.append(
                    {
                        "operation": "update",
                        "attribute": wire_name,
                        "oldValue": old,
                        "newValue": new,
                    }
                )

        if metadata is not _UNSET and metadata:
            # Coerce raw JSON dicts to EntityLink objects so _generate_metadata_diff
            # can call .id on single/multi-select values.
            raw_meta = substance.metadata if substance is not None else {}
            coerced = SubstanceV4Metadata.model_validate({"metadata": raw_meta or {}})
            current_meta = coerced.metadata or {}
            relevant_existing = {k: v for k, v in current_meta.items() if k in metadata}
            non_null_updates = {k: v for k, v in metadata.items() if v is not None}
            metadata_patches = self._generate_metadata_diff(
                existing_metadata=relevant_existing,
                updated_metadata=non_null_updates,
            )
            operations.extend(
                p.model_dump(by_alias=True, mode="json", exclude_none=True)
                for p in metadata_patches
            )

        if not operations:
            return

        url = f"{self.base_path}/metadata/{sub_id}"
        for batch in self._metadata_patch_batches(operations):
            self.session.patch(url, json={"data": batch})
