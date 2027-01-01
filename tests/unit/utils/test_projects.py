"""Unit tests for project and reference formula utility helpers."""

import pytest

from albert.resources.projects import (
    GoalRefEntityType,
    GoalRefRole,
    Project,
    ProjectGoal,
    ProjectGoalRef,
    ReferenceFormulaType,
    _IntentSnapshot,
)
from albert.utils.projects import (
    build_default_smart_dataset_scope,
    drop_empty_intent_values,
    goal_patch_operations,
    goal_with_set_lists,
    in_project_reference_formula_payload,
    linked_reference_formula_payload,
    parse_linked_parent_project_ids,
    reference_formula_path,
)


def test_reference_formula_path_in_project() -> None:
    """Test reference formula path formats sheet key segment when sheet_id is provided."""
    path = reference_formula_path(
        project_id="PRO123",
        sheet_id="WKS456",
        inventory_id="INV789",
    )
    assert path == "/api/v3/projects/PRO123/referenceFormulas/WKS456/INV789"


def test_reference_formula_path_linked() -> None:
    """Test reference formula path maps to external segment when sheet_id is None."""
    path = reference_formula_path(
        project_id="PRO123",
        sheet_id=None,
        inventory_id="INV789",
    )
    assert path == "/api/v3/projects/PRO123/referenceFormulas/external/INV789"


def test_in_project_reference_formula_payload() -> None:
    """Test in-project reference formula payload includes sheet, host parent, and flags."""
    payload = in_project_reference_formula_payload(
        project_id="PRO123",
        sheet_id="WKS456",
        inventory_id="INV789",
        reference_formula_type=ReferenceFormulaType.ORIGINAL,
    )
    assert payload == {
        "worksheetId": "WKS456",
        "parentProjectId": "PRO123",
        "inventoryId": "INV789",
        "isExternalFormula": False,
        "referenceFormulaType": "Original",
    }


def test_linked_reference_formula_payload() -> None:
    """Test linked reference formula payload sets source parent, external flag, and omits sheet."""
    payload = linked_reference_formula_payload(
        parent_project_id="PRO456",
        inventory_id="INV789",
        reference_formula_type=ReferenceFormulaType.CONTROL,
    )
    assert payload == {
        "parentProjectId": "PRO456",
        "inventoryId": "INV789",
        "isExternalFormula": True,
        "referenceFormulaType": "Control",
    }
    assert "worksheetId" not in payload


def test_reference_formula_payload_custom_string_type() -> None:
    """Test reference formula payload builders tolerate arbitrary string type designations."""
    in_project = in_project_reference_formula_payload(
        project_id="PRO123",
        sheet_id="WKS456",
        inventory_id="INV789",
        reference_formula_type="CustomBaseline",
    )
    assert in_project["referenceFormulaType"] == "CustomBaseline"

    linked = linked_reference_formula_payload(
        parent_project_id="PRO456",
        inventory_id="INV789",
        reference_formula_type="CustomBaseline",
    )
    assert linked["referenceFormulaType"] == "CustomBaseline"


def test_parse_linked_parent_project_ids_items_key() -> None:
    """Test linked parent project IDs are extracted from an Items payload."""
    payload = {
        "total": 2,
        "Items": [
            {"parentProjectId": "PRO2", "inventoryId": "INV1"},
            {"parentProjectId": "PRO3", "inventoryId": "INV2"},
        ],
    }
    assert parse_linked_parent_project_ids(payload) == ["PRO2", "PRO3"]


def test_parse_linked_parent_project_ids_lowercase_items_key() -> None:
    """Test linked parent project IDs fall back to a lowercase items key."""
    payload = {"items": [{"parentProjectId": "PRO2"}]}
    assert parse_linked_parent_project_ids(payload) == ["PRO2"]


def test_parse_linked_parent_project_ids_skips_missing_parent() -> None:
    """Test items without a parentProjectId are skipped."""
    payload = {"Items": [{"inventoryId": "INV1"}, {"parentProjectId": "PRO2"}]}
    assert parse_linked_parent_project_ids(payload) == ["PRO2"]


def test_parse_linked_parent_project_ids_empty_payload() -> None:
    """Test an empty or missing items list yields no parent project IDs."""
    assert parse_linked_parent_project_ids({}) == []
    assert parse_linked_parent_project_ids({"Items": []}) == []


def test_build_default_smart_dataset_scope_target_parent_map() -> None:
    """Test default smart dataset scope maps every target to the host project."""
    scope = build_default_smart_dataset_scope(
        project_id="PRO1",
        target_ids=["TAR1", "TAR2"],
    )
    assert scope.project_ids == ["PRO1"]
    assert scope.target_ids == ["TAR1", "TAR2"]
    assert scope.target_parent_ids == {"TAR1": "PRO1", "TAR2": "PRO1"}
    assert scope.sheet_ids is None


def test_build_default_smart_dataset_scope_sheet_ids_none() -> None:
    """Test default smart dataset scope explicitly sets sheet_ids to None."""
    scope = build_default_smart_dataset_scope(project_id="PRO1")
    assert scope.sheet_ids is None


def test_build_default_smart_dataset_scope_deduped_linked_projects() -> None:
    """Test default smart dataset scope appends deduped linked parent project IDs."""
    scope = build_default_smart_dataset_scope(
        project_id="PRO1",
        target_ids=["TAR1"],
        linked_parent_project_ids=["PRO2", "PRO3", "PRO2", "PRO1"],
    )
    assert scope.project_ids == ["PRO1", "PRO2", "PRO3"]
    assert scope.target_ids == ["TAR1"]
    assert scope.target_parent_ids == {"TAR1": "PRO1"}


def test_build_default_smart_dataset_scope_empty_targets() -> None:
    """Test default smart dataset scope handles empty target list cleanly."""
    scope = build_default_smart_dataset_scope(
        project_id="PRO1",
        target_ids=[],
        linked_parent_project_ids=None,
    )
    assert scope.project_ids == ["PRO1"]
    assert scope.target_ids == []
    assert scope.target_parent_ids == {}
    assert scope.sheet_ids is None


# --- goal_patch_operations ---


def _existing(**wire) -> Project:
    """Build a project the way a read does: only the keys the platform returned."""
    return Project.model_validate({"description": "Coatings", "albertId": "PRO1", **wire})


def _updated(**fields) -> Project:
    """Build a partial project the way a caller does: only the fields to change."""
    return Project(description="Coatings", id="PRO1", **fields)


def _ops(existing: Project, updated: Project) -> list[dict]:
    return [
        op.model_dump(by_alias=True)
        for op in goal_patch_operations(existing=existing, updated=updated)
    ]


def _ref(ref_id: str, entity_type: str, role: str | None = None) -> dict:
    return {"id": ref_id, "entityType": entity_type, **({"role": role} if role else {})}


def test_goal_patch_operations_skips_unset_fields():
    """Test that fields the caller never set produce no operations."""
    existing = _existing(
        projectType="reformulation",
        Goal={"content": "Cut cost", "types": ["costOptimization"], "refs": []},
    )

    assert _ops(existing, _updated()) == []


def test_goal_patch_operations_skips_unchanged_values():
    """Test that values equal to the current ones produce no operations."""
    existing = _existing(
        projectType="reformulation",
        Goal={
            "content": "Cut cost",
            "types": ["costOptimization", "sustainability"],
            "refs": [_ref("INV1", "inventory", "include")],
        },
    )
    updated = _updated(
        project_type="reformulation",
        goal=ProjectGoal(
            content="Cut cost",
            types=["sustainability", "costOptimization"],
            refs=[
                ProjectGoalRef(id="INV1", entity_type=GoalRefEntityType.INVENTORY, role="include")
            ],
        ),
    )

    assert _ops(existing, updated) == []


def test_goal_patch_operations_sets_project_type_without_old_value():
    """Test that a first project type is an update that leaves out the old value."""
    updated = _updated(project_type="reformulation")

    assert _ops(_existing(), updated) == [
        {"operation": "update", "attribute": "projectType", "newValue": "reformulation"}
    ]


def test_goal_patch_operations_changes_project_type_with_old_value():
    """Test that changing the project type sends the current value as the old value."""
    existing = _existing(projectType="reformulation")

    assert _ops(existing, _updated(project_type="newProductDevelopment")) == [
        {
            "operation": "update",
            "attribute": "projectType",
            "oldValue": "reformulation",
            "newValue": "newProductDevelopment",
        }
    ]


def test_goal_patch_operations_raises_when_clearing_project_type():
    """Test that setting project_type to None on a project that has one raises."""
    existing = _existing(projectType="reformulation")

    with pytest.raises(ValueError, match="project type cannot be cleared"):
        goal_patch_operations(existing=existing, updated=_updated(project_type=None))


def test_goal_patch_operations_allows_none_project_type_when_none_is_set():
    """Test that setting project_type to None on a project without one changes nothing."""
    assert _ops(_existing(), _updated(project_type=None)) == []


def test_goal_patch_operations_raises_when_clearing_goal():
    """Test that setting goal to None on a project that has one raises."""
    existing = _existing(Goal={"content": "Cut cost", "types": [], "refs": []})

    with pytest.raises(ValueError, match="goal cannot be cleared"):
        goal_patch_operations(existing=existing, updated=_updated(goal=None))


def test_goal_patch_operations_allows_none_goal_when_empty():
    """Test that setting goal to None on a project with an empty goal changes nothing."""
    existing = _existing(Goal={"types": [], "refs": []})

    assert _ops(existing, _updated(goal=None)) == []


def test_goal_patch_operations_sets_content_without_old_value():
    """Test that a first goal text is an update that leaves out the old value."""
    updated = _updated(goal=ProjectGoal(content="Cut cost"))

    assert _ops(_existing(), updated) == [
        {"operation": "update", "attribute": "Goal.content", "newValue": "Cut cost"}
    ]


def test_goal_patch_operations_changes_content_with_old_value():
    """Test that changing the goal text sends the current text as the old value."""
    existing = _existing(Goal={"content": "Cut cost", "types": [], "refs": []})
    updated = _updated(goal=ProjectGoal(content="Cut cost by 5%"))

    assert _ops(existing, updated) == [
        {
            "operation": "update",
            "attribute": "Goal.content",
            "oldValue": "Cut cost",
            "newValue": "Cut cost by 5%",
        }
    ]


def test_goal_patch_operations_raises_when_clearing_content():
    """Test that setting content to None when the goal has text raises."""
    existing = _existing(Goal={"content": "Cut cost", "types": [], "refs": []})
    updated = _updated(goal=ProjectGoal(content=None))

    with pytest.raises(ValueError, match="goal text cannot be cleared"):
        goal_patch_operations(existing=existing, updated=updated)


def test_goal_patch_operations_leaves_unset_goal_parts_untouched():
    """Test that a goal carrying only types leaves content and refs alone."""
    existing = _existing(
        projectType="reformulation",
        Goal={
            "content": "Cut cost",
            "types": [],
            "refs": [_ref("INV1", "inventory")],
        },
    )
    updated = _updated(goal=ProjectGoal(types=["costOptimization"]))

    assert _ops(existing, updated) == [
        {"operation": "add", "attribute": "Goal.types", "newValue": "costOptimization"}
    ]


def test_goal_patch_operations_adds_and_deletes_one_type_per_operation():
    """Test that each added or removed type is its own operation, removals first."""
    existing = _existing(
        projectType="reformulation",
        Goal={"types": ["costOptimization", "sustainability"], "refs": []},
    )
    updated = _updated(goal=ProjectGoal(types=["sustainability", "regulatoryRestriction"]))

    assert _ops(existing, updated) == [
        {"operation": "delete", "attribute": "Goal.types", "newValue": "costOptimization"},
        {"operation": "add", "attribute": "Goal.types", "newValue": "regulatoryRestriction"},
    ]


def test_goal_patch_operations_clears_types_with_empty_list():
    """Test that an explicit empty types list removes every current type."""
    existing = _existing(
        projectType="reformulation",
        Goal={"types": ["costOptimization", "sustainability"], "refs": []},
    )
    updated = _updated(goal=ProjectGoal(types=[]))

    assert _ops(existing, updated) == [
        {"operation": "delete", "attribute": "Goal.types", "newValue": "costOptimization"},
        {"operation": "delete", "attribute": "Goal.types", "newValue": "sustainability"},
    ]


def test_goal_patch_operations_orders_a_project_type_change_with_its_types():
    """Test the full order: removed types, project type, added types, text, refs removed, refs added."""
    existing = _existing(
        projectType="reformulation",
        Goal={
            "content": "Cut cost",
            "types": ["costOptimization"],
            "refs": [_ref("INV1", "inventory"), _ref("DAC1", "dataColumn")],
        },
    )
    updated = _updated(
        project_type="newProductDevelopment",
        goal=ProjectGoal(
            content="Enter a new market",
            types=["newMarket"],
            refs=[
                ProjectGoalRef(id="DAC1", entity_type="dataColumn"),
                ProjectGoalRef(id="TAR1", entity_type="target", role="achieve"),
            ],
        ),
    )

    assert _ops(existing, updated) == [
        {"operation": "delete", "attribute": "Goal.types", "newValue": "costOptimization"},
        {
            "operation": "update",
            "attribute": "projectType",
            "oldValue": "reformulation",
            "newValue": "newProductDevelopment",
        },
        {"operation": "add", "attribute": "Goal.types", "newValue": "newMarket"},
        {
            "operation": "update",
            "attribute": "Goal.content",
            "oldValue": "Cut cost",
            "newValue": "Enter a new market",
        },
        {"operation": "delete", "attribute": "Goal.refs", "newValue": "INV1"},
        {
            "operation": "add",
            "attribute": "Goal.refs",
            "newValue": {"id": "TAR1", "entityType": "target", "role": "achieve"},
        },
    ]


def test_goal_patch_operations_adds_ref():
    """Test that a new reference is added as an object with its wire names."""
    updated = _updated(
        goal=ProjectGoal(
            refs=[
                ProjectGoalRef(
                    id="INV1",
                    entity_type=GoalRefEntityType.INVENTORY,
                    role=GoalRefRole.INCLUDE,
                )
            ]
        )
    )

    assert _ops(_existing(), updated) == [
        {
            "operation": "add",
            "attribute": "Goal.refs",
            "newValue": {"id": "INV1", "entityType": "inventory", "role": "include"},
        }
    ]


def test_goal_patch_operations_deletes_ref_by_id():
    """Test that a removed reference is deleted with its id as the new value."""
    existing = _existing(Goal={"types": [], "refs": [_ref("INV1", "inventory", "include")]})
    updated = _updated(goal=ProjectGoal(refs=[]))

    assert _ops(existing, updated) == [
        {"operation": "delete", "attribute": "Goal.refs", "newValue": "INV1"}
    ]


def test_goal_patch_operations_replaces_ref_when_role_changes():
    """Test that a reference with a new role is deleted and added again."""
    existing = _existing(Goal={"types": [], "refs": [_ref("INV1", "inventory", "include")]})
    updated = _updated(
        goal=ProjectGoal(refs=[ProjectGoalRef(id="INV1", entity_type="inventory", role="exclude")])
    )

    assert _ops(existing, updated) == [
        {"operation": "delete", "attribute": "Goal.refs", "newValue": "INV1"},
        {
            "operation": "add",
            "attribute": "Goal.refs",
            "newValue": {"id": "INV1", "entityType": "inventory", "role": "exclude"},
        },
    ]


def test_goal_patch_operations_replaces_ref_when_entity_type_changes():
    """Test that a reference with a new entity type is deleted and added again."""
    existing = _existing(Goal={"types": [], "refs": [_ref("PRO2", "task")]})
    updated = _updated(goal=ProjectGoal(refs=[ProjectGoalRef(id="PRO2", entity_type="project")]))

    assert _ops(existing, updated) == [
        {"operation": "delete", "attribute": "Goal.refs", "newValue": "PRO2"},
        {
            "operation": "add",
            "attribute": "Goal.refs",
            "newValue": {"id": "PRO2", "entityType": "project"},
        },
    ]


def test_goal_patch_operations_keeps_ref_when_role_is_unset():
    """Test that a reference whose role the caller never set keeps its current role."""
    existing = _existing(Goal={"types": [], "refs": [_ref("INV1", "inventory", "include")]})
    updated = _updated(goal=ProjectGoal(refs=[ProjectGoalRef(id="INV1", entity_type="inventory")]))

    assert _ops(existing, updated) == []


def test_goal_patch_operations_carries_stored_role_when_entity_type_changes():
    """Test that a replaced reference keeps the stored role when the caller left it unset."""
    existing = _existing(Goal={"types": [], "refs": [_ref("PRO2", "task", "include")]})
    updated = _updated(goal=ProjectGoal(refs=[ProjectGoalRef(id="PRO2", entity_type="project")]))

    assert _ops(existing, updated) == [
        {"operation": "delete", "attribute": "Goal.refs", "newValue": "PRO2"},
        {
            "operation": "add",
            "attribute": "Goal.refs",
            "newValue": {"id": "PRO2", "entityType": "project", "role": "include"},
        },
    ]


def test_goal_patch_operations_clears_role_when_entity_type_changes_with_explicit_none():
    """Test that an explicit None role is not replaced by the stored role."""
    existing = _existing(Goal={"types": [], "refs": [_ref("PRO2", "task", "include")]})
    updated = _updated(
        goal=ProjectGoal(refs=[ProjectGoalRef(id="PRO2", entity_type="project", role=None)])
    )

    assert _ops(existing, updated) == [
        {"operation": "delete", "attribute": "Goal.refs", "newValue": "PRO2"},
        {
            "operation": "add",
            "attribute": "Goal.refs",
            "newValue": {"id": "PRO2", "entityType": "project"},
        },
    ]


def test_goal_patch_operations_sees_types_and_refs_appended_after_construction():
    """Test that lists appended to a goal built with only content are sent."""
    existing = _existing(Goal={"content": "Cut cost", "types": [], "refs": []})
    goal = ProjectGoal(content="Cut cost")
    goal.types.append("costOptimization")
    goal.refs.append(ProjectGoalRef(id="INV1", entity_type="inventory"))

    assert _ops(existing, _updated(goal=goal)) == [
        {"operation": "add", "attribute": "Goal.types", "newValue": "costOptimization"},
        {
            "operation": "add",
            "attribute": "Goal.refs",
            "newValue": {"id": "INV1", "entityType": "inventory"},
        },
    ]


def test_goal_patch_operations_leaves_untouched_empty_lists_alone():
    """Test that default empty lists on a goal with only content change nothing."""
    existing = _existing(Goal={"content": "Cut cost", "types": ["costOptimization"], "refs": []})

    assert _ops(existing, _updated(goal=ProjectGoal(content="Cut cost"))) == []


def test_goal_with_set_lists_marks_only_non_empty_lists():
    """Test that only appended lists count as set and the caller's goal is not changed."""
    goal = ProjectGoal(content="Cut cost")
    goal.types.append("costOptimization")

    marked = goal_with_set_lists(goal)

    assert marked.model_fields_set == {"content", "types"}
    assert goal.model_fields_set == {"content"}


def test_goal_patch_operations_ignores_surrounding_whitespace_in_content():
    """Test that content differing only by surrounding whitespace emits no operation."""
    existing = _existing(Goal={"content": "abc", "types": [], "refs": []})

    assert _ops(existing, _updated(goal=ProjectGoal(content=" abc "))) == []


def _based_ops(existing: Project, updated: Project, base: Project) -> list[dict]:
    """Build the operations when the caller read ``base`` and ``existing`` is stored now."""
    snapshot = _IntentSnapshot(project_type=base.project_type, goal=base.goal)
    return [
        op.model_dump(by_alias=True)
        for op in goal_patch_operations(existing=existing, updated=updated, base=snapshot)
    ]


def test_goal_patch_operations_keeps_a_ref_another_writer_added_after_the_read():
    """Test that a reference added by another writer after the read is not deleted."""
    base = _existing(Goal={"refs": [_ref("INV1", "inventory")]})
    stored = _existing(Goal={"refs": [_ref("INV1", "inventory"), _ref("INV3", "inventory")]})
    updated = _updated(
        goal=ProjectGoal(
            refs=[
                ProjectGoalRef(id="INV1", entity_type="inventory"),
                ProjectGoalRef(id="INV2", entity_type="inventory"),
            ]
        )
    )

    assert _based_ops(stored, updated, base) == [
        {"operation": "add", "attribute": "Goal.refs", "newValue": _ref("INV2", "inventory")}
    ]


def test_goal_patch_operations_sends_the_read_goal_text_as_old_value():
    """Test that the goal text change carries the text the caller read, not the stored text."""
    base = _existing(Goal={"content": "A"})
    stored = _existing(Goal={"content": "B"})
    updated = _updated(goal=ProjectGoal(content="C"))

    assert _based_ops(stored, updated, base) == [
        {"operation": "update", "attribute": "Goal.content", "oldValue": "A", "newValue": "C"}
    ]


def test_goal_patch_operations_sends_the_read_project_type_as_old_value():
    """Test that the project type change carries the type the caller read, not the stored type."""
    base = _existing(projectType="reformulation")
    stored = _existing(projectType="newProductDevelopment")  # another writer changed it
    updated = _updated(project_type="productExtension")

    assert _based_ops(stored, updated, base) == [
        {
            "operation": "update",
            "attribute": "projectType",
            "oldValue": "reformulation",
            "newValue": "productExtension",
        }
    ]


def test_goal_patch_operations_skips_a_project_type_already_stored():
    """Test that a project type another writer already stored as the caller wants is not sent."""
    base = _existing(projectType="reformulation")
    stored = _existing(projectType="newProductDevelopment")
    updated = _updated(project_type="newProductDevelopment")

    assert _based_ops(stored, updated, base) == []


def test_goal_patch_operations_skips_a_goal_text_already_stored():
    """Test that a goal text another writer already stored as the caller wants is not sent."""
    base = _existing(Goal={"content": "A"})
    stored = _existing(Goal={"content": "C"})
    updated = _updated(goal=ProjectGoal(content="C "))

    assert _based_ops(stored, updated, base) == []


def test_goal_patch_operations_keeps_a_type_another_writer_added_after_the_read():
    """Test that a goal type added by another writer is kept and only the caller's type is added."""
    base = _existing(Goal={"types": ["costOptimization"]})
    stored = _existing(Goal={"types": ["costOptimization", "sustainability"]})
    updated = _updated(goal=ProjectGoal(types=["costOptimization", "newMarket"]))

    assert _based_ops(stored, updated, base) == [
        {"operation": "add", "attribute": "Goal.types", "newValue": "newMarket"}
    ]


def test_goal_patch_operations_skips_removing_a_ref_another_writer_removed():
    """Test that removing a reference that is no longer stored produces no operation."""
    base = _existing(Goal={"refs": [_ref("INV1", "inventory"), _ref("INV2", "inventory")]})
    stored = _existing(Goal={"refs": [_ref("INV1", "inventory")]})
    updated = _updated(goal=ProjectGoal(refs=[ProjectGoalRef(id="INV1", entity_type="inventory")]))

    assert _based_ops(stored, updated, base) == []


def test_goal_patch_operations_skips_adding_a_ref_another_writer_added_the_same_way():
    """Test that adding a reference that is already stored with the same body produces no operation."""
    base = _existing(Goal={"refs": []})
    stored = _existing(Goal={"refs": [_ref("INV2", "inventory", "include")]})
    updated = _updated(
        goal=ProjectGoal(refs=[ProjectGoalRef(id="INV2", entity_type="inventory", role="include")])
    )

    assert _based_ops(stored, updated, base) == []


def test_goal_patch_operations_replaces_a_ref_another_writer_added_with_another_body():
    """Test that a stored reference with another role is removed before the caller's one is added."""
    base = _existing(Goal={"refs": []})
    stored = _existing(Goal={"refs": [_ref("INV2", "inventory", "include")]})
    updated = _updated(
        goal=ProjectGoal(refs=[ProjectGoalRef(id="INV2", entity_type="inventory", role="exclude")])
    )

    assert _based_ops(stored, updated, base) == [
        {"operation": "delete", "attribute": "Goal.refs", "newValue": "INV2"},
        {
            "operation": "add",
            "attribute": "Goal.refs",
            "newValue": _ref("INV2", "inventory", "exclude"),
        },
    ]


def test_goal_patch_operations_without_a_base_compares_with_the_stored_project():
    """Test that a project built by hand is compared with the stored project."""
    stored = _existing(Goal={"refs": [_ref("INV1", "inventory"), _ref("INV3", "inventory")]})
    updated = _updated(goal=ProjectGoal(refs=[ProjectGoalRef(id="INV1", entity_type="inventory")]))

    assert _ops(stored, updated) == [
        {"operation": "delete", "attribute": "Goal.refs", "newValue": "INV3"}
    ]


def _inventory_refs(start: int, count: int) -> list[dict]:
    return [_ref(f"INV{n}", "inventory") for n in range(start, start + count)]


def _inventory_goal(start: int, count: int) -> ProjectGoal:
    return ProjectGoal(
        refs=[
            ProjectGoalRef(id=f"INV{n}", entity_type="inventory")
            for n in range(start, start + count)
        ]
    )


def test_goal_patch_operations_raises_when_replacing_50_refs_with_51_others():
    """Test that a goal of 51 references is refused before any operation is returned."""
    existing = _existing(Goal={"refs": _inventory_refs(0, 50)})
    updated = _updated(goal=_inventory_goal(100, 51))

    with pytest.raises(ValueError, match="at most 50 references"):
        goal_patch_operations(existing=existing, updated=updated)


def test_goal_patch_operations_counts_a_ref_another_writer_added_toward_the_limit():
    """Test that a reference another writer added counts, so the caller's addition is refused."""
    base = _existing(Goal={"refs": _inventory_refs(0, 49)})
    stored = _existing(Goal={"refs": _inventory_refs(0, 50)})
    updated = _updated(goal=_inventory_goal(0, 49))
    updated.goal.refs.append(ProjectGoalRef(id="INV100", entity_type="inventory"))

    with pytest.raises(ValueError, match="at most 50 references"):
        _based_ops(stored, updated, base)


def test_goal_patch_operations_allows_exactly_50_refs():
    """Test that a goal that ends with exactly 50 references returns its operations."""
    existing = _existing(Goal={"refs": _inventory_refs(0, 49)})
    updated = _updated(goal=_inventory_goal(0, 49))
    updated.goal.refs.append(ProjectGoalRef(id="INV100", entity_type="inventory"))

    assert _ops(existing, updated) == [
        {"operation": "add", "attribute": "Goal.refs", "newValue": _ref("INV100", "inventory")}
    ]


# --- drop_empty_intent_values ---


def test_drop_empty_intent_values_removes_none_inside_intent_fields():
    """Test that None values of the project type and goal are left out."""
    body = {
        "description": "Coatings",
        "projectType": None,
        "Goal": {
            "content": None,
            "types": ["costOptimization"],
            "refs": [{"id": "INV1", "entityType": "inventory", "role": None}],
        },
    }

    assert drop_empty_intent_values(body) == {
        "description": "Coatings",
        "Goal": {
            "types": ["costOptimization"],
            "refs": [{"id": "INV1", "entityType": "inventory"}],
        },
    }


def test_drop_empty_intent_values_drops_a_none_goal():
    """Test that an explicit None goal is left out."""
    assert drop_empty_intent_values({"description": "Coatings", "Goal": None}) == {
        "description": "Coatings"
    }


def test_drop_empty_intent_values_keeps_other_fields_as_they_are():
    """Test that an explicit None on any other field is still sent."""
    body = {"description": "Coatings", "grid": None, "projectType": "reformulation"}

    assert drop_empty_intent_values(body) == body


def test_project_create_body_leaves_out_explicit_none_intent_values():
    """Test the create body of a project that sets intent values to None."""
    project = Project(
        description="Coatings",
        project_type=None,
        goal=ProjectGoal(
            content=None, refs=[ProjectGoalRef(id="INV1", entity_type="inventory", role=None)]
        ),
    )

    body = drop_empty_intent_values(
        project.model_dump(by_alias=True, exclude_unset=True, mode="json")
    )

    assert body == {
        "description": "Coatings",
        "Goal": {"refs": [{"id": "INV1", "entityType": "inventory"}]},
    }
