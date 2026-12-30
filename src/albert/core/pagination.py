import json as jsonlib
import warnings
from collections.abc import AsyncIterator, Callable, Iterable, Iterator
from typing import Any, Literal, TypeVar

from pydantic import ValidationError

from albert.core.async_session import AsyncAlbertSession
from albert.core.logging import logger
from albert.core.session import AlbertSession
from albert.core.shared.enums import PaginationMode
from albert.core.utils import find_stack_level
from albert.exceptions import AlbertException

ItemType = TypeVar("ItemType")
OutType = TypeVar("OutType")
DEFAULT_LIMIT = 1000

OFFSET_DEPRECATION_MESSAGE = (
    "The `offset` parameter is deprecated and will be removed in SDK 2.0. "
    "Iterate the results instead, and use `max_items` to limit how many are returned."
)


def warn_deprecated_offset(offset: int | None) -> None:
    """Warn when a caller passes the deprecated ``offset`` parameter.

    Parameters
    ----------
    offset : int | None
        The value the caller passed, or ``None`` when it was omitted.
    """
    if offset is not None:
        warnings.warn(
            OFFSET_DEPRECATION_MESSAGE, DeprecationWarning, stacklevel=find_stack_level()
        )


class AlbertPaginator(Iterator[ItemType]):
    """Helper class for pagination through Albert endpoints.

    - Offset-based pagination (`PaginationMode.OFFSET`)
        - Uses the `offset` parameter in the request
        - Continues until the response contains no `Items` (i.e., an empty list)
        - The `limit` parameter is set to 1000 by default (applies to most search functions)

    - Key-based pagination (`PaginationMode.KEY`)
        - Uses the `startKey` query parameter and expects a `lastKey` in the response
        - Continues until `lastKey` is not present in the response
        - The page size limit is not explicitly set in the query; it defaults to what the backend API provides

    - Search-after pagination (`PaginationMode.SEARCH_AFTER`)
        - Sends `searchAfter` (the sort values of the last item seen; `[]` for the first page)
          and expects `nextSearchAfter` in the response
        - Has no 10k depth cap, unlike offset search pagination
        - Continues until a page has no `Items` or `nextSearchAfter` is null
        - Falls back to offset pagination when the backend does not return `nextSearchAfter`

    A custom `deserialize` function is provided when additional logic is required to load
    the raw items returned by the search listing, e.g., making additional Albert API calls.
    The `max_items` argument can be used to stop iteration early, regardless of mode.

    After iteration, [`has_more`][albert.core.pagination.AlbertPaginator.has_more] is True
    when the iterator stopped because ``max_items`` was reached and at least one further
    item is known to exist (remaining items on the current page, or a continuation key /
    offset for another page). When iteration runs to natural completion, ``has_more`` is
    False.

    An item that fails to deserialize is logged, skipped (the rest of its page is still
    yielded), and counted on
    [`skipped_items`][albert.core.pagination.AlbertPaginator.skipped_items].
    """

    def __init__(
        self,
        *,
        path: str,
        mode: PaginationMode,
        session: AlbertSession,
        deserialize: Callable[[Iterable[dict]], Iterable[ItemType]],
        params: dict[str, str] | None = None,
        method: Literal["GET", "POST"] = "GET",
        json: dict[str, Any] | None = None,
        max_items: int | None = None,
        retry_safe: bool = False,
    ):
        """
        Initialize a paginator for Albert endpoints.

        Parameters
        ----------
        path : str
            Endpoint path to request.
        mode : PaginationMode
            Pagination mode to apply.
        session : AlbertSession
            Session used to perform requests.
        deserialize : Callable[[Iterable[dict]], Iterable[ItemType]]
            Function to convert response items into objects.
        params : dict[str, str] | None, optional
            Query parameters for the request.
        method : Literal["GET", "POST"], optional
            HTTP method to use (default is GET).
        json : dict[str, Any] | None, optional
            JSON body for POST requests.
        max_items : int | None, optional
            Maximum number of items to yield.
        retry_safe : bool, optional
            Mark the operation as read-only and safe to retry on transient
            failures regardless of ``method`` (default False). Set for searches
            issued with ``method="POST"``.
        """
        self.path = path
        self.mode = mode
        self.session = session
        self.deserialize = deserialize
        self.max_items = max_items
        self.retry_safe = retry_safe
        self.method = method.upper()
        self.params = params or {}
        self.json = json or {}
        self._pagination_params = self.params if self.method == "GET" else self.json

        if self.mode == PaginationMode.SEARCH_AFTER:
            # A cursor cannot start mid-stream, so a caller-supplied offset keeps offset mode.
            if self._pagination_params.get("offset"):
                self.mode = PaginationMode.OFFSET
            else:
                self._pagination_params.pop("offset", None)
                self._set_search_after([])
        if self.mode in (PaginationMode.OFFSET, PaginationMode.SEARCH_AFTER):
            self._pagination_params.setdefault("limit", DEFAULT_LIMIT)

        self._last_key: str | None = None
        self._has_more = False
        self._total: int | None = None
        self._skipped_items = 0

        self._iterator = self._create_iterator()

    @property
    def last_key(self) -> str | None:
        """Returns the most recent pagination key ('lastKey') received from the API.

        This key can be used to resume fetching items from the next page, unless pagination
        was stopped early by 'max_items', in which case some items on the last page may not have been iterated.
        Returns None if no key has been received yet."""
        return self._last_key

    @property
    def has_more(self) -> bool:
        """True when iteration stopped early and more matching items are known to exist.

        Set when ``max_items`` cut off the iterator while unyielded items remained on the
        current page, or while the response indicated another page (``lastKey`` / offset
        continuation), or when the response ``total`` exceeds items yielded (backends that
        ignore ``limit`` and return empty for ``offset>0``). False after a natural end of
        results.
        """
        return self._has_more

    @property
    def total(self) -> int | None:
        """Server-reported match count from the latest response, when present."""
        return self._total

    @property
    def skipped_items(self) -> int:
        """Number of unreadable items skipped across pages retrieved so far.

        The count starts at zero and increases once for each unreadable item. Only pages
        already retrieved contribute: the count does not estimate unread pages or change
        [`total`][albert.core.pagination.AlbertPaginator.total].
        """
        return self._skipped_items

    def _record_total(self, data: dict[str, Any]) -> None:
        raw = data.get("total")
        if raw is None:
            return
        try:
            self._total = int(raw)
        except (TypeError, ValueError):
            return

    def _total_implies_more(self, yielded: int) -> bool:
        return self._total is not None and yielded < self._total

    def _response_items(self, data: dict[str, Any]) -> list:
        """Extract the list payload from a paginated response body."""
        return data.get("Items") or data.get("items") or []

    def _create_iterator(self) -> Iterator[ItemType]:
        """Create an iterator that yields paginated items."""
        yielded = 0
        seen_keys: set[str] = set()

        while True:
            response = self._request()
            data = response.json()
            self._record_total(data)
            items = self._response_items(data)
            item_count = len(items)

            if not items and self.mode in (PaginationMode.OFFSET, PaginationMode.SEARCH_AFTER):
                # Backend returned empty for offset>0 while ``total`` still exceeds what
                # we have (common when ``limit`` is ignored and offset is broken).
                if self._total_implies_more(yielded):
                    self._has_more = True
                return

            # Detect repeated keys before yielding to avoid duplicates.
            # Some backends always return lastKey even on the final page.
            # TODO: remove when pagination is fixed in the backend.
            # Tracked as TAS-564.
            current_key = data.get("lastKey")
            if self.mode == PaginationMode.KEY and current_key is not None:
                if current_key in seen_keys:
                    return
                seen_keys.add(current_key)

            try:
                deserialized = list(self.deserialize(items))
            except ValidationError:
                # Fall back to deserializing one item at a time so a single
                # unparseable row doesn't discard the rest of the page.
                deserialized = []
                for item in items:
                    try:
                        deserialized.extend(self.deserialize([item]))
                    except ValidationError as e:
                        self._skipped_items += 1
                        item_id = item.get("albertId") or item.get("id")
                        suffix = f" {item_id}" if item_id else ""
                        logger.warning(f"Skipping unparseable item{suffix}: {e}")

            for item in deserialized:
                if self.max_items is not None and yielded >= self.max_items:
                    # Unyielded item on this page — definitive signal more exist.
                    self._has_more = True
                    return
                yield item
                yielded += 1

            if self.max_items is not None and yielded >= self.max_items:
                # Server-reported total is authoritative over a full-page heuristic.
                if self._total is not None:
                    self._has_more = self._total_implies_more(yielded)
                else:
                    self._has_more = self._response_has_continuation(
                        data=data, count=item_count, current_key=current_key
                    )
                return

            if self.mode == PaginationMode.KEY and current_key is None:
                return
            if not self._update_params(data=data, count=item_count):
                if self._total_implies_more(yielded):
                    self._has_more = True
                return

    def _set_search_after(self, cursor: list) -> None:
        """Store the cursor for the next request; query strings carry it as JSON text."""
        self._pagination_params["searchAfter"] = (
            jsonlib.dumps(cursor) if self.method == "GET" else cursor
        )

    def _next_request_offset(self, *, data: dict[str, Any], count: int) -> int:
        """Compute the offset for the next page request."""
        offset = data.get("offset")
        if offset is not None:
            return int(offset) + count
        current = self._pagination_params.get("offset", 0)
        return int(current or 0) + count

    def _response_has_continuation(
        self, *, data: dict[str, Any], count: int, current_key: str | None
    ) -> bool:
        """Return whether the current response indicates another page of results.

        Best-effort from data already in hand: never issues an extra request, so a
        caller's iteration makes exactly the pages it would have without ``has_more``.
        A full page (``count >= limit``) is taken as "more likely exist"; a short page
        is a natural end. When the backend ignores ``limit`` and under-returns while
        more exist, only ``total`` (handled by the caller) can detect it.
        """
        match self.mode:
            case PaginationMode.OFFSET:
                if count == 0:
                    return False
                limit = int(self._pagination_params.get("limit", DEFAULT_LIMIT))
                return count >= limit
            case PaginationMode.KEY:
                # Match _update_params: an empty-string lastKey is a terminal signal.
                return bool(current_key)
            case PaginationMode.SEARCH_AFTER:
                if count == 0 or data.get("nextSearchAfter") is None:
                    return False
                limit = int(self._pagination_params.get("limit", DEFAULT_LIMIT))
                return count >= limit
            case mode:
                raise AlbertException(f"Unknown pagination mode {mode}.")

    def _update_params(self, *, data: dict[str, Any], count: int) -> bool:
        """Update pagination state from a response payload."""
        match self.mode:
            case PaginationMode.OFFSET:
                if count == 0:
                    return False
                # Some search endpoints (e.g. /projects/search) omit offset in the response;
                # advance from the request offset we sent instead.
                self._pagination_params["offset"] = self._next_request_offset(
                    data=data, count=count
                )
            case PaginationMode.KEY:
                last_key = data.get("lastKey")
                self._last_key = last_key
                if not last_key:
                    return False
                self._pagination_params["startKey"] = last_key
            case PaginationMode.SEARCH_AFTER:
                if count == 0:
                    return False
                if "nextSearchAfter" not in data:
                    # Backend predates search_after support and ignored the cursor, so this
                    # page is the offset-0 page: continue with offset pagination instead.
                    logger.warning(
                        f"{self.path} does not support search_after; using offset pagination."
                    )
                    self.mode = PaginationMode.OFFSET
                    self._pagination_params.pop("searchAfter", None)
                    self._pagination_params["offset"] = count
                    return True
                cursor = data["nextSearchAfter"]
                if cursor is None:
                    return False
                self._set_search_after(cursor)
            case mode:
                raise AlbertException(f"Unknown pagination mode {mode}.")
        return True

    def __iter__(self) -> Iterator[ItemType]:
        """Return the iterator instance."""
        return self

    def __next__(self) -> ItemType:
        """Return the next item from the iterator."""
        return next(self._iterator)

    def _request(self):
        """Issue a request for the next page."""
        if self.method == "GET":
            return self.session.get(self.path, params=self.params)
        payload = self._serialize_payload(self.json)
        return self.session.request(
            self.method, self.path, params=self.params, json=payload, retry_safe=self.retry_safe
        )

    def _serialize_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Serialize a JSON payload for a request."""

        def convert(value):
            if isinstance(value, bool):
                return value
            if hasattr(value, "value"):
                return value.value
            if isinstance(value, list):
                return [convert(item) for item in value]
            if isinstance(value, dict):
                return {k: convert(v) for k, v in value.items()}
            return value

        return {k: convert(v) for k, v in payload.items() if v is not None}


class LastKeyCursorPaginator(AlbertPaginator[ItemType]):
    """KEY-mode paginator for a service that takes its cursor back as ``lastKey``.

    The base KEY mode sends the previous page's ``lastKey`` as ``startKey``; these services
    read the cursor from a ``lastKey`` query parameter instead.
    """

    def _update_params(self, *, data: dict[str, Any], count: int) -> bool:
        last_key = data.get("lastKey")
        self._last_key = last_key
        if not last_key:
            return False
        self._pagination_params["lastKey"] = last_key
        return True


class MetadataPreservingIterator(Iterator[OutType]):
    """Yield from ``items`` while exposing pagination metadata from ``source``.

    Use whenever a ``get_all`` wraps a search paginator in custom iteration (batch
    hydration, etc.). A plain generator would drop those completeness signals.

    Parameters
    ----------
    source : Any
        The underlying paginator (or any object exposing ``has_more``, ``total``, or
        ``skipped_items``); those attributes are read lazily so they reflect state after
        iteration.
    items : Iterator[OutType]
        The iterator actually yielded to the caller.
    """

    def __init__(self, source: Any, items: Iterator[OutType]):
        self._source = source
        self._iterator = iter(items)

    @property
    def has_more(self) -> bool:
        """Delegate to the source paginator when present."""
        return bool(getattr(self._source, "has_more", False))

    @property
    def total(self) -> int | None:
        """Delegate to the source paginator when present."""
        return getattr(self._source, "total", None)

    @property
    def skipped_items(self) -> int:
        """Number of unreadable source items skipped across pages retrieved so far.

        The count starts at zero and increases once for each unreadable item. Only pages
        already retrieved contribute: the count does not estimate unread pages or change
        [`total`][albert.core.pagination.MetadataPreservingIterator.total]. Sources without
        this metadata report zero.
        """
        return getattr(self._source, "skipped_items", 0)

    def __iter__(self) -> Iterator[OutType]:
        return self

    def __next__(self) -> OutType:
        return next(self._iterator)


class MappedPaginator(MetadataPreservingIterator[OutType]):
    """Map items from a source iterator while preserving ``has_more`` / ``total``.

    Use for ``get_all`` methods that hydrate each ``search`` hit via ``get_by_id``.

    Parameters
    ----------
    source : Iterator[Any]
        The underlying search paginator whose items are mapped.
    map_fn : Callable[[Any], OutType | None]
        Applied to each source item; returning ``None`` drops that item (e.g. a hit
        that could not be hydrated), without affecting ``has_more`` / ``total``.
    """

    def __init__(
        self,
        source: Iterator[Any],
        map_fn: Callable[[Any], OutType | None],
    ):
        def _mapped() -> Iterator[OutType]:
            for item in source:
                mapped = map_fn(item)
                if mapped is not None:
                    yield mapped

        super().__init__(source, _mapped())


class AsyncAlbertPaginator(AsyncIterator[ItemType]):
    """
    Async iterator for key-based paginated Albert endpoints.

    Parameters
    ----------
    session : AsyncAlbertSession
        The async session used to make requests.
    path : str
        Endpoint path to paginate.
    deserialize : Callable[[dict], ItemType]
        Function to convert each raw item dict into a model instance.
    params : dict[str, Any] | None, optional
        Initial query parameters.
    max_items : int | None, optional
        Stop after yielding this many items.
    """

    def __init__(
        self,
        *,
        session: AsyncAlbertSession,
        path: str,
        deserialize: Callable[[dict], ItemType],
        params: dict[str, Any] | None = None,
        max_items: int | None = None,
    ):
        self._session = session
        self._path = path
        self._deserialize = deserialize
        self._params = dict(params or {})
        self._max_items = max_items
        self._has_more = False
        self._iterator = self._create_iterator()

    @property
    def has_more(self) -> bool:
        """True when iteration stopped early and more matching items are known to exist."""
        return self._has_more

    async def _create_iterator(self) -> AsyncIterator[ItemType]:
        yielded = 0
        while True:
            response = await self._session.get(self._path, params=self._params)
            data = response.json()
            items = data.get("Items", [])
            for item in items:
                if self._max_items is not None and yielded >= self._max_items:
                    self._has_more = True
                    return
                yield self._deserialize(item)
                yielded += 1
            key = data.get("lastKey")
            if self._max_items is not None and yielded >= self._max_items:
                # Match the terminal check below (``not key``): an empty-string lastKey
                # is not a real continuation cursor.
                self._has_more = bool(key) and bool(items)
                return
            if not key or not items:
                break
            self._params["startKey"] = key

    def __aiter__(self) -> AsyncIterator[ItemType]:
        return self

    async def __anext__(self) -> ItemType:
        return await self._iterator.__anext__()
