"""
Tests for the FullAnalyticalReport resource and related functionality.
"""

import pandas as pd
import pytest

from albert.client import Albert
from albert.resources.inventory import InventoryItem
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


def test_run_report_runs_a_qualified_reports_category_template(client: Albert):
    """Test run_report runs Inventory Minimums by its qualified ID and keeps no saved copy."""
    template = next(
        (
            t
            for t in client.report_templates.get_all()
            if t.id and "#" in t.id and t.name == "Inventory Minimums"
        ),
        None,
    )
    location = next(iter(client.locations.get_all(max_items=1)), None)
    if template is None or location is None:
        pytest.skip("Inventory Minimums template or a location missing in testing environment")

    report = client.reports.run_report(
        report_type_id=template.id,
        input_data={"location": [location.id], "minimumBelow": ["No"]},
    )

    assert report.report_type_id == template.id
    assert isinstance(report.report, list)
    saved = [
        hit for hit in client.reports.search(report_type=template.name) if hit.id == report.id
    ]
    assert not saved, "run_report must not leave a saved report"
