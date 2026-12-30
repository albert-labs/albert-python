from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, Field, field_validator, model_validator

from albert.core.base import BaseAlbertModel
from albert.core.shared.enums import SecurityClass, Status
from albert.core.shared.identifiers import CustomTemplateId, EntityTypeId, NotebookId
from albert.core.shared.models.base import BaseResource, EntityLink
from albert.core.shared.types import MetadataItem, SerializeAsEntityLink
from albert.resources._mixins import HydrationMixin
from albert.resources.acls import ACL, AccessControlLevel
from albert.resources.interval_combinations import CombinationOverride, ExclusionRule
from albert.resources.inventory import InventoryCategory
from albert.resources.locations import Location
from albert.resources.projects import Project
from albert.resources.sheets import DesignType, Sheet
from albert.resources.tagged_base import BaseTaggedResource
from albert.resources.tasks import TaskSource
from albert.resources.users import User, UserClass


class CustomTemplateInventoryLot(BaseAlbertModel):
    """A lot reference within a custom template inventory entry."""

    id: str
    """The Albert ID of the lot."""

    barcode: str | None = None
    """The barcode of the lot."""


class DataTemplateInventory(EntityLink):
    """An inventory item reference within a custom template, with batch and lot details."""

    batch_size: float | None = Field(default=None, alias="batchSize")
    """The batch size to use for this inventory item."""

    sheet: list[Sheet | EntityLink] | None = Field(default=None)
    """Sheets associated with this inventory item in the template. A single sheet ID is exposed as a one-item list."""

    category: InventoryCategory | None = Field(default=None)
    """The inventory category of the item."""

    lots: list[CustomTemplateInventoryLot] | None = Field(default=None, alias="Lots")
    """Lots associated with this inventory item in the template."""

    @field_validator("sheet", mode="before")
    @classmethod
    def _wrap_single_sheet(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [{"id": value}]
        return value


def _drop_inventory_rows_without_ids(value: Any) -> Any:
    if not isinstance(value, list):
        return value
    return [
        item
        for item in value
        if not isinstance(item, dict)
        or item.get("id")
        or item.get("albertId")
        or any(item_value is not None for item_value in item.values())
    ]


class DesignLink(EntityLink):
    """A link to a worksheet design with its type."""

    type: DesignType
    """The design type (apps, products, results, or process)."""


class TemplateEntityType(BaseAlbertModel):
    """The entity type associated with a custom template."""

    id: EntityTypeId | None = Field(default=None)
    """The Albert ID of the entity type."""

    custom_category: str | None = Field(default=None, alias="customCategory")
    """A custom category name for the entity type."""


class TemplateCategory(str, Enum):
    """The kind of entity a custom template configures.

    Attributes
    ----------
    PROPERTY_LIST : str
        A property task template (``"Property Task"``).
    PROPERTY : str
        A property (measurement) template.
    BATCH : str
        A batch (formulation) task template.
    SHEET : str
        A worksheet template.
    NOTEBOOK : str
        A notebook template.
    GENERAL : str
        A general task template.
    QC_BATCH : str
        A batch task template with quality-control steps (``"BatchWithQC"``).
    """

    PROPERTY_LIST = "Property Task"
    PROPERTY = "Property"
    BATCH = "Batch"
    SHEET = "Sheet"
    NOTEBOOK = "Notebook"
    GENERAL = "General"
    QC_BATCH = "BatchWithQC"


class Priority(str, Enum):
    """The priority assigned to a task created from a template.

    Attributes
    ----------
    LOW : str
        Low priority.
    MEDIUM : str
        Medium priority.
    HIGH : str
        High priority.
    """

    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


class GeneralData(BaseTaggedResource):
    category: Literal[TemplateCategory.GENERAL] = TemplateCategory.GENERAL
    """The template category (always `TemplateCategory.GENERAL`)."""

    name: str | None = Field(default=None)
    """Default name for tasks created from the template."""

    project: SerializeAsEntityLink[Project] | None = Field(alias="Project", default=None)
    """Default project the task belongs to."""

    location: SerializeAsEntityLink[Location] | None = Field(alias="Location", default=None)
    """Default location where the task is performed."""

    assigned_to: SerializeAsEntityLink[User] | None = Field(alias="AssignedTo", default=None)
    """Default user the task is assigned to."""

    notebook_id: NotebookId | None = Field(alias="notebookId", default=None)
    """ID of the notebook linked to the task (format `NTB...`)."""

    priority: Priority | None = Field(default=None)
    """Default priority for tasks created from the template."""

    sources: list[TaskSource] | None = Field(alias="Sources", default=None)
    """The task(s) or template(s) tasks created from this template are based on."""

    parent_id: str | None = Field(alias="parentId", default=None)
    """ID of the parent project tasks created from this template belong to."""

    metadata: dict[str, MetadataItem] | None = Field(default=None, alias="Metadata")
    """Custom metadata fields keyed by name."""

    notes: str | None = Field(default=None)
    """Free-text notes."""


class JobStatus(str, Enum):
    """The status of a SAM (self-automating method) configuration job.

    Attributes
    ----------
    ACTIVE : str
        The job is active.
    INACTIVE : str
        The job is inactive.
    QUEUED : str
        The job is queued to run.
    """

    ACTIVE = "active"
    INACTIVE = "inactive"
    QUEUED = "queued"


class SamInput(BaseResource):
    """An input parameter for a SAM (Sample Analysis Module) configuration."""

    value: str | None = Field(alias="Value", default=None)
    """The value of the input parameter."""

    unit: str | None = Field(alias="Unit", default=None)
    """The unit of the input parameter."""

    name: str = Field(alias="Name")
    """The name of the input parameter."""


class SamConfig(BaseResource):
    """A SAM (Sample Analysis Module) machine configuration."""

    configuration_name: str = Field(alias="configurationName")
    """The name of the configuration."""

    configurationId: str
    """The identifier of the configuration."""

    machineId: str | None = Field(default=None)
    """The identifier of the machine."""

    input: list[SamInput] | None = Field(default=None)
    """The input parameters for this configuration."""

    job_status: JobStatus | None = Field(default=None, alias="status")
    """The status of the SAM job."""


class WorkflowCombination(BaseAlbertModel):
    """One cell of the interval-combination grid stored on a template workflow.

    When a template block's workflow has two intervalized parameters, the
    combination grid enumerates the cross-product of their interval values and
    records which cells are enabled. The first intervalized parameter is
    described by ``heading``/``val``/``unit_name`` and the second by
    ``heading2``/``val2``/``unit_name2``.
    """

    index: int
    """Position of this cell in the enumeration of the two-parameter cross-product grid."""

    interval_params: str | None = Field(default=None, alias="intervalParams")
    """The interval entry IDs of the two intervalized parameters, joined with ``X`` (e.g. ``INT1XINT1``)."""

    heading: str | None = None
    """Display name of the first intervalized parameter."""

    val: str | None = None
    """Interval value of the first intervalized parameter, serialized as a string."""

    unit_name: str | None = Field(default=None, alias="unitName")
    """Display name of the unit of ``val``."""

    heading2: str | None = None
    """Display name of the second intervalized parameter."""

    val2: str | None = None
    """Interval value of the second intervalized parameter, serialized as a string."""

    unit_name2: str | None = Field(default=None, alias="unitName2")
    """Display name of the unit of ``val2``."""

    is_checked: bool = Field(default=False, alias="isChecked")
    """Whether this combination is enabled. Disabled combinations are excluded from tasks created from the template."""

    hidden: bool = False
    """Whether this combination is hidden from display in the grid. Display-only flag; does not affect whether the combination is enabled."""

    name: str | None = None
    """Optional display label for this combination entry."""

    value: str | None = None
    """Optional display value for this combination entry."""


class Workflow(BaseResource):
    """A workflow reference within a custom template."""

    id: str
    """The Albert ID of the workflow."""

    name: str | None = Field(default=None)
    """The name of the workflow."""
    # Some workflows may have SamConfig
    sam_config: list[SamConfig] | None = Field(default=None, alias="SamConfig")
    """SAM configurations associated with this workflow, if any."""

    combination: list[WorkflowCombination] | None = Field(
        default=None,
        alias="Combination",
    )
    """The interval-combination grid stored on this workflow, present on Property Task templates whose workflow has two intervalized parameters."""


# TODO: once DTs are done allow a list of DTs with the correct field_serializer
class Block(BaseTaggedResource):
    workflow: list[Workflow] = Field(default=None, alias="Workflow")
    """The workflow(s) defining the parameter conditions for the block."""

    datatemplate: list[EntityLink] | None = Field(default=None, alias="Datatemplate")
    """The data template(s) measured in the block."""

    intervals_start_from: Literal["all", "none"] | None = Field(
        default=None, alias="intervalsStartFrom"
    )
    """Baseline mode controlling which interval combinations are generated for tasks created from this template. ``"all"`` starts from every combination and rules and overrides prune variants out, while ``"none"`` starts from an empty set and rules and manual overrides pull combinations in. Only applicable when the template uses increased intervals and the block has intervalized parameters."""

    rules: list[ExclusionRule] | None = Field(default=None)
    """Combination rules for this block. Conditions within a single rule use AND logic, while multiple rules use OR logic. Matching combinations are excluded when ``intervals_start_from`` is ``"all"`` and included when it is ``"none"``."""

    overrides: list[CombinationOverride] | None = Field(default=None)
    """Combination overrides targeting specific combinations on this block by parameter values. Supports ``skip`` (exclude) and ``unskip`` (include) actions, and always takes precedence over rules."""


# TODO: once Workflows are done, add the option to have a list of Workflow objects (with the right field_serializer)
class QCBatchData(BaseTaggedResource):
    category: Literal[TemplateCategory.QC_BATCH] = TemplateCategory.QC_BATCH
    """The template category (always `TemplateCategory.QC_BATCH`)."""

    project: SerializeAsEntityLink[Project] | None = Field(alias="Project", default=None)
    """Default project the task belongs to."""

    inventories: list[DataTemplateInventory] | None = Field(default=None, alias="Inventories")
    """Default inventory items the task covers."""

    workflow: list[EntityLink] = Field(default=None, alias="Workflow")
    """The default workflow for tasks created from the template."""

    location: SerializeAsEntityLink[Location] | None = Field(alias="Location", default=None)
    """Default location where the task is performed."""

    batch_size_unit: str | None = Field(alias="batchSizeUnit", default=None)
    """Unit of the default batch size."""

    batch_size: str | None = Field(alias="batchSize", default=None)
    """Default quantity to make of the related inventory item."""

    priority: Priority | None = Field(default=None)
    """The default priority for tasks created from the template."""

    name: str | None = Field(default=None)
    """Default name for tasks created from the template."""

    @field_validator("inventories", mode="before")
    @classmethod
    def _drop_empty_inventory_rows(cls, value: Any) -> Any:
        return _drop_inventory_rows_without_ids(value)


class BatchData(BaseTaggedResource):
    # To Do once Workflows are done, add the option to have a list of Workflow objects (with the right field_serializer)
    name: str | None = Field(default=None)
    """Default name for tasks created from the template."""

    category: Literal[TemplateCategory.BATCH] = TemplateCategory.BATCH
    """The template category (always `TemplateCategory.BATCH`)."""

    assigned_to: SerializeAsEntityLink[User] | None = Field(alias="AssignedTo", default=None)
    """Default user the task is assigned to."""

    project: SerializeAsEntityLink[Project] | None = Field(alias="Project", default=None)
    """Default project the task belongs to."""

    location: SerializeAsEntityLink[Location] | None = Field(alias="Location", default=None)
    """Default location where the task is performed."""

    batch_size_unit: str = Field(alias="batchSizeUnit", default=None)
    """Unit of the default batch size."""

    inventories: list[DataTemplateInventory] | None = Field(default=None, alias="Inventories")
    """Default inventory items the task covers."""

    priority: Priority | None = Field(default=None)
    """The default priority for tasks created from the template."""

    workflow: list[EntityLink] = Field(default=None, alias="Workflow")
    """The default workflow for tasks created from the template."""

    notes: str | None = Field(default=None)
    """Free-text notes."""

    due_date: str | None = Field(alias="dueDate", default=None)
    """Default target completion date (`YYYY-MM-DD`)."""

    @field_validator("inventories", mode="before")
    @classmethod
    def _drop_empty_inventory_rows(cls, value: Any) -> Any:
        return _drop_inventory_rows_without_ids(value)


class PropertyData(BaseTaggedResource):
    category: Literal[TemplateCategory.PROPERTY] = TemplateCategory.PROPERTY
    """The template category (always `TemplateCategory.PROPERTY`)."""

    name: str | None = Field(default=None)
    """Default name for tasks created from the template."""

    blocks: list[Block] = Field(default_factory=list, alias="Blocks")  # Needs to be it's own class
    """The blocks (workflow and data template pairings) tasks created from the template start with."""

    increased_intervals: bool | None = Field(default=None, alias="increasedIntervals")
    """Whether this template uses the increased intervals combination behavior. When true, each block in ``blocks`` may carry ``intervals_start_from``, ``rules``, and ``overrides`` controlling which interval combinations are generated for tasks created from this template."""
    priority: Priority | None = Field(default=None)
    """The default priority for tasks created from the template."""

    location: SerializeAsEntityLink[Location] | None = Field(alias="Location", default=None)
    """Default location where the task is performed."""

    assigned_to: SerializeAsEntityLink[User] | None = Field(alias="AssignedTo", default=None)
    """Default user the task is assigned to."""

    project: SerializeAsEntityLink[Project] | None = Field(alias="Project", default=None)
    """Default project the task belongs to."""

    inventories: list[DataTemplateInventory] | None = Field(default=None, alias="Inventories")
    """Default inventory items the task covers."""

    due_date: str | None = Field(alias="dueDate", default=None)
    """Default target completion date (`YYYY-MM-DD`)."""

    notes: str | None = Field(default=None)
    """Free-text notes."""

    @field_validator("inventories", mode="before")
    @classmethod
    def _drop_empty_inventory_rows(cls, value: Any) -> Any:
        return _drop_inventory_rows_without_ids(value)


class SheetData(BaseTaggedResource):
    category: Literal[TemplateCategory.SHEET] = TemplateCategory.SHEET
    """The template category (always `TemplateCategory.SHEET`)."""

    designs: list[DesignLink] = Field(default=None, alias="Designs")
    """The worksheet designs included in the template."""

    formula_info: list = Field(default_factory=list, alias="FormulaInfo")
    task_rows: list[EntityLink] = Field(default_factory=list, alias="TaskRows")


class NotebookData(BaseTaggedResource):
    id: str | None = Field(
        default=None,
        alias=AliasChoices("id", "albertId"),
        serialization_alias="id",
    )
    """The ID of the notebook referenced by the template (format ``NTB...``)."""

    category: Literal[TemplateCategory.NOTEBOOK] = TemplateCategory.NOTEBOOK
    """The template category (always `TemplateCategory.NOTEBOOK`)."""


_CustomTemplateDataUnion = (
    PropertyData | BatchData | SheetData | NotebookData | QCBatchData | GeneralData
)
CustomTemplateData = Annotated[_CustomTemplateDataUnion, Field(discriminator="category")]


class ACLType(str, Enum):
    """The kind of access-control entry on a custom template.

    Attributes
    ----------
    TEAM : str
        A team-level access entry.
    MEMBER : str
        A member with edit access.
    OWNER : str
        An owner with full control.
    VIEWER : str
        A viewer with read-only access.
    """

    TEAM = "team"
    MEMBER = "member"
    OWNER = "owner"
    VIEWER = "viewer"


class TeamACL(ACL):
    type: Literal[ACLType.TEAM, "CustomTemplateTeam"] = ACLType.TEAM
    """The kind of access entry (always `ACLType.TEAM`)."""


class OwnerACL(ACL):
    type: Literal[ACLType.OWNER, "CustomTemplateOwner"] = ACLType.OWNER
    """The kind of access entry (always `ACLType.OWNER`)."""


class MemberACL(ACL):
    type: Literal[ACLType.MEMBER, "CustomTemplateMember"] = ACLType.MEMBER
    """The kind of access entry (always `ACLType.MEMBER`)."""


class ViewerACL(ACL):
    type: Literal[ACLType.VIEWER, "CustomTemplateViewer"] = ACLType.VIEWER
    """The kind of access entry (always `ACLType.VIEWER`)."""


ACLEntry = Annotated[TeamACL | OwnerACL | MemberACL | ViewerACL, Field(discriminator="type")]


class TemplateACL(BaseResource):
    """Access control settings for a custom template."""

    fgclist: list[ACLEntry] = Field(default=None)
    """The list of access control entries (team, owner, member, viewer)."""

    acl_class: str | None = Field(default=None, alias="class")
    """The default access class for the template."""


class CustomTemplate(BaseTaggedResource, HydrationMixin["CustomTemplate"]):
    """A reusable custom template in Albert.

    A custom template captures a standard entity setup so it can be applied
    repeatedly. Its [`category`][albert.resources.custom_templates.CustomTemplate.category] selects what kind of entity it configures
    (see [`TemplateCategory`][albert.resources.custom_templates.TemplateCategory]), and its [`data`][albert.resources.custom_templates.CustomTemplate.data] holds the category-
    specific defaults (project, location, assignee, inventories, workflow,
    priority, and so on). Manage templates through
    [`CustomTemplatesCollection`][albert.collections.custom_templates.CustomTemplatesCollection].

    !!! example
        ```python
        from albert.resources.custom_templates import CustomTemplate, TemplateCategory
        template = CustomTemplate(
            name="Standard Property Task",
            category=TemplateCategory.PROPERTY,
        )
        ```"""

    name: str
    """The name of the template."""

    id: CustomTemplateId | None = Field(default=None, alias="albertId")
    """The Custom Template ID (format ``CTP...``). Set when the template is retrieved from or created in Albert."""

    category: TemplateCategory = Field(default=TemplateCategory.GENERAL)
    """The kind of entity the template configures. Defaults to ``TemplateCategory.GENERAL``."""

    metadata: dict[str, MetadataItem] | None = Field(default=None, alias="Metadata")
    """Metadata values for the template. Allowed metadata keys are those defined as Custom Fields (see [`CustomFieldCollection`][albert.collections.custom_fields.CustomFieldCollection])."""

    data: CustomTemplateData | None = Field(default=None, alias="Data")
    """The category-specific configuration the template applies."""

    entity_type: TemplateEntityType | None = Field(default=None, alias="EntityType")
    """The entity type associated with the template."""

    locked: bool | None = Field(default=None)
    """Whether the template is locked when loaded in the UI."""

    team: list[TeamACL] | None = Field(default_factory=list)
    """The teams associated with the template."""

    acl: TemplateACL | None = Field(default_factory=list, alias="ACL")
    """The access-control list governing who can use the template."""

    @model_validator(mode="before")  # Must happen before construction so the data are captured
    @classmethod
    def add_missing_category(cls, data: dict[str, Any]) -> dict[str, Any]:
        """
        Initialize private attributes from the incoming data dictionary before the model is fully constructed.
        """
        if not isinstance(data, dict):
            return data

        data_payload = data.get("Data")
        category = data.get("category")
        if isinstance(data_payload, dict) and category is not None:
            data_payload.setdefault("category", category)
        return data


class CustomTemplateSearchItemData(BaseAlbertModel):
    designs: list[DesignLink] = Field(default=None, alias="Designs")
    """The worksheet designs included in the template."""

    formula_info: list = Field(default_factory=list, alias="FormulaInfo")
    task_rows: list[EntityLink] = Field(default_factory=list, alias="TaskRows")


class CustomTemplateSearchItemACL(ACL):
    name: str | None = None
    """Display name of the user or team the entry applies to."""

    user_type: UserClass | None = Field(default=None, alias="userType")
    """The access class of the user."""

    type: ACLType
    """The kind of access entry (team, member, owner, or viewer)."""


class CustomTemplateSearchItemTeam(BaseAlbertModel):
    id: str
    """ID of the team."""

    name: str
    """Name of the team."""

    type: ACLType | None = None
    """The kind of access entry."""

    fgc: AccessControlLevel | None = Field(default=None)
    """The fine-grain access level the team has."""


class CustomTemplateSearchItem(BaseAlbertModel, HydrationMixin[CustomTemplate]):
    """A lightweight custom template returned by search.

    Returned by
    [`search`][albert.collections.custom_templates.CustomTemplatesCollection.search],
    this is a partially populated view of a template optimized for fast lookups.
    Hydrate it (or call
    [`get_by_id`][albert.collections.custom_templates.CustomTemplatesCollection.get_by_id])
    to obtain the full [`CustomTemplate`][albert.resources.custom_templates.CustomTemplate]."""

    name: str
    """The name of the template."""

    id: CustomTemplateId = Field(alias="albertId")
    """The Custom Template ID (format ``CTP...``)."""

    created_by_name: str = Field(..., alias="createdByName")
    """The display name of the user who created the template."""

    created_at: str = Field(..., alias="createdAt")
    """When the template was created."""

    category: str | None = None
    """The template category."""

    status: Status | None = None
    """The template's status."""

    resource_class: SecurityClass | None = Field(default=None, alias="resourceClass")
    """The security classification of the template."""

    data: CustomTemplateSearchItemData | None = None
    """Partial template data included in search results."""

    acl: list[CustomTemplateSearchItemACL] | None = None
    """The access-control entries on the template."""

    team: list[CustomTemplateSearchItemTeam] | None = None
    """The teams associated with the template."""
