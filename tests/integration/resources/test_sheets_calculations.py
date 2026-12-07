"""Calculated property rows and ingredient basis columns on a live sheet.

The module builds one private sheet with an ingredient basis and a calculated property.
Tenants without worksheet calculations skip the whole module.
"""

from collections.abc import Iterator
from dataclasses import dataclass

import pytest

from albert import Albert
from albert.exceptions import AlbertHTTPError
from albert.resources.attributes import (
    Attribute,
)
from albert.resources.sheets import (
    Cell,
    CellColor,
    CellType,
    Sheet,
)
from tests.integration.seeding import (
    SHEET_CALCULATIONS_NOT_ENABLED,
    add_calculated_property_row,
    enable_sheet_calculations,
    private_sheet,
    save_calculated_property_value,
)

# Builds its own sheet (no seeded_* fixtures); the tests that edit a sheet's calculations
# live in test_sheets_calculation_edits.py so the two modules run on different workers.
pytestmark = pytest.mark.xdist_group("sheetcalculations")

_CP_VALUE = 42.5


@dataclass
class CalculationsSheet:
    sheet: Sheet
    attribute: Attribute
    ib_name: str
    cp_name: str
    cpr_row_id: str
    formula_column_id: str
    """The formulation column holding the stored calculated property value."""
    formula_inventory_id: str
    ingredient_ids: list[str]


@pytest.fixture(scope="module")
def calculations_sheet(client: Albert, seed_prefix: str) -> Iterator[CalculationsSheet]:
    """A private sheet with two formulations, an ingredient basis and a calculated property."""
    with private_sheet(client, seed_prefix, "calculations") as private:
        sheet, attribute, formulas = private.sheet, private.attribute, private.formulas
        try:
            enable_sheet_calculations(
                client.session,
                sheet_id=sheet.id,
                attribute=attribute,
                ingredient_basis_name=private.ib_name,
                calculated_property_name=private.cp_name,
            )
            cpr_row_id = add_calculated_property_row(
                client.session,
                design_id=sheet.product_design.id,
                name=private.cp_name,
                attribute_id=attribute.id,
            )
        except AlbertHTTPError as e:
            pytest.skip(f"{SHEET_CALCULATIONS_NOT_ENABLED}: {e}")
        sheet.grid = None
        sheet.product_design.group_rows(name="Calculated Properties", child_row_ids=[cpr_row_id])

        # The worksheet stores a calculated property value after computing it in the
        # browser; store one for the first formulation the same way.
        save_calculated_property_value(
            client.session,
            design_id=sheet.product_design.id,
            row_id=cpr_row_id,
            column_id=formulas[0].column_id,
            inventory_id=formulas[0].inventory_id,
            attribute_id=attribute.id,
            value=_CP_VALUE,
        )
        sheet.grid = None

        yield CalculationsSheet(
            sheet=sheet,
            attribute=attribute,
            ib_name=private.ib_name,
            cp_name=private.cp_name,
            cpr_row_id=cpr_row_id,
            formula_column_id=formulas[0].column_id,
            formula_inventory_id=formulas[0].inventory_id,
            ingredient_ids=private.ingredient_ids,
        )


def _row_id_for(sheet: Sheet, inventory_id: str) -> str:
    return next(
        row.row_id for row in sheet.product_design.rows if row.inventory_id == inventory_id
    )


def _cell_at(sheet: Sheet, *, column_id: str, row_id: str) -> Cell:
    cells = sheet.get_column(column_id=column_id).cells
    return next(c for c in cells if isinstance(c, Cell) and c.row_id == row_id)


def test_get_calculations(calculations_sheet: CalculationsSheet):
    """Test that a sheet lists its ingredient basis, calculated property and attribute."""
    attribute_id = calculations_sheet.attribute.id

    calculations = calculations_sheet.sheet.get_calculations()

    assert [(c.attribute_id, c.name) for c in calculations.ingredient_bases] == [
        (attribute_id, calculations_sheet.ib_name)
    ]
    assert [(c.attribute_id, c.name) for c in calculations.calculated_properties] == [
        (attribute_id, calculations_sheet.cp_name)
    ]
    assert [a.id for a in calculations.attributes] == [attribute_id]


def test_ingredient_basis_columns_have_no_inventory_id(calculations_sheet: CalculationsSheet):
    """Test that ingredient basis columns are listed, typed, and carry no inventory ID."""
    sheet = calculations_sheet.sheet
    sheet.grid = None

    formula_columns = [c for c in sheet.columns if c.type == CellType.INVENTORY]
    basis_columns = [c for c in sheet.columns if c.type == CellType.INGREDIENT_BASIS]

    assert len(basis_columns) == len(formula_columns)
    assert {c.name for c in basis_columns} == {calculations_sheet.ib_name}
    assert [c.inventory_id for c in basis_columns] == [None] * len(basis_columns)
    assert all(c.inventory_id.startswith("INV") for c in formula_columns)
    basis_cells = [c for column in basis_columns for c in column.cells if isinstance(c, Cell)]
    assert basis_cells
    assert {c.inventory_id for c in basis_cells} == {None}


def test_calculated_property_row_is_typed(calculations_sheet: CalculationsSheet):
    """Test that the calculated property row is recognised by type and display name."""
    sheet = calculations_sheet.sheet
    sheet.grid = None

    row = next(r for r in sheet.product_design.rows if r.row_id == calculations_sheet.cpr_row_id)

    assert row.type == CellType.CALCULATED_PROPERTY
    assert row.name == calculations_sheet.cp_name
    assert row.inventory_id is None


def test_formula_column_exposes_cp_reference_values(
    client: Albert, calculations_sheet: CalculationsSheet
):
    """Test that a formulation column carries the formula's calculated property values."""
    sheet = calculations_sheet.sheet
    grid = client.session.get(f"/api/v3/worksheet/{sheet.product_design.id}/products/grid").json()
    formula = next(
        f for f in grid["Formulas"] if f.get("colId") == calculations_sheet.formula_column_id
    )
    if "cpReferenceValues" not in formula:
        pytest.skip("calculated property reference values are not available on this tenant")
    sheet.grid = None

    column = sheet.get_column(column_id=calculations_sheet.formula_column_id)

    assert column.cp_reference_values == {calculations_sheet.attribute.id: str(_CP_VALUE)}


def test_update_cells_never_writes_calculated_cells(calculations_sheet: CalculationsSheet):
    """Test that a mixed write saves ordinary cells and returns calculated ones unwritten."""
    sheet = calculations_sheet.sheet
    sheet.grid = None
    column_id = calculations_sheet.formula_column_id
    ingredient_row_id = _row_id_for(sheet, calculations_sheet.ingredient_ids[0])
    basis_column_id = next(
        c.column_id for c in sheet.columns if c.type == CellType.INGREDIENT_BASIS
    )
    amount = _cell_at(sheet, column_id=column_id, row_id=ingredient_row_id)
    cp = _cell_at(sheet, column_id=column_id, row_id=calculations_sheet.cpr_row_id)
    basis = _cell_at(sheet, column_id=basis_column_id, row_id=ingredient_row_id)

    with pytest.warns(UserWarning, match="retrying will not write them"):
        updated, failed = sheet.update_cells(
            cells=[
                amount.model_copy(update={"value": "55"}),
                cp.model_copy(update={"value": "99"}),
                basis.model_copy(update={"value": "99"}),
            ]
        )

    assert [(c.row_id, c.column_id) for c in updated] == [(ingredient_row_id, column_id)]
    assert [(c.row_id, c.column_id) for c in failed] == [
        (calculations_sheet.cpr_row_id, column_id),
        (ingredient_row_id, basis_column_id),
    ]
    sheet.grid = None
    assert _cell_at(sheet, column_id=column_id, row_id=ingredient_row_id).value == "55"
    assert _cell_at(sheet, column_id=column_id, row_id=cp.row_id).value == cp.value
    assert _cell_at(sheet, column_id=basis_column_id, row_id=basis.row_id).value == basis.value


def test_update_cells_never_writes_hand_built_calculated_cells(
    calculations_sheet: CalculationsSheet,
):
    """Test that calculated cells built without the sheet's types are still not written."""
    sheet = calculations_sheet.sheet
    sheet.grid = None
    design_id = sheet.product_design.id
    column_id = calculations_sheet.formula_column_id
    ingredient_row_id = _row_id_for(sheet, calculations_sheet.ingredient_ids[0])
    basis_column_id = next(
        c.column_id for c in sheet.columns if c.type == CellType.INGREDIENT_BASIS
    )
    stored_cp = _cell_at(sheet, column_id=column_id, row_id=calculations_sheet.cpr_row_id)
    stored_basis = _cell_at(sheet, column_id=basis_column_id, row_id=ingredient_row_id)
    cp = Cell(
        colId=column_id,
        rowId=calculations_sheet.cpr_row_id,
        type=CellType.INVENTORY,
        design_id=design_id,
        value="99",
    )
    basis = Cell(
        colId=basis_column_id,
        rowId=ingredient_row_id,
        type=CellType.INVENTORY,
        design_id=design_id,
        value="99",
    )

    with pytest.warns(UserWarning, match="retrying will not write them"):
        updated, failed = sheet.update_cells(cells=[cp, basis])

    assert (updated, failed) == ([], [cp, basis])
    sheet.grid = None
    assert _cell_at(sheet, column_id=column_id, row_id=cp.row_id).value == stored_cp.value
    assert (
        _cell_at(sheet, column_id=basis_column_id, row_id=basis.row_id).value == stored_basis.value
    )


def test_recolor_cells_colors_calculated_cells(calculations_sheet: CalculationsSheet):
    """Test that recoloring a calculated property row and an ingredient basis column colors them."""
    sheet = calculations_sheet.sheet
    sheet.grid = None
    cpr_row = next(r for r in sheet.rows if r.row_id == calculations_sheet.cpr_row_id)
    basis_column = next(c for c in sheet.columns if c.type == CellType.INGREDIENT_BASIS)
    ingredient_row_id = _row_id_for(sheet, calculations_sheet.ingredient_ids[0])

    _, row_failed = cpr_row.recolor_cells(CellColor.YELLOW)
    _, column_failed = basis_column.recolor_cells(CellColor.BLUE)

    assert row_failed == []
    assert column_failed == []
    sheet.grid = None
    cp = _cell_at(
        sheet, column_id=calculations_sheet.formula_column_id, row_id=calculations_sheet.cpr_row_id
    )
    basis = _cell_at(sheet, column_id=basis_column.column_id, row_id=ingredient_row_id)
    assert cp.format.get("bgColor") == CellColor.YELLOW.value
    assert basis.format.get("bgColor") == CellColor.BLUE.value


def test_reorder_columns_keeps_ingredient_basis_with_formulas(
    calculations_sheet: CalculationsSheet,
):
    """Test reordering formulation columns on a sheet with ingredient basis columns."""
    sheet = calculations_sheet.sheet
    sheet.grid = None
    columns = sheet.columns
    formula_ids = [c.column_id for c in columns if c.type == CellType.INVENTORY]
    basis_ids = [c.column_id for c in columns if c.type == CellType.INGREDIENT_BASIS]
    others = [
        c.column_id
        for c in columns
        if c.column_id not in formula_ids and c.column_id not in basis_ids
    ]
    requested = [*others, *reversed(formula_ids)]

    # Every column listed, ingredient basis columns at the end, as from sheet.columns.
    sheet.reorder_columns(column_ids=[*requested, *basis_ids])

    sheet.grid = None
    after = sheet.columns
    assert [c.column_id for c in after if c.type != CellType.INGREDIENT_BASIS] == requested
    assert sorted(c.column_id for c in after if c.type == CellType.INGREDIENT_BASIS) == sorted(
        basis_ids
    )
    # Each ingredient basis column still follows a formulation column.
    assert all(
        after[i - 1].type == CellType.INVENTORY
        for i, c in enumerate(after)
        if c.type == CellType.INGREDIENT_BASIS
    )


def test_formula_exposes_stored_calculated_property_values(
    client: Albert, calculations_sheet: CalculationsSheet
):
    """Test that a formula's stored calculated property values are read with the item."""
    inventory_id = calculations_sheet.formula_inventory_id
    stored = client.session.get(f"/api/v3/inventories/{inventory_id}").json()
    if not stored.get("calculatedProperties"):
        pytest.skip("stored calculated property values are not available on this tenant")

    item = client.inventory.get_by_id(id=inventory_id)

    value = item.calculated_properties[calculations_sheet.attribute.id]
    assert value.value == _CP_VALUE
    assert value.updated_at


def _pin_layout(sheet: Sheet) -> list[tuple[str, str | None]]:
    sheet.grid = None
    return [(c.column_id, c.pinned) for c in sheet.columns]


def test_pin_columns_skips_ingredient_basis_columns(calculations_sheet: CalculationsSheet):
    """Test that pinning or unpinning an ingredient basis column alone changes nothing."""
    sheet = calculations_sheet.sheet
    before = _pin_layout(sheet)
    basis_id = next(c.column_id for c in sheet.columns if c.type == CellType.INGREDIENT_BASIS)

    with pytest.warns(UserWarning, match=basis_id) as record:
        sheet.pin_columns(col_ids=[basis_id], side="left")
    with pytest.warns(UserWarning, match=basis_id):
        sheet.unpin_columns(col_ids=[basis_id])

    assert _pin_layout(sheet) == before
    assert record[0].filename == __file__


def test_pin_columns_keeps_ingredient_basis_with_its_formulation_column(
    calculations_sheet: CalculationsSheet,
):
    """Test that a pinned, then unpinned, formulation column keeps its ingredient basis beside it."""
    sheet = calculations_sheet.sheet
    formula_id = calculations_sheet.formula_column_id

    def formula_and_next() -> tuple[tuple[str, str | None], tuple[str, str | None]]:
        layout = _pin_layout(sheet)
        i = next(i for i, (col_id, _) in enumerate(layout) if col_id == formula_id)
        return layout[i], layout[i + 1]

    _, (basis_id, _) = formula_and_next()
    assert next(c for c in sheet.columns if c.column_id == basis_id).type == (
        CellType.INGREDIENT_BASIS
    )
    try:
        sheet.pin_columns(col_ids=[formula_id], side="left")
        pinned_formula, pinned_next = formula_and_next()
    finally:
        sheet.unpin_columns(col_ids=[formula_id])
    unpinned_formula, unpinned_next = formula_and_next()

    assert (pinned_formula, pinned_next[0]) == ((formula_id, "left"), basis_id)
    assert (unpinned_formula, unpinned_next[0]) == ((formula_id, None), basis_id)
