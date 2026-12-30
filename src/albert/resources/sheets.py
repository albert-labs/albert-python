from __future__ import annotations

import re
import warnings
from enum import Enum
from typing import Any, ForwardRef, Literal, NamedTuple, TypedDict, Union

import pandas as pd
from pydantic import Field, PrivateAttr, field_validator, model_validator, validate_call

from albert.core.base import BaseAlbertModel
from albert.core.shared.identifiers import (
    AttributeId,
    DataColumnId,
    InventoryId,
    ParameterGroupId,
    TaskId,
)
from albert.core.shared.models.base import BaseResource, BaseSessionResource, EntityLinkWithName
from albert.core.shared.models.patch import PatchDatum
from albert.core.utils import find_stack_level
from albert.exceptions import AlbertException, AlbertHTTPError, AlbertPartialError
from albert.resources.attributes import Attribute, ExpressionType, FormulaMetadata
from albert.resources.inventory import InventoryItem
from albert.utils.calculations import validate_calculation_expression

# Define forward references
Row = ForwardRef("Row")
Column = ForwardRef("Column")
Sheet = ForwardRef("Sheet")

CellAttributeValue = str | float | int | dict[str, Any] | list[Any] | None

# The worksheet row-creation schema caps one call at 24 rows (PostWSRows maxItems).
_MAX_ROWS_PER_CREATE_CALL = 24

# Column creation registers one Formula inventory item per column, serially,
# inside the worksheet service (postSheetColumns.js); the service's
# troubleshooting guide directs smaller sets per call to avoid timeouts.
_MAX_COLUMNS_PER_CREATE_CALL = 25

# The value-update schema allows up to 1000 entries per call (worksheet.yaml
# Values maxItems). Live verification showed 1000-entry updates succeed reliably
# with no throughput cliff, so we send full-size batches.
_MAX_CELLS_PER_VALUE_UPDATE = 1000

# Marks "no baseline supplied" separately from a None baseline (a cell that is
# genuinely new to the grid) so callers can hand in batch-resolved baselines.
_CURRENT_CELL_UNSET: Any = object()

# A sheet holds at most 10 distinct attributes (SHEET_ATTRIBUTE_LIMIT in the
# worksheet.yaml manageWorksheet description); a save that grows past it is refused.
_MAX_SHEET_ATTRIBUTES = 10

# Calculated property rows live in a row group with exactly this name.
_CALCULATED_PROPERTIES_GROUP = "Calculated Properties"

# What a formula needs on a sheet is found the way the worksheet finds it: bracketed
# attribute IDs, the ingredient_basis keyword, and a WHERE filter on Function. The
# expression is never evaluated or validated.
_FORMULA_ATTRIBUTE_REF = re.compile(r"\[([^\]]+)\]")
_FORMULA_READS_BASIS = re.compile(r"\bingredient_basis\b", re.IGNORECASE)
_FORMULA_WHERE_FUNCTION = re.compile(r"\bWHERE\b[^)]*\bFunction\b", re.IGNORECASE)
_FORMULA_FUNCTION_TAG = re.compile(r"\bfunction_tag\b")


def _formula_attribute_ids(expression: str) -> list[str]:
    """The attribute IDs an expression names in brackets, in order, without duplicates."""
    refs = (ref.strip() for ref in _FORMULA_ATTRIBUTE_REF.findall(expression))
    return list(dict.fromkeys(ref for ref in refs if ref))


def _formula_reads_function(expression: str) -> bool:
    """Whether an expression filters ingredients by their Function."""
    return bool(
        _FORMULA_WHERE_FUNCTION.search(expression) or _FORMULA_FUNCTION_TAG.search(expression)
    )


def _attributes_without_property_column(
    *, attribute_ids: list[str], columns: list[Column]
) -> list[str]:
    """The attributes in ``attribute_ids`` that have no property (RSL) column yet.

    Property columns live on the live sheet, not in the saved calculation list, so a
    re-run after a failed save would add the same column again without this check.
    """
    with_column = {
        c.attribute_id.upper() for c in columns if c.type == CellType.RSL and c.attribute_id
    }
    return [
        attribute_id for attribute_id in attribute_ids if attribute_id.upper() not in with_column
    ]


def _calculation_entry(*, attribute_id: str, name: str, row_id: str | None = None) -> dict:
    """A sheet calculation entry, in the shape the Manage Worksheet panel saves."""
    entry = {"id": attribute_id, "name": name, "label": name, "parentAttributeId": attribute_id}
    if row_id:
        entry["rowId"] = row_id
    return entry


def _attribute_label(attribute: Attribute) -> str:
    return attribute.full_name or attribute.reference_name or attribute.id


class _CalculationPlan(NamedTuple):
    """What adding one formula to a sheet changes."""

    ingredient_basis: FormulaMetadata | None
    """The ingredient basis to add: the requested one, or the one a calculated property reads."""

    calculated_property: FormulaMetadata | None
    """The calculated property to add."""

    attribute_ids: list[str]
    """Attributes the formulas reference that the sheet does not use yet."""

    needs_function_column: bool
    """Whether a formula filters ingredients by their Function."""


class CellChangeId(TypedDict):
    """Internal identifier (row ID and column ID) locating a cell in a change payload."""

    rowId: str
    colId: str


class CellChangePayload(TypedDict):
    """Internal payload describing the patch operations to apply to a single cell."""

    Id: CellChangeId
    data: list[PatchDatum]


class CellColor(str, Enum):
    """A background color that can be applied to Sheet cells.

    Each value is the RGB string the platform stores for the cell background.
    Used with [`recolor_cells`][albert.resources.sheets.Column.recolor_cells] and [`recolor_cells`][albert.resources.sheets.Row.recolor_cells] to
    highlight cells in a Sheet.

    !!! example
        ```python
        from albert.resources.sheets import CellColor
        column = sheet.get_column(column_name="Formulation A")
        column.recolor_cells(CellColor.GREEN)
        ```
    """

    WHITE = "RGB(255, 255, 255)"
    RED = "RGB(255, 161, 161)"
    GREEN = "RGB(130, 222, 198)"
    BLUE = "RGB(214, 233, 255)"
    YELLOW = "RGB(254, 240, 159)"
    ORANGE = "RGB(255, 227, 210)"
    PURPLE = "RGB(238, 215, 255)"


class CellType(str, Enum):
    """The kind of content a Cell, Column, or Row holds.

    Cells, Columns, and Rows all carry a type drawn from this enum, which
    determines how the platform interprets their contents. The values most
    relevant when building formulations are ``INVENTORY`` (an ingredient amount),
    ``TOTAL`` (a computed total row), ``FORMULA`` and ``FOR`` (formulation
    columns), ``LKP`` (a lookup that displays an inventory attribute), and
    ``BLANK`` (an empty cell). ``CALCULATED_PROPERTY`` marks a calculated property
    row and ``INGREDIENT_BASIS`` an ingredient basis column; the worksheet computes
    their values, so they are read-only (see
    [`update_cells`][albert.resources.sheets.Sheet.update_cells]); list them with
    [`get_calculations`][albert.resources.sheets.Sheet.get_calculations]. The remaining
    members correspond to specialized grid content such as tags, prices, tasks,
    results, and apps.
    """

    INVENTORY = "INV"
    APP = "APP"
    BLANK = "BLK"
    FORMULA = "Formula"
    TAG = "TAG"
    PRICE = "PRC"
    PDC = "PDC"
    BAT = "BAT"
    TOTAL = "TOT"
    TAS = "TAS"
    DEF = "DEF"
    LKP = "LKP"
    FOR = "FOR"
    EXTINV = "EXTINV"
    BTI = "BTI"
    PRM = "PRM"
    PRG = "PRG"
    RSL = "RSL"
    FNC = "FNC"
    WFL = "WFL"
    DAC = "DAC"
    INT = "INT"
    DAT = "DAT"
    NDR = "NDR"
    PIC = "PIC"
    CALCULATED_PROPERTY = "CPR"
    INGREDIENT_BASIS = "IBS"


def _grid_inventory_id(raw_id: Any, item_type: str) -> str | None:
    """The ``INV``-prefixed inventory ID of a grid column or cell, or None.

    Ingredient basis entries carry an attribute ID, not an inventory ID.
    """
    if not raw_id or item_type == CellType.INGREDIENT_BASIS:
        return None
    raw_id = str(raw_id)
    return raw_id if raw_id.startswith("INV") else f"INV{raw_id}"


class DesignType(str, Enum):
    """The section of a Sheet that a Design represents.

    A Sheet is organized into stacked sections, each backed by a Design
    ([`Design`][albert.resources.sheets.Design]). The type identifies which section:

    - ``PRODUCTS``: Product Design, where formulations are built.
    - ``PROCESS``: Process Design.
    - ``RESULTS``: Results, holding Property Tasks and their data.
    - ``APPS``: Apps, holding insights, reporting, and notes.
    """

    APPS = "apps"
    PRODUCTS = "products"
    RESULTS = "results"
    PROCESS = "process"
    # Additional legacy/tenant values observed in the wild:
    REAGENTS = "reagents"


class ColumnPosition(str, Enum):
    """Where to insert a new column relative to a reference column.

    Used by the ``add_*_column`` methods of [`Sheet`][albert.resources.sheets.Sheet] to place a new column
    ``LEFT_OF`` or ``RIGHT_OF`` an existing one.
    """

    LEFT_OF = "leftOf"
    RIGHT_OF = "rightOf"


class RowPosition(str, Enum):
    """Where to insert a new row relative to a reference row.

    Used by the row-adding methods of [`Sheet`][albert.resources.sheets.Sheet] (e.g. [`add_lookup_row`][albert.resources.sheets.Sheet.add_lookup_row],
    [`add_app_row`][albert.resources.sheets.Sheet.add_app_row]) to place a new row ``ABOVE`` or ``BELOW`` an existing one.
    """

    ABOVE = "above"
    BELOW = "below"


class Cell(BaseResource):
    """A single cell in a Sheet grid, at the intersection of a Column and a Row.

    A Cell is a live grid element: it carries the session and knows its position
    (via ``column_id``, ``row_id``, and ``design_id``) as well as its value,
    calculation, and formatting. Cells are typically read from a Sheet's grid or
    from [`cells`][albert.resources.sheets.Column.cells] / [`cells`][albert.resources.sheets.Row.cells], and written back with
    [`update_cells`][albert.resources.sheets.Sheet.update_cells]."""

    column_id: str = Field(alias="colId")
    """The ID of the Column this cell belongs to."""

    row_id: str = Field(alias="rowId")
    """The ID of the Row this cell belongs to."""

    row_label_name: str | None = Field(default=None, alias="lableName")
    """The display name of the row this cell is in."""

    value: str | dict | list = ""
    """The value of the cell. For an inventory cell this may be a dict rather than a plain string; see [`raw_value`][albert.resources.sheets.Cell.raw_value] for the underlying value.

    For **special parameters** in the Process Design grid (parameters whose value
    references an inventory item: equipment, consumables, raw materials), the
    linked-cell form is the lookup string ``"<DisplayID> || <ItemName>"`` (double
    pipe with spaces, INV prefix stripped), e.g. ``"B90948 || Copper Coupon"``.
    Writing a bare ``"INV..."`` id is accepted by the API but stored as unlinked
    plain text, so the UI shows the raw id instead of the linked item. On reads,
    a linked cell's value is a dict of the form ``{"id": "INVB90948", "name":
    "B90948 || Copper Coupon"}``.

    For **list-backed sheet columns** (the built-in Function column, type ``FNC``,
    and lookup columns tied to enum custom fields), set ``value`` to the list item
    id (``"LST..."``). Resolve allowed Function tags with
    [`get_all`][albert.collections.lists.ListsCollection.get_all] and
    ``list_type="inventoryFunction"``. A display name such as ``"Dry"`` is not a
    reference: the platform may store it as plain text or a list of strings
    without linking to a list item. That differs from a **calculation** on the same
    cell or row, where ``WHERE Function = "Dry"`` uses quoted names inside the
    expression string (see ``calculation`` and
    [`update_cells`][albert.resources.sheets.Sheet.update_cells])."""

    min_value: str | None = Field(default=None, alias="minValue")
    """The minimum allowed value for inventory cells. Optional."""

    max_value: str | None = Field(default=None, alias="maxValue")
    """The maximum allowed value for inventory cells. Optional."""

    type: CellType | str
    """The type of the cell. Allowed values are the same as for [`CellType`][albert.resources.sheets.CellType]."""

    row_type: CellType | str | None = Field(default=None)
    """The type of the row containing this cell. Usually one of ``INV`` (inventory row), ``TOT`` (total row), ``TAS`` (task row), ``TAG``, ``PRC``, ``PDC``, ``BAT``, or ``BLK``."""

    name: str | None = Field(default=None)
    """The name of the cell. Optional. Default is None."""

    calculation: str = ""
    """The formula backing the cell, if any (e.g. a total). Default is ``""``.

    Totals reference grid coordinates (``"=COL5ROW12+COL6ROW12"``). Calculated
    properties and ingredient bases use the ingredient expression language:
    ``wt%``, ``parts_mass``, ``Function``, and bracketed attributes such as
    ``[Solid %]``; aggregate with ``sum(expr)`` or
    ``sum(expr WHERE Function = "Core")`` (quoted values, ``OR`` between values
    of one key, never ``AND``). Use an ingredient basis when the value must be
    back-solved; a calculated property is read-only. The full rule set lives on
    [`update_cells`][albert.resources.sheets.Sheet.update_cells]. Malformed
    expressions raise ``ValueError`` before anything is saved."""

    design_id: str
    """The ID of the Design (Sheet section) this cell is in."""

    format: dict = Field(default_factory=dict, alias="cellFormat")
    """The cell formatting. Default is ``{}``. Keys are ``bgColor`` and ``fontColor``, with RGB string values such as ``"RGB(255, 255, 255)"``."""

    inventory_id: str | None = Field(default=None)

    @property
    def raw_value(self):
        if isinstance(self.value, str):
            return self.value
        else:
            return self.value["value"]

    @property
    def color(self):
        return self.format.get("bgColor", None)


class Component(BaseResource):
    """One ingredient and its amount within a formulation.

    A Component pairs an inventory item ([`InventoryItem`][albert.resources.inventory.InventoryItem])
    with the amount of it used in a formulation. Components are the input to
    [`add_formulation`][albert.resources.sheets.Sheet.add_formulation] and [`add_components_to_formulation`][albert.resources.sheets.Sheet.add_components_to_formulation],
    which place each ingredient's amount into the appropriate Cell of a
    formulation Column. Provide either ``inventory_item`` or ``inventory_id``;
    when ``inventory_item`` is given, ``inventory_id`` is populated from it
    automatically.

    !!! example
        ```python
        from albert.resources.sheets import Component
        component = Component(inventory_id="INVA9999999", amount=42.0)
        ```"""

    inventory_item: InventoryItem | None = Field(default=None)
    """The inventory item in the component. Optional when ``inventory_id`` is provided."""

    inventory_id: InventoryId | None = Field(default=None)
    """The inventory ID backing the component (format ``INV...``). Automatically populated from ``inventory_item`` when present; required when ``inventory_item`` is omitted."""

    amount: float
    """The amount of the inventory item in the formulation."""

    min_value: float | None = Field(default=None)
    """The minimum allowed amount for the component. Optional."""

    max_value: float | None = Field(default=None)
    """The maximum allowed amount for the component. Optional."""

    _cell: Cell = None  # read only property set on registrstion

    @model_validator(mode="after")
    def _ensure_inventory_reference(self: Component) -> Component:
        item = self.inventory_item
        if item is None and self.inventory_id is None:
            raise ValueError("Component requires either 'inventory_item' or 'inventory_id'.")
        if item is not None:
            if getattr(item, "id", None) is None:
                raise ValueError("Provided inventory_item must include an 'id'.")
            object.__setattr__(self, "inventory_id", item.id)
        return self

    @property
    def cell(self):
        return self._cell

    @property
    def inventory_item_id(self) -> InventoryId:
        if self.inventory_id:
            return self.inventory_id
        if self.inventory_item and getattr(self.inventory_item, "id", None):
            return self.inventory_item.id
        raise ValueError("Component is missing an inventory identifier.")


class FormulationSpec(BaseAlbertModel):
    """The specification for one formulation in a bulk build.

    Pairs a formulation's identity (name and/or linked inventory item) with the
    components to place in its column. Used as the input to
    [`add_formulations`][albert.resources.sheets.Sheet.add_formulations],
    which builds many formulations at once. At least one of ``name`` or
    ``inventory_id`` is required.

    !!! example
        ```python
        from albert.resources.sheets import Component, FormulationSpec
        spec = FormulationSpec(
            name="Formulation A",
            components=[Component(inventory_id="INVA9999999", amount=42.0)],
        )
        ```
    """

    name: str | None = None
    """The name of the formulation, used as the column header.

    Optional when ``inventory_id`` is given and matches an existing column; the
    column then keeps its current header and only its ingredients are updated.
    Required when the entry creates a new column.
    """

    inventory_id: InventoryId | None = Field(default=None)
    """The Formula inventory item backing this formulation (format ``INV...``).

    Optional. When provided with ``clear=True``, the existing column linked to
    this inventory item is rebuilt in place even if its header name has
    changed, and renamed to ``name`` when both are given and differ. The id
    must match a column on the sheet, or the call raises before changing
    anything: a given id means this exact item, and a newly added column always
    registers a new inventory item, so it can never satisfy a requested id.
    Cannot be used with ``clear=False``. When omitted, columns are matched by
    ``name`` instead.
    """

    components: list[Component]
    """The ingredients and their amounts to place in the formulation."""

    @model_validator(mode="after")
    def _ensure_identifier(self: FormulationSpec) -> FormulationSpec:
        if self.name is None and self.inventory_id is None:
            raise ValueError("FormulationSpec requires at least one of 'name' or 'inventory_id'.")
        return self


class DesignState(BaseResource):
    """The display state of a Design section within a Sheet."""

    collapsed: bool | None = False
    """Whether the Design section is collapsed in the Sheet view. Default is False."""


class RowConfig(BaseAlbertModel):
    """Configuration for an APP or location-type row."""

    option: str | None = Field(default=None)
    value: str | None = Field(default=None)


class RowGroup(BaseAlbertModel):
    """A named group of rows (a section) within a Design."""

    row_id: str = Field(alias="rowId")
    """The ID of the group's header row."""

    name: str | None = Field(default=None)
    """The name of the group, shown on its header row. Optional. Default is None."""

    child_row_ids: list[str] = Field(default_factory=list)
    """The IDs of the rows directly inside the group, in sheet order. A section nested
    inside this one is listed by its header row ID."""


class Design(BaseSessionResource):
    """One section of a Sheet, backing the grid for a single [`DesignType`][albert.resources.sheets.DesignType].

    A Sheet is made up of stacked sections (Product Design, Process Design,
    Results, and Apps) and each section is a Design. Designs are largely an
    internal detail: most work is done through the parent [`Sheet`][albert.resources.sheets.Sheet], which
    exposes its Designs as [`product_design`][albert.resources.sheets.Sheet.product_design],
    [`result_design`][albert.resources.sheets.Sheet.result_design], [`app_design`][albert.resources.sheets.Sheet.app_design], and
    [`process_design`][albert.resources.sheets.Sheet.process_design]. A Design is a live grid element that carries the
    session and lazily loads its rows, columns, and grid on first access.
    Methods
    -------
    group_rows(name, child_row_ids, ...) -> RowGroup
        Create a new row group (section) within this design.
    get_groups(refresh=False) -> list[RowGroup]
        Get all row groups in this design, including sections nested inside other
        sections.
    """

    state: DesignState | None = Field(default=None)
    """The display state of the design. Optional. Default is None."""

    id: str = Field(alias="albertId")
    """The Albert ID of the design."""

    design_type: DesignType | str = Field(alias="designType", union_mode="left_to_right")
    """The section of the Sheet this design backs. See [`DesignType`][albert.resources.sheets.DesignType]. Unknown legacy/tenant values parse as plain strings."""

    _grid: pd.DataFrame | None = PrivateAttr(default=None)
    _rows: list[Row] | None = PrivateAttr(default=None)
    _columns: list[Column] | None = PrivateAttr(default=None)
    _sheet: Union[Sheet, None] = PrivateAttr(default=None)  # noqa
    _leftmost_pinned_column: str | None = PrivateAttr(default=None)
    _groups_cache: list[RowGroup] | None = PrivateAttr(default=None)

    def _grid_to_cell_df(self, *, grid_response):
        items = grid_response.get("Items") or []
        if not items:
            return pd.DataFrame()

        records: list[dict[str, Cell]] = []
        index: list[str] = []
        for item in items:
            this_row_id = item["rowId"]
            this_index = item["rowUniqueId"]
            row_label = item.get("lableName") or item.get("name")
            row_type = item["type"]

            index.append(this_index)
            row_cells: dict[str, Cell] = {}

            for raw_cell in item["Values"]:
                c = raw_cell.copy()
                c["rowId"] = this_row_id
                c["design_id"] = self.id
                c["row_type"] = row_type
                c["lableName"] = row_label
                # Preserve inventory bounds when constructing the Cell
                min_value = raw_cell.get("minValue")
                max_value = raw_cell.get("maxValue")
                if min_value is not None:
                    c["minValue"] = min_value
                if max_value is not None:
                    c["maxValue"] = max_value
                inv = _grid_inventory_id(c.pop("id", None), c.get("type"))
                c["inventory_id"] = inv

                cell = Cell(**c)

                col_id = c["colId"]
                label = inv or c.get("name")
                row_cells[f"{col_id}#{label}"] = cell

            records.append(row_cells)

        # Determine the leftmost pinned column (last pinned col before first unpinned col).
        # Guard i > 0: if the very first formula is unpinned there are no pinned columns
        # and Formulas[i - 1] would wrap to the last element (Python negative index).
        for i, fmt in enumerate(grid_response.get("Formulas", [])):
            state = fmt.get("state", {})
            if state.get("pinned") is None:
                if i > 0:
                    prev = grid_response["Formulas"][i - 1]
                    self._leftmost_pinned_column = prev["colId"]
                break

        return pd.DataFrame.from_records(records, index=index)

    @property
    def sheet(self):
        return self._sheet

    @property
    def grid(self):
        if self._grid is None:
            self._grid = self._get_grid()
        return self._grid

    def _get_columns(self, *, grid_response: dict) -> list[Column]:
        """
        Normalizes inventory IDs (always prefixed "INV"; ingredient basis
        columns have none). A header cell without an ``id`` (for example the
        built-in "Inventory ID" column) gets no inventory ID.

        Parameters
        ----------
        grid_response : dict
            The JSON-decoded payload from GET /worksheet/.../grid.

        Returns
        -------
        list[Column]
        """
        items = grid_response.get("Items") or []
        if not items:
            return []

        formulas = grid_response.get("Formulas") or []
        formula_by_col: dict[str, dict[str, Any]] = {
            f["colId"]: f for f in formulas if isinstance(f, dict) and f.get("colId")
        }

        first = items[0]

        cols: list[Column] = []
        for v in first["Values"]:
            col_id = v.get("colId")
            if not col_id:
                continue

            raw_id = v.get("id")
            inv_id = _grid_inventory_id(raw_id, v.get("type"))
            attribute_id = str(raw_id) if raw_id and v.get("type") == CellType.RSL else None

            formula = formula_by_col.get(col_id) or {}
            state = formula.get("state") or {}

            display_name = v.get("name") or formula.get("name") or inv_id

            locked = state.get("locked")
            if locked is not None:
                locked = bool(locked)

            pinned = state.get("pinned") or None
            hidden = formula.get("hidden")
            if hidden is not None:
                hidden = bool(hidden)
            column_width = state.get("columnWidth") or None
            cols.append(
                Column(
                    colId=v["colId"],
                    name=display_name,
                    type=v["type"],
                    session=self.session,
                    sheet=self.sheet,
                    inventory_id=inv_id,
                    attribute_id=attribute_id,
                    hidden=hidden,
                    locked=locked,
                    pinned=pinned,
                    column_width=column_width,
                    cp_reference_values=formula.get("cpReferenceValues"),
                )
            )

        return cols

    def _get_rows(self, *, grid_response: dict) -> list[Row]:
        """
        Parse the /grid response into a list of Row models.

        Parameters
        ----------
        grid_response : dict
            The JSON-decoded payload from GET /worksheet/.../grid.

        Returns
        -------
        list[Row]
            One Row per item in `Items`
        """
        items = grid_response.get("Items") or []
        if not items:
            return []

        rows: list[Row] = []
        for v in items:
            raw_id = v.get("id")
            if raw_id and not str(raw_id).startswith("INV"):
                raw_id = f"INV{raw_id}"
            inv_id = raw_id

            row_label = v.get("lableName") or v.get("name")

            rows.append(
                Row(
                    rowId=v["rowId"],
                    type=v["type"],
                    session=self.session,
                    design=self,
                    sheet=self.sheet,
                    name=row_label,
                    manufacturer=v.get("manufacturer"),
                    inventory_id=inv_id,
                )
            )

        return rows

    def _get_grid(self):
        if self.design_type == DesignType.PROCESS:
            endpoint = f"/api/v3/designs/{self.id}/grid"
        else:
            design_type = (
                self.design_type.value
                if isinstance(self.design_type, DesignType)
                else str(self.design_type)
            )
            endpoint = f"/api/v3/worksheet/{self.id}/{design_type}/grid"
        response = self.session.get(endpoint)

        resp_json = response.json()
        self._columns = self._get_columns(grid_response=resp_json)
        self._rows = self._get_rows(grid_response=resp_json)
        return self._grid_to_cell_df(grid_response=resp_json)

    @property
    def columns(self) -> list[Column]:
        if not self._columns:
            # _get_grid() returns the grid without caching it; keep it so a
            # later grid access does not fetch the same state again.
            self._grid = self._get_grid()
        return self._columns

    @property
    def rows(self) -> list[Row]:
        if not self._rows:
            self._grid = self._get_grid()
        return self._rows

    def group_rows(
        self,
        *,
        name: str,
        child_row_ids: list[str],
        reference_id: str | None = None,
        position: str = "above",
    ) -> RowGroup:
        """Create a row group (section) within this design.

        This always creates a new section with its own header row. To add rows to an
        existing section, use
        [`add_inventory_rows`][albert.resources.sheets.Sheet.add_inventory_rows] with
        ``section_id``, or [`move_rows`][albert.resources.sheets.Sheet.move_rows]
        next to a row inside it.

        !!! example
            ```python
            design = sheet.product_design
            group = design.group_rows(name="Solvents", child_row_ids=["ROW2", "ROW3"])
            ```

        Parameters
        ----------
        name : str
            The name of the row group.
        child_row_ids : list[str]
            Row IDs to include in the group. Must contain at least one ID.
        reference_id : str, optional
            The reference row ID for insertion. Defaults to the first child row.
        position : str, optional
            Position relative to ``reference_id``. One of ``"above"`` or ``"below"``.
            Default is ``"above"``.

        Returns
        -------
        RowGroup
            The created row group.
        """
        if not child_row_ids:
            raise AlbertException("child_row_ids must include at least one row ID")

        seen: set[str] = set()
        ids = [x for x in child_row_ids if not (x in seen or seen.add(x))]

        if reference_id and reference_id in ids:
            ids = [reference_id] + [x for x in ids if x != reference_id]
        else:
            reference_id = ids[0]

        payload = {
            "name": name,
            "referenceId": reference_id,
            "position": position,
            "ChildRows": [{"rowId": rid} for rid in ids],
        }
        response = self.session.put(f"/api/v3/worksheet/{self.id}/designs/groups", json=payload)
        data = response.json()
        group = RowGroup(
            rowId=data.get("rowId", reference_id),
            name=data.get("name", name),
        )
        child_rows = data.get("ChildRows") or []
        group.child_row_ids = [r["rowId"] for r in child_rows if r.get("rowId")]
        if not group.child_row_ids:
            group.child_row_ids = ids

        existing = {g.row_id: g for g in (self._groups_cache or [])}
        existing[group.row_id] = group
        self._groups_cache = list(existing.values())
        self._rows = None
        return group

    def get_groups(self, *, refresh: bool = False) -> list[RowGroup]:
        """Get all row groups (sections, headers) in this design.

        Sections nested inside other sections are included. Groups come in sheet
        order, each before the sections nested inside it.

        !!! example
            ```python
            groups = sheet.product_design.get_groups()
            for group in groups:
                print(group.name, group.child_row_ids)
            ```

        Parameters
        ----------
        refresh : bool, optional
            When True, re-fetches the group list even if cached. Default is False.

        Returns
        -------
        list[RowGroup]
            The row groups in this design.
        """
        if self._groups_cache is not None and not refresh:
            return self._groups_cache

        try:
            response = self.session.get(f"/api/v3/worksheet/design/{self.id}/rows/sequence")
        except AlbertHTTPError:
            self._groups_cache = []
            return []

        seq = response.json()
        if not isinstance(seq, list):
            self._groups_cache = []
            return []

        groups = self._parse_row_groups(sequence=seq)

        # The row sequence does not carry group names; fill them in from the grid rows.
        if any(g.name is None for g in groups):
            name_by_row_id = {r.row_id: r.name for r in self.rows}
            for g in groups:
                if g.name is None:
                    g.name = name_by_row_id.get(g.row_id)

        self._groups_cache = groups
        return groups

    @staticmethod
    def _parse_row_groups(*, sequence: list) -> list[RowGroup]:
        """Every row group in a design's row sequence, nested groups included.

        Groups come in sheet order, each before the groups nested inside it. A
        group listed more than once (the sequence can repeat one after a grouping
        the sheet applied only in part) is kept at its first occurrence.
        """
        groups: list[RowGroup] = []
        seen: set[str] = set()

        def walk(items: list) -> None:
            for item in items:
                if not isinstance(item, dict):
                    continue
                rid = item.get("rowId") or item.get("id")
                child_dicts = (
                    item.get("children") or item.get("childRows") or item.get("ChildRows") or []
                )
                if not rid or not child_dicts or rid in seen:
                    continue
                seen.add(rid)
                child_ids = [
                    (c.get("rowId") or c.get("id"))
                    for c in child_dicts
                    if isinstance(c, dict) and (c.get("rowId") or c.get("id"))
                ]
                groups.append(RowGroup(rowId=rid, name=item.get("name"), child_row_ids=child_ids))
                walk(child_dicts)

        walk(sequence)
        return groups


class AppRowValue(BaseAlbertModel):
    """One computed value of an app row, for a single column.

    App rows compute one value per column of the sheet's Apps section
    (for example one cost estimate per formulation column). Each
    [`AppRowValue`][albert.resources.sheets.AppRowValue] pairs the computed
    ``value`` with the ``calculation`` that produced it.
    """

    column_id: str = Field(alias="colId")
    """The ID of the column the value belongs to."""

    id: str | None = Field(default=None)
    """The ID of the inventory item behind the column, when the column holds one (format ``INV...``). Optional. Default is None."""

    type: CellType | str | None = Field(default=None)
    """The type of the column. Optional. Default is None."""

    name: str | None = Field(default=None)
    """The display name of the column. Optional. Default is None."""

    value: str = ""
    """The value computed by the app for the column. Default is ``""``."""

    calculation: str = ""
    """The calculation that produced ``value``, as a serialized expression, when the
    value was computed from one. Pairs each computed value with the calculation behind
    it; an empty string means the value was not computed from a calculation. Default is ``""``."""


class AppRow(BaseAlbertModel):
    """An application (APP) row in a sheet's Apps section, with its computed values.

    Read app rows with
    [`get_app_rows`][albert.resources.sheets.Sheet.get_app_rows]; add one with
    [`add_app_row`][albert.resources.sheets.Sheet.add_app_row].
    """

    id: str | None = Field(default=None)
    """The ID of the application the row runs (format ``APP...``). Optional. Default is None."""

    row_id: str = Field(alias="rowId")
    """The ID of the row."""

    row_unique_id: str | None = Field(default=None, alias="rowUniqueId")
    """The unique ID of the row within the worksheet. Optional. Default is None."""

    type: CellType | str
    """The type of the row; ``APP`` for app rows."""

    name: str | None = Field(default=None)
    """The display name of the row. Optional. Default is None."""

    values: list[AppRowValue] = Field(default_factory=list, alias="Values")
    """The computed values of the row, one per column."""


class SheetFormulationRef(BaseAlbertModel):
    """A reference to a formulation in a sheet"""

    id: str = Field(description="The Albert ID of the inventory item that is the formulation")
    name: str | None = Field(default=None, description="The name of the formulation")
    hidden: bool = Field(description="Whether the formulation is hidden")


class SheetCalculation(BaseAlbertModel):
    """An ingredient basis or calculated property shown on a sheet.

    The formula itself lives on the attribute: its
    [`FormulaMetadata`][albert.resources.attributes.FormulaMetadata] entry with the same
    ``display_name`` holds the expression.
    """

    attribute_id: str = Field(alias="id")
    """The ID of the attribute that defines the formula (format ``ATR...``)."""

    name: str | None = Field(default=None)
    """The formula's display name. An ingredient basis column and a calculated property
    row on the sheet carry this name. Optional. Default is None."""


class SheetCalculations(BaseAlbertModel):
    """The ingredient bases, calculated properties and attributes a sheet uses.

    This is what the sheet's Manage Worksheet panel shows. Each ingredient basis adds a
    column under every formula column
    ([`INGREDIENT_BASIS`][albert.resources.sheets.CellType.INGREDIENT_BASIS]), and each
    calculated property adds a row in the Calculated Properties group
    ([`CALCULATED_PROPERTY`][albert.resources.sheets.CellType.CALCULATED_PROPERTY]). The
    worksheet computes their values when the sheet is open in Albert.

    Read them with [`get_calculations`][albert.resources.sheets.Sheet.get_calculations].
    """

    attributes: list[EntityLinkWithName] = Field(default_factory=list)
    """The attributes the sheet uses, by ID and name. A sheet can use at most 10."""

    ingredient_bases: list[SheetCalculation] = Field(default_factory=list, alias="ingredientBasis")
    """The ingredient bases on the sheet."""

    calculated_properties: list[SheetCalculation] = Field(
        default_factory=list, alias="calculatedProperty"
    )
    """The calculated properties on the sheet."""


class Sheet(BaseSessionResource):  # noqa:F811
    """An interactive grid within a Worksheet where formulations are built.

    A Sheet is one grid inside a Worksheet ([`Worksheet`][albert.resources.worksheets.Worksheet]).
    It is organized into stacked sections, each a [`Design`][albert.resources.sheets.Design]: Product Design
    (where formulations are built), Process Design, Results (Property Tasks and
    their data), and Apps (insights and notes). Access those sections through
    [`product_design`][albert.resources.sheets.Sheet.product_design], [`process_design`][albert.resources.sheets.Sheet.process_design], [`result_design`][albert.resources.sheets.Sheet.result_design], and
    [`app_design`][albert.resources.sheets.Sheet.app_design].

    A Sheet Column can be a formulation (the most common case for the SDK), a
    lookup column that displays an inventory attribute, or an ingredient name.
    Rows typically represent ingredients (inventory items) and their amounts.
    Adding a formulation to a Sheet is what registers a Formula inventory item.

    The Sheet is a live grid element that carries the session; its cells, columns,
    and rows are themselves interactive. Retrieve a Sheet from a Worksheet's
    [`sheets`][albert.resources.worksheets.Worksheet.sheets], then edit it in place
    with the methods below.

    !!! example
        ```python
        from albert import Albert
        client = Albert()
        worksheet = client.worksheets.get_by_project_id(project_id="PROA9999999")
        sheet = worksheet.sheets[0]
        print(sheet.grid)
        ```
    Methods
    -------
    rename(new_name) -> Sheet
        Rename the sheet.
    add_formulation(formulation_name, components, ...) -> Column
        Build a formulation column from a list of components (registers a Formula).
    add_formulations(formulations) -> list[Column]
        Build multiple formulations in one call, sharing ingredient rows.
    add_components_to_formulation(components, ...) -> Column
        Add components to an existing formulation column.
    add_formulation_columns(formulation_names, ...) -> list[Column]
        Add one or more empty formulation columns.
    add_inventory_row(inventory_id, ...) -> Row
        Add an ingredient (inventory) row, optionally into a section.
    add_inventory_rows(inventory_ids, ...) -> list[Row]
        Add multiple ingredient (inventory) rows in one call, optionally into a section.
    add_blank_row(row_name, ...) -> Row
        Add a blank row.
    add_blank_rows(row_names, ...) -> list[Row]
        Add multiple blank rows in one call.
    add_lookup_row(name, ...) -> Row
        Add a lookup row.
    add_app_row(app_id, name, ...) -> Row
        Add an application row.
    get_app_rows() -> list[AppRow]
        Get the app rows of the Apps section, with their computed values.
    get_calculations() -> SheetCalculations
        Get the ingredient bases and calculated properties on the sheet (Manage Worksheet).
    add_calculation(attribute_id, display_name) -> SheetCalculations
        Add an ingredient basis or calculated property to the sheet.
    remove_calculation(attribute_id, display_name) -> SheetCalculations
        Remove an ingredient basis or calculated property from the sheet.
    add_parameter_group_row(parameter_group_id, ...) -> Row
        Add a parameter group (PRG) row to Process Design.
    add_task_row(task_id, ...) -> Row
        Link a task into the Results section as a task (TAS) row.
    add_blank_column(name, ...) -> Column
        Add a blank column.
    add_columns(names, ...) -> list[Column]
        Add multiple columns of one type in one call.
    add_lookup_column(name, ...) -> Column
        Add a lookup column.
    add_function_column(name, ...) -> Column
        Add a function column.
    add_property_column(name, attribute_id, ...) -> Column
        Add a property/result column.
    get_column(...) -> Column
        Retrieve a column by column ID, inventory ID, or name.
    update_cells(cells) -> tuple[list[Cell], list[Cell]]
        Write changed cells back to the sheet.
    pin_columns(col_ids, side) -> None
        Pin columns to the left or right edge.
    unpin_columns(col_ids) -> None
        Unpin columns.
    lock_column(...) -> Column
        Lock or unlock a column.
    lock_columns(column_ids, locked=True) -> None
        Lock or unlock multiple columns in one call.
    rename_columns(columns) -> None
        Rename multiple columns in one call.
    hide_column(col_id) -> None
        Hide a column.
    hide_columns(column_ids) -> None
        Hide multiple columns in one call.
    show_column(col_id) -> None
        Show a hidden column.
    show_columns(column_ids) -> None
        Show multiple hidden columns in one call.
    set_columns_width(col_ids, width) -> None
        Set the display width of columns.
    reorder_columns(column_ids) -> None
        Reorder all columns left to right by column ID.
    delete_column(column_id) -> None
        Delete a column.
    delete_columns(column_ids) -> None
        Delete multiple columns in one call.
    delete_row(row_id, design_id) -> None
        Delete a row.
    delete_rows(row_ids, design_id) -> None
        Delete multiple rows from a Design section in one call.
    move_rows(row_ids, reference_id, design_id, ...) -> None
        Move (reorder) rows within a Design section, above or below a reference row.
    """

    id: str = Field(alias="albertId")
    """The Albert ID of the sheet."""

    name: str
    """The name of the sheet."""

    formulations: list[SheetFormulationRef] = Field(default_factory=list, alias="Formulas")
    """References to the formulations present on the sheet."""

    hidden: bool
    """Whether the sheet is hidden."""

    is_column_right: bool | None = Field(default=None, alias="isColumnRight")
    """When True, copied columns are placed to the right of the source column; when False, to the left."""

    col_size_mode: str | None = Field(default=None, alias="colSizeMode")
    """Column width sizing mode. Allowed values are ``"minimum"`` and ``"fitToColumn"``. ``None`` resets to the default grid width."""

    _app_design: Design = PrivateAttr(default=None)
    _product_design: Design = PrivateAttr(default=None)
    _result_design: Design = PrivateAttr(default=None)
    _process_design: Design = PrivateAttr(default=None)
    designs: list[Design] = Field(alias="Designs")
    """The Designs (sections) of the sheet."""

    project_id: str = Field(alias="projectId")
    """The ID of the Project the sheet belongs to (format ``PRO...``)."""

    _grid: pd.DataFrame = PrivateAttr(default=None)
    _leftmost_pinned_column: str | None = PrivateAttr(default=None)

    @model_validator(mode="after")
    def set_session(self):
        if self.session is not None:
            for d in self.designs:
                d._session = self.session
        return self

    @property
    def app_design(self):
        return self._app_design

    @property
    def product_design(self):
        return self._product_design

    @property
    def result_design(self):
        return self._result_design

    @property
    def process_design(self):
        return self._process_design

    @model_validator(mode="after")
    def set_sheet_fields(self: Sheet) -> Sheet:
        for _idx, d in enumerate(self.designs):  # Instead of creating a new list
            d._sheet = self  # Set the reference to the sheet
            if d.design_type == DesignType.APPS:
                self._app_design = d
            elif d.design_type == DesignType.PRODUCTS:
                self._product_design = d
            elif d.design_type == DesignType.RESULTS:
                self._result_design = d
            elif d.design_type == DesignType.PROCESS:
                self._process_design = d
        return self

    @property
    def grid(self):
        if self._grid is None:
            design_order = [
                self.product_design,
                self.result_design,
                self.app_design,
                self.process_design,
            ]
            frames = [design.grid for design in design_order if design is not None]
            self._grid = pd.concat(frames) if frames else pd.DataFrame()
        return self._grid

    @grid.setter
    def grid(self, value: pd.DataFrame | None):
        if value is None:
            # I am sure I could do this better.
            self._grid = value
            self._leftmost_pinned_column = None
            for design in self.designs:
                design._grid = None  # Assuming Design has a grid property
                design._rows = None
                design._columns = None
                design._groups_cache = None
        else:
            raise NotImplementedError("grid is a read-only property")

    @property
    def leftmost_pinned_column(self):
        """The leftmost pinned column in the sheet"""
        if self._leftmost_pinned_column is None:
            # Loading the product design grid populates its _leftmost_pinned_column
            # as a side effect. Pinned columns are sheet-wide, so the product design
            # (where formulation columns live) is the natural source.
            _ = self.product_design.grid
            self._leftmost_pinned_column = self.product_design._leftmost_pinned_column

        return self._leftmost_pinned_column

    @property
    def columns(self) -> list[Column]:
        """The columns of a given sheet"""
        return self.product_design.columns

    @property
    def rows(self) -> list[Row]:
        """The rows of a given sheet"""
        rows = []
        for d in self.designs:
            rows.extend(d.rows)
        return rows

    def _design_lookup(self) -> dict[DesignType, Design]:
        mapping = {
            DesignType.APPS: self.app_design,
            DesignType.PRODUCTS: self.product_design,
            DesignType.RESULTS: self.result_design,
            DesignType.PROCESS: self.process_design,
        }
        return {
            design_type: design for design_type, design in mapping.items() if design is not None
        }

    def _resolve_design(self, design_type: DesignType) -> Design:
        lookup = self._design_lookup()
        if design_type not in lookup:
            raise AlbertException(f"No design found for type '{design_type.value}'")
        return lookup[design_type]

    def _get_design_id(self, *, design: DesignType):
        return self._resolve_design(design).id

    def _get_design(self, *, design: DesignType):
        return self._resolve_design(design)

    def rename(self, *, new_name: str):
        """Rename this sheet.

        !!! example
            ```python
            sheet.rename(new_name="Final trial")
            ```

        Parameters
        ----------
        new_name : str
            The new name for the sheet.

        Returns
        -------
        Sheet
            This sheet, with its name updated.
        """
        endpoint = f"/api/v3/worksheet/sheet/{self.id}"

        payload = [{"attribute": "name", "operation": "update", "newValue": new_name}]

        self.session.patch(endpoint, json=payload)

        self.name = new_name
        return self

    def _reformat_formulation_addition_payload(self, *, response_json: dict) -> dict:
        new_dicts = []
        for item in response_json:
            this_dict = {
                "colId": item["Formulas"][0]["colId"],
                "Formulas": [
                    {
                        "formulaId": item["Formulas"][0]["formulaId"],
                        "name": item["name"],
                    }
                ],
                "name": item["name"],
                "type": item["type"],
                "session": self.session,
                "sheet": self,
                "inventory_id": item.get("id") or item["Formulas"][0]["formulaId"],
            }
            new_dicts.append(this_dict)
        return new_dicts

    def _write_cells_or_raise(self, *, cells: list[Cell]) -> None:
        """Write ``cells`` without a reload, raising when any of them is not written."""
        _, failed = self.update_cells(cells=cells, refresh=False)
        if failed:
            self.grid = None
            raise AlbertPartialError(
                f"{len(failed)} cell(s) could not be written to sheet {self.id}.",
                failed_items=[{"rowId": c.row_id, "colId": c.column_id} for c in failed],
            )

    def _clear_formulation_from_column(self, *, column: Column) -> list[Cell]:
        """Blank the column's Product Design ingredient cells and return their prior state.

        Calculated property rows and cells in other sheet designs (such as Apps)
        are left alone.
        """
        product_design_id = self.product_design.id
        original_cells = [
            cell
            for cell in column.cells
            if isinstance(cell, Cell)
            and cell.design_id == product_design_id
            and cell.type == CellType.INVENTORY
            and cell.row_type not in (CellType.TOTAL, CellType.CALCULATED_PROPERTY)
        ]
        cleared_cells = [
            cell.model_copy(update={"value": "", "calculation": ""}) for cell in original_cells
        ]
        # Clearing a value deletes the whole cell record platform-side, bounds
        # included, which the in-memory cache does not model. Refresh instead of
        # folding so the rewrite that follows re-sends bounds and values.
        self.update_cells(cells=cleared_cells)
        return original_cells

    def add_formulation(
        self,
        *,
        formulation_name: str,
        components: list[Component],
        inventory_id: InventoryId | None = None,
        enforce_order: bool = False,
        clear: bool = True,
    ) -> Column:
        """Build a formulation on this sheet from a list of components.

        This is the primary way to create a formulation. Each component
        ([`Component`][albert.resources.sheets.Component]) contributes an ingredient and its amount, which are
        written into a formulation column. Adding rows for any new ingredients and
        maintaining the column's Total cell are handled automatically. Building a
        formulation this way is what registers a Formula inventory item
        ([`InventoryItem`][albert.resources.inventory.InventoryItem]).

        If a column named ``formulation_name`` already exists and ``clear`` is True,
        that column is emptied and reused; otherwise a new formulation column is added.
        When a new ingredient row is added, unlocked formula columns have their Total
        formula extended to include that row. Locked formula columns are left unchanged.

        To build many formulations at once, use
        [`add_formulations`][albert.resources.sheets.Sheet.add_formulations], which is
        substantially faster for bulk loads.

        !!! warning "Concurrent use"
            Do not run this method concurrently with other writes to the same
            sheet, whether from threads, processes, or separate machines. The
            platform coordinates each sheet's structure through shared records
            that reject simultaneous updates, so concurrent writers to one
            sheet can fail partway, sometimes with errors that incorrectly
            report duplicate names. Concurrent use across different sheets is
            safe, because each sheet is processed independently. To load many
            formulations, prefer one
            [`add_formulations`][albert.resources.sheets.Sheet.add_formulations]
            call over many concurrent ``add_formulation`` calls.

        !!! example
            ```python
            from albert import Albert
            from albert.resources.sheets import Component
            client = Albert()
            worksheet = client.worksheets.get_by_project_id(project_id="PROA9999999")
            sheet = worksheet.sheets[0]
            column = sheet.add_formulation(
                formulation_name="Formulation A",
                components=[
                    Component(inventory_id="INVA9999999", amount=80.0),
                    Component(inventory_id="INVA9999998", amount=20.0),
                ],
            )
            ```

        Parameters
        ----------
        formulation_name : str
            The name of the formulation, used as the column header.
        components : list[Component]
            The ingredients and their amounts to place in the formulation.
        inventory_id : InventoryId, optional
            The inventory ID of an existing formulation column to target
            (format ``INV...``). Used to disambiguate when reusing a column.
        enforce_order : bool, optional
            When True, ingredient rows are arranged to match the order of
            ``components``, adding rows as needed. Default is False.
        clear : bool, optional
            When True, an existing column with the same name is cleared and reused
            rather than adding a duplicate. Default is True.

        Returns
        -------
        Column
            The formulation column that was created or updated.

        Raises
        ------
        AlbertPartialError
            If some ingredient amounts or Total cells could not be written. When
            ingredient amounts fail, a reused column is restored to its previous
            contents; read the sheet again and retry.
        """

        self.grid = None  # plan from the latest sheet state
        ingredient_cells: list[Cell] = []
        cleared_cells: list[Cell] = []
        existing_formulation_names = [x.name for x in self.columns]
        if clear and formulation_name in existing_formulation_names:
            # get the existing column and clear it out to put the new formulation in
            col = self.get_column(column_name=formulation_name, inventory_id=inventory_id)
            cleared_cells = self._clear_formulation_from_column(column=col)
        else:
            col = self.add_formulation_columns(formulation_names=[formulation_name])[0]
        column_id = col.column_id

        product_rows = list(self.product_design.rows)
        initial_row_ids = {row.row_id for row in product_rows}

        # Row placement is planned up front, then missing rows are created in as
        # few calls as possible instead of one call per row.
        if enforce_order:
            assignments, runs, virtual_order = self._plan_ordered_component_rows(
                formulations_components=[components], product_rows=product_rows
            )
            product_rows, resolved_rows = self._create_planned_rows(
                runs=runs, product_rows=product_rows, virtual_order=virtual_order
            )
            component_row_ids = [resolved_rows[key].row_id for key in assignments[0]]
        else:
            rows_by_inventory_id = self._ensure_rows_for_components(
                formulations_components=[components], product_rows=product_rows
            )
            component_row_ids = self._assign_component_rows(
                components=components, rows_by_inventory_id=rows_by_inventory_id
            )

        for component, row_id in zip(components, component_row_ids, strict=True):
            ingredient_cells.append(
                self._build_component_cell(
                    column=col,
                    component=component,
                    row_id=row_id,
                    name=formulation_name,
                )
            )

        new_row_ids = [row.row_id for row in product_rows if row.row_id not in initial_row_ids]
        total_cells = self._build_formulation_total_cells(
            columns_components=[(col, components)],
            product_rows=product_rows,
            rewrite_other_columns=bool(new_row_ids),
        )
        column = self.get_column(column_id=column_id)

        # Send ingredient cells first, then Total cells in a separate call.
        if ingredient_cells:
            try:
                self._write_cells_or_raise(cells=ingredient_cells)
            except AlbertException:
                # A failed write must not leave the cleared column blank.
                if cleared_cells:
                    self.update_cells(cells=cleared_cells, refresh=False)
                self.grid = None
                raise

        if total_cells:
            self._write_cells_or_raise(cells=total_cells)

        # Reads after the call load the latest state, and the next write plans
        # from it too.
        self.grid = None
        return column

    @validate_call
    def add_formulations(
        self,
        *,
        formulations: list[FormulationSpec],
        enforce_order: bool = False,
        clear: bool = True,
    ) -> list[Column]:
        """Build multiple formulations on this sheet in one operation.

        Each entry builds a formulation column from its components, exactly like
        [`add_formulation`][albert.resources.sheets.Sheet.add_formulation], but
        substantially faster when adding many formulations: ingredient rows are
        shared across all formulations in the list and created only for inventory
        items not already on the sheet, and unlocked formula columns have their
        Total formulas extended to cover new rows once at the end rather than
        after every formulation.

        With ``clear=True`` (the default), an entry whose name matches an
        existing column on this sheet updates that column in place: the column
        is emptied and rebuilt from the entry's components, and no new column is
        added. An entry that sets ``inventory_id`` instead matches the column
        linked to that inventory item, even when its header name has changed,
        and the column is renamed to the entry's ``name`` when both are given
        and differ. An entry with only ``inventory_id`` (no name) updates just
        the matched column's ingredients and keeps its header. An entry whose
        ``inventory_id`` matches no column fails before anything is changed: a
        given id means this exact item, and a newly added column always
        registers a new inventory item, so it can never satisfy a requested id.
        Entries in one call must not repeat an ``inventory_id`` or a ``name``,
        and an id linked to more than one column raises, since neither could
        resolve to a single column. Re-running a call after a failure is
        therefore safe. Renames are applied only after the matched columns'
        contents are in place, so a failed rename leaves the ingredients
        written with a stale header, and re-running the same call finishes the
        rename because entries match by inventory item rather than header.
        With ``clear=False``, a new column is added for every entry and
        existing columns are left untouched; ``inventory_id`` cannot be used in
        that mode. Duplicate names can then be rejected by the platform, so
        keep names unique within the list and within the sheet.
        The platform recommends at most 100 columns per sheet for performance;
        the limit is not enforced.

        Building a formulation this way is what registers a Formula inventory
        item ([`InventoryItem`][albert.resources.inventory.InventoryItem]).

        !!! warning "Concurrent use"
            Do not run this method concurrently with other writes to the same
            sheet, whether from threads, processes, or separate machines. The
            platform coordinates each sheet's structure through shared records
            that reject simultaneous updates, so concurrent writers to one
            sheet can fail partway, sometimes with errors that incorrectly
            report duplicate names. Concurrent use across different sheets is
            safe, because each sheet is processed independently. One call with
            many formulations is the fastest and safest way to load a sheet;
            never split a bulk load across concurrent calls to the same sheet.

        !!! example
            ```python
            from albert.resources.sheets import Component, FormulationSpec
            columns = sheet.add_formulations(
                formulations=[
                    FormulationSpec(
                        name="Formulation A",
                        components=[
                            Component(inventory_id="INVA9999999", amount=80.0),
                            Component(inventory_id="INVA9999998", amount=20.0),
                        ],
                    ),
                    FormulationSpec(
                        name="Formulation B",
                        components=[
                            Component(inventory_id="INVA9999999", amount=60.0),
                            Component(inventory_id="INVA9999997", amount=40.0),
                        ],
                    ),
                ]
            )
            ```

        Parameters
        ----------
        formulations : list[FormulationSpec]
            The formulations to build, each pairing a column name with its
            components.
        enforce_order : bool, optional
            When True, each formulation's ingredient rows follow its component
            order on the sheet: existing rows are reused where their position
            allows, and new rows (including duplicates of an ingredient already
            on the sheet) are added where it does not, matching
            [`add_formulation`][albert.resources.sheets.Sheet.add_formulation]
            with ``enforce_order=True``. When False (default), existing rows are
            shared and new rows are created in first-referenced order, keeping
            the sheet compact.
        clear : bool, optional
            When True (default), an entry whose name matches an existing column
            empties and rebuilds that column rather than adding a new one,
            matching
            [`add_formulation`][albert.resources.sheets.Sheet.add_formulation]
            with ``clear=True``. Entries that set ``inventory_id`` match by the
            column's linked inventory item instead of the name. When False, a
            new column is added for every entry; ``inventory_id`` cannot be
            used and raises.

        Returns
        -------
        list[Column]
            The formulation columns created or updated, in the order requested.

        Raises
        ------
        AlbertPartialError
            If some ingredient amounts or Total cells could not be written. When
            ingredient amounts fail, reused columns are restored to their previous
            contents; read the sheet again and retry.
        """
        if not formulations:
            return []

        if not clear and any(spec.inventory_id is not None for spec in formulations):
            raise ValueError(
                "inventory_id matching requires clear=True: with clear=False every "
                "entry adds a new column, and a new column always registers a new "
                "Formula inventory item, so it can never carry the requested id."
            )

        if clear:
            ids = [spec.inventory_id for spec in formulations if spec.inventory_id is not None]
            names = [spec.name for spec in formulations if spec.name is not None]
            problems: list[str] = []
            if duplicate_ids := sorted({x for x in ids if ids.count(x) > 1}):
                problems.append(f"duplicate inventory_id values: {', '.join(duplicate_ids)}")
            if duplicate_names := sorted({x for x in names if names.count(x) > 1}):
                problems.append(f"duplicate names: {', '.join(duplicate_names)}")
            if problems:
                raise ValueError(
                    "Duplicate entries in one add_formulations call: "
                    + "; ".join(problems)
                    + ". Two entries sharing an inventory_id or a name would resolve "
                    "to the same column."
                )

        self.grid = None  # plan from the latest sheet state

        # Resolve entries against existing columns first so a rejected column
        # addition cannot leave previously cleared columns empty. Entries with
        # an inventory_id match on the column's linked inventory item (identity);
        # entries without one match on the header name.
        existing_by_name: dict[str, Column] = {}
        existing_by_inventory: dict[str, list[Column]] = {}
        if clear:
            for column in self.columns:
                if column.name is not None:
                    existing_by_name.setdefault(column.name, column)
                # Only formulation columns are matchable by inventory_id. Other
                # columns (lookups, the built-in "Inventory ID" column) may carry
                # an inventory ID but can never hold a formulation.
                if column.inventory_id is not None and column.type == CellType.INVENTORY:
                    existing_by_inventory.setdefault(column.inventory_id, []).append(column)

        resolved: list[Column | None] = []
        names_to_create: list[str] = []
        missing: list[str] = []
        for spec in formulations:
            if spec.inventory_id is not None:
                # An inventory_id means "this exact item": the entry updates the
                # column linked to it or fails. A new column always registers a
                # new Formula item, so it can never carry a requested id.
                matches = existing_by_inventory.get(spec.inventory_id, [])
                if len(matches) > 1:
                    raise ValueError(
                        f"Ambiguous inventory_id {spec.inventory_id}: columns "
                        f"{', '.join(col.column_id for col in matches)} are all linked "
                        "to that inventory item. Matching by inventory_id requires "
                        "exactly one linked column on the sheet."
                    )
                if not matches:
                    # Collect all misses and fail before anything is created or
                    # cleared.
                    missing.append(spec.inventory_id)
                else:
                    resolved.append(matches[0])
            else:
                existing = existing_by_name.get(spec.name)
                if existing is None:
                    resolved.append(None)
                    names_to_create.append(spec.name)
                else:
                    resolved.append(existing)
        if missing:
            raise ValueError(
                "No existing column matches inventory_id "
                f"{', '.join(missing)}. An entry with an inventory_id can only update "
                "the column linked to that inventory item; remove the inventory_id "
                "to create a new column."
            )

        # A name-only entry and an id-only entry can resolve to the same column
        # even when names and ids are each unique within the list; rebuilding
        # that column twice would mix the two entries' components.
        seen: dict[str, int] = {}
        for position, col in enumerate(resolved):
            if col is None:
                continue  # a new column, created below
            if col.column_id in seen:
                raise ValueError(
                    f"Entries {seen[col.column_id]} and {position} both resolve to column "
                    f"{col.column_id}; each column can be built by only one entry per call."
                )
            seen[col.column_id] = position

        created = self.add_formulation_columns(formulation_names=names_to_create)
        created_iter = iter(created)
        target_columns = [col if col is not None else next(created_iter) for col in resolved]

        # Identity-matched columns take the entry's name when they differ, so
        # re-running the same call converges to the requested state. Renamed
        # last: the write path plans from the pre-rename state.
        renames = [
            (col, spec)
            for col, spec in zip(resolved, formulations, strict=True)
            if col is not None
            and spec.inventory_id is not None
            and spec.name is not None
            and col.name != spec.name
        ]

        cleared_cells: list[Cell] = []
        for col in resolved:
            if col is not None:
                cleared_cells.extend(self._clear_formulation_from_column(column=col))

        product_rows = list(self.product_design.rows)
        initial_row_ids = {row.row_id for row in product_rows}

        if enforce_order:
            assignments, runs, virtual_order = self._plan_ordered_component_rows(
                formulations_components=[spec.components for spec in formulations],
                product_rows=product_rows,
            )
            product_rows, resolved_rows = self._create_planned_rows(
                runs=runs, product_rows=product_rows, virtual_order=virtual_order
            )
            row_ids_per_formulation = [
                [resolved_rows[key].row_id for key in assignment] for assignment in assignments
            ]
        else:
            rows_by_inventory_id = self._ensure_rows_for_components(
                formulations_components=[spec.components for spec in formulations],
                product_rows=product_rows,
            )
            row_ids_per_formulation = [
                self._assign_component_rows(
                    components=spec.components, rows_by_inventory_id=rows_by_inventory_id
                )
                for spec in formulations
            ]
        new_row_ids = [row.row_id for row in product_rows if row.row_id not in initial_row_ids]

        ingredient_cells: list[Cell] = []
        for col, spec, row_ids in zip(
            target_columns, formulations, row_ids_per_formulation, strict=True
        ):
            for component, row_id in zip(spec.components, row_ids, strict=True):
                ingredient_cells.append(
                    self._build_component_cell(
                        column=col,
                        component=component,
                        row_id=row_id,
                        name=spec.name,
                    )
                )

        total_cells = self._build_formulation_total_cells(
            columns_components=[
                (col, spec.components)
                for col, spec in zip(target_columns, formulations, strict=True)
            ],
            product_rows=product_rows,
            rewrite_other_columns=bool(new_row_ids),
        )
        columns = [self.get_column(column_id=col.column_id) for col in target_columns]

        # Send ingredient cells first, then Total cells in a separate call.
        if ingredient_cells:
            try:
                self._write_cells_or_raise(cells=ingredient_cells)
            except AlbertException:
                # A failed write must not leave the cleared columns blank.
                if cleared_cells:
                    self.update_cells(cells=cleared_cells, refresh=False)
                self.grid = None
                raise

        if total_cells:
            self._write_cells_or_raise(cells=total_cells)

        if renames:
            self.rename_columns(
                columns=[col.model_copy(update={"name": spec.name}) for col, spec in renames]
            )
            # The write path may have reloaded the grid, so the objects in
            # `columns` are not necessarily the ones matched during resolution.
            new_names = {col.column_id: spec.name for col, spec in renames}
            for col in columns:
                if col.column_id in new_names:
                    col.name = new_names[col.column_id]

        # Reads after the call load the latest state, and the next write plans
        # from it too.
        self.grid = None
        return columns

    @validate_call
    def add_components_to_formulation(
        self,
        *,
        formulation_name: str | None = None,
        column_id: str | None = None,
        inventory_id: InventoryId | None = None,
        components: list[Component],
        enforce_order: bool = False,
    ) -> Column:
        """Add components to an existing formulation column without clearing other cells.

        Exactly one of ``column_id``, ``inventory_id``, or ``formulation_name`` must be provided.

        !!! example
            ```python
            from albert.resources.sheets import Component
            column = sheet.add_components_to_formulation(
                formulation_name="Formulation A",
                components=[Component(inventory_id="INVA9999997", amount=5.0)],
            )
            ```

        Parameters
        ----------
        formulation_name : str, optional
            The name of the formulation column.
        column_id : str, optional
            The column ID of the formulation column.
        inventory_id : str, optional
            The inventory ID of the formulation column.
        components : list[Component]
            The components to append.
        enforce_order : bool, optional
            When True, rows are inserted in the order of ``components``. Default is False.

        Returns
        -------
        Column
            The updated formulation column.

        Raises
        ------
        AlbertPartialError
            If some component amounts could not be written. The column may be
            incomplete; read the sheet again and retry.
        """
        self.grid = None  # plan from the latest sheet state
        col = self.get_column(
            column_id=column_id, inventory_id=inventory_id, column_name=formulation_name
        )
        col_id = col.column_id

        product_rows = list(self.product_design.rows)
        all_cells: list[Cell] = []
        # Row placement is planned up front, then missing rows are created in as
        # few calls as possible instead of one call per row.
        if enforce_order:
            assignments, runs, virtual_order = self._plan_ordered_component_rows(
                formulations_components=[components], product_rows=product_rows
            )
            product_rows, resolved_rows = self._create_planned_rows(
                runs=runs, product_rows=product_rows, virtual_order=virtual_order
            )
            component_row_ids = [resolved_rows[key].row_id for key in assignments[0]]
        else:
            rows_by_inventory_id = self._ensure_rows_for_components(
                formulations_components=[components], product_rows=product_rows
            )
            component_row_ids = self._assign_component_rows(
                components=components, rows_by_inventory_id=rows_by_inventory_id
            )

        for component, row_id in zip(components, component_row_ids, strict=True):
            all_cells.append(
                self._build_component_cell(
                    column=col,
                    component=component,
                    row_id=row_id,
                    name=col.name or formulation_name or "",
                )
            )

        column = self.get_column(column_id=col_id)
        self._write_cells_or_raise(cells=all_cells)
        self.grid = None
        return column

    @staticmethod
    def _plan_missing_inventory_rows(
        *, formulations_components: list[list[Component]], product_rows: list[Row]
    ) -> list[str]:
        """Inventory IDs that need new rows, with one entry per extra row required.

        Rows are shared across formulations, so the number of rows an ID needs is
        the most rows any single formulation uses it for (duplicates within one
        formulation each need their own row) minus the rows already on the sheet.
        """
        available: dict[str, int] = {}
        for row in product_rows:
            if row.inventory_id is not None:
                available[row.inventory_id] = available.get(row.inventory_id, 0) + 1
        needed: dict[str, int] = {}
        for components in formulations_components:
            counts: dict[str, int] = {}
            for component in components:
                inv_id = component.inventory_item_id
                counts[inv_id] = counts.get(inv_id, 0) + 1
            for inv_id, count in counts.items():
                needed[inv_id] = max(needed.get(inv_id, 0), count)
        missing: list[str] = []
        for inv_id, count in needed.items():
            shortfall = count - available.get(inv_id, 0)
            if shortfall > 0:
                missing.extend([inv_id] * shortfall)
        return missing

    def _ensure_rows_for_components(
        self, *, formulations_components: list[list[Component]], product_rows: list[Row]
    ) -> dict[str, list[str]]:
        """Create any missing ingredient rows and map inventory IDs to their row IDs.

        ``product_rows`` is extended in place with the newly created rows. The
        returned lists preserve sheet row order, with new rows last.
        """
        missing = self._plan_missing_inventory_rows(
            formulations_components=formulations_components, product_rows=product_rows
        )
        if missing:
            product_rows.extend(self.add_inventory_rows(inventory_ids=missing))
        rows_by_inventory_id: dict[str, list[str]] = {}
        for row in product_rows:
            if row.inventory_id is not None:
                rows_by_inventory_id.setdefault(row.inventory_id, []).append(row.row_id)
        return rows_by_inventory_id

    @staticmethod
    def _assign_component_rows(
        *, components: list[Component], rows_by_inventory_id: dict[str, list[str]]
    ) -> list[str]:
        """The row ID for each component, in the order given.

        Each component takes the earliest row for its inventory ID not already
        taken by an earlier component in the list, so a duplicated ingredient
        spreads across that inventory item's rows.
        """
        used: dict[str, int] = {}
        row_ids: list[str] = []
        for component in components:
            inv_id = component.inventory_item_id
            pool = rows_by_inventory_id.get(inv_id, [])
            index = used.get(inv_id, 0)
            if index >= len(pool):
                raise AlbertException(f"No Component with id {inv_id}")
            row_ids.append(pool[index])
            used[inv_id] = index + 1
        return row_ids

    @staticmethod
    def _plan_ordered_component_rows(
        *, formulations_components: list[list[Component]], product_rows: list[Row]
    ) -> tuple[list[list[str]], list[dict], list[str]]:
        """Row assignments and a batched row-creation plan in component order.

        Mirrors the row placement of ``add_formulation(..., enforce_order=True)``:
        each component reuses the first unused row for its inventory ID positioned
        at or after the formulation's running position, and a new row is planned
        directly after that position when no qualifying row exists. Returns, per
        formulation, the row key for each component (real row IDs, or ``__new__``
        placeholders for rows to create), the creation runs to execute in order
        (each a contiguous block inserted below one anchor row), and the resulting
        virtual row order.

        Only ingredient rows are reused or used as anchors; the Total row carries an
        ID too but is never an ingredient. With no ingredient row to anchor to, new
        rows are planned at the top of the Product Design, above Total.
        """
        virtual_rows = [
            (row.row_id, row.inventory_id if row.type == CellType.INVENTORY else None)
            for row in product_rows
        ]
        assignments: list[list[str]] = []
        runs: list[dict] = []
        creation_count = 0
        for components in formulations_components:
            used_row_ids: list[str] = []
            assignment: list[str] = []
            for component in components:
                inv_id = component.inventory_item_id
                existing_inv_order = [key for key, inv in virtual_rows if inv is not None]
                index_last_row = 0
                for used in used_row_ids:
                    if used in existing_inv_order:
                        used_index = existing_inv_order.index(used)
                        if used_index > index_last_row:
                            index_last_row = used_index
                chosen = None
                for key, inv in virtual_rows:
                    if inv != inv_id or key in used_row_ids:
                        continue
                    if existing_inv_order.index(key) >= index_last_row:
                        chosen = key
                        break
                if chosen is None:
                    chosen = f"__new_{creation_count}__"
                    creation_count += 1
                    anchor = existing_inv_order[index_last_row] if existing_inv_order else None
                    if runs and anchor is not None and runs[-1]["keys"][-1] == anchor:
                        runs[-1]["inventory_ids"].append(inv_id)
                        runs[-1]["keys"].append(chosen)
                    else:
                        runs.append(
                            {"anchor": anchor, "inventory_ids": [inv_id], "keys": [chosen]}
                        )
                    if anchor is None:
                        virtual_rows.insert(0, (chosen, inv_id))
                    else:
                        anchor_index = next(
                            i for i, (key, _) in enumerate(virtual_rows) if key == anchor
                        )
                        virtual_rows.insert(anchor_index + 1, (chosen, inv_id))
                used_row_ids.append(chosen)
                assignment.append(chosen)
            assignments.append(assignment)
        return assignments, runs, [key for key, _ in virtual_rows]

    def _create_planned_rows(
        self, *, runs: list[dict], product_rows: list[Row], virtual_order: list[str]
    ) -> tuple[list[Row], dict[str, Row]]:
        """Create the planned rows block by block and map every row key to its Row.

        A block is a maximal run of new rows in the planned order, created with
        one call below the row directly above it (chained in 24-row chunks to
        preserve order). A block at the top of the order is created above the
        first existing row instead. Blocks are emitted in planned order, which is a valid
        execution order: a block's anchor row always sits above it, so a block
        anchored at another block's new row is emitted after that block.
        Returns the product rows in the planned order and the resolution of
        every row key, including ``__new__`` placeholders.
        """
        key_to_row: dict[str, Row] = {row.row_id: row for row in product_rows}
        inventory_by_key: dict[str, str] = {}
        for run in runs:
            inventory_by_key.update(zip(run["keys"], run["inventory_ids"], strict=True))

        i = 0
        while i < len(virtual_order):
            key = virtual_order[i]
            if key not in inventory_by_key:
                i += 1
                continue
            j = i
            while j < len(virtual_order) and virtual_order[j] in inventory_by_key:
                j += 1
            block = virtual_order[i:j]
            position = None
            if i > 0:
                position = {
                    "reference_id": key_to_row[virtual_order[i - 1]].row_id,
                    "position": RowPosition.BELOW.value,
                }
            elif j < len(virtual_order):
                position = {
                    "reference_id": key_to_row[virtual_order[j]].row_id,
                    "position": RowPosition.ABOVE.value,
                }
            created_rows = self.add_inventory_rows(
                inventory_ids=[inventory_by_key[k] for k in block], position=position
            )
            for key, row in zip(block, created_rows, strict=True):
                key_to_row[key] = row
            i = j
        return [key_to_row[key] for key in virtual_order], key_to_row

    @staticmethod
    def _format_total_value(value: float) -> str:
        """Format a computed Total value the way the grid renders it (no trailing ``.0``)."""
        return str(int(value)) if float(value).is_integer() else str(value)

    @staticmethod
    def _numeric_cell_value(value: CellAttributeValue) -> float | None:
        """The numeric form of a cell value, reading a blank cell as zero."""
        if value is None or value == "":
            return 0.0
        if isinstance(value, (dict, list)):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _render_inventory_cell_for_cache(self, *, cell: Cell) -> Cell:
        """Render a written inventory cell the way the sheet stores it.

        Amounts come back from the sheet as numbers (integral amounts render
        without a trailing ``.0``) and bounds at fixed precision, so cells held
        in the cache are rendered identically rather than kept as written.
        """
        updates: dict[str, Any] = {}
        if isinstance(cell.value, str) and cell.value != "":
            numeric_value = self._numeric_cell_value(cell.value)
            if numeric_value is not None:
                updates["value"] = self._format_total_value(numeric_value)
        for attribute, bound in (("min_value", cell.min_value), ("max_value", cell.max_value)):
            if bound == "":
                updates[attribute] = None
            elif bound is not None:
                numeric_bound = self._numeric_cell_value(bound)
                if numeric_bound is not None:
                    updates[attribute] = f"{numeric_bound:.9f}"
        return cell.model_copy(update=updates) if updates else cell

    def _register_new_columns(
        self, *, columns: list[Column], reference_id: str | None, position: str
    ) -> None:
        """Fold freshly created columns into the cached sheet state.

        New columns are created across the sheet's designs. Only the Product
        Design cache is edited in place; other designs drop their caches so a
        later read fetches their fresh state.
        """
        if not columns:
            return
        design = self.product_design
        if design._columns is not None:
            index = next(
                (i for i, c in enumerate(design._columns) if c.column_id == reference_id),
                None,
            )
            if index is None:
                design._columns.extend(columns)
            else:
                if position == ColumnPosition.RIGHT_OF:
                    index += 1
                design._columns[index:index] = columns
        if design._grid is not None:
            # Add all new columns in one concat; inserting them one at a time
            # fragments the DataFrame and gets quadratically slow on wide loads.
            design._grid = pd.concat(
                [
                    design._grid,
                    pd.DataFrame(
                        None, index=design._grid.index, columns=[c.df_name for c in columns]
                    ),
                ],
                axis=1,
            )
        for other_design in self.designs:
            if other_design is not design:
                other_design._grid = None
                other_design._rows = None
                other_design._columns = None
        self.formulations = [
            *self.formulations,
            *(
                SheetFormulationRef(id=col.inventory_id, name=col.name, hidden=False)
                for col in columns
                if col.inventory_id is not None
            ),
        ]
        self._grid = None

    def _register_new_rows(
        self, *, rows: list[Row], reference_id: str | None, position: str
    ) -> None:
        """Fold freshly created ingredient rows into the cached Product Design state.

        Rows are placed relative to ``reference_id`` the way the sheet places them
        (the default lands new ingredient rows directly above the reference row).
        Cached grids gain the new rows as blank cells.
        """
        if not rows:
            return
        design = self.product_design
        if design._rows is not None:
            index = next((i for i, r in enumerate(design._rows) if r.row_id == reference_id), None)
            if index is None:
                design._rows.extend(rows)
            else:
                if position == RowPosition.BELOW.value:
                    index += 1
                design._rows[index:index] = rows
        if design._grid is not None:
            grid = design._grid
            for row in rows:
                if row.row_unique_id not in grid.index:
                    grid.loc[row.row_unique_id, :] = None
            if design._rows is not None:
                ordered = [row.row_unique_id for row in design._rows]
                remaining = [label for label in grid.index if label not in set(ordered)]
                design._grid = grid.reindex(index=[*ordered, *remaining])
        # Rows placed next to a row inside a section join that section.
        design._groups_cache = None
        self._grid = None

    def _apply_cells_to_cached_grids(
        self, *, cells: list[Cell], deleted_cell_keys: set[tuple[str, str, str]]
    ) -> None:
        """Apply written cells to the cached grids so they stay current.

        The column's cached Total cell moves by the same amount, matching the
        Total the sheet computes for ingredient writes. A cell that cannot be
        placed confidently drops that design's caches instead, so the next read
        fetches fresh state rather than serving stale data.
        """
        if not cells:
            return
        cells_by_design: dict[str, list[Cell]] = {}
        for cell in cells:
            cells_by_design.setdefault(cell.design_id, []).append(cell)
        for design_id, design_cells in cells_by_design.items():
            design = next((d for d in self.designs if d.id == design_id), None)
            if design is None or design._grid is None:
                continue
            grid = design._grid
            column_labels = {}
            for label in grid.columns:
                column_labels.setdefault(label.split("#", 1)[0], label)
            total_row = next((r for r in (design._rows or []) if r.type == CellType.TOTAL), None)
            total_row_label = f"{design_id}#{total_row.row_id}" if total_row else None
            row_types = {row.row_id: row.type for row in design._rows or []}
            column_types = {column.column_id: column.type for column in design._columns or []}
            for cell in design_cells:
                if (cell.design_id, cell.row_id, cell.column_id) in deleted_cell_keys:
                    design._grid = None
                    continue
                column_label = column_labels.get(cell.column_id)
                if column_label is None:
                    fallback_label = cell.inventory_id or cell.name
                    if not fallback_label:
                        design._grid = None
                        design._rows = None
                        design._columns = None
                        break
                    column_label = f"{cell.column_id}#{fallback_label}"
                    column_labels[cell.column_id] = column_label
                if cell.row_id not in row_types:
                    # A row the cache does not know (e.g. a not-yet-materialized
                    # process row) cannot be placed confidently.
                    design._grid = None
                    design._rows = None
                    design._columns = None
                    break
                row_label = f"{design_id}#{cell.row_id}"
                previous = None
                if row_label in grid.index and column_label in grid.columns:
                    existing = grid.at[row_label, column_label]
                    if isinstance(existing, Cell):
                        previous = existing
                if previous is not None:
                    update = {
                        attribute: getattr(cell, attribute)
                        for attribute in ("value", "calculation", "min_value", "max_value")
                        if attribute in cell.model_fields_set
                    }
                    if "format" in cell.model_fields_set and cell.format:
                        update["format"] = cell.format
                    cell_to_cache = previous.model_copy(update=update)
                else:
                    cell_to_cache = cell
                    if cell_to_cache.row_type is None:
                        cell_to_cache = cell.model_copy(
                            update={"row_type": row_types.get(cell.row_id)}
                        )
                if (
                    row_types.get(cell.row_id) == CellType.INVENTORY
                    and column_types.get(cell.column_id) == CellType.INVENTORY
                ):
                    cell_to_cache = self._render_inventory_cell_for_cache(cell=cell_to_cache)
                if column_label not in grid.columns:
                    grid[column_label] = None
                if row_label not in grid.index:
                    grid.loc[row_label, :] = None
                grid.at[row_label, column_label] = cell_to_cache
                if (
                    total_row_label is not None
                    and "value" in cell.model_fields_set
                    and cell.row_id != total_row.row_id
                    and (cell.row_type == CellType.INVENTORY or cell.type == CellType.INVENTORY)
                    and total_row_label in grid.index
                ):
                    new_amount = self._numeric_cell_value(cell.value)
                    old_amount = (
                        self._numeric_cell_value(previous.value) if previous is not None else 0.0
                    )
                    if new_amount is not None and old_amount is not None:
                        delta = new_amount - old_amount
                        total_cell = grid.at[total_row_label, column_label]
                        if delta and isinstance(total_cell, Cell):
                            current_total = self._numeric_cell_value(total_cell.value)
                            if current_total is not None:
                                grid.at[total_row_label, column_label] = total_cell.model_copy(
                                    update={
                                        "value": self._format_total_value(current_total + delta)
                                    }
                                )
            self._grid = None

    def _build_component_cell(
        self, *, column: Column, component: Component, row_id: str, name: str | None
    ) -> Cell:
        return Cell(
            column_id=column.column_id,
            row_id=row_id,
            value=str(component.amount),
            calculation="",
            type=CellType.INVENTORY,
            design_id=self.product_design.id,
            name=name,
            inventory_id=column.inventory_id,
            min_value=str(component.min_value) if component.min_value is not None else None,
            max_value=str(component.max_value) if component.max_value is not None else None,
        )

    def _build_formulation_total_cells(
        self,
        *,
        columns_components: list[tuple[Column, list[Component]]],
        product_rows: list[Row],
        rewrite_other_columns: bool,
    ) -> list[Cell]:
        """Total cells for new formulation columns.

        When ``rewrite_other_columns`` is True (new ingredient rows were added),
        every other unlocked formula column's Total cell is also rewritten to
        include those rows in its calculation.
        """
        total_row = next((r for r in product_rows if r.type == CellType.TOTAL), None)
        if total_row is None:
            return []
        ingredient_row_ids = [
            row.row_id
            for row in product_rows
            if row.inventory_id is not None and row.row_id != total_row.row_id
        ]
        new_column_ids = {col.column_id for col, _ in columns_components}
        total_cells = [
            Cell(
                column_id=col.column_id,
                row_id=total_row.row_id,
                value=self._format_total_value(sum(component.amount for component in components)),
                calculation="="
                + "+".join(f"{col.column_id}{row_id}" for row_id in ingredient_row_ids),
                type=CellType.TOTAL,
                design_id=self.product_design.id,
                name=col.name,
                inventory_id=col.inventory_id,
            )
            for col, components in columns_components
        ]
        if not rewrite_other_columns:
            return total_cells
        product_grid = self.product_design.grid
        total_row_label = f"{self.product_design.id}#{total_row.row_id}"
        if total_row_label not in product_grid.index:
            return total_cells
        for other_col in self.columns:
            if other_col.column_id in new_column_ids or other_col.type != CellType.INVENTORY:
                continue
            # A locked formula rejects the total-formula edit and the values
            # endpoint answers 206. Skipping it keeps the new formulation in place.
            if other_col.locked:
                continue
            column_label = next(
                (
                    label
                    for label in product_grid.columns
                    if label.split("#", 1)[0] == other_col.column_id
                ),
                None,
            )
            if column_label is None:
                continue
            other_total_cell = product_grid.loc[total_row_label, column_label]
            if not isinstance(other_total_cell, Cell):
                continue
            new_calculation = "=" + "+".join(
                f"{other_col.column_id}{rid}" for rid in ingredient_row_ids
            )
            total_cells.append(
                other_total_cell.model_copy(update={"calculation": new_calculation})
            )
        return total_cells

    @staticmethod
    def _last_top_level_column_id(*, columns: list[Column]) -> str | None:
        """The ID of the rightmost column that is not an ingredient basis column.

        New columns go right of it by default. An ingredient basis column belongs to
        its formulation column, and placing a new column next to one puts the new
        column at the far left of the sheet instead.
        """
        return next(
            (col.column_id for col in reversed(columns) if col.type != CellType.INGREDIENT_BASIS),
            None,
        )

    def add_formulation_columns(
        self,
        *,
        formulation_names: list[str],
        starting_position: dict | None = None,
    ) -> list[Column]:
        """Add one or more empty formulation columns to this sheet.

        Creates the formulation columns without populating any ingredient amounts.
        To build a formulation and fill in its components in one step, use
        [`add_formulation`][albert.resources.sheets.Sheet.add_formulation] instead.

        The platform recommends at most 100 columns per sheet for performance;
        the limit is not enforced. Duplicate names can be rejected by the
        platform, so keep names unique within a sheet.

        !!! warning "Concurrent use"
            Do not run this method concurrently with other writes to the same
            sheet, whether from threads, processes, or separate machines. The
            platform coordinates each sheet's structure through shared records
            that reject simultaneous updates, so concurrent writers to one
            sheet can fail partway, sometimes with errors that incorrectly
            report duplicate names. Concurrent use across different sheets is
            safe, because each sheet is processed independently.

        !!! example
            ```python
            columns = sheet.add_formulation_columns(
                formulation_names=["Formulation A", "Formulation B"]
            )
            ```

        Parameters
        ----------
        formulation_names : list[str]
            The names of the formulation columns to add, used as column headers.
        starting_position : dict, optional
            Where to insert the new columns, as a dict with ``reference_id`` (a
            column ID) and ``position`` (``"leftOf"`` or ``"rightOf"``). When
            omitted, inserts ``RIGHT_OF`` the last product-design column, matching
            [`add_blank_column`][albert.resources.sheets.Sheet.add_blank_column] and
            other ``add_*_column`` helpers.

        Returns
        -------
        list[Column]
            The created formulation columns, in the order requested.
        """
        endpoint = f"/api/v3/worksheet/sheet/{self.id}/columns"

        # In case a user supplied a single formulation name instead of a list
        formulation_names = (
            formulation_names if isinstance(formulation_names, list) else [formulation_names]
        )

        if starting_position is None:
            starting_position = {
                "reference_id": (
                    self._last_top_level_column_id(columns=self.columns)
                    or self.leftmost_pinned_column
                ),
                "position": ColumnPosition.RIGHT_OF.value,
            }

        created: list[Column] = []
        reference_id = starting_position["reference_id"]
        position = starting_position["position"]
        for i in range(0, len(formulation_names), _MAX_COLUMNS_PER_CREATE_CALL):
            batch = formulation_names[i : i + _MAX_COLUMNS_PER_CREATE_CALL]
            payload = [
                {
                    "type": "INV",
                    "name": formulation_name,
                    "referenceId": reference_id,
                    "position": position,
                }
                for formulation_name in batch
            ]
            response = self.session.post(endpoint, json=payload)

            new_columns = [
                Column(**x)
                for x in self._reformat_formulation_addition_payload(response_json=response.json())
            ]
            self._register_new_columns(
                columns=new_columns,
                reference_id=reference_id,
                position=position,
            )
            created.extend(new_columns)
            if new_columns and position == ColumnPosition.RIGHT_OF.value:
                # Keep the next group right of this one so requested order holds.
                reference_id = new_columns[-1].column_id
        return created

    def add_blank_row(
        self,
        *,
        row_name: str,
        design: DesignType = DesignType.PRODUCTS,
        position: dict | None = None,
    ):
        """Add a blank (BLK) row to a Design section of this sheet.

        !!! example
            ```python
            row = sheet.add_blank_row(row_name="Notes")
            ```

        Parameters
        ----------
        row_name : str
            The display name of the new row.
        design : DesignType, optional
            Which Design section to add the row to. Default is ``DesignType.PRODUCTS``.
            Rows cannot be added to the Results design.
        position : dict, optional
            Where to insert the row, as a dict with ``reference_id`` (a row ID) and
            ``position`` (``"above"`` or ``"below"``). Defaults to above ``"ROW1"``.

        Returns
        -------
        Row
            The created row.

        Raises
        ------
        AlbertException
            If ``design`` is ``DesignType.RESULTS`` or ``DesignType.PROCESS``.
            Process Design only accepts parameter-group (PRG) rows: use
            [`add_parameter_group_row`][albert.resources.sheets.Sheet.add_parameter_group_row].
        """
        if design == DesignType.RESULTS:
            raise AlbertException("You cannot add rows to the results design")
        if design == DesignType.PROCESS or design == DesignType.PROCESS.value:
            raise AlbertException(
                "Blank rows cannot be added to Process Design; "
                "use add_parameter_group_row to attach a parameter group"
            )
        if position is None:
            position = {"reference_id": "ROW1", "position": "above"}
        endpoint = f"/api/v3/worksheet/design/{self._get_design_id(design=design)}/rows"

        payload = [
            {
                "type": "BLK",
                "name": row_name,
                "referenceId": position["reference_id"],
                "position": position["position"],
            }
        ]

        response = self.session.post(endpoint, json=payload)

        self.grid = None
        row_dict = response.json()[0]
        return Row(
            rowId=row_dict["rowId"],
            type=row_dict["type"],
            session=self.session,
            design=self._get_design(design=design),
            name=row_dict["name"],
            sheet=self,
        )

    @validate_call
    def add_blank_rows(
        self,
        *,
        row_names: list[str],
        design: DesignType = DesignType.PRODUCTS,
        position: dict | None = None,
    ) -> list[Row]:
        """Add multiple blank (BLK) rows to a Design section of this sheet.

        !!! example
            ```python
            rows = sheet.add_blank_rows(row_names=["Notes", "Observations"])
            ```

        Parameters
        ----------
        row_names : list[str]
            The display names of the new rows. Rows are created in the order
            given.
        design : DesignType, optional
            Which Design section to add the rows to. Default is
            ``DesignType.PRODUCTS``. Rows cannot be added to the Results design.
        position : dict, optional
            Where to insert the rows, as a dict with ``reference_id`` (a row ID)
            and ``position`` (``"above"`` or ``"below"``). Defaults to above
            ``"ROW1"``.

        Returns
        -------
        list[Row]
            The created rows, in the order requested.

        Raises
        ------
        AlbertException
            If ``design`` is ``DesignType.RESULTS`` or ``DesignType.PROCESS``.
            Process Design only accepts parameter-group (PRG) rows: use
            [`add_parameter_group_row`][albert.resources.sheets.Sheet.add_parameter_group_row].
        """
        if design == DesignType.RESULTS:
            raise AlbertException("You cannot add rows to the results design")
        if design == DesignType.PROCESS or design == DesignType.PROCESS.value:
            raise AlbertException(
                "Blank rows cannot be added to Process Design; "
                "use add_parameter_group_row to attach a parameter group"
            )
        if position is None:
            position = {"reference_id": "ROW1", "position": "above"}
        endpoint = f"/api/v3/worksheet/design/{self._get_design_id(design=design)}/rows"

        rows = []
        for i in range(0, len(row_names), _MAX_ROWS_PER_CREATE_CALL):
            batch = row_names[i : i + _MAX_ROWS_PER_CREATE_CALL]
            payload = [
                {
                    "type": "BLK",
                    "name": row_name,
                    "referenceId": position["reference_id"],
                    "position": position["position"],
                }
                for row_name in batch
            ]
            response = self.session.post(endpoint, json=payload)
            rows.extend(
                Row(
                    rowId=row_dict["rowId"],
                    type=row_dict["type"],
                    session=self.session,
                    design=self._get_design(design=design),
                    name=row_dict["name"],
                    sheet=self,
                )
                for row_dict in response.json()
            )

        self.grid = None
        return rows

    def add_inventory_row(
        self,
        *,
        inventory_id: str,
        position: dict | None = None,
        section_id: str | None = None,
    ):
        """Add an ingredient (inventory, raw material) row to the Product Design.

        The row represents an inventory item that can then carry amounts in each
        formulation column. The ``INV`` prefix is added to ``inventory_id`` if absent.
        Pass ``section_id`` to add the row at the end of an existing section (row
        group), for example to fill a grouped template.

        !!! example
            ```python
            row = sheet.add_inventory_row(inventory_id="INVA9999999")

            groups = sheet.product_design.get_groups()
            pigments = next(g for g in groups if g.name == "Pigments")
            row = sheet.add_inventory_row(inventory_id="INVA9999998", section_id=pigments.row_id)
            ```

        Parameters
        ----------
        inventory_id : str
            The inventory ID of the item to add as a row (format ``INV...``).
        position : dict, optional
            Where to insert the row, as a dict with ``reference_id`` (a row ID) and
            ``position`` (``"above"`` or ``"below"``). Defaults to above ``"ROW1"``.
            Cannot be combined with ``section_id``.
        section_id : str, optional
            The header row ID of an existing section to add the row to (the ``row_id``
            of a [`RowGroup`][albert.resources.sheets.RowGroup] from
            [`get_groups`][albert.resources.sheets.Design.get_groups]). A section here
            is a row group inside the Product Design, not a Design section
            (``design_id``) such as Results or Process Design. The row goes at the end
            of the section, after any section nested inside it. The section must
            contain at least one row. Cannot be combined with ``position``.

        Returns
        -------
        Row
            The created inventory row.

        Raises
        ------
        AlbertException
            If both ``position`` and ``section_id`` are given, or if ``section_id`` is
            not a section with rows in the Product Design.
        """
        if section_id is not None:
            position = self._section_position(position=position, section_id=section_id)
        if position is None:
            position = {"reference_id": "ROW1", "position": "above"}
        design_id = self.product_design.id
        endpoint = f"/api/v3/worksheet/design/{design_id}/rows"

        payload = {
            "type": "INV",
            "id": ("INV" + inventory_id if not inventory_id.startswith("INV") else inventory_id),
            "referenceId": position["reference_id"],
            "position": position["position"],
        }

        response = self.session.post(endpoint, json=payload)

        row_dict = response.json()
        raw_id = row_dict.get("id") or payload["id"]
        new_row = Row(
            rowId=row_dict["rowId"],
            inventory_id=raw_id if str(raw_id).startswith("INV") else f"INV{raw_id}",
            type=row_dict["type"],
            session=self.session,
            design=self.product_design,
            sheet=self,
            name=row_dict["name"],
            manufacturer=row_dict["manufacturer"],
        )
        if section_id is None:
            self._register_new_rows(
                rows=[new_row],
                reference_id=position["reference_id"],
                position=position["position"],
            )
        else:
            # The anchor can be a nested section's header, whose rows sit between it
            # and the new row; the cached row order cannot place that, so drop it.
            self.grid = None
        return new_row

    @validate_call
    def add_inventory_rows(
        self,
        *,
        inventory_ids: list[str],
        position: dict | None = None,
        section_id: str | None = None,
    ) -> list[Row]:
        """Add multiple ingredient (inventory, raw material) rows to the Product Design.

        The rows represent inventory items that can then carry amounts in each
        formulation column. The ``INV`` prefix is added to each ``inventory_id``
        if absent. All rows in the list are placed relative to the same
        reference row, or together at the end of the section given by
        ``section_id``.

        To build a formulation in a grouped template, add each ingredient to its
        section first, then call
        [`add_formulation`][albert.resources.sheets.Sheet.add_formulation] with the
        default ``enforce_order=False``, which reuses those rows.

        !!! warning "Concurrent use"
            Do not run this method concurrently with other writes to the same
            sheet, whether from threads, processes, or separate machines. The
            platform coordinates each sheet's structure through shared records
            that reject simultaneous updates, so concurrent writers to one
            sheet can fail partway, sometimes with errors that incorrectly
            report duplicate names. Concurrent use across different sheets is
            safe, because each sheet is processed independently.

        !!! example
            ```python
            rows = sheet.add_inventory_rows(inventory_ids=["INVA9999999", "INVA9999998"])

            groups = sheet.product_design.get_groups()
            fillers = next(g for g in groups if g.name == "Fillers")
            rows = sheet.add_inventory_rows(
                inventory_ids=["INVA9999997", "INVA9999996"], section_id=fillers.row_id
            )
            ```

        Parameters
        ----------
        inventory_ids : list[str]
            The inventory IDs of the items to add as rows (format ``INV...``).
        position : dict, optional
            Where to insert the rows, as a dict with ``reference_id`` (a row ID)
            and ``position`` (``"above"`` or ``"below"``). Defaults to above
            ``"ROW1"``. Cannot be combined with ``section_id``.
        section_id : str, optional
            The header row ID of an existing section to add the rows to (the
            ``row_id`` of a [`RowGroup`][albert.resources.sheets.RowGroup] from
            [`get_groups`][albert.resources.sheets.Design.get_groups]). A section here
            is a row group inside the Product Design, not a Design section
            (``design_id``) such as Results or Process Design. The rows go at the end
            of the section, after any section nested inside it. The section must
            contain at least one row. Cannot be combined with ``position``.

        Returns
        -------
        list[Row]
            The created inventory rows, in the order requested.

        Raises
        ------
        AlbertException
            If both ``position`` and ``section_id`` are given, or if ``section_id`` is
            not a section with rows in the Product Design.
        """
        if not inventory_ids:
            return []
        if section_id is not None:
            position = self._section_position(position=position, section_id=section_id)
        if position is None:
            position = {"reference_id": "ROW1", "position": "above"}
        design = self.product_design
        endpoint = f"/api/v3/worksheet/design/{design.id}/rows"

        rows: list[Row] = []
        reference_id = position["reference_id"]
        for i in range(0, len(inventory_ids), _MAX_ROWS_PER_CREATE_CALL):
            batch = inventory_ids[i : i + _MAX_ROWS_PER_CREATE_CALL]
            payload = [
                {
                    "type": "INV",
                    "id": inv_id if inv_id.startswith("INV") else f"INV{inv_id}",
                    "referenceId": reference_id,
                    "position": position["position"],
                }
                for inv_id in batch
            ]
            response = self.session.post(endpoint, json=payload)
            data = response.json()
            items = data if isinstance(data, list) else [data]
            chunk_rows = [
                Row(
                    rowId=item["rowId"],
                    inventory_id=(raw_id if str(raw_id).startswith("INV") else f"INV{raw_id}")
                    if (raw_id := item.get("id"))
                    else sent["id"],
                    type=item["type"],
                    session=self.session,
                    design=design,
                    sheet=self,
                    name=item.get("name"),
                    manufacturer=item.get("manufacturer"),
                )
                for item, sent in zip(items, payload, strict=True)
            ]
            rows.extend(chunk_rows)
            # With "below" placement, each chunk must anchor to the previous
            # chunk's last row, or later chunks would land ahead of earlier ones.
            if chunk_rows and position["position"] == RowPosition.BELOW.value:
                reference_id = chunk_rows[-1].row_id

        if section_id is None:
            # Rows arrived in an order the cached row list does not reflect; fold
            # them into the cached Product Design state at the reference position.
            self._register_new_rows(
                rows=rows,
                reference_id=position["reference_id"],
                position=position["position"],
            )
        else:
            # The anchor can be a nested section's header, whose rows sit between it
            # and the new rows; the cached row order cannot place that, so drop it.
            self.grid = None
        return rows

    def _section_position(self, *, position: dict | None, section_id: str) -> dict:
        """The insert position that puts new rows at the end of a Product Design section."""
        if position is not None:
            raise AlbertException("Pass either position or section_id, not both.")
        response = self.session.get(
            f"/api/v3/worksheet/design/{self.product_design.id}/rows/sequence"
        )
        return self._position_at_end_of_section(sequence=response.json(), section_id=section_id)

    @staticmethod
    def _position_at_end_of_section(*, sequence: list, section_id: str) -> dict:
        """Place rows below a section's last direct child, from the design's row sequence.

        A new row lands at the level of the row it is placed against, so placing it
        below the last direct child keeps it inside the section, and after a section
        nested at the end (the last child is then that section's header).
        """
        groups = Design._parse_row_groups(sequence=sequence)
        group = next((g for g in groups if g.row_id == section_id), None)
        if group is None:
            raise AlbertException(
                f"{section_id} is not a section with rows in the Product Design. Pass the "
                "row_id of a group from get_groups(); a section must contain at least one row."
            )
        return {"reference_id": group.child_row_ids[-1], "position": RowPosition.BELOW.value}

    @validate_call
    def add_lookup_row(
        self,
        *,
        name: str,
        design: DesignType | str | None = DesignType.APPS,
        reference_id: str = "ROW1",
        position: RowPosition = RowPosition.ABOVE,
    ) -> Row:
        """Add a lookup (LKP) row to a design.

        !!! example
            ```python
            row = sheet.add_lookup_row(name="Density")
            ```

        Parameters
        ----------
        name : str
            The display name of the new row.
        design : DesignType or str, optional
            Which design to add the row to. Default is ``DesignType.APPS``.
        reference_id : str, optional
            The row ID to insert relative to. Defaults to ``"ROW1"``.
        position : RowPosition, optional
            Whether to insert ``ABOVE`` or ``BELOW`` the reference row.
            Default is ``ABOVE``.

        Returns
        -------
        Row
            The created row.
        """
        if design == DesignType.RESULTS:
            raise AlbertException("Cannot add rows to the results design")
        design_obj = self._get_design(design=design)
        payload = [
            {
                "type": "LKP",
                "name": name,
                "referenceId": reference_id,
                "position": position.value,
            }
        ]
        response = self.session.post(
            f"/api/v3/worksheet/design/{design_obj.id}/rows", json=payload
        )
        self.grid = None
        data = response.json()[0] if isinstance(response.json(), list) else response.json()
        return Row(
            rowId=data["rowId"],
            type=data["type"],
            session=self.session,
            design=design_obj,
            sheet=self,
            name=data.get("lableName") or data.get("name") or name,
            inventory_id=data.get("id"),
            manufacturer=data.get("manufacturer"),
        )

    @validate_call
    def add_app_row(
        self,
        *,
        app_id: str,
        name: str,
        config: RowConfig | None = None,
        design: DesignType | str | None = DesignType.APPS,
        reference_id: str = "ROW1",
        position: RowPosition = RowPosition.ABOVE,
    ) -> Row:
        """Add an application (APP) row to a design.

        !!! example
            ```python
            row = sheet.add_app_row(app_id="APP1", name="Cost insight")
            ```

        Parameters
        ----------
        app_id : str
            The ID of the application. The ``APP`` prefix is added automatically if absent.
        name : str
            The display name of the row.
        config : RowConfig, optional
            Row configuration (``option`` and ``value``). Used to scope the app
            to a location or region.
        design : DesignType or str, optional
            Which design to add the row to. Default is ``DesignType.APPS``.
        reference_id : str, optional
            The row ID to insert relative to. Defaults to ``"ROW1"``.
        position : RowPosition, optional
            Whether to insert ``ABOVE`` or ``BELOW`` the reference row.
            Default is ``ABOVE``.

        Returns
        -------
        Row
            The created row.
        """
        if design == DesignType.RESULTS:
            raise AlbertException("Cannot add rows to the results design")
        design_obj = self._get_design(design=design)
        app_id = app_id if app_id.startswith("APP") else f"APP{app_id}"

        payload: dict = {
            "type": "APP",
            "id": app_id,
            "name": name,
            "referenceId": reference_id,
            "position": position.value,
        }
        if config is not None:
            payload["config"] = config.model_dump(by_alias=True, mode="json", exclude_none=True)

        response = self.session.post(
            f"/api/v3/worksheet/design/{design_obj.id}/rows", json=[payload]
        )
        self.grid = None
        data = response.json()[0] if isinstance(response.json(), list) else response.json()
        return Row(
            rowId=data["rowId"],
            type=data["type"],
            session=self.session,
            design=design_obj,
            sheet=self,
            name=data.get("name") or name,
            inventory_id=data.get("id"),
            manufacturer=data.get("manufacturer"),
            config=data.get("config"),
        )

    @validate_call
    def get_app_rows(self) -> list[AppRow]:
        """Get the app rows in this sheet's Apps section, with their computed values.

        Each [`AppRow`][albert.resources.sheets.AppRow] carries one
        [`AppRowValue`][albert.resources.sheets.AppRowValue] per column, pairing the
        computed ``value`` with the ``calculation`` that produced it. Rows are
        returned in grid order.

        !!! example
            ```python
            for row in sheet.get_app_rows():
                for value in row.values:
                    print(row.name, value.name, value.value)
            ```

        Returns
        -------
        list[AppRow]
            The app rows of the sheet, in grid order.
        """
        design_obj = self._get_design(design=DesignType.APPS)
        response = self.session.get(f"/api/v3/worksheet/{design_obj.id}/apps/grid/new")
        items = response.json().get("Items") or []
        return [AppRow(**item) for item in items if item.get("type") == CellType.APP.value]

    @validate_call
    def get_calculations(self) -> SheetCalculations:
        """Get the ingredient bases and calculated properties on this sheet.

        Lists the worksheet calculations the sheet shows, as in its Manage Worksheet
        panel: each ingredient basis and calculated property by attribute ID and display
        name, plus the attributes the sheet uses. Look up a formula's expression on its
        attribute's [`formula_metadata`][albert.resources.attributes.Attribute.formula_metadata]
        by display name.

        !!! example
            ```python
            calculations = sheet.get_calculations()
            for cp in calculations.calculated_properties:
                attribute = client.attributes.get_by_id(id=cp.attribute_id)
                formula = next(
                    f for f in attribute.formula_metadata if f.display_name == cp.name
                )
                print(cp.name, formula.expression)
            ```

        Returns
        -------
        SheetCalculations
            The sheet's ingredient bases, calculated properties and attributes.
        """
        response = self.session.get(f"/api/v3/worksheet/sheet/{self.id}/manageWorksheet")
        return SheetCalculations(**response.json())

    @staticmethod
    def _plan_calculation(
        *, config: dict, attribute: Attribute, display_name: str
    ) -> _CalculationPlan:
        """Plan adding one of ``attribute``'s formulas to a sheet with the given calculations."""
        formulas = attribute.formula_metadata or []
        formula = next((f for f in formulas if f.display_name == display_name), None)
        if formula is None:
            raise AlbertException(
                f"Attribute {attribute.id} has no formula named {display_name!r}."
            )

        bases = config.get("ingredientBasis") or []
        properties = config.get("calculatedProperty") or []
        basis = prop = None
        if formula.expression_type == ExpressionType.INGREDIENT_BASIS:
            current = [e.get("name") for e in bases if e.get("id") == attribute.id]
            if not current:
                basis = formula
            elif display_name not in current:
                raise AlbertException(
                    f"The sheet already uses ingredient basis {current[0]!r} of attribute "
                    f"{attribute.id}, and a sheet uses one ingredient basis per attribute. "
                    "Remove it first."
                )
        elif formula.expression_type == ExpressionType.CALCULATED_PROPERTY:
            owners = [e.get("id") for e in properties if e.get("name") == display_name]
            if not owners:
                prop = formula
            elif attribute.id not in owners:
                raise AlbertException(
                    f"The sheet already has a calculated property named {display_name!r} "
                    f"from attribute {owners[0]}; calculated property rows are matched by name."
                )
            has_basis = any(e.get("id") == attribute.id for e in bases)
            if prop and _FORMULA_READS_BASIS.search(prop.expression) and not has_basis:
                basis = next(
                    (f for f in formulas if f.expression_type == ExpressionType.INGREDIENT_BASIS),
                    None,
                )
                if basis is None:
                    raise AlbertException(
                        f"{display_name!r} uses the ingredient basis of attribute "
                        f"{attribute.id}, which has none."
                    )
        else:
            raise AlbertException(
                f"Formula {display_name!r} has an unknown type {formula.expression_type!r}."
            )

        expressions = [f.expression for f in (basis, prop) if f is not None]
        used = {e["id"] for e in config.get("attributes") or [] if e.get("id")}
        referenced = dict.fromkeys(ref for x in expressions for ref in _formula_attribute_ids(x))
        attribute_ids = [ref for ref in referenced if ref not in used]
        count = len(used) + len(attribute_ids)
        if attribute_ids and count > _MAX_SHEET_ATTRIBUTES:
            raise AlbertException(
                f"A sheet can use at most {_MAX_SHEET_ATTRIBUTES} attributes; adding "
                f"{display_name!r} would make it {count}."
            )
        return _CalculationPlan(
            ingredient_basis=basis,
            calculated_property=prop,
            attribute_ids=attribute_ids,
            needs_function_column=any(_formula_reads_function(x) for x in expressions),
        )

    @staticmethod
    def _calculations_with(
        *,
        config: dict,
        attribute_id: str,
        plan: _CalculationPlan,
        attributes: list[Attribute],
        row_id: str | None,
    ) -> dict:
        """The sheet's calculations with a planned formula added, ready to save."""
        added = [
            {"id": a.id, "name": _attribute_label(a), "label": _attribute_label(a)}
            for a in attributes
        ]
        bases = list(config.get("ingredientBasis") or [])
        if plan.ingredient_basis:
            name = plan.ingredient_basis.display_name
            bases.append(_calculation_entry(attribute_id=attribute_id, name=name))
        properties = list(config.get("calculatedProperty") or [])
        if plan.calculated_property:
            name = plan.calculated_property.display_name
            properties.append(
                _calculation_entry(attribute_id=attribute_id, name=name, row_id=row_id)
            )
        return {
            "attributes": [*added, *(config.get("attributes") or [])],
            "ingredientBasis": bases,
            "calculatedProperty": properties,
            "rxnStaticCols": config.get("rxnStaticCols") or [],
        }

    @staticmethod
    def _calculations_without(*, config: dict, attribute_id: str, display_name: str) -> dict:
        """The sheet's calculations without one formula, ready to save."""

        def keep(entry: dict) -> bool:
            return not (entry.get("id") == attribute_id and entry.get("name") == display_name)

        return {
            "attributes": config.get("attributes") or [],
            "ingredientBasis": [e for e in config.get("ingredientBasis") or [] if keep(e)],
            "calculatedProperty": [e for e in config.get("calculatedProperty") or [] if keep(e)],
            "rxnStaticCols": config.get("rxnStaticCols") or [],
        }

    @staticmethod
    def _basis_readers(*, config: dict, attribute: Attribute) -> list[str]:
        """The calculated properties on a sheet that read ``attribute``'s ingredient basis."""
        on_sheet = {
            e.get("name")
            for e in config.get("calculatedProperty") or []
            if e.get("id") == attribute.id
        }
        return [
            f.display_name
            for f in attribute.formula_metadata or []
            if f.expression_type == ExpressionType.CALCULATED_PROPERTY
            and f.display_name in on_sheet
            and _FORMULA_READS_BASIS.search(f.expression)
        ]

    def _ensure_calculated_property_row(self, *, name: str) -> str:
        """The ID of the calculated property row named ``name``, created in its group if missing."""
        design = self.product_design
        self.grid = None
        row_id = next(
            (
                r.row_id
                for r in design.rows
                if r.type == CellType.CALCULATED_PROPERTY and r.name == name
            ),
            None,
        )
        if row_id:
            return row_id

        group = next(
            (g for g in design.get_groups(refresh=True) if g.name == _CALCULATED_PROPERTIES_GROUP),
            None,
        )
        row: dict[str, str] = {"type": CellType.CALCULATED_PROPERTY.value, "name": name}
        if group:
            # The row joins the group as a child; the worksheet still needs a row to
            # position it against.
            row |= {"parentRowId": group.row_id, "referenceId": group.row_id, "position": "below"}
        else:
            total = next((r.row_id for r in design.rows if r.type == CellType.TOTAL), None)
            if total:
                row |= {"referenceId": total, "position": "below"}
        response = self.session.post(f"/api/v3/worksheet/design/{design.id}/rows", json=[row])
        row_id = response.json()[0]["rowId"]
        if group is None:
            design.group_rows(name=_CALCULATED_PROPERTIES_GROUP, child_row_ids=[row_id])
        self.grid = None
        return row_id

    def _delete_calculated_property_rows(self, *, name: str) -> None:
        """Delete the calculated property rows named ``name``, and their group once empty."""
        design = self.product_design
        self.grid = None
        row_ids = [
            r.row_id
            for r in design.rows
            if r.type == CellType.CALCULATED_PROPERTY and r.name == name
        ]
        if not row_ids:
            return
        group = next(
            (g for g in design.get_groups(refresh=True) if g.name == _CALCULATED_PROPERTIES_GROUP),
            None,
        )
        if group and set(group.child_row_ids) <= set(row_ids):
            row_ids.append(group.row_id)
        self.delete_rows(row_ids=row_ids, design_id=design.id)
        design._groups_cache = None

    @validate_call
    def add_calculation(
        self, *, attribute_id: AttributeId, display_name: str
    ) -> SheetCalculations:
        """Add an ingredient basis or calculated property to this sheet.

        Puts one of an attribute's formulas
        ([`FormulaMetadata`][albert.resources.attributes.FormulaMetadata]) on the sheet,
        as the Manage Worksheet panel does. An ingredient basis adds a column under every
        formula column; a calculated property adds a row to the Calculated Properties
        group.

        Whatever the formula needs is added with it: a property column for each
        attribute it references that the sheet does not use yet, the attribute's
        ingredient basis when a calculated property reads ``ingredient_basis``, and a
        Function column when it filters by ``WHERE Function``.

        The worksheet computes the new values when the sheet is next opened in Albert;
        until then the new cells are empty. Adding a formula the sheet already has
        changes nothing, and running the method again finishes a change that stopped
        partway. Edits made at the same time in the Manage Worksheet panel can overwrite
        each other.

        !!! example
            ```python
            calculations = sheet.add_calculation(
                attribute_id="ATR2982", display_name="Total Solids"
            )
            print([cp.name for cp in calculations.calculated_properties])
            # ['Total Solids']
            ```

        Parameters
        ----------
        attribute_id : str
            The ID of the attribute that defines the formula (format ``ATR...``).
        display_name : str
            The formula's display name on the attribute.

        Returns
        -------
        SheetCalculations
            The sheet's calculations after the change.

        Raises
        ------
        AlbertException
            If the attribute has no formula with that name, the sheet already uses
            another ingredient basis of the attribute, another attribute's calculated
            property on the sheet has the same name, a calculated property reads an
            ingredient basis its attribute does not define, the formula references an
            attribute that does not exist, or the sheet would use more than 10
            attributes. Nothing on the sheet changes.
        """
        from albert.collections.attributes import AttributeCollection

        attributes = AttributeCollection(session=self.session)
        attribute = attributes.get_by_id(id=attribute_id)
        path = f"/api/v3/worksheet/sheet/{self.id}/manageWorksheet"
        config = self.session.get(path).json()
        plan = self._plan_calculation(
            config=config, attribute=attribute, display_name=display_name
        )
        if plan.ingredient_basis is None and plan.calculated_property is None:
            return SheetCalculations(**config)

        candidates = [i for i in plan.attribute_ids if i.upper().startswith("ATR")]
        found = {a.id: a for a in attributes.get_by_ids(ids=candidates)} if candidates else {}
        missing = [i for i in plan.attribute_ids if i.upper() not in found]
        if missing:
            raise AlbertException(
                f"{display_name!r} references {', '.join(missing)}, which could not be found."
            )
        referenced = [found[i.upper()] for i in plan.attribute_ids]

        without_column = (
            {
                i.upper()
                for i in _attributes_without_property_column(
                    attribute_ids=plan.attribute_ids, columns=self.columns
                )
            }
            if referenced
            else set()
        )
        for ref in referenced:
            if ref.id.upper() not in without_column:
                continue
            self.add_property_column(
                name=_attribute_label(ref),
                attribute_id=ref.id,
                data_column_id=ref.datacolumn.id if ref.datacolumn else ref.datacolumn_id,
                data_column_name=ref.datacolumn.name if ref.datacolumn else None,
            )
        if plan.needs_function_column and not any(c.type == CellType.FNC for c in self.columns):
            self.add_function_column(name="Function")
        row_id = None
        if plan.calculated_property:
            row_id = self._ensure_calculated_property_row(name=display_name)

        body = self._calculations_with(
            config=config,
            attribute_id=attribute.id,
            plan=plan,
            attributes=referenced,
            row_id=row_id,
        )
        response = self.session.put(path, json=body)
        self.grid = None
        return SheetCalculations(**response.json())

    @validate_call
    def remove_calculation(
        self, *, attribute_id: AttributeId, display_name: str
    ) -> SheetCalculations:
        """Remove an ingredient basis or calculated property from this sheet.

        Takes one of an attribute's formulas off the sheet, as the Manage Worksheet panel
        does. Removing an ingredient basis removes its columns. Removing a calculated
        property removes its row, and the Calculated Properties group once it is empty.
        Values already saved to formulas stay, and so do the property columns and
        attributes the formula brought. A removed calculated property's last value stays
        in each formula's
        [`calculated_properties`][albert.resources.inventory.InventoryItem.calculated_properties]
        and in its value for the attribute
        ([`get_values`][albert.collections.attributes.AttributeCollection.get_values]),
        so both still return a value for a calculated property no longer on the sheet.
        Removing a formula the sheet does not have changes nothing.

        !!! example
            ```python
            sheet.remove_calculation(attribute_id="ATR2982", display_name="Total Solids")
            ```

        Parameters
        ----------
        attribute_id : str
            The ID of the attribute that defines the formula (format ``ATR...``).
        display_name : str
            The formula's display name on the attribute.

        Returns
        -------
        SheetCalculations
            The sheet's calculations after the change.

        Raises
        ------
        AlbertException
            If a calculated property on the sheet uses the ingredient basis being
            removed. Remove the calculated property first.
        """
        path = f"/api/v3/worksheet/sheet/{self.id}/manageWorksheet"
        config = self.session.get(path).json()
        is_basis = any(
            e.get("id") == attribute_id and e.get("name") == display_name
            for e in config.get("ingredientBasis") or []
        )
        if is_basis:
            from albert.collections.attributes import AttributeCollection

            attribute = AttributeCollection(session=self.session).get_by_id(id=attribute_id)
            readers = self._basis_readers(config=config, attribute=attribute)
            if readers:
                raise AlbertException(
                    "Remove the calculated properties that use this ingredient basis first: "
                    f"{', '.join(readers)}."
                )

        updated = self._calculations_without(
            config=config, attribute_id=attribute_id, display_name=display_name
        )
        calculations = SheetCalculations(**config)
        unchanged = updated["ingredientBasis"] == (config.get("ingredientBasis") or []) and (
            updated["calculatedProperty"] == (config.get("calculatedProperty") or [])
        )
        if not unchanged:
            calculations = SheetCalculations(**self.session.put(path, json=updated).json())
        # Also clears a row left behind by a removal that stopped partway.
        if not is_basis and not any(
            cp.name == display_name for cp in calculations.calculated_properties
        ):
            self._delete_calculated_property_rows(name=display_name)
        self.grid = None
        return calculations

    @validate_call
    def add_parameter_group_row(
        self,
        *,
        parameter_group_id: ParameterGroupId,
        reference_id: str | None = None,
        position: RowPosition = RowPosition.ABOVE,
    ) -> Row:
        """Add a parameter group (PRG) row to this sheet's Process Design.

        The platform expands the PRG into one PRM row per parameter in the group.

        !!! example
            ```python
            row = sheet.add_parameter_group_row(parameter_group_id="PRG9999999")
            ```

        Parameters
        ----------
        parameter_group_id : ParameterGroupId
            The Parameter Group ID to add (format ``PRG...``).
        reference_id : str, optional
            The row ID to insert relative to. Defaults to the first Process Design
            row when one exists. Omit (or leave ``None``) when Process Design is
            empty (the first PRG does not need a reference row).
        position : RowPosition, optional
            Whether to insert ``ABOVE`` or ``BELOW`` the reference row.
            Default is ``ABOVE``. Ignored when Process Design has no rows and
            ``reference_id`` is omitted.

        Returns
        -------
        Row
            The created PRG row.

        Raises
        ------
        AlbertException
            If the sheet has no Process Design section, or the response has no rows.
        """
        design_obj = self.process_design
        if design_obj is None:
            raise AlbertException(
                "Sheet has no Process Design section; cannot add a parameter group row"
            )
        payload_item: dict[str, str] = {
            "type": CellType.PRG.value,
            "id": parameter_group_id,
        }
        if reference_id is None:
            existing_rows = design_obj.rows
            if existing_rows:
                reference_id = existing_rows[0].row_id
        if reference_id is not None:
            # Empty Process Design accepts a PRG with no referenceId/position.
            payload_item["referenceId"] = reference_id
            payload_item["position"] = position.value

        payload = [payload_item]
        response = self.session.post(f"/api/v3/designs/{design_obj.id}/rows", json=payload)
        self.grid = None
        rows = response.json()
        if not isinstance(rows, list):
            rows = [rows]
        if not rows:
            raise AlbertException(
                f"No rows returned when adding parameter group '{parameter_group_id}' "
                f"to Process Design '{design_obj.id}'"
            )
        data = next((row for row in rows if row.get("type") == CellType.PRG.value), rows[0])
        return Row(
            rowId=data["rowId"],
            type=data["type"],
            session=self.session,
            design=design_obj,
            sheet=self,
            name=data.get("labelName") or data.get("name"),
            inventory_id=data.get("id"),
        )

    @validate_call
    def add_task_row(
        self,
        *,
        task_id: TaskId,
        name: str | None = None,
        reference_id: str | None = None,
        position: RowPosition = RowPosition.ABOVE,
    ) -> Row:
        """Link a task into this sheet's Results section as a task (TAS) row.

        Creating a task does not place it in the worksheet's Results grid: the
        platform only adds the TAS row when the task is created from the worksheet
        UI. Call this after creating a property task programmatically so the task
        (and its results) shows up in the sheet.

        !!! example
            ```python
            row = sheet.add_task_row(task_id="TASPT9999999")
            ```

        Parameters
        ----------
        task_id : TaskId
            The Task ID to link (format ``TAS...``).
        name : str, optional
            The display name of the row. Defaults to the task's current name,
            read from the platform.
        reference_id : str, optional
            The row ID to insert relative to. Defaults to the first Results
            row when one exists. Omit (or leave ``None``) when the Results
            section has no rows.
        position : RowPosition, optional
            Whether to insert ``ABOVE`` or ``BELOW`` the reference row.
            Default is ``ABOVE``. Ignored when the Results section has no rows
            and ``reference_id`` is omitted.

        Returns
        -------
        Row
            The created task row.

        Raises
        ------
        AlbertException
            If the sheet has no Results section, or the response has no rows.
        """
        design_obj = self.result_design
        if design_obj is None:
            raise AlbertException("Sheet has no Results section; cannot add a task row")
        if name is None:
            task = self.session.get(f"/api/v3/tasks/multi/{task_id}").json()
            name = task.get("name") or task_id
        payload_item: dict[str, str] = {
            "type": CellType.TAS.value,
            "id": task_id,
            "name": name,
        }
        if reference_id is None:
            existing_rows = design_obj.rows
            if existing_rows:
                reference_id = existing_rows[0].row_id
        if reference_id is not None:
            payload_item["referenceId"] = reference_id
            payload_item["position"] = position.value

        response = self.session.post(
            f"/api/v3/worksheet/design/{design_obj.id}/rows", json=[payload_item]
        )
        self.grid = None
        rows = response.json()
        if not isinstance(rows, list):
            rows = [rows]
        if not rows:
            raise AlbertException(
                f"No rows returned when adding task '{task_id}' to Results design '{design_obj.id}'"
            )
        data = next((row for row in rows if row.get("type") == CellType.TAS.value), rows[0])
        return Row(
            rowId=data["rowId"],
            type=data["type"],
            session=self.session,
            design=design_obj,
            sheet=self,
            name=data.get("name") or name,
            inventory_id=data.get("id"),
        )

    def _filter_cells(
        self, *, cells: list[Cell], status_code: int, response_dict: dict | None = None
    ):
        # The session raises on 4xx/5xx, so any status other than 206 saved the whole batch.
        if status_code != 206:
            return (cells, [])
        failed_keys = set()
        for item in response_dict.get("FailedItems") or []:
            if not isinstance(item, dict):
                continue
            item_id = item.get("id")
            # Transact errors wrap one or more {rowId, colId} ids in a list.
            id_entries = item_id if isinstance(item_id, list) else [item_id]
            for entry in id_entries:
                cell_id = entry.get("id") if isinstance(entry, dict) and "id" in entry else entry
                if isinstance(cell_id, dict):
                    key = (cell_id.get("rowId"), cell_id.get("colId"))
                    if all(isinstance(part, str) for part in key):
                        failed_keys.add(key)
        updated = [c for c in cells if (c.row_id, c.column_id) not in failed_keys]
        failed = [c for c in cells if (c.row_id, c.column_id) in failed_keys]
        return (updated, failed)

    def _grid_cells_by_coordinate(self, *, design_id: str) -> dict[tuple[str, str], Cell]:
        """Map ``(row_id, column_id)`` to the current grid cell for one design."""
        design = next((d for d in self.designs if d.id == design_id), None)
        if design is None:
            return {}
        return {
            (value.row_id, value.column_id): value
            for value in design.grid.to_numpy().ravel()
            if isinstance(value, Cell)
        }

    def _get_current_cell(self, *, cell: Cell) -> Cell:
        current_cells = self._grid_cells_by_coordinate(design_id=cell.design_id)
        return current_cells.get((cell.row_id, cell.column_id))

    def _generate_attribute_change(
        self,
        *,
        new_value: CellAttributeValue,
        old_value: CellAttributeValue,
        api_attribute_name: str,
    ) -> PatchDatum | None:
        """Generates a change dictionary for a single attribute."""
        if new_value == old_value:
            return None

        if new_value is None or new_value in ("", {}):
            return PatchDatum(
                operation="delete",
                attribute=api_attribute_name,
                old_value=old_value,
            )
        if old_value is None or old_value in ("", {}):
            return PatchDatum(
                operation="add",
                attribute=api_attribute_name,
                new_value=new_value,
            )
        return PatchDatum(
            operation="update",
            attribute=api_attribute_name,
            old_value=old_value,
            new_value=new_value,
        )

    def _get_cell_changes(
        self, *, cell: Cell, current_cell: Cell | None = _CURRENT_CELL_UNSET
    ) -> CellChangePayload | None:
        if current_cell is _CURRENT_CELL_UNSET:
            current_cell = self._get_current_cell(cell=cell)
        if current_cell is None:
            # New cell not yet in grid; blank baseline generates "add" operations.
            current_cell = Cell(
                column_id=cell.column_id,
                row_id=cell.row_id,
                design_id=cell.design_id,
                type=cell.type,
            )

        data: list[PatchDatum] = []

        # Handle format change. Only an explicitly set, non-empty format is sent: the
        # ``{}`` default means "unspecified", and the API rejects a cellFormat delete.
        if (
            "format" in cell.model_fields_set
            and cell.format
            and cell.format != current_cell.format
        ):
            # cellFormat is only valid under the update schema; the add enum rejects it.
            data.append(
                PatchDatum(
                    operation="update",
                    attribute="cellFormat",
                    old_value=current_cell.format,
                    new_value=cell.format,
                )
            )

        # Handle calculation change
        if "calculation" in cell.model_fields_set and cell.calculation != current_cell.calculation:
            change = self._generate_attribute_change(
                new_value=cell.calculation,
                old_value=current_cell.calculation,
                api_attribute_name="calculation",
            )
            if change:
                data.append(change)

        # Special handling for value, min_value, max_value
        value_attributes = [
            ("value", "cell"),
            ("min_value", "minValue"),
            ("max_value", "maxValue"),
        ]
        if cell.calculation is None or cell.calculation == "" or cell.row_type == CellType.TOTAL:
            for attr, api_attr in value_attributes:
                if attr not in cell.model_fields_set:
                    continue
                if not self._compare_cell_attributes(
                    cell=cell, existing_cell=current_cell, attribute=attr
                ):
                    change = self._generate_attribute_change(
                        new_value=getattr(cell, attr),
                        old_value=getattr(current_cell, attr),
                        api_attribute_name=api_attr,
                    )
                    if change:
                        data.append(change)

        if not data:
            return None

        return {"Id": {"rowId": cell.row_id, "colId": cell.column_id}, "data": data}

    @staticmethod
    def _packs_supported(*, data: list[PatchDatum]) -> bool:
        """Whether two changes can share one entry and both be applied.

        Supported pairs: a calculation clear with a value clear, and a calculation
        add or update with a format, value or bound add or update.
        """
        if len(data) != 2:
            return False
        calculations = [d for d in data if d.attribute == "calculation"]
        if len(calculations) != 1:
            return False
        calculation = calculations[0]
        other = next(d for d in data if d is not calculation)
        if calculation.operation == "delete":
            return other.attribute == "cell" and other.operation == "delete"
        return other.operation != "delete"

    @staticmethod
    def _reject_value_clear_with_bound_write(*, cell: Cell, changes: list[PatchDatum]) -> None:
        """Raise if a cell clears its value and writes a bound in the same call.

        Clearing a value removes the cell, so the platform rejects a bound written
        after it, which would leave the sheet partly updated.
        """
        clears_value = any(c.attribute == "cell" and c.operation == "delete" for c in changes)
        writes_bound = any(
            c.attribute in ("minValue", "maxValue") and c.operation != "delete" for c in changes
        )
        if clears_value and writes_bound:
            raise ValueError(
                f"Cell in row {cell.row_id}, column {cell.column_id} of design "
                f"{cell.design_id}: a bound cannot be written while the value is cleared, "
                "because clearing the value removes the cell. Write the bound after "
                "setting a value."
            )

    def _calculated_ids(self, *, design_id: str) -> tuple[set[str], set[str]]:
        """Return the IDs of a design's calculated property rows and ingredient basis columns."""
        design = next((d for d in self.designs if d.id == design_id), None)
        if design is None:
            return set(), set()
        return (
            {row.row_id for row in design.rows if row.type == CellType.CALCULATED_PROPERTY},
            {col.column_id for col in design.columns if col.type == CellType.INGREDIENT_BASIS},
        )

    @staticmethod
    def _writes_calculated_value(
        *,
        cell: Cell,
        changes: list[PatchDatum],
        calculated_row_ids: set[str],
        basis_column_ids: set[str],
    ) -> bool:
        """Whether ``changes`` would overwrite a value the worksheet computes.

        Cells in a calculated property row or an ingredient basis column hold computed
        values; only their formatting may be written. The sheet's own row and column
        types decide, so a cell built without them, or typed differently, is still
        caught. The cell's types are a fallback for rows and columns not on the sheet.
        """
        # Client-side stopgap: the platform does not yet refuse these writes on unlocked
        # formulas. Remove once it does (FS-3142).
        calculated = (
            cell.row_id in calculated_row_ids
            or cell.column_id in basis_column_ids
            or cell.row_type == CellType.CALCULATED_PROPERTY
            or cell.type == CellType.INGREDIENT_BASIS
        )
        return calculated and any(change.attribute != "cellFormat" for change in changes)

    def _compare_cell_attributes(self, *, cell: Cell, existing_cell: Cell, attribute: str):
        """Compares a given attribute of two cells, trying both string and float comparison."""
        new_value = getattr(cell, attribute)
        old_value = getattr(existing_cell, attribute)
        # Check if the strings are exactly equal
        if new_value == old_value:
            return True

        # Try to cast both strings to floats and compare
        try:
            float1 = float(new_value)
            float2 = float(old_value)
            if float1 == float2:
                return True
        except (ValueError, TypeError):
            # One or both strings could not be cast to a float
            pass

        # Return False if neither comparison returned True
        return False

    def update_cells(self, *, cells: list[Cell], refresh: bool = True):
        """Write changed cells back to the sheet.

        Compares each cell against the current grid and sends only the changed
        attributes (value, calculation, formatting, bounds). Higher-level methods
        such as [`add_formulation`][albert.resources.sheets.Sheet.add_formulation] and [`recolor_cells`][albert.resources.sheets.Column.recolor_cells] call this
        for you; use it directly when editing cells obtained from the grid.

        All changes across all designs are computed and validated before
        anything is written, so one malformed calculation means nothing is
        written; the ``ValueError`` names the offending cell's row and column.

        A cell cannot clear its value and write a bound in the same call, because
        clearing the value removes the cell; this also raises a ``ValueError``
        before anything is written.

        Edits of any size are accepted; large edits are split to stay within
        platform limits. If the same sheet is being written elsewhere
        concurrently, some edits can fail and come back in ``failed``; read the
        sheet again and retry those.

        The worksheet computes the values in a calculated property row and an
        ingredient basis column, so a value, calculation or bound written there would be
        overwritten the next time the sheet calculates and would leave the copies stored
        with the formula out of date. Such cells are not written and come back unchanged
        in ``failed``, and a ``UserWarning`` says how many; unlike cells that fail from
        concurrent writes, retrying will not write them. Formatting changes on them, and
        all other cells, are written as usual.

        **Writing list-backed cell values.** Cells in a Function (``FNC``) column or
        an enum lookup column store list item references. Set ``Cell.value`` to the
        list item id (``"LST..."``), not the display name. Resolve Function tags with
        [`get_all`][albert.collections.lists.ListsCollection.get_all] and
        ``list_type="inventoryFunction"``. Quoted names in ``WHERE Function = "..."``
        belong only in ``calculation`` strings, not in ``value``.

        **Writing calculations.** Totals and row arithmetic reference grid
        coordinates and start with ``=``, e.g. ``"=COL5ROW12+COL6ROW12"``.
        Calculated properties and ingredient bases instead use the ingredient
        expression language:

        - Variables: ``wt%`` (the ingredient's weight percent), ``parts_mass``
          (the ingredient's amount), ``Function`` (the ingredient's Function
          tag; usable only in ``WHERE`` filters), and ``ingredient_basis`` (the
          per-ingredient result of a linked basis, usable inside aggregations,
          e.g. ``sum(ingredient_basis WHERE Function = "Resin")``; either
          casing of the variable compiles, but the platform's authored form is
          lowercase). Beyond the built-ins, any property attribute of the
          ingredient works in brackets, by name or ID, e.g. ``[Solid %]`` or
          ``[ATR66]``; find them through
          [`AttributeCollection`][albert.collections.attributes.AttributeCollection]
          (``client.attributes``). Combine variables with ``+ - * /``,
          parentheses, and numbers, e.g. ``wt% * [Solid %] / 100``.
        - ``sum(expr)`` sums an expression over every ingredient.
        - ``sum(expr WHERE Function = "Core")`` sums over only the ingredients
          whose Function tag matches. ``OR`` adds more values of the same key:
          ``sum(wt% WHERE Function = "Core" OR Function = "Shell")``. ``AND``
          is not supported (an ingredient carries one Function value), values
          must be quoted, and one ``WHERE`` filter reads one key. A text
          property attribute in brackets can filter instead of ``Function``,
          e.g. ``sum(parts_mass WHERE [Resin Type] = "Epoxy")``. Filter keys
          are case-sensitive: ``Function`` is the exact spelling, and another
          casing compiles but silently matches nothing.
        - ``harmonicMean(weight, attr)`` is the weighted harmonic mean across
          all ingredients, e.g. ``harmonicMean(wt%, [Density])``. ``WHERE``
          filters are supported only inside ``sum(...)``, not in
          ``harmonicMean(...)``.
        - Aggregations are spelled in lowercase: ``SUM(...)`` or ``Sum(...)``
          over ingredient variables does not compile. Plain column totals such
          as ``=SUM(COL5:COL9)`` are a different formula language and are
          unaffected.

        Choosing between an ingredient basis and a calculated property: an
        ingredient basis computes one value per ingredient and is the only form
        that supports back-solving (entering a target result and letting the
        platform solve for the ingredient amount). A calculated property
        computes a single aggregate result per formulation as a read-only
        output and cannot be back-solved; the platform refuses a back-solve
        configuration on a calculated property (the SDK does not check this,
        since back-solve configuration has no SDK surface), so when
        back-solving is needed, model the value as an ingredient basis.
        Back-solving supports plain per-ingredient expressions and share-of-sum
        shapes such as ``wt% / sum(wt% WHERE Function = "Resin") * 100``
        (parts per hundred resin); other aggregations cannot be back-solved.

        !!! example
            ```python
            from albert.resources.sheets import CellColor
            column = sheet.get_column(column_name="Formulation A")
            recolored = [c.model_copy(update={"format": {"bgColor": CellColor.YELLOW.value}})
                         for c in column.cells]
            updated, failed = sheet.update_cells(cells=recolored)
            ```

        Parameters
        ----------
        cells : list[Cell]
            The cells to update. Typically copies of existing cells with modified
            values or formatting.
        refresh : bool, optional
            When True (default), the sheet's in-memory view is discarded after the
            write, so the next read loads the latest state, including anything the
            platform computed as a side effect of the write (calculated cells,
            synced rows, Total formatting). When False, the written cells are
            applied to the in-memory view instead and no reload happens; this is
            intended for long bulk operations that write many times in a row and
            would be slowed down by reloading between writes. Bulk methods such as
            [`add_formulation`][albert.resources.sheets.Sheet.add_formulation] use
            this internally and refresh once the whole operation completes, so
            their callers still read fully up-to-date state afterwards.

        Returns
        -------
        tuple[list[Cell], list[Cell]]
            A ``(updated, failed)`` pair: the cells that were successfully updated
            and the cells that failed to update, including calculated cells whose
            value, calculation or bounds were changed, which are not written.
        """

        request_path_dict: dict[str, list[Cell]] = {}
        updated: list[Cell] = []
        failed: list[Cell] = []
        updated_keys: set[tuple[str, str, str]] = set()
        failed_keys: set[tuple[str, str, str]] = set()
        refused = 0
        # sort by design ID
        for c in cells:
            if c.design_id not in request_path_dict:
                request_path_dict[c.design_id] = [c]
            else:
                request_path_dict[c.design_id].append(c)

        # Compute and validate every change for every design before writing
        # anything, so one malformed cell leaves the whole batch unwritten.
        planned: list[tuple[str, list[tuple[CellChangePayload, Cell]]]] = []
        for design_id, cell_list in request_path_dict.items():
            # Diff every cell against one snapshot of this design's grid rather
            # than rescanning the grid per cell.
            current_cells = self._grid_cells_by_coordinate(design_id=design_id)
            calculated_row_ids, basis_column_ids = self._calculated_ids(design_id=design_id)
            payload_entries: list[tuple[CellChangePayload, Cell]] = []
            for cell in cell_list:
                change_dict = self._get_cell_changes(
                    cell=cell, current_cell=current_cells.get((cell.row_id, cell.column_id))
                )
                if change_dict is None:
                    continue
                if self._writes_calculated_value(
                    cell=cell,
                    changes=change_dict["data"],
                    calculated_row_ids=calculated_row_ids,
                    basis_column_ids=basis_column_ids,
                ):
                    key = (cell.design_id, cell.row_id, cell.column_id)
                    if key not in failed_keys:
                        failed_keys.add(key)
                        failed.append(cell)
                        refused += 1
                    continue
                # Validate a changed calculation only once the cell is known to
                # be writable, so cells the sheet computes keep their refusal
                # behavior and never raise here.
                if cell.calculation and any(
                    datum.attribute == "calculation" for datum in change_dict["data"]
                ):
                    try:
                        validate_calculation_expression(expression=cell.calculation)
                    except ValueError as error:
                        raise ValueError(
                            f"Cell in row {cell.row_id}, column {cell.column_id} of design "
                            f"{cell.design_id}: {error}"
                        ) from error

                self._reject_value_clear_with_bound_write(cell=cell, changes=change_dict["data"])

                # The platform allows at most 2 changes per entry and accepts a
                # multi-change entry only when one of them is a calculation. Only
                # the pairs in ``_packs_supported`` are applied in full when
                # packed (a calculation deletion packed with a format or bound
                # applies only the latter), so everything else goes out one
                # change per entry, in order.
                data = change_dict["data"]
                packs = self._packs_supported(data=data)
                if packs or len(data) == 1:
                    payload_entries.append((change_dict, cell))
                else:
                    for datum in data:
                        single_change: CellChangePayload = {
                            "Id": change_dict["Id"],
                            "data": [datum],
                        }
                        payload_entries.append((single_change, cell))

            planned.append((design_id, payload_entries))

        for design_id, payload_entries in planned:
            if not payload_entries:
                continue

            this_url = f"/api/v3/worksheet/{design_id}/values"
            pending_by_cell: dict[tuple[str, str], list[tuple[CellChangePayload, Cell]]] = {}
            for payload, cell in payload_entries:
                key = (payload["Id"]["rowId"], payload["Id"]["colId"])
                pending_by_cell.setdefault(key, []).append((payload, cell))

            ordered_keys = list(pending_by_cell.keys())

            def _unique_cells(cells: list[Cell]) -> list[Cell]:
                seen: set[tuple[str, str, str]] = set()
                result: list[Cell] = []
                for c in cells:
                    key = (c.design_id, c.row_id, c.column_id)
                    if key not in seen:
                        seen.add(key)
                        result.append(c)
                return result

            batch_index = 0
            while True:
                batch_payloads: list[CellChangePayload] = []
                batch_cells: list[Cell] = []
                for key in ordered_keys:
                    queue = pending_by_cell.get(key)
                    if queue:
                        payload, cell = queue.pop(0)
                        batch_payloads.append(payload)
                        batch_cells.append(cell)
                if not batch_payloads:
                    break

                for start in range(0, len(batch_payloads), _MAX_CELLS_PER_VALUE_UPDATE):
                    chunk_payloads = batch_payloads[start : start + _MAX_CELLS_PER_VALUE_UPDATE]
                    chunk_cells = batch_cells[start : start + _MAX_CELLS_PER_VALUE_UPDATE]
                    payload_body = [
                        {
                            "Id": payload["Id"],
                            "data": [datum.model_dump(by_alias=True) for datum in payload["data"]],
                        }
                        for payload in chunk_payloads
                    ]
                    response = self.session.patch(this_url, json=payload_body)
                    # Only a partial save (206) carries per-cell failures in its body.
                    cell_results = self._filter_cells(
                        cells=_unique_cells(chunk_cells),
                        status_code=response.status_code,
                        response_dict=response.json() if response.status_code == 206 else None,
                    )
                    for c in cell_results[0]:
                        key = (c.design_id, c.row_id, c.column_id)
                        if key not in updated_keys:
                            updated_keys.add(key)
                            updated.append(c)
                    if not refresh:
                        payload_by_key = {
                            (payload["Id"]["rowId"], payload["Id"]["colId"]): payload
                            for payload in chunk_payloads
                        }
                        attribute_by_api_name = {
                            "cell": "value",
                            "calculation": "calculation",
                            "minValue": "min_value",
                            "maxValue": "max_value",
                            "cellFormat": "format",
                        }
                        cache_cells = []
                        deleted_cell_keys = set()
                        for c in cell_results[0]:
                            key = (c.design_id, c.row_id, c.column_id)
                            payload = payload_by_key[(c.row_id, c.column_id)]
                            cache_values = {
                                "column_id": c.column_id,
                                "row_id": c.row_id,
                                "row_label_name": c.row_label_name,
                                "type": c.type,
                                "row_type": c.row_type,
                                "name": c.name,
                                "design_id": c.design_id,
                                "inventory_id": c.inventory_id,
                            }
                            for datum in payload["data"]:
                                attribute = attribute_by_api_name[datum.attribute]
                                cache_values[attribute] = getattr(c, attribute)
                                if (
                                    (
                                        datum.attribute == "calculation"
                                        and datum.operation == "delete"
                                    )
                                    or datum.attribute == "cell"
                                    and (datum.operation == "delete" or datum.new_value == [])
                                ):
                                    deleted_cell_keys.add(key)
                            cache_cells.append(Cell.model_construct(**cache_values))
                        self._apply_cells_to_cached_grids(
                            cells=cache_cells, deleted_cell_keys=deleted_cell_keys
                        )
                    for c in cell_results[1]:
                        key = (c.design_id, c.row_id, c.column_id)
                        if key not in failed_keys:
                            failed_keys.add(key)
                            failed.append(c)

                batch_index += 1

        if refresh:
            self.grid = None
        if refused:
            warnings.warn(
                f"{refused} cell(s) in calculated property rows or ingredient basis columns "
                "were not written because the sheet computes their values. They are returned "
                "in `failed`; retrying will not write them.",
                UserWarning,
                stacklevel=find_stack_level(),
            )
        return (updated, failed)

    def _add_column(
        self,
        *,
        type: str,
        name: str,
        reference_id: str | None,
        position: ColumnPosition,
        extra: dict | None = None,
    ) -> Column:
        if reference_id is None:
            reference_id = (
                self._last_top_level_column_id(columns=self.columns) or self.leftmost_pinned_column
            )
        payload: dict = {
            "type": type,
            "name": name,
            "referenceId": reference_id,
            "position": position.value if isinstance(position, ColumnPosition) else position,
            **(extra or {}),
        }
        response = self.session.post(f"/api/v3/worksheet/sheet/{self.id}/columns", json=[payload])
        data = response.json()[0]
        data["sheet"] = self
        data["session"] = self.session
        self.grid = None
        return Column(**data)

    @validate_call
    def add_blank_column(
        self,
        *,
        name: str,
        reference_id: str | None = None,
        position: ColumnPosition = ColumnPosition.RIGHT_OF,
    ) -> Column:
        """Add a blank (BLK) column to this sheet.

        !!! example
            ```python
            column = sheet.add_blank_column(name="Notes")
            ```

        Parameters
        ----------
        name : str
            The display name of the new column.
        reference_id : str, optional
            The column ID to insert relative to. Defaults to the last column in the sheet.
        position : ColumnPosition, optional
            Whether to insert ``LEFT_OF`` or ``RIGHT_OF`` the reference column.
            Default is ``RIGHT_OF``.

        Returns
        -------
        Column
            The created column.
        """
        return self._add_column(
            type="BLK", name=name, reference_id=reference_id, position=position
        )

    @validate_call
    def add_columns(
        self,
        *,
        names: list[str],
        type: Literal["BLK", "LKP", "FNC"] = "BLK",
        reference_id: str | None = None,
        position: ColumnPosition = ColumnPosition.RIGHT_OF,
    ) -> list[Column]:
        """Add multiple columns of one type in a single call.

        !!! example
            ```python
            columns = sheet.add_columns(names=["Notes", "Observations"])
            ```

        Parameters
        ----------
        names : list[str]
            The display names of the new columns, in left-to-right order.
        type : str, optional
            The column type: ``"BLK"`` (blank, default), ``"LKP"`` (lookup), or
            ``"FNC"`` (function). For property columns use
            [`add_property_column`][albert.resources.sheets.Sheet.add_property_column].
        reference_id : str, optional
            The column ID to insert relative to. Defaults to the last column in
            the sheet.
        position : ColumnPosition, optional
            Whether to insert ``LEFT_OF`` or ``RIGHT_OF`` the reference column.
            Default is ``RIGHT_OF``.

        Returns
        -------
        list[Column]
            The created columns, in the order requested.
        """
        if not names:
            return []
        if reference_id is None:
            reference_id = (
                self._last_top_level_column_id(columns=self.columns) or self.leftmost_pinned_column
            )
        position_value = position.value if isinstance(position, ColumnPosition) else position

        # When inserting RIGHT_OF a reference column in bulk, the backend iteratively
        # inserts each element immediately right of reference_id, which would reverse
        # their relative left-to-right order if sent in forward order. Reversing the
        # payload when position is RIGHT_OF ensures each subsequent column is placed
        # immediately to the right of the reference column, leaving the batch in the
        # caller's requested left-to-right order on the sheet.
        ordered_names = (
            list(reversed(names))
            if position_value == ColumnPosition.RIGHT_OF.value
            else list(names)
        )
        payload = [
            {"type": type, "name": name, "referenceId": reference_id, "position": position_value}
            for name in ordered_names
        ]
        response = self.session.post(f"/api/v3/worksheet/sheet/{self.id}/columns", json=payload)
        self.grid = None
        cols_by_id = {}
        for data in response.json():
            data["sheet"] = self
            data["session"] = self.session
            col = Column(**data)
            cols_by_id[col.column_id] = col

        # Return columns in the requested caller order (matching `names`)
        ordered_cols = []
        for name in names:
            for col in list(cols_by_id.values()):
                if col.name == name:
                    ordered_cols.append(col)
                    cols_by_id.pop(col.column_id)
                    break
        # Append any remainder just in case name matching missed anything
        ordered_cols.extend(cols_by_id.values())
        return ordered_cols

    @validate_call
    def add_lookup_column(
        self,
        *,
        name: str,
        reference_id: str | None = None,
        position: ColumnPosition = ColumnPosition.RIGHT_OF,
    ) -> Column:
        """Add a lookup (LKP) column to this sheet.

        !!! example
            ```python
            column = sheet.add_lookup_column(name="CAS Number")
            ```

        Parameters
        ----------
        name : str
            The display name of the new column.
        reference_id : str, optional
            The column ID to insert relative to. Defaults to the last column in the sheet.
        position : ColumnPosition, optional
            Whether to insert ``LEFT_OF`` or ``RIGHT_OF`` the reference column.
            Default is ``RIGHT_OF``.

        Returns
        -------
        Column
            The created column.
        """
        return self._add_column(
            type="LKP", name=name, reference_id=reference_id, position=position
        )

    @validate_call
    def add_function_column(
        self,
        *,
        name: str,
        reference_id: str | None = None,
        position: ColumnPosition = ColumnPosition.RIGHT_OF,
    ) -> Column:
        """Add a function (FNC) column to this sheet.

        !!! example
            ```python
            column = sheet.add_function_column(name="Cost per kg")
            ```

        Parameters
        ----------
        name : str
            The display name of the new column.
        reference_id : str, optional
            The column ID to insert relative to. Defaults to the last column in the sheet.
        position : ColumnPosition, optional
            Whether to insert ``LEFT_OF`` or ``RIGHT_OF`` the reference column.
            Default is ``RIGHT_OF``.

        Returns
        -------
        Column
            The created column.
        """
        return self._add_column(
            type="FNC", name=name, reference_id=reference_id, position=position
        )

    @validate_call
    def add_property_column(
        self,
        *,
        name: str,
        attribute_id: str,
        data_column_id: DataColumnId | None = None,
        data_column_name: str | None = None,
        reference_id: str | None = None,
        position: ColumnPosition = ColumnPosition.RIGHT_OF,
    ) -> Column:
        """Add a property/result (RSL) column to this sheet.

        Exactly one of ``data_column_id`` or ``data_column_name`` must be provided;
        the other is fetched automatically.

        !!! example
            ```python
            column = sheet.add_property_column(
                name="Viscosity",
                attribute_id="ATR2020",
                data_column_name="Viscosity",
            )
            ```

        Parameters
        ----------
        name : str
            The display name of the new column.
        attribute_id : str
            The ID of the attribute (e.g. ``"ATR2020"``).
        data_column_id : DataColumnId, optional
            The data column ID (e.g. ``"DAC2900"``). Fetched from the API if omitted.
        data_column_name : str, optional
            The data column name. Fetched from the API if omitted.
        reference_id : str, optional
            The column ID to insert relative to. Defaults to the last column in the sheet.
        position : ColumnPosition, optional
            Whether to insert ``LEFT_OF`` or ``RIGHT_OF`` the reference column.
            Default is ``RIGHT_OF``.

        Returns
        -------
        Column
            The created column.
        """
        if not data_column_id and not data_column_name:
            raise AlbertException("Provide at least one of data_column_id or data_column_name.")
        if not data_column_id or not data_column_name:
            from albert.collections.data_columns import DataColumnCollection

            dc_collection = DataColumnCollection(session=self.session)
            if data_column_id and not data_column_name:
                dc = dc_collection.get_by_id(id=data_column_id)
                data_column_name = dc.name
            else:
                dc = dc_collection.get_by_name(name=data_column_name)
                if dc is None:
                    raise AlbertException(f"No data column found with name '{data_column_name}'.")
                data_column_id = dc.id

        return self._add_column(
            type="RSL",
            name=name,
            reference_id=reference_id,
            position=position,
            extra={
                "id": attribute_id,
                "datacolumnId": data_column_id,
                "datacolumnName": data_column_name,
            },
        )

    def _move_column(
        self,
        *,
        source_id: str,
        reference_id: str,
        position: ColumnPosition,
    ) -> None:
        payload = {
            "data": [
                {
                    "operation": "update",
                    "attribute": "sequence",
                    "sourceId": source_id,
                    "referenceId": reference_id,
                    "position": (
                        position.value if isinstance(position, ColumnPosition) else position
                    ),
                }
            ]
        }
        self.session.patch(f"/api/v3/worksheet/sheet/{self.id}/columns", json=payload)

    @staticmethod
    def _plan_column_moves(
        *, current_ids: list[str], column_ids: list[str], child_ids: set[str]
    ) -> list[tuple[str, str, ColumnPosition]]:
        """The ``(source_id, reference_id, position)`` moves that reach ``column_ids``.

        Ingredient basis columns (``child_ids``) move with their formula column and
        cannot be a source or reference of a top-level move, so they are dropped from
        both orders.
        """
        order = [col_id for col_id in current_ids if col_id not in child_ids]
        target = [col_id for col_id in column_ids if col_id not in child_ids]
        moves: list[tuple[str, str, ColumnPosition]] = []
        for i, target_id in enumerate(target):
            j = order.index(target_id)
            if j == i:
                continue
            position = ColumnPosition.LEFT_OF if j > i else ColumnPosition.RIGHT_OF
            moves.append((target_id, order[i], position))
            order.pop(j)
            order.insert(i, target_id)
        return moves

    @validate_call
    def reorder_columns(self, *, column_ids: list[str]) -> None:
        """Reorder all columns on this sheet from left to right.

        Provide every column ID on the sheet exactly once, in the desired display
        order. The first ID is placed at the left edge; the last at the right.
        Ingredient basis columns always stay with their formulation column: they may
        be listed or left out, and where they are listed is ignored.

        !!! example
            ```python
            column_ids = [col.column_id for col in sheet.columns]
            column_ids = [column_ids[2], column_ids[0], column_ids[1], *column_ids[3:]]
            sheet.reorder_columns(column_ids=column_ids)
            ```

        Parameters
        ----------
        column_ids : list[str]
            Column IDs in the desired left-to-right order. Must include every column
            on the sheet exactly once; ingredient basis columns are optional.

        Returns
        -------
        None

        Raises
        ------
        AlbertException
            If ``column_ids`` is empty, contains duplicates or unknown IDs, or omits
            any column on the sheet other than an ingredient basis column.
        """
        if not column_ids:
            raise AlbertException("column_ids must include at least one column ID.")

        columns = self.columns
        current_ids = [col.column_id for col in columns]
        child_ids = {col.column_id for col in columns if col.type == CellType.INGREDIENT_BASIS}
        if len(column_ids) != len(set(column_ids)):
            raise AlbertException("column_ids must not contain duplicates.")

        unknown = set(column_ids) - set(current_ids)
        if unknown:
            raise AlbertException(f"Unknown column ID(s): {', '.join(sorted(unknown))}")

        missing = set(current_ids) - child_ids - set(column_ids)
        if missing:
            raise AlbertException(
                "column_ids must include every column on the sheet; "
                f"missing: {', '.join(sorted(missing))}"
            )

        moves = self._plan_column_moves(
            current_ids=current_ids, column_ids=column_ids, child_ids=child_ids
        )
        if not moves:
            return

        for source_id, reference_id, position in moves:
            self._move_column(source_id=source_id, reference_id=reference_id, position=position)

        self.grid = None

    def _without_basis_columns(self, *, col_ids: list[str], action: str) -> list[str]:
        """``col_ids`` without ingredient basis columns, warning about any left out.

        An ingredient basis column is pinned and unpinned only with its formulation
        column, as in Albert. Pinned alone, it is split from that column and shows twice
        on the sheet.
        """
        if not col_ids:
            return []
        # Read the columns again so an ingredient basis added since the last read is caught.
        self.grid = None
        basis = {c.column_id for c in self.columns if c.type == CellType.INGREDIENT_BASIS}
        skipped = [col_id for col_id in col_ids if col_id in basis]
        if skipped:
            warnings.warn(
                f"Ingredient basis column(s) {', '.join(skipped)} were not {action}: an "
                f"ingredient basis column is {action} together with its formulation column, "
                "so pass that column instead.",
                UserWarning,
                stacklevel=find_stack_level(),
            )
        return [col_id for col_id in col_ids if col_id not in basis]

    @validate_call
    def pin_columns(
        self,
        *,
        col_ids: list[str],
        side: Literal["left", "right"],
    ) -> None:
        """Pin one or more columns to the left or right edge of the sheet.

        Pinning a formulation column pins its ingredient basis columns
        ([`INGREDIENT_BASIS`][albert.resources.sheets.CellType.INGREDIENT_BASIS]) with it,
        as in Albert. An ingredient basis column cannot be pinned on its own: its ID is
        skipped with a ``UserWarning`` and the other columns are still pinned. To pin an
        ingredient basis column, pin its formulation column.

        !!! example
            ```python
            sheet.pin_columns(col_ids=["COL9999999", "COL2"], side="left")
            ```

        Parameters
        ----------
        col_ids : list[str]
            The column IDs to pin. Ingredient basis column IDs are skipped.
        side : "left" or "right"
            Which edge to pin to.

        Returns
        -------
        None

        Warns
        -----
        UserWarning
            If ``col_ids`` includes an ingredient basis column, which is left unpinned.
        """
        col_ids = self._without_basis_columns(col_ids=col_ids, action="pinned")
        if not col_ids:
            return
        payload = {
            "data": [
                {
                    "operation": "update",
                    "attribute": "pinned",
                    "colIds": col_ids,
                    "newValue": side,
                }
            ]
        }
        self.session.patch(f"/api/v3/worksheet/sheet/{self.id}/columns", json=payload)
        self.grid = None

    @validate_call
    def unpin_columns(self, *, col_ids: list[str]) -> None:
        """Unpin one or more columns.

        Unpinning a formulation column unpins its ingredient basis columns
        ([`INGREDIENT_BASIS`][albert.resources.sheets.CellType.INGREDIENT_BASIS]) with it,
        as in Albert. An ingredient basis column cannot be unpinned on its own: its ID is
        skipped with a ``UserWarning`` and the other columns are still unpinned. To unpin
        an ingredient basis column, unpin its formulation column.

        !!! example
            ```python
            sheet.unpin_columns(col_ids=["COL9999999", "COL2"])
            ```

        Parameters
        ----------
        col_ids : list[str]
            The column IDs to unpin. Ingredient basis column IDs are skipped.

        Returns
        -------
        None

        Warns
        -----
        UserWarning
            If ``col_ids`` includes an ingredient basis column, which is left as it is.
        """
        col_ids = self._without_basis_columns(col_ids=col_ids, action="unpinned")
        if not col_ids:
            return
        payload = {
            "data": [
                {
                    "operation": "update",
                    "attribute": "pinned",
                    "colIds": col_ids,
                    "newValue": False,
                }
            ]
        }
        self.session.patch(f"/api/v3/worksheet/sheet/{self.id}/columns", json=payload)
        self.grid = None

    @validate_call
    def set_columns_width(self, *, col_ids: list[str], width: str) -> None:
        """Set the display width of one or more columns.

        !!! example
            ```python
            sheet.set_columns_width(col_ids=["COL9999999"], width="200px")
            ```

        Parameters
        ----------
        col_ids : list[str]
            Column IDs to update.
        width : str
            Width value, e.g. ``"142px"``.

        Returns
        -------
        None
        """
        payload = {
            "data": [
                {
                    "operation": "update",
                    "attribute": "columnWidth",
                    "colIds": col_ids,
                    "newValue": width,
                }
            ]
        }
        self.session.patch(f"/api/v3/worksheet/sheet/{self.id}/columns", json=payload)
        self.grid = None

    @validate_call
    def hide_column(self, *, col_id: str) -> None:
        """Hide a column.

        !!! example
            ```python
            sheet.hide_column(col_id="COL5")
            ```

        Parameters
        ----------
        col_id : str
            The column ID to hide.

        Returns
        -------
        None
        """
        self.session.patch(
            f"/api/v3/worksheet/sheet/{self.id}/columns",
            json={
                "data": [
                    {
                        "operation": "update",
                        "attribute": "hidden",
                        "colId": col_id,
                        "newValue": True,
                    }
                ]
            },
        )
        self.grid = None

    @validate_call
    def show_column(self, *, col_id: str) -> None:
        """Show a hidden column.

        !!! example
            ```python
            sheet.show_column(col_id="COL5")
            ```

        Parameters
        ----------
        col_id : str
            The column ID to show.

        Returns
        -------
        None
        """
        self.session.patch(
            f"/api/v3/worksheet/sheet/{self.id}/columns",
            json={
                "data": [
                    {
                        "operation": "update",
                        "attribute": "hidden",
                        "colId": col_id,
                        "newValue": False,
                    }
                ]
            },
        )
        self.grid = None

    @validate_call
    def hide_columns(self, *, column_ids: list[str]) -> None:
        """Hide multiple columns in a single call.

        !!! example
            ```python
            sheet.hide_columns(column_ids=["COL5", "COL6"])
            ```

        Parameters
        ----------
        column_ids : list[str]
            The column IDs to hide.

        Returns
        -------
        None
        """
        self.session.patch(
            f"/api/v3/worksheet/sheet/{self.id}/columns",
            json={
                "data": [
                    {
                        "operation": "update",
                        "attribute": "hidden",
                        "colId": col_id,
                        "newValue": True,
                    }
                    for col_id in column_ids
                ]
            },
        )
        self.grid = None

    @validate_call
    def show_columns(self, *, column_ids: list[str]) -> None:
        """Show multiple hidden columns in a single call.

        !!! example
            ```python
            sheet.show_columns(column_ids=["COL5", "COL6"])
            ```

        Parameters
        ----------
        column_ids : list[str]
            The column IDs to show.

        Returns
        -------
        None
        """
        self.session.patch(
            f"/api/v3/worksheet/sheet/{self.id}/columns",
            json={
                "data": [
                    {
                        "operation": "update",
                        "attribute": "hidden",
                        "colId": col_id,
                        "newValue": False,
                    }
                    for col_id in column_ids
                ]
            },
        )
        self.grid = None

    # NOTE: @validate_call cannot be used here because Column is defined after Sheet in this module, causing a NameError during Pydantic schema generation.
    def rename_columns(self, *, columns: list[Column]) -> None:
        """Rename multiple columns in a single call.

        Set ``name`` on each column to its new name before calling.

        !!! example
            ```python
            cols = [sheet.get_column(column_id="COL5"), sheet.get_column(column_id="COL6")]
            cols[0].name = "New Name 1"
            cols[1].name = "New Name 2"
            sheet.rename_columns(columns=cols)
            ```

        Parameters
        ----------
        columns : list[Column]
            The columns to rename, each carrying its new ``name``.

        Returns
        -------
        None
        """
        self.session.patch(
            f"/api/v3/worksheet/sheet/{self.id}/columns",
            json={
                "data": [
                    {
                        "operation": "update",
                        "attribute": "name",
                        "colId": column.column_id,
                        "newValue": column.name,
                    }
                    for column in columns
                ]
            },
        )
        self.grid = None

    def delete_column(self, *, column_id: str) -> None:
        """Delete a column from this sheet.

        !!! example
            ```python
            sheet.delete_column(column_id="COL5")
            ```

        Parameters
        ----------
        column_id : str
            The ID of the column to delete.

        Returns
        -------
        None
        """
        endpoint = f"/api/v3/worksheet/sheet/{self.id}/columns"
        payload = [{"colId": column_id}]
        self.session.delete(endpoint, json=payload)

        self.grid = None

    @validate_call
    def delete_columns(self, *, column_ids: list[str]) -> None:
        """Delete multiple columns from this sheet in a single call.

        Note: The platform only allows deleting blank (BLK) columns.

        !!! example
            ```python
            sheet.delete_columns(column_ids=["COL5", "COL6"])
            ```

        Parameters
        ----------
        column_ids : list[str]
            The IDs of the columns to delete. Only blank (BLK) columns can be
            deleted.

        Returns
        -------
        None
        """
        endpoint = f"/api/v3/worksheet/sheet/{self.id}/columns"
        payload = [{"colId": column_id} for column_id in column_ids]
        self.session.delete(endpoint, json=payload)

        self.grid = None

    def _delete_rows_path(self, *, design_id: str) -> str:
        if self.process_design is not None and design_id == self.process_design.id:
            return f"/api/v3/designs/{design_id}/rows"
        return f"/api/v3/worksheet/design/{design_id}/rows"

    def delete_row(self, *, row_id: str, design_id: str) -> None:
        """Delete a row from a Design section of this sheet.

        !!! example
            ```python
            sheet.delete_row(row_id="ROW3", design_id=sheet.product_design.id)
            ```

        Parameters
        ----------
        row_id : str
            The ID of the row to delete.
        design_id : str
            The ID of the Design (section) the row belongs to.

        Returns
        -------
        None
        """
        endpoint = self._delete_rows_path(design_id=design_id)
        payload = [{"rowId": row_id}]
        self.session.delete(endpoint, json=payload)

        self.grid = None

    @validate_call
    def delete_rows(self, *, row_ids: list[str], design_id: str) -> None:
        """Delete multiple rows from a Design section of this sheet in a single call.

        !!! example
            ```python
            sheet.delete_rows(row_ids=["ROW3", "ROW4"], design_id=sheet.product_design.id)
            ```

        Parameters
        ----------
        row_ids : list[str]
            The IDs of the rows to delete.
        design_id : str
            The ID of the Design (section) the rows belong to.

        Returns
        -------
        None
        """
        endpoint = self._delete_rows_path(design_id=design_id)
        payload = [{"rowId": row_id} for row_id in row_ids]
        self.session.delete(endpoint, json=payload)

        self.grid = None

    @staticmethod
    def _move_rows_payload(
        *,
        row_ids: list[str],
        reference_id: str,
        position: RowPosition,
        groups: list[RowGroup] | None = None,
    ) -> dict:
        selected_row_ids = set(row_ids)
        child_row_ids = {
            child_row_id
            for group in groups or []
            if group.row_id in selected_row_ids
            for child_row_id in group.child_row_ids
        }
        source_ids = [row_id for row_id in row_ids if row_id not in child_row_ids]
        return {
            "data": [
                {
                    "operation": "update",
                    "attribute": "sequence",
                    "sourceId": source_ids,
                    "referenceId": reference_id,
                    "position": position.value if isinstance(position, RowPosition) else position,
                }
            ]
        }

    @validate_call
    def move_rows(
        self,
        *,
        row_ids: list[str],
        reference_id: str,
        design_id: str,
        position: RowPosition = RowPosition.ABOVE,
    ) -> None:
        """Move (reorder) one or more rows within a Design section of this sheet.

        The rows keep their given relative order and are placed together above
        or below the reference row. Moving rows next to a row inside a section
        (row group) moves them into that section. In Process Design, selecting a
        group header also moves its children, so selected child rows are not
        moved separately.

        !!! example
            ```python
            sheet.move_rows(
                row_ids=["ROW3", "ROW4"],
                reference_id="ROW10",
                design_id=sheet.product_design.id,
            )
            ```

        Parameters
        ----------
        row_ids : list[str]
            The IDs of the rows to move. The rows are moved together in their
            given order.
        reference_id : str
            The ID of the row to move relative to. Must not be one of ``row_ids``.
        design_id : str
            The ID of the Design (section) the rows belong to.
        position : RowPosition, optional
            Whether to place the rows ``ABOVE`` or ``BELOW`` the reference row.
            Default is ``ABOVE``.

        Returns
        -------
        None

        Raises
        ------
        AlbertException
            If ``reference_id`` is included in ``row_ids``.
        """
        if not row_ids:
            return
        if reference_id in row_ids:
            raise AlbertException("reference_id must not be one of the rows being moved.")

        endpoint = f"/api/v3/worksheet/{design_id}/designs"
        groups = None
        if self.process_design is not None and design_id == self.process_design.id:
            response = self.session.get(f"/api/v3/worksheet/design/{design_id}/rows/sequence")
            sequence = response.json()
            if not isinstance(sequence, list):
                raise AlbertException(
                    "Unable to read Process Design row groups before moving rows."
                )
            groups = Design._parse_row_groups(sequence=sequence)
            endpoint = f"/api/v3/worksheet/design/{design_id}/rows"

        payload = self._move_rows_payload(
            row_ids=row_ids, reference_id=reference_id, position=position, groups=groups
        )
        self.session.patch(endpoint, json=payload)
        self.grid = None

    def _find_column(self, *, column_id: str = "", column_name: str = ""):
        if column_id == None:
            column_id = ""
        if column_name == None:
            column_name = ""
        search_str = f"{column_id}#{column_name}"
        matches = [col for col in self.grid.columns if search_str in col]
        if len(matches) == 0:
            return None
        elif len(matches) > 1:
            raise AlbertException(
                f"Ambiguous match on column name {column_name}. Please try provided a column ID"
            )
        else:
            return self.grid[matches[0]]

    @validate_call
    def get_column(
        self,
        *,
        column_id: str | None = None,
        inventory_id: InventoryId | None = None,
        column_name: str | None = None,
    ) -> Column:
        """Retrieve a Column by its column ID, underlying inventory ID, or header name.

        Provide at least one of the three identifiers; the match must be unique.

        !!! example
            ```python
            column = sheet.get_column(column_name="Formulation A")
            ```

        Parameters
        ----------
        column_id : str, optional
            The sheet column ID to match (e.g. ``"COL5"``).
        inventory_id : str, optional
            The underlying inventory ID to match (e.g. ``"INVP015-001"``).
        column_name : str, optional
            The human-readable header name of the column (e.g. ``"Formulation A"``).

        Returns
        -------
        Column
            The matching column.

        Raises
        ------
        AlbertException
            If no identifier is provided, no matching column is found, or multiple
            columns match.
        """

        if not (column_id or inventory_id or column_name):
            raise AlbertException(
                "Must provide at least one of column_id, inventory_id or column_name"
            )
        # Gather candidates matching your filters
        candidates: list[Column] = []
        for col in self.columns:
            if column_id and col.column_id != column_id:
                continue
            if inventory_id and col.inventory_id != inventory_id:
                continue
            if column_name and col.name != column_name:
                continue
            candidates.append(col)

        if not candidates:
            raise AlbertException(
                f"No column found matching id={column_id}, "
                f"inventory_id={inventory_id}, column_name={column_name}"
            )
        if len(candidates) > 1:
            raise AlbertException("Ambiguous column match; please be more specific.")

        return candidates[0]

    def lock_column(
        self,
        *,
        column_id: str | None = None,
        inventory_id: InventoryId | None = None,
        column_name: str | None = None,
        locked: bool = True,
    ) -> Column:
        """Lock or unlock a column in the sheet.

        The column can be specified by its sheet column ID (e.g. ``"COL5"``),
        by the underlying inventory identifier of a formulation/product, or by
        the displayed header name. By default the column will be locked; pass
        ``locked=False`` to unlock it.

        !!! example
            ```python
            sheet.lock_column(column_name="Formulation A")
            ```

        Parameters
        ----------
        column_id : str | None
            The sheet column ID to match.
        inventory_id : str | None
            The inventory identifier of the formulation or product to match.
        column_name : str | None
            The displayed header name of the column.
        locked : bool
            Whether to lock (``True``) or unlock (``False``) the column. Defaults to
            ``True``.

        Returns
        -------
        Column
            The column that was updated.
        """

        column = self.get_column(
            column_id=column_id, inventory_id=inventory_id, column_name=column_name
        )

        payload = {
            "data": [
                {
                    "operation": "update",
                    "attribute": "locked",
                    "colIds": [column.column_id],
                    "newValue": locked,
                }
            ]
        }

        self.session.patch(
            url=f"/api/v3/worksheet/sheet/{self.id}/columns",
            json=payload,
        )

        self.grid = None

        return self.get_column(column_id=column.column_id)

    @validate_call
    def lock_columns(self, *, column_ids: list[str], locked: bool = True) -> None:
        """Lock or unlock multiple columns in a single call.

        !!! example
            ```python
            sheet.lock_columns(column_ids=["COL5", "COL6"])
            ```

        Parameters
        ----------
        column_ids : list[str]
            The column IDs to lock or unlock.
        locked : bool
            Whether to lock (``True``) or unlock (``False``) the columns.
            Defaults to ``True``.

        Returns
        -------
        None
        """
        payload = {
            "data": [
                {
                    "operation": "update",
                    "attribute": "locked",
                    "colIds": column_ids,
                    "newValue": locked,
                }
            ]
        }

        self.session.patch(
            url=f"/api/v3/worksheet/sheet/{self.id}/columns",
            json=payload,
        )

        self.grid = None


class Column(BaseSessionResource):  # noqa:F811
    """A column in a Sheet.

    A Column is a live grid element that carries the session. A column can be a
    formulation (the most common case for the SDK), a lookup column that displays
    an inventory attribute, an ingredient name, or another type given by
    [`CellType`][albert.resources.sheets.CellType]. Its cells are read through [`cells`][albert.resources.sheets.Column.cells] and written back
    with [`update_cells`][albert.resources.sheets.Sheet.update_cells].
    Methods
    -------
    rename(new_name) -> Column
        Rename the column.
    recolor_cells(color) -> tuple[list[Cell], list[Cell]]
        Apply a background color to every cell in the column.
    """

    column_id: str = Field(alias="colId")
    """The ID of the column."""

    name: str | None = Field(default=None)
    """The header name of the column. Optional. Default is None."""

    type: CellType | str
    """The type of the column. Allowed values are the same as for [`CellType`][albert.resources.sheets.CellType]."""

    sheet: Sheet
    """The sheet the column belongs to."""

    inventory_id: str | None = Field(default=None, exclude=True)
    """For a formulation column, the underlying inventory ID (format ``INV...``). Optional. Default is None."""

    attribute_id: str | None = Field(default=None, exclude=True)
    """For a property/result (``RSL``) column, the ID of the attribute it reads (format ``ATR...``). None for other column types. Read-only."""

    _cells: list[Cell] | None = PrivateAttr(default=None)
    locked: bool = Field(default=False)
    """Whether the column is locked against edits. Default is False."""

    hidden: bool | None = Field(default=None)
    """Whether the column is hidden. Optional. Default is None."""

    pinned: str | None = Field(default=None)
    """The edge the column is pinned to (``"left"`` or ``"right"``), or None."""

    column_width: str | None = Field(default=None)
    """The display width of the column (e.g. ``"142px"``), or None."""

    cp_reference_values: dict[str, str] | None = Field(default=None, exclude=True, frozen=True)
    """For a formulation column, the formula's current value of each calculated property attribute on the sheet, keyed by attribute ID, as text. Compare it with this column's cell in the calculated property row: a difference means the attribute value was changed outside the sheet. None when not available (for example, no value is stored yet), which does not mean the two match. Read-only."""

    @field_validator("locked", mode="before")
    @classmethod
    def _none_to_false(cls, v):
        return False if v is None else v

    @property
    def df_name(self) -> str:
        if self.inventory_id is not None:
            return f"{self.column_id}#{self.inventory_id}"
        return f"{self.column_id}#{self.name}"

    @property
    def cells(self) -> pd.Series:
        """This column's cells as a pandas Series keyed by row id.

        Empty cells may appear as ``NaN`` floats (pandas padding); check
        ``isinstance(value, Cell)`` before using a value.
        """
        return self.sheet.grid[self.df_name]

    def rename(self, new_name):
        """Rename this column.

        !!! example
            ```python
            column = sheet.get_column(column_name="Formulation A")
            column.rename("Formulation A (rev 2)")
            ```

        Parameters
        ----------
        new_name : str
            The new header name for the column.

        Returns
        -------
        Column
            This column, with its name updated.
        """
        payload = {
            "data": [
                {
                    "operation": "update",
                    "attribute": "name",
                    "colId": self.column_id,
                    "oldValue": self.name,
                    "newValue": new_name,
                }
            ]
        }

        self.session.patch(
            url=f"/api/v3/worksheet/sheet/{self.sheet.id}/columns",
            json=payload,
        )

        if self.sheet._grid is not None:  # if I have a grid loaded into memory, adjust it.
            self.sheet.grid = None
            # self.sheet._grid.rename(axis=1, mapper={self.name:new_name})
        self.name = new_name
        return self

    def recolor_cells(self, color: CellColor):
        """Apply a background color to every cell in this column.

        !!! example
            ```python
            from albert.resources.sheets import CellColor
            column = sheet.get_column(column_name="Formulation A")
            column.recolor_cells(CellColor.BLUE)
            ```

        Parameters
        ----------
        color : CellColor
            The background color to apply.

        Returns
        -------
        tuple[list[Cell], list[Cell]]
            A ``(updated, failed)`` pair, as returned by [`update_cells`][albert.resources.sheets.Sheet.update_cells].
        """
        new_cells = []
        for c in self.cells:
            if not isinstance(c, Cell):
                continue
            cell_copy = c.model_copy(update={"format": {"bgColor": color.value}})
            new_cells.append(cell_copy)
        return self.sheet.update_cells(cells=new_cells)


class Row(BaseSessionResource):  # noqa:F811
    """A row in a Sheet.

    A Row is a live grid element that carries the session. Rows typically
    represent ingredients (inventory items) and their amounts, but a row can also
    be a total, lookup, app, or blank row per its [`type`][albert.resources.sheets.Row.type]. Each row belongs
    to a specific [`Design`][albert.resources.sheets.Design] section of the [`sheet`][albert.resources.sheets.Row.sheet]. Its cells are read
    through [`cells`][albert.resources.sheets.Row.cells] and written back with [`update_cells`][albert.resources.sheets.Sheet.update_cells].
    Methods
    -------
    recolor_cells(color) -> tuple[list[Cell], list[Cell]]
        Apply a background color to every cell in the row.
    rename(new_name) -> Row
        Rename the row.
    replace_inventory(inventory) -> Row
        Replace (swap) the inventory item on the row.
    """

    row_id: str = Field(alias="rowId")
    """The ID of the row."""

    type: CellType | str
    """The type of the row. Allowed values are the same as for [`CellType`][albert.resources.sheets.CellType]."""

    design: Design
    """The Design (section) the row belongs to."""

    sheet: Sheet
    """The sheet the row belongs to."""

    name: str | None = Field(default=None)
    """The display name of the row. Optional. Default is None."""

    inventory_id: str | None = Field(default=None, alias="id")
    """For an ingredient row, the inventory ID of the item (format ``INV...``). Optional. Default is None."""

    manufacturer: str | None = Field(default=None)
    """The manufacturer of the row's inventory item. Optional. Default is None."""

    config: RowConfig | None = Field(default=None)
    """Configuration for APP or location-scoped rows. Optional. Default is None."""

    parent_row_id: str | None = Field(default=None)
    """The row ID of the group header this row belongs to. None if not grouped."""

    child_row_ids: list[str] = Field(default_factory=list)
    """Row IDs of rows grouped under this row. Non-empty only on group header rows."""

    @field_validator("config", mode="before")
    @classmethod
    def _coerce_config(cls, v):
        if v is None or isinstance(v, RowConfig):
            return v
        if isinstance(v, dict):
            return RowConfig(**v)
        return None

    @property
    def row_unique_id(self):
        return f"{self.design.id}#{self.row_id}"

    @property
    def is_group_header(self) -> bool:
        """True when this row is the header of a collapsed row group."""
        return bool(self.child_row_ids)

    @property
    def cells(self) -> pd.Series:
        """This row's cells as a pandas Series keyed by column df-name.

        Empty cells may appear as ``NaN`` floats (pandas padding); check
        ``isinstance(value, Cell)`` before using a value.
        """
        return self.sheet.grid.loc[self.row_unique_id]

    def recolor_cells(self, color: CellColor):
        """Apply a background color to every cell in this row.

        !!! example
            ```python
            from albert.resources.sheets import CellColor
            row = sheet.rows[0]
            row.recolor_cells(CellColor.RED)
            ```

        Parameters
        ----------
        color : CellColor
            The background color to apply.

        Returns
        -------
        tuple[list[Cell], list[Cell]]
            A ``(updated, failed)`` pair, as returned by [`update_cells`][albert.resources.sheets.Sheet.update_cells].
        """
        new_cells = []
        for c in self.cells:
            if not isinstance(c, Cell):
                continue
            cell_copy = c.model_copy(update={"format": {"bgColor": color.value}})
            cell_copy.format = {"bgColor": color.value}
            new_cells.append(cell_copy)
        return self.sheet.update_cells(cells=new_cells)

    def rename(self, *, new_name: str) -> Row:
        """Rename this row.

        Only blank rows, including row group headers, and task rows can be renamed.
        To rename a row group, rename its header row (the [`Row`][albert.resources.sheets.Row]
        whose ``row_id`` matches the group's ``row_id``).

        !!! example
            ```python
            group = sheet.product_design.get_groups()[0]
            header = next(r for r in sheet.rows if r.row_id == group.row_id)
            header.rename(new_name="Solvents")
            ```

        Parameters
        ----------
        new_name : str
            The new name for the row. Must be a non-empty string of at most 255
            characters.

        Returns
        -------
        Row
            This row, with its name updated.

        Raises
        ------
        AlbertException
            If the row is not a blank or task row, or if ``new_name`` is empty or
            longer than 255 characters.
        """
        if self.type not in (CellType.BLANK, CellType.TAS):
            raise AlbertException(
                "Only blank rows, including row group headers, and task rows can be renamed."
            )
        if not new_name:
            raise AlbertException("new_name must be a non-empty string.")
        if len(new_name) > 255:
            raise AlbertException("new_name must be at most 255 characters.")

        payload = {
            "data": [
                {
                    "operation": "update",
                    "attribute": "name",
                    "rowIds": [self.row_id],
                    "newValue": new_name,
                }
            ]
        }
        self.session.patch(f"/api/v3/worksheet/design/{self.design.id}/rows", json=payload)

        self.name = new_name
        for group in self.design._groups_cache or []:
            if group.row_id == self.row_id:
                group.name = new_name
        return self

    @validate_call
    def replace_inventory(
        self,
        *,
        inventory: InventoryItem | InventoryId,
    ) -> Row:
        """Replace (swap) the inventory item on this ingredient row.

        The row keeps its place on the sheet and stays linked to its cells; only the
        inventory item it represents changes. The item's display name becomes the row
        name.

        !!! example
            ```python
            row = sheet.rows[0]
            row.replace_inventory(inventory="INVA9999999")
            ```

        Parameters
        ----------
        inventory : InventoryItem or str
            The inventory item to place on the row, or its ID (format ``INV...``). The
            ``INV`` prefix is added to an ID if absent.

        Returns
        -------
        Row
            This row, with its new inventory item.

        Raises
        ------
        AlbertException
            If this row is not an ingredient (``INV``) row.
        """
        if self.type != CellType.INVENTORY:
            row_type = self.type.value if isinstance(self.type, CellType) else self.type
            raise AlbertException(
                f"Cannot replace the inventory item on a row of type '{row_type}'. "
                "Only ingredient (INV) rows support inventory replacement."
            )
        if not isinstance(inventory, InventoryItem):
            from albert.collections.inventory import InventoryCollection

            inventory = InventoryCollection(session=self.session).get_by_id(id=inventory)

        payload = {
            "data": [
                {
                    "operation": "replace",
                    "attribute": "inventoryId",
                    "rowId": self.row_id,
                    "newValue": {"id": inventory.id, "name": inventory.name},
                }
            ]
        }
        self.session.patch(
            url=f"/api/v3/worksheet/design/{self.design.id}/rows",
            json=payload,
        )

        self.sheet.grid = None  # clear cached grids/rows so the next read reflects the swap
        self.inventory_id = inventory.id
        self.name = inventory.name
        return self


# Resolve forward references after all classes are defined
Design.model_rebuild()
Row.model_rebuild()
Column.model_rebuild()
Sheet.model_rebuild()
