from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from pydantic import AliasChoices, Field, field_validator, model_validator
from typing_extensions import deprecated

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import (
    BlockId,
    DataColumnId,
    DataTemplateId,
    InventoryId,
    LotId,
    ParameterId,
    ProjectId,
    PropertyDataId,
    TaskId,
    UnitId,
    WorkflowId,
)
from albert.core.shared.models.base import BaseResource
from albert.core.shared.models.patch import PatchDatum
from albert.core.shared.types import SerializeAsEntityLink
from albert.resources.data_templates import (
    CurveDBMetadata,
    DataTemplate,
    ImportMode,
    StorageKeyReference,
)
from albert.resources.lots import Lot
from albert.resources.units import Unit
from albert.resources.workflows import Workflow
from albert.utils.dataframes import OrientTightDataFrame

########################## Supporting GET Classes ##########################


class PropertyDataStatus(str, Enum):
    """Outcome status of a property data write operation.

    Reported by the API on create/update responses (for example on
    [`InventoryPropertyDataCreate`][albert.resources.property_data.InventoryPropertyDataCreate]) to indicate whether the values were
    persisted.

    Attributes
    ----------
    SUCCESS : str
        The property data was written successfully.
    FAILURE : str
        The property data write failed. Serialized as ``"Failed"``.
    """

    SUCCESS = "Success"
    FAILURE = "Failed"


class DataEntity(str, Enum):
    """The kind of entity that a piece of property data is attached to.

    Selects how the values are keyed and where they live in the platform.

    Attributes
    ----------
    TASK : str
        Data measured on a task, organized per block, interval combination, and
        trial. Task results roll up to the associated inventory item.
    WORKFLOW : str
        Data keyed to a workflow (a specific set of parameter setpoints).
    INVENTORY : str
        Custom property data stored directly on an inventory item, independent of
        any task. Distinct from Inventory Specs / Attributes (reference
        properties).
    """

    TASK = "task"
    WORKFLOW = "workflow"
    INVENTORY = "inventory"


# TODO: replace with StorageKeyReference in a future release
class PropertyDataStorageKey(BaseAlbertModel):
    """Storage references (preview, thumbnail, original) for an uploaded media file."""

    preview: str | None = Field(default=None)
    """Storage key of the preview rendition of the file."""

    thumb: str | None = Field(default=None)
    """Storage key of the thumbnail rendition of the file."""

    original: str | None = Field(default=None)
    """Storage key of the original uploaded file."""


class PropertyData(BaseAlbertModel):
    """A single stored result value together with any rich-media backing data.

    Returned by the API as part of a [`PropertyValue`][albert.resources.property_data.PropertyValue]. For simple numeric or
    text results only ``value`` is populated; for image and curve data columns the
    additional fields carry the uploaded file references and processing metadata."""

    id: PropertyDataId | None = Field(default=None)
    """The Albert ID of this property data record (format ``PTD...``)."""

    value: str | None = Field(default=None)
    """The stored result value. All values are stored as strings in Albert."""

    value_numeric: float | None = Field(default=None, alias="valueNumeric")
    """The numeric form of the value, when the column is numeric. Serialized as ``valueNumeric``."""

    value_string: str | None = Field(default=None, alias="valueString")
    """The string form of the value, when the column is string-typed. Serialized as ``valueString``."""

    value_type: str | None = Field(default=None, alias="valueType")
    """The type of the value (e.g. numeric, string, image, curve). Serialized as ``valueType``."""

    storage_key: PropertyDataStorageKey | StorageKeyReference | None = Field(
        default=None, alias="s3Key"
    )
    """Storage references for uploaded media (image previews/thumbnails or curve files). Serialized as ``s3Key``."""

    job: dict[str, Any] | None = Field(default=None)
    """Processing job metadata, used for curve/image ingestion."""

    csv_mapping: dict[str, str] | None = Field(default=None, alias="csvMapping")
    """Mapping from CSV headers to curve result identifiers, for curve data. Serialized as ``csvMapping``."""

    curve_remarks: dict[str, Any] | None = Field(default=None, alias="curveRemarks")
    """Remarks associated with curve data. Serialized as ``curveRemarks``."""

    athena: dict[str, Any] | None = Field(default=None)
    """Backing analytical store metadata for curve data."""


class PropertyValue(BaseAlbertModel):
    """A measured result for one data column, with its value, unit, and metadata.

    Appears inside a [`Trial`][albert.resources.property_data.Trial] (as one of its ``data_columns``) and represents
    the value captured for a single data column of a data template. Both a numeric
    and a string form of the value may be present depending on the column type."""

    id: str | None = Field(default=None)
    """Identifier of the result within the trial."""

    name: str | None = Field(default=None)
    """The data column / result name."""

    sequence: str | None = Field(default=None)
    """Pointer to the specific data (result) column; more unique than a data column ID because a data column can be repeated within a Data Template (analogous to a parameter repeated in a Parameter Group)."""

    calculation: str | None = Field(default=None)
    """Optional calculation expression used in place of a fixed value; may reference other result columns (e.g. ``=((COL3-COL1)/COL2)*100``). The result is computed and shown in the UI."""

    numeric_value: float | None = Field(default=None, alias="valueNumeric")
    """The numeric form of the value. Serialized as ``valueNumeric``."""

    string_value: str | None = Field(default=None, alias="valueString")
    """The string form of the value. Serialized as ``valueString``."""

    value: str | None = Field(default=None)
    """The stored value."""

    unit: SerializeAsEntityLink[Unit] | dict = Field(default_factory=dict, alias="Unit")
    """The unit of measure for the value, as an entity link. Serialized as ``Unit``."""

    property_data: PropertyData | None = Field(default=None, alias="PropertyData")
    """The backing stored value / media record. Serialized as ``PropertyData``."""

    data_column_unique_id: str | None = Field(default=None, alias="dataColumnUniqueId")
    """The unique ID of the data column this result captures. Serialized as ``dataColumnUniqueId``."""

    hidden: bool | None = Field(default=False)
    """Whether the result is hidden."""


class Trial(BaseAlbertModel):
    """One replicate measurement of a given interval combination.

    A trial holds the set of [`PropertyValue`][albert.resources.property_data.PropertyValue] results recorded for one row of
    data under a [`DataInterval`][albert.resources.property_data.DataInterval]. Multiple trials under the same interval are
    repeat measurements of the same parameter setpoints."""

    trial_number: int = Field(alias="trialNo")
    """The trial (row) number. Serialized as ``trialNo``."""

    visible_trial_number: int = Field(default=1, alias="visibleTrialNo")
    """The relative row number shown to users. Serialized as ``visibleTrialNo``."""

    void: bool = Field(default=False)
    """Whether this trial has been voided."""

    back_end_trial_number: str | None = Field(default=None, alias="backEndTrialNo")
    """Internal trial identifier. Serialized as ``backEndTrialNo``."""

    data_columns: list[PropertyValue] = Field(default_factory=list, alias="DataColumns")
    """The results measured in this trial, one per data column. Serialized as ``DataColumns``."""


class DataInterval(BaseAlbertModel):
    """All trials recorded for one interval combination within a block.

    An interval combination is one specific set of parameter setpoints, identified
    by an interval ID such as ``ROW1``, ``ROW1XROW2``, or the literal ``"default"``
    when the block has no intervalized parameters. Build the ID with
    [`get_interval_id`][albert.resources.workflows.Workflow.get_interval_id]."""

    interval_combination: str = Field(alias="intervalCombination")
    """The interval ID this data belongs to (e.g. ``"default"``, ``"ROW1"``, ``"ROW1XROW2"``). Serialized as ``intervalCombination``."""

    void: bool = Field(default=False)
    """Whether this interval's data has been voided."""

    trials: list[Trial] = Field(default_factory=list, alias="Trials")
    """The replicate measurements recorded for this interval. Serialized as ``Trials``."""

    name: str | None = Field(default=None)
    """An optional display name for the interval."""


class TaskData(BaseAlbertModel):
    """The measured results captured on a task under a single data template.

    Groups the interval data recorded for one block of a task. Returned as part of
    [`InventoryPropertyData`][albert.resources.property_data.InventoryPropertyData] (under ``task_property_data``), where
    task-measured results roll up to the associated inventory item."""

    task_id: TaskId = Field(alias="id")
    """The task the data was measured on (format ``TAS...``). Serialized as ``id``."""

    task_name: str = Field(alias="name")
    """The task name. Serialized as ``name``."""

    qc_task: bool | None = Field(alias="qcTask", default=None)
    """Whether the task is a QC task. Serialized as ``qcTask``."""

    initial_workflow: SerializeAsEntityLink[Workflow] = Field(alias="InitialWorkflow")
    """The workflow at the start of the task. Serialized as ``InitialWorkflow``."""

    final_workflow: SerializeAsEntityLink[Workflow] = Field(
        validation_alias=AliasChoices("FinalWorkflow", "final_workflow", "finial_workflow"),
        serialization_alias="FinalWorkflow",
    )
    """The workflow at task completion. Serialized as ``FinalWorkflow``. Carries the interval combinations for the block in its ``combinations`` field, but not the parameter setpoints; use [`get_by_id`][albert.collections.workflows.WorkflowCollection.get_by_id] for those."""

    @property
    @deprecated(
        "`finial_workflow` is a misspelling and will be removed in a future release; "
        "use `final_workflow` instead."
    )
    def finial_workflow(self) -> SerializeAsEntityLink[Workflow]:
        """Deprecated misspelling of [`final_workflow`][albert.resources.property_data.TaskData.final_workflow]."""
        return self.final_workflow

    @finial_workflow.setter
    def finial_workflow(self, value: SerializeAsEntityLink[Workflow]) -> None:
        self.final_workflow = value

    data_template: SerializeAsEntityLink[DataTemplate] = Field(alias="Datatemplate")
    """The data template whose columns were measured (format ``DAT...``). Serialized as ``Datatemplate``."""

    data: list[DataInterval] = Field(default_factory=list, alias="Data")
    """The interval data recorded, one entry per interval combination. Serialized as ``Data``."""


class CustomInventoryDataColumn(BaseAlbertModel):
    """A single custom (non-task) property value stored on an inventory item."""

    data_column_id: DataColumnId = Field(alias="id")
    """The data column (format `DAC...`)."""

    data_column_name: str = Field(alias="name")
    """Name of the data column."""

    property_data: PropertyValue = Field(alias="PropertyData")
    """The stored value for the data column."""

    unit: SerializeAsEntityLink[Unit] | None | dict = Field(alias="Unit", default_factory=dict)
    """The unit the value is recorded in."""


class CustomData(BaseAlbertModel):
    """A property value stored directly on an inventory item, not from a task.

    Returned inside [`InventoryPropertyData`][albert.resources.property_data.InventoryPropertyData] under ``custom_property_data``.
    Represents a value entered against an inventory item independently of any task
    measurement (for example a supplier-stated value), optionally tied to a lot."""

    lot: SerializeAsEntityLink[Lot] | None | dict = Field(alias="Lot", default_factory=dict)
    """The lot the value applies to, if any. Serialized as ``Lot``."""

    data_column: CustomInventoryDataColumn = Field(alias="DataColumn")
    """The data column and its stored value. Serialized as ``DataColumn``."""


class PropertyDataInventoryInformation(BaseAlbertModel):
    """The inventory item and lot a task's property data was measured against."""

    inventory_id: str | None = Field(alias="id", default=None)
    """The inventory item (format `INV...`)."""

    lot_id: str | None = Field(alias="lotId", default=None)
    """The lot of the inventory item (format `LOT...`)."""


################# Returned from GET /api/v3/propertydata ##################


class CheckPropertyData(BaseResource):
    """Result of checking whether property data exists for a task/block/interval.

    Returned by
    [`check_for_task_data`][albert.collections.property_data.PropertyDataCollection.check_for_task_data]
    and
    [`check_block_interval_for_data`][albert.collections.property_data.PropertyDataCollection.check_block_interval_for_data]
    to report whether values have already been recorded for a given location."""

    block_id: str | None = Field(default=None, alias="blockId")
    """The block checked (format ``BLK...``). Serialized as ``blockId``."""

    interval_id: str | None = Field(default=None, alias="interval")
    """The interval combination checked. Serialized as ``interval``."""

    inventory_id: str | None = Field(default=None, alias="inventoryId")
    """The inventory item checked (format ``INV...``). Serialized as ``inventoryId``."""

    lot_id: str | None = Field(default=None, alias="lotId")
    """The lot checked, if any. Serialized as ``lotId``."""

    data_exists: bool | None = Field(default=None, alias="dataExist")
    """Whether property data exists at the checked location. Serialized as ``dataExist``."""

    message: str | None = Field(default=None)
    """A human-readable message describing the result."""


class InventoryPropertyData(BaseResource):
    """All property data associated with one inventory item.

    Returned by
    [`get_properties_on_inventory`][albert.collections.property_data.PropertyDataCollection.get_properties_on_inventory].
    Separates results that rolled up from tasks from custom values entered
    directly on the item. Distinct from Inventory Specs / Attributes, which store
    inventory reference properties rather than measured (or custom PTD) values.
    """

    inventory_id: str = Field(alias="inventoryId")
    """The inventory item (format ``INV...``). Serialized as ``inventoryId``."""

    inventory_name: str | None = Field(default=None, alias="inventoryName")
    """The inventory item name. Serialized as ``inventoryName``."""

    task_property_data: list[TaskData] = Field(default_factory=list, alias="Task")
    """Results measured on tasks that roll up to this item. Serialized as ``Task``."""

    custom_property_data: list[CustomData] = Field(default_factory=list, alias="NoTask")
    """Values entered directly on the item, independent of any task. Serialized as ``NoTask``."""


class TaskPropertyData(BaseResource):
    """The property data recorded on a task, for one block and data template.

    Returned by
    [`get_task_block_properties`][albert.collections.property_data.PropertyDataCollection.get_task_block_properties]
    and
    [`get_all_task_properties`][albert.collections.property_data.PropertyDataCollection.get_all_task_properties].
    Carries the interval/trial data along with the task's workflows and the
    inventory item the results apply to."""

    entity: Literal[DataEntity.TASK] = DataEntity.TASK
    """Always [`TASK`][albert.resources.property_data.DataEntity.TASK]."""

    parent_id: str = Field(..., alias="parentId")
    """Governs the ACL model: associates the property data with a controlling parent (e.g. a task or inventory item). Serialized as ``parentId``."""

    task_id: str | None = Field(default=None, alias="id")
    """The task (format ``TAS...``). Serialized as ``id``."""

    inventory: PropertyDataInventoryInformation | None = Field(default=None, alias="Inventory")
    """The inventory item and lot the data applies to. Serialized as ``Inventory``."""

    category: DataEntity | None = Field(default=None)
    """The data entity category."""

    initial_workflow: SerializeAsEntityLink[Workflow] | None = Field(
        default=None, alias="InitialWorkflow"
    )
    """The workflow at the start of the task. Serialized as ``InitialWorkflow``."""

    final_workflow: SerializeAsEntityLink[Workflow] | None = Field(
        default=None,
        validation_alias=AliasChoices("FinalWorkflow", "final_workflow", "finial_workflow"),
        serialization_alias="FinalWorkflow",
    )
    """The workflow at task completion. Serialized as ``FinalWorkflow``. Commonly ``None`` here: the task-scoped read does not return the workflows. Read them from the task's block, or use [`get_task_property_records`][albert.collections.property_data.PropertyDataCollection.get_task_property_records] to get the setpoints already resolved."""

    @property
    @deprecated(
        "`finial_workflow` is a misspelling and will be removed in a future release; "
        "use `final_workflow` instead."
    )
    def finial_workflow(self) -> SerializeAsEntityLink[Workflow] | None:
        """Deprecated misspelling of [`final_workflow`][albert.resources.property_data.TaskPropertyData.final_workflow]."""
        return self.final_workflow

    @finial_workflow.setter
    def finial_workflow(self, value: SerializeAsEntityLink[Workflow] | None) -> None:
        self.final_workflow = value

    data_template: SerializeAsEntityLink[DataTemplate] | None = Field(
        default=None, alias="DataTemplate"
    )
    """The data template whose columns were measured (format ``DAT...``). Serialized as ``DataTemplate``."""

    data: list[DataInterval] = Field(default_factory=list, alias="Data")
    """The interval data recorded, one entry per interval combination. Serialized as ``Data``."""

    block_id: str | None = Field(alias="blockId", default=None)
    """The block the data belongs to (format ``BLK...``). Serialized as ``blockId``."""


class BulkPropertyDataColumn(BaseAlbertModel):
    """All row values for a single data column of a block, in row order.

    A simple, tabular representation of one column's data used for bulk loading.
    Collected into a [`BulkPropertyData`][albert.resources.property_data.BulkPropertyData] (one entry per column) and consumed by
    [`bulk_load_task_properties`][albert.collections.property_data.PropertyDataCollection.bulk_load_task_properties]."""

    data_column_name: str = Field(
        default=None, description="The name of the data column (case sensitive)."
    )
    data_series: list[str] = Field(
        default_factory=list,
        description="The values, in order of row number, for the data column.",
    )


class BulkPropertyData(BaseAlbertModel):
    """A block's data as a set of columns, for bulk loading property values.

    A simple tabular structure: one [`BulkPropertyDataColumn`][albert.resources.property_data.BulkPropertyDataColumn] per data column,
    each holding that column's values in row order. Construct it directly, or from a
    `pandas.DataFrame` with [`from_dataframe`][albert.resources.property_data.BulkPropertyData.from_dataframe], then pass it to
    [`bulk_load_task_properties`][albert.collections.property_data.PropertyDataCollection.bulk_load_task_properties].

    !!! example
        ```python
        import pandas as pd
        from albert.resources.property_data import (
            BulkPropertyData,
            BulkPropertyDataColumn,
        )

        # Construct directly from columns
        bulk = BulkPropertyData(
            columns=[
                BulkPropertyDataColumn(
                    data_column_name="Viscosity", data_series=["1.1", "1.2"]
                ),
            ]
        )

        # Or build from a DataFrame (values are coerced to strings)
        bulk = BulkPropertyData.from_dataframe(pd.DataFrame({"Viscosity": [1.1, 1.2]}))
        ```"""

    columns: list[BulkPropertyDataColumn] = Field(
        default_factory=list,
        description="The columns of data in the block's data column.",
    )

    @classmethod
    def from_dataframe(cls, df: pd.DataFrame) -> BulkPropertyData:
        """
        Converts a DataFrame to a BulkPropertyData object.

        Parameters
        ----------
        df : pd.DataFrame
            The DataFrame to convert.

        Returns
        -------
        BulkPropertyData
            The BulkPropertyData object that represents the data in the DataFrame.
        """
        # Convert all the values to strings, since all albert values are string typed in Albert
        df = df.fillna("").astype(str)
        columns = []
        for column in df.columns:
            data_column = BulkPropertyDataColumn(
                data_column_name=column, data_series=df[column].tolist()
            )
            columns.append(data_column)
        return BulkPropertyData(columns=columns)


class TaskPropertyRecord(BaseAlbertModel):
    """One measured value on a task, flattened and paired with its parameter setpoints.

    Returned by
    [`get_task_property_records`][albert.collections.property_data.PropertyDataCollection.get_task_property_records].
    Each record is a single cell of a task's results: one data column, in one trial, of
    one interval combination, for one inventory item and lot. The parameter setpoints
    that define that interval are resolved and attached, so associating a measured
    result with the conditions it was measured under needs no further calls.

    !!! example
        ```python
        records = client.property_data.get_task_property_records(task_id="TASFOR1")
        records[0].data_column_name, records[0].value, records[0].parameter_setpoints
        # ('Combing Force', '17.77', {'Condition': 'Wet'})

        # Straight into pandas
        df = TaskPropertyRecord.to_dataframe(records=records)
        ```
    """

    task_id: TaskId
    """The task the value was measured on (format ``TAS...``)."""

    block_id: BlockId | None = Field(default=None)
    """The block the value belongs to (format ``BLK...``)."""

    data_template_id: DataTemplateId | None = Field(default=None)
    """The data template whose columns were measured (format ``DAT...``)."""

    data_template_name: str | None = Field(default=None)
    """The data template name."""

    inventory_id: InventoryId | None = Field(default=None)
    """The inventory item the value applies to (format ``INV...``)."""

    lot_id: LotId | None = Field(default=None)
    """The lot the value applies to, if any (format ``LOT...``)."""

    interval_combination: str | None = Field(default=None)
    """The interval this value was measured under, as Albert stores it (e.g. ``"default"``, ``"ROW1"``, ``"ROW1XROW2"``). On tenants with increased intervals this is the child workflow of the combination (format ``WFL...``); its ROW chain is in [`interval_row_key`][albert.resources.property_data.TaskPropertyRecord.interval_row_key]."""

    interval_description: str | None = Field(default=None)
    """Human-readable form of the interval (e.g. ``"Condition: Wet"``), when the platform supplies one."""

    parameter_setpoints: dict[str, str] = Field(default_factory=dict)
    """The parameter setpoints in effect for this value, as name to value (e.g. ``{"Condition": "Wet"}``). Combines the interval's varied parameters with the workflow's fixed ones. Empty when the setpoints could not be resolved."""

    trial_number: int | None = Field(default=None)
    """The trial (row) number this value was recorded in."""

    visible_trial_number: int | None = Field(default=None)
    """The relative row number shown to users."""

    void: bool = Field(default=False)
    """Whether this value has been voided, at either the interval or the trial level."""

    data_column_id: DataColumnId | None = Field(default=None)
    """The data column measured (format ``DAC...``)."""

    data_column_name: str | None = Field(default=None)
    """The data column / result name."""

    sequence: str | None = Field(default=None)
    """Pointer to the specific result column, which stays unique when a data column repeats within a data template."""

    property_data_id: PropertyDataId | None = Field(default=None)
    """The stored property data record (format ``PTD...``)."""

    value: str | None = Field(default=None)
    """The stored value, as held in Albert (all values are strings)."""

    numeric_value: float | None = Field(default=None)
    """The numeric form of the value, when the column is numeric."""

    unit_name: str | None = Field(default=None)
    """The unit of measure for the value, if any."""

    calculation: str | None = Field(default=None)
    """The calculation expression behind the value, when the column is calculated (e.g. ``"=COL1-COL2"``)."""

    workflow_id: WorkflowId | None = Field(default=None)
    """The workflow whose setpoints apply (format ``WFL...``)."""

    workflow_name: str | None = Field(default=None)
    """The workflow name."""

    interval_row_key: str | None = Field(default=None)
    """The ROW chain of the interval (e.g. ``"ROW1XROW2"``), as returned by [`get_interval_id`][albert.resources.workflows.Workflow.get_interval_id], on every tenant. ``None`` for blocks without intervalized parameters (``"default"``) and when the ROW chain could not be resolved."""

    @classmethod
    def to_dataframe(cls, *, records: list[TaskPropertyRecord]) -> pd.DataFrame:
        """Convert records to a DataFrame, one row per record.

        Each parameter setpoint is expanded into its own column, prefixed with
        ``setpoint.``, so conditions can be filtered and grouped directly.

        !!! example
            ```python
            df = TaskPropertyRecord.to_dataframe(records=records)
            df.columns
            # [..., 'value', 'unit_name', 'setpoint.Condition']
            ```

        Parameters
        ----------
        records : list[TaskPropertyRecord]
            The records to convert.

        Returns
        -------
        pd.DataFrame
            The records as a table. Empty input gives an empty DataFrame.
        """
        rows = []
        for record in records:
            row = record.model_dump(exclude={"parameter_setpoints"})
            for name, value in record.parameter_setpoints.items():
                row[f"setpoint.{name}"] = value
            rows.append(row)
        return pd.DataFrame(rows)


class TaskCurveData(BaseAlbertModel):
    """The curve recorded in one trial of a curve data column on a task.

    Returned by
    [`get_task_curve_data`][albert.collections.property_data.PropertyDataCollection.get_task_curve_data].
    Identifies where the curve was recorded (block, inventory item, interval, trial,
    and data column) and carries the curve points in ``data``.

    !!! example
        ```python
        curves = client.property_data.get_task_curve_data(task_id="TASFOR1")
        curve = curves[0]
        curve.data_column_name, curve.trial_number
        # ('Viscosity Curve', 1)
        curve.data.head()
        #   Temperature Count
        # 0           0     6
        ```
    """

    task_id: TaskId
    """The task the curve was recorded on (format ``TAS...``)."""

    block_id: BlockId | None = Field(default=None)
    """The block the curve belongs to (format ``BLK...``)."""

    data_template_id: DataTemplateId | None = Field(default=None)
    """The data template that defines the curve column (format ``DAT...``)."""

    inventory_id: InventoryId | None = Field(default=None)
    """The inventory item the curve was measured on (format ``INV...``)."""

    lot_id: LotId | None = Field(default=None)
    """The lot the curve was measured on (format ``LOT...``), if any."""

    interval_combination: str | None = Field(default=None)
    """The interval combination the curve was recorded under (e.g. ``default`` or ``ROW1``)."""

    trial_number: int | None = Field(default=None)
    """The trial number the curve was recorded in."""

    void: bool = Field(default=False)
    """Whether the trial or its interval is voided."""

    data_column_id: DataColumnId | None = Field(default=None)
    """The curve data column (format ``DAC...``)."""

    data_column_name: str | None = Field(default=None)
    """The curve data column's display name."""

    property_data_id: PropertyDataId | None = Field(default=None)
    """The stored property data record for the curve (format ``PTD...``)."""

    file_name: str | None = Field(default=None)
    """The name of the CSV file the curve was uploaded from."""

    data: OrientTightDataFrame
    """The curve points, one row per point and one column per curve result, named by the uploaded CSV headers. Values are returned as stored (typically strings)."""


########################## Supporting POST Classes ##########################


class TaskPropertyValue(BaseAlbertModel):
    """A single value wrapper for a task data column result."""

    value: str | None = Field(default=None)
    """The result value, as a string."""


class ImagePropertyValue(BaseAlbertModel):
    """Image file input for an image-type data column.

    Pass as the ``value`` of a [`TaskPropertyCreate`][albert.resources.property_data.TaskPropertyCreate] when the target data
    column stores an image. The file is uploaded when the property is created.

    !!! example
        ```python
        from albert.resources.property_data import ImagePropertyValue

        image = ImagePropertyValue(file_path="results/sample.png")
        ```"""

    file_path: str | Path
    """Local path to the image file to upload."""


class CurvePropertyValue(BaseAlbertModel):
    """Curve (CSV) file input for a curve-type data column.

    Pass as the ``value`` of a [`TaskPropertyCreate`][albert.resources.property_data.TaskPropertyCreate] when the target data
    column stores curve data. The CSV is uploaded and ingested when the property is
    created.

    !!! example
        ```python
        from albert.resources.property_data import CurvePropertyValue

        curve = CurvePropertyValue(file_path="results/dsc_curve.csv")
        ```"""

    file_path: str | Path
    """Local path to the CSV file containing curve data."""

    mode: ImportMode = ImportMode.CSV
    """Import mode for the curve data. Defaults to ``ImportMode.CSV``."""

    field_mapping: dict[str, str] | None = None
    """Optional mapping from CSV headers to curve result identifiers."""


class ImagePropertyValuePayload(BaseAlbertModel):
    """Internal upload payload for an image property value (file name + storage key)."""

    file_name: str = Field(alias="fileName")
    """Name of the uploaded image file."""

    s3_key: StorageKeyReference = Field(alias="s3Key")
    """Storage key of the uploaded image."""


class CurvePropertyValuePayload(BaseAlbertModel):
    """Internal upload payload for a curve property value (file, storage key, job, mapping)."""

    file_name: str = Field(alias="fileName")
    """Name of the uploaded CSV file."""

    s3_key: StorageKeyReference = Field(alias="s3Key")
    """Storage key of the uploaded CSV file."""

    job_id: str = Field(alias="jobId")
    csv_mapping: dict[str, str] = Field(alias="csvMapping")
    """Mapping from CSV headers to curve result identifiers."""

    athena: CurveDBMetadata


class TaskDataColumn(BaseAlbertModel):
    """A reference to a data column of a task's data template.

    Identifies which data column a value targets. Used inside
    [`TaskPropertyCreate`][albert.resources.property_data.TaskPropertyCreate] to say which column of a block a value belongs to;
    the identifiers are typically read off an existing block returned by
    [`get_task_block_properties`][albert.collections.property_data.PropertyDataCollection.get_task_block_properties]."""

    data_column_id: DataColumnId = Field(alias="id")
    """The data column (format ``DAC...``). Serialized as ``id``."""

    column_sequence: str | None = Field(default=None, alias="columnId")
    """The column's sequence identifier within the block. Serialized as ``columnId``."""


class TaskDataColumnValue(TaskDataColumn):
    """A task data column reference paired with its value."""

    value: TaskPropertyValue = Field(alias="Value")
    """The value to store for the data column. A plain string is accepted and wrapped automatically."""

    @field_validator("value", mode="before")
    def set_string_value(cls, v):
        """
        Converts a string to TaskPropertyValue if the input is a string.
        """
        if isinstance(v, str):
            return TaskPropertyValue(value=v)
        return v


class TaskTrialData(BaseAlbertModel):
    """A trial's worth of task data column values for writing to a task."""

    trial_number: int | None = Field(alias="trialNo", default=None)
    """The trial the values belong to."""

    data_columns: list[TaskDataColumnValue] = Field(alias="DataColumns", default_factory=list)
    """The data column values recorded for the trial."""


class InventoryDataColumn(BaseAlbertModel):
    """A data column and value to store as property data on an inventory item.

    The input unit for adding or updating custom property data directly on an
    inventory item via
    [`add_properties_to_inventory`][albert.collections.property_data.PropertyDataCollection.add_properties_to_inventory]
    and
    [`update_property_on_inventory`][albert.collections.property_data.PropertyDataCollection.update_property_on_inventory].
    Not an Inventory Spec: for inventory reference properties use Specs
    (deprecated) or ``client.attributes``.

    !!! example
        ```python
        from albert.resources.property_data import InventoryDataColumn

        prop = InventoryDataColumn(data_column_id="DAC9999999", value="1.2")
        ```
    """

    data_column_id: DataColumnId | None = Field(alias="id", default=None)
    """The data column to write to (format ``DAC...``). Serialized as ``id``."""

    value: str | None = Field(default=None)
    """The value to store."""


########################## Task Property POST Classes ##########################


class TaskPropertyCreate(BaseResource):
    """Input model for writing one measured value to a task.

    Targets a specific data column + interval combination + trial on a task's block,
    with a required link to the block's data template, and carries the value to
    store. Pass a list of these to
    [`add_properties_to_task`][albert.collections.property_data.PropertyDataCollection.add_properties_to_task]
    or
    [`update_or_create_task_properties`][albert.collections.property_data.PropertyDataCollection.update_or_create_task_properties].

    Use [`get_interval_id`][albert.resources.workflows.Workflow.get_interval_id] to build the
    ``interval_combination`` from parameter setpoints. For image data columns pass an
    [`ImagePropertyValue`][albert.resources.property_data.ImagePropertyValue] as ``value``; for curve data columns pass a
    [`CurvePropertyValue`][albert.resources.property_data.CurvePropertyValue]; numeric values are coerced to strings.

    !!! example
        ```python
        from albert.resources.property_data import TaskPropertyCreate, TaskDataColumn

        # Derive the data column and template from the existing block
        block = client.property_data.get_task_block_properties(
            inventory_id="INVA9999999", task_id="TASFOR1", block_id="BLK1"
        )
        column = block.data[0].trials[0].data_columns[0]
        new_value = TaskPropertyCreate(
            interval_combination="default",
            data_column=TaskDataColumn(
                data_column_id=column.id, column_sequence=column.sequence
            ),
            value="33.3",
            data_template=block.data_template,
        )
        ```
    Notes
    -----
    - Use ``Workflow.get_interval_id(parameter_values={"name1": "value1", ...})`` to
      find the correct interval given the parameter names and setpoints.
    - Leave ``trial_number`` blank to create a new row/trial; create new trials one at
      a time.
    - ``visible_trial_number`` can set the relative row number, allowing you to pass
      multiple rows of data at once.

    See Also
    --------
    TaskDataColumn : Identifies the data column a value targets.
    ImagePropertyValue : Value input for image data columns.
    CurvePropertyValue : Value input for curve data columns.
    """

    entity: Literal[DataEntity.TASK] = Field(
        default=DataEntity.TASK,
        description="The entity type, which is always `DataEntity.TASK` for task properties.",
    )
    interval_combination: str = Field(
        alias="intervalCombination",
        examples=["default", "ROW4XROW2", "ROW2"],
        default="default",
        description="The interval combination, which can be found using `Workflow.get_interval_id`.",
    )
    data_column: TaskDataColumn = Field(
        alias="DataColumns", description="The data column associated with the task property."
    )
    value: str | int | float | ImagePropertyValue | CurvePropertyValue | None = Field(
        default=None,
        description=(
            "The value of the task property. Use ImagePropertyValue for image data columns or "
            "CurvePropertyValue for curve data columns. Numeric values are coerced to strings."
        ),
    )
    trial_number: int = Field(
        alias="trialNo",
        default=None,
        description="The trial number/ row number. Leave blank to create a new row/trial.",
    )
    data_template: SerializeAsEntityLink[DataTemplate] | None = Field(
        default=None,
        alias="DataTemplate",
    )
    """The data template associated with the task property."""

    visible_trial_number: int | None = Field(
        alias="visibleTrialNo",
        default=None,
        description="Can be used to set the relative row number, allowing you to pass multiple rows of data at once.",
    )

    @field_validator("value", mode="before")
    @classmethod
    def coerce_numeric_value(cls, v):
        if isinstance(v, bool):
            raise ValueError("Boolean values are not supported for TaskPropertyCreate.value.")
        if isinstance(v, int | float):
            return str(v)
        return v

    @model_validator(mode="after")
    def set_visible_trial_number(self) -> TaskPropertyCreate:
        if self.visible_trial_number is None:
            if self.trial_number is not None:
                self.visible_trial_number = self.trial_number
            else:
                self.visible_trial_number = 1
        return self


########################## Inventory Custom Property POST Class ##########################


class PropertyDataPatchDatum(PatchDatum):
    """A single patch operation for updating a task property value.

    Extends [`PatchDatum`][albert.core.shared.models.patch.PatchDatum] with the ID of the
    property (or data column) to change. Pass a list of these to
    [`update_property_on_task`][albert.collections.property_data.PropertyDataCollection.update_property_on_task].

    !!! example
        ```python
        from albert.resources.property_data import PropertyDataPatchDatum
        from albert.core.shared.models.patch import PatchOperation

        patch = PropertyDataPatchDatum(
            operation=PatchOperation.UPDATE,
            id="PTD1",
            attribute="value",
            new_value="1.5",
            old_value="1.2",
        )
        ```"""

    property_column_id: DataColumnId | PropertyDataId = Field(alias="id")
    """The property data record (``PTD...``) or data column (``DAC...``) to patch. Serialized as ``id``."""


class InventoryPropertyDataCreate(BaseResource):
    """Request/response body for writing custom property data to an inventory item.

    Built internally by
    [`add_properties_to_inventory`][albert.collections.property_data.PropertyDataCollection.add_properties_to_inventory]
    (one data column per request) and returned to report the registered value. Most
    users pass [`InventoryDataColumn`][albert.resources.property_data.InventoryDataColumn] objects to that method rather than
    constructing this directly."""

    entity: Literal[DataEntity.INVENTORY] = Field(default=DataEntity.INVENTORY)
    """Always [`INVENTORY`][albert.resources.property_data.DataEntity.INVENTORY]."""

    inventory_id: InventoryId = Field(alias="parentId")
    """The inventory item (format ``INV...``). Serialized as ``parentId``."""

    data_columns: list[InventoryDataColumn] = Field(
        default_factory=list, max_length=1, alias="DataColumn"
    )
    """The property to write. At most one column per request. Serialized as ``DataColumn``."""

    status: PropertyDataStatus | None = Field(default=None)
    """The outcome status reported by the API."""


####### Property Data Search #######


class WorkflowItem(BaseAlbertModel):
    """One parameter setpoint captured in a property data search result's workflow."""

    name: str
    """Name of the parameter."""

    id: ParameterId
    """The parameter (format `PRM...`)."""

    value: str | None = Field(default=None)
    """The setpoint value of the parameter."""

    parameter_group_id: str | None = Field(default=None, alias="parameterGroupId")
    """The parameter group or data template ID (format ``PRG...`` or ``DAT...``)."""
    value_numeric: float | None = Field(default=None, alias="valueNumeric")
    """The setpoint value as a number, when it is numeric."""

    unit_name: str | None = Field(default=None, alias="unitName")
    """Name of the unit of the setpoint."""

    unit_id: UnitId | None = Field(default=None, alias="unitId")
    """The unit of the setpoint (format `UNI...`)."""


class PropertyDataResult(BaseAlbertModel):
    """The single measured result carried by a [`PropertyDataSearchItem`][albert.resources.property_data.PropertyDataSearchItem]."""

    value_numeric: float | None = Field(None, alias="valueNumeric")
    """The measured value as a number, when it is numeric."""

    name: str
    """Name of the data column the result was measured for."""

    # This is not the actual PTD id it is the DAC this result is capturing
    data_column_id: DataColumnId = Field(..., alias="id")
    """The data column the result was measured for (format `DAC...`)."""

    value: str | None = None
    """The measured value, as stored."""

    trial: Any = None
    value_string: str | None = Field(None, alias="valueString")
    """The measured value as text, when it is not numeric."""


class PropertyDataSearchItem(BaseAlbertModel):
    """One property data record returned by a property data search.

    Yielded by
    [`search`][albert.collections.property_data.PropertyDataCollection.search]. Flattens
    a single measured result together with the workflow setpoints, data template, and
    the task/inventory/project it belongs to. Search items may include voided data and
    carry no void status; see
    [`search`][albert.collections.property_data.PropertyDataCollection.search]."""

    id: PropertyDataId
    """The property data record ID (format ``PTD...``)."""

    category: str
    """The data entity category (e.g. task or inventory)."""

    workflow: list[WorkflowItem] | None = Field(default=None)
    """The parameter setpoints associated with the result, or ``None`` when unavailable."""

    result: PropertyDataResult
    """The measured result value."""

    data_template_id: DataTemplateId | None = Field(default=None, alias="dataTemplateId")
    """The data template ID (format ``DAT...``), or ``None`` when unavailable."""

    workflow_name: str | None = Field(default=None, alias="workflowName")
    """The workflow name. Serialized as ``workflowName``."""

    parent_id: TaskId | InventoryId = Field(..., alias="parentId")
    """The entity the data was recorded on. Serialized as ``parentId``."""

    data_template_name: str | None = Field(default=None, alias="dataTemplateName")
    """The data template name, or ``None`` when unavailable."""

    created_by: str = Field(..., alias="createdBy")
    """The user who created the record. Serialized as ``createdBy``."""

    inventory_id: InventoryId = Field(..., alias="inventoryId")
    """The inventory item the result applies to (format ``INV...``). Serialized as ``inventoryId``."""

    project_id: ProjectId | None = Field(default=None, alias="projectId")
    """The project the data belongs to (format ``PRO...``). Serialized as ``projectId``. ``None`` for records with no project association (tenant-global data)."""

    workflow_id: WorkflowId | None = Field(default=None, alias="workflowId")
    """The workflow ID (format ``WFL...``), or ``None`` when unavailable."""

    task_id: TaskId | None = Field(default=None, alias="taskId")
    """The task the result was measured on, if any (format ``TAS...``). Serialized as ``taskId``. """

    void: bool | None = Field(default=None)
    """Whether the record is voided. ``None`` when the record is not voided or the search index does not carry the flag."""


ReturnScope = Literal["task", "block", "none"]
