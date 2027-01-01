from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from pydantic import Field, PrivateAttr, field_validator

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import (
    AttachmentId,
    InventoryId,
    ProjectId,
    UserId,
    WorksheetId,
)
from albert.core.shared.models.base import AuditFields, BaseSessionResource, EntityLinkWithName
from albert.core.shared.types import MetadataItem, SerializeAsEntityLink
from albert.resources._mixins import HydrationMixin
from albert.resources.acls import ACL
from albert.resources.locations import Location
from albert.resources.smart_projects import _PROJECTS_BASE_PATH, SmartProject


class ProjectClass(str, Enum):
    """The access-control class of a project, governing who can see it.

    - ``PRIVATE``: visible only to the project's ACL members (the default).
    - ``SHARED``: visible more broadly across the organization.
    - ``CONFIDENTIAL``: most tightly controlled standard access.
    - ``RESTRICTED``: limited access; returned for existing tenant projects and
      only usable when the tenant has the restricted project class feature enabled.
    """

    SHARED = "shared"
    CONFIDENTIAL = "confidential"
    PRIVATE = "private"
    RESTRICTED = "restricted"


class State(str, Enum):
    """The lifecycle state of a project.

    The set of allowed states is customizable per tenant via the entity-status
    API; these are the platform defaults. Unknown tenant-specific values are
    tolerated as plain strings on [`Project.state`][albert.resources.projects.Project.state].
    """

    NOT_STARTED = "Not Started"
    ACTIVE = "Active"
    CLOSED_SUCCESS = "Closed - Success"
    CLOSED_ARCHIVED = "Closed - Archived"
    # Additional tenant-defined values observed in the wild:
    JUST_STARTED = "Just Started"
    IN_PROGRESS = "In Progress"


class TaskConfig(BaseAlbertModel):
    """Default task settings applied when tasks are created within a project."""

    data_template_id: str | None = Field(default=None, alias="dataTemplateId")
    """ID of the data template tasks default to."""

    workflow_id: str | None = Field(default=None, alias="workflowId")
    """ID of the workflow tasks default to."""

    default_task_name: str | None = Field(default=None, alias="defaultTaskName")
    """Default name applied to new tasks."""

    target: str | None = None
    """Default target for the configured tasks."""

    hidden: str | None = Field(default=None)
    """Whether this configuration is hidden in the UI (``"true"`` or ``"false"``)."""


class GridDefault(str, Enum):
    """The default grid view shown for a project.

    - ``PD``: the Property Data grid.
    - ``WKS``: the Worksheet grid.
    """

    PD = "PD"
    WKS = "WKS"


class GoalRefEntityType(str, Enum):
    """The kind of Albert record that a goal reference points to (🧪 Beta).

    Attributes
    ----------
    INVENTORY : str
        An inventory item (ID prefix ``INV``).
    DATA_COLUMN : str
        A data column (``DAC``).
    PARAMETER : str
        A parameter (``PRM``).
    DATA_TEMPLATE : str
        A data template (``DAT``).
    PARAMETER_GROUP : str
        A parameter group (``PRG``).
    PROJECT : str
        A project (``PRO``).
    TASK : str
        A task (``TAS``).
    TARGET : str
        A target (``TAR``).
    ATTRIBUTE : str
        An attribute (``ATR``).
    """

    INVENTORY = "inventory"
    DATA_COLUMN = "dataColumn"
    PARAMETER = "parameter"
    DATA_TEMPLATE = "dataTemplate"
    PARAMETER_GROUP = "parameterGroup"
    PROJECT = "project"
    TASK = "task"
    TARGET = "target"
    ATTRIBUTE = "attribute"


class GoalRefRole(str, Enum):
    """The part a referenced record plays in a goal (🧪 Beta).

    Attributes
    ----------
    INCLUDE : str
        Use the record in the work.
    EXCLUDE : str
        Keep the record out of the work.
    CHARACTERIZE : str
        Study the record.
    ACHIEVE : str
        Reach the result that the record describes.
    MAINTAIN : str
        Keep the record's result as it is.
    """

    INCLUDE = "include"
    EXCLUDE = "exclude"
    CHARACTERIZE = "characterize"
    ACHIEVE = "achieve"
    MAINTAIN = "maintain"


class ProjectGoalRef(BaseAlbertModel):
    """An Albert record that a project goal refers to (🧪 Beta)."""

    id: str
    """The Albert ID of the record. It must start with the ID prefix of ``entity_type``, for example ``INV`` for an inventory item."""

    entity_type: GoalRefEntityType | str = Field(alias="entityType", union_mode="left_to_right")
    """The kind of record. Values outside [`GoalRefEntityType`][albert.resources.projects.GoalRefEntityType] parse as plain strings."""

    role: GoalRefRole | str | None = Field(default=None, union_mode="left_to_right")
    """The part the record plays in the goal. Optional. Values outside [`GoalRefRole`][albert.resources.projects.GoalRefRole] parse as plain strings."""


class ProjectGoal(BaseAlbertModel):
    """The goal of a project (🧪 Beta).

    A goal has free-form text (``content``) and Albert-managed goal types (``types``).
    The ``types`` allowed depend on the project's ``project_type``, so a project
    needs a ``project_type`` before it can hold ``types``.

    For example, a project with the ``project_type`` ``reformulation`` (Reformulation)
    can have the goal "We need to replace ingredient X while maintaining the performance requirements."
    with the goal type ``supplyChainDisruption`` (Supply Chain Disruption).

    !!! example
        ```python
        from albert.resources.projects import (
            GoalRefEntityType,
            GoalRefRole,
            ProjectGoal,
            ProjectGoalRef,
        )

        goal = ProjectGoal(
            content="We need to replace ingredient X while maintaining the performance requirements.",
            types=["supplyChainDisruption"],
            refs=[
                ProjectGoalRef(
                    id="INV123",
                    entity_type=GoalRefEntityType.INVENTORY,
                    role=GoalRefRole.INCLUDE,
                )
            ],
        )
        ```
    """

    content: str | None = None
    """Free-form text that describes the goal of the project, for example "We need to replace ingredient X while maintaining the performance requirements." 1 to 5000 characters."""

    types: list[str] = Field(default_factory=list)
    """Albert-managed values that describe the type of goal, for example `supplyChainDisruption` (Supply Chain Disruption). A goal type is valid only under the project type that lists it."""

    refs: list[ProjectGoalRef] = Field(default_factory=list)
    """Albert records the goal refers to. At most 50."""


class ProvenanceOrigin(str, Enum):
    """Who wrote a value on a project (🧪 Beta).

    Attributes
    ----------
    AGENT : str
        Ask Albert wrote it.
    USER : str
        A person wrote it.
    """

    AGENT = "agent"
    USER = "user"


class ProvenanceEntry(BaseAlbertModel):
    """Who wrote one value on a project, and when a person did (🧪 Beta)."""

    origin: ProvenanceOrigin | str = Field(union_mode="left_to_right")
    """Who wrote the value."""

    confirmed_by: UserId | None = Field(default=None, alias="confirmedBy")
    """The ID of the user who wrote the value. Only present when ``origin`` is ``user``."""

    confirmed_at: datetime | None = Field(default=None, alias="confirmedAt")
    """When the user wrote the value. Only present when ``origin`` is ``user``."""


class GoalProvenance(BaseAlbertModel):
    """Who wrote each part of a project goal (🧪 Beta)."""

    content: ProvenanceEntry | None = None
    """Who wrote the goal text and its references."""

    types: ProvenanceEntry | None = None
    """Who wrote the goal types."""


class ProjectProvenance(BaseAlbertModel):
    """Who wrote the project type and each part of the goal (🧪 Beta). Read only."""

    project_type: ProvenanceEntry | None = Field(default=None, alias="projectType")
    """Who wrote the project type."""

    goal: GoalProvenance | None = Field(default=None, alias="Goal")
    """Who wrote each part of the goal."""


@dataclass(frozen=True)
class _IntentSnapshot:
    """The project type and goal of a project as the platform last returned them."""

    project_type: str | None
    """The project type id, or ``None`` when the project has none."""
    goal: ProjectGoal | None
    """A deep copy of the goal, or ``None`` when the project has no goal."""


class Project(BaseSessionResource):
    """A project in Albert: the top-level container for a piece of R&D work.

    A project groups the formulations designed for the work, its Worksheet (1:1
    with the project), the Tasks run against it, and the inventory it references.
    Create and manage projects through the
    [`ProjectCollection`][albert.collections.projects.ProjectCollection] (``client.projects``).

    Only ``description`` is required to build one; it doubles as the project's
    display name. The ``id`` and ``state`` are assigned by Albert and are read
    only from the client's perspective.

    !!! example
        ```python
        from albert import Albert
        from albert.resources.projects import Project, ProjectClass
        client = Albert()
        project = client.projects.create(
            project=Project(
                description="Weatherproof Coatings 2026",
                project_class=ProjectClass.SHARED,
            )
        )
        project.id
        # 'PRO123'
        ```"""

    description: str = Field(min_length=1, max_length=2000)
    """Human-readable project name/description (1-2000 characters). Also serves as the project's display name."""

    locations: list[SerializeAsEntityLink[Location]] | None = Field(
        default=None, min_length=1, max_length=20, alias="Locations"
    )
    """The locations the project is associated with. Optional."""

    project_class: ProjectClass | None = Field(default=ProjectClass.PRIVATE, alias="class")
    """Access-control class (private, shared, or confidential). Defaults to private."""

    prefix: str | None = Field(default=None)
    """Optional prefix used when naming entities within the project."""

    application_engineering_inventory_ids: list[str] | None = Field(
        default=None,
        alias="appEngg",
        description="Inventory Ids to be added as application engineering",
    )
    id: ProjectId | None = Field(None, alias="albertId")
    """The Albert Project ID (format ``PRO...``). Assigned by Albert and present once the project has been created or retrieved."""

    acl: list[ACL] | None = Field(default_factory=list, alias="ACL")
    """Access-control entries controlling who can access the project. Optional."""

    old_api_params: dict | None = Field(default=None, alias="oldApiParams")
    """Read-only. Do not use."""

    task_config: list[TaskConfig] | None = Field(default_factory=list, alias="TaskConfig")
    """Default task settings applied to tasks created within the project."""

    grid: GridDefault | None = None
    """The default grid view (Property Data or Worksheet) shown for the project."""

    metadata: dict[str, MetadataItem] | None = Field(alias="Metadata", default=None)
    """Custom field values. Allowed keys and values are defined via the Custom Fields API. Optional."""

    project_type: str | None = Field(default=None, alias="projectType")
    """Albert-managed value that describes the type of project, for example `reformulation` (Reformulation) (🧪 Beta). Must be enabled for the tenant."""

    goal: ProjectGoal | None = Field(default=None, alias="Goal")
    """The goal of the project: free-form text plus Albert-managed goal types that describe the type of goal (🧪 Beta). Must be enabled for the tenant."""

    # Read-only fields
    status: str | None = Field(default=None, exclude=True, frozen=True)
    """Read-only status string returned by Albert."""

    provenance: ProjectProvenance | None = Field(
        default=None, alias="Provenance", exclude=True, frozen=True
    )
    """Read-only record of who wrote the project type and each part of the goal (🧪 Beta)."""

    # Cannot be sent in a create POST, but can be referenced from a PATCH for update.
    state: State | str | None = Field(default=None, exclude=True, union_mode="left_to_right")
    """The project's lifecycle state. Read only on create; can be changed via [`update`][albert.collections.projects.ProjectCollection.update]. Tenant-customized states outside [`State`][albert.resources.projects.State] parse as plain strings."""

    _smart: list[SmartProject] | None = PrivateAttr(default=None)
    # Project type and goal as read from the platform; None for a project built by hand.
    _intent_snapshot: _IntentSnapshot | None = PrivateAttr(default=None)

    @field_validator("status", mode="before")
    def validate_status(cls, value):
        """Somehow, some statuses are capitalized in the API response. This ensures they are always lowercase."""
        if isinstance(value, str):
            return value.lower()
        return value

    @property
    def smart(self) -> SmartProject | None:
        """Return the project-bound Smart Projects interface for this project.

        Use this property for Smart Projects workflows: adding targets and
        building smart datasets scoped to the project. For standalone target or
        smart dataset creation, use
        [`TargetCollection`][albert.collections.targets.TargetCollection] or
        [`SmartDatasetCollection`][albert.collections.smart_datasets.SmartDatasetCollection]
        instead.

        Returns
        -------
        SmartProject or None
            The [`SmartProject`][albert.resources.smart_projects.SmartProject]
            for this project, or ``None`` if no smart project record exists yet.
        """
        if self._smart is None:
            response = self.session.get(f"{_PROJECTS_BASE_PATH}/{self.id}/getSmartProject")
            smart = response.json().get("smart", [])
            self._smart = [
                SmartProject(**item, session=self.session, project_id=self.id) for item in smart
            ]
        if not self._smart:
            return None
        return self._smart[0]


class ProjectSearchItem(BaseAlbertModel, HydrationMixin[Project]):
    """A lightweight (partial) project returned by project search.

    Returned by [`search`][albert.collections.projects.ProjectCollection.search],
    this carries only summary fields for fast listing. Use its hydration support
    (or fetch by ``id`` via
    [`get_by_id`][albert.collections.projects.ProjectCollection.get_by_id]) to obtain
    the full [`Project`][albert.resources.projects.Project]."""

    id: ProjectId | None = Field(None, alias="albertId")
    """The Albert Project ID (format ``PRO...``)."""

    description: str = Field(min_length=1, max_length=2000)
    """The project's name/description."""

    status: str | None = Field(default=None, exclude=True, frozen=True)
    """Read-only status string returned by Albert."""

    application: list[EntityLinkWithName] | None = None
    """Application tags associated with the project."""

    technology: list[EntityLinkWithName] | None = None
    """Technology tags associated with the project."""


class DocumentSearchItem(BaseAlbertModel):
    """A document (attachment) search result linked to a project.

    Returned by
    [`document_search`][albert.collections.projects.ProjectCollection.document_search]. Each
    item describes an attachment's metadata rather than its file contents."""

    id: AttachmentId | None = Field(None, alias="albertId")
    """The Albert Attachment ID (format ``ATT...``)."""

    name: str | None = None
    """The document's file name."""

    mime_type: str | None = Field(default=None, alias="mimeType")
    """The document's MIME type (e.g. ``application/pdf``)."""

    file_size: int | None = Field(default=None, alias="fileSize")
    """The document's size in bytes."""

    project_id: str | None = Field(default=None, alias="projectId")
    """ID of the project the document is linked to."""

    key: str | None = None
    """Storage key for the document."""

    source: str | None = None
    """Source system or origin of the document."""

    created_by: str | None = Field(default=None, alias="createdBy")
    """ID of the user who uploaded the document."""

    created_by_name: str | None = Field(default=None, alias="createdByName")
    """Name of the user who uploaded the document."""

    created_at: str | None = Field(default=None, alias="createdAt")
    """Timestamp when the document was created."""


class ReferenceFormulaType(str, Enum):
    """Standard reference formula designations for reformulation projects.

    In Albert reformulation workflows, reference formulas serve as comparison
    points across the project lifecycle. They are displayed as reference columns
    in Target Overview and reference bars in Compare Formula Data, allowing
    chemists to benchmark experimental results against known baselines without
    re-entering data or duplicating records.

    - ``ORIGINAL``: "Original" (in-app: "The formula you're iterating from").
      The starting-point commercial or benchmark formula being reformulated or replaced.
    - ``LEADING``: "Leading" (in-app: "A top experimental candidate"). A promising
      intermediate candidate tracked against project goals.
    - ``FINAL``: "Final" (in-app: "The project's selected outcome formula"). The formula
      selected as the successful outcome of the project.
    - ``CONTROL``: "Control" (in-app: "A designated experimental control"). A formula
      used as an experimental baseline or control.
    - ``OTHER``: "Other" (in-app: "Any other reference"). Any other reference designation
      at user discretion. Custom label strings may also be supplied in place of
      this enum member when calling reference formula methods.
    """

    ORIGINAL = "Original"
    LEADING = "Leading"
    FINAL = "Final"
    CONTROL = "Control"
    OTHER = "Other"


class ReferenceFormula(BaseAlbertModel):
    """A formula designated as a comparison point within an Albert project.

    Reference formulas provide baseline comparison points for chemists working on
    reformulation projects. Once designated and synced with the project dataset via
    [`update_dataset`][albert.resources.smart_projects.SmartProject.update_dataset],
    reference formulas surface in two primary reporting and analysis interfaces:

    * **Target Overview**: reference formulas appear as visually distinct reference
      columns alongside experimental formulas, populating historical performance
      results against project targets automatically without re-entering data.
    * **Compare Formula Data**: reference formulas appear as distinct reference bars
      plotted against target ranges, allowing chemists to see how experimental
      iterations compare to the commercial formula being replicated or competitor
      baselines being benchmarked.

    Albert supports two product designation flows:

    1. **Worksheet flow (in-project)**: designated via
       [`set_reference_formula`][albert.collections.projects.ProjectCollection.set_reference_formula].
       Applies to a formula already within this project's worksheet and is scoped to a
       specific sheet. The ingredients and process design sections of the column are
       locked by default upon designation in the worksheet to prevent accidental edits.
    2. **Target Overview flow (cross-project linked)**: designated via
       [`link_reference_formula`][albert.collections.projects.ProjectCollection.link_reference_formula].
       Links an existing formula from another project that the caller has view/read access
       to. Albert includes the source project's full dataset in the project's smart dataset
       scope to power inverse design machine learning (Breakthrough), while surfacing only
       the specifically designated reference formula columns in the Target Overview and
       Compare Data UI.

    Removing a designation via
    [`delete_reference_formula`][albert.collections.projects.ProjectCollection.delete_reference_formula]
    reverts the column or unlinks the view without deleting the underlying formula or its
    experimental history.

    !!! example
        ```python
        from albert import Albert
        from albert.resources.projects import ReferenceFormulaType

        client = Albert()
        rf = client.projects.set_reference_formula(
            project_id="PRO123",
            sheet_id="WKS456",
            inventory_id="INV123-001",
            reference_formula_type=ReferenceFormulaType.ORIGINAL,
        )
        rf.reference_formula_type
        # 'Original'
        ```
    """

    project_id: ProjectId = Field(alias="projectId")
    """The ID of the project holding this reference formula designation."""

    inventory_id: InventoryId = Field(alias="inventoryId")
    """The inventory ID of the designated formula (format ``INV...``)."""

    inventory_name: str | None = Field(default=None, alias="inventoryName")
    """The display name of the designated formula inventory item, when populated."""

    reference_formula_type: str = Field(alias="referenceFormulaType")
    """The role this formula plays on the project (e.g. Original, Leading, Final, Control, or a custom string)."""

    is_external_formula: bool = Field(alias="isExternalFormula")
    """True when the formula originates from another project and is linked into this project."""

    parent_project_id: ProjectId | None = Field(default=None, alias="parentProjectId")
    """The project where the formula originates. Equals ``project_id`` for in-project formulas."""

    sheet_id: WorksheetId | None = Field(default=None, alias="worksheetId")
    """The worksheet sheet ID where an in-project formula is designated. None for cross-project linked formulas."""


class ReferenceProjectOrigin(str, Enum):
    """How a project came to reference another project (🧪 Beta).

    Attributes
    ----------
    USER : str
        A person added the reference.
    AGENT : str
        Ask Albert added the reference.
    FORMULA : str
        The project holds a reference formula from the other project. Remove it
        with [`delete_reference_formula`][albert.collections.projects.ProjectCollection.delete_reference_formula].
    """

    USER = "user"
    AGENT = "agent"
    FORMULA = "formula"


class ReferenceProject(BaseAlbertModel):
    """A project that another project uses as a reference (🧪 Beta).

    !!! example
        ```python
        from albert import Albert

        client = Albert()
        reference = client.projects.add_reference_project(
            project_id="PRO123", ref_project_id="PRO456"
        )
        reference.origin
        # <ReferenceProjectOrigin.USER: 'user'>
        ```
    """

    project_id: ProjectId | None = Field(default=None, alias="projectId")
    """The ID of the project that holds the reference."""

    ref_project_id: ProjectId = Field(alias="refProjectId")
    """The ID of the referenced project."""

    origin: ReferenceProjectOrigin | str = Field(union_mode="left_to_right")
    """How the reference was added."""

    status: str | None = None
    """The status of the reference. Only present on a reference just added."""

    created: AuditFields | None = Field(default=None, alias="Created", frozen=True)
    """Who added the reference, and when."""
