# Task Templates

Custom task templates store reusable defaults for Property, Batch, and General tasks. Creating a task from one involves reading the template, mapping its settings into a new task, and then creating that task.

A task template is different from a data template. A task template supplies task defaults such as the project, location, assignee, inventories, workflows, and data templates. A data template defines the columns of result data captured by a Property task block.

!!! warning "Template lineage does not apply template settings"
    Setting `sources` on a task records which template the task came from. It does not copy the template's settings into the task. The examples below map those settings explicitly and then set `sources` to preserve the lineage.

The examples cover standard Property, Batch, and General task templates. Run them in a sandbox first and replace the example ID with your custom template ID (`CTP...`).

## Shared setup

The examples use the same client, template ID, and conversion helpers.

When a template inventory entry contains exactly one lot, `task_inventories` carries it into the new task. When it contains no lots or multiple lots, the new inventory entry is left without an assigned lot. Set `lot_id` explicitly when several lots are available. An entry without an inventory item (`id` is `None`) only presets a batch size, so `task_inventories` skips it.

!!! example "Set up the template conversion helpers"
    ```python
    from albert import Albert
    from albert.resources.custom_templates import DataTemplateInventory, Priority
    from albert.resources.tasks import (
        TaskInventoryInformation,
        TaskPriority,
        TaskSource,
        TaskSourceType,
    )

    client = Albert()
    TEMPLATE_ID = "CTP123"


    def task_inventories(
        inventories: list[DataTemplateInventory] | None,
    ) -> list[TaskInventoryInformation]:
        return [
            TaskInventoryInformation(
                inventory_id=item.id,
                lot_id=item.lots[0].id if item.lots and len(item.lots) == 1 else None,
                batch_size=item.batch_size,
            )
            for item in inventories or []
            if item.id
        ]


    def task_priority(priority: Priority | None) -> TaskPriority | None:
        return TaskPriority(priority.value) if priority is not None else None
    ```

To find a template by name instead of using its ID, search for it and then retrieve the fully populated template:

```python
matches = client.custom_templates.search(text="Stability", max_items=10)
template_hit = next(iter(matches))
template = client.custom_templates.get_by_id(id=template_hit.id)
TEMPLATE_ID = template.id
```

## Create a Property task from a template

This example copies the template's project, location, assignee, priority, due date, notes, tags, inventories, entity type, and blocks. Each block keeps its workflow, data template, interval mode, rules, and overrides.

The example uses `create_with_combinations` when the template contains increased-interval settings. Otherwise, it uses `create`.

!!! example "Create a Property task from a custom template"
    ```python
    from albert.resources.custom_templates import PropertyData
    from albert.resources.tasks import Block as TaskBlock
    from albert.resources.tasks import PropertyTask

    template = client.custom_templates.get_by_id(id=TEMPLATE_ID)
    data = template.data

    if not isinstance(data, PropertyData):
        raise TypeError(f"{TEMPLATE_ID} is not a Property task template.")
    if not data.blocks:
        raise ValueError("The Property task template has no blocks.")
    if not task_inventories(data.inventories):
        raise ValueError("The Property task template has no inventory entries.")
    if any(
        workflow.combination
        for template_block in data.blocks
        for workflow in template_block.workflow or []
    ):
        raise ValueError(
            "This example does not translate workflow combination grids. "
            "Use a template whose blocks use rules and overrides instead."
        )

    blocks = []
    for template_block in data.blocks:
        if len(template_block.datatemplate or []) != 1 or not template_block.workflow:
            raise ValueError("Each template block needs one data template and at least one workflow.")
        blocks.append(
            TaskBlock(
                data_template=[{"id": template_block.datatemplate[0].id}],
                workflow=[{"id": workflow.id} for workflow in template_block.workflow],
                intervals_start_from=template_block.intervals_start_from,
                rules=template_block.rules,
                overrides=template_block.overrides,
            )
        )

    task_name = data.name or template.name
    parent_id = data.project.id if data.project else None
    entity_type = (
        {"id": template.entity_type.id} if template.entity_type and template.entity_type.id else None
    )
    property_task = PropertyTask(
        name=task_name,
        parent_id=parent_id,
        location=data.location,
        assigned_to=data.assigned_to,
        priority=task_priority(data.priority),
        due_date=data.due_date,
        notes=data.notes,
        tags=data.tags,
        inventory_information=task_inventories(data.inventories),
        entity_type=entity_type,
        blocks=blocks,
        sources=[TaskSource(id=TEMPLATE_ID, type=TaskSourceType.TEMPLATE)],
    )

    use_combinations = data.increased_intervals or any(
        block.rules or block.overrides for block in data.blocks
    )
    if use_combinations:
        task = client.tasks.create_with_combinations(task=property_task)
    else:
        task = client.tasks.create(task=property_task)

    print(task.id)
    ```

To override a template default, change the corresponding assignment before constructing `PropertyTask`. For example, set `task_name = "Viscosity screen run 12"` or `parent_id = "PRO123"`. Fields not copied from the template can also be supplied directly on `PropertyTask`.

## Create a Batch task from a template

This example copies the template's inventories, batch size unit, and workflows. Every inventory entry must have a batch size before the Batch task can be created. If the template has no workflow, the example uses `WFL1`, the platform default workflow with no parameter groups.

!!! example "Create a Batch task from a custom template"
    ```python
    from albert.resources.custom_templates import BatchData
    from albert.resources.tasks import BatchSizeUnit, BatchTask

    template = client.custom_templates.get_by_id(id=TEMPLATE_ID)
    data = template.data

    if not isinstance(data, BatchData):
        raise TypeError(f"{TEMPLATE_ID} is not a Batch task template.")

    inventories = task_inventories(data.inventories)
    if not inventories:
        raise ValueError("The Batch task template has no inventory entries.")
    if any(item.batch_size is None for item in inventories):
        raise ValueError("Every Batch task inventory entry needs a batch size.")

    workflows = [{"id": workflow.id} for workflow in data.workflow or []]
    if not workflows:
        workflows = [{"id": "WFL1"}]

    task_name = data.name or template.name
    parent_id = data.project.id if data.project else None
    entity_type = (
        {"id": template.entity_type.id} if template.entity_type and template.entity_type.id else None
    )
    batch_task = BatchTask(
        name=task_name,
        parent_id=parent_id,
        location=data.location,
        assigned_to=data.assigned_to,
        priority=task_priority(data.priority),
        due_date=data.due_date,
        notes=data.notes,
        tags=data.tags,
        inventory_information=inventories,
        entity_type=entity_type,
        batch_size_unit=(BatchSizeUnit(data.batch_size_unit) if data.batch_size_unit else None),
        workflows=workflows,
        sources=[TaskSource(id=TEMPLATE_ID, type=TaskSourceType.TEMPLATE)],
    )

    task = client.tasks.create(task=batch_task)
    print(task.id)
    ```

## Create a General task from a template

This example also copies the General template's metadata and parent ID. A location is required in this example, so it stops before creation when the template does not provide one.

!!! example "Create a General task from a custom template"
    ```python
    from albert.resources.custom_templates import GeneralData
    from albert.resources.tasks import GeneralTask

    template = client.custom_templates.get_by_id(id=TEMPLATE_ID)
    data = template.data

    if not isinstance(data, GeneralData):
        raise TypeError(f"{TEMPLATE_ID} is not a General task template.")
    if data.location is None:
        raise ValueError("Set a location before creating the General task.")

    task_name = data.name or template.name
    parent_id = data.parent_id or (data.project.id if data.project else None)
    entity_type = (
        {"id": template.entity_type.id} if template.entity_type and template.entity_type.id else None
    )
    general_task = GeneralTask(
        name=task_name,
        parent_id=parent_id,
        location=data.location,
        assigned_to=data.assigned_to,
        priority=task_priority(data.priority),
        notes=data.notes,
        tags=data.tags,
        metadata=data.metadata or {},
        entity_type=entity_type,
        sources=[TaskSource(id=TEMPLATE_ID, type=TaskSourceType.TEMPLATE)],
    )

    task = client.tasks.create(task=general_task)
    print(task.id)
    ```

## Verify the created task

Retrieve the task and compare its fields with the template. In particular, check the project, inventories and lots, workflows, data templates, assignee, and entity type. The `sources` field should contain the original custom template ID.

```python
created = client.tasks.get_by_id(id=task.id)
print(created.name)
print(created.sources)
```

When testing in a sandbox, delete the created task after verification:

```python
client.tasks.delete(id=task.id)
```

## Current limitations

- Batch with QC templates are not covered. The Batch example accepts `BatchData`, not `QCBatchData`.
- The Property example copies interval rules and overrides, but it does not translate the legacy workflow-combination grid stored in `Workflow.combination`. It stops before creation when that grid is present.
- General template notebook content referenced by `notebook_id` is not copied by the General example.
- An ambiguous inventory entry with multiple lots is created without an assigned lot. Choose the intended lot explicitly when required.
- These examples use the typed custom-template models. A template with settings not represented by those models needs its mapping reviewed separately before those settings are copied.
