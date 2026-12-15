"""Unit tests for ``albert.collections.design_spaces``.

``get_inventory`` is covered with ``responses`` since these tests only assert on
the request the SDK sends and how it parses the result.
"""

import responses

from albert.collections.design_spaces import DesignSpaceCollection
from albert.resources.design_spaces import DesignSpaceInventory
from tests.unit.conftest import UNIT_BASE_URL

_SPACE_ID = "DSP123"
_INVENTORY_URL = f"{UNIT_BASE_URL}/api/v4/design/spaces/{_SPACE_ID}/inventory"

_INVENTORY_BODY = {
    "groups": [
        {"key": "TAG001", "members": ["INV001", "INV004"]},
        {"key": "local:solvents", "members": ["INV002"]},
    ],
    "properties": [{"key": "ATR101", "coverage": 3}],
    "prices": [
        {"location": "LOC001", "coverage": 2},
        {"location": None, "coverage": 3},
    ],
    "names": {
        "TAG001": "Solvents",
        "local:solvents": "Solvents",
        "ATR101": "Viscosity (cP)",
        "LOC001": "Warehouse East",
    },
}


@responses.activate
def test_get_inventory_reads_the_space_inventory(offline_session) -> None:
    """Test that the inventory is read for the given design space ID."""
    responses.get(_INVENTORY_URL, json=_INVENTORY_BODY)

    inventory = DesignSpaceCollection(session=offline_session).get_inventory(id=_SPACE_ID)

    assert inventory == DesignSpaceInventory.model_validate(_INVENTORY_BODY)
    assert len(responses.calls) == 1
    assert responses.calls[0].request.method == "GET"
    assert responses.calls[0].request.url == _INVENTORY_URL


@responses.activate
def test_get_inventory_parses_a_price_without_a_location(offline_session) -> None:
    """Test that a null price location parses as the mean price."""
    responses.get(_INVENTORY_URL, json=_INVENTORY_BODY)

    inventory = DesignSpaceCollection(session=offline_session).get_inventory(id=_SPACE_ID)

    assert inventory.prices[-1].location is None
    assert inventory.prices[-1].coverage == 3
