import pytest
from pydantic import ValidationError

from albert.resources.projects import (
    GoalRefEntityType,
    GoalRefRole,
    Project,
    ProvenanceEntry,
    ProvenanceOrigin,
    ReferenceFormula,
    ReferenceFormulaType,
    ReferenceProject,
    ReferenceProjectOrigin,
)


@pytest.mark.parametrize(
    "raw_status, expected",
    [
        ("ACTIVE", "active"),
        ("Active", "active"),
        ("closed - success", "closed - success"),
        (None, None),
    ],
)
def test_project_status_validator_lowercases_strings(raw_status, expected):
    """Test Project.status lowercases string input and passes through non-string values."""
    project = Project(description="Test project", status=raw_status)
    assert project.status == expected


def test_project_status_excluded_from_dump():
    """Test Project.status stays out of the wire payload despite being settable."""
    project = Project(description="Test project", status="Active")
    dumped = project.model_dump(by_alias=True, mode="json", exclude_none=True)
    assert "status" not in dumped


def test_reference_formula_wire_deserialization():
    """Test ReferenceFormula deserializes wire camelCase fields correctly."""
    wire_data = {
        "projectId": "PRO123",
        "worksheetId": "WKS456",
        "inventoryId": "INV789",
        "inventoryName": "Water Base A",
        "parentProjectId": "PRO123",
        "isExternalFormula": False,
        "referenceFormulaType": "Original",
    }
    rf = ReferenceFormula.model_validate(wire_data)
    assert rf.project_id == "PRO123"
    assert rf.sheet_id == "WKS456"
    assert rf.inventory_id == "INV789"
    assert rf.inventory_name == "Water Base A"
    assert rf.parent_project_id == "PRO123"
    assert rf.is_external_formula is False
    assert rf.reference_formula_type == "Original"


def test_reference_formula_linked_deserialization_omitted_sheet():
    """Test linked ReferenceFormula parses cleanly when worksheetId is absent."""
    wire_data = {
        "projectId": "PRO123",
        "inventoryId": "INV789",
        "parentProjectId": "PRO456",
        "isExternalFormula": True,
        "referenceFormulaType": ReferenceFormulaType.CONTROL,
    }
    rf = ReferenceFormula.model_validate(wire_data)
    assert rf.project_id == "PRO123"
    assert rf.sheet_id is None
    assert rf.inventory_name is None
    assert rf.parent_project_id == "PRO456"
    assert rf.is_external_formula is True
    assert rf.reference_formula_type == "Control"


def test_reference_formula_custom_type_string_accepted():
    """Test ReferenceFormula accepts custom non-enum designation strings."""
    rf = ReferenceFormula(
        project_id="PRO123",
        inventory_id="INV789",
        is_external_formula=False,
        reference_formula_type="CustomBaseline",
    )
    assert rf.reference_formula_type == "CustomBaseline"
    dumped = rf.model_dump(by_alias=True, mode="json", exclude_none=True)
    assert dumped["referenceFormulaType"] == "CustomBaseline"
    assert dumped["projectId"] == "PRO123"
    assert dumped["inventoryId"] == "INV789"


# --- project intent fields ---

_INTENT_WIRE = {
    "description": "Coatings",
    "albertId": "PRO1",
    "projectType": "reformulation",
    "Goal": {
        "content": "Cut cost",
        "types": ["costOptimization"],
        "refs": [{"id": "INV1", "entityType": "inventory", "role": "include"}],
    },
    "Provenance": {
        "projectType": {
            "origin": "user",
            "confirmedBy": "USR1",
            "confirmedAt": "2026-01-01T09:21:06.161Z",
        },
        "Goal": {"content": {"origin": "agent"}},
    },
}


def test_project_parses_project_intent_fields():
    """Test that a project with a type, goal and provenance parses into typed values."""
    project = Project.model_validate(_INTENT_WIRE)

    assert project.project_type == "reformulation"
    assert project.goal.content == "Cut cost"
    assert project.goal.types == ["costOptimization"]
    assert project.goal.refs[0].id == "INV1"
    assert project.goal.refs[0].entity_type == GoalRefEntityType.INVENTORY
    assert project.goal.refs[0].role == GoalRefRole.INCLUDE
    assert project.provenance.project_type.origin == ProvenanceOrigin.USER
    assert project.provenance.project_type.confirmed_by == "USR1"
    assert project.provenance.goal.content.origin == ProvenanceOrigin.AGENT
    assert project.provenance.goal.content.confirmed_at is None


def test_provenance_entry_rejects_an_invalid_user_id():
    """Test that a confirmedBy value with the ID prefix of another record is rejected."""
    with pytest.raises(ValidationError):
        ProvenanceEntry.model_validate({"origin": "user", "confirmedBy": "INV1"})


def test_project_without_project_intent_fields_parses():
    """Test that a project from before the intent fields parses with them empty."""
    project = Project.model_validate({"description": "Coatings", "albertId": "PRO1"})

    assert project.project_type is None
    assert project.goal is None
    assert project.provenance is None


def test_project_provenance_is_not_in_the_dump():
    """Test that the read-only provenance stays out of what is sent to the platform."""
    project = Project.model_validate(_INTENT_WIRE)

    dumped = project.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert "Provenance" not in dumped
    assert dumped["projectType"] == "reformulation"
    assert dumped["Goal"] == _INTENT_WIRE["Goal"]


def test_project_create_dump_omits_unset_intent_fields():
    """Test that a project built without intent fields dumps the same body as before."""
    project = Project(description="Coatings")

    assert project.model_dump(by_alias=True, mode="json", exclude_unset=True) == {
        "description": "Coatings"
    }


def test_project_goal_ref_tolerates_unlisted_values():
    """Test that an entity type or role the SDK does not list parses as a plain string."""
    project = Project.model_validate(
        {
            "description": "Coatings",
            "Goal": {"refs": [{"id": "X1", "entityType": "newKind", "role": "newRole"}]},
        }
    )

    assert project.goal.refs[0].entity_type == "newKind"
    assert project.goal.refs[0].role == "newRole"


# --- reference projects ---


def test_reference_project_parses_a_list_entry():
    """Test that a list entry without a project id or status parses."""
    reference = ReferenceProject.model_validate(
        {
            "refProjectId": "PRO2",
            "origin": "formula",
            "Created": {"by": "USR1", "at": "2026-01-01T09:21:06.161Z"},
        }
    )

    assert reference.ref_project_id == "PRO2"
    assert reference.origin == ReferenceProjectOrigin.FORMULA
    assert reference.project_id is None
    assert reference.created.by == "USR1"


def test_provenance_origin_tolerates_unlisted_value():
    """Test that a provenance origin the SDK does not list parses as a plain string."""
    project = Project.model_validate(
        {"description": "Coatings", "Provenance": {"projectType": {"origin": "automation"}}}
    )

    assert project.provenance.project_type.origin == "automation"


def test_reference_project_origin_tolerates_unlisted_value():
    """Test that a reference origin the SDK does not list parses as a plain string."""
    reference = ReferenceProject.model_validate({"refProjectId": "PRO2", "origin": "import"})

    assert reference.origin == "import"
