"""Utility helpers shared across Albert SDK modules."""

from __future__ import annotations

import importlib
import inspect
import os
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any, TypeVar

import pydantic

from albert.exceptions import AlbertPartialError

if TYPE_CHECKING:
    import requests

T = TypeVar("T")

_ALBERT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PYDANTIC_DIR = os.path.dirname(os.path.abspath(pydantic.__file__))
_IMPORTLIB_DIR = os.path.dirname(os.path.abspath(importlib.__file__))
_FROZEN_IMPORTLIB_PREFIX = "<frozen importlib."
_INTERNAL_PACKAGE_DIRS = (
    _ALBERT_DIR + os.sep,
    _PYDANTIC_DIR + os.sep,
    _IMPORTLIB_DIR + os.sep,
)


def find_stack_level() -> int:
    """Return the ``stacklevel`` that attributes a warning to the caller's code.

    Counts the frames from the ``warnings.warn`` call site up to the first frame
    outside the ``albert`` and ``pydantic`` packages and Python's import machinery, so
    the warning points at the caller's line no matter how many SDK helpers,
    ``@validate_call`` wrappers, or import frames sit in between. Pass the result as
    ``warnings.warn(..., stacklevel=find_stack_level())``.

    Returns
    -------
    int
        The ``stacklevel`` to pass to ``warnings.warn``.
    """
    frame = inspect.currentframe()
    level = 0
    try:
        while frame is not None:
            filename = frame.f_code.co_filename
            if filename.startswith(_FROZEN_IMPORTLIB_PREFIX):
                frame = frame.f_back
                continue
            if not filename.startswith(_INTERNAL_PACKAGE_DIRS):
                break
            frame = frame.f_back
            level += 1
    finally:
        del frame
    return level


def ensure_list(value: T | Iterable[T] | None) -> list[T] | None:
    """Return ``value`` as a list, preserving ``None`` and existing lists."""

    if value is None:
        return None
    if isinstance(value, list):
        return value
    if isinstance(value, tuple | set):
        return list(value)
    return [value]


def with_required_fields(
    source_field: str | Iterable[str] | None, *, model: type[pydantic.BaseModel]
) -> list[str] | None:
    """Add the fields ``model`` requires to a search's field selection.

    A search limited to a few fields returns results without the other fields, and a
    result missing a required field of ``model`` cannot be read and is skipped. Adding
    the required fields keeps every result readable.

    Parameters
    ----------
    source_field : str or Iterable[str], optional
        The caller's field selection, using the platform's field names.
    model : type[pydantic.BaseModel]
        The model each search result is read into.

    Returns
    -------
    list[str] or None
        The selection followed by any required fields it lacked, under their aliases.
        ``None`` or an empty selection is returned unchanged, since it limits nothing.
    """
    fields = ensure_list(source_field)
    if not fields:
        return fields
    required = [
        info.alias or name for name, info in model.model_fields.items() if info.is_required()
    ]
    return [*fields, *(key for key in required if key not in fields)]


def unpack_bulk_created_items(response: requests.Response) -> list[dict[str, Any]]:
    """Unpack the created items from a bulk-operation response.

    Bulk endpoints report a partial success with HTTP 206 and a body shaped
    ``{"CreatedItems": [...], "FailedItems": [...]}`` instead of the usual bare list of
    created items. Any reported failure raises
    [`AlbertPartialError`][albert.exceptions.AlbertPartialError] so a partial success is
    never mistaken for a full one (or crashes item-wise parsing of the response).

    Parameters
    ----------
    response : requests.Response
        The response of a bulk create/merge request.

    Returns
    -------
    list[dict[str, Any]]
        The created items.

    Raises
    ------
    AlbertPartialError
        If the response reports any failed items.
    """
    data = response.json()
    if isinstance(data, list):
        return data
    created_items = data.get("CreatedItems") or []
    failed_items = data.get("FailedItems") or []
    if failed_items:
        raise AlbertPartialError(
            f"Bulk operation partially succeeded: {len(created_items)} item(s) created, "
            f"{len(failed_items)} item(s) failed. Failures: {failed_items}",
            created_items=created_items,
            failed_items=failed_items,
        )
    return created_items
