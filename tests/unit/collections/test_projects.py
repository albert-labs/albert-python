"""Unit tests for ProjectCollection private helpers.

Allowed under the patch-builder exception in OPINIONS.md: these guard
non-obvious diff behavior in ``_generate_acl_patch_operations``,
``_generate_locations_patch_operations``, and the starred-project record
matching / duplicate-star detection helpers, with no I/O to fake.
"""

import json

import pytest
import requests
import responses

from albert.collections.projects import ProjectCollection
from albert.core.shared.models.base import EntityLink
from albert.exceptions import AlbertException, BadRequestError
from albert.resources.acls import ACL, AccessControlLevel
from albert.resources.locations import Location
from albert.resources.personalization import Personalization, PersonalizationCategory
from albert.resources.projects import (
    Project,
    ProjectClass,
    ProjectGoal,
    ProjectGoalRef,
    ReferenceFormulaType,
)
from tests.unit.conftest import UNIT_BASE_URL

# --- _project_from_platform ---


def test_project_from_platform_snapshots_the_project_type_and_goal(offline_session) -> None:
    """Test that the snapshot holds the project type and goal as the platform returned them."""
    project = ProjectCollection(session=offline_session)._project_from_platform(
        {
            "description": "Coatings",
            "albertId": "PRO1",
            "projectType": "reformulation",
            "Goal": {
                "content": "Cut cost",
                "types": ["costOptimization"],
                "refs": [{"id": "INV1", "entityType": "inventory"}],
            },
        }
    )

    snapshot = project._intent_snapshot
    assert snapshot is not None
    assert snapshot.project_type == "reformulation"
    assert snapshot.goal.content == "Cut cost"
    assert snapshot.goal.types == ["costOptimization"]
    assert [ref.id for ref in snapshot.goal.refs] == ["INV1"]


def test_project_from_platform_snapshot_ignores_later_goal_changes(offline_session) -> None:
    """Test that editing the returned project's goal in place leaves the snapshot unchanged."""
    project = ProjectCollection(session=offline_session)._project_from_platform(
        {
            "description": "Coatings",
            "albertId": "PRO1",
            "Goal": {
                "content": "Cut cost",
                "types": [],
                "refs": [{"id": "INV1", "entityType": "inventory"}],
            },
        }
    )

    project.goal.content = "Cut cost by 10%"
    project.goal.refs.append(ProjectGoalRef(id="INV2", entity_type="inventory"))

    snapshot = project._intent_snapshot
    assert snapshot.goal.content == "Cut cost"
    assert [ref.id for ref in snapshot.goal.refs] == ["INV1"]


def test_project_from_platform_snapshots_no_goal_as_none(offline_session) -> None:
    """Test that a project without a goal gets a snapshot whose goal is None."""
    project = ProjectCollection(session=offline_session)._project_from_platform(
        {"description": "Coatings", "albertId": "PRO1"}
    )

    snapshot = project._intent_snapshot
    assert snapshot is not None
    assert snapshot.project_type is None
    assert snapshot.goal is None


# --- _build_patch_sends ---


def test_build_patch_sends_splits_main_operations_into_chunks_in_order() -> None:
    """Test that 101 operations go out as two chunks of 100 and 1, in order."""
    url = f"{UNIT_BASE_URL}/api/v3/projects/PRO1"
    operations = [
        {"attribute": "Goal.types", "operation": "add", "newValue": f"t{n}"} for n in range(101)
    ]

    sends = ProjectCollection._build_patch_sends(
        url=url,
        patch_payload={"data": operations},
        location_removals=[],
        acl_operations=[],
    )

    assert [(send_url, len(body["data"])) for send_url, body in sends] == [(url, 100), (url, 1)]
    assert [op for _, body in sends for op in body["data"]] == operations


def test_build_patch_sends_orders_main_then_location_removal_then_acl() -> None:
    """Test that main changes go first, then each location removal, then the access changes."""
    url = f"{UNIT_BASE_URL}/api/v3/projects/PRO1"
    main = {"attribute": "description", "operation": "update", "newValue": "Coatings"}
    acl = {"operation": "add", "id": "USR1"}

    sends = ProjectCollection._build_patch_sends(
        url=url,
        patch_payload={"data": [main]},
        location_removals=["LOC2", "LOC3"],
        acl_operations=[acl],
    )

    assert sends == [
        (url, {"data": [main]}),
        (url, {"data": [{"attribute": "locationId", "operation": "delete", "oldValue": "LOC2"}]}),
        (url, {"data": [{"attribute": "locationId", "operation": "delete", "oldValue": "LOC3"}]}),
        (f"{url}/acl", {"data": [acl]}),
    ]


def test_build_patch_sends_returns_nothing_when_there_is_nothing_to_send() -> None:
    """Test that no operations, removals or access changes produce no sends."""
    sends = ProjectCollection._build_patch_sends(
        url=f"{UNIT_BASE_URL}/api/v3/projects/PRO1",
        patch_payload={"data": []},
        location_removals=[],
        acl_operations=[],
    )

    assert sends == []


# --- _generate_acl_patch_operations ---


def test_no_acl_changes_emit_no_ops(offline_session) -> None:
    """Test that identical ACL lists produce no operations."""
    existing = [ACL(id="USR1", fgc=AccessControlLevel.PROJECT_EDITOR)]
    updated = [ACL(id="USR1", fgc=AccessControlLevel.PROJECT_EDITOR)]

    ops = ProjectCollection(session=offline_session)._generate_acl_patch_operations(
        existing=existing, updated=updated
    )

    assert ops == []


def test_both_none_emit_no_ops(offline_session) -> None:
    """Test that both ACL lists being None (unset) produces no operations."""
    ops = ProjectCollection(session=offline_session)._generate_acl_patch_operations(
        existing=None, updated=None
    )

    assert ops == []


def test_new_acl_entry_emits_add_op_with_full_dump(offline_session) -> None:
    """Test that a newly added ACL entry emits a single add op with the full entry."""
    existing: list[ACL] = []
    updated = [ACL(id="USR1", fgc=AccessControlLevel.PROJECT_VIEWER)]

    ops = ProjectCollection(session=offline_session)._generate_acl_patch_operations(
        existing=existing, updated=updated
    )

    assert ops == [
        {
            "attribute": "ACL",
            "operation": "add",
            "newValue": [{"id": "USR1", "fgc": "ProjectViewer"}],
        }
    ]


def test_removed_acl_entry_emits_delete_op_with_id_only(offline_session) -> None:
    """Test that a removed ACL entry emits a delete op carrying only its id."""
    existing = [ACL(id="USR1", fgc=AccessControlLevel.PROJECT_VIEWER)]
    updated: list[ACL] = []

    ops = ProjectCollection(session=offline_session)._generate_acl_patch_operations(
        existing=existing, updated=updated
    )

    assert ops == [
        {
            "attribute": "ACL",
            "operation": "delete",
            "oldValue": [{"id": "USR1"}],
        }
    ]


def test_changed_fgc_on_existing_entry_emits_fgc_update(offline_session) -> None:
    """Test that changing an existing entry's access level emits a per-id fgc update."""
    existing = [ACL(id="USR1", fgc=AccessControlLevel.PROJECT_VIEWER)]
    updated = [ACL(id="USR1", fgc=AccessControlLevel.PROJECT_EDITOR)]

    ops = ProjectCollection(session=offline_session)._generate_acl_patch_operations(
        existing=existing, updated=updated
    )

    assert ops == [
        {
            "attribute": "fgc",
            "id": "USR1",
            "operation": "update",
            "oldValue": "ProjectViewer",
            "newValue": "ProjectEditor",
        }
    ]


def test_unset_fgc_on_existing_entry_emits_no_op(offline_session) -> None:
    """Test that an existing entry with no role supplied keeps its stored role."""
    existing = [ACL(id="USR1", fgc=AccessControlLevel.PROJECT_VIEWER)]
    updated = [ACL(id="USR1")]

    ops = ProjectCollection(session=offline_session)._generate_acl_patch_operations(
        existing=existing, updated=updated
    )

    assert ops == []


def test_explicit_none_fgc_on_existing_entry_is_rejected(offline_session) -> None:
    """Test that clearing an existing role is rejected with guidance to remove the entry."""
    existing = [ACL(id="USR1", fgc=AccessControlLevel.PROJECT_VIEWER)]
    updated = [ACL(id="USR1", fgc=None)]

    with pytest.raises(ValueError, match="remove the ACL entry"):
        ProjectCollection(session=offline_session)._generate_acl_patch_operations(
            existing=existing, updated=updated
        )


@pytest.mark.parametrize("updated", [ACL(id="USR2"), ACL(id="USR2", fgc=None)])
def test_new_acl_entry_without_fgc_is_rejected(offline_session, updated) -> None:
    """Test that adding an ACL entry without a role is rejected."""
    existing = [ACL(id="USR1", fgc=AccessControlLevel.PROJECT_VIEWER)]

    with pytest.raises(ValueError, match="requires an fgc"):
        ProjectCollection(session=offline_session)._generate_acl_patch_operations(
            existing=existing, updated=[existing[0], updated]
        )


def test_unchanged_fgc_on_existing_entry_emits_no_op(offline_session) -> None:
    """Test that an entry present in both lists with the same fgc emits no operation."""
    existing = [
        ACL(id="USR1", fgc=AccessControlLevel.PROJECT_VIEWER),
        ACL(id="USR2", fgc=AccessControlLevel.PROJECT_OWNER),
    ]
    updated = [
        ACL(id="USR1", fgc=AccessControlLevel.PROJECT_VIEWER),
        ACL(id="USR2", fgc=AccessControlLevel.PROJECT_OWNER),
    ]

    ops = ProjectCollection(session=offline_session)._generate_acl_patch_operations(
        existing=existing, updated=updated
    )

    assert ops == []


def test_add_delete_and_update_combine_in_one_call(offline_session) -> None:
    """Test a mixed add/delete/update ACL diff emits one op per change kind."""
    existing = [
        ACL(id="USR1", fgc=AccessControlLevel.PROJECT_VIEWER),
        ACL(id="USR2", fgc=AccessControlLevel.PROJECT_OWNER),
    ]
    updated = [
        ACL(id="USR1", fgc=AccessControlLevel.PROJECT_EDITOR),  # changed
        ACL(id="USR3", fgc=AccessControlLevel.PROJECT_VIEWER),  # added
        # USR2 removed
    ]

    ops = ProjectCollection(session=offline_session)._generate_acl_patch_operations(
        existing=existing, updated=updated
    )

    add_ops = [op for op in ops if op["operation"] == "add"]
    delete_ops = [op for op in ops if op["operation"] == "delete"]
    update_ops = [op for op in ops if op["operation"] == "update"]

    assert add_ops == [
        {
            "attribute": "ACL",
            "operation": "add",
            "newValue": [{"id": "USR3", "fgc": "ProjectViewer"}],
        }
    ]
    assert delete_ops == [
        {
            "attribute": "ACL",
            "operation": "delete",
            "oldValue": [{"id": "USR2"}],
        }
    ]
    assert update_ops == [
        {
            "attribute": "fgc",
            "id": "USR1",
            "operation": "update",
            "oldValue": "ProjectViewer",
            "newValue": "ProjectEditor",
        }
    ]


def test_none_fgc_on_both_sides_emits_no_op(offline_session) -> None:
    """Test that an entry with fgc unset on both sides emits no fgc update."""
    existing = [ACL(id="USR1", fgc=None)]
    updated = [ACL(id="USR1", fgc=None)]

    ops = ProjectCollection(session=offline_session)._generate_acl_patch_operations(
        existing=existing, updated=updated
    )

    assert ops == []


def test_unchanged_locations_emit_no_ops() -> None:
    """Test that identical location ids, regardless of order, produce no operations."""
    add_operation, removals = ProjectCollection._generate_locations_patch_operations(
        existing=[EntityLink(id="LOC1"), EntityLink(id="LOC2")],
        updated=[EntityLink(id="LOC2"), EntityLink(id="LOC1")],
    )

    assert add_operation is None
    assert removals == []


def test_both_locations_none_emit_no_ops() -> None:
    """Test that both location lists being None (unset) produces no operations."""
    add_operation, removals = ProjectCollection._generate_locations_patch_operations(
        existing=None, updated=None
    )

    assert add_operation is None
    assert removals == []


def test_new_locations_emit_single_add_op() -> None:
    """Test that added locations emit one add op with id objects in updated order."""
    add_operation, removals = ProjectCollection._generate_locations_patch_operations(
        existing=[EntityLink(id="LOC1")],
        updated=[EntityLink(id="LOC1"), EntityLink(id="LOC2"), EntityLink(id="LOC3")],
    )

    assert add_operation is not None
    assert add_operation.model_dump(mode="json", by_alias=True) == {
        "attribute": "locations",
        "operation": "add",
        "newValue": [{"id": "LOC2"}, {"id": "LOC3"}],
    }
    assert removals == []


def test_removed_locations_are_returned_individually() -> None:
    """Test that each removed location id is returned on its own."""
    add_operation, removals = ProjectCollection._generate_locations_patch_operations(
        existing=[EntityLink(id="LOC1"), EntityLink(id="LOC2")],
        updated=[EntityLink(id="LOC1")],
    )

    assert add_operation is None
    assert removals == ["LOC2"]


def test_changed_location_emits_add_and_removal() -> None:
    """Test that swapping one location for another emits an add and a removal."""
    add_operation, removals = ProjectCollection._generate_locations_patch_operations(
        existing=[EntityLink(id="LOC1")],
        updated=[EntityLink(id="LOC2")],
    )

    assert add_operation is not None
    assert add_operation.model_dump(mode="json", by_alias=True) == {
        "attribute": "locations",
        "operation": "add",
        "newValue": [{"id": "LOC2"}],
    }
    assert removals == ["LOC1"]


def test_removing_all_locations_raises() -> None:
    """Test that a project cannot be left without locations."""
    with pytest.raises(ValueError, match="keep at least one location"):
        ProjectCollection._generate_locations_patch_operations(
            existing=[EntityLink(id="LOC1"), EntityLink(id="LOC2")],
            updated=None,
        )


def test_location_without_id_raises() -> None:
    """Test that a location missing its id is rejected."""
    with pytest.raises(ValueError, match="must have an id"):
        ProjectCollection._generate_locations_patch_operations(
            existing=[EntityLink(id="LOC1")],
            updated=[
                EntityLink(id="LOC1"),
                Location(name="No id", latitude=1, longitude=1, address="a"),
            ],
        )


def test_duplicate_location_ids_raise() -> None:
    """Test that duplicate location ids are rejected."""
    with pytest.raises(ValueError, match="Duplicate location ids"):
        ProjectCollection._generate_locations_patch_operations(
            existing=[EntityLink(id="LOC1")],
            updated=[EntityLink(id="LOC1"), EntityLink(id="LOC2"), EntityLink(id="LOC2")],
        )


def test_project_class_change_emits_update_op(offline_session) -> None:
    """Test that changing project_class emits an update op under the class alias."""
    existing = Project(description="proj", project_class=ProjectClass.PRIVATE)
    updated = Project(description="proj", project_class=ProjectClass.SHARED)

    payload = ProjectCollection(session=offline_session)._generate_patch_payload(
        existing=existing, updated=updated
    )

    assert payload.model_dump(mode="json", by_alias=True)["data"] == [
        {
            "attribute": "class",
            "operation": "update",
            "oldValue": "private",
            "newValue": "shared",
        }
    ]


def test_project_type_and_goal_are_left_to_their_own_helper(offline_session) -> None:
    """Test that the general differ emits nothing for project_type and goal."""
    existing = Project(description="proj", project_type="reformulation")
    updated = Project(
        description="proj",
        project_type="newProductDevelopment",
        goal=ProjectGoal(content="Cut cost"),
    )

    payload = ProjectCollection(session=offline_session)._generate_patch_payload(
        existing=existing, updated=updated
    )

    assert payload.data == []


def test_reference_formula_path_in_project() -> None:
    """Test reference formula path with a sheet ID formats sheet key segment."""
    path = ProjectCollection._reference_formula_path(
        project_id="PRO123",
        sheet_id="WKS456",
        inventory_id="INV789",
    )
    assert path == "/api/v3/projects/PRO123/referenceFormulas/WKS456/INV789"


def test_reference_formula_path_linked() -> None:
    """Test reference formula path without a sheet ID maps to external segment."""
    path = ProjectCollection._reference_formula_path(
        project_id="PRO123",
        sheet_id=None,
        inventory_id="INV789",
    )
    assert path == "/api/v3/projects/PRO123/referenceFormulas/external/INV789"


def test_in_project_reference_formula_payload() -> None:
    """Test in-project reference formula payload contains required sheet and parent."""
    payload = ProjectCollection._in_project_reference_formula_payload(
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
    """Test linked reference formula payload omits worksheetId and flags external."""
    payload = ProjectCollection._linked_reference_formula_payload(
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
    """Test reference formula payloads tolerate arbitrary string type designations."""
    in_project = ProjectCollection._in_project_reference_formula_payload(
        project_id="PRO123",
        sheet_id="WKS456",
        inventory_id="INV789",
        reference_formula_type="CustomBaseline",
    )
    assert in_project["referenceFormulaType"] == "CustomBaseline"

    linked = ProjectCollection._linked_reference_formula_payload(
        parent_project_id="PRO456",
        inventory_id="INV789",
        reference_formula_type="CustomBaseline",
    )
    assert linked["referenceFormulaType"] == "CustomBaseline"


@pytest.mark.parametrize(
    "project_id, sheet_id, linked_only, match",
    [
        (None, "WKS123", False, "sheet_id and linked_only require project_id"),
        (None, None, True, "sheet_id and linked_only require project_id"),
        ("PRO123", "WKS123", True, "sheet_id and linked_only are mutually exclusive"),
    ],
)
def test_get_all_reference_formulas_argument_validation(
    offline_session, project_id, sheet_id, linked_only, match
) -> None:
    """Test get_all_reference_formulas enforces argument exclusivity and requirements."""
    collection = ProjectCollection(session=offline_session)
    with pytest.raises(ValueError, match=match):
        collection.get_all_reference_formulas(
            project_id=project_id,
            sheet_id=sheet_id,
            linked_only=linked_only,
        )


@responses.activate
def test_set_reference_formula_wire(offline_session) -> None:
    """Test set_reference_formula sends expected POST body and parses response."""
    responses.post(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas",
        json={
            "projectId": "PRO123",
            "worksheetId": "WKS456",
            "inventoryId": "INV789",
            "inventoryName": "Formula A",
            "parentProjectId": "PRO123",
            "isExternalFormula": False,
            "referenceFormulaType": "Original",
        },
        status=200,
    )
    collection = ProjectCollection(session=offline_session)
    rf = collection.set_reference_formula(
        project_id="PRO123",
        sheet_id="WKS456",
        inventory_id="INV789",
        reference_formula_type=ReferenceFormulaType.ORIGINAL,
    )
    assert len(responses.calls) == 1
    call = responses.calls[0]
    assert call.request.method == "POST"
    assert json.loads(call.request.body) == {
        "worksheetId": "WKS456",
        "parentProjectId": "PRO123",
        "inventoryId": "INV789",
        "isExternalFormula": False,
        "referenceFormulaType": "Original",
    }
    assert rf.project_id == "PRO123"
    assert rf.sheet_id == "WKS456"
    assert rf.inventory_id == "INV789"
    assert rf.reference_formula_type == "Original"
    assert rf.is_external_formula is False


@responses.activate
def test_link_reference_formula_wire(offline_session) -> None:
    """Test link_reference_formula sends expected POST body without worksheetId."""
    responses.post(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas",
        json={
            "projectId": "PRO123",
            "inventoryId": "INV789",
            "parentProjectId": "PRO456",
            "isExternalFormula": True,
            "referenceFormulaType": "Control",
        },
        status=200,
    )
    collection = ProjectCollection(session=offline_session)
    rf = collection.link_reference_formula(
        project_id="PRO123",
        parent_project_id="PRO456",
        inventory_id="INV789",
        reference_formula_type=ReferenceFormulaType.CONTROL,
    )
    assert len(responses.calls) == 1
    call = responses.calls[0]
    assert call.request.method == "POST"
    assert json.loads(call.request.body) == {
        "parentProjectId": "PRO456",
        "inventoryId": "INV789",
        "isExternalFormula": True,
        "referenceFormulaType": "Control",
    }
    assert rf.project_id == "PRO123"
    assert rf.sheet_id is None
    assert rf.parent_project_id == "PRO456"
    assert rf.is_external_formula is True


@responses.activate
def test_get_all_reference_formulas_tenant_wide_no_limit(offline_session) -> None:
    """Test get_all_reference_formulas tenant-wide route sends no query parameters."""
    responses.get(
        f"{UNIT_BASE_URL}/api/v3/projects/referenceFormulas",
        json={
            "total": 1,
            "Items": [
                {
                    "projectId": "PRO123",
                    "worksheetId": "WKS456",
                    "inventoryId": "INV789",
                    "isExternalFormula": False,
                    "referenceFormulaType": "Original",
                }
            ],
        },
    )
    collection = ProjectCollection(session=offline_session)
    items = list(collection.get_all_reference_formulas())
    assert len(items) == 1
    assert len(responses.calls) == 1
    call = responses.calls[0]
    assert call.request.method == "GET"
    assert "limit" not in (call.request.params or {})


@responses.activate
def test_get_all_reference_formulas_project_scoped_filters(offline_session) -> None:
    """Test get_all_reference_formulas passes sheet_id or external query param."""
    responses.get(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas",
        json={"Items": []},
    )
    responses.get(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas",
        json={"Items": []},
    )
    collection = ProjectCollection(session=offline_session)

    # sheet_id filter
    list(collection.get_all_reference_formulas(project_id="PRO123", sheet_id="WKS456"))
    assert responses.calls[0].request.params == {"worksheetId": "WKS456"}

    # linked_only filter
    list(collection.get_all_reference_formulas(project_id="PRO123", linked_only=True))
    assert responses.calls[1].request.params == {"worksheetId": "external"}


@responses.activate
def test_update_reference_formula_type_wire(offline_session) -> None:
    """Test update_reference_formula_type sends PATCH datum and returns hydrated ReferenceFormula."""
    responses.patch(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas/WKS456/INV789",
        status=204,
    )
    responses.get(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas",
        json={
            "Items": [
                {
                    "projectId": "PRO123",
                    "worksheetId": "WKS456",
                    "inventoryId": "INV789",
                    "inventoryName": "Formula A",
                    "parentProjectId": "PRO123",
                    "isExternalFormula": False,
                    "referenceFormulaType": "Leading",
                }
            ]
        },
    )
    responses.patch(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas/external/INV789",
        status=204,
    )
    responses.get(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas",
        json={
            "Items": [
                {
                    "projectId": "PRO123",
                    "inventoryId": "INV789",
                    "inventoryName": "Formula External",
                    "parentProjectId": "PRO456",
                    "isExternalFormula": True,
                    "referenceFormulaType": "CustomType",
                }
            ]
        },
    )
    collection = ProjectCollection(session=offline_session)

    # With expected_type on sheet formula
    rf1 = collection.update_reference_formula_type(
        project_id="PRO123",
        sheet_id="WKS456",
        inventory_id="INV789",
        reference_formula_type=ReferenceFormulaType.LEADING,
        expected_type=ReferenceFormulaType.ORIGINAL,
    )
    call1 = responses.calls[0]
    assert json.loads(call1.request.body) == {
        "operation": "update",
        "attribute": "referenceFormulaType",
        "newValue": "Leading",
        "oldValue": "Original",
    }
    assert rf1.reference_formula_type == "Leading"
    assert rf1.sheet_id == "WKS456"
    assert rf1.inventory_name == "Formula A"
    assert rf1.parent_project_id == "PRO123"
    assert rf1.is_external_formula is False

    # Linked formula (no sheet_id) without expected_type preserves external parent_project_id
    rf2 = collection.update_reference_formula_type(
        project_id="PRO123",
        inventory_id="INV789",
        reference_formula_type="CustomType",
    )
    call2 = responses.calls[2]
    assert json.loads(call2.request.body) == {
        "operation": "update",
        "attribute": "referenceFormulaType",
        "newValue": "CustomType",
    }
    assert rf2.reference_formula_type == "CustomType"
    assert rf2.sheet_id is None
    assert rf2.inventory_name == "Formula External"
    assert rf2.parent_project_id == "PRO456"
    assert rf2.is_external_formula is True


@responses.activate
def test_update_reference_formula_type_fallback_on_get_error(offline_session) -> None:
    """Test update_reference_formula_type falls back to constructed model when fetch fails."""
    responses.patch(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas/WKS456/INV789",
        status=204,
    )
    responses.get(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas",
        status=500,
        json={"error": "Internal error"},
    )
    collection = ProjectCollection(session=offline_session)
    rf = collection.update_reference_formula_type(
        project_id="PRO123",
        sheet_id="WKS456",
        inventory_id="INV789",
        reference_formula_type=ReferenceFormulaType.LEADING,
    )
    assert rf.reference_formula_type == "Leading"
    assert rf.sheet_id == "WKS456"
    assert rf.project_id == "PRO123"


@responses.activate
def test_delete_reference_formula_wire(offline_session) -> None:
    """Test delete_reference_formula sends DELETE to expected paths."""
    responses.delete(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas/WKS456/INV789",
        status=204,
    )
    responses.delete(
        f"{UNIT_BASE_URL}/api/v3/projects/PRO123/referenceFormulas/external/INV789",
        status=204,
    )
    collection = ProjectCollection(session=offline_session)

    collection.delete_reference_formula(
        project_id="PRO123",
        sheet_id="WKS456",
        inventory_id="INV789",
    )
    assert responses.calls[0].request.method == "DELETE"

    collection.delete_reference_formula(
        project_id="PRO123",
        inventory_id="INV789",
    )
    assert responses.calls[1].request.method == "DELETE"


def test_starred_record_ids_match_project_case_insensitively() -> None:
    """Test that starred-record lookup matches the project ID regardless of case."""
    records = [
        Personalization(
            id="USP1", category=PersonalizationCategory.STARRED_PROJECTS, saved_id="PRO1"
        ),
        Personalization(
            id="USP2", category=PersonalizationCategory.STARRED_PROJECTS, saved_id="pro2"
        ),
        Personalization(
            id="USP3", category=PersonalizationCategory.STARRED_PROJECTS, saved_id="PRO2"
        ),
    ]

    ids = ProjectCollection._starred_record_ids(records=records, project_id="PRO2")

    assert ids == ["USP2", "USP3"]


def test_starred_record_ids_empty_when_project_not_starred() -> None:
    """Test that an unstarred project yields no record IDs, so unstar does nothing."""
    records = [
        Personalization(
            id="USP1", category=PersonalizationCategory.STARRED_PROJECTS, saved_id="PRO1"
        ),
        Personalization(category=PersonalizationCategory.STARRED_PROJECTS, saved_id="PRO2"),
    ]

    ids = ProjectCollection._starred_record_ids(records=records, project_id="PRO2")

    assert ids == []


def _bad_request(body: object) -> BadRequestError:
    request = requests.Request("POST", f"{UNIT_BASE_URL}/api/v3/personalization").prepare()
    response = requests.Response()
    response.status_code = 400
    response.request = request
    response._content = json.dumps(body).encode()
    return BadRequestError(response)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"title": "Bad Request", "errors": [{"msg": "savedId already exist"}]}, True),
        ({"title": "Bad Request", "errors": [{"msg": "projectId PRO1 does not exist"}]}, False),
        ({"title": "Bad Request"}, False),
    ],
)
def test_is_already_starred_error(body: object, expected: bool) -> None:
    """Test that only the duplicate-star error is recognized as already starred."""
    assert ProjectCollection._is_already_starred_error(_bad_request(body)) is expected


# --- parse_reference_projects ---


def test_parse_reference_projects_raises_without_items():
    """Test that an answer without an Items list raises instead of returning an empty list."""
    with pytest.raises(AlbertException, match="Items"):
        ProjectCollection._parse_reference_projects({"total": 0}, project_id="PRO1")


@pytest.mark.parametrize("items", ["", None])
def test_parse_reference_projects_raises_when_items_is_not_a_list(items):
    """Test that an Items value that is not a list raises instead of being read as empty."""
    with pytest.raises(AlbertException, match="missing or not a list"):
        ProjectCollection._parse_reference_projects({"Items": items}, project_id="PRO1")


def test_parse_reference_projects_sets_the_project_id_on_each_item():
    """Test that each item carries the project that holds the references."""
    payload = {"Items": [{"refProjectId": "PRO2", "origin": "user"}]}

    parsed = ProjectCollection._parse_reference_projects(payload, project_id="PRO1")

    assert [(r.project_id, r.ref_project_id, r.origin) for r in parsed] == [
        ("PRO1", "PRO2", "user")
    ]
