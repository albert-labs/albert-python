import uuid
from contextlib import suppress

import pytest

from albert.client import Albert
from albert.exceptions import NotFoundError
from albert.resources.design_spaces import (
    DesignSpace,
    IngredientEntry,
    LabelConstraint,
    LabelDefinition,
    SetConstraintOperation,
    SetIngredientOperation,
    SetLabelOperation,
)
from albert.resources.inventory import InventoryItem
from albert.resources.projects import Project

# Labels need a real inventory item as a member, so this file runs with the worker that
# seeds the inventory (tests/integration/TESTING.md, Rule 1).
pytestmark = pytest.mark.xdist_group("inventory")

ignore_in_ten0 = pytest.mark.skip(
    reason="Design functionality is not available in the TEN0 test environment.",
)

builder_not_deployed = pytest.mark.skip(
    reason="Design-space builder is not available in the TEN0 test environment.",
)


def _create_space(client: Albert, parent_id: str, name_suffix: str) -> DesignSpace:
    return client.design_spaces.create(
        name=f"TEST - {name_suffix} {uuid.uuid4()}",
        parent_id=parent_id,
        description="SDK integration test space.",
    )


@ignore_in_ten0
@builder_not_deployed
def test_apply_adds_a_label_and_a_label_constraint(
    client: Albert, seeded_projects: list[Project], seeded_inventory: list[InventoryItem]
) -> None:
    """Test that a local label and a label constraint apply, persist and show as references."""
    member = seeded_inventory[0].id
    space = _create_space(client, seeded_projects[0].id, "beta label")
    try:
        result = client.design_spaces.apply(
            id=space.id,
            operations=[
                SetIngredientOperation(
                    key=member,
                    value=IngredientEntry(action="mayInclude", max=0.5, rationale="SDK test"),
                ),
                SetLabelOperation(
                    key="local:sdkTest", value=LabelDefinition(name="SDK test", members=[member])
                ),
                SetConstraintOperation(
                    value=LabelConstraint(
                        label="local:sdkTest", action="mayInclude", max_fraction=0.3
                    )
                ),
            ],
        )
        (constraint_key,) = result.design_space.constraints
        assert constraint_key.startswith("CONLB")
        assert isinstance(result.design_space.constraints[constraint_key], LabelConstraint)
        assert result.design_space.labels["local:sdkTest"].members == [member]
        assert result.design_space.ingredients[member].rationale == "SDK test"

        stored = client.design_spaces.get_by_id(id=space.id)
        assert stored.constraints[constraint_key].max_fraction == 0.3
        assert "labels/local:sdkTest" in stored.component_index[member]

        by_ingredient = client.design_spaces.get_references(
            id=space.id, component=f"ingredients/{member}"
        )
        by_label = client.design_spaces.get_references(
            id=space.id, component="labels/local:sdkTest"
        )
        assert by_ingredient.references == ["labels/local:sdkTest"]
        assert by_label.references == [f"constraints/{constraint_key}"]
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)
