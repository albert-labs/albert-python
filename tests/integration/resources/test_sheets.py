from contextlib import suppress

import pandas as pd
import pytest

from albert import Albert
from albert.core.shared.models.base import EntityLink
from albert.exceptions import AlbertException, BadRequestError, NotFoundError
from albert.resources.inventory import InventoryItem
from albert.resources.locations import Location
from albert.resources.parameter_groups import ParameterGroup, ParameterValue, PGType
from albert.resources.parameters import Parameter, ParameterCategory
from albert.resources.projects import Project
from albert.resources.sheets import (
    AppRowValue,
    Cell,
    CellType,
    Column,
    Component,
    DesignType,
    FormulationSpec,
    Row,
    RowPosition,
    Sheet,
)

pytestmark = pytest.mark.xdist_group("sheets")


def _formulation_column(sheet: Sheet, product: InventoryItem) -> Column:
    return sheet.get_column(inventory_id=product.id)


def _inventory_cells(column: Column) -> list[Cell]:
    return [
        cell
        for cell in column.cells
        if isinstance(cell, Cell)
        and cell.type == CellType.INVENTORY
        and cell.row_type == CellType.INVENTORY
        and cell.value not in (None, "")
    ]


def _apps_values(sheet: Sheet, column_id: str) -> dict[CellType, str]:
    """Read a column's Apps cells fresh from the server, keyed by row type."""
    sheet.grid = None
    return {
        cell.row_type: cell.value
        for cell in sheet.get_column(column_id=column_id).cells
        if isinstance(cell, Cell) and cell.design_id == sheet.app_design.id
    }


def _cleanup_process_group(client: Albert, sheet: Sheet, row_id: str):
    with suppress(NotFoundError, BadRequestError):
        client.session.delete(
            f"/api/v3/designs/{sheet.process_design.id}/rows", json=[{"rowId": row_id}]
        )
    sheet.grid = None


@pytest.fixture
def private_parameter_group_factory(client: Albert, seed_prefix: str):
    parameters = []
    groups = []

    def _create(label: str):
        group_parameters = []
        for idx in range(2):
            parameter = client.parameters.create(
                parameter=Parameter(name=f"{seed_prefix} - {label} {idx}")
            )
            parameters.append(parameter)
            group_parameters.append(parameter)
        group = client.parameter_groups.create(
            parameter_group=ParameterGroup(
                name=f"{seed_prefix} - {label} group",
                type=PGType.GENERAL,
                parameters=[
                    ParameterValue(id=parameter.id, category=ParameterCategory.NORMAL, value="1")
                    for parameter in group_parameters
                ],
            )
        )
        groups.append(group)
        return group

    yield _create

    for group in reversed(groups):
        with suppress(NotFoundError, BadRequestError):
            client.parameter_groups.delete(id=group.id)
    for parameter in reversed(parameters):
        with suppress(NotFoundError, BadRequestError):
            client.parameters.delete(id=parameter.id)


@pytest.fixture
def private_parameter_group(private_parameter_group_factory):
    return private_parameter_group_factory("row delete")


def test_get_test_sheet(seeded_sheet: Sheet):
    assert isinstance(seeded_sheet, Sheet)
    seeded_sheet.rename(new_name="test renamed")
    assert seeded_sheet.name == "test renamed"
    seeded_sheet.rename(new_name="test")
    assert seeded_sheet.name == "test"
    assert isinstance(seeded_sheet.grid, pd.DataFrame)


def test_formulation_column_names_use_display_name(
    seeded_sheet: Sheet, seeded_products: list[InventoryItem]
):
    assert seeded_products, "Expected a seeded formulation on the sheet"
    mapping = {f.id: f.name for f in seeded_sheet.formulations}
    matched = False
    for col in seeded_sheet.columns:
        if col.inventory_id in mapping:
            matched = True
            assert col.name == mapping[col.inventory_id]
    assert matched, "No formulation columns found"


def test_add_formulation_lifecycle(
    seed_prefix: str,
    seeded_sheet: Sheet,
    seeded_inventory,
):
    """Test clear-and-reuse of a private formulation column, then patching its cells."""
    name = f"{seed_prefix} - formulation lifecycle"
    components_with_bounds = [
        Component(inventory_item=seeded_inventory[0], amount=33.1, min_value=0, max_value=50),
        Component(inventory_item=seeded_inventory[1], amount=66.9, min_value=50, max_value=100),
    ]

    new_col = seeded_sheet.add_formulation(
        formulation_name=name,
        components=components_with_bounds,
        enforce_order=True,
    )
    assert isinstance(new_col, Column)

    reused = seeded_sheet.add_formulation(
        formulation_name=name,
        components=components_with_bounds,
        enforce_order=True,
        clear=True,
    )
    assert reused.column_id == new_col.column_id

    component_map = {c.inventory_item.id: c for c in components_with_bounds}
    row_id_to_inv_id = {row.row_id: row.inventory_id for row in seeded_sheet.product_design.rows}

    found_cells = 0
    for cell in reused.cells:
        if cell.type == "INV" and cell.row_type == "INV":
            inv_id = row_id_to_inv_id.get(cell.row_id)
            if not inv_id or inv_id not in component_map:
                continue
            if cell.value in (None, ""):
                continue

            component = component_map[inv_id]
            assert float(cell.value) == float(component.amount)
            assert float(cell.min_value) == float(component.min_value)
            assert float(cell.max_value) == float(component.max_value)
            found_cells += 1
        elif cell.row_type == "TOT":
            assert cell.value == "100"

    assert found_cells == len(components_with_bounds)

    expected_values = {}
    updated_cells = []
    for idx, cell in enumerate(_inventory_cells(reused)[:2]):
        base_value = float(cell.value)
        base_min = float(cell.min_value) if cell.min_value is not None else 0.0
        base_max = float(cell.max_value) if cell.max_value is not None else base_value
        new_value = round(base_value + 5 + idx, 3)
        # max must stay >= both the current and the new value; the API
        # applies max patches before value patches.
        new_max = round(max(base_max, base_value, new_value) + 2.5, 3)
        new_min = round(min(base_min + 1.5, new_value), 3)
        expected_values[cell.row_id] = (new_value, new_min, new_max)
        updated_cells.append(
            cell.model_copy(
                update={
                    "value": f"{new_value}",
                    "min_value": f"{new_min}",
                    "max_value": f"{new_max}",
                }
            )
        )

    updated, failed = seeded_sheet.update_cells(cells=updated_cells)
    assert failed == []
    assert {(c.row_id, c.column_id) for c in updated} == {
        (c.row_id, c.column_id) for c in updated_cells
    }

    refreshed = {
        cell.row_id: cell
        for cell in _inventory_cells(seeded_sheet.get_column(column_id=reused.column_id))
        if cell.row_id in expected_values
    }
    assert set(refreshed) == set(expected_values)
    for row_id, (value, min_value, max_value) in expected_values.items():
        assert float(refreshed[row_id].value) == pytest.approx(value)
        assert float(refreshed[row_id].min_value) == pytest.approx(min_value)
        assert float(refreshed[row_id].max_value) == pytest.approx(max_value)


def test_add_formulations_builds_columns_with_shared_rows(
    seed_prefix: str,
    seeded_sheet: Sheet,
    seeded_inventory: list[InventoryItem],
):
    """Test building several formulations at once, sharing ingredient rows."""
    name_a = f"{seed_prefix} - bulk formulation A"
    name_b = f"{seed_prefix} - bulk formulation B"
    shared = seeded_inventory[0]
    only_a = seeded_inventory[1]
    only_b = seeded_inventory[2]

    columns = seeded_sheet.add_formulations(
        formulations=[
            FormulationSpec(
                name=name_a,
                components=[
                    Component(inventory_item=shared, amount=70.0),
                    Component(inventory_item=only_a, amount=30.0),
                ],
            ),
            FormulationSpec(
                name=name_b,
                components=[
                    Component(inventory_item=shared, amount=55.0),
                    Component(inventory_item=only_b, amount=45.0),
                ],
            ),
        ]
    )

    assert [column.name for column in columns] == [name_a, name_b]
    assert all(isinstance(column, Column) for column in columns)

    # Read back fresh from the server rather than the in-memory cache.
    seeded_sheet.grid = None
    columns = [seeded_sheet.get_column(column_id=column.column_id) for column in columns]

    row_id_to_inv_id = {row.row_id: row.inventory_id for row in seeded_sheet.product_design.rows}
    amounts_by_column = []
    for column in columns:
        amounts = {}
        for cell in column.cells:
            if not isinstance(cell, Cell):
                continue
            if cell.type == CellType.INVENTORY and cell.row_type == CellType.INVENTORY:
                if cell.value in (None, ""):
                    continue
                amounts[row_id_to_inv_id[cell.row_id]] = float(cell.value)
            elif cell.row_type == CellType.TOTAL:
                assert float(cell.value) == pytest.approx(100.0)
        amounts_by_column.append(amounts)

    assert amounts_by_column[0] == {shared.id: 70.0, only_a.id: 30.0}
    assert amounts_by_column[1] == {shared.id: 55.0, only_b.id: 45.0}

    # The shared ingredient occupies the same single row in both formulations.
    rows_a = {cell.row_id for cell in _inventory_cells(columns[0])}
    rows_b = {cell.row_id for cell in _inventory_cells(columns[1])}
    assert len(rows_a & rows_b) == 1


def test_add_formulations_enforce_order_follows_component_order(
    seed_prefix: str,
    seeded_sheet: Sheet,
    seeded_inventory: list[InventoryItem],
):
    """Test that ordered bulk builds arrange ingredient rows in component order."""
    first = seeded_inventory[1]
    second = seeded_inventory[0]

    columns = seeded_sheet.add_formulations(
        enforce_order=True,
        formulations=[
            FormulationSpec(
                name=f"{seed_prefix} - bulk ordered",
                components=[
                    Component(inventory_item=first, amount=60.0),
                    Component(inventory_item=second, amount=40.0),
                ],
            )
        ],
    )
    assert len(columns) == 1

    # Read back fresh from the server rather than the in-memory cache.
    seeded_sheet.grid = None
    column = seeded_sheet.get_column(column_id=columns[0].column_id)

    row_id_to_inv_id = {row.row_id: row.inventory_id for row in seeded_sheet.product_design.rows}
    row_order = [row.row_id for row in seeded_sheet.product_design.rows]
    ordered_inventory = [
        row_id_to_inv_id[cell.row_id]
        for cell in sorted(_inventory_cells(column), key=lambda cell: row_order.index(cell.row_id))
    ]
    assert ordered_inventory == [first.id, second.id]
    assert {float(cell.value) for cell in _inventory_cells(column)} == {60.0, 40.0}


def test_add_formulations_enforce_order_keeps_total_last_on_new_sheet(
    client: Albert,
    seed_prefix: str,
    seeded_inventory: list[InventoryItem],
):
    """Test that an ordered bulk build on a new sheet keeps the Total row last."""
    first, second, third = seeded_inventory[0], seeded_inventory[1], seeded_inventory[2]
    location = client.locations.create(
        location=Location(
            name=f"{seed_prefix} - ordered new sheet",
            latitude=40.7,
            longitude=-74.0,
            address="1 Main St",
            country="US",
        )
    )
    project = None
    try:
        project = client.projects.create(
            project=Project(
                description=f"{seed_prefix} - ordered new sheet",
                locations=[EntityLink(id=location.id)],
            )
        )
        worksheet = client.worksheets.setup_worksheet(project_id=project.id, add_sheet=True)
        sheet = worksheet.sheets[0]
        assert [row.type for row in sheet.product_design.rows] == [CellType.TOTAL]

        sheet.add_formulations(
            enforce_order=True,
            formulations=[
                FormulationSpec(
                    name=f"{seed_prefix} - ordered new sheet A",
                    components=[
                        Component(inventory_item=first, amount=60.0),
                        Component(inventory_item=second, amount=40.0),
                    ],
                ),
                FormulationSpec(
                    name=f"{seed_prefix} - ordered new sheet B",
                    components=[
                        Component(inventory_item=second, amount=30.0),
                        Component(inventory_item=third, amount=70.0),
                    ],
                ),
            ],
        )

        # Read back fresh from the server rather than the in-memory cache.
        sheet.grid = None
        rows = sheet.product_design.rows
        assert [(row.type, row.inventory_id) for row in rows[:-1]] == [
            (CellType.INVENTORY, first.id),
            (CellType.INVENTORY, second.id),
            (CellType.INVENTORY, third.id),
        ]
        assert rows[-1].type == CellType.TOTAL
    finally:
        if project is not None:
            with suppress(NotFoundError, BadRequestError):
                client.projects.delete(id=project.id)
        with suppress(NotFoundError, BadRequestError):
            client.locations.delete(id=location.id)


def test_add_formulations_clear_rebuilds_existing_columns(
    seed_prefix: str,
    seeded_sheet: Sheet,
    seeded_inventory: list[InventoryItem],
):
    """Test that a repeated bulk build updates the same columns in place."""
    name = f"{seed_prefix} - bulk rebuildable"
    kept = seeded_inventory[0]
    dropped = seeded_inventory[1]

    first = seeded_sheet.add_formulations(
        formulations=[
            FormulationSpec(
                name=name,
                components=[
                    Component(inventory_item=kept, amount=10.0),
                    Component(inventory_item=dropped, amount=30.0),
                ],
            )
        ]
    )[0]

    second = seeded_sheet.add_formulations(
        formulations=[
            FormulationSpec(
                name=name,
                components=[Component(inventory_item=kept, amount=25.0)],
            )
        ]
    )[0]

    # The same name was updated in place rather than duplicated.
    assert second.column_id == first.column_id
    matching = [c for c in seeded_sheet.columns if c.name == name]
    assert len(matching) == 1

    # Read back fresh from the server rather than the in-memory cache: the
    # rebuilt column holds only the new amounts, the dropped ingredient is blank.
    seeded_sheet.grid = None
    column = seeded_sheet.get_column(column_id=first.column_id)
    row_id_to_inv_id = {row.row_id: row.inventory_id for row in seeded_sheet.product_design.rows}
    amounts = {
        row_id_to_inv_id[cell.row_id]: float(cell.value)
        for cell in _inventory_cells(column)
        if cell.value not in (None, "")
    }
    assert amounts == {kept.id: 25.0}


def test_clear_rebuild_keeps_apps_values(
    seed_prefix: str,
    seeded_sheet: Sheet,
    seeded_inventory: list[InventoryItem],
):
    """Test that rebuilding a column with clear=True leaves its Apps values untouched."""
    name = f"{seed_prefix} - rebuild keeps apps"
    kept = seeded_inventory[0]
    dropped = seeded_inventory[1]

    column = seeded_sheet.add_formulations(
        formulations=[
            FormulationSpec(
                name=name,
                components=[
                    Component(inventory_item=kept, amount=10.0),
                    Component(inventory_item=dropped, amount=30.0),
                ],
            )
        ]
    )[0]

    apps_cells = {
        cell.row_type: cell
        for cell in seeded_sheet.get_column(column_id=column.column_id).cells
        if isinstance(cell, Cell) and cell.design_id == seeded_sheet.app_design.id
    }
    _, failed = seeded_sheet.update_cells(
        cells=[
            apps_cells[CellType.PRICE].model_copy(update={"value": "12.5"}),
            apps_cells[CellType.BAT].model_copy(update={"value": f"{seed_prefix} batch B-001"}),
        ]
    )
    assert not failed

    # Start from populated Apps cells, so the checks below cannot pass without a rebuild.
    tracked = (CellType.PRICE, CellType.BAT, CellType.PDC)
    start = _apps_values(seeded_sheet, column.column_id)
    expected = {key: start[key] for key in tracked}
    assert expected[CellType.PRICE] == "12.5"
    assert expected[CellType.BAT] == f"{seed_prefix} batch B-001"
    assert expected[CellType.PDC], "Expected a new formulation column to start with a Predecessor"

    def _amounts() -> dict[str, float]:
        seeded_sheet.grid = None
        rebuilt = seeded_sheet.get_column(column_id=column.column_id)
        row_id_to_inv_id = {
            row.row_id: row.inventory_id for row in seeded_sheet.product_design.rows
        }
        return {
            row_id_to_inv_id[cell.row_id]: float(cell.value)
            for cell in _inventory_cells(rebuilt)
            if cell.value not in (None, "")
        }

    # Bulk rebuild.
    rebuilt = seeded_sheet.add_formulations(
        formulations=[
            FormulationSpec(name=name, components=[Component(inventory_item=kept, amount=25.0)])
        ],
        clear=True,
    )[0]
    assert rebuilt.column_id == column.column_id
    assert _amounts() == {kept.id: 25.0}
    after = _apps_values(seeded_sheet, column.column_id)
    assert {key: after[key] for key in tracked} == expected

    # Single rebuild.
    rebuilt = seeded_sheet.add_formulation(
        formulation_name=name,
        components=[Component(inventory_item=kept, amount=20.0)],
        clear=True,
    )
    assert rebuilt.column_id == column.column_id
    assert _amounts() == {kept.id: 20.0}
    after = _apps_values(seeded_sheet, column.column_id)
    assert {key: after[key] for key in tracked} == expected


# Because you cannot delete Formulation Columns, We will need to mock this test.
# def test_crud_formulation_column(sheet):
#     new_col = sheet.add_formulation_columns(formulation_names=["my cool formulation"])[0]


def test_get_app_rows(seeded_sheet: Sheet, seed_prefix: str):
    """Test reading app rows with their computed values from a sheet."""
    new_row = seeded_sheet.add_app_row(app_id="APP1", name=f"{seed_prefix} - app row read")
    try:
        app_rows = seeded_sheet.get_app_rows()
        matched = [row for row in app_rows if row.row_id == new_row.row_id]
        assert len(matched) == 1

        app_row = matched[0]
        assert app_row.id == "APP1"
        assert app_row.type == CellType.APP
        assert app_row.name == f"{seed_prefix} - app row read"
        assert app_row.values, "Expected one computed value per Apps section column"
        for value in app_row.values:
            assert isinstance(value, AppRowValue)
            assert value.column_id
            assert isinstance(value.value, str)
            assert isinstance(value.calculation, str)
    finally:
        seeded_sheet.delete_row(row_id=new_row.row_id, design_id=seeded_sheet.app_design.id)


def test_add_and_remove_blank_rows(seeded_sheet: Sheet):
    new_row = seeded_sheet.add_blank_row(row_name="TEST app Design", design=DesignType.APPS)
    assert isinstance(new_row, Row)
    seeded_sheet.delete_row(row_id=new_row.row_id, design_id=seeded_sheet.app_design.id)

    new_row = seeded_sheet.add_blank_row(
        row_name="TEST products Design", design=DesignType.PRODUCTS
    )
    assert isinstance(new_row, Row)
    seeded_sheet.delete_row(row_id=new_row.row_id, design_id=seeded_sheet.product_design.id)

    # You cannot add a blank row to results design
    with pytest.raises(AlbertException):
        new_row = seeded_sheet.add_blank_row(
            row_name="TEST results Design", design=DesignType.RESULTS
        )


def test_move_process_parameter_group_with_children(
    client: Albert, seeded_sheet: Sheet, private_parameter_group_factory
):
    """Test moving a Process Design group and its selected children above another group."""
    if seeded_sheet.process_design is None:
        pytest.skip("Seeded sheet has no Process Design section")
    design = seeded_sheet.process_design
    first_group = private_parameter_group_factory("move first")
    second_group = private_parameter_group_factory("move second")
    added_rows = []
    try:
        first_row = seeded_sheet.add_parameter_group_row(parameter_group_id=first_group.id)
        added_rows.append(first_row)
        second_row = seeded_sheet.add_parameter_group_row(
            parameter_group_id=second_group.id,
            reference_id=first_row.row_id,
            position=RowPosition.BELOW,
        )
        added_rows.append(second_row)
        initial_order = [row.row_id for row in design.rows]
        assert initial_order.index(first_row.row_id) < initial_order.index(second_row.row_id)
        second_children = next(
            group.child_row_ids
            for group in design.get_groups(refresh=True)
            if group.row_id == second_row.row_id
        )
        assert second_children

        seeded_sheet.move_rows(
            row_ids=[second_row.row_id, *second_children],
            reference_id=first_row.row_id,
            design_id=design.id,
        )

        moved_order = [row.row_id for row in design.rows]
        moved_group_ids = {second_row.row_id, *second_children}
        assert sorted(moved_order) == sorted(initial_order)
        assert [row_id for row_id in moved_order if row_id not in moved_group_ids] == [
            row_id for row_id in initial_order if row_id not in moved_group_ids
        ]
        moved_ids = moved_group_ids | {first_row.row_id}
        assert [row_id for row_id in moved_order if row_id in moved_ids] == [
            second_row.row_id,
            *second_children,
            first_row.row_id,
        ]
    finally:
        for row in reversed(added_rows):
            _cleanup_process_group(client, seeded_sheet, row.row_id)


def test_delete_process_parameter_row(
    client: Albert, seeded_sheet: Sheet, private_parameter_group: ParameterGroup
):
    """Test deleting one Process Design parameter preserves its group and sibling rows."""
    if seeded_sheet.process_design is None:
        pytest.skip("Seeded sheet has no Process Design section")
    design = seeded_sheet.process_design
    before = {row.row_id for row in design.rows}
    group = seeded_sheet.add_parameter_group_row(parameter_group_id=private_parameter_group.id)
    try:
        new_rows = [row for row in design.rows if row.row_id not in before]
        children = [row for row in new_rows if row.type == CellType.PRM]
        assert group.type == CellType.PRG
        assert group.row_id in {row.row_id for row in new_rows}
        assert len(children) > 1
        deleted = children[0]

        seeded_sheet.delete_row(row_id=deleted.row_id, design_id=design.id)

        remaining = {row.row_id for row in design.rows}
        preserved = before | {row.row_id for row in new_rows if row.row_id != deleted.row_id}
        assert deleted.row_id not in remaining
        assert preserved <= remaining
    finally:
        _cleanup_process_group(client, seeded_sheet, group.row_id)


def test_delete_process_parameter_group(
    client: Albert, seeded_sheet: Sheet, private_parameter_group: ParameterGroup
):
    """Test deleting a Process Design group header removes the group and its children."""
    if seeded_sheet.process_design is None:
        pytest.skip("Seeded sheet has no Process Design section")
    design = seeded_sheet.process_design
    before = {row.row_id for row in design.rows}
    group = seeded_sheet.add_parameter_group_row(parameter_group_id=private_parameter_group.id)
    try:
        new_rows = [row for row in design.rows if row.row_id not in before]
        children = [row for row in new_rows if row.type == CellType.PRM]
        assert group.row_id in {row.row_id for row in new_rows}
        assert children

        seeded_sheet.delete_rows(row_ids=[group.row_id], design_id=design.id)

        remaining = {row.row_id for row in design.rows}
        assert remaining == before
    finally:
        _cleanup_process_group(client, seeded_sheet, group.row_id)


def test_cleanup_process_group_clears_cached_rows(
    client: Albert, seeded_sheet: Sheet, private_parameter_group: ParameterGroup
):
    """Test that direct group cleanup refreshes cached Process Design rows."""
    if seeded_sheet.process_design is None:
        pytest.skip("Seeded sheet has no Process Design section")
    design = seeded_sheet.process_design
    group = seeded_sheet.add_parameter_group_row(parameter_group_id=private_parameter_group.id)
    try:
        assert group.row_id in {row.row_id for row in design.rows}
    finally:
        _cleanup_process_group(client, seeded_sheet, group.row_id)

    assert group.row_id not in {row.row_id for row in design.rows}


def test_replace_inventory_on_row(seeded_sheet: Sheet, seeded_inventory: list[InventoryItem]):
    """Test replacing the inventory item on a private ingredient row."""
    original = seeded_inventory[2]
    replacement = seeded_inventory[3]
    new_row = seeded_sheet.add_inventory_row(inventory_id=original.id)
    try:
        # Populate the cached rows before the swap so the re-read exercises cache invalidation.
        cached = {row.row_id: row for row in seeded_sheet.product_design.rows}
        assert cached[new_row.row_id].inventory_id == original.id

        updated_row = new_row.replace_inventory(inventory=replacement)
        assert updated_row.inventory_id == replacement.id
        assert updated_row.name == replacement.name

        refreshed = {row.row_id: row for row in seeded_sheet.product_design.rows}
        assert refreshed[new_row.row_id].inventory_id == replacement.id
        assert refreshed[new_row.row_id].name == replacement.name

        swapped_back = new_row.replace_inventory(inventory=original.id)
        assert swapped_back.inventory_id == original.id
        assert swapped_back.name == original.name
    finally:
        with suppress(NotFoundError):
            seeded_sheet.delete_row(
                row_id=new_row.row_id, design_id=seeded_sheet.product_design.id
            )


def test_rename_row_group(client: Albert, seed_prefix: str):
    """Test renaming a row group's header row persists the new name."""
    location = client.locations.create(
        location=Location(
            name=f"{seed_prefix} - rename row group",
            latitude=40.7,
            longitude=-74.0,
            address="1 Main St",
            country="US",
        )
    )
    project = None
    try:
        project = client.projects.create(
            project=Project(
                description=f"{seed_prefix} - rename row group",
                locations=[EntityLink(id=location.id)],
            )
        )
        worksheet = client.worksheets.setup_worksheet(project_id=project.id, add_sheet=True)
        sheet = worksheet.sheets[0]
        design = sheet.product_design

        children = sheet.add_blank_rows(
            row_names=[f"{seed_prefix} - group child A", f"{seed_prefix} - group child B"]
        )
        group = design.group_rows(
            name=f"{seed_prefix} - original group",
            child_row_ids=[r.row_id for r in children],
        )
        assert group.name == f"{seed_prefix} - original group"

        header = next(r for r in design.rows if r.row_id == group.row_id)
        renamed = f"{seed_prefix} - renamed group"
        assert header.rename(new_name=renamed) is header
        assert header.name == renamed

        groups = design.get_groups(refresh=True)
        assert next(g for g in groups if g.row_id == group.row_id).name == renamed
    finally:
        if project is not None:
            with suppress(NotFoundError, BadRequestError):
                client.projects.delete(id=project.id)
        with suppress(NotFoundError, BadRequestError):
            client.locations.delete(id=location.id)


def test_add_inventory_rows_to_sections(
    client: Albert, seed_prefix: str, seeded_inventory: list[InventoryItem]
):
    """Test adding ingredient rows to nested sections, then building a formulation on them."""
    location = client.locations.create(
        location=Location(
            name=f"{seed_prefix} - rows in sections",
            latitude=40.7,
            longitude=-74.0,
            address="1 Main St",
            country="US",
        )
    )
    project = None
    try:
        project = client.projects.create(
            project=Project(
                description=f"{seed_prefix} - rows in sections",
                locations=[EntityLink(id=location.id)],
            )
        )
        worksheet = client.worksheets.setup_worksheet(project_id=project.id, add_sheet=True)
        sheet = worksheet.sheets[0]
        design = sheet.product_design

        # Outer section: [first, Inner section: [second, third]]; loose stays ungrouped.
        first, second, third, loose = sheet.add_blank_rows(
            row_names=[f"{seed_prefix} - {name}" for name in ("first", "second", "third", "loose")]
        )
        inner = design.group_rows(
            name=f"{seed_prefix} - inner", child_row_ids=[second.row_id, third.row_id]
        )
        outer = design.group_rows(
            name=f"{seed_prefix} - outer", child_row_ids=[first.row_id, inner.row_id]
        )

        inner_rows = sheet.add_inventory_rows(
            inventory_ids=[seeded_inventory[0].id, seeded_inventory[1].id],
            section_id=inner.row_id,
        )
        outer_row = sheet.add_inventory_row(
            inventory_id=seeded_inventory[2].id, section_id=outer.row_id
        )

        groups = {g.row_id: g.child_row_ids for g in design.get_groups(refresh=True)}
        assert groups == {
            outer.row_id: [first.row_id, inner.row_id, outer_row.row_id],
            inner.row_id: [second.row_id, third.row_id, *(row.row_id for row in inner_rows)],
        }

        with pytest.raises(AlbertException, match="is not a section with rows"):
            sheet.add_inventory_row(inventory_id=seeded_inventory[0].id, section_id=loose.row_id)

        sheet.add_formulation(
            formulation_name=f"{seed_prefix} - formulation in sections",
            components=[
                Component(inventory_item=seeded_inventory[2], amount=50.0),
                Component(inventory_item=seeded_inventory[0], amount=20.0),
                Component(inventory_item=seeded_inventory[1], amount=30.0),
            ],
        )

        # The formulation reuses the rows in their sections instead of adding new ones.
        sheet.grid = None
        inventory_row_ids = [row.row_id for row in design.rows if row.type == CellType.INVENTORY]
        assert inventory_row_ids == [*(row.row_id for row in inner_rows), outer_row.row_id]
        assert {g.row_id: g.child_row_ids for g in design.get_groups()} == groups
    finally:
        if project is not None:
            with suppress(NotFoundError, BadRequestError):
                client.projects.delete(id=project.id)
        with suppress(NotFoundError, BadRequestError):
            client.locations.delete(id=location.id)


########################## CELLS ##########################
