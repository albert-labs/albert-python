"""Unit tests for ReportTemplateCollection's private helpers."""

from albert.collections.report_templates import ReportTemplateCollection
from albert.resources.report_templates import ReportTemplate


def _template(id: str, name: str, category: str) -> ReportTemplate:
    return ReportTemplate.model_validate(
        {"albertId": id, "name": name, "category": category, "spName": "sp(userId)"}
    )


def test_find_by_qualified_id_matches_exactly_not_by_bare_suffix():
    """Test that ALB#RET25 finds its own template, never the bare RET25 template."""
    sankey = _template("RET25", "Parameter Group Sankey", "analytics")
    minimums = _template("ALB#RET25", "Inventory Minimums", "reports")

    found = ReportTemplateCollection._find_by_qualified_id(
        templates=[sankey, minimums], id="ALB#RET25"
    )

    assert found is minimums


def test_find_by_qualified_id_returns_none_when_only_the_bare_form_exists():
    """Test that a qualified ID does not fall back to a template with its bare form."""
    sankey = _template("RET25", "Parameter Group Sankey", "analytics")

    assert (
        ReportTemplateCollection._find_by_qualified_id(templates=[sankey], id="ALB#RET25") is None
    )
