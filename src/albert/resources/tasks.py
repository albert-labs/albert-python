from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, Field, TypeAdapter
from typing_extensions import deprecated

from albert.core.base import BaseAlbertModel
from albert.core.shared.enums import SecurityClass
from albert.core.shared.identifiers import (
    BlockId,
    InventoryId,
    LotId,
    RowId,
    TaskId,
    WorkflowId,
)
from albert.core.shared.models.base import EntityLinkWithName
from albert.core.shared.models.patch import PatchDatum, PatchPayload
from albert.core.shared.types import (
    MetadataItem,
    SerializeAsEntityLink,
    SerializeAsEntityLinkWithName,
)
from albert.resources._mixins import HydrationMixin
from albert.resources.data_templates import DataTemplate
from albert.resources.interval_combinations import CombinationOverride, ExclusionRule
from albert.resources.locations import Location
from albert.resources.projects import Project
from albert.resources.tagged_base import BaseTaggedResource
from albert.resources.teams import Team
from albert.resources.users import User
from albert.resources.workflows import Workflow


class TaskCategory(str, Enum):
    """The kind of lab work a task represents.

    The category determines which concrete task class is used and is set
    automatically by that subclass; you normally do not set it by hand.

    Attributes
    ----------
    PROPERTY : str
        Testing and documenting the properties of products, formulas, or raw
        materials. Corresponds to [`PropertyTask`][albert.resources.tasks.PropertyTask].
    BATCH : str
        Manufacturing a batch of a formulation inside Albert. Corresponds to
        [`BatchTask`][albert.resources.tasks.BatchTask].
    GENERAL : str
        Any lab work that is not a batch or property task (for example
        equipment calibration). Corresponds to [`GeneralTask`][albert.resources.tasks.GeneralTask].
    BATCH_WITH_QC : str
        A batch task that also carries quality-control data. A variant of
        [`BatchTask`][albert.resources.tasks.BatchTask].
    REACTION_BATCH : str
        A synthesis batch task created from a reaction on a reaction worksheet.
        Corresponds to [`ReactionBatchTask`][albert.resources.tasks.ReactionBatchTask].
    """

    PROPERTY = "Property"
    BATCH = "Batch"
    GENERAL = "General"
    BATCH_WITH_QC = "BatchWithQC"
    REACTION_BATCH = "ReactionBatch"


class BatchSizeUnit(str, Enum):
    """Unit of measure for the size of a batch made in a [`BatchTask`][albert.resources.tasks.BatchTask].

    The enum values are the exact wire strings the platform expects;
    note the non-SI capitalization ``"Kg"`` (lowercase ``"kg"`` is rejected).
    The SDK performs **no unit conversion**. For mass-tracked inventory the
    platform stores ``batch_size`` and batch-data amounts in **kilograms**
    regardless of this unit; ``batch_size_unit`` only selects the unit used to
    display them. Convert before sending: a 500 g batch is
    ``batch_size=0.5`` with ``batch_size_unit=BatchSizeUnit.GRAMS``, and
    sending ``batch_size=500`` with ``"g"`` displays as 500000 g.

    Attributes
    ----------
    GRAMS : str
        Grams (``"g"``).
    KILOGRAMS : str
        Kilograms (``"Kg"``).
    POUNDS : str
        Pounds (``"lbs"``).
    """

    GRAMS = "g"
    KILOGRAMS = "Kg"
    POUNDS = "lbs"


class TaskSourceType(str, Enum):
    """What kind of thing a task was created from.

    Attributes
    ----------
    TASK : str
        The task was created from another existing task (``"task"``).
    TEMPLATE : str
        The task was created from a task template (``"template"``).
    """

    TASK = "task"
    TEMPLATE = "template"


class TaskSource(BaseAlbertModel):
    """A reference to the task or template a task was created from.

    Recorded in [`sources`][albert.resources.tasks.BaseTask.sources] to trace where a task originated."""

    id: str
    """The ID of the originating task or template."""

    type: TaskSourceType
    """Whether ``id`` points to a task or a template."""


class TaskPriority(str, Enum):
    """How urgent a task is, used for triage and sorting work queues.

    Attributes
    ----------
    HIGH : str
        Highest urgency (``"High"``).
    MEDIUM : str
        Normal urgency (``"Medium"``).
    LOW : str
        Lowest urgency (``"Low"``).
    """

    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class HistoryEntity(str, Enum):
    """The kind of entity a task-history query is scoped to.

    Used when requesting the change history of a task (see
    [`get_history`][albert.collections.tasks.TaskCollection.get_history]).

    Attributes
    ----------
    WORKFLOW : str
        Limit history to workflow-related changes (``"workflow"``).
    """

    WORKFLOW = "workflow"


class IntervalId(BaseAlbertModel):
    id: str
    """The interval ID (for example `ROW2XROW4`)."""


class BlockLevelInventoryInformation(BaseAlbertModel):
    id: str
    """ID of the inventory item (format `INV...`)."""

    lot_id: str | None = Field(default=None, alias="lotId")
    """ID of the lot of the inventory item (format `LOT...`)."""

    inv_lot_unique_id: str | None = Field(default=None, alias="invLotUniqueId")
    """Combined inventory and lot identifier for the item."""


class BlockState(BaseAlbertModel):
    id: str = Field(description="The ID of the block.")
    expanded: bool | None = Field(default=None, alias="expand")
    """Whether the block is expanded in the task page."""

    intervals: list[IntervalId] | None = Field(
        default=None,
        alias="Interval",
        description="The IDs of the interval (e.g., id: ROW2XROW4)",
    )
    inventory: list[BlockLevelInventoryInformation] | None = Field(default=None, alias="Inventory")
    """The inventory items shown at block level."""


class PageState(BaseAlbertModel):
    left_panel_expanded: bool | None = Field(default=None, alias="leftPanelExpand")
    """Whether the left panel is expanded in the task page."""

    blocks: list[BlockState] | None = Field(default=None, alias="Block")
    """The display state of each block on the task page."""


class Target(BaseAlbertModel):
    data_column_unique_id: str | None = Field(alias="dataColumnUniqueId", default=None)
    """Unique ID of the data column the target applies to."""

    value: str | None = Field(default=None)
    """The target value for the data column."""


class DataTemplateAndTargets(BaseAlbertModel):
    id: str
    """ID of the data template (format `DAT...`)."""

    targets: list[Target]
    """The target values set for the data template's columns."""


class Standard(BaseAlbertModel):
    id: str = Field(frozen=True)
    """ID of the standard."""

    standard_id: str | None = Field(alias="standardId", frozen=True, default=None)
    """Identifier of the standard within its organization."""

    name: str | None = Field(default=None, frozen=True)
    """Name of the standard."""

    standard_organization: str | None = Field(
        alias="standardOrganization", default=None, frozen=True
    )
    """Name of the organization that publishes the standard."""

    standard_organization_id: int | None = Field(
        alias="standardOrganizationId", default=None, frozen=True
    )
    """Numeric ID of the organization that publishes the standard."""


class BlockDataTemplateInfo(BaseAlbertModel):
    id: str = Field(alias="id")
    """ID of the data template (format `DAT...`)."""

    name: str
    """Name of the data template."""

    full_name: str | None = Field(alias="fullName", default=None)
    """Full display name of the data template."""

    standards: Standard | None = Field(default=None, alias="Standards")
    """The standard the data template follows, if any."""

    targets: list[Target] | None = Field(default=None, alias="Targets")
    """The target values set for the data template's columns."""


class TaskState(str, Enum):
    """Where a task is in its lifecycle, from creation through completion.

    The state generally advances as work progresses: an unclaimed task is
    picked up, started, finished, and eventually closed (or cancelled).

    State is coupled to the assignee: a task without an assignee is always
    ``Unclaimed``, and a task cannot be ``Not Started`` or ``In Progress``
    with no one assigned. Creating a task without an assignee defaults its
    state to ``Unclaimed``; see
    [`create`][albert.collections.tasks.TaskCollection.create].

    Attributes
    ----------
    UNCLAIMED : str
        Created but not yet assigned to or claimed by anyone.
    NOT_STARTED : str
        Claimed or assigned, but work has not begun.
    IN_PROGRESS : str
        Work is actively underway.
    COMPLETED : str
        The work has been finished.
    CLOSED : str
        Finalized and no longer active.
    CANCELLED : str
        Abandoned before completion.
    """

    UNCLAIMED = "Unclaimed"
    NOT_STARTED = "Not Started"
    IN_PROGRESS = "In Progress"
    COMPLETED = "Completed"
    CLOSED = "Closed"
    CANCELLED = "Cancelled"


class TaskInventoryInformation(BaseAlbertModel):
    """Which inventory item (and optionally which lot) a task acts on.

    Every task references one or more inventory items through this model, stored
    on [`inventory_information`][albert.resources.tasks.BaseTask.inventory_information]. What is required depends on the
    task type:

    - [`BatchTask`][albert.resources.tasks.BatchTask]: ``inventory_id`` and ``batch_size`` are required
      (you are making a quantity of that item).
    - [`PropertyTask`][albert.resources.tasks.PropertyTask] and [`GeneralTask`][albert.resources.tasks.GeneralTask]: ``inventory_id`` is
      required and ``lot_id`` is recommended (the specific physical lot tested)."""

    inventory_id: InventoryId = Field(alias="id")
    """The ID of the inventory item used in the task (serialized as ``id``)."""

    lot_id: LotId | None = Field(alias="lotId", default=None)
    """The ID of the specific lot used. Recommended for property and general tasks so results attach to the right physical material."""

    lot_number: str | None = Field(default=None, alias="lotNumber")
    """The human-readable lot number of the item."""

    inv_lot_unique_id: str | None = Field(alias="invLotUniqueId", default=None)
    """A combined inventory-and-lot identifier used internally."""

    batch_size: float | None = Field(alias="batchSize", default=None)
    """The quantity to make of the related inventory item. Required for [`BatchTask`][albert.resources.tasks.BatchTask].

    For mass-tracked inventory this value is in kilograms, whatever the task's
    [`batch_size_unit`][albert.resources.tasks.BatchTask.batch_size_unit] (which only sets
    the display unit): 500 g is ``0.5``."""

    selected_lot: bool | None = Field(alias="selectedLot", exclude=True, frozen=True, default=None)
    """Read-only. Whether this lot is the one selected for the task."""

    barcode_id: str | None = Field(alias="barcodeId", default=None)
    """The barcode identifier of the physical item, if scanned."""

    quantity_used: float | None = Field(alias="quantityUsed", default=None)
    """The amount of the item consumed by the task."""

    selected_lot: bool | None = Field(alias="selectedLot", default=None, exclude=True)
    """Read-only. Whether this lot is the one selected for the task."""

    inventory_on_hand: float | None = Field(
        default=None, alias="inventoryOnHand", exclude=True, frozen=True
    )
    """Read-only. Amount on hand of the output lot, populated on [`ReactionBatchTask`][albert.resources.tasks.ReactionBatchTask] rows once the task is completed. Mass is kilograms, volume is litres."""

    parent_unit: str | None = Field(default=None, alias="parentUnit", exclude=True, frozen=True)
    """Read-only. Display unit hint for the output lot on a [`ReactionBatchTask`][albert.resources.tasks.ReactionBatchTask]: ``mass`` displays kilograms, ``volume`` displays litres."""

    location: EntityLinkWithName | None = Field(
        default=None, alias="Location", exclude=True, frozen=True
    )
    """Read-only. Location of the output lot on a [`ReactionBatchTask`][albert.resources.tasks.ReactionBatchTask], set once the task is completed."""


class Block(BaseAlbertModel):
    """A single unit of testing within a property or batch task.

    A block pairs a [`DataTemplate`][albert.resources.data_templates.DataTemplate]
    (the results/data columns to capture) with a
    [`Workflow`][albert.resources.workflows.Workflow] (the parameter conditions
    under which the data is collected). A [`PropertyTask`][albert.resources.tasks.PropertyTask] or
    [`BatchTask`][albert.resources.tasks.BatchTask] can hold multiple blocks. Block IDs look like
    ``"BLK..."``.

    Blocks are normally created and modified through the task collection rather
    than constructed directly; see
    [`add_block`][albert.collections.tasks.TaskCollection.add_block],
    [`update_block_workflow`][albert.collections.tasks.TaskCollection.update_block_workflow], and
    [`remove_block`][albert.collections.tasks.TaskCollection.remove_block]. Measured
    results for a block are recorded through
    [`PropertyDataCollection`][albert.collections.property_data.PropertyDataCollection]."""

    id: str | None = Field(default=None)
    """The block's ID (``"BLK..."``). Assigned by Albert; ``None`` before the block is created."""

    workflow: list[SerializeAsEntityLink[Workflow]] = Field(alias="Workflow", min_length=1)
    """The workflow(s) defining the parameter conditions for the block.

    At least one is required. When no parameter groups apply, use ``WFL1``, the
    platform default workflow with no parameter groups ("No Parameter Group").
    It is pre-provisioned and does not need to be created via
    [`create`][albert.collections.workflows.WorkflowCollection.create].
    For custom setpoints, register a workflow via
    [`create`][albert.collections.workflows.WorkflowCollection.create] and link by ID.
    """

    data_template: (
        list[BlockDataTemplateInfo]
        | DataTemplateAndTargets
        | list[SerializeAsEntityLink[DataTemplate]]
    ) = Field(alias="Datatemplate", min_length=1, max_length=1)
    """The single data template describing the data columns to capture, and any associated targets."""

    parameter_quantity_used: dict | None = Field(
        alias="parameterQuantityUsed", default=None, exclude=True
    )
    """Read-only internal mapping of parameter quantities consumed by the block."""

    job_id: str | None = Field(default=None, alias="jobId", exclude=True)
    """The worker job generating this block's child workflows, when one has been posted (format ``JOB...``). Serialized as ``jobId``."""

    job_state: str | None = Field(default=None, alias="jobState", exclude=True)
    """State of the worker job in [`job_id`][albert.resources.tasks.Block.job_id], or ``None`` when no job is associated. Serialized as ``jobState``."""

    combinations_mode: str | None = Field(default=None, alias="combinationsMode", exclude=True)
    """Read-only. How the block's interval combinations are kept: ``"child_workflows"`` when increased intervals is enabled for your tenant (combinations are generated for the block whenever it is added or its workflow changes), ``"legacy"`` otherwise. ``None`` on blocks you build yourself."""

    previous_workflow_id: str | None = Field(
        default=None, alias="previousWorkflowId", exclude=True
    )
    """Read-only. The workflow this block was switched from, until combinations are generated for its new workflow (format ``WFL...``). ``None`` otherwise, or when increased intervals is not enabled for your tenant."""

    intervals_start_from: Literal["all", "none"] | None = Field(
        default=None, alias="intervalsStartFrom"
    )
    """Baseline mode controlling combination generation on this block's workflow:

    - Exclude Mode (``"all"``, default): starts with the full Cartesian product (all combinations included). Rules and overrides prune out unwanted variants.
    - Include Mode (``"none"``): starts with zero combinations (an empty set). Rules and manual overrides selectively pull in combinations, ideal for sparse screening or DoE.

    Omitted when increased intervals is disabled or when the block has no intervals."""

    rules: list[ExclusionRule] | None = Field(default=None, exclude=True)
    """Combination rules for this block. Conditions within a single rule use AND logic, while multiple rules use OR logic (excluding combinations in Exclude Mode, including in Include Mode). Persisted via [`set_block_rules`][albert.collections.tasks.TaskCollection.set_block_rules] or during [`create_with_combinations`][albert.collections.tasks.TaskCollection.create_with_combinations]. Always ``None`` on blocks read from task endpoints; use [`get_block_rules`][albert.collections.tasks.TaskCollection.get_block_rules] to read them."""

    overrides: list[CombinationOverride] | None = Field(default=None, exclude=True)
    """Combination overrides targeting specific variants on this block by parameter values. Supports ``skip`` (exclude) or ``unskip`` (include) actions, and always takes precedence over rules. In Include Mode, set ``is_manual=True`` to cherry-pick combinations. Persisted via [`set_block_rules`][albert.collections.tasks.TaskCollection.set_block_rules] or during [`create_with_combinations`][albert.collections.tasks.TaskCollection.create_with_combinations]. Always ``None`` on blocks read from task endpoints; use [`get_block_rules`][albert.collections.tasks.TaskCollection.get_block_rules] to read them."""

    @property
    @deprecated(
        "`Block.combinations_count` is deprecated and will be removed in a future release; "
        "read `combinations_count` from the block's final Workflow instead."
    )
    def combinations_count(self) -> int | None:
        """Deprecated alias for the ``combinations_count`` of the block's final workflow."""
        for workflow in self.workflow or []:
            count = getattr(workflow, "combinations_count", None)
            if count is not None:
                return count
        return None


class QCTarget(BaseAlbertModel):
    formula_id: str | None = Field(alias="formulaId", default=None)
    """ID of the formula the target applies to."""

    target: str | None = Field(default=None)
    """The quality-control target for the formula."""


class QCWorkflowTargets(BaseAlbertModel):
    workflow_id: str | None = Field(alias="id", default=None)
    """ID of the workflow (format `WFL...`)."""

    task_name: str | None = Field(alias="taskName", default=None)
    """Name of the task the workflow belongs to."""

    targets: list[QCTarget] | None = Field(alias="Targets", default=None)
    """The quality-control targets set for each formula."""


class QCTaskData(BaseAlbertModel):
    data_template_id: str = Field(alias="datatemplateId")
    """ID of the data template the quality-control data is for (format `DAT...`)."""

    workflows: list[QCWorkflowTargets] | None = Field(alias="Workflows", default=None)
    """The workflows with their quality-control targets."""


class TaskEntityType(BaseAlbertModel):
    id: str | None = Field(default=None)
    custom_category: str = Field(default=None, alias="customCategory", exclude=True, frozen=True)


class BaseTask(BaseTaggedResource):
    """Shared fields and behavior for every kind of task.

    A task is a unit of lab work. This base class is not used directly; instead
    pick the concrete type that matches the work:

    - [`PropertyTask`][albert.resources.tasks.PropertyTask]: test and document properties of products,
      formulas, or raw materials. Holds [`Block`][albert.resources.tasks.Block] objects and captures
      measured property data.
    - [`BatchTask`][albert.resources.tasks.BatchTask]: manufacture a batch of a formulation inside Albert.
    - [`GeneralTask`][albert.resources.tasks.GeneralTask]: any other lab work (for example equipment
      calibration) that is neither a batch nor a property task.

    Tasks are managed through
    [`TaskCollection`][albert.collections.tasks.TaskCollection] (``client.tasks``). The
    [`category`][albert.resources.tasks.BaseTask.category] field distinguishes the subclasses and is set
    automatically by each one. Task IDs look like ``"TAS..."``."""

    id: str | None = Field(alias="albertId", default=None)
    """The task's ID (``"TAS..."``, serialized as ``albertId``). Assigned by Albert; ``None`` before the task is created."""

    name: str
    """Human-readable name of the task. Required."""

    category: TaskCategory
    """The task type. Set automatically by the concrete subclass."""

    parent_id: str | None = Field(alias="parentId", default=None)
    """The ID of the parent project this task belongs to."""

    metadata: dict[str, MetadataItem] = Field(alias="Metadata", default_factory=dict)
    """Custom metadata fields keyed by name."""

    sources: list[TaskSource] | None = Field(default_factory=list, alias="Sources")
    """The task(s) or template(s) this task was created from."""

    inventory_information: list[TaskInventoryInformation] = Field(
        alias="Inventories", default=None
    )
    """The inventory item(s) (and optionally lot(s)) the task acts on."""

    location: SerializeAsEntityLink[Location] | None = Field(default=None, alias="Location")
    """Where the task is performed."""

    priority: TaskPriority | None = Field(default=None)
    """The task's urgency."""

    security_class: SecurityClass | None = Field(alias="class", default=None)
    """Access-control classification (serialized as ``class``)."""

    pass_fail: bool | None = Field(alias="passOrFail", default=None)
    """Whether the task is evaluated as pass/fail."""

    notes: str | None = Field(default=None)
    """Free-text notes."""

    start_date: str | None = Field(alias="startDate", default=None)
    """Read-only. Date work started (``YYYY-MM-DD``)."""

    due_date: str | None = Field(alias="dueDate", default=None)
    """Target completion date (``YYYY-MM-DD``)."""

    claimed_date: str | None = Field(alias="claimedDate", default=None)
    """Read-only. Date the task was claimed."""

    completed_date: str | None = Field(alias="completedDate", default=None)
    """Read-only. Date the task was completed."""

    closed_date: str | None = Field(alias="closedDate", default=None)
    """Read-only. Date the task was closed."""

    result: str | None = Field(default=None)
    """Overall result summary for the task."""

    state: TaskState | None = Field(default=None)
    """Current lifecycle state of the task. A task without an ``assigned_to`` is always ``Unclaimed``; ``Not Started`` and ``In Progress`` require an assignee. On create, a missing state defaults to ``Unclaimed`` when the task has no assignee."""

    project: SerializeAsEntityLink[Project] | list[SerializeAsEntityLink[Project]] | None = Field(
        default=None, alias="Project"
    )
    """The project(s) the task is associated with."""

    assigned_to: (
        SerializeAsEntityLinkWithName[User] | SerializeAsEntityLinkWithName[Team] | None
    ) = Field(default=None, alias="AssignedTo")
    """The user or team responsible for the task. When ``None``, the task is unassigned and its ``state`` must be ``Unclaimed`` (terminal states such as ``Completed`` are allowed on create for ingestion flows)."""

    page_state: PageState | None = Field(
        alias="PageState",
        default=None,
    )
    """Internal UI layout state for the task page."""

    entity_type: TaskEntityType | None = Field(default=None, alias="EntityType")
    """Internal entity-type classification."""


class PropertyTask(BaseTask):
    """A task that tests and documents the properties of a material.

    Use a property task to measure and record properties of products, formulas,
    or raw materials. A property task holds one or more [`Block`][albert.resources.tasks.Block] objects,
    each pairing a data template (what to capture) with a workflow (the
    conditions). Measured results are recorded per block, interval, and trial
    through [`PropertyDataCollection`][albert.collections.property_data.PropertyDataCollection]
    (``client.property_data``) and roll up to the associated inventory item's
    properties.

    Inherits all shared fields from [`BaseTask`][albert.resources.tasks.BaseTask]. Its [`category`][albert.resources.tasks.PropertyTask.category] is
    always [`PROPERTY`][albert.resources.tasks.TaskCategory.PROPERTY]. Create and manage property tasks with
    [`TaskCollection`][albert.collections.tasks.TaskCollection] (``client.tasks``); add
    blocks with [`add_block`][albert.collections.tasks.TaskCollection.add_block].

    !!! example
        ```python
        from albert.resources.tasks import PropertyTask

        task = PropertyTask(name="Viscosity screen", parent_id="PROA9999999")
        ```
    Notes
    -----
    All other fields (``location``, ``priority``, ``due_date``, ``state``,
    ``assigned_to``, dates, and so on) are inherited from [`BaseTask`][albert.resources.tasks.BaseTask].
    """

    category: Literal[TaskCategory.PROPERTY] = TaskCategory.PROPERTY
    """Always `PROPERTY` for a property task."""

    blocks: list[Block] | None = Field(alias="Blocks", default=None)
    """The blocks (data template + workflow pairs) that define what data the task captures."""

    qc_task: bool | None = Field(alias="qcTask", default=None)
    """Whether this property task is a quality-control task."""

    batch_task_id: str | None = Field(alias="batchTaskId", default=None)
    """The ID of a related batch task, if this task tests material made by one."""

    target: str | None = Field(default=None)
    """A target value or specification associated with the task. Notes ----- All other fields (``location``, ``priority``, ``due_date``, ``state``, ``assigned_to``, dates, and so on) are inherited from [`BaseTask`][albert.resources.tasks.BaseTask]."""


class BatchTask(BaseTask):
    """A task that manufactures a batch of a formulation inside Albert.

    Use a batch task after creating a new formulation to make a physical
    quantity of it. The item to make and the amount are given through
    [`inventory_information`][albert.resources.tasks.BatchTask.inventory_information] (``inventory_id`` and ``batch_size`` are
    required for batch tasks), with the unit set by [`batch_size_unit`][albert.resources.tasks.BatchTask.batch_size_unit].

    Inherits all shared fields from [`BaseTask`][albert.resources.tasks.BaseTask]. Its [`category`][albert.resources.tasks.BatchTask.category] is
    [`BATCH`][albert.resources.tasks.TaskCategory.BATCH] (or [`BATCH_WITH_QC`][albert.resources.tasks.TaskCategory.BATCH_WITH_QC] when
    quality-control data is attached). Create and manage batch tasks with
    [`TaskCollection`][albert.collections.tasks.TaskCollection] (``client.tasks``).

    !!! example
        ```python
        from albert.resources.tasks import BatchTask
        from albert.resources.tasks import TaskInventoryInformation

        task = BatchTask(
            name="Make 500 g of Formula A",
            parent_id="PROA9999999",
            inventory_information=[
                TaskInventoryInformation(inventory_id="INVEXP9999999", batch_size=500)
            ],
        )
        ```
    Notes
    -----
    All other fields (``location``, ``priority``, ``due_date``, ``state``,
    ``assigned_to``, dates, and so on) are inherited from [`BaseTask`][albert.resources.tasks.BaseTask].
    """

    category: Literal[TaskCategory.BATCH, TaskCategory.BATCH_WITH_QC] = TaskCategory.BATCH
    """`BATCH`, or `BATCH_WITH_QC` when quality-control data is attached."""

    batch_size_unit: BatchSizeUnit | None = Field(alias="batchSizeUnit", default=None)
    """The unit used to display the batch size (grams, kilograms, or pounds).

    Does not change how ``batch_size`` is stored; mass batch sizes are always sent
    in kilograms."""

    qc_task: bool | None = Field(alias="qcTask", default=None)
    """Whether this is a quality-control batch task."""

    batch_task_id: str | None = Field(alias="batchTaskId", default=None)
    """The ID of a related batch task."""

    target: str | None = Field(default=None)
    """A target value or specification associated with the task."""

    qc_task_data: list[QCTaskData] | None = Field(alias="QCTaskData", default=None)
    """Quality-control data associated with the batch task. Notes ----- All other fields (``location``, ``priority``, ``due_date``, ``state``, ``assigned_to``, dates, and so on) are inherited from [`BaseTask`][albert.resources.tasks.BaseTask]."""

    workflows: list[SerializeAsEntityLink[Workflow]] | None = Field(alias="Workflow", default=None)
    """Workflow(s) associated with the batch task.

    When the task does not involve parameter groups, use ``WFL1``, the platform
    default workflow with no parameter groups ("No Parameter Group"). It is
    pre-provisioned and does not need to be created via
    [`create`][albert.collections.workflows.WorkflowCollection.create].
    For workflows with parameter setpoints, register via
    [`create`][albert.collections.workflows.WorkflowCollection.create] and link by
    the returned ID.
    """

    blocks: list[Block] | None = Field(alias="Blocks", default=None)
    """Blocks associated with the batch task, when it captures data."""


class GeneralTask(BaseTask):
    """A task for lab work that is neither a batch nor a property task.

    Use a general task for anything that does not fit the other two types, such
    as equipment calibration or maintenance. General tasks do not hold blocks
    and capture no property data.

    Inherits all fields from [`BaseTask`][albert.resources.tasks.BaseTask]; its [`category`][albert.resources.tasks.GeneralTask.category] is always
    [`GENERAL`][albert.resources.tasks.TaskCategory.GENERAL]. Only [`name`][albert.resources.tasks.BaseTask.name] is required.
    Create and manage general tasks with
    [`TaskCollection`][albert.collections.tasks.TaskCollection] (``client.tasks``).

    !!! example
        ```python
        from albert.resources.tasks import GeneralTask

        task = GeneralTask(name="Calibrate rheometer")
        ```
    """

    category: Literal[TaskCategory.GENERAL] = TaskCategory.GENERAL
    """Always `GENERAL` for a general task."""


class ReactionUnitOverride(BaseAlbertModel):
    """A per-row unit override on a [`ReactionBatchTask`][albert.resources.tasks.ReactionBatchTask].

    Sets the display unit for a single row of the reaction grid, identified by
    its ``stt_id``. Rows without an override use the task's
    [`default_unit`][albert.resources.tasks.ReactionBatchTask.default_unit]."""

    stt_id: str = Field(alias="sttId")
    """The reaction grid row ID (format ``STT...``)."""

    unit: str
    """The display unit for the row (for example ``g`` or ``mg``)."""


class ReactionBatchTask(BatchTask):
    """A synthesis batch task created from a reaction on a reaction worksheet.

    A reaction batch task manufactures the product of a recorded reaction: it
    links back to its source reaction, worksheet, and designs, and its
    [`inventory_information`][albert.resources.tasks.BaseTask.inventory_information]
    rows expose the output lot once the task is completed. The reaction grid
    itself (reagents, picked lots, products, actuals) is managed through
    [`BatchDataCollection`][albert.collections.batch_data.BatchDataCollection]
    (``client.batch_data.get_reaction``).

    Reaction batch tasks are created by the platform from a reaction; the SDK
    reads them but does not create them. Inherits all fields from
    [`BatchTask`][albert.resources.tasks.BatchTask]; its
    [`category`][albert.resources.tasks.ReactionBatchTask.category] is always
    [`REACTION_BATCH`][albert.resources.tasks.TaskCategory.REACTION_BATCH].

    !!! example
        ```python
        task = client.tasks.get_by_id(id="TASREA1")
        task.category
        # <TaskCategory.REACTION_BATCH: 'ReactionBatch'>
        ```
    """

    category: Literal[TaskCategory.REACTION_BATCH] = TaskCategory.REACTION_BATCH
    """Always `REACTION_BATCH` for a reaction batch task."""

    reaction_id: str | None = Field(default=None, alias="reactionId", exclude=True, frozen=True)
    """Read-only. The ID of the source reaction (format ``RXN...``)."""

    reaction_name: str | None = Field(
        default=None, alias="reactionName", exclude=True, frozen=True
    )
    """Read-only. The title of the source reaction, frozen at task creation. Omitted on older tasks."""

    worksheet_id: str | None = Field(default=None, alias="worksheetId", exclude=True, frozen=True)
    """Read-only. The worksheet the source reaction was created on (format ``WKS...``)."""

    reagents_design_id: str | None = Field(
        default=None, alias="reagentsDesignId", exclude=True, frozen=True
    )
    """Read-only. The reagents design on the reaction worksheet (format ``DES...``)."""

    products_design_id: str | None = Field(
        default=None, alias="productsDesignId", exclude=True, frozen=True
    )
    """Read-only. The products design on the reaction worksheet (format ``DES...``)."""

    inventory_id: InventoryId | None = Field(
        default=None, alias="inventoryId", exclude=True, frozen=True
    )
    """Read-only. The Reaction-category inventory item minted for the reaction product (format ``INV...``)."""

    default_unit: str | None = Field(default=None, alias="defaultUnit", exclude=True, frozen=True)
    """Read-only. Display unit for lot on-hand amounts. Defaults to kilograms when omitted."""

    units: list[ReactionUnitOverride] | None = Field(
        default=None, alias="Units", exclude=True, frozen=True
    )
    """Read-only. Per-row unit overrides for the reaction grid. See [`ReactionUnitOverride`][albert.resources.tasks.ReactionUnitOverride]."""


TaskUnion = Annotated[
    PropertyTask | BatchTask | GeneralTask | ReactionBatchTask,
    Field(..., discriminator="category"),
]
TaskAdapter = TypeAdapter(TaskUnion)


class TaskHistoryEvent(BaseAlbertModel):
    state: str
    action: str
    """The kind of change recorded (for example a state change or field edit)."""

    action_at: datetime = Field(alias="actionAt")
    """When the change happened."""

    user: SerializeAsEntityLink[User] = Field(alias="User")
    """The user who made the change."""

    old_value: Any | None = Field(default=None, alias="oldValue")
    """The value before the change."""

    new_value: Any | None = Field(default=None, alias="newValue")
    """The value after the change."""


class TaskHistory(BaseAlbertModel):
    """The chronological record of changes made to a task.

    Returned by [`get_history`][albert.collections.tasks.TaskCollection.get_history],
    this wraps the individual change events (state changes, field edits, and so
    on) recorded for a task."""

    items: list[TaskHistoryEvent] = Field(alias="Items")
    """The history events, each describing one change (its action, timestamp, acting user, and old/new values)."""


class TaskPatchDatum(PatchDatum):
    """One task change that targets a single inventory item, such as its batch size."""

    inv_lot_unique_id: str | None = Field(default=None, alias="invLotUniqueId")
    """The inventory item the change applies to (format ``INV...#LOT...#1``)."""


class TaskPatchPayload(PatchPayload):
    """A payload for a PATCH request to update a Task."""

    data: list[PatchDatum | TaskPatchDatum]
    """The change operations to apply to the task."""

    id: str
    """The id of the Task to be updated."""


class AllocatedLot(BaseAlbertModel):
    """One lot and the quantity drawn from it within an allocation.

    Pass inside [`TaskParameterAllocation`][albert.resources.tasks.TaskParameterAllocation]
    to record consumption of a special parameter's inventory item from one or
    more lots. Used with
    [`allocate_inventory`][albert.collections.tasks.TaskCollection.allocate_inventory].

    !!! example
        ```python
        from albert.resources.tasks import AllocatedLot

        lot = AllocatedLot(lot_id="LOT9999999", quantity=1.5)
        ```
    """

    lot_id: LotId = Field(alias="id")
    """The lot consumed (format ``LOT...``). Serialized as ``id``."""

    quantity: float
    """The amount drawn from this lot."""


class TaskLotAllocation(BaseAlbertModel):
    """An allocation against the task's own inventory.

    Sets the absolute quantity of one inventory item + lot pair consumed by the
    task. Pass a list of these (optionally mixed with
    [`TaskParameterAllocation`][albert.resources.tasks.TaskParameterAllocation]) to
    [`allocate_inventory`][albert.collections.tasks.TaskCollection.allocate_inventory].

    !!! example
        ```python
        from albert.resources.tasks import TaskLotAllocation

        allocation = TaskLotAllocation(
            inventory_id="INVB9999999", lot_id="LOT9999999", quantity=0.5
        )
        ```
    """

    inventory_id: InventoryId
    """The inventory item consumed (format ``INV...``). Must be one of the task's inventory items."""

    lot_id: LotId
    """The lot consumed (format ``LOT...``). Must be a lot of ``inventory_id`` listed on the task."""

    quantity: float
    """The total quantity of the item + lot pair consumed. An absolute value, not a delta. Pass ``0`` to clear the recorded quantity (a cleared quantity reads back as unset)."""

    occurrence: int | None = Field(default=None)
    """Which row to target when the same inventory item and lot appear on the task more than once (the 1-based occurrence suffix of the task's inventory tuple)."""


class TaskParameterAllocation(BaseAlbertModel):
    """An allocation against an inventory-linked special parameter on a block's workflow.

    Records consumption of the inventory item selected on an Equipment,
    Consumables, or Templates parameter row. The target row is resolved from
    the block's workflow by
    [`allocate_inventory`][albert.collections.tasks.TaskCollection.allocate_inventory]:
    for an intervalized parameter, the matching interval row; otherwise the
    parameter's own row.

    !!! example
        ```python
        from albert.resources.tasks import AllocatedLot, TaskParameterAllocation

        allocation = TaskParameterAllocation(
            inventory_id="INVC9999999",
            lots=[AllocatedLot(lot_id="LOT9999999", quantity=1.5)],
            parameter="Light Source",
        )
        ```
    """

    inventory_id: InventoryId
    """The inventory item consumed (format ``INV...``). Must be selected on a special parameter of the block's workflow."""

    lots: list[AllocatedLot] = Field(min_length=1)
    """The lot(s) the consumed quantity is drawn from."""

    parameter: str | None = Field(default=None)
    """The special parameter's name or short name (e.g. ``"Light Source"``). Required when the same item is selected on more than one parameter row of the workflow."""

    row_id: RowId | None = Field(default=None)
    """The workflow row to allocate against (format ``ROW...``). Overrides automatic resolution."""


class QuantityUsedEntry(BaseAlbertModel):
    """Internal wire shape for one special-parameter allocation entry."""

    row_id: RowId = Field(alias="rowId")
    """The resolved workflow row being allocated against. Serialized as ``rowId``."""

    workflow_id: WorkflowId = Field(alias="workflowId")
    """The block's current workflow (format ``WFL...``). Serialized as ``workflowId``."""

    inventory_id: InventoryId = Field(alias="invId")
    """The inventory item consumed (format ``INV...``). Serialized as ``invId``."""

    block_id: BlockId = Field(alias="blockId")
    """The block holding the parameter row (format ``BLK...``). Serialized as ``blockId``."""

    lots: list[AllocatedLot] = Field(alias="lot")
    """The lots and quantities consumed. Serialized as ``lot``."""


class QuantityUsedPatchDatum(PatchDatum):
    """Internal wire shape for a task-level (inventory tuple) allocation operation."""

    inv_lot_unique_id: str = Field(alias="invLotUniqueId")
    """The task-level inventory tuple targeted (format ``{inventoryId}#{lotId}#{occurrence}``). Serialized as ``invLotUniqueId``."""


class TaskSearchInventory(BaseAlbertModel):
    id: str | None = None
    """ID of the inventory item (format `INV...`)."""

    name: str | None = None
    """Name of the inventory item."""

    albert_id_and_name: str | None = Field(default=None, alias="albertIdAndName")
    """The inventory ID and name combined for display."""


class TaskSearchDataTemplate(BaseAlbertModel):
    id: str | None = None
    """ID of the data template (format `DAT...`)."""

    name: str
    """Name of the data template."""


class TaskSearchLot(BaseAlbertModel):
    number: str | None = None
    """The lot number."""

    selected_lot: bool | None = Field(default=None, alias="selectedLot")
    """Whether this lot is the one selected for the task."""


class TaskSearchLocation(BaseAlbertModel):
    name: str
    """Name of the location where the task is performed."""


class TaskSearchTag(BaseAlbertModel):
    tag_name: str = Field(alias="tagName")
    """Name of the tag."""


class TaskSearchWorkflow(BaseAlbertModel):
    id: str
    """ID of the workflow (format `WFL...`)."""

    name: str | None = None
    """Name of the workflow."""

    category: str
    """The workflow's category."""


class TaskSearchItem(BaseAlbertModel, HydrationMixin[BaseTask]):
    """Lightweight representation of a Task returned from unhydrated search()."""

    id: TaskId = Field(alias="albertId")
    """The task's ID (format `TAS...`)."""

    name: str
    """Name of the task."""

    category: str
    """The task type, matching `TaskCategory` values."""

    priority: str | None = None
    """The task's urgency."""

    state: str | None = None
    """Current lifecycle state of the task."""

    assigned_to: str | None = Field(default=None, alias="assignedTo")
    """Name of the user or team the task is assigned to."""

    assigned_to_user_id: str | None = Field(default=None, alias="assignedToUserId")
    """ID of the user the task is assigned to."""

    created_by_name: str | None = Field(default=None, alias="createdByName")
    """Name of the user who created the task."""

    created_at: str | None = Field(default=None, alias="createdAt")
    """When the task was created."""

    due_date: str | None = Field(default=None, alias="dueDate")
    """Target completion date of the task."""

    completed_date: str | None = Field(default=None, alias="completedDate")
    """Date the task was completed."""

    start_date: str | None = Field(default=None, alias="startDate")
    """Date work on the task started."""

    closed_date: str | None = Field(default=None, alias="closedDate")
    """Date the task was closed."""

    location: list[TaskSearchLocation] | None = None
    """Where the task is performed."""

    inventory: list[TaskSearchInventory] | None = None
    """The inventory items the task acts on."""

    tags: list[TaskSearchTag] | None = None
    """The tags applied to the task."""

    lot: list[TaskSearchLot] | None = None
    """The lots the task acts on."""

    data_template: list[TaskSearchDataTemplate] | None = Field(default=None, alias="dataTemplate")
    """The data templates used by the task's blocks."""

    workflow: list[TaskSearchWorkflow] | None = None
    """The workflows used by the task."""

    project_id: list[str] | None = Field(default=None, alias="projectId")
    """IDs of the projects the task belongs to (format `PRO...`)."""

    is_qc_task: bool | None = Field(default=None, alias="isQCTask")
    """Whether the task is a quality-control task."""

    parent_batch_status: str | None = Field(default=None, alias="parentBatchStatus")


# TODO: refactor TaskMetadata models to reuse existing models where possible
class TaskMetadataDataTemplate(BaseAlbertModel):
    """Metadata summary describing a data template on the task."""

    id: str
    """ID of the data template (format `DAT...`)."""

    name: str | None = None
    """Name of the data template."""

    full_name: str | None = Field(default=None, alias="fullName")
    """Full display name of the data template."""

    property_id: str | None = Field(default=None, alias="propertyId")
    """ID of the property the data template measures."""

    isload_grid: bool | None = Field(default=None, alias="isloadGrid")
    standards: Standard | None = Field(default=None, alias="Standards")
    """The standard the data template follows, if any."""


class TaskMetadataIntervalDetail(BaseAlbertModel):
    """Displays a single interval detail for workflow metadata."""

    name: str | None = None
    """Name of the parameter in the interval."""

    value: str | None = None
    """Value of the parameter in the interval."""

    unit_name: str | None = Field(default=None, alias="unitName")
    """Name of the unit of the value."""


class TaskMetadataInterval(BaseAlbertModel):
    """Represents an interval attached to a workflow step."""

    interval: str | None = None
    """The interval ID (for example `ROW2XROW4`)."""

    interval_params: str | None = Field(default=None, alias="intervalParams")
    """The parameters participating in the interval."""

    interval_string: str | None = Field(default=None, alias="intervalString")
    """Human-readable description of the interval."""

    interval_details: list[TaskMetadataIntervalDetail] = Field(
        default_factory=list, alias="intervalDetails"
    )
    """Per-parameter breakdown of the interval."""

    sequence: int | None = None
    """Position of the interval in the workflow."""


class TaskMetadataWorkflow(BaseAlbertModel):
    """Captures workflow identifiers and interval configuration."""

    albert_id: str | None = Field(default=None, alias="albertId")
    """ID of the workflow (format `WFL...`)."""

    name: str | None = Field(default=None)
    """Name of the workflow."""

    intervals: list[TaskMetadataInterval] = Field(default_factory=list, alias="Intervals")
    """The intervals defined on the workflow."""


class TaskMetadataValueItem(BaseAlbertModel):
    """Represents a selectable value reference in metadata."""

    id: str
    """ID of the referenced value."""

    name: str
    """Display name of the referenced value."""


class TaskMetadataUnit(BaseAlbertModel):
    """Identifies the unit associated with an interval or parameter."""

    id: str
    """ID of the unit (format `UNI...`)."""

    name: str
    """Name of the unit."""


class TaskMetadataIntervalType(BaseAlbertModel):
    """Describes a concrete interval type recorded on the task."""

    id: str
    """ID of the interval type entry."""

    value: str | None = None
    """Value of the interval entry."""

    name: str | None = None
    """Name of the interval entry."""

    row_id: str = Field(alias="rowId")
    """ID of the workflow row the interval entry belongs to (format `ROW...`)."""

    unit: TaskMetadataUnit | None = Field(default=None, alias="Unit")
    """The unit of the interval value."""


class TaskMetadataParameter(BaseAlbertModel):
    """Represents a parameter entry included in workflow metadata."""

    id: str
    """ID of the parameter (format `PRM...`)."""

    name: str
    """Name of the parameter."""

    value: str | TaskMetadataValueItem | None = None
    """The value set for the parameter."""

    row_id: str = Field(alias="rowId")
    """ID of the workflow row of the parameter (format `ROW...`)."""

    unit: TaskMetadataUnit | None = Field(default=None, alias="Unit")
    """The unit of the parameter value."""

    short_name: str | None = Field(default=None, alias="shortName")
    """Short name of the parameter."""

    category: str | None = None
    """The parameter's category."""

    intervals: list[TaskMetadataIntervalType] = Field(default_factory=list, alias="Intervals")
    """The interval entries recorded for the parameter."""


class TaskMetadataParameterGroup(BaseAlbertModel):
    """Groups related parameters for metadata serialization."""

    id: str
    """ID of the parameter group (format `PRG...`)."""

    name: str
    """Name of the parameter group."""

    prg_sequence: int | None = Field(default=None, alias="prgSequence")
    """Position of the parameter group in the workflow."""

    row_id: str = Field(alias="rowId")
    """ID of the workflow row of the parameter group (format `ROW...`)."""

    parameters: list[TaskMetadataParameter] = Field(default_factory=list, alias="Parameters")
    """The parameters in the group."""


class TaskMetadataWorkflowJson(BaseAlbertModel):
    """Holds the serialized workflow JSON metadata payload."""

    albert_id: str | None = Field(default=None, alias="albertId")
    """ID of the workflow (format `WFL...`)."""

    name: str | None = None
    """Name of the workflow."""

    parameter_groups: list[TaskMetadataParameterGroup] = Field(
        default_factory=list, alias="ParameterGroups"
    )
    """The workflow's parameter groups with their parameters."""


class TaskMetadataBlockdata(BaseAlbertModel):
    """Aggregates block-level metadata for proxy execution."""

    id: str
    """ID of the block (format `BLK...`)."""

    datatemplate: list[TaskMetadataDataTemplate] = Field(
        default_factory=list, alias="Datatemplate"
    )
    """The data template of the block."""

    workflow: list[TaskMetadataWorkflow] = Field(default_factory=list, alias="Workflow")
    """The workflows of the block with their intervals."""

    workflow_json: TaskMetadataWorkflowJson | dict = Field(
        default_factory=dict, alias="WorkflowJson"
    )
    """The block's workflow with its parameter groups and parameters."""


class TaskMetadataInventory(BaseAlbertModel):
    """Inventory item summary on TaskMetadata."""

    id: str
    """ID of the inventory item (format `INV...`)."""

    name: str | None = None
    """Name of the inventory item."""

    category: str | None = None
    """Category of the inventory item."""

    lot_id: str | None = Field(default=None, alias="lotId")
    """ID of the lot (format `LOT...`)."""

    lot_name: str | None = Field(default=None, alias="lotName")
    """Name of the lot."""

    lot_number: str | None = Field(default=None, alias="lotNumber")
    """The human-readable lot number."""

    barcode_id: str | None = Field(default=None, alias="barcodeId")
    """Barcode identifier of the physical item."""

    @property
    def inventory_id(self) -> str:
        """Alias for id, matching TaskInventoryInformation."""
        return self.id


class TaskMetadataIntervalCombo(BaseAlbertModel):
    """Child-workflow interval combination entry (schema v2)."""

    id: str
    """ID of the combination (for example a child workflow ID)."""

    values: list[str | None]
    """The value of each interval column for the combination, in column order."""


class TaskMetadataIntervals(BaseAlbertModel):
    """Interval columns and combinations (schema v2)."""

    columns: list[str] = Field(default_factory=list)
    """Names of the interval columns."""

    combos: list[TaskMetadataIntervalCombo] = Field(default_factory=list)
    """The interval combinations."""


class TaskMetadataInventoryReference(BaseAlbertModel):
    """Per-file column name hints for inventory/lot grouping (schema v2)."""

    inventory_id: str | None = Field(default=None, alias="inventoryId")
    """Name of the file column holding the inventory ID."""

    inventory_name: str | None = Field(default=None, alias="inventoryName")
    """Name of the file column holding the inventory name."""

    lot_id: str | None = Field(default=None, alias="lotId")
    """Name of the file column holding the lot ID."""

    lot_name: str | None = Field(default=None, alias="lotName")
    """Name of the file column holding the lot name."""


class TaskMetadata(BaseAlbertModel):
    """Top-level metadata describing the task context for scripts."""

    filename: str | None = None
    """Name of the data file the metadata describes."""

    task_id: str | None = Field(default=None, alias="taskId")
    """ID of the task (format `TAS...`)."""

    block_id: str | None = Field(default=None, alias="blockId")
    """ID of the block (format `BLK...`)."""

    inventories: list[TaskMetadataInventory] = Field(
        default_factory=list,
        validation_alias=AliasChoices("Inventories", "inventories"),
        serialization_alias="inventories",
    )
    """The inventory items and lots the task acts on."""

    blockdata: TaskMetadataBlockdata | None = Field(default=None, alias="Blockdata")
    """Block-level details: data template, workflow and parameters. Used by schema version 1."""

    # Schema v2 (INCREASED_INTERVALS) fields
    schema_version: int | None = Field(default=None, alias="schemaVersion")
    """Version of the metadata layout (`1` or `2`)."""

    data_template_id: str | None = Field(default=None, alias="dataTemplateId")
    """ID of the block's data template (format `DAT...`). Used by schema version 2."""

    intervals: TaskMetadataIntervals | None = None
    """The interval columns and combinations. Used by schema version 2."""

    inventory_reference: TaskMetadataInventoryReference | None = Field(
        default=None, alias="inventoryReference", exclude=True
    )
    """Which file columns identify the inventory and lot. Not serialized."""

    def to_payload_dict(self) -> dict[str, Any]:
        """Serialize TaskMetadata according to schemaVersion (v1 or v2).

        Returns
        -------
        dict[str, Any]
            The serialized task metadata dictionary formatted for v1 or v2.
        """
        data = self.model_dump(by_alias=True, mode="json", exclude_none=True)
        if self.schema_version == 2:
            data.pop("Blockdata", None)
            data["schemaVersion"] = 2
            if "Inventories" in data:
                data["inventories"] = data.pop("Inventories")
        else:
            data.pop("schemaVersion", None)
            data.pop("dataTemplateId", None)
            data.pop("intervals", None)
            if "inventories" in data:
                data["Inventories"] = data.pop("inventories")
        return data


# Models for CSV tables endpoints
class CsvTableInput(BaseAlbertModel):
    """Payload for invoking the CSV table proxy endpoint (schema v1)."""

    script_s3_url: str = Field(alias="scriptS3URL")
    """Storage location of the script that builds the tables."""

    data_s3_url: str = Field(alias="dataS3URL")
    """Storage location of the data file to process."""

    task_metadata: TaskMetadata = Field(alias="TaskMetadata")
    """Task context passed to the script."""

    def to_payload_dict(self) -> dict[str, Any]:
        """Serialize payload for the v1 CSV table proxy endpoint.

        Returns
        -------
        dict[str, Any]
            The serialized request dictionary formatted for v1.
        """
        data = self.model_dump(by_alias=True, mode="json", exclude_none=True)
        data["TaskMetadata"] = self.task_metadata.to_payload_dict()
        return data


class CsvTableFile(BaseAlbertModel):
    """File entry in CsvTableInputV2."""

    data_s3_url: str = Field(alias="dataS3URL")
    """Storage location of the data file to process."""

    filename: str
    """Name of the data file."""

    inventory_reference: TaskMetadataInventoryReference | None = Field(
        default=None, alias="inventoryReference"
    )
    """Which file columns identify the inventory and lot."""


class CsvTableInputV2(BaseAlbertModel):
    """Payload for invoking the CSV table proxy endpoint (schema v2)."""

    script_s3_url: str = Field(alias="scriptS3URL")
    """Storage location of the script that builds the tables."""

    files: list[CsvTableFile] = Field(..., min_length=1, max_length=1)
    """The data file to process. Exactly one file is accepted."""

    task_metadata: TaskMetadata = Field(alias="TaskMetadata")
    """Task context passed to the script."""

    def to_payload_dict(self) -> dict[str, Any]:
        """Serialize payload for the v2 CSV table proxy endpoint.

        Returns
        -------
        dict[str, Any]
            The serialized request dictionary formatted for v2.
        """
        data = self.model_dump(by_alias=True, mode="json", exclude_none=True)
        data["TaskMetadata"] = self.task_metadata.to_payload_dict()
        return data


class CsvTableResponseItem(BaseAlbertModel):
    """Single table response emitted by the CSV table proxy."""

    interval: str | None = Field(default=None, alias="Interval")
    """The interval the table belongs to."""

    inv_id: str | None = Field(default=None, alias="InvId")
    """ID of the inventory item the table belongs to (format `INV...`)."""

    lot_id: str | None = Field(default=None, alias="LotId")
    """ID of the lot the table belongs to (format `LOT...`)."""

    data: list[dict[str, Any]] = Field(alias="Data")
    """The table rows."""


class CsvCurveInput(BaseAlbertModel):
    """Payload sent to the curve CSV proxy runner."""

    script_s3_url: str = Field(alias="scriptS3URL")
    """Storage location of the script that builds the curve file."""

    data_s3_url: str = Field(alias="dataS3URL")
    """Storage location of the data file to process."""

    result_s3_url: str = Field(alias="resultS3URL")
    """Storage location where the curve file is written."""

    task_metadata: TaskMetadata = Field(alias="TaskMetadata")
    """Task context passed to the script."""


class CsvCurveResponse(BaseAlbertModel):
    """Details about the curve CSV file produced by the runner."""

    status: str
    """Outcome of the curve file build."""

    message: str
    """Details about the outcome."""

    e_tag: str | None = Field(default=None, alias="eTag")
    """Entity tag of the produced curve file."""

    size: float | None = None
    """Size of the produced curve file."""

    column_headers: dict[str, Any] = Field(alias="columnHeaders")
    """The column headers of the produced curve file."""
