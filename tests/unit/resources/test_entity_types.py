import pytest
from pydantic import ValidationError

from albert.core.shared.models.base import EntityLink
from albert.resources.custom_fields import ListDefault, ListDefaultValue
from albert.resources.entity_types import (
    EntityCategory,
    EntityCustomField,
    EntityLinkOption,
    EntityServiceType,
    EntityType,
    EntityTypeFieldOptions,
    EntityTypeOptionType,
    EntityTypeRuleAction,
    FieldSection,
)


@pytest.mark.parametrize("service", [EntityServiceType.TASKS, EntityServiceType.INVENTORIES])
def test_entity_type_requires_category_for_tasks_and_inventories(service):
    """Test that tasks and inventories entity types must set a category."""
    with pytest.raises(ValidationError, match="category is required"):
        EntityType(label="Stability Task", service=service)


@pytest.mark.parametrize(
    "service",
    [
        EntityServiceType.PARAMETER_GROUPS,
        EntityServiceType.DATA_TEMPLATES,
        EntityServiceType.PROJECTS,
        EntityServiceType.LOTS,
    ],
)
def test_entity_type_does_not_require_category_for_other_services(service):
    """Test that non-tasks/inventories services do not require a category."""
    entity_type = EntityType(label="Some Type", service=service)
    assert entity_type.category is None


def test_entity_type_accepts_category_for_tasks():
    """Test that a tasks entity type with a category passes validation."""
    entity_type = EntityType(
        label="Stability Task",
        service=EntityServiceType.TASKS,
        category=EntityCategory.PROPERTY,
    )
    assert entity_type.category is EntityCategory.PROPERTY


def test_entity_type_field_options_converts_entity_links_to_options():
    """Test that EntityTypeFieldOptions converts bare EntityLink values to EntityLinkOption."""
    options = EntityTypeFieldOptions(
        type=EntityTypeOptionType.LIST_CUSTOM,
        values=[EntityLink(id="LST1", name="Option A"), "plain-string"],
    )
    assert options.values[0] == EntityLinkOption(id="LST1", name="Option A")
    assert options.values[1] == "plain-string"


def test_entity_type_rule_action_converts_default_entity_link_to_option():
    """Test that EntityTypeRuleAction converts a bare EntityLink default to EntityLinkOption."""
    action = EntityTypeRuleAction(
        target_field="status", default=EntityLink(id="LST1", name="Option A")
    )
    assert action.default == EntityLinkOption(id="LST1", name="Option A")


def test_entity_type_rule_action_leaves_non_link_default_untouched():
    """Test that EntityTypeRuleAction leaves a scalar default value unmodified."""
    action = EntityTypeRuleAction(target_field="status", default="Active")
    assert action.default == "Active"


def test_entity_type_field_options_without_values_skips_conversion():
    """Test that EntityTypeFieldOptions omitting 'values' does not attempt any conversion."""
    options = EntityTypeFieldOptions(type=EntityTypeOptionType.STRING)
    assert options.values is None


def test_entity_type_parses_custom_fields_that_omit_hidden():
    """Test that EntityType keeps customFields entries when Albert omits hidden.

    Inventory (and lot) entity-type payloads sometimes omit ``hidden`` on
    ``customFields``. A required ``hidden`` made ``get_all(service=inventories)``
    fail validation for every item and yield nothing.
    """
    entity_type = EntityType.model_validate(
        {
            "albertId": "ETT1",
            "label": "Raw Material Type",
            "service": "inventories",
            "category": "RawMaterials",
            "customFields": [
                {
                    "id": "CTF1",
                    "name": "Grade",
                    "section": "top",
                }
            ],
        }
    )
    assert entity_type.custom_fields is not None
    assert len(entity_type.custom_fields) == 1
    assert entity_type.custom_fields[0].id == "CTF1"
    assert entity_type.custom_fields[0].hidden is None
    # Same construction path EntityTypeCollection.get_all uses.
    assert EntityType(**entity_type.model_dump(by_alias=True)).custom_fields[0].hidden is None


def test_entity_custom_field_serializes_typed_default():
    """Test that a typed custom field default keeps its type and value."""
    default = ListDefault(value=[ListDefaultValue(id="LST1", name="Option A")])
    field = EntityCustomField(id="CTF1", section=FieldSection.TOP, default=default)

    dumped = field.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert dumped == {
        "id": "CTF1",
        "section": "top",
        "default": {
            "type": "list",
            "value": [{"albertId": "LST1", "name": "Option A"}],
        },
    }


def test_entity_type_round_trips_typed_custom_field_default():
    """Test that an entity type preserves a typed custom field default."""
    default = ListDefault(value=[ListDefaultValue(id="LST1", name="Option A")])
    entity_type = EntityType.model_validate(
        {
            "albertId": "ETT1",
            "label": "Stability Task",
            "service": "tasks",
            "category": "Property",
            "customFields": [
                {
                    "id": "CTF1",
                    "section": "top",
                    "default": {
                        "type": "list",
                        "value": [{"albertId": "LST1", "name": "Option A"}],
                    },
                }
            ],
        }
    )

    dumped = entity_type.model_dump(by_alias=True, mode="json", exclude_none=True)
    parsed = EntityType.model_validate(dumped)

    assert parsed.custom_fields[0].default == default
    assert dumped["customFields"][0]["default"] == {
        "type": "list",
        "value": [{"albertId": "LST1", "name": "Option A"}],
    }


@pytest.mark.parametrize(
    ("default", "expected"),
    [
        pytest.param("Active", "Active", id="string"),
        pytest.param(3.5, 3.5, id="number"),
        pytest.param(EntityLink(id="LST1", name="Option A"), {"id": "LST1"}, id="link"),
    ],
)
def test_entity_custom_field_preserves_legacy_default(default, expected):
    """Test that existing bare custom field defaults keep their serialization."""
    field = EntityCustomField(id="CTF1", section=FieldSection.TOP, default=default)

    dumped = field.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert dumped["default"] == expected
