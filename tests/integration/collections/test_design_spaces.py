import uuid
from contextlib import suppress

import pytest

from albert.client import Albert
from albert.exceptions import AlbertClientError, BadRequestError, ConflictError, NotFoundError
from albert.resources.design_spaces import (
    DesignSpace,
    DesignSpaceApplyResponse,
    DesignSpaceDescriptions,
    DesignSpaceInventory,
    DesignSpaceInventoryGroup,
    DesignSpaceInventoryPrice,
    DesignSpaceInventoryProperty,
    DesignSpaceReferences,
    DesignSpaceSample,
    DesignSpaceState,
    DesignSpaceValidationResponse,
    IngredientEntry,
    LabelDefinition,
    SetIngredientOperation,
    SetLabelOperation,
)
from albert.resources.inventory import InventoryItem
from albert.resources.locations import Location
from albert.resources.pricings import Pricing
from albert.resources.projects import Project
from albert.resources.smart_datasets import SmartDataset
from tests.utils.design_spaces import builder_not_deployed, create_space, ignore_in_ten0
from tests.utils.wait import poll_until

pytestmark = pytest.mark.xdist_group("datatemplates")


@ignore_in_ten0
def test_create_empty_and_get_by_id(client: Albert, seeded_projects: list[Project]) -> None:
    """Test creating an empty draft and reading it back."""
    space = create_space(client, seeded_projects[0].id, "design space")
    try:
        assert isinstance(space, DesignSpace)
        assert space.id is not None
        assert space.state == DesignSpaceState.DRAFT
        assert space.parent_id == seeded_projects[0].id

        fetched = client.design_spaces.get_by_id(id=space.id)
        assert fetched.id == space.id
        assert fetched.name == space.name
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
def test_get_all_lists_spaces_of_the_project(
    client: Albert, seeded_projects: list[Project]
) -> None:
    """Test that the project listing contains created spaces."""
    parent_id = seeded_projects[0].id
    spaces = [
        create_space(client, parent_id, "listable A"),
        create_space(client, parent_id, "listable B"),
    ]
    created_ids = {s.id for s in spaces}
    try:
        listed = poll_until(
            lambda: [
                s
                for s in client.design_spaces.get_all(parent_id=parent_id, max_items=100)
                if s.id in created_ids
            ],
            predicate=lambda found: {s.id for s in found} == created_ids,
        )
        assert {s.id for s in listed} == created_ids
    finally:
        for space in spaces:
            with suppress(NotFoundError):
                client.design_spaces.delete(id=space.id)


@ignore_in_ten0
def test_update_renames_a_draft(client: Albert, seeded_projects: list[Project]) -> None:
    """Test updating the name and description of a draft."""
    space = create_space(client, seeded_projects[0].id, "rename me")
    try:
        space.description = "SDK integration test space, revised."
        updated = client.design_spaces.update(design_space=space)
        assert updated.description == "SDK integration test space, revised."

        updated.name = f"TEST - renamed {uuid.uuid4()}"
        renamed = client.design_spaces.update(design_space=updated)
        assert renamed.name == updated.name
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
def test_delete_removes_the_space(client: Albert, seeded_projects: list[Project]) -> None:
    """Test that a deleted space is no longer readable."""
    space = create_space(client, seeded_projects[0].id, "delete me")
    client.design_spaces.delete(id=space.id)
    with pytest.raises(NotFoundError):
        client.design_spaces.get_by_id(id=space.id)


@ignore_in_ten0
def test_fork_rejects_a_draft(client: Albert, seeded_projects: list[Project]) -> None:
    """Test that forking a draft conflicts; only published spaces can be forked."""
    space = create_space(client, seeded_projects[0].id, "fork source")
    try:
        with pytest.raises(ConflictError):
            client.design_spaces.fork(id=space.id)
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
@builder_not_deployed
def test_create_from_smart_dataset(
    client: Albert, seeded_projects: list[Project], seeded_smart_dataset: SmartDataset
) -> None:
    """Test creating a draft pre-populated from a smart dataset."""
    space = client.design_spaces.create(
        name=f"TEST - derived {uuid.uuid4()}",
        parent_id=seeded_projects[0].id,
        smart_dataset_id=seeded_smart_dataset.id,
    )
    try:
        assert space.state == DesignSpaceState.DRAFT
        assert space.derived_from_id == seeded_smart_dataset.id
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
@builder_not_deployed
def test_apply_adds_an_ingredient(client: Albert, seeded_projects: list[Project]) -> None:
    """Test applying a setIngredient operation to a draft."""
    space = create_space(client, seeded_projects[0].id, "apply ops")
    try:
        result = client.design_spaces.apply(
            id=space.id,
            operations=[
                SetIngredientOperation(
                    key="INV1", value=IngredientEntry(action="mayInclude", min=0.0, max=0.5)
                )
            ],
            validate=True,
            dry_run=False,
        )
        assert isinstance(result, DesignSpaceApplyResponse)
        assert isinstance(result.warnings, list)
        assert isinstance(result.descriptions, dict)
        assert isinstance(result.names, dict)
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
@builder_not_deployed
def test_check_feasibility_returns_a_result(
    client: Albert, seeded_projects: list[Project]
) -> None:
    """Test that feasibility checking returns a structured result."""
    space = create_space(client, seeded_projects[0].id, "feasibility")
    try:
        result = client.design_spaces.check_feasibility(id=space.id)
        assert isinstance(result, DesignSpaceValidationResponse)
        assert isinstance(result.valid, bool)
        assert isinstance(result.descriptions, dict)
        assert isinstance(result.names, dict)
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
@builder_not_deployed
def test_get_sample_returns_a_sample(client: Albert, seeded_projects: list[Project]) -> None:
    """Test drawing a small sample preview from a draft."""
    space = create_space(client, seeded_projects[0].id, "sample")
    try:
        sample = client.design_spaces.get_sample(id=space.id, num_samples=2)
        assert isinstance(sample, DesignSpaceSample)
        assert isinstance(sample.descriptions, dict)
        assert isinstance(sample.names, dict)
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
@builder_not_deployed
def test_publish_then_fork(client: Albert, seeded_projects: list[Project]) -> None:
    """Test publishing a draft and forking the published space into a new draft."""
    space = create_space(client, seeded_projects[0].id, "publish me")
    forked = None
    try:
        published = client.design_spaces.publish(id=space.id)
        assert published.state == DesignSpaceState.PUBLISHED

        forked = client.design_spaces.fork(id=published.id)
        assert forked.state == DesignSpaceState.DRAFT
        assert forked.forked_from_id == published.id
    finally:
        if forked is not None:
            with suppress(NotFoundError):
                client.design_spaces.delete(id=forked.id)
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
@builder_not_deployed
def test_get_descriptions_returns_descriptions_and_names(
    client: Albert, seeded_projects: list[Project]
) -> None:
    """Test reading the constraint descriptions and display names of a draft."""
    space = create_space(client, seeded_projects[0].id, "descriptions")
    try:
        described = client.design_spaces.get_descriptions(id=space.id)
        assert isinstance(described, DesignSpaceDescriptions)
        assert described.descriptions == {}
        assert isinstance(described.names, dict)
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
@builder_not_deployed
def test_get_inventory_returns_the_effective_inventory(
    client: Albert,
    seeded_projects: list[Project],
    seeded_inventory: list[InventoryItem],
    seeded_locations: list[Location],
) -> None:
    """Test reading the effective inventory of a draft, including the mean price."""
    pricing = client.pricings.create(
        pricing=Pricing(
            inventory_id=seeded_inventory[0].id,
            company=seeded_inventory[0].company,
            location=seeded_locations[0],
            description=f"TEST - {uuid.uuid4()}",
            price=42.0,
        )
    )
    space = create_space(client, seeded_projects[0].id, "inventory")
    try:
        pricing.default = 1
        client.pricings.update(pricing=pricing)

        client.design_spaces.apply(
            id=space.id,
            operations=[
                SetIngredientOperation(
                    key=seeded_inventory[0].id,
                    value=IngredientEntry(action="mayInclude", min=0.0, max=0.5),
                )
            ],
            validate=False,
            dry_run=False,
        )

        inventory = client.design_spaces.get_inventory(id=space.id)

        assert isinstance(inventory, DesignSpaceInventory)
        assert all(isinstance(group, DesignSpaceInventoryGroup) for group in inventory.groups)
        assert all(
            isinstance(property_, DesignSpaceInventoryProperty)
            for property_ in inventory.properties
        )
        assert all(isinstance(price, DesignSpaceInventoryPrice) for price in inventory.prices)
        assert all(
            member == seeded_inventory[0].id
            for group in inventory.groups
            for member in group.members
        )
        assert isinstance(inventory.names, dict)
        assert all(
            key in inventory.names
            for key in [
                *(group.key for group in inventory.groups),
                *(property_.key for property_ in inventory.properties),
                *(price.location for price in inventory.prices if price.location is not None),
                seeded_inventory[0].id,
            ]
        )
        assert all(property_.coverage >= 1 for property_ in inventory.properties)
        mean_prices = [price for price in inventory.prices if price.location is None]
        assert len(mean_prices) == 1
        assert mean_prices[0].coverage >= 1
        assert inventory.prices[-1].location is None
    finally:
        with suppress(NotFoundError, BadRequestError):
            client.pricings.delete(id=pricing.id)
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
@builder_not_deployed
def test_get_references_returns_a_reference_set(
    client: Albert, seeded_projects: list[Project]
) -> None:
    """Test reading what references a component of a draft."""
    space = create_space(client, seeded_projects[0].id, "references")
    try:
        references = client.design_spaces.get_references(id=space.id, key="INV1")
        assert isinstance(references, DesignSpaceReferences)
        assert isinstance(references.present, bool)
        assert isinstance(references.defined_at, list)
        assert isinstance(references.references, list)
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)


@ignore_in_ten0
@builder_not_deployed
def test_apply_rejects_a_label_with_an_unknown_member(
    client: Albert, seeded_projects: list[Project]
) -> None:
    """Test that a label naming an inventory item that does not exist is refused."""
    space = create_space(client, seeded_projects[0].id, "beta unknown member")
    try:
        with pytest.raises(AlbertClientError, match="unknown_reference|do not exist"):
            client.design_spaces.apply(
                id=space.id,
                operations=[
                    SetLabelOperation(
                        key="local:ghost",
                        value=LabelDefinition(name="Ghost", members=["INVDOESNOTEXIST1"]),
                    )
                ],
            )
    finally:
        with suppress(NotFoundError):
            client.design_spaces.delete(id=space.id)
