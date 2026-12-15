"""Unit tests for ReportCollection's private helpers."""

import pytest

from albert.collections.reports import ReportCollection


@pytest.mark.parametrize("category", ["analytics", "datascience"])
def test_check_on_demand_report_accepts_bare_ids(category):
    """Test that a bare ID in an on-demand category passes the check."""
    ReportCollection._check_on_demand_report(category=category, report_type_id="RET25")


def test_check_on_demand_report_rejects_qualified_ids():
    """Test that a qualified ID raises instead of running its bare namesake."""
    with pytest.raises(ValueError, match=r"'ALB#RET25' is qualified.*run_report"):
        ReportCollection._check_on_demand_report(category="analytics", report_type_id="ALB#RET25")


def test_check_on_demand_report_rejects_reports_category():
    """Test that the reports category points the caller to run_report."""
    with pytest.raises(ValueError, match=r"'reports' category.*run_report"):
        ReportCollection._check_on_demand_report(category="reports", report_type_id="RET25")


def test_report_input_data_wraps_single_values_and_keeps_lists():
    """Test that filter values become lists and existing lists are kept as given."""
    assert ReportCollection._report_input_data(
        {"location": ["LOC18", "LOC20"], "minimumBelow": "Yes", "tags": ("A", "B")}
    ) == {"location": ["LOC18", "LOC20"], "minimumBelow": ["Yes"], "tags": ["A", "B"]}


def test_report_input_data_drops_unset_filters():
    """Test that a filter given as None is left out rather than sent empty."""
    assert ReportCollection._report_input_data({"location": None, "minimumBelow": "No"}) == {
        "minimumBelow": ["No"]
    }


def test_report_input_data_turns_no_input_into_an_empty_mapping():
    """Test that no input becomes an empty mapping, so the report still runs."""
    assert ReportCollection._report_input_data(None) == {}
