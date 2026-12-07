"""Adding and removing worksheet calculations on a live sheet.

Each test starts from a private sheet without calculations and clears what it adds.
Tenants without worksheet calculations skip the whole module.
"""

from collections.abc import Iterator

import pytest

from albert import Albert
from albert.exceptions import AlbertException
from albert.resources.sheets import CellType, Column, Sheet
from tests.integration.seeding import PrivateSheet, private_sheet

# Builds its own sheet (no seeded_* fixtures); the tests that read a sheet's calculations
# live in test_sheets_calculations.py so the two modules run on different workers.
pytestmark = pytest.mark.xdist_group("sheetcalculationedits")


@pytest.fixture(scope="module")
def editable_sheet(client: Albert, seed_prefix: str) -> Iterator[PrivateSheet]:
    """A private sheet that starts without calculations, for adding and removing them."""
    with private_sheet(client, seed_prefix, "calculation edits") as private:
        yield private


def _clear_calculations(private: PrivateSheet) -> None:
    """Take the attributes' calculations off the sheet, calculated properties first."""
    for attribute_id, name in (
        (private.attribute.id, private.cp_name),
        (private.function_attribute.id, private.function_cp_name),
        (private.attribute.id, private.ib_name),
    ):
        private.sheet.remove_calculation(attribute_id=attribute_id, display_name=name)


def _calculated_rows(sheet: Sheet) -> dict[str, str]:
    sheet.grid = None
    rows = sheet.product_design.rows
    return {r.name: r.row_id for r in rows if r.type == CellType.CALCULATED_PROPERTY}


def _calculation_group(sheet: Sheet):
    groups = sheet.product_design.get_groups(refresh=True)
    return next((g for g in groups if g.name == "Calculated Properties"), None)


def _columns_of(sheet: Sheet, column_type: CellType) -> list[Column]:
    sheet.grid = None
    return [c for c in sheet.columns if c.type == column_type]


def test_add_calculation_brings_what_a_calculated_property_needs(editable_sheet: PrivateSheet):
    """Test that a calculated property comes with its basis, referenced attribute and row."""
    private = editable_sheet
    sheet, attribute_id = private.sheet, private.attribute.id
    try:
        calculations = sheet.add_calculation(
            attribute_id=attribute_id, display_name=private.cp_name
        )

        assert [(c.attribute_id, c.name) for c in calculations.calculated_properties] == [
            (attribute_id, private.cp_name)
        ]
        assert [(c.attribute_id, c.name) for c in calculations.ingredient_bases] == [
            (attribute_id, private.ib_name)
        ]
        assert [a.id for a in calculations.attributes] == [private.source.id]
        assert sheet.get_calculations() == calculations
        basis_columns = _columns_of(sheet, CellType.INGREDIENT_BASIS)
        formula_columns = _columns_of(sheet, CellType.INVENTORY)
        assert [c.name for c in basis_columns] == [private.ib_name] * len(formula_columns)
        assert len(_columns_of(sheet, CellType.RSL)) == 1
        rows = _calculated_rows(sheet)
        assert list(rows) == [private.cp_name]
        assert _calculation_group(sheet).child_row_ids == list(rows.values())
    finally:
        _clear_calculations(private)


def test_add_calculation_twice_changes_nothing(editable_sheet: PrivateSheet):
    """Test that adding a calculation the sheet already has leaves the sheet as it is."""
    private = editable_sheet
    sheet, attribute_id = private.sheet, private.attribute.id
    try:
        first = sheet.add_calculation(attribute_id=attribute_id, display_name=private.cp_name)
        columns = [c.column_id for c in _columns_of(sheet, CellType.INGREDIENT_BASIS)]
        rows = _calculated_rows(sheet)

        second = sheet.add_calculation(attribute_id=attribute_id, display_name=private.cp_name)

        assert second == first
        assert [c.column_id for c in _columns_of(sheet, CellType.INGREDIENT_BASIS)] == columns
        assert _calculated_rows(sheet) == rows
        assert len(_columns_of(sheet, CellType.RSL)) == 1
    finally:
        _clear_calculations(private)


def test_add_calculation_groups_rows_and_adds_a_function_column(editable_sheet: PrivateSheet):
    """Test that calculated properties share one group and a Function filter gets its column."""
    private = editable_sheet
    sheet, attribute_id = private.sheet, private.attribute.id
    try:
        sheet.add_calculation(attribute_id=attribute_id, display_name=private.cp_name)
        sheet.add_calculation(
            attribute_id=private.function_attribute.id, display_name=private.function_cp_name
        )

        rows = _calculated_rows(sheet)
        assert set(rows) == {private.cp_name, private.function_cp_name}
        assert sorted(_calculation_group(sheet).child_row_ids) == sorted(rows.values())
        assert [c.name for c in _columns_of(sheet, CellType.FNC)] == ["Function"]
    finally:
        _clear_calculations(private)


def test_remove_calculation_refuses_a_basis_a_calculated_property_reads(
    editable_sheet: PrivateSheet,
):
    """Test that an ingredient basis stays while a calculated property on the sheet uses it."""
    private = editable_sheet
    sheet, attribute_id = private.sheet, private.attribute.id
    try:
        sheet.add_calculation(attribute_id=attribute_id, display_name=private.cp_name)

        with pytest.raises(AlbertException, match=private.cp_name):
            sheet.remove_calculation(attribute_id=attribute_id, display_name=private.ib_name)

        bases = sheet.get_calculations().ingredient_bases
        assert [c.name for c in bases] == [private.ib_name]
    finally:
        _clear_calculations(private)


def test_remove_calculation_removes_the_row_and_its_empty_group(editable_sheet: PrivateSheet):
    """Test that removing the last calculated property removes its row and group."""
    private = editable_sheet
    sheet, attribute_id = private.sheet, private.attribute.id
    try:
        sheet.add_calculation(attribute_id=attribute_id, display_name=private.cp_name)

        calculations = sheet.remove_calculation(
            attribute_id=attribute_id, display_name=private.cp_name
        )

        assert calculations.calculated_properties == []
        assert [c.name for c in calculations.ingredient_bases] == [private.ib_name]
        assert _calculated_rows(sheet) == {}
        assert _calculation_group(sheet) is None
    finally:
        _clear_calculations(private)


def test_remove_calculation_removes_ingredient_basis_columns(editable_sheet: PrivateSheet):
    """Test that removing an ingredient basis removes its columns and keeps its attributes."""
    private = editable_sheet
    sheet, attribute_id = private.sheet, private.attribute.id
    try:
        sheet.add_calculation(attribute_id=attribute_id, display_name=private.ib_name)

        calculations = sheet.remove_calculation(
            attribute_id=attribute_id, display_name=private.ib_name
        )

        assert calculations.ingredient_bases == []
        assert [a.id for a in calculations.attributes] == [private.source.id]
        assert _columns_of(sheet, CellType.INGREDIENT_BASIS) == []
    finally:
        _clear_calculations(private)


def test_remove_calculation_of_an_absent_formula_changes_nothing(editable_sheet: PrivateSheet):
    """Test that removing a calculation the sheet does not have leaves it as it is."""
    sheet = editable_sheet.sheet
    before = sheet.get_calculations()

    after = sheet.remove_calculation(
        attribute_id=editable_sheet.attribute.id, display_name=editable_sheet.cp_name
    )

    assert after == before
