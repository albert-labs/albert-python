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


def test_run_report_lists_an_item_with_its_minimum(client: Albert, seed_prefix: str):
    """Test run_report runs Inventory Minimums by its qualified ID and returns the item's row."""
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
    location = client.locations.create(
        location=Location(
            name=f"{seed_prefix} - Inventory Minimums site",
            latitude=40.7,
            longitude=-74.0,
            address="1 Report Test Way, New York, NY",
        )
    )
    item = None
    runs: list[FullAnalyticalReport] = []

    def run() -> list[dict]:
        runs.append(
            client.reports.run_report(
                report_type_id=template.id,
                # The report's location filter only matches locations it has already
                # synced, so a new one matches nothing. A new item has no stock, which
                # the report counts as not below its minimum.
                input_data={"minimumBelow": ["No"]},
                name=f"{seed_prefix} - Inventory Minimums run",
            )
        )
        return runs[-1].report or []

    def item_rows(rows: list[dict]) -> list[dict]:
        return [row for row in rows if row.get("Inventory Name") == item.name]

    try:
        # create_many sends minimums in the shape the API accepts; create does not yet.
        (item,) = client.inventory.create_many(
            inventory_items=[
                InventoryItem(
                    name=f"{seed_prefix} - with minimum",
                    category=InventoryCategory.RAW_MATERIALS,
                    company="SDK Reports Test Co",
                    minimum=[InventoryMinimum(minimum=10.0, id=location.id)],
                )
            ]
        )
        all_rows = poll_until(run, predicate=lambda rows: bool(item_rows(rows)))
        assert {row["Below Minimum"] for row in all_rows} == {"No"}
        rows = item_rows(all_rows)
        assert len(rows) == 1, f"expected one row for {item.name}, got {rows}"
        row = rows[0]
        assert item.id.endswith(row["Inventory ID"])
        assert row["Location"] == location.name
        assert float(row["Minimum (kg)"]) == 10.0
        assert runs[-1].report_type_id == template.id
        for report in runs:
            with pytest.raises(NotFoundError):
                client.reports.get_full_report(report_id=report.id)
    finally:
        if item is not None:
            with suppress(NotFoundError, BadRequestError):
                client.inventory.delete(id=item.id)
        with suppress(NotFoundError, BadRequestError):
            client.locations.delete(id=location.id)
