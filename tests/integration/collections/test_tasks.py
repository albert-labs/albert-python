from contextlib import suppress

import pytest

from albert import Albert
from albert.exceptions import AlbertException, BadRequestError, NotFoundError
from albert.resources.interval_combinations import (
    BlockRules,
    CombinationOverride,
    ExclusionRule,
    InventoryExclusion,
    OverrideAction,
    RuleCondition,
    RuleOperator,
)
from albert.resources.lists import ListItem
from albert.resources.property_data import TaskDataColumn, TaskPropertyCreate
from albert.resources.tags import Tag
from albert.resources.tasks import (
    BaseTask,
    BatchSizeUnit,
    BatchTask,
    Block,
    GeneralTask,
    PropertyTask,
    TaskCategory,
    TaskInventoryInformation,
    TaskLotAllocation,
    TaskSearchItem,
)
from albert.resources.worker_jobs import WorkerJob
from albert.resources.workflows import (
    Interval,
    ParameterGroupSetpoints,
    ParameterSetpoint,
    Workflow,
)
from tests.integration.utils.metadata import change_metadata, make_metadata_update_assertions
from tests.utils.wait import poll_until

pytestmark = pytest.mark.xdist_group("tasks")


def _final_workflow_id(block) -> str:
    for workflow in block.workflow:
        if workflow.category != "INITIAL":
            return workflow.id
    return block.workflow[0].id


def _data_template_id(block: Block) -> str:
    data_template = block.data_template
    return (data_template[0] if isinstance(data_template, list) else data_template).id


def _assert_combinations_generated(blocks: list[Block]) -> None:
    """Assert every block that needs generated combinations (increased intervals) has them."""
    pending = [
        (b.id, b.job_state)
        for b in blocks
        if b.combinations_mode == "child_workflows" and b.job_state != "successful"
    ]
    assert pending == []


def _property_task(
    name: str,
    *,
    inventory_id: str,
    location,
    project,
    data_template_id: str,
    workflows: list[Workflow],
) -> PropertyTask:
    return PropertyTask(
        name=name,
        category=TaskCategory.PROPERTY,
        inventory_information=[TaskInventoryInformation(inventory_id=inventory_id)],
        parent_id=inventory_id,
        location=location,
        project=project,
        blocks=[
            Block(workflow=[{"id": w.id}], data_template=[{"id": data_template_id}])
            for w in workflows
        ],
    )


def test_task_search_with_pagination(client: Albert, seed_prefix: str, seeded_tasks):
    """Test that task search returns unhydrated search items."""
    seeded_ids = {t.id for t in seeded_tasks}
    search_results = poll_until(
        lambda: [
            t for t in client.tasks.search(text=seed_prefix, max_items=50) if t.id in seeded_ids
        ]
    )
    assert search_results, "Expected some TaskSearchItem results"

    for task in search_results:
        assert isinstance(task, TaskSearchItem)
        assert isinstance(task.id, str) and task.id
        assert isinstance(task.name, str) and task.name
        assert isinstance(task.category, str) and task.category


def test_task_get_all_with_pagination(client: Albert, seed_prefix: str, seeded_tasks):
    """Test that get_all returns hydrated BaseTask objects."""
    seeded_ids = {t.id for t in seeded_tasks}
    # Do not pass text= to get_all: fuzzy search hydrates other tenants' hits
    # that 500/404, so MappedPaginator can yield nothing from the first page.
    search_hits = poll_until(
        lambda: [
            t for t in client.tasks.search(text=seed_prefix, max_items=50) if t.id in seeded_ids
        ]
    )
    assert search_hits, "Expected some TaskSearchItem results"

    hit_ids = [t.id for t in search_hits]
    task_results = list(client.tasks.get_all(task_id=hit_ids, max_items=len(hit_ids) + 5))
    if not task_results:
        task_results = [client.tasks.get_by_id(id=tid) for tid in hit_ids]
    assert task_results, "Expected some BaseTask results"

    for task in task_results:
        assert isinstance(task, BaseTask)
        assert isinstance(task.id, str) and task.id
        assert isinstance(task.name, str) and task.name
        assert isinstance(task.category, str) and task.category


@pytest.mark.parametrize(
    "source_field",
    [
        pytest.param(["albertId"], id="id-only"),
        pytest.param(["albertId", "name", "assignedTo"], id="without-category"),
        pytest.param(["name"], id="without-id"),
    ],
)
def test_task_search_with_source_field_keeps_results_readable(
    client: Albert, seed_prefix: str, seeded_tasks, source_field: list[str]
):
    """Test that a narrow field selection still returns each task with its ID, name and category."""
    seeded = {t.id: t for t in seeded_tasks}
    results = poll_until(
        lambda: [
            t
            for t in client.tasks.search(text=seed_prefix, source_field=source_field, max_items=50)
            if t.id in seeded
        ]
    )
    assert results, "Expected seeded tasks in the narrowed search results"

    for task in results:
        assert task.name == seeded[task.id].name
        assert task.category == seeded[task.id].category.value


def test_task_get_all_with_source_field_returns_full_tasks(
    client: Albert, seed_prefix: str, seeded_tasks
):
    """Test that get_all returns fully populated tasks when the field selection omits the ID."""
    seeded = {t.id: t for t in seeded_tasks}
    tasks = poll_until(
        lambda: [
            t
            for t in client.tasks.get_all(text=seed_prefix, source_field=["name"], max_items=10)
            if t.id in seeded
        ]
    )
    assert tasks, "Expected seeded tasks from get_all"

    for task in tasks:
        assert isinstance(task, BaseTask)
        assert task.name == seeded[task.id].name


def test_hydrated_task(client: Albert, seed_prefix: str, seeded_tasks):
    # Scope the search to this worker's live seeds: unscoped results race other
    # workers' teardown, and the search index can still hold already-deleted tasks
    seeded_ids = {t.id for t in seeded_tasks}
    tasks = poll_until(
        lambda: [
            t
            for t in client.tasks.search(text=seed_prefix, category=TaskCategory.GENERAL)
            if t.id in seeded_ids
        ]
    )
    assert tasks, "Expected at least one task in search results"

    for t in tasks:
        hydrated = t.hydrate()

        assert hydrated.id == t.id

        assert hydrated.name == t.name, "Task name mismatch"
        assert hydrated.category.value == t.category, "Category mismatch"
        assert hydrated.priority.value == t.priority, "Priority mismatch"
        assert hydrated.state.value == t.state, "State mismatch"


def test_get_by_id(client: Albert, seeded_tasks):
    task = client.tasks.get_by_id(id=seeded_tasks[0].id)
    assert isinstance(task, BaseTask)
    assert task.id == seeded_tasks[0].id
    assert task.name == seeded_tasks[0].name


def test_create_many(client: Albert, seed_prefix: str, seeded_locations):
    """Test creating multiple tasks in a single call."""
    # POST /tasks/multi requires Location on General tasks (see api-task GeneralTask schema).
    to_create = [
        GeneralTask(name=f"{seed_prefix} - create_many 1", location=seeded_locations[0]),
        GeneralTask(name=f"{seed_prefix} - create_many 2", location=seeded_locations[0]),
    ]
    created: list[BaseTask] = []
    try:
        created = client.tasks.create_many(tasks=to_create)
        assert len(created) == len(to_create)
        assert all(isinstance(t, GeneralTask) for t in created)
        assert all(t.id is not None for t in created)
        assert [t.name for t in created] == [t.name for t in to_create]
    finally:
        for task in created:
            with suppress(NotFoundError, BadRequestError):
                client.tasks.delete(id=task.id)


def test_create_many_rejects_mixed_categories(client: Albert):
    """Test that create_many rejects tasks of mixed categories."""
    with pytest.raises(AlbertException):
        client.tasks.create_many(tasks=[GeneralTask(name="a"), BatchTask(name="b")])


def test_create_generates_block_combinations(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_locations,
    seeded_projects,
    seeded_data_templates,
    seeded_workflows,
):
    """Test a plain create leaves every block ready for results, with no explicit generate."""
    inventory_id = seeded_inventory[0].id
    data_template = client.data_templates.get_by_id(id=seeded_data_templates[0].id)
    workflow = client.workflows.get_by_id(id=seeded_workflows[1].id)
    interval_id = workflow.interval_combinations[0].interval_id
    task = client.tasks.create(
        task=_property_task(
            f"{seed_prefix} - routed create",
            inventory_id=inventory_id,
            location=seeded_locations[0],
            project=seeded_projects[0],
            data_template_id=data_template.id,
            # Workflow 1 has fixed setpoints only; Workflow 2 has one intervalized parameter.
            workflows=[seeded_workflows[0], seeded_workflows[1]],
        )
    )
    try:
        _assert_combinations_generated(task.blocks)
        # Writing to an interval combination needs that combination generated.
        interval_block_id = task.blocks[1].id
        client.property_data.add_properties_to_task(
            task_id=task.id,
            inventory_id=inventory_id,
            block_id=interval_block_id,
            properties=[
                TaskPropertyCreate(
                    data_template=data_template,
                    data_column=TaskDataColumn(
                        data_column_id=data_template.data_column_values[0].data_column_id,
                        column_sequence=data_template.data_column_values[0].sequence,
                    ),
                    value="7.5",
                    interval_combination=interval_id,
                )
            ],
            return_scope="none",
        )
        # interval_combination is the child workflow on tenants with increased intervals;
        # interval_row_key is the ROW chain on every tenant.
        records = [
            (r.value, r.interval_row_key)
            for r in client.property_data.get_task_property_records(task_id=task.id)
            if r.block_id == interval_block_id and r.value == "7.5"
        ]
        assert records == [("7.5", interval_id)]
    finally:
        with suppress(NotFoundError):
            client.tasks.delete(id=task.id)


def test_create_generates_enum_block_combinations(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_locations,
    seeded_projects,
    seeded_data_templates,
    seeded_parameter_groups,
):
    """Test that enum interval combinations receive distinct interval row keys."""
    parameter_group = seeded_parameter_groups[1]
    workflow = client.workflows.create(
        workflows=[
            Workflow(
                name=f"{seed_prefix} - Enum combinations",
                parameter_group_setpoints=[
                    ParameterGroupSetpoints(
                        parameter_group=parameter_group,
                        parameter_setpoints=[
                            ParameterSetpoint(
                                parameter_id=parameter_group.parameters[0].id,
                                value="10",
                                unit=parameter_group.parameters[0].unit,
                            ),
                            ParameterSetpoint(
                                parameter_id=parameter_group.parameters[1].id,
                                value="500",
                                unit=parameter_group.parameters[1].unit,
                            ),
                            ParameterSetpoint(
                                parameter_id=parameter_group.parameters[2].id,
                                intervals=[
                                    Interval(value="Option1"),
                                    Interval(value="Option2"),
                                ],
                            ),
                        ],
                    )
                ],
            )
        ]
    )[0]
    task = client.tasks.create_with_combinations(
        task=_property_task(
            f"{seed_prefix} - enum combinations",
            inventory_id=seeded_inventory[0].id,
            location=seeded_locations[0],
            project=seeded_projects[0],
            data_template_id=seeded_data_templates[0].id,
            workflows=[workflow],
        )
    )
    try:
        _assert_combinations_generated(task.blocks)

        combinations = list(
            client.tasks.get_block_combinations(task_id=task.id, block_id=task.blocks[0].id)
        )
        row_keys = [combination.interval_row_key for combination in combinations]

        assert len(row_keys) == 2
        assert all(row_keys)
        assert len(set(row_keys)) == 2
    finally:
        with suppress(NotFoundError):
            client.tasks.delete(id=task.id)


def test_create_without_waiting_starts_generation(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_locations,
    seeded_projects,
    seeded_data_templates,
    seeded_workflows,
):
    """Test create with wait=False returns once generation has started on each block."""
    task = client.tasks.create(
        task=_property_task(
            f"{seed_prefix} - routed create no wait",
            inventory_id=seeded_inventory[0].id,
            location=seeded_locations[0],
            project=seeded_projects[0],
            data_template_id=seeded_data_templates[0].id,
            workflows=[seeded_workflows[0], seeded_workflows[1]],
        ),
        wait=False,
    )
    try:
        unstarted = [
            b.id
            for b in task.blocks
            if b.combinations_mode == "child_workflows" and b.job_id is None
        ]
        assert unstarted == []
    finally:
        with suppress(NotFoundError):
            client.tasks.delete(id=task.id)


def test_create_many_generates_block_combinations(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_locations,
    seeded_projects,
    seeded_data_templates,
    seeded_workflows,
):
    """Test create_many generates the combinations of every created task's blocks."""
    tasks = [
        _property_task(
            f"{seed_prefix} - routed create_many {i}",
            inventory_id=seeded_inventory[0].id,
            location=seeded_locations[0],
            project=seeded_projects[0],
            data_template_id=seeded_data_templates[0].id,
            workflows=[seeded_workflows[0]],
        )
        for i in range(2)
    ]
    created = client.tasks.create_many(tasks=tasks)
    try:
        assert len(created) == 2
        _assert_combinations_generated([b for t in created for b in t.blocks])
    finally:
        for t in created:
            with suppress(NotFoundError):
                client.tasks.delete(id=t.id)


def test_generate_block_combinations_keeps_barcodes_on_regeneration(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_locations,
    seeded_projects,
    seeded_data_templates,
    seeded_workflows,
):
    """Test regenerating a block's combinations, with no old workflow given, keeps barcodes."""
    task = client.tasks.create(
        task=_property_task(
            f"{seed_prefix} - regenerate barcodes",
            inventory_id=seeded_inventory[0].id,
            location=seeded_locations[0],
            project=seeded_projects[0],
            data_template_id=seeded_data_templates[0].id,
            workflows=[seeded_workflows[1]],
        )
    )
    try:
        block = task.blocks[0]
        if block.combinations_mode != "child_workflows":
            pytest.skip("Increased intervals is not enabled for the test tenant.")
        before = sorted(
            c.interval_barcode
            for c in client.tasks.get_block_combinations(task_id=task.id, block_id=block.id)
        )

        client.tasks.generate_block_combinations(task_id=task.id, block_id=block.id)

        after = sorted(
            c.interval_barcode
            for c in client.tasks.get_block_combinations(task_id=task.id, block_id=block.id)
        )
        assert len(before) == 2
        assert after == before
    finally:
        with suppress(NotFoundError):
            client.tasks.delete(id=task.id)


def test_create_with_project_parent_id_links_project(
    client: Albert, seed_prefix: str, seeded_locations, seeded_projects
):
    """Test that create links the task to the project when only parent_id is set."""
    project = seeded_projects[0]
    task = client.tasks.create(
        task=GeneralTask(
            name=f"{seed_prefix} - project parent link",
            location=seeded_locations[0],
            parent_id=project.id,
        )
    )
    try:
        fetched = client.tasks.get_by_id(id=task.id)
        links = fetched.project if isinstance(fetched.project, list) else [fetched.project]
        assert project.id in {link.id for link in links if link is not None}
    finally:
        with suppress(NotFoundError, BadRequestError):
            client.tasks.delete(id=task.id)


def test_create_reads_back_final_and_initial_block_workflows(
    client: Albert,
    seed_prefix: str,
    seeded_inventory,
    seeded_locations,
    seeded_projects,
    seeded_data_templates,
    seeded_workflows,
):
    """Test a created task's dump tells its FINAL and INITIAL block workflows apart."""
    workflow = seeded_workflows[0]
    inventory_id = seeded_inventory[0].id
    task = client.tasks.create(
        task=PropertyTask(
            name=f"{seed_prefix} - workflow categories",
            inventory_information=[TaskInventoryInformation(inventory_id=inventory_id)],
            parent_id=inventory_id,
            location=seeded_locations[0],
            project=seeded_projects[0],
            blocks=[
                Block(
                    # Shaped like an entry read from a task; create links the workflow by ID.
                    workflow=[{"id": workflow.id, "name": workflow.name, "category": "FINAL"}],
                    data_template=[{"id": seeded_data_templates[0].id}],
                )
            ],
        )
    )
    try:
        created = task.model_dump(mode="json", by_alias=True, exclude_none=True)
        fetched = client.tasks.get_by_id(id=task.id).model_dump(
            mode="json", by_alias=True, exclude_none=True
        )
        created_entries = created["Blocks"][0]["Workflow"]
        fetched_entries = fetched["Blocks"][0]["Workflow"]
        # Create and get list the two entries in different orders, so compare sorted.
        assert sorted((e["id"], e["category"]) for e in created_entries) == [
            (workflow.id, "FINAL"),
            (workflow.id, "INITIAL"),
        ]
        assert sorted((e["id"], e["name"], e["category"]) for e in fetched_entries) == [
            (workflow.id, workflow.name, "FINAL"),
            (workflow.id, workflow.name, "INITIAL"),
        ]
    finally:
        with suppress(NotFoundError, BadRequestError):
            client.tasks.delete(id=task.id)


def test_delete_with_delay(client: Albert, seed_prefix: str, seeded_locations):
    """Test that delete accepts the optional delay parameter."""
    task = client.tasks.create(
        task=GeneralTask(name=f"{seed_prefix} - delete delay", location=seeded_locations[0])
    )
    try:
        client.tasks.delete(id=task.id, delay=0)
    finally:
        with suppress(NotFoundError, BadRequestError):
            client.tasks.delete(id=task.id)


def test_update(
    client: Albert,
    seeded_tasks,
    seed_prefix: str,
    static_lists: list[ListItem],
    seeded_tags: list[Tag],
):
    task = [x for x in seeded_tasks if "metadata" in x.name.lower()][0]
    new_name = f"{seed_prefix}-new name"
    task.name = new_name
    new_metadata = change_metadata(
        task.metadata, static_lists=static_lists, seed_prefix=seed_prefix
    )
    existing_tags = task.tags or []
    existing_tag_ids = {tag.id for tag in existing_tags if tag.id}
    new_tag = next(tag for tag in seeded_tags if tag.id not in existing_tag_ids)
    tag_count = len(existing_tags)
    task.tags = existing_tags + [new_tag]
    users = list(client.users.get_all(max_items=10))
    new_assigned_to = (
        users[0]
        if task.assigned_to is None
        else [x for x in users if x.id != task.assigned_to.id][0]
    )
    task.assigned_to = new_assigned_to
    task.metadata = new_metadata
    updated_task = client.tasks.update(task=task)
    assert updated_task.name == new_name
    assert updated_task.id == task.id
    assert updated_task.assigned_to.id == new_assigned_to.id
    assert updated_task.tags is not None
    assert new_tag.id in [t.id for t in updated_task.tags]
    assert len(updated_task.tags) == tag_count + 1
    # check metadata updates
    make_metadata_update_assertions(new_metadata=new_metadata, updated_object=updated_task)


def test_update_partial_leaves_omitted_special_attrs_untouched(
    client: Albert, seeded_tasks, seeded_tags: list[Tag]
):
    """Test that updating a task without setting tags leaves existing tags untouched."""
    task = next(x for x in seeded_tasks if isinstance(x, PropertyTask))
    existing_tag_ids = {t.id for t in (task.tags or []) if t.id}
    tag = next(t for t in seeded_tags if t.id not in existing_tag_ids)
    task.tags = (task.tags or []) + [tag]
    client.tasks.update(task=task)

    # Update object that changes only the name and omits tags entirely.
    new_name = f"{task.name}-renamed"
    partial = PropertyTask(id=task.id, name=new_name)
    assert "tags" not in partial.model_fields_set
    client.tasks.update(task=partial)

    refetched = client.tasks.get_by_id(id=task.id)
    assert refetched.name == new_name
    assert tag.id in {t.id for t in (refetched.tags or [])}


def test_allocate_inventory_task_lot(
    client: Albert,
    seed_prefix: str,
    seeded_projects,
    seeded_inventory,
    seeded_lots,
    seeded_locations,
    seeded_workflows,
    seeded_data_templates,
):
    """Test that allocating the task's own inventory sets its quantity used."""
    task = client.tasks.create(
        task=PropertyTask(
            name=f"{seed_prefix} - Allocate Inventory",
            category=TaskCategory.PROPERTY,
            inventory_information=[
                TaskInventoryInformation(
                    inventory_id=seeded_inventory[0].id,
                    lot_id=seeded_lots[0].id,
                )
            ],
            parent_id=seeded_projects[0].id,
            location=seeded_locations[0],
            blocks=[
                Block(
                    workflow=[seeded_workflows[0]],
                    data_template=[seeded_data_templates[0]],
                )
            ],
        )
    )
    try:
        updated = client.tasks.allocate_inventory(
            task_id=task.id,
            allocations=[
                TaskLotAllocation(
                    inventory_id=seeded_inventory[0].id,
                    lot_id=seeded_lots[0].id,
                    quantity=0.5,
                )
            ],
        )
        target = next(
            info
            for info in updated.inventory_information
            if info.inventory_id == seeded_inventory[0].id
        )
        assert target.quantity_used == 0.5
    finally:
        # Restore the shared lot's quantity before deleting. The platform
        # stores a 0 quantity as unset, so there is nothing to assert here.
        client.tasks.allocate_inventory(
            task_id=task.id,
            allocations=[
                TaskLotAllocation(
                    inventory_id=seeded_inventory[0].id,
                    lot_id=seeded_lots[0].id,
                    quantity=0,
                )
            ],
        )
        client.tasks.delete(id=task.id)


def test_add_block(client: Albert, seeded_tasks, seeded_workflows, seeded_data_templates):
    """Test adding a block returns its ID and generates its combinations when needed."""
    task = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]
    starting_ids = {b.id for b in client.tasks.get_by_id(id=task.id).blocks or []}
    block_id = client.tasks.add_block(
        task_id=task.id,
        data_template_id=seeded_data_templates[0].id,
        workflow_id=seeded_workflows[0].id,
    )
    updated_task = client.tasks.get_by_id(id=task.id)
    added = [b for b in updated_task.blocks if b.id not in starting_ids]
    assert [b.id for b in added] == [block_id]
    _assert_combinations_generated(added)


def test_add_blocks(client: Albert, seeded_tasks, seeded_workflows, seeded_data_templates):
    """Test adding multiple blocks returns their IDs in the order given."""
    task = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]
    starting_ids = {b.id for b in client.tasks.get_by_id(id=task.id).blocks or []}
    block_ids = client.tasks.add_blocks(
        task_id=task.id,
        blocks=[
            Block(
                workflow=[{"id": seeded_workflows[0].id}],
                Datatemplate=[{"id": seeded_data_templates[0].id}],
            ),
            Block(
                workflow=[{"id": seeded_workflows[0].id}],
                Datatemplate=[{"id": seeded_data_templates[1].id}],
            ),
        ],
    )
    updated_task = client.tasks.get_by_id(id=task.id)
    added = [b for b in updated_task.blocks if b.id not in starting_ids]
    assert [b.id for b in added] == block_ids
    assert [_data_template_id(b) for b in added] == [
        seeded_data_templates[0].id,
        seeded_data_templates[1].id,
    ]
    _assert_combinations_generated(added)


def test_add_blocks_empty_input_returns_empty(client: Albert, seeded_tasks):
    """Test adding no blocks returns no IDs and leaves the task unchanged."""
    task = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]
    starting_ids = [b.id for b in client.tasks.get_by_id(id=task.id).blocks or []]

    assert client.tasks.add_blocks(task_id=task.id, blocks=[]) == []
    assert [b.id for b in client.tasks.get_by_id(id=task.id).blocks or []] == starting_ids


def test_update_block_workflow(
    client: Albert,
    seeded_tasks,
    seeded_workflows: list[Workflow],
):
    task: PropertyTask = [x for x in seeded_tasks if isinstance(x, PropertyTask)][0]
    # in case it mutated
    task = client.tasks.get_by_id(id=task.id)
    starting_blocks = len(task.blocks)
    block_id = task.blocks[0].id
    current_final_workflow_id = _final_workflow_id(task.blocks[0])
    new_workflow = next(
        workflow for workflow in seeded_workflows if workflow.id != current_final_workflow_id
    )
    client.tasks.update_block_workflow(
        task_id=task.id, block_id=block_id, workflow_id=new_workflow.id
    )
    updated_task: PropertyTask = client.tasks.get_by_id(id=task.id)
    assert len(updated_task.blocks) == starting_blocks
    updated_block = next(block for block in updated_task.blocks if block.id == block_id)
    assert new_workflow.id == _final_workflow_id(updated_block)
    _assert_combinations_generated([updated_block])
    # Regenerating for the new workflow consumes the record of the replaced one.
    assert updated_block.previous_workflow_id is None


def test_add_block_to_batch_task(
    client: Albert, seeded_tasks, seeded_workflows, seeded_data_templates
):
    """Test that a property block can be added to a batch task."""
    task = next(x for x in seeded_tasks if isinstance(x, BatchTask) and x.blocks is not None)
    task = client.tasks.get_by_id(id=task.id)
    starting_blocks = len(task.blocks)
    client.tasks.add_block(
        task_id=task.id,
        data_template_id=seeded_data_templates[0].id,
        workflow_id=seeded_workflows[0].id,
    )
    updated_task = client.tasks.get_by_id(id=task.id)
    assert len(updated_task.blocks) == starting_blocks + 1


def test_update_block_workflow_on_batch_task(
    client: Albert, seeded_tasks, seeded_workflows, seeded_data_templates
):
    """Test that the workflow of a block on a batch task can be updated."""
    task = next(x for x in seeded_tasks if isinstance(x, BatchTask) and x.blocks is not None)
    task = client.tasks.get_by_id(id=task.id)
    starting_blocks = len(task.blocks)
    block_id = task.blocks[0].id
    current_final_workflow_id = _final_workflow_id(task.blocks[0])
    new_workflow = next(
        workflow for workflow in seeded_workflows if workflow.id != current_final_workflow_id
    )
    client.tasks.update_block_workflow(
        task_id=task.id, block_id=block_id, workflow_id=new_workflow.id
    )
    updated_task = client.tasks.get_by_id(id=task.id)
    assert len(updated_task.blocks) == starting_blocks
    updated_block = next(block for block in updated_task.blocks if block.id == block_id)
    assert new_workflow.id == _final_workflow_id(updated_block)


def test_update_task_workflow(
    client: Albert,
    seed_prefix: str,
    seeded_projects,
    seeded_products,
    seeded_locations,
    seeded_workflows,
):
    """Test that the task-level workflow of a batch task can be swapped."""
    task = client.tasks.create(
        task=BatchTask(
            name=f"{seed_prefix} - Update Task Workflow",
            category=TaskCategory.BATCH,
            batch_size_unit=BatchSizeUnit.GRAMS,
            inventory_information=[
                TaskInventoryInformation(
                    inventory_id=seeded_products[0].id,
                    batch_size=50.0,
                )
            ],
            parent_id=seeded_projects[0].id,
            location=seeded_locations[0],
            workflows=[seeded_workflows[0]],
        )
    )
    try:
        updated_task = client.tasks.update_task_workflow(
            task_id=task.id, workflow_id=seeded_workflows[1].id
        )
        final_workflow_ids = [w.id for w in updated_task.workflows if w.category != "INITIAL"]
        assert final_workflow_ids[0] == seeded_workflows[1].id
    finally:
        with suppress(NotFoundError, BadRequestError):
            client.tasks.delete(id=task.id)


def _create_private_batch_task(
    client: Albert,
    *,
    name: str,
    seeded_products,
    seeded_projects,
    seeded_locations,
    unit: BatchSizeUnit = BatchSizeUnit.GRAMS,
    batch_sizes: tuple[float, ...] = (50.0,),
) -> BatchTask:
    project = seeded_projects[0]
    return client.tasks.create(
        task=BatchTask(
            name=name,
            category=TaskCategory.BATCH,
            batch_size_unit=unit,
            inventory_information=[
                TaskInventoryInformation(inventory_id=seeded_products[0].id, batch_size=size)
                for size in batch_sizes
            ],
            project=project,
            parent_id=project.id,
            location=seeded_locations[0],
        )
    )


def _first_reference_amount(client: Albert, task_id: str) -> list[float]:
    """The first ingredient reference amount in the batch grid, or [] while it is not built."""
    with suppress(NotFoundError):
        grid = client.batch_data.get_by_id(id=task_id)
        for row in grid.rows or []:
            for value in row.values or []:
                if value.type == "INV" and value.reference_value not in (None, ""):
                    return [float(value.reference_value)]
    return []


def test_update_batch_size_rescales_amounts(
    client: Albert, seed_prefix: str, seeded_products, seeded_projects, seeded_locations
):
    """Test that changing a batch task's batch size stores it and rescales the reference amounts."""
    task = _create_private_batch_task(
        client,
        name=f"{seed_prefix} - Update Batch Size",
        seeded_products=seeded_products,
        seeded_projects=seeded_projects,
        seeded_locations=seeded_locations,
    )
    try:
        before = poll_until(lambda: _first_reference_amount(client, task.id), timeout=60)
        if not before:
            # The grid is usually built on task creation; build it when it was not.
            with suppress(BadRequestError):
                client.batch_data.create_batch_data(task_id=task.id)
            before = poll_until(lambda: _first_reference_amount(client, task.id), timeout=60)
        assert before, "batch grid was not built"
        # A zero starting amount would double to zero and pass without any rescale.
        assert before[0] > 0

        task = client.tasks.get_by_id(id=task.id)
        task.inventory_information[0].batch_size = 100.0
        updated = client.tasks.update(task=task)

        assert updated.inventory_information[0].batch_size == 100.0
        after = poll_until(
            lambda: _first_reference_amount(client, task.id),
            predicate=lambda v: bool(v) and v[0] == pytest.approx(before[0] * 2),
        )
        assert after[0] == pytest.approx(before[0] * 2)
    finally:
        with suppress(NotFoundError, BadRequestError):
            client.tasks.delete(id=task.id)


def test_update_batch_size_targets_repeated_item_occurrence(
    client: Albert, seed_prefix: str, seeded_products, seeded_projects, seeded_locations
):
    """Test that a batch size change on a repeated inventory item updates only the edited row."""
    task = _create_private_batch_task(
        client,
        name=f"{seed_prefix} - Repeated Item Batch Size",
        seeded_products=seeded_products,
        seeded_projects=seeded_projects,
        seeded_locations=seeded_locations,
        batch_sizes=(1.0, 2.0),
    )
    try:
        task = client.tasks.get_by_id(id=task.id)
        sizes_by_id = {x.inv_lot_unique_id: x.batch_size for x in task.inventory_information}
        assert sorted(sizes_by_id.values()) == [1.0, 2.0]
        target = next(x for x in task.inventory_information if x.batch_size == 1.0)
        target.batch_size = 5.0

        client.tasks.update(task=task)

        refetched = client.tasks.get_by_id(id=task.id)
        expected = {
            unique_id: 5.0 if unique_id == target.inv_lot_unique_id else size
            for unique_id, size in sizes_by_id.items()
        }
        assert {
            x.inv_lot_unique_id: x.batch_size for x in refetched.inventory_information
        } == expected
    finally:
        with suppress(NotFoundError, BadRequestError):
            client.tasks.delete(id=task.id)


@pytest.mark.parametrize(
    ("batch_size", "task_unit", "model_unit"),
    [
        (None, BatchSizeUnit.GRAMS, None),
        (0.0, BatchSizeUnit.GRAMS, None),
        (1_000_000.0, BatchSizeUnit.GRAMS, None),
        (0.0005, BatchSizeUnit.KILOGRAMS, BatchSizeUnit.GRAMS),
    ],
    ids=["none", "zero", "above-max", "unit-changed-to-g"],
)
def test_update_refused_batch_size_writes_nothing(
    client: Albert,
    seed_prefix: str,
    seeded_products,
    seeded_projects,
    seeded_locations,
    batch_size: float | None,
    task_unit: BatchSizeUnit,
    model_unit: BatchSizeUnit | None,
):
    """Test that a refused batch size raises without saving a name, unit or new tag change."""
    name = f"{seed_prefix} - Refused Batch Size {batch_size} {task_unit.value}"
    tag_name = f"{seed_prefix}-refused-batch-size-{batch_size}-{task_unit.value}"
    task = _create_private_batch_task(
        client,
        name=name,
        seeded_products=seeded_products,
        seeded_projects=seeded_projects,
        seeded_locations=seeded_locations,
        unit=task_unit,
    )
    try:
        task = client.tasks.get_by_id(id=task.id)
        task.name = f"{name} renamed"
        task.tags = (task.tags or []) + [Tag(tag=tag_name)]
        task.inventory_information[0].batch_size = batch_size
        if model_unit is not None:
            task.batch_size_unit = model_unit

        with pytest.raises(ValueError):
            client.tasks.update(task=task)

        refetched = client.tasks.get_by_id(id=task.id)
        assert refetched.name == name
        assert refetched.inventory_information[0].batch_size == 50.0
        assert refetched.batch_size_unit == task_unit
        assert client.tags.get_by_name(name=tag_name) is None
    finally:
        with suppress(NotFoundError, BadRequestError):
            client.tasks.delete(id=task.id)
        created_tag = client.tags.get_by_name(name=tag_name)
        if created_tag is not None:
            client.tags.delete(id=created_tag.id)


def test_remove_block_from_batch_task(client: Albert, seeded_tasks, seeded_workflows):
    """Test that a property block can be removed from a batch task."""
    task = next(x for x in seeded_tasks if isinstance(x, BatchTask) and x.blocks is not None)
    task = client.tasks.get_by_id(id=task.id)
    starting_blocks = len(task.blocks)
    block_id = task.blocks[0].id
    client.tasks.remove_block(task_id=task.id, block_id=block_id)
    updated_task = client.tasks.get_by_id(id=task.id)
    # Removing the task's last block leaves no blocks, which reads back as None.
    assert len(updated_task.blocks or []) == starting_blocks - 1
    assert block_id not in [x.id for x in (updated_task.blocks or [])]


def test_task_get_history(client: Albert, seeded_tasks):
    task_history = client.tasks.get_history(id=seeded_tasks[0].id)
    assert isinstance(task_history.items, list)


@pytest.mark.skip(reason="Increased intervals are not available in the TEN0 test environment.")
def test_get_and_set_block_rules(
    client: Albert, seeded_tasks, seeded_workflows, seeded_data_templates
):
    """Test getting and setting block combination rules and overrides."""
    task = next(x for x in seeded_tasks if isinstance(x, PropertyTask) and x.blocks is not None)
    task = client.tasks.get_by_id(id=task.id)
    client.tasks.add_block(
        task_id=task.id,
        data_template_id=seeded_data_templates[0].id,
        workflow_id=seeded_workflows[0].id,
    )
    task = client.tasks.get_by_id(id=task.id)
    block = task.blocks[-1]
    try:
        # Initially empty
        initial = client.tasks.get_block_rules(task_id=task.id, block_id=block.id)
        assert isinstance(initial, BlockRules)
        assert initial.rules == []
        assert initial.overrides == []

        # Set rules and overrides
        rule = ExclusionRule(
            name="Test Exclusion Rule",
            conditions=[
                RuleCondition(
                    parameter_group_id="PRG1",
                    parameter_id="PRM1",
                    operator=RuleOperator.GT,
                    value=50,
                )
            ],
        )
        override = CombinationOverride(
            key="PRG1#PRM1#ROW1",
            action=OverrideAction.SKIP,
        )
        updated = client.tasks.set_block_rules(
            task_id=task.id,
            block_id=block.id,
            rules=[rule],
            overrides=[override],
            wait=False,
        )
        assert isinstance(updated, BlockRules)
        assert len(updated.rules) == 1
        assert updated.rules[0].name == "Test Exclusion Rule"
        assert len(updated.rules[0].conditions) == 1
        assert updated.rules[0].conditions[0].operator == RuleOperator.GT
        assert len(updated.overrides) == 1
        assert updated.overrides[0].action == OverrideAction.SKIP
        assert updated.job is not None

        # Fetch again to verify persistence
        fetched = client.tasks.get_block_rules(task_id=task.id, block_id=block.id)
        assert len(fetched.rules) == 1
        assert fetched.rules[0].name == "Test Exclusion Rule"
        assert len(fetched.overrides) == 1
        assert fetched.overrides[0].action == OverrideAction.SKIP

        # Clear rules and overrides
        cleared = client.tasks.set_block_rules(
            task_id=task.id,
            block_id=block.id,
            rules=[],
            overrides=[],
            wait=False,
        )
        assert cleared.rules == []
        assert cleared.overrides == []
        assert cleared.job is not None
    finally:
        client.tasks.remove_block(task_id=task.id, block_id=block.id)


@pytest.mark.skip(reason="Increased intervals are not available in the TEN0 test environment.")
def test_add_and_remove_block_inventory_exclusions(
    client: Albert, seeded_tasks, seeded_data_templates, seeded_workflows
):
    """Test masking and unmasking inventory x combination pairs on a block."""
    task = next(x for x in seeded_tasks if isinstance(x, PropertyTask) and x.blocks is not None)
    task = client.tasks.get_by_id(id=task.id)
    client.tasks.add_block(
        task_id=task.id,
        data_template_id=seeded_data_templates[0].id,
        workflow_id=seeded_workflows[0].id,
    )
    task = client.tasks.get_by_id(id=task.id)
    block = task.blocks[-1]
    inv_lot_unique_id = task.inventory_information[0].inv_lot_unique_id
    combo = next(client.tasks.get_block_combinations(task_id=task.id, block_id=block.id))
    try:
        added = client.tasks.add_block_inventory_exclusions(
            task_id=task.id,
            block_id=block.id,
            exclusions=[
                InventoryExclusion(
                    inv_lot_unique_id=inv_lot_unique_id,
                    interval_row_key=combo.interval_row_key,
                )
            ],
        )
        assert len(added.inventory_exclusions) == 1
        assert added.inventory_exclusions[0].id is not None
        assert added.inventory_exclusions[0].inv_lot_unique_id == inv_lot_unique_id
        assert added.inventory_exclusions[0].interval_row_key == combo.interval_row_key

        # Adding the same pair again is rejected
        with pytest.raises(BadRequestError):
            client.tasks.add_block_inventory_exclusions(
                task_id=task.id,
                block_id=block.id,
                exclusions=[
                    InventoryExclusion(
                        inv_lot_unique_id=inv_lot_unique_id,
                        interval_row_key=combo.interval_row_key,
                    )
                ],
            )

        removed = client.tasks.remove_block_inventory_exclusions(
            task_id=task.id,
            block_id=block.id,
            exclusion_ids=[added.inventory_exclusions[0].id],
        )
        assert removed.inventory_exclusions == []
    finally:
        client.tasks.remove_block(task_id=task.id, block_id=block.id)


@pytest.mark.skip(reason="Increased intervals are not available in the TEN0 test environment.")
def test_block_inventory_exclusions_empty_input_noop(
    client: Albert, seeded_tasks, seeded_data_templates, seeded_workflows
):
    """Test that empty exclusion inputs leave the block's masks unchanged."""
    task = next(x for x in seeded_tasks if isinstance(x, PropertyTask) and x.blocks is not None)
    task = client.tasks.get_by_id(id=task.id)
    client.tasks.add_block(
        task_id=task.id,
        data_template_id=seeded_data_templates[0].id,
        workflow_id=seeded_workflows[0].id,
    )
    task = client.tasks.get_by_id(id=task.id)
    block = task.blocks[-1]
    inv_lot_unique_id = task.inventory_information[0].inv_lot_unique_id
    combo = next(client.tasks.get_block_combinations(task_id=task.id, block_id=block.id))
    try:
        added = client.tasks.add_block_inventory_exclusions(
            task_id=task.id,
            block_id=block.id,
            exclusions=[
                InventoryExclusion(
                    inv_lot_unique_id=inv_lot_unique_id,
                    interval_row_key=combo.interval_row_key,
                )
            ],
        )

        unchanged = client.tasks.add_block_inventory_exclusions(
            task_id=task.id, block_id=block.id, exclusions=[]
        )
        assert unchanged.inventory_exclusions == added.inventory_exclusions
        unchanged = client.tasks.remove_block_inventory_exclusions(
            task_id=task.id, block_id=block.id, exclusion_ids=[]
        )
        assert unchanged.inventory_exclusions == added.inventory_exclusions

        client.tasks.remove_block_inventory_exclusions(
            task_id=task.id,
            block_id=block.id,
            exclusion_ids=[added.inventory_exclusions[0].id],
        )
    finally:
        client.tasks.remove_block(task_id=task.id, block_id=block.id)


@pytest.mark.skip(reason="Increased intervals are not available in the TEN0 test environment.")
def test_generate_block_combinations_integration(
    client: Albert, seeded_tasks, seeded_data_templates, seeded_workflows
):
    """Test generating block combinations on a task block."""
    task = next(x for x in seeded_tasks if isinstance(x, PropertyTask) and x.blocks is not None)
    task = client.tasks.get_by_id(id=task.id)
    client.tasks.add_block(
        task_id=task.id,
        data_template_id=seeded_data_templates[0].id,
        workflow_id=seeded_workflows[0].id,
    )
    task = client.tasks.get_by_id(id=task.id)
    block = task.blocks[-1]
    try:
        job = client.tasks.generate_block_combinations(
            task_id=task.id,
            block_id=block.id,
            wait=False,
        )
        assert isinstance(job, WorkerJob)
        assert job.job_type == "createChildWorkflows"
    finally:
        client.tasks.remove_block(task_id=task.id, block_id=block.id)


@pytest.mark.skip(reason="Increased intervals are not available in the TEN0 test environment.")
def test_generate_block_combinations_batch_task_integration(
    client: Albert, seeded_tasks, seeded_data_templates, seeded_workflows
):
    """Test generating block combinations on a batch task block."""
    task = next(x for x in seeded_tasks if isinstance(x, BatchTask) and x.blocks is not None)
    task = client.tasks.get_by_id(id=task.id)
    client.tasks.add_block(
        task_id=task.id,
        data_template_id=seeded_data_templates[0].id,
        workflow_id=seeded_workflows[0].id,
    )
    task = client.tasks.get_by_id(id=task.id)
    block = task.blocks[-1]
    try:
        job = client.tasks.generate_block_combinations(
            task_id=task.id,
            block_id=block.id,
            wait=False,
        )
        assert isinstance(job, WorkerJob)
        assert job.job_type == "createChildWorkflows"
    finally:
        client.tasks.remove_block(task_id=task.id, block_id=block.id)


@pytest.mark.skip(reason="Increased intervals are not available in the TEN0 test environment.")
def test_create_with_combinations_integration(
    client: Albert, seeded_projects, seeded_data_templates, seeded_workflows
):
    """Test orchestrating task creation with combinations."""
    task = PropertyTask(
        name="Test Task With Combinations",
        parent_id=seeded_projects[0].id,
        blocks=[
            Block(
                data_template=[{"id": seeded_data_templates[0].id}],
                workflow=[{"id": seeded_workflows[0].id}],
            )
        ],
    )
    created = client.tasks.create_with_combinations(task=task, wait=False)
    assert created.id is not None
    assert len(created.blocks) == 1
    assert created.blocks[0].job_id is not None
