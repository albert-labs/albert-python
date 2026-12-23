from contextlib import suppress

import pandas as pd
import pytest

from albert import Albert
from albert.exceptions import BadRequestError, NotFoundError
from albert.resources.data_columns import DataColumn
from albert.resources.data_templates import (
    Axis,
    CurveDataEntityLink,
    DataColumnValue,
    DataTemplate,
    ImportMode,
)
from albert.resources.parameter_groups import DataType, ValueValidation
from albert.resources.property_data import (
    BulkPropertyData,
    BulkPropertyDataColumn,
    CheckPropertyData,
    CurvePropertyValue,
    ImagePropertyValue,
    InventoryDataColumn,
    InventoryPropertyData,
    InventoryPropertyDataCreate,
    TaskDataColumn,
    TaskPropertyCreate,
    TaskPropertyData,
    TaskPropertyRecord,
)
from albert.resources.tasks import (
    BaseTask,
    Block,
    PropertyTask,
    TaskCategory,
    TaskInventoryInformation,
)

pytestmark = pytest.mark.xdist_group("tasks")


def _get_latest_row(task_properties: TaskPropertyData) -> int:
    first_blk_interval = task_properties.data[0]
    trial_numbers = [
        int(x.trial_number)
        for x in first_blk_interval.trials
        if x.data_columns[0].property_data is not None
    ]
    return (
        0 if trial_numbers == [] else max([int(x.trial_number) for x in first_blk_interval.trials])
    )


def test_add_properties_to_task(client: Albert, seeded_tasks: list[BaseTask]):
    prop_task = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]

    full_data = client.property_data.get_all_task_properties(task_id=prop_task.id)
    payload = []
    inital_count = _get_latest_row(full_data[0])
    for col in full_data[0].data[0].trials[0].data_columns:
        data_to_add = TaskPropertyCreate(
            interval_combination="default",
            data_column=TaskDataColumn(
                data_column_id=col.id,
                column_sequence=col.sequence,
            ),
            value="33.3",
            data_template=full_data[0].data_template,
        )
        payload.append(data_to_add)
    r = client.property_data.add_properties_to_task(
        task_id=prop_task.id,
        properties=payload,
        inventory_id=full_data[0].inventory.inventory_id,
        lot_id=full_data[0].inventory.lot_id,
        block_id=full_data[0].block_id,
        return_scope="block",
    )
    final_count = _get_latest_row(r[0])
    assert final_count == inital_count + 1  # assert this added a new row
    assert isinstance(r[0], TaskPropertyData)


def test_check_for_interval_data(client: Albert, seeded_tasks, seeded_workflows):
    task = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]
    for block in task.blocks:
        this_workflow = [x for x in seeded_workflows if x.id in [y.id for y in block.workflow]][0]
        if this_workflow.interval_combinations and len(this_workflow.interval_combinations) > 0:
            for interval in this_workflow.interval_combinations:
                check = client.property_data.check_block_interval_for_data(
                    block_id=block.id, task_id=task.id, interval_id=interval.interval_id
                )

                assert isinstance(check, CheckPropertyData)


def test_search_property_data(client: Albert, seed_prefix: str, seeded_tasks: list[BaseTask]):
    # add some properties to the tasks
    pvalues = [22.4, 55.6, 52.4]
    property_search_string = f"{seed_prefix} - only unit 1"
    last_error: BadRequestError | None = None
    wrote_any = False
    for i in range(len(seeded_tasks)):
        task = seeded_tasks[i]
        if not isinstance(task, PropertyTask):
            continue
        # the data template object on the task does not contain the data column values so we need
        # fetch them from the data template collection
        data_template = client.data_templates.get_by_id(id=task.blocks[0].data_template[0].id)
        workflow = client.workflows.get_by_id(id=task.blocks[0].workflow[0].id)
        interval_ids = (
            [combo.interval_id for combo in workflow.interval_combinations if combo.interval_id]
            if workflow.interval_combinations
            else ["default"]
        )
        for interval_id in interval_ids:
            try:
                client.property_data.add_properties_to_task(
                    task_id=task.id,
                    inventory_id=task.inventory_information[0].inventory_id,
                    block_id=task.blocks[0].id,
                    properties=[
                        TaskPropertyCreate(
                            data_template=data_template,
                            data_column=TaskDataColumn(
                                data_column_id=data_template.data_column_values[0].data_column_id,
                                column_sequence=data_template.data_column_values[0].sequence,
                            ),
                            value=str(pvalues[-1]),
                            interval_combination=interval_id,
                        )
                    ],
                    return_scope="none",
                )
                pvalues.pop()
                wrote_any = True
                break
            except BadRequestError as err:
                last_error = err
                continue
    if not wrote_any:
        pytest.skip(f"No valid workflow interval combination for property write: {last_error}")

    # now search for the properties
    _ = client.property_data.search(result=f"{property_search_string}(50-56)", max_items=5)
    # Currently the search indexes are not updated automatically so we cannot use
    # the SDK entities to search against and no other entities are static enough
    # for us to use as a reliable unit test.
    # For now we simply confirm that the above doesn't throw an HTTP exception (e.g. the search
    # syntax is valid and the call isn't returning a 400/500). Once the search index
    # moves to a more real-time dynamic update we can complete this test.


def test_search_property_data_with_source_field_keeps_results_readable(client: Albert):
    """Test that a narrow field selection still returns readable property data results."""
    results = client.property_data.search(source_field=["dataTemplateName", "taskId"], max_items=5)

    items = list(results)

    assert items, "Expected property data in the narrowed search results"
    assert results.skipped_items == 0


def test_get_properties_on_inventory(
    client: Albert,
    seeded_inventory: list[BaseTask],
):
    # get the properties on the inventory
    inv = seeded_inventory[0]
    r = client.property_data.get_properties_on_inventory(inventory_id=inv.id)
    assert isinstance(r, InventoryPropertyData)
    assert r.inventory_id == inv.id


def test_bulk_load_and_delete_properties_to_property_task(
    client: Albert, seeded_tasks: list[BaseTask]
):
    prop_task = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]
    data_template = client.data_templates.get_by_id(id=prop_task.blocks[0].data_template[0].id)
    workflow = client.workflows.get_by_id(id=prop_task.blocks[0].workflow[0].id)
    interval_id = (
        workflow.interval_combinations[0].interval_id
        if workflow.interval_combinations
        else "default"
    )
    #  z = workflow.parameter_group_setpoints
    data_cols_in_dt = [
        client.data_columns.get_by_id(id=x.data_column_id)
        for x in data_template.data_column_values
    ]
    dc_names = [x.name for x in data_cols_in_dt]
    faux_col_vals = {}
    for name in dc_names:
        faux_col_vals[name] = [f"{name} - {i}" for i in range(10)]

    new_data = BulkPropertyData(
        columns=[
            BulkPropertyDataColumn(data_column_name=name, data_series=vals)
            for name, vals in faux_col_vals.items()
        ]
    )
    r = client.property_data.bulk_load_task_properties(
        inventory_id=prop_task.inventory_information[0].inventory_id,
        block_id=prop_task.blocks[0].id,
        task_id=prop_task.id,
        property_data=new_data,
        interval=interval_id,
        lot_id=prop_task.inventory_information[0].lot_id,
        return_scope="block",
    )

    assert isinstance(r[0], TaskPropertyData)
    assert len(r) == 1
    assert len(r[0].data) == 1
    assert len(r[0].data[0].trials) == 10

    # now delete the properties
    client.property_data.bulk_delete_task_data(
        task_id=prop_task.id,
        block_id=prop_task.blocks[0].id,
        inventory_id=prop_task.inventory_information[0].inventory_id,
        lot_id=prop_task.inventory_information[0].lot_id,
    )

    # check that the data is deleted
    r = client.property_data.get_all_task_properties(task_id=prop_task.id)
    assert isinstance(r[0], TaskPropertyData)
    assert len(r[0].data[0].trials) == 1


def test_add_and_update_property_data_on_inventory(
    client: Albert,
    seeded_inventory: list[BaseTask],
    seeded_data_columns: list[BaseTask],
):
    # add some properties to the inventory
    inv = seeded_inventory[0]
    data_columns = [
        InventoryDataColumn(
            data_column_id=seeded_data_columns[0].id,
            value="55.5",
        ),
        InventoryDataColumn(
            data_column_id=seeded_data_columns[1].id,
            value="66.6",
        ),
    ]
    r = client.property_data.add_properties_to_inventory(
        inventory_id=inv.id, properties=data_columns
    )
    assert isinstance(r[0], InventoryPropertyDataCreate)
    assert r[0].inventory_id == inv.id
    assert r[0].data_columns[0].data_column_id == seeded_data_columns[0].id
    assert r[0].data_columns[0].value == "55.5"
    assert r[1].data_columns[0].data_column_id == seeded_data_columns[1].id
    assert r[1].data_columns[0].value == "66.6"


@pytest.mark.xfail(
    strict=False,
    reason=(
        "ten0 does not return custom property values added to the seeded inventory item; "
        "backend issue under investigation. Remove once fixed."
    ),
)
def test_update_property_on_inventory_adds_then_updates(
    client: Albert,
    seeded_inventory: list[BaseTask],
    seeded_data_columns: list[BaseTask],
):
    """Test update adds the value when the item has none for the column, then updates it."""
    inv = seeded_inventory[0]
    column_id = seeded_data_columns[2].id

    added = client.property_data.update_property_on_inventory(
        inventory_id=inv.id,
        property_data=InventoryDataColumn(data_column_id=column_id, value="11.1"),
    )
    match = [p for p in added.custom_property_data if p.data_column.data_column_id == column_id]
    assert len(match) == 1
    assert match[0].data_column.property_data.value == "11.1"

    updated = client.property_data.update_property_on_inventory(
        inventory_id=inv.id,
        property_data=InventoryDataColumn(data_column_id=column_id, value="22.2"),
    )
    match = [p for p in updated.custom_property_data if p.data_column.data_column_id == column_id]
    assert len(match) == 1
    assert match[0].data_column.property_data.value == "22.2"


def test_task_property_calculation_evaluation(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_lots,
    seeded_locations,
    seeded_projects,
    seeded_workflows,
):
    calc_task_id = None
    calc_dt_id = None
    calc_dc_ids = []

    try:
        dc_one = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - calc col one")
        )
        dc_two = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - calc col two")
        )
        dc_calc = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - calc col result")
        )
        calc_dc_ids = [dc_one.id, dc_two.id, dc_calc.id]

        calc_dt = client.data_templates.create(
            data_template=DataTemplate(
                name=f"{seed_prefix} - calc dt",
                description="Integration test template for calculated columns.",
                data_column_values=[
                    DataColumnValue(
                        data_column=dc_one,
                    ),
                    DataColumnValue(
                        data_column=dc_two,
                    ),
                ],
            )
        )
        calc_dt_id = calc_dt.id
        sequence_by_id = {col.data_column_id: col.sequence for col in calc_dt.data_column_values}
        seq_one = sequence_by_id[dc_one.id]
        seq_two = sequence_by_id[dc_two.id]
        calc_dt = client.data_templates.add_data_columns(
            data_template_id=calc_dt.id,
            data_columns=[
                DataColumnValue(
                    data_column=dc_calc,
                    calculation=f"={seq_one}+sqrt({seq_two})",
                )
            ],
        )
        sequence_by_id = {col.data_column_id: col.sequence for col in calc_dt.data_column_values}
        seq_calc = sequence_by_id[dc_calc.id]

        lot = next(
            (l for l in seeded_lots if l.inventory_id == seeded_inventory[0].id),
            None,
        )
        workflow = seeded_workflows[0]
        interval_id = (
            workflow.interval_combinations[0].interval_id
            if workflow.interval_combinations
            else "default"
        )

        calc_task = client.tasks.create(
            task=PropertyTask(
                name=f"{seed_prefix} - calc task",
                category=TaskCategory.PROPERTY,
                inventory_information=[
                    TaskInventoryInformation(
                        inventory_id=seeded_inventory[0].id,
                        lot_id=lot.id if lot else None,
                    )
                ],
                parent_id=seeded_inventory[0].id,
                location=seeded_locations[0],
                project=seeded_projects[0],
                blocks=[
                    Block(
                        workflow=[workflow],
                        data_template=[calc_dt],
                    )
                ],
            )
        )
        calc_task_id = calc_task.id
        calc_task = client.tasks.get_by_id(id=calc_task_id)
        block_id = calc_task.blocks[0].id

        result = client.property_data.add_properties_to_task(
            task_id=calc_task_id,
            inventory_id=seeded_inventory[0].id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
            properties=[
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=calc_dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_one.id,
                        column_sequence=seq_one,
                    ),
                    value="5",
                ),
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=calc_dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_two.id,
                        column_sequence=seq_two,
                    ),
                    value="16",
                ),
            ],
            return_scope="block",
        )

        trial = max(
            (t for t in result[0].data[0].trials if t.data_columns[0].property_data is not None),
            key=lambda t: t.trial_number,
        )
        calc_column = next(c for c in trial.data_columns if c.sequence == seq_calc)
        assert calc_column.property_data is not None
        assert float(calc_column.property_data.value) == pytest.approx(9.0)
    finally:
        if calc_task_id:
            with suppress(NotFoundError):
                client.tasks.delete(id=calc_task_id)
        if calc_dt_id:
            with suppress(NotFoundError):
                client.data_templates.delete(id=calc_dt_id)
        for dc_id in calc_dc_ids:
            with suppress(NotFoundError):
                client.data_columns.delete(id=dc_id)


def test_update_or_create_task_property_calculation_evaluation(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_lots,
    seeded_locations,
    seeded_projects,
    seeded_workflows,
):
    """Test update_or_create_task_properties on an empty trial, then recalculates."""
    calc_task_id = None
    calc_dt_id = None
    calc_dc_ids = []

    try:
        dc_one = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - upsert calc col one")
        )
        dc_two = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - upsert calc col two")
        )
        dc_calc = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - upsert calc col result")
        )
        calc_dc_ids = [dc_one.id, dc_two.id, dc_calc.id]

        calc_dt = client.data_templates.create(
            data_template=DataTemplate(
                name=f"{seed_prefix} - upsert calc dt",
                description="Integration test template for calculated columns via upsert.",
                data_column_values=[
                    DataColumnValue(
                        data_column=dc_one,
                    ),
                    DataColumnValue(
                        data_column=dc_two,
                    ),
                ],
            )
        )
        calc_dt_id = calc_dt.id
        sequence_by_id = {col.data_column_id: col.sequence for col in calc_dt.data_column_values}
        seq_one = sequence_by_id[dc_one.id]
        seq_two = sequence_by_id[dc_two.id]
        calc_dt = client.data_templates.add_data_columns(
            data_template_id=calc_dt.id,
            data_columns=[
                DataColumnValue(
                    data_column=dc_calc,
                    calculation=f"={seq_one}+sqrt({seq_two})",
                )
            ],
        )
        sequence_by_id = {col.data_column_id: col.sequence for col in calc_dt.data_column_values}
        seq_calc = sequence_by_id[dc_calc.id]

        lot = next(
            (l for l in seeded_lots if l.inventory_id == seeded_inventory[0].id),
            None,
        )
        workflow = seeded_workflows[0]

        calc_task = client.tasks.create(
            task=PropertyTask(
                name=f"{seed_prefix} - upsert calc task",
                category=TaskCategory.PROPERTY,
                inventory_information=[
                    TaskInventoryInformation(
                        inventory_id=seeded_inventory[0].id,
                        lot_id=lot.id if lot else None,
                    )
                ],
                parent_id=seeded_inventory[0].id,
                location=seeded_locations[0],
                project=seeded_projects[0],
                blocks=[
                    Block(
                        workflow=[workflow],
                        data_template=[calc_dt],
                    )
                ],
            )
        )
        calc_task_id = calc_task.id
        calc_task = client.tasks.get_by_id(id=calc_task_id)
        block_id = calc_task.blocks[0].id
        block = client.property_data.get_task_block_properties(
            inventory_id=seeded_inventory[0].id,
            task_id=calc_task_id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
        )
        interval_id = block.data[0].interval_combination
        trial_number = block.data[0].trials[0].trial_number

        seed_result = client.property_data.update_or_create_task_properties(
            task_id=calc_task_id,
            inventory_id=seeded_inventory[0].id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
            properties=[
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=calc_dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_one.id,
                        column_sequence=seq_one,
                    ),
                    value="5",
                    trial_number=trial_number,
                ),
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=calc_dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_two.id,
                        column_sequence=seq_two,
                    ),
                    value="16",
                    trial_number=trial_number,
                ),
            ],
            return_scope="block",
        )
        seeded_trial = max(
            (
                t
                for t in seed_result[0].data[0].trials
                if t.data_columns[0].property_data is not None
            ),
            key=lambda t: t.trial_number,
        )
        trial_number = seeded_trial.trial_number
        calc_column = next(c for c in seeded_trial.data_columns if c.sequence == seq_calc)
        assert calc_column.property_data is not None
        assert float(calc_column.property_data.value) == pytest.approx(9.0)

        result = client.property_data.update_or_create_task_properties(
            task_id=calc_task_id,
            inventory_id=seeded_inventory[0].id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
            properties=[
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=calc_dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_one.id,
                        column_sequence=seq_one,
                    ),
                    value="10",
                    trial_number=trial_number,
                ),
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=calc_dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_two.id,
                        column_sequence=seq_two,
                    ),
                    value="16",
                    trial_number=trial_number,
                ),
            ],
            return_scope="block",
        )

        trial = next(t for t in result[0].data[0].trials if t.trial_number == trial_number)
        calc_column = next(c for c in trial.data_columns if c.sequence == seq_calc)
        assert calc_column.property_data is not None
        assert float(calc_column.property_data.value) == pytest.approx(14.0)
    finally:
        if calc_task_id:
            with suppress(NotFoundError):
                client.tasks.delete(id=calc_task_id)
        if calc_dt_id:
            with suppress(NotFoundError):
                client.data_templates.delete(id=calc_dt_id)
        for dc_id in calc_dc_ids:
            with suppress(NotFoundError):
                client.data_columns.delete(id=dc_id)


def test_mixed_scalar_and_curve_task_property_upload(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_lots,
    seeded_locations,
    seeded_projects,
    seeded_workflows,
):
    """Test mixed scalar and curve uploads followed by full value clears."""
    task_id = None
    dt_id = None
    dc_ids = []

    try:
        dc_stress = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - curve stress")
        )
        dc_strain = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - curve strain")
        )
        dc_curve = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - tensile curve")
        )
        dc_scalar = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - scalar temp")
        )
        dc_ids = [dc_stress.id, dc_strain.id, dc_curve.id, dc_scalar.id]

        dt = client.data_templates.create(
            data_template=DataTemplate(
                name=f"{seed_prefix} - mixed curve dt",
                description="Template for testing mixed scalar and curve property upload.",
                data_column_values=[
                    DataColumnValue(
                        data_column=dc_stress,
                    ),
                    DataColumnValue(
                        data_column=dc_strain,
                    ),
                    DataColumnValue(
                        data_column=dc_scalar,
                    ),
                    DataColumnValue(
                        data_column=dc_curve,
                    ),
                ],
            )
        )
        dt_id = dt.id
        dt_curve_col = next(c for c in dt.data_column_values if c.data_column_id == dc_curve.id)
        dt_curve_col.validation = [ValueValidation(datatype=DataType.CURVE)]
        dt_curve_col.curve_data = [
            CurveDataEntityLink(
                id=dc_stress.id,
                name=dc_stress.name,
                axis=Axis.X,
            ),
            CurveDataEntityLink(
                id=dc_strain.id,
                name=dc_strain.name,
                axis=Axis.Y,
            ),
        ]
        dt = client.data_templates.update(data_template=dt)
        sequence_by_id = {col.data_column_id: col.sequence for col in dt.data_column_values}
        seq_scalar = sequence_by_id[dc_scalar.id]
        seq_curve = sequence_by_id[dc_curve.id]

        lot = next(
            (l for l in seeded_lots if l.inventory_id == seeded_inventory[0].id),
            None,
        )
        workflow = seeded_workflows[0]

        task = client.tasks.create(
            task=PropertyTask(
                name=f"{seed_prefix} - mixed curve task",
                category=TaskCategory.PROPERTY,
                inventory_information=[
                    TaskInventoryInformation(
                        inventory_id=seeded_inventory[0].id,
                        lot_id=lot.id if lot else None,
                    )
                ],
                parent_id=seeded_inventory[0].id,
                location=seeded_locations[0],
                project=seeded_projects[0],
                blocks=[
                    Block(
                        workflow=[workflow],
                        data_template=[dt],
                    )
                ],
            )
        )
        task_id = task.id
        task = client.tasks.get_by_id(id=task_id)
        block_id = task.blocks[0].id
        block = client.property_data.get_task_block_properties(
            inventory_id=seeded_inventory[0].id,
            task_id=task_id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
        )
        interval_id = block.data[0].interval_combination

        payload = [
            TaskPropertyCreate(
                interval_combination=interval_id,
                data_column=TaskDataColumn(
                    data_column_id=dc_scalar.id,
                    column_sequence=seq_scalar,
                ),
                value="25.5",
                data_template=dt,
            ),
            TaskPropertyCreate(
                interval_combination=interval_id,
                data_column=TaskDataColumn(
                    data_column_id=dc_curve.id,
                    column_sequence=seq_curve,
                ),
                value=CurvePropertyValue(
                    file_path="tests/data/curve_test.csv",
                    field_mapping={"Stress": dc_stress.name, "Strain": dc_strain.name},
                    mode=ImportMode.CSV,
                ),
                data_template=dt,
            ),
        ]

        result = client.property_data.add_properties_to_task(
            inventory_id=seeded_inventory[0].id,
            task_id=task_id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
            properties=payload,
            return_scope="block",
        )

        assert len(result) > 0
        matching_trial = result[0].data[0].trials[-1]
        scalar_col = next(c for c in matching_trial.data_columns if c.id == dc_scalar.id)
        assert scalar_col.property_data is not None
        assert scalar_col.property_data.value == "25.5"

        curve_col = next(c for c in matching_trial.data_columns if c.id == dc_curve.id)
        assert curve_col.property_data is not None
        assert curve_col.property_data.value == "curve_test.csv"
        assert curve_col.property_data.value_type == "curve"
        assert curve_col.property_data.storage_key is not None
        assert curve_col.property_data.job is not None
        assert curve_col.property_data.job.get("state") == "successful"

        curves = client.property_data.get_task_curve_data(
            task_id=task_id, block_id=block_id, data_column_id=dc_curve.id
        )
        assert [c.data_column_id for c in curves] == [dc_curve.id]
        assert curves[0].file_name == "curve_test.csv"
        expected = pd.read_csv("tests/data/curve_test.csv", dtype=str)
        pd.testing.assert_frame_equal(curves[0].data.astype(str), expected, check_dtype=False)
        assert (
            client.property_data.get_task_curve_data(task_id=task_id, data_column_id=dc_scalar.id)
            == []
        )

        cleared = client.property_data.update_or_create_task_properties(
            task_id=task_id,
            inventory_id=seeded_inventory[0].id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
            properties=[
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_scalar.id,
                        column_sequence=seq_scalar,
                    ),
                    value=None,
                    trial_number=matching_trial.trial_number,
                ),
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_curve.id,
                        column_sequence=seq_curve,
                    ),
                    value=None,
                    trial_number=matching_trial.trial_number,
                ),
            ],
            return_scope="block",
        )
        cleared_trial = next(
            trial
            for trial in cleared[0].data[0].trials
            if trial.trial_number == matching_trial.trial_number
        )
        cleared_scalar = next(c for c in cleared_trial.data_columns if c.id == dc_scalar.id)
        cleared_curve = next(c for c in cleared_trial.data_columns if c.id == dc_curve.id)
        assert cleared_scalar.property_data is None or cleared_scalar.property_data.value is None
        if cleared_curve.property_data is not None:
            assert cleared_curve.property_data.value is None
            assert cleared_curve.property_data.storage_key is None
            assert cleared_curve.property_data.job is None
            assert cleared_curve.property_data.csv_mapping is None
            assert cleared_curve.property_data.curve_remarks is None
            assert cleared_curve.property_data.athena is None
        assert (
            client.property_data.get_task_curve_data(task_id=task_id, data_column_id=dc_curve.id)
            == []
        )
        # Clean up created task early so subsequent tests have a clean slate
        client.tasks.delete(id=task_id)
        task_id = None
    finally:
        if task_id:
            with suppress(NotFoundError):
                client.tasks.delete(id=task_id)
        if dt_id:
            with suppress(NotFoundError):
                client.data_templates.delete(id=dt_id)
        for dc_id in dc_ids:
            with suppress(NotFoundError):
                client.data_columns.delete(id=dc_id)


def test_get_all_task_properties_deduplicates_intervals(
    client: Albert,
    seeded_tasks: list[BaseTask],
):
    """Test each block/inventory/lot combination is returned once, not once per interval."""
    prop_task = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]

    combos = {
        (x.block_id, x.inventory_id, x.lot_id)
        for x in client.property_data.check_for_task_data(task_id=prop_task.id)
    }
    results = client.property_data.get_all_task_properties(task_id=prop_task.id)

    returned = [
        (r.block_id, r.inventory.inventory_id, r.inventory.lot_id)
        for r in results
        if r.inventory is not None
    ]
    assert len(returned) == len(set(returned))
    assert set(returned) == combos


def test_get_task_property_records(
    client: Albert,
    seeded_tasks: list[BaseTask],
):
    """Test task results are returned as flat records carrying their setpoints."""
    prop_task = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]

    records = client.property_data.get_task_property_records(
        task_id=prop_task.id, with_data_only=False
    )
    assert records != []
    assert all(isinstance(r, TaskPropertyRecord) for r in records)
    assert all(r.task_id == prop_task.id for r in records)
    assert all(r.parameter_setpoints is not None for r in records)

    blocks = client.property_data.get_all_task_properties(
        task_id=prop_task.id, with_data_only=False
    )
    expected = sum(len(trial.data_columns) for b in blocks for i in b.data for trial in i.trials)
    assert len(records) == expected

    frame = TaskPropertyRecord.to_dataframe(records=records)
    assert len(frame) == len(records)
    assert "value" in frame.columns


def test_get_task_property_records_filters_by_inventory(
    client: Albert,
    seeded_tasks: list[BaseTask],
):
    """Test the inventory filter returns the matching subset and nothing else."""
    prop_task = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]

    all_records = client.property_data.get_task_property_records(
        task_id=prop_task.id, with_data_only=False
    )
    assert all_records != []
    target = all_records[0].inventory_id

    filtered = client.property_data.get_task_property_records(
        task_id=prop_task.id, with_data_only=False, inventory_id=target
    )
    assert filtered != []
    assert {r.inventory_id for r in filtered} == {target}
    assert [r.model_dump() for r in filtered] == [
        r.model_dump() for r in all_records if r.inventory_id == target
    ]

    assert (
        client.property_data.get_task_property_records(
            task_id=prop_task.id, with_data_only=False, inventory_id="INVNOTREAL999"
        )
        == []
    )


def test_get_task_property_records_resolves_child_workflow_intervals(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_locations,
    seeded_projects,
    seeded_data_templates: list[DataTemplate],
    seeded_workflows,
):
    """Test increased-intervals records keep the child workflow and add the ROW chain and setpoints."""
    inventory_id = seeded_inventory[0].id
    data_template = client.data_templates.get_by_id(id=seeded_data_templates[0].id)
    task_id = None
    try:
        # Workflow 2: fixed setpoints plus one normal parameter intervalized over 1.1 and 2.2.
        task = client.tasks.create_with_combinations(
            task=PropertyTask(
                name=f"{seed_prefix} - child workflow records task",
                category=TaskCategory.PROPERTY,
                inventory_information=[TaskInventoryInformation(inventory_id=inventory_id)],
                parent_id=inventory_id,
                location=seeded_locations[0],
                project=seeded_projects[0],
                blocks=[Block(workflow=[seeded_workflows[1]], data_template=[data_template])],
            )
        )
        task_id = task.id
        block_id = task.blocks[0].id
        combo = next(client.tasks.get_block_combinations(task_id=task_id, block_id=block_id))
        client.property_data.add_properties_to_task(
            task_id=task_id,
            inventory_id=inventory_id,
            block_id=block_id,
            properties=[
                TaskPropertyCreate(
                    data_template=data_template,
                    data_column=TaskDataColumn(
                        data_column_id=data_template.data_column_values[0].data_column_id,
                        column_sequence=data_template.data_column_values[0].sequence,
                    ),
                    value="12.5",
                    interval_combination=combo.interval_row_key,
                )
            ],
            return_scope="none",
        )

        records = [
            r
            for r in client.property_data.get_task_property_records(task_id=task_id)
            if r.value == "12.5"
        ]

        assert records != []
        assert {(r.interval_combination, r.interval_row_key) for r in records} == {
            (combo.id, combo.interval_row_key)
        }
        setpoints = records[0].parameter_setpoints
        # The combination's interval value, plus the workflow's fixed setpoints.
        assert len(set(setpoints.values()) & {"1.1", "2.2"}) == 1
        assert len(setpoints) > 1
    finally:
        if task_id:
            with suppress(NotFoundError):
                client.tasks.delete(id=task_id)


@pytest.mark.parametrize("interval_form", ["interval_row_key", "interval_barcode"])
def test_update_or_create_task_properties_updates_child_workflow_trial_by_other_forms(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_locations,
    seeded_projects,
    seeded_data_templates: list[DataTemplate],
    seeded_workflows,
    interval_form: str,
):
    """Test an upsert by ROW chain or barcode updates the existing trial instead of adding one."""
    inventory_id = seeded_inventory[0].id
    data_template = client.data_templates.get_by_id(id=seeded_data_templates[0].id)
    column = TaskDataColumn(
        data_column_id=data_template.data_column_values[0].data_column_id,
        column_sequence=data_template.data_column_values[0].sequence,
    )
    task_id = None
    try:
        # Workflow 2: fixed setpoints plus one normal parameter intervalized over 1.1 and 2.2.
        task = client.tasks.create(
            task=PropertyTask(
                name=f"{seed_prefix} - upsert by {interval_form} task",
                category=TaskCategory.PROPERTY,
                inventory_information=[TaskInventoryInformation(inventory_id=inventory_id)],
                parent_id=inventory_id,
                location=seeded_locations[0],
                project=seeded_projects[0],
                blocks=[Block(workflow=[seeded_workflows[1]], data_template=[data_template])],
            )
        )
        task_id = task.id
        block_id = task.blocks[0].id
        combo = next(client.tasks.get_block_combinations(task_id=task_id, block_id=block_id))
        client.property_data.add_properties_to_task(
            task_id=task_id,
            inventory_id=inventory_id,
            block_id=block_id,
            properties=[
                TaskPropertyCreate(
                    data_template=data_template,
                    data_column=column,
                    value="1",
                    interval_combination=combo.id,
                )
            ],
            return_scope="none",
        )

        client.property_data.update_or_create_task_properties(
            task_id=task_id,
            inventory_id=inventory_id,
            block_id=block_id,
            properties=[
                TaskPropertyCreate(
                    data_template=data_template,
                    data_column=column,
                    value="2",
                    trial_number=1,
                    interval_combination=getattr(combo, interval_form),
                )
            ],
            return_scope="none",
        )

        trials = [
            (r.trial_number, r.value)
            for r in client.property_data.get_task_property_records(task_id=task_id)
            if r.interval_combination == combo.id and r.value is not None and not r.void
        ]
        assert trials == [(1, "2")]
    finally:
        if task_id:
            with suppress(NotFoundError):
                client.tasks.delete(id=task_id)


def test_image_upload_onto_partially_filled_trial(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_lots,
    seeded_locations,
    seeded_projects,
    seeded_workflows,
    tmp_path,
):
    """Test image writes onto a partially filled trial followed by a full clear."""
    task_id = None
    dt_id = None
    dc_ids: list[str] = []
    image_path = tmp_path / "sample.png"
    image_path.write_bytes(
        bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
            "890000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
        )
    )

    try:
        dc_text = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - image row text")
        )
        dc_image = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - image row image")
        )
        dc_ids = [dc_text.id, dc_image.id]
        dt = client.data_templates.create(
            data_template=DataTemplate(
                name=f"{seed_prefix} - image row dt",
                description="Template for writing an image onto a partially filled trial.",
                data_column_values=[
                    # Untyped columns default to number validation; "filled" needs string.
                    DataColumnValue(
                        data_column=dc_text,
                        validation=[ValueValidation(datatype=DataType.STRING)],
                    ),
                    DataColumnValue(data_column=dc_image),
                ],
            )
        )
        dt_id = dt.id
        image_col = next(c for c in dt.data_column_values if c.data_column_id == dc_image.id)
        image_col.validation = [ValueValidation(datatype=DataType.IMAGE)]
        dt = client.data_templates.update(data_template=dt)
        sequence_by_id = {col.data_column_id: col.sequence for col in dt.data_column_values}

        lot = next((l for l in seeded_lots if l.inventory_id == seeded_inventory[0].id), None)
        task = client.tasks.create(
            task=PropertyTask(
                name=f"{seed_prefix} - image row task",
                category=TaskCategory.PROPERTY,
                inventory_information=[
                    TaskInventoryInformation(
                        inventory_id=seeded_inventory[0].id,
                        lot_id=lot.id if lot else None,
                    )
                ],
                parent_id=seeded_inventory[0].id,
                location=seeded_locations[0],
                project=seeded_projects[0],
                blocks=[
                    Block(
                        workflow=[seeded_workflows[0]],
                        data_template=[dt],
                    )
                ],
            )
        )
        task_id = task.id
        task = client.tasks.get_by_id(id=task_id)
        block_id = task.blocks[0].id
        block = client.property_data.get_task_block_properties(
            inventory_id=seeded_inventory[0].id,
            task_id=task_id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
        )
        interval_id = block.data[0].interval_combination
        trial_number = block.data[0].trials[0].trial_number

        client.property_data.update_or_create_task_properties(
            task_id=task_id,
            inventory_id=seeded_inventory[0].id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
            properties=[
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_text.id,
                        column_sequence=sequence_by_id[dc_text.id],
                    ),
                    value="filled",
                    trial_number=trial_number,
                )
            ],
            return_scope="none",
        )
        filled = client.property_data.get_task_block_properties(
            inventory_id=seeded_inventory[0].id,
            task_id=task_id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
        )
        filled_trial = next(
            trial
            for interval in filled.data
            for trial in interval.trials
            if any(
                col.property_data is not None and col.property_data.value == "filled"
                for col in trial.data_columns
            )
        )

        result = client.property_data.update_or_create_task_properties(
            task_id=task_id,
            inventory_id=seeded_inventory[0].id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
            properties=[
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_image.id,
                        column_sequence=sequence_by_id[dc_image.id],
                    ),
                    value=ImagePropertyValue(file_path=str(image_path)),
                    trial_number=filled_trial.trial_number,
                )
            ],
            return_scope="block",
        )
        image_trial = next(
            trial
            for interval in result[0].data
            for trial in interval.trials
            if any(
                col.id == dc_image.id and col.property_data is not None
                for col in trial.data_columns
            )
        )
        text_cell = next(col for col in image_trial.data_columns if col.id == dc_text.id)
        image_cell = next(col for col in image_trial.data_columns if col.id == dc_image.id)
        assert text_cell.property_data is not None
        assert text_cell.property_data.value == "filled"
        assert image_cell.property_data is not None
        assert image_cell.property_data.value == "sample.png"

        replaced = client.property_data.update_or_create_task_properties(
            task_id=task_id,
            inventory_id=seeded_inventory[0].id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
            properties=[
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_image.id,
                        column_sequence=sequence_by_id[dc_image.id],
                    ),
                    value=ImagePropertyValue(file_path=str(image_path)),
                    trial_number=image_trial.trial_number,
                )
            ],
            return_scope="block",
        )
        replaced_cell = next(
            col
            for interval in replaced[0].data
            for trial in interval.trials
            for col in trial.data_columns
            if col.id == dc_image.id and col.property_data is not None
        )
        assert replaced_cell.property_data.value == "sample.png"

        cleared = client.property_data.update_or_create_task_properties(
            task_id=task_id,
            inventory_id=seeded_inventory[0].id,
            block_id=block_id,
            lot_id=lot.id if lot else None,
            properties=[
                TaskPropertyCreate(
                    interval_combination=interval_id,
                    data_template=dt,
                    data_column=TaskDataColumn(
                        data_column_id=dc_image.id,
                        column_sequence=sequence_by_id[dc_image.id],
                    ),
                    value=None,
                    trial_number=image_trial.trial_number,
                )
            ],
            return_scope="block",
        )
        cleared_cell = next(
            col
            for interval in cleared[0].data
            for trial in interval.trials
            for col in trial.data_columns
            if col.id == dc_image.id and trial.trial_number == image_trial.trial_number
        )
        if cleared_cell.property_data is not None:
            assert cleared_cell.property_data.value is None
            assert cleared_cell.property_data.storage_key is None
            assert cleared_cell.property_data.job is None
    finally:
        if task_id:
            with suppress(NotFoundError):
                client.tasks.delete(id=task_id)
        if dt_id:
            with suppress(NotFoundError):
                client.data_templates.delete(id=dt_id)
        for dc_id in dc_ids:
            with suppress(NotFoundError):
                client.data_columns.delete(id=dc_id)
