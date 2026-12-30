import uuid
from collections.abc import Iterator
from contextlib import suppress

import pytest

from albert import Albert
from albert.exceptions import BadRequestError, NotFoundError
from albert.resources.attributes import (
    Attribute,
    AttributeCategory,
    AttributeScope,
    AttributeSearchItem,
    AttributeValue,
    AttributeValuesResponse,
    ExpressionType,
    FormulaMetadata,
    ValidationItem,
)
from albert.resources.data_columns import DataColumn
from albert.resources.inventory import InventoryItem
from albert.resources.locations import Location
from albert.resources.parameter_groups import DataType, EnumValidationValue, Operator
from albert.resources.storage_locations import StorageLocation
from tests.integration.seeding import generate_lot_seeds
from tests.utils.wait import poll_until

pytestmark = pytest.mark.xdist_group("inventory")


def test_attribute_create(client: Albert, seeded_data_columns: list[DataColumn]):
    """Test creating an attribute and verifying the returned ID and category."""
    attribute = Attribute(
        datacolumn_id=seeded_data_columns[0].id,
        category=AttributeCategory.PROPERTY,
        validation=[ValidationItem(datatype=DataType.NUMBER)],
    )
    created = client.attributes.create(attribute=attribute)

    assert created.id is not None
    assert created.id.startswith("ATR")
    assert created.category == AttributeCategory.PROPERTY

    with suppress(NotFoundError):
        client.attributes.delete(id=created.id)


def test_attribute_get_by_id(client: Albert, seeded_attributes: list[Attribute]):
    """Test retrieving an attribute by its ID."""
    target = seeded_attributes[0]
    result = client.attributes.get_by_id(id=target.id)

    assert isinstance(result, Attribute)
    assert result.id == target.id
    assert result.category == AttributeCategory.PROPERTY


def test_attribute_get_by_ids(client: Albert, seeded_attributes: list[Attribute]):
    """Test retrieving multiple attributes by a list of IDs."""
    ids = [a.id for a in seeded_attributes]
    results = client.attributes.get_by_ids(ids=ids)

    assert len(results) == len(seeded_attributes)
    returned_ids = {r.id for r in results}
    for attr_id in ids:
        assert attr_id in returned_ids


def test_attribute_get_all(client: Albert, seeded_attributes: list[Attribute]):
    """Test listing attributes with max_items respects the limit."""
    results = list(client.attributes.get_all(max_items=5))

    assert len(results) <= 5
    for item in results:
        assert isinstance(item, Attribute)
        assert item.id is not None
        assert item.id.startswith("ATR")


def test_attribute_get_all_by_category(client: Albert, seeded_attributes: list[Attribute]):
    """Test get_all filtered by category returns Property attributes."""
    for attr in seeded_attributes:
        fetched = client.attributes.get_by_id(id=attr.id)
        assert fetched.category == AttributeCategory.PROPERTY

    for item in client.attributes.get_all(category=AttributeCategory.PROPERTY, max_items=10):
        assert item.category == AttributeCategory.PROPERTY


def test_attribute_update_reference_name(client: Albert, seeded_attributes: list[Attribute]):
    """Test updating an attribute's reference name."""
    attr = client.attributes.get_by_id(id=seeded_attributes[2].id)
    new_ref_name = f"updated-ref-{uuid.uuid4().hex[:8]}"
    attr.reference_name = new_ref_name

    updated = client.attributes.update(attribute=attr)

    assert updated.reference_name == new_ref_name


def test_attribute_update_validation(client: Albert, seeded_attributes: list[Attribute]):
    """Test updating an attribute's validation rules."""
    attr = client.attributes.get_by_id(id=seeded_attributes[0].id)
    attr.validation = [
        ValidationItem(datatype=DataType.NUMBER, min=0.0, max=100.0, operator=Operator.BETWEEN)
    ]

    updated = client.attributes.update(attribute=attr)

    assert updated.validation is not None
    assert updated.validation[0].datatype == DataType.NUMBER
    assert updated.validation[0].min == 0.0
    assert updated.validation[0].max == 100.0


def test_attribute_update_enum(client: Albert, seeded_attributes: list[Attribute]):
    """Test updating enum values within an attribute's validation."""
    attr = client.attributes.get_by_id(id=seeded_attributes[1].id)
    assert attr.validation is not None
    assert attr.validation[0].datatype == DataType.ENUM

    existing_values = attr.validation[0].value
    assert isinstance(existing_values, list)

    attr.validation[0].value = [
        *existing_values,
        EnumValidationValue(text="Option3"),
    ]

    updated = client.attributes.update(attribute=attr)

    assert updated.validation is not None
    enum_texts = [v.text for v in updated.validation[0].value]
    assert "Option1" in enum_texts
    assert "Option2" in enum_texts
    assert "Option3" in enum_texts


def test_attribute_delete(client: Albert, seeded_data_columns: list[DataColumn]):
    """Test deleting an attribute removes it from the platform."""
    attribute = Attribute(
        datacolumn_id=seeded_data_columns[3].id,
        category=AttributeCategory.PROPERTY,
        validation=[ValidationItem(datatype=DataType.STRING)],
    )
    created = client.attributes.create(attribute=attribute)
    assert created.id is not None

    client.attributes.delete(id=created.id)

    with pytest.raises(NotFoundError):
        client.attributes.get_by_id(id=created.id)


def test_attribute_search(client: Albert, seed_prefix: str, seeded_attributes: list[Attribute]):
    """Test searching attributes returns seeded AttributeSearchItem results."""
    seeded_ids = {a.id for a in seeded_attributes}
    results = poll_until(
        lambda: [
            item
            for item in client.attributes.search(text=seed_prefix, max_items=50)
            if item.id in seeded_ids
        ]
    )

    assert results
    for item in results:
        assert isinstance(item, AttributeSearchItem)
        assert item.id is not None
        assert item.id.startswith("ATR")


def test_attribute_search_by_text(
    client: Albert, seed_prefix: str, seeded_attributes: list[Attribute]
):
    """Test searching attributes by text returns matching seeded results."""
    attr = seeded_attributes[1]
    results = poll_until(
        lambda: [
            item
            for item in client.attributes.search(text=seed_prefix, max_items=50)
            if item.id == attr.id
        ]
    )

    assert results
    assert attr.id in {item.id for item in results}


# --- Formula metadata ---


@pytest.fixture
def formula_data_column(client: Albert) -> Iterator[DataColumn]:
    """A private data column, so each formula test owns a unique attribute."""
    data_column = client.data_columns.create(
        data_column=DataColumn(name=f"TEST - formula {uuid.uuid4()}")
    )
    yield data_column
    with suppress(NotFoundError, BadRequestError):
        client.data_columns.delete(id=data_column.id)


def _ib(source_id: str, **overrides) -> FormulaMetadata:
    fields = {
        "display_name": "Solids Share",
        "expression": f"wt% / sum(wt%) * [{source_id}]",
        "expression_type": ExpressionType.INGREDIENT_BASIS,
        "request_inverse": False,
    }
    return FormulaMetadata(**{**fields, **overrides})


def _cp(**overrides) -> FormulaMetadata:
    fields = {
        "display_name": "Total Solids",
        "expression": "sum(ingredient_basis)",
        "expression_type": ExpressionType.CALCULATED_PROPERTY,
        "request_inverse": False,
    }
    return FormulaMetadata(**{**fields, **overrides})


def _create_attribute(
    client: Albert, data_column: DataColumn, formulas: list[FormulaMetadata] | None = None
) -> Attribute:
    attribute = Attribute(
        datacolumn_id=data_column.id,
        category=AttributeCategory.PROPERTY,
        validation=[ValidationItem(datatype=DataType.NUMBER)],
    )
    if formulas is not None:
        attribute.formula_metadata = formulas
    return client.attributes.create(attribute=attribute)


def test_attribute_create_with_formulas(
    client: Albert, seeded_attributes: list[Attribute], formula_data_column: DataColumn
):
    """Test creating an attribute with an ingredient basis and a calculated property, kept by a name-only update."""
    formulas = [_ib(seeded_attributes[0].id), _cp()]
    created = _create_attribute(client, formula_data_column, formulas)
    try:
        assert client.attributes.get_by_id(id=created.id).formula_metadata == formulas

        fetched = client.attributes.get_by_id(id=created.id)
        fetched.reference_name = f"TEST - formula {uuid.uuid4()}"
        updated = client.attributes.update(attribute=fetched)

        assert updated.reference_name == fetched.reference_name
        assert updated.formula_metadata == formulas
    finally:
        with suppress(NotFoundError):
            client.attributes.delete(id=created.id)


def test_attribute_rejects_a_second_formula_of_the_same_kind(
    client: Albert, seeded_attributes: list[Attribute], formula_data_column: DataColumn
):
    """Test that an attribute holds one ingredient basis and one calculated property."""
    source_id = seeded_attributes[0].id
    with pytest.raises(BadRequestError, match="would be the second"):
        _create_attribute(
            client,
            formula_data_column,
            [
                _ib(source_id),
                _ib(
                    source_id,
                    display_name="PHR",
                    expression='wt% / sum(wt% WHERE Function = "Resin") * 100',
                ),
            ],
        )
    with pytest.raises(BadRequestError, match="would be the second"):
        _create_attribute(
            client,
            formula_data_column,
            [
                _cp(),
                _cp(
                    display_name="Weighted Solids",
                    expression=f"sum(wt% * [{source_id}]) / sum(wt%)",
                ),
            ],
        )


def test_attribute_update_appends_formula_and_keeps_existing(
    client: Albert, seeded_attributes: list[Attribute], formula_data_column: DataColumn
):
    """Test adding a calculated property to an attribute with only an ingredient basis keeps the basis."""
    basis = _ib(seeded_attributes[0].id)
    created = _create_attribute(client, formula_data_column, [basis])
    try:
        attribute = client.attributes.get_by_id(id=created.id)
        attribute.formula_metadata = [*(attribute.formula_metadata or []), _cp()]

        updated = client.attributes.update(attribute=attribute)

        assert updated.formula_metadata == [basis, _cp()]
    finally:
        with suppress(NotFoundError):
            client.attributes.delete(id=created.id)


def test_attribute_update_renames_removes_and_clears_formulas(
    client: Albert, seeded_attributes: list[Attribute], formula_data_column: DataColumn
):
    """Test renaming one formula, removing one, then clearing all formulas."""
    basis = _ib(seeded_attributes[0].id)
    created = _create_attribute(client, formula_data_column, [basis, _cp()])
    try:
        renamed = client.attributes.update(
            attribute=Attribute(
                id=created.id, formula_metadata=[basis, _cp(display_name="Solids")]
            )
        )
        assert renamed.formula_metadata == [basis, _cp(display_name="Solids")]

        removed = client.attributes.update(
            attribute=Attribute(id=created.id, formula_metadata=[_cp(display_name="Solids")])
        )
        assert removed.formula_metadata == [_cp(display_name="Solids")]

        cleared = client.attributes.update(attribute=Attribute(id=created.id, formula_metadata=[]))
        assert not cleared.formula_metadata
    finally:
        with suppress(NotFoundError):
            client.attributes.delete(id=created.id)


def test_attribute_update_formulas_and_reference_name_together(
    client: Albert, seeded_attributes: list[Attribute], formula_data_column: DataColumn
):
    """Test one update that adds the first formula and changes the reference name."""
    created = _create_attribute(client, formula_data_column)
    try:
        assert not created.formula_metadata
        new_name = f"TEST - formula {uuid.uuid4()}"
        basis = _ib(seeded_attributes[0].id)

        updated = client.attributes.update(
            attribute=Attribute(id=created.id, reference_name=new_name, formula_metadata=[basis])
        )

        assert updated.reference_name == new_name
        assert updated.formula_metadata == [basis]
    finally:
        with suppress(NotFoundError):
            client.attributes.delete(id=created.id)


# --- Attribute Values ---


def test_attribute_add_values(
    client: Albert,
    seeded_attributes: list[Attribute],
    seeded_inventory: list[InventoryItem],
):
    """Test add_values sets reference values and handles duplicates without error."""
    inventory = seeded_inventory[0]
    attr = seeded_attributes[0]

    values = [AttributeValue(attributeId=attr.id, referenceValue=42.0)]
    result = client.attributes.add_values(parent_id=inventory.id, values=values)

    assert isinstance(result, AttributeValuesResponse)
    assert result.parent_id == inventory.id
    assert len(result.attributes) == 1
    assert result.attributes[0].id == attr.id
    assert result.attributes[0].reference_value == 42.0

    # Calling add_values again with the same attribute should update, not raise
    result2 = client.attributes.add_values(
        parent_id=inventory.id,
        values=[AttributeValue(attributeId=attr.id, referenceValue=99.0)],
    )
    assert result2.attributes[0].reference_value == 99.0

    client.attributes.clear_values(parent_id=inventory.id)


def test_attribute_get_values_scope_self(
    client: Albert,
    seeded_attributes: list[Attribute],
    seeded_inventory: list[InventoryItem],
):
    """Test get_values with scope=SELF returns only the parent entity's values."""
    inventory = seeded_inventory[0]
    attr = seeded_attributes[0]

    client.attributes.add_values(
        parent_id=inventory.id,
        values=[AttributeValue(attributeId=attr.id, referenceValue=10.0)],
    )

    results = list(client.attributes.get_values(parent_id=inventory.id, scope=AttributeScope.SELF))

    assert len(results) >= 1
    parent_ids = [r.parent_id for r in results]
    assert inventory.id in parent_ids

    client.attributes.clear_values(parent_id=inventory.id)


def test_attribute_get_values_scope_all(
    client: Albert,
    seeded_attributes: list[Attribute],
    seeded_inventory: list[InventoryItem],
    seeded_storage_locations: list[StorageLocation],
    seeded_locations: list[Location],
):
    """Test get_values with scope=ALL returns values for inventory and its lots."""
    inventory = seeded_inventory[0]
    attr = seeded_attributes[0]
    # Clearing values with scope=ALL drops the lots that held values from lot search,
    # so the lot value goes on a private lot, never on a shared seeded lot.
    lot = client.lots.create(
        lots=[
            generate_lot_seeds(
                seeded_inventory=seeded_inventory,
                seeded_storage_locations=seeded_storage_locations,
                seeded_locations=seeded_locations,
            )[0]
        ]
    )[0]
    try:
        client.attributes.add_values(
            parent_id=inventory.id,
            values=[AttributeValue(attributeId=attr.id, referenceValue=5.0)],
        )
        client.attributes.add_values(
            parent_id=lot.id,
            values=[AttributeValue(attributeId=attr.id, referenceValue=7.5)],
        )

        results = list(
            client.attributes.get_values(parent_id=inventory.id, scope=AttributeScope.ALL)
        )
        parent_ids = {r.parent_id for r in results}

        assert inventory.id in parent_ids
        assert lot.id in parent_ids
    finally:
        client.attributes.clear_values(parent_id=inventory.id, scope=AttributeScope.ALL)
        with suppress(NotFoundError):
            client.lots.delete(id=lot.id)


def test_attribute_get_by_parent_ids(
    client: Albert,
    seeded_attributes: list[Attribute],
    seeded_inventory: list[InventoryItem],
):
    """Test get_by_parent_ids returns values for multiple parent entities."""
    inv1 = seeded_inventory[0]
    inv2 = seeded_inventory[1]
    attr = seeded_attributes[0]

    client.attributes.add_values(
        parent_id=inv1.id, values=[AttributeValue(attributeId=attr.id, referenceValue=1.0)]
    )
    client.attributes.add_values(
        parent_id=inv2.id, values=[AttributeValue(attributeId=attr.id, referenceValue=2.0)]
    )

    try:
        results = client.attributes.get_by_parent_ids(parent_ids=[inv1.id, inv2.id])
        returned_ids = {r.parent_id for r in results}
        assert inv1.id in returned_ids
        assert inv2.id in returned_ids
    finally:
        client.attributes.clear_values(parent_id=inv1.id)
        client.attributes.clear_values(parent_id=inv2.id)


def test_attribute_delete_values(
    client: Albert,
    seeded_attributes: list[Attribute],
    seeded_inventory: list[InventoryItem],
):
    """Test delete_values removes only the specified attribute values."""
    inventory = seeded_inventory[0]
    attr0 = seeded_attributes[0]
    attr1 = seeded_attributes[2]

    client.attributes.add_values(
        parent_id=inventory.id,
        values=[
            AttributeValue(attributeId=attr0.id, referenceValue=1.0),
            AttributeValue(attributeId=attr1.id, referenceValue="hello"),
        ],
    )

    client.attributes.delete_values(parent_id=inventory.id, attribute_ids=[attr0.id])

    results = list(client.attributes.get_values(parent_id=inventory.id))
    remaining_ids = {a.id for r in results for a in r.attributes}

    assert attr0.id not in remaining_ids
    assert attr1.id in remaining_ids

    client.attributes.clear_values(parent_id=inventory.id)


def test_attribute_clear_values(
    client: Albert,
    seeded_attributes: list[Attribute],
    seeded_inventory: list[InventoryItem],
):
    """Test clear_values removes all attribute values from a parent entity."""
    inventory = seeded_inventory[0]
    attr = seeded_attributes[0]

    client.attributes.add_values(
        parent_id=inventory.id,
        values=[AttributeValue(attributeId=attr.id, referenceValue=99.0)],
    )

    client.attributes.clear_values(parent_id=inventory.id)

    results = list(client.attributes.get_values(parent_id=inventory.id))
    assert all(len(r.attributes) == 0 for r in results)


def test_volume_inventory_density_attribute_value_locked(
    client: Albert,
    seeded_inventory: list[InventoryItem],
):
    """Test get_values on a seeded volume inventory item contains an attribute with locked_at_creation=True."""
    volume_item = seeded_inventory[4]
    results = list(client.attributes.get_values(parent_id=volume_item.id))
    assert len(results) >= 1
    all_attrs = [a for r in results for a in r.attributes]
    locked_attrs = [a for a in all_attrs if a.locked_at_creation is True]
    assert len(locked_attrs) >= 1
