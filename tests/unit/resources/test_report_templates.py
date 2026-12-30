"""Unit tests for report template resource models."""

from albert.resources.report_templates import ReportTemplate, ReportTemplateCustomField


def _make_template_payload(*, custom_fields: list) -> dict:
    return {
        "albertId": "RET123",
        "name": "Inventory with ingredients",
        "category": "reports",
        "subCategory": "Inventory",
        "spName": "sp_inventory_report",
        "customFields": custom_fields,
    }


def test_report_template_custom_fields_keep_string_aliases_as_strings():
    """Test that a list of bare aliases still parses to the same list of strings."""
    payload = _make_template_payload(custom_fields=["INV", "PRO"])

    template = ReportTemplate.model_validate(payload)

    assert template.custom_fields == ["INV", "PRO"]


def test_report_template_custom_fields_parse_alias_objects_in_order():
    """Test that alias objects parse to ReportTemplateCustomField next to bare aliases, in order."""
    payload = _make_template_payload(
        custom_fields=[
            "INV",
            {"alias": "INV1", "prefix": "Ingredient"},
            {"alias": "USR", "prefix": None, "module": "USR"},
        ]
    )

    template = ReportTemplate.model_validate(payload)

    assert template.custom_fields == [
        "INV",
        ReportTemplateCustomField(alias="INV1", prefix="Ingredient"),
        ReportTemplateCustomField(alias="USR", module="USR"),
    ]


def test_report_template_custom_fields_dump_to_the_shape_they_were_read_in():
    """Test that each custom field entry serializes back to its original wire shape."""
    wire = ["INV", {"alias": "INV1", "prefix": "Ingredient"}, {"alias": "PRO2", "module": "PRO"}]
    template = ReportTemplate.model_validate(_make_template_payload(custom_fields=wire))

    dumped = template.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert dumped["customFields"] == wire
