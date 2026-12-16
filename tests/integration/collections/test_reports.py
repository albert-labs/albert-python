"""
Tests for the FullAnalyticalReport resource and related functionality.
"""

from contextlib import suppress

import pandas as pd
import pytest

from albert.client import Albert
from albert.exceptions import BadRequestError, NotFoundError
from albert.resources.inventory import InventoryCategory, InventoryItem, InventoryMinimum
from albert.resources.locations import Location
from albert.resources.projects import Project
from albert.resources.reports import (
    FullAnalyticalReport,
)
from albert.resources.tasks import BaseTask
from tests.utils.wait import poll_until

pytestmark = pytest.mark.xdist_group("tasks")


def test_search_reports(
    client: Albert,
    seed_prefix: str,
    seeded_reports: list[FullAnalyticalReport],
):
    """Test searching reports finds seeded reports scoped to their project."""
    expected = seeded_reports[0]
    hits = poll_until(
        lambda: [
            hit
            for hit in client.reports.search(
                text=seed_prefix,
                project_id=expected.project_id,
                max_items=50,
            )
            if hit.id == expected.id
        ]
    )
    assert hits, "Expected seeded report in search results"

    hit = hits[0]
    assert hit.name is not None
    assert seed_prefix in hit.name
    assert hit.project_id == expected.project_id


@pytest.mark.skip(reason="Report Queries not loaded into testing environment yet")
def test_get_raw_dataframe(
    client: Albert,
    seeded_reports: list[FullAnalyticalReport],
    seeded_products: list[InventoryItem],  # needed to load in data
    seeded_projects: list[Project],  # needed to load in data
    seeded_tasks: list[BaseTask],  # needed to load in data
):
    """Test getting raw data as DataFrame."""
    full_report = client.reports.get_full_report(id=seeded_reports[0].id)
    df = full_report.get_raw_dataframe()
    assert isinstance(df, pd.DataFrame)


def _row_has(row: dict, value: object) -> bool:
    """Return whether any cell in a report row equals ``value``, as text or as a number."""
    for cell in row.values():
        if cell == value or str(cell) == str(value):
            return True
        try:
            if float(cell) == float(value):
                return True
        except (TypeError, ValueError):
            pass
    return False


def test_run_report_lists_an_item_below_its_minimum(
    client: Albert,
    seed_prefix: str,
    seeded_locations: list[Location],
):
    """Test run_report runs Inventory Minimums by its qualified ID and returns a below-minimum row."""
    template = next(
        (
            t
            for t in client.report_templates.get_all()
            if t.id and "#" in t.id and t.name == "Inventory Minimums"
        ),
        None,
    )
    if template is None:
        pytest.skip("Inventory Minimums template missing in testing environment")
    location = seeded_locations[0]
    minimum = 10.0
    # A new item has no stock, so it is below its minimum at this location.
    item = client.inventory.create(
        inventory_item=InventoryItem(
            name=f"{seed_prefix} - below minimum",
            category=InventoryCategory.RAW_MATERIALS,
            company="SDK Reports Test Co",
            minimum=[InventoryMinimum(minimum=minimum, id=location.id)],
        )
    )
    runs: list[FullAnalyticalReport] = []

    def run() -> list[dict]:
        runs.append(
            client.reports.run_report(
                report_type_id=template.id,
                input_data={"location": [location.id], "minimumBelow": ["Yes"]},
                name=f"{seed_prefix} - Inventory Minimums run",
            )
        )
        return runs[-1].report or []

    try:
        rows = poll_until(
            run,
            predicate=lambda rows: any(
                _row_has(row, item.id) or _row_has(row, item.name) for row in rows
            ),
        )
        row = next(row for row in rows if _row_has(row, item.id) or _row_has(row, item.name))
        assert _row_has(row, minimum), f"row has no minimum of {minimum}: {row}"
        assert runs[-1].report_type_id == template.id
        for report in runs:
            with pytest.raises(NotFoundError):
                client.reports.get_full_report(report_id=report.id)
    finally:
        with suppress(NotFoundError, BadRequestError):
            client.inventory.delete(id=item.id)
