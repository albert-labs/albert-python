"""Helper utilities for projects, reference formulas, and smart project scopes."""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Any

from albert.core.shared.identifiers import (
    InventoryId,
    ProjectId,
    TargetId,
    WorksheetId,
)
from albert.core.shared.models.patch import PatchDatum, PatchOperation
from albert.exceptions import AlbertException
from albert.resources.smart_datasets import SmartDatasetScope

if TYPE_CHECKING:
    from albert.resources.projects import (
        Project,
        ProjectGoal,
        ProjectGoalRef,
        ReferenceFormulaType,
        ReferenceProject,
        _IntentSnapshot,
    )

_PROJECT_TYPE_ATTRIBUTE = "projectType"
_GOAL_CONTENT_ATTRIBUTE = "Goal.content"
_GOAL_TYPES_ATTRIBUTE = "Goal.types"
_GOAL_REFS_ATTRIBUTE = "Goal.refs"


def reference_formula_path(
    project_id: ProjectId | None = None,
    sheet_id: WorksheetId | None = None,
    inventory_id: InventoryId | None = None,
    *,
    base_path: str = "/api/v3/projects",
) -> str:
    """Construct the endpoint path for addressing a reference formula.

    When ``sheet_id`` is ``None``, maps to the literal ``external`` segment
    representing cross-project linked reference formulas.

    Parameters
    ----------
    project_id : ProjectId, optional
        The project ID holding the designation.
    sheet_id : WorksheetId, optional
        The sheet ID for an in-project designation, or None for linked formulas.
    inventory_id : InventoryId, optional
        The formula inventory ID.
    base_path : str, optional
        The base API route for projects (default ``"/api/v3/projects"``).

    Returns
    -------
    str
        The formatted endpoint URL path.
    """
    key_segment = sheet_id if sheet_id is not None else "external"
    return f"{base_path}/{project_id}/referenceFormulas/{key_segment}/{inventory_id}"


def reference_formula_type_value(reference_formula_type: ReferenceFormulaType | str) -> str:
    """Return the wire string for a reference formula type designation.

    Parameters
    ----------
    reference_formula_type : ReferenceFormulaType | str
        The designation, either an enum member or a custom label.

    Returns
    -------
    str
        The designation as a plain string.
    """
    if isinstance(reference_formula_type, Enum):
        return reference_formula_type.value
    return str(reference_formula_type)


def in_project_reference_formula_payload(
    *,
    project_id: ProjectId,
    sheet_id: WorksheetId,
    inventory_id: InventoryId,
    reference_formula_type: ReferenceFormulaType | str,
) -> dict[str, Any]:
    """Build the payload for designating an in-project reference formula.

    Parameters
    ----------
    project_id : ProjectId
        The project ID the formula and worksheet belong to.
    sheet_id : WorksheetId
        The sheet ID within the project worksheet where the formula is designated.
    inventory_id : InventoryId
        The inventory ID of the formula to designate.
    reference_formula_type : ReferenceFormulaType | str
        The role of the reference formula (e.g. Original, Leading, Final, Control).

    Returns
    -------
    dict[str, Any]
        Wire-format JSON payload for the POST /projects/{id}/referenceFormulas request.
    """
    return {
        "worksheetId": sheet_id,
        "parentProjectId": project_id,
        "inventoryId": inventory_id,
        "isExternalFormula": False,
        "referenceFormulaType": reference_formula_type_value(reference_formula_type),
    }


def linked_reference_formula_payload(
    *,
    parent_project_id: ProjectId,
    inventory_id: InventoryId,
    reference_formula_type: ReferenceFormulaType | str,
) -> dict[str, Any]:
    """Build the payload for designating a linked cross-project reference formula.

    Parameters
    ----------
    parent_project_id : ProjectId
        The source project ID where the formula originates (must differ from host project).
    inventory_id : InventoryId
        The inventory ID of the external formula.
    reference_formula_type : ReferenceFormulaType | str
        The role of the reference formula (e.g. Control, Other, or a custom label).

    Returns
    -------
    dict[str, Any]
        Wire-format JSON payload for the POST /projects/{id}/referenceFormulas request.
    """
    return {
        "parentProjectId": parent_project_id,
        "inventoryId": inventory_id,
        "isExternalFormula": True,
        "referenceFormulaType": reference_formula_type_value(reference_formula_type),
    }


def parse_linked_parent_project_ids(payload: dict[str, Any]) -> list[ProjectId]:
    """Extract parent project IDs from a reference formula list payload.

    Parameters
    ----------
    payload : dict[str, Any]
        The decoded list payload, expected to contain an ``Items`` (or ``items``) list.

    Returns
    -------
    list[ProjectId]
        The parent project IDs of linked reference formulas, in payload order.
    """
    items = payload.get("Items") or payload.get("items") or []
    return [item["parentProjectId"] for item in items if item.get("parentProjectId")]


def build_default_smart_dataset_scope(
    *,
    project_id: ProjectId,
    target_ids: list[TargetId] | None = None,
    linked_parent_project_ids: list[ProjectId] | None = None,
) -> SmartDatasetScope:
    """Build the default SmartDatasetScope for a smart project dataset update.

    Includes the host project ID and any parent projects of linked reference formulas
    (deduped), all target IDs in scope mapped to the host project, and explicit null
    sheet IDs matching the UI sync behavior.

    Parameters
    ----------
    project_id : ProjectId
        The host project ID.
    target_ids : list[TargetId], optional
        The target IDs currently in the smart project's scope.
    linked_parent_project_ids : list[ProjectId], optional
        Parent project IDs from all cross-project linked reference formulas.

    Returns
    -------
    SmartDatasetScope
        The populated smart dataset scope ready for build/sync requests.
    """
    targets = list(target_ids) if target_ids else []

    project_ids: list[ProjectId] = [project_id]
    seen_projects = {project_id}
    if linked_parent_project_ids:
        for parent_id in linked_parent_project_ids:
            if parent_id and parent_id not in seen_projects:
                seen_projects.add(parent_id)
                project_ids.append(parent_id)

    return SmartDatasetScope(
        project_ids=project_ids,
        target_ids=targets,
        sheet_ids=None,
        target_parent_ids={t: project_id for t in targets},
    )


def parse_reference_projects(payload: Any, *, project_id: ProjectId) -> list[ReferenceProject]:
    """Parse the answer that lists the projects a project references.

    Parameters
    ----------
    payload : Any
        The decoded answer. It must be a mapping with an ``Items`` list.
    project_id : ProjectId
        The project that holds the references. It is set on each item.

    Returns
    -------
    list[ReferenceProject]
        The referenced projects.

    Raises
    ------
    AlbertException
        If the answer has no ``Items`` list.
    """
    from albert.resources.projects import ReferenceProject

    if not isinstance(payload, dict) or "Items" not in payload:
        raise AlbertException(
            f"Unexpected response when listing reference projects of {project_id}: "
            "the 'Items' list is missing."
        )
    return [ReferenceProject(**{**item, "projectId": project_id}) for item in payload["Items"]]


def goal_with_set_lists(goal: ProjectGoal) -> ProjectGoal:
    """Return the goal with its non-empty ``types`` and ``refs`` counted as set.

    A list that was added to after the goal was built is not marked as set, so
    a create or update would skip it. An empty list keeps its meaning: set
    explicitly it clears the list, and left alone it changes nothing.

    Parameters
    ----------
    goal : ProjectGoal
        The goal to check.

    Returns
    -------
    ProjectGoal
        The same goal when nothing needs marking, otherwise a copy that
        counts the non-empty lists as set. The goal passed in is not changed.
    """
    names = {name for name in ("types", "refs") if getattr(goal, name)}
    if names <= goal.model_fields_set:
        return goal
    marked = goal.model_copy()
    marked.model_fields_set.update(names)
    return marked


def goal_patch_operations(
    *, existing: Project, updated: Project, base: _IntentSnapshot | None = None
) -> list[PatchDatum]:
    """Build the changes that turn a project's type and goal into the updated ones.

    Only values the caller set on ``updated`` are compared. A project type or
    goal part that was never set is left as it is. The platform cannot clear
    a project type or the goal text, so asking for that raises.

    ``base`` is the project type and goal the caller read. Changes are the
    difference between ``updated`` and ``base``, so a goal type or reference
    that another writer added after the read stays. The project type and the
    goal text carry the value from ``base`` as the old value, so the platform
    rejects the change when another writer changed them since the read. A
    project type or goal text that is already stored as the caller wants it
    is not sent. Without ``base`` the project as it is now (``existing``) is
    the base.

    The changes come in an order the platform accepts: removed goal types,
    the project type, added goal types, the goal text, removed
    references, then added references. A reference whose entity type or role
    changed is removed and added again.

    Parameters
    ----------
    existing : Project
        The project as it is now.
    updated : Project
        The project carrying the desired values.
    base : _IntentSnapshot, optional
        The project type and goal the caller read. Defaults to ``existing``.

    Returns
    -------
    list[PatchDatum]
        The changes in the order to apply them. Empty when nothing changed.

    Raises
    ------
    ValueError
        If the update would clear the project type, the goal, or the
        goal text.
    """
    base_type = base.project_type if base is not None else existing.project_type
    base_goal = base.goal if base is not None else existing.goal
    stored_goal = existing.goal

    project_type_ops: list[PatchDatum] = []
    if "project_type" in updated.model_fields_set:
        if updated.project_type is None:
            if existing.project_type is not None:
                raise ValueError(
                    "A project type cannot be cleared. Leave project_type unset to keep it."
                )
        elif updated.project_type not in (base_type, existing.project_type):
            project_type_ops.append(
                _update_datum(_PROJECT_TYPE_ATTRIBUTE, base_type, updated.project_type)
            )

    removed_types: list[PatchDatum] = []
    added_types: list[PatchDatum] = []
    content_ops: list[PatchDatum] = []
    removed_refs: list[PatchDatum] = []
    added_refs: list[PatchDatum] = []

    if "goal" in updated.model_fields_set:
        new = updated.goal if updated.goal is None else goal_with_set_lists(updated.goal)
        if new is None:
            if stored_goal is not None and (
                stored_goal.content is not None or stored_goal.types or stored_goal.refs
            ):
                raise ValueError("The goal cannot be cleared. Leave goal unset to keep it.")
        else:
            if "content" in new.model_fields_set:
                base_content = base_goal.content if base_goal is not None else None
                if new.content is None:
                    if stored_goal is not None and stored_goal.content is not None:
                        raise ValueError(
                            "The goal text cannot be cleared. Leave content unset to keep it."
                        )
                elif not _same_text(new.content, base_content) and not _same_text(
                    new.content, stored_goal.content if stored_goal is not None else None
                ):
                    content_ops.append(
                        _update_datum(_GOAL_CONTENT_ATTRIBUTE, base_content, new.content)
                    )

            if "types" in new.model_fields_set:
                base_types = base_goal.types if base_goal is not None else []
                stored_types = stored_goal.types if stored_goal is not None else []
                removed_types = [
                    PatchDatum(
                        attribute=_GOAL_TYPES_ATTRIBUTE,
                        operation=PatchOperation.DELETE,
                        new_value=type_key,
                    )
                    for type_key in dict.fromkeys(base_types)
                    if type_key not in new.types and type_key in stored_types
                ]
                added_types = [
                    PatchDatum(
                        attribute=_GOAL_TYPES_ATTRIBUTE,
                        operation=PatchOperation.ADD,
                        new_value=type_key,
                    )
                    for type_key in dict.fromkeys(new.types)
                    if type_key not in base_types and type_key not in stored_types
                ]

            if "refs" in new.model_fields_set:
                removed_refs, added_refs = _ref_operations(
                    base_refs=base_goal.refs if base_goal is not None else [],
                    stored_refs=stored_goal.refs if stored_goal is not None else [],
                    new_refs=new.refs,
                )

    return [
        *removed_types,
        *project_type_ops,
        *added_types,
        *content_ops,
        *removed_refs,
        *added_refs,
    ]


def _same_text(new: str, old: str | None) -> bool:
    """Return whether ``new`` equals ``old``, ignoring surrounding white space."""
    return old is not None and new.strip() == old.strip()


def _ref_operations(
    *,
    base_refs: list[ProjectGoalRef],
    stored_refs: list[ProjectGoalRef],
    new_refs: list[ProjectGoalRef],
) -> tuple[list[PatchDatum], list[PatchDatum]]:
    """Build the removed and added reference changes.

    The caller's edit is the difference between ``new_refs`` and ``base_refs``.
    It is then fitted to ``stored_refs``: a removal of a reference that is no
    longer stored and an addition of one that is already stored as it is are
    skipped, and a stored reference with a different entity type or role is
    removed before the addition. A stored reference the caller never had is
    left alone.
    """
    base = {ref.id: ref for ref in base_refs}
    stored = {ref.id: ref for ref in stored_refs}
    new_ids = {ref.id for ref in new_refs}
    changed_ids = {
        ref.id
        for ref in new_refs
        if ref.id in base
        and (
            ref.entity_type != base[ref.id].entity_type
            or ("role" in ref.model_fields_set and ref.role != base[ref.id].role)
        )
    }

    delete_ids = {ref_id for ref_id in base if ref_id not in new_ids and ref_id in stored}
    replaced_ids: list[str] = []
    additions: list[dict[str, Any]] = []
    for ref in new_refs:
        if ref.id in base and ref.id not in changed_ids:
            continue
        current = stored.get(ref.id)
        body = _ref_to_add(ref, current)
        if current is not None:
            if current.entity_type == ref.entity_type and current.role == body.get("role"):
                continue
            replaced_ids.append(ref.id)
        additions.append(body)

    delete_ids.update(replaced_ids)
    ordered_ids = [ref_id for ref_id in base if ref_id in delete_ids]
    ordered_ids += [ref_id for ref_id in replaced_ids if ref_id not in base]
    removed = [
        PatchDatum(
            attribute=_GOAL_REFS_ATTRIBUTE,
            operation=PatchOperation.DELETE,
            new_value=ref_id,
        )
        for ref_id in ordered_ids
    ]
    added = [
        PatchDatum(
            attribute=_GOAL_REFS_ATTRIBUTE,
            operation=PatchOperation.ADD,
            new_value=body,
        )
        for body in additions
    ]
    return removed, added


def _ref_to_add(ref: ProjectGoalRef, stored: ProjectGoalRef | None) -> dict[str, Any]:
    """Build the body of an added reference.

    A reference that replaces a stored one keeps the stored role when the caller
    left the role unset. An explicit ``None`` still clears it.
    """
    if stored is not None and "role" not in ref.model_fields_set:
        ref = ref.model_copy(update={"role": stored.role})
    return ref.model_dump(by_alias=True, exclude_none=True, mode="json")


def _update_datum(attribute: str, old_value: str | None, new_value: str) -> PatchDatum:
    """Build an update change, leaving out the old value when none is set."""
    if old_value is None:
        return PatchDatum(
            attribute=attribute, operation=PatchOperation.UPDATE, new_value=new_value
        )
    return PatchDatum(
        attribute=attribute,
        operation=PatchOperation.UPDATE,
        old_value=old_value,
        new_value=new_value,
    )


def drop_empty_intent_values(body: dict[str, Any]) -> dict[str, Any]:
    """Leave out empty values of the project type and goal in a create body.

    The platform rejects an explicit empty value there, while every other field
    keeps the body it has.

    Parameters
    ----------
    body : dict[str, Any]
        The project as sent on create.

    Returns
    -------
    dict[str, Any]
        A copy without empty ``projectType`` and ``Goal`` values.
    """

    def without_none(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: without_none(item) for key, item in value.items() if item is not None}
        if isinstance(value, list):
            return [without_none(item) for item in value]
        return value

    result = dict(body)
    if result.get("projectType") is None:
        result.pop("projectType", None)
    if result.get("Goal") is None:
        result.pop("Goal", None)
    else:
        result["Goal"] = without_none(result["Goal"])
    return result
