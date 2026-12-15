import pytest

from albert.client import Albert
from albert.resources.report_templates import ReportTemplate


def test_report_template_get_all(client: Albert):
    templates = client.report_templates.get_all()
    if not templates:
        pytest.skip("No report templates in testing environment")
    for rt in templates:
        assert rt.id is not None
        assert isinstance(rt, ReportTemplate)


def test_report_template_get_by_id_returns_the_qualified_template(client: Albert):
    """Test get_by_id returns the template with the exact qualified ID, not its bare form."""
    qualified = [t for t in client.report_templates.get_all() if t.id and "#" in t.id]
    if not qualified:
        pytest.skip("No qualified report templates in testing environment")
    template = qualified[0]
    fetched = client.report_templates.get_by_id(id=template.id)
    assert fetched.id == template.id
    assert fetched.name == template.name
    assert fetched.category == template.category
