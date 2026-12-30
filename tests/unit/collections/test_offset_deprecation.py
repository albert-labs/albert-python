"""Unit tests for the deprecated ``offset`` parameter on search and get_all methods."""

import warnings

import pytest

from albert import Albert
from tests.unit.conftest import UNIT_BASE_URL

# (client attribute, method name, other required arguments)
OFFSET_METHODS = [
    ("btinsights", "search", {}),
    ("custom_templates", "search", {}),
    ("data_templates", "search", {}),
    ("data_templates", "get_all", {}),
    ("inventory", "search", {}),
    ("inventory", "get_all", {}),
    ("lots", "search", {}),
    ("parameter_groups", "search", {}),
    ("parameter_groups", "get_all", {}),
    ("projects", "search", {}),
    ("projects", "document_search", {"linked_to": "PRO123"}),
    ("projects", "get_all", {}),
    ("tasks", "search", {}),
    ("tasks", "get_all", {}),
    ("users", "search", {}),
]
OFFSET_IDS = [f"{collection}.{method}" for collection, method, _ in OFFSET_METHODS]


def _offset_warnings(record) -> list[warnings.WarningMessage]:
    return [w for w in record if "`offset` parameter is deprecated" in str(w.message)]


@pytest.fixture
def client() -> Albert:
    return Albert(base_url=UNIT_BASE_URL, token="unit-token")


@pytest.mark.parametrize(("collection", "method", "kwargs"), OFFSET_METHODS, ids=OFFSET_IDS)
def test_passing_offset_warns_once_from_the_caller(client, collection, method, kwargs):
    """Test that passing offset emits one deprecation warning attributed to the caller."""
    call = getattr(getattr(client, collection), method)

    with pytest.warns(DeprecationWarning, match="`offset` parameter is deprecated") as record:
        call(offset=10, **kwargs)

    offset_warnings = _offset_warnings(record)
    assert len(offset_warnings) == 1
    assert offset_warnings[0].filename == __file__


@pytest.mark.parametrize(("collection", "method", "kwargs"), OFFSET_METHODS, ids=OFFSET_IDS)
def test_omitting_offset_does_not_warn(client, collection, method, kwargs):
    """Test that calls without offset emit no offset deprecation warning."""
    call = getattr(getattr(client, collection), method)

    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        call(**kwargs)

    assert _offset_warnings(record) == []


def test_passing_zero_offset_still_warns(client):
    """Test that an explicit offset of 0, the old default, still counts as passing offset."""
    with pytest.warns(DeprecationWarning, match="`offset` parameter is deprecated") as record:
        client.tasks.search(offset=0)

    assert len(_offset_warnings(record)) == 1
