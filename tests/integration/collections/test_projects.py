from contextlib import contextmanager, suppress

import pytest

from albert.client import Albert
from albert.core.shared.models.base import EntityLink
from albert.exceptions import BadRequestError, ConflictError, NotFoundError
from albert.resources.acls import ACL, AccessControlLevel
from albert.resources.attachments import Attachment
from albert.resources.inventory import InventoryCategory, InventoryItem
from albert.resources.locations import Location
from albert.resources.projects import (
    DocumentSearchItem,
    GoalRefEntityType,
    GoalRefRole,
    Project,
    ProjectGoal,
    ProjectGoalRef,
    ProjectSearchItem,
    ProvenanceOrigin,
    ReferenceFormula,
    ReferenceFormulaType,
    ReferenceProjectOrigin,
)
from tests.utils.wait import poll_until

pytestmark = pytest.mark.xdist_group("projects")


@contextmanager
def skip_when_project_intent_off(*, new_fields: tuple[str, ...], reference_route: bool = False):
    """Skip the test when project intent is not available.

    Skips when the feature is not enabled for the tenant. It also skips on an
    "additional properties" 400, but only when the error lists as many of them as
    ``new_fields``. The platform does not name the property, it adds one entry per
    unknown top-level property. One entry more means the SDK sent another unknown
    field, and the test fails.

    Parameters
    ----------
    new_fields : tuple[str, ...]
        The new top-level wire fields this call sends, for example
        ``("projectType", "Goal")``. Pass ``()`` for a call that sends none, so the
        additional-properties skip cannot fire.
    reference_route : bool
        Set for calls to the reference project route. An HTML 404 from that route
        means the environment does not have it yet.
    """
    try:
        yield
    except BadRequestError as e:
        if "not enabled" in str(e):
            pytest.skip(f"project intent is not enabled on this tenant: {e}")
        if new_fields and str(e).count("additional properties") == len(new_fields):
            pytest.skip(f"this environment does not know the project intent fields: {e}")
        raise
    except NotFoundError as e:
        # An unknown route answers with an HTML page. A missing record answers with JSON.
        if reference_route and "<!DOCTYPE html>" in str(e):
            pytest.skip("this environment does not have the reference project route")
        raise


def assert_valid_project_items(returned_list: list, entity_type: type = Project):
    """Assert that project items are valid and correctly typed."""
    assert returned_list, "Expected at least one project"
    for item in returned_list[:50]:
        assert isinstance(item, entity_type)
        assert isinstance(item.description, str)
        assert isinstance(item.id, str) and item.id


def test_project_get_all(client: Albert, seed_prefix: str, seeded_projects: list[Project]):
    """Test get_all returns hydrated Project items."""
    expected = client.projects.get_by_id(id=seeded_projects[0].id)
    assert expected.state is not None
    project_list = poll_until(
        lambda: [
            project
            for project in client.projects.get_all(
                text=seed_prefix,
                status=[expected.state],
                max_items=100,
            )
            if project.id == expected.id
        ],
        timeout=120.0,
    )
    assert_valid_project_items(project_list, Project)


def test_project_search_basic(client: Albert, seed_prefix: str, seeded_projects: list[Project]):
    """Test search returns ProjectSearchItem items."""
    seeded_ids = {project.id for project in seeded_projects}
    project_list = poll_until(
        lambda: [
            project
            for project in client.projects.search(text=seed_prefix, max_items=100)
            if project.id in seeded_ids
        ]
    )
    assert_valid_project_items(project_list, ProjectSearchItem)


def test_project_search_with_source_field_keeps_results_readable(
    client: Albert, seed_prefix: str, seeded_projects: list[Project]
):
    """Test that a field selection of only the ID still returns each project's description."""
    seeded = {project.id: project for project in seeded_projects}
    hits = poll_until(
        lambda: [
            project
            for project in client.projects.search(
                text=seed_prefix, source_field=["albertId"], max_items=100
            )
            if project.id in seeded
        ]
    )
    assert hits, "Expected seeded projects in the narrowed search results"

    for project in hits:
        assert project.description == seeded[project.id].description


def test_project_search_filtered(client: Albert, seeded_projects: list[Project]):
    """Test search with status filter."""
    expected = client.projects.get_by_id(id=seeded_projects[0].id)
    assert expected.state is not None
    advanced_list = poll_until(
        lambda: [
            project
            for project in client.projects.search(
                text=expected.description,
                status=[expected.state],
                max_items=100,
            )
            if project.id == expected.id
        ]
    )
    assert_valid_project_items(advanced_list, ProjectSearchItem)


def test_hydrate_project(client: Albert, seed_prefix: str, seeded_projects: list[Project]):
    # Filter to this worker's seeds: text search is fuzzy (tokenized) and can rank
    # unrelated projects the client has no ACL access to hydrate
    seeded_ids = {p.id for p in seeded_projects}
    projects = poll_until(
        lambda: [
            p
            for p in client.projects.search(text=seed_prefix, max_items=100)
            if p.id in seeded_ids
        ]
    )
    assert projects, "Expected at least one project in search results"

    for project in projects:
        hydrated = project.hydrate()
        # identity checks
        assert hydrated.id == project.id
        assert hydrated.description == project.description


def test_project_document_search(
    client: Albert,
    seeded_projects: list[Project],
    seeded_project_document: Attachment,
):
    """Test document_search returns DocumentSearchItem items for a project."""
    project_id = seeded_projects[0].id
    attachment_id = seeded_project_document.id
    documents = poll_until(
        lambda: [
            doc
            for doc in client.projects.document_search(
                linked_to=project_id,
                sort_by="createdAt",
                max_items=25,
            )
            if doc.id == attachment_id
        ]
    )
    assert documents, "Expected at least one document"
    for doc in documents:
        assert isinstance(doc, DocumentSearchItem)
        assert doc.id is not None


def test_get_by_id(client: Albert, seeded_projects: list[Project]):
    # Get the first seeded project by ID
    seeded_project = seeded_projects[0]
    fetched_project = client.projects.get_by_id(id=seeded_project.id)

    assert isinstance(fetched_project, Project)
    assert fetched_project.id == seeded_project.id
    assert fetched_project.description == seeded_project.description


def test_create_project(client: Albert, seeded_locations, seed_prefix: str):
    # Create a new project
    new_project = Project(
        description=f"{seed_prefix} - A basic development project.",
        locations=[EntityLink(id=seeded_locations[0].id)],
    )

    created_project = client.projects.create(project=new_project)
    try:
        assert isinstance(created_project, Project)
        assert isinstance(created_project.id, str)
        assert created_project.description == new_project.description
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=created_project.id)


def test_update_project(seeded_locations, client: Albert, seed_prefix: str):
    # Update a private project so shared seeded projects stay intact
    project = client.projects.create(
        project=Project(
            description=f"{seed_prefix} - Project to Update",
            locations=[EntityLink(id=seeded_locations[1].id)],
        )
    )
    try:
        project.grid = "PD"
        updated = client.projects.update(project=project)
        assert updated.id == project.id
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)


def test_update_project_locations(
    client: Albert,
    seeded_locations: list[Location],
    seed_prefix: str,
):
    """Test adding, removing, and replacing project locations via update()."""
    project = client.projects.create(
        project=Project(
            description=f"{seed_prefix} - project location updates",
            locations=[
                EntityLink(id=seeded_locations[0].id),
                EntityLink(id=seeded_locations[1].id),
            ],
        )
    )
    try:
        fetched = client.projects.get_by_id(id=project.id)
        fetched.locations = [
            EntityLink(id=seeded_locations[0].id),
            EntityLink(id=seeded_locations[1].id),
            EntityLink(id=seeded_locations[2].id),
        ]
        added = client.projects.update(project=fetched)
        assert {location.id for location in added.locations or []} == {
            seeded_locations[0].id,
            seeded_locations[1].id,
            seeded_locations[2].id,
        }

        fetched = client.projects.get_by_id(id=project.id)
        fetched.locations = [EntityLink(id=seeded_locations[0].id)]
        removed = client.projects.update(project=fetched)
        assert [location.id for location in removed.locations or []] == [seeded_locations[0].id]

        fetched = client.projects.get_by_id(id=project.id)
        fetched.locations = [EntityLink(id=seeded_locations[3].id)]
        replaced = client.projects.update(project=fetched)
        assert [location.id for location in replaced.locations or []] == [seeded_locations[3].id]
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)


def test_update_project_acl(
    client: Albert,
    seeded_locations,
    seed_prefix: str,
):
    """Test updating a project's ACL via update()."""
    team = client.teams.create(name=f"{seed_prefix} - project ACL team")
    project = client.projects.create(
        project=Project(
            description=f"{seed_prefix} - ACL update project",
            locations=[EntityLink(id=seeded_locations[0].id)],
            acl=[ACL(id=team.id, fgc=AccessControlLevel.PROJECT_VIEWER)],
        )
    )
    try:
        fetched = client.projects.get_by_id(id=project.id)
        updated_acl = [
            ACL(
                id=entry.id,
                fgc=(
                    AccessControlLevel.PROJECT_STRICT_VIEWER if entry.id == team.id else entry.fgc
                ),
            )
            for entry in fetched.acl or []
        ]
        updated = client.projects.update(project=fetched.model_copy(update={"acl": updated_acl}))
        entry = next(entry for entry in updated.acl or [] if entry.id == team.id)
        assert entry.fgc == AccessControlLevel.PROJECT_STRICT_VIEWER
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)
        with suppress(NotFoundError):
            client.teams.delete(id=team.id)


def test_update_project_acl_in_place(
    client: Albert,
    seeded_locations,
    seed_prefix: str,
):
    """Test in-place ACL edits trigger update without reassigning acl."""
    team = client.teams.create(name=f"{seed_prefix} - in-place ACL team")
    project = client.projects.create(
        project=Project(
            description=f"{seed_prefix} - in-place ACL project",
            locations=[EntityLink(id=seeded_locations[0].id)],
            acl=[ACL(id=team.id, fgc=AccessControlLevel.PROJECT_VIEWER)],
        )
    )
    try:
        fetched = client.projects.get_by_id(id=project.id)
        team_entry = next(entry for entry in fetched.acl or [] if entry.id == team.id)
        team_entry.fgc = AccessControlLevel.PROJECT_STRICT_VIEWER
        updated = client.projects.update(project=fetched)
        entry = next(entry for entry in updated.acl or [] if entry.id == team.id)
        assert entry.fgc == AccessControlLevel.PROJECT_STRICT_VIEWER
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)
        with suppress(NotFoundError):
            client.teams.delete(id=team.id)


def test_reactivate_project(client: Albert, seeded_locations, seed_prefix: str):
    """Test reactivating a soft-deleted project restores access."""
    project = client.projects.create(
        project=Project(
            description=f"{seed_prefix} - Project to Reactivate",
            locations=[EntityLink(id=seeded_locations[1].id)],
        )
    )
    try:
        client.projects.delete(id=project.id)
        with pytest.raises(NotFoundError):
            client.projects.get_by_id(id=project.id)

        reactivated = client.projects.reactivate(id=project.id)
        assert reactivated.id == project.id
        assert reactivated.status == "active"
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)


@pytest.mark.skip(
    reason="InventoryCollection.create does not support the Formulas category "
    "(raises NotImplementedError); re-enable once formula registration is implemented."
)
def test_reference_formulas_lifecycle(
    client: Albert,
    seed_prefix: str,
    seeded_locations,
):
    """Test full reference formula lifecycle: set, link, list, update, and delete."""
    host_project = client.projects.create(
        project=Project(
            description=f"{seed_prefix} - RF Host Project",
            locations=[EntityLink(id=seeded_locations[0].id)],
        )
    )
    source_project = client.projects.create(
        project=Project(
            description=f"{seed_prefix} - RF Source Project",
            locations=[EntityLink(id=seeded_locations[0].id)],
        )
    )
    formula_1 = None
    formula_2 = None

    try:
        worksheet = client.worksheets.setup_worksheet(project_id=host_project.id)
        sheet_id = worksheet.sheets[0].id

        formula_1 = client.inventory.create(
            inventory_item=InventoryItem(
                name=f"{seed_prefix} - RF Formula 1",
                category=InventoryCategory.FORMULAS,
                project_id=host_project.id,
            ),
            avoid_duplicates=False,
        )
        formula_2 = client.inventory.create(
            inventory_item=InventoryItem(
                name=f"{seed_prefix} - RF Formula 2",
                category=InventoryCategory.FORMULAS,
                project_id=source_project.id,
            ),
            avoid_duplicates=False,
        )

        # 1. Set in-project reference formula
        rf_in_project = client.projects.set_reference_formula(
            project_id=host_project.id,
            sheet_id=sheet_id,
            inventory_id=formula_1.id,
            reference_formula_type=ReferenceFormulaType.ORIGINAL,
        )
        assert isinstance(rf_in_project, ReferenceFormula)
        assert rf_in_project.project_id == host_project.id
        assert rf_in_project.sheet_id == sheet_id
        assert rf_in_project.inventory_id == formula_1.id
        assert rf_in_project.reference_formula_type == "Original"
        assert rf_in_project.is_external_formula is False

        # 2. Link cross-project reference formula
        rf_linked = client.projects.link_reference_formula(
            project_id=host_project.id,
            parent_project_id=source_project.id,
            inventory_id=formula_2.id,
            reference_formula_type=ReferenceFormulaType.CONTROL,
        )
        assert isinstance(rf_linked, ReferenceFormula)
        assert rf_linked.project_id == host_project.id
        assert rf_linked.sheet_id is None
        assert rf_linked.inventory_id == formula_2.id
        assert rf_linked.parent_project_id == source_project.id
        assert rf_linked.reference_formula_type == "Control"
        assert rf_linked.is_external_formula is True

        # 3. List all reference formulas for host project
        all_rf = list(client.projects.get_all_reference_formulas(project_id=host_project.id))
        all_inv_ids = {rf.inventory_id for rf in all_rf}
        assert formula_1.id in all_inv_ids
        assert formula_2.id in all_inv_ids

        # 4. List sheet-filtered reference formulas
        sheet_rf = list(
            client.projects.get_all_reference_formulas(
                project_id=host_project.id,
                sheet_id=sheet_id,
            )
        )
        sheet_inv_ids = {rf.inventory_id for rf in sheet_rf}
        assert formula_1.id in sheet_inv_ids
        assert formula_2.id not in sheet_inv_ids

        # 5. List linked-only reference formulas
        linked_rf = list(
            client.projects.get_all_reference_formulas(
                project_id=host_project.id,
                linked_only=True,
            )
        )
        linked_inv_ids = {rf.inventory_id for rf in linked_rf}
        assert formula_2.id in linked_inv_ids
        assert formula_1.id not in linked_inv_ids

        # 6. List tenant-wide reference formulas
        tenant_rf = list(client.projects.get_all_reference_formulas(max_items=5))
        assert isinstance(tenant_rf, list)

        # 7. Update in-project reference formula type (with expected_type)
        updated_in_project = client.projects.update_reference_formula_type(
            project_id=host_project.id,
            sheet_id=sheet_id,
            inventory_id=formula_1.id,
            reference_formula_type=ReferenceFormulaType.LEADING,
            expected_type=ReferenceFormulaType.ORIGINAL,
        )
        assert isinstance(updated_in_project, ReferenceFormula)
        assert updated_in_project.reference_formula_type == "Leading"

        # 8. Update linked reference formula type with custom string
        updated_linked = client.projects.update_reference_formula_type(
            project_id=host_project.id,
            inventory_id=formula_2.id,
            reference_formula_type="CustomBaseline",
        )
        assert isinstance(updated_linked, ReferenceFormula)
        assert updated_linked.reference_formula_type == "CustomBaseline"
        assert updated_linked.parent_project_id == source_project.id
        assert updated_linked.is_external_formula is True

        # 9. Delete in-project reference formula
        client.projects.delete_reference_formula(
            project_id=host_project.id,
            sheet_id=sheet_id,
            inventory_id=formula_1.id,
        )

        # 10. Delete linked reference formula
        client.projects.delete_reference_formula(
            project_id=host_project.id,
            inventory_id=formula_2.id,
        )

        # 11. Verify deletions
        post_delete_rf = list(
            client.projects.get_all_reference_formulas(project_id=host_project.id)
        )
        post_delete_inv_ids = {rf.inventory_id for rf in post_delete_rf}
        assert formula_1.id not in post_delete_inv_ids
        assert formula_2.id not in post_delete_inv_ids

    finally:
        if formula_1 is not None and formula_1.id:
            with suppress(Exception):
                client.inventory.delete(id=formula_1.id)
        if formula_2 is not None and formula_2.id:
            with suppress(Exception):
                client.inventory.delete(id=formula_2.id)
        with suppress(Exception):
            client.projects.delete(id=host_project.id)
        with suppress(Exception):
            client.projects.delete(id=source_project.id)


def test_star_get_starred_and_unstar_project(client: Albert, seeded_locations, seed_prefix: str):
    """Test starring, getting starred, and unstarring a project for the current user."""
    project = client.projects.create(
        project=Project(
            description=f"{seed_prefix} - Project to Star",
            locations=[EntityLink(id=seeded_locations[1].id)],
        )
    )
    try:
        starred = client.projects.star(id=project.id)
        assert isinstance(starred, Project)
        assert starred.id == project.id

        again = client.projects.star(id=project.id)
        assert again.id == project.id

        starred_ids = poll_until(
            lambda: [p.id for p in client.projects.get_starred() if p.id == project.id]
        )
        assert starred_ids == [project.id]

        client.projects.unstar(id=project.id)
        remaining = poll_until(
            lambda: [p.id for p in client.projects.get_starred()],
            predicate=lambda ids: project.id not in ids,
        )
        assert project.id not in remaining

        client.projects.unstar(id=project.id)
    finally:
        with suppress(NotFoundError):
            client.projects.unstar(id=project.id)
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)


def test_create_project_with_type_and_goal(
    client: Albert, seeded_locations, seeded_projects: list[Project], seed_prefix: str
):
    """Test creating a project with a type and goal, and reading back its provenance."""
    with skip_when_project_intent_off(new_fields=("projectType", "Goal")):
        created = client.projects.create(
            project=Project(
                description=f"{seed_prefix} - Project With Goal",
                locations=[EntityLink(id=seeded_locations[0].id)],
                project_type="reformulation",
                goal=ProjectGoal(
                    content="Cut the cost of the base formula.",
                    types=["costOptimization"],
                    refs=[
                        ProjectGoalRef(
                            id=seeded_projects[0].id,
                            entity_type=GoalRefEntityType.PROJECT,
                            role=GoalRefRole.INCLUDE,
                        )
                    ],
                ),
            )
        )
    try:
        fetched = client.projects.get_by_id(id=created.id)

        assert fetched.project_type == "reformulation"
        assert fetched.goal.content == "Cut the cost of the base formula."
        assert fetched.goal.types == ["costOptimization"]
        assert [(r.id, r.entity_type, r.role) for r in fetched.goal.refs] == [
            (seeded_projects[0].id, GoalRefEntityType.PROJECT, GoalRefRole.INCLUDE)
        ]
        assert fetched.provenance.project_type.origin == ProvenanceOrigin.USER
        assert fetched.provenance.goal.content.origin == ProvenanceOrigin.USER
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=created.id)


def test_update_project_type_and_goal(
    client: Albert, seeded_locations, seeded_projects: list[Project], seed_prefix: str
):
    """Test changing each part of the project type and goal with update()."""
    ref_id = seeded_projects[0].id
    with skip_when_project_intent_off(new_fields=("projectType", "Goal")):
        project = client.projects.create(
            project=Project(
                description=f"{seed_prefix} - Project To Update Goal",
                locations=[EntityLink(id=seeded_locations[1].id)],
                project_type="reformulation",
                goal=ProjectGoal(
                    content="Cut the cost of the base formula.",
                    types=["costOptimization"],
                ),
            )
        )
    try:
        # Content only: types stay as they are.
        updated = client.projects.update(
            project=Project(
                id=project.id,
                description=project.description,
                goal=ProjectGoal(content="Cut the cost by 5%."),
            )
        )
        assert updated.goal.content == "Cut the cost by 5%."
        assert updated.goal.types == ["costOptimization"]

        # Add a type and a reference.
        updated = client.projects.update(
            project=Project(
                id=project.id,
                description=project.description,
                goal=ProjectGoal(
                    types=["costOptimization", "sustainability"],
                    refs=[ProjectGoalRef(id=ref_id, entity_type="project", role="include")],
                ),
            )
        )
        assert updated.goal.types == ["costOptimization", "sustainability"]
        assert [(r.id, r.role) for r in updated.goal.refs] == [(ref_id, GoalRefRole.INCLUDE)]

        # Change the role of the reference, and delete a type.
        updated = client.projects.update(
            project=Project(
                id=project.id,
                description=project.description,
                goal=ProjectGoal(
                    types=["sustainability"],
                    refs=[ProjectGoalRef(id=ref_id, entity_type="project", role="exclude")],
                ),
            )
        )
        assert updated.goal.types == ["sustainability"]
        assert [(r.id, r.role) for r in updated.goal.refs] == [(ref_id, GoalRefRole.EXCLUDE)]

        # Change the project type together with the types it allows, then delete the reference.
        updated = client.projects.update(
            project=Project(
                id=project.id,
                description=project.description,
                project_type="newProductDevelopment",
                goal=ProjectGoal(types=["newMarket"], refs=[]),
            )
        )
        assert updated.project_type == "newProductDevelopment"
        assert updated.goal.types == ["newMarket"]
        assert updated.goal.refs == []
        assert updated.goal.content == "Cut the cost by 5%."
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)


def test_update_keeps_a_goal_ref_another_copy_added_after_the_read(
    client: Albert,
    seeded_locations,
    seeded_projects: list[Project],
    seed_prefix: str,
):
    """Test that update() keeps a goal reference that a later-read copy added first."""
    with skip_when_project_intent_off(new_fields=("Goal",)):
        project = client.projects.create(
            project=Project(
                description=f"{seed_prefix} - Project With Two Readers",
                locations=[EntityLink(id=seeded_locations[1].id)],
                goal=ProjectGoal(content="Cut the cost of the base formula.", refs=[]),
            )
        )
    try:
        first = client.projects.get_by_id(id=project.id)
        second = client.projects.get_by_id(id=project.id)

        ref_b = ProjectGoalRef(id=seeded_projects[1].id, entity_type="project")
        second.goal.refs.append(ref_b)
        client.projects.update(project=second)

        ref_a = ProjectGoalRef(id=seeded_projects[0].id, entity_type="project")
        first.goal.refs.append(ref_a)
        updated = client.projects.update(project=first)

        assert {ref.id for ref in updated.goal.refs} == {ref_a.id, ref_b.id}
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)


def test_update_raises_conflict_when_the_goal_text_changed_after_the_read(
    client: Albert, seeded_locations, seed_prefix: str
):
    """Test that update() raises ConflictError when another writer changed the goal text."""
    with skip_when_project_intent_off(new_fields=("Goal",)):
        project = client.projects.create(
            project=Project(
                description=f"{seed_prefix} - Project With Stale Goal Text",
                locations=[EntityLink(id=seeded_locations[1].id)],
                goal=ProjectGoal(content="Cut the cost of the base formula."),
            )
        )
    try:
        first = client.projects.get_by_id(id=project.id)
        second = client.projects.get_by_id(id=project.id)

        second.goal.content = "Cut the cost by 5%."
        client.projects.update(project=second)

        first.goal.content = "Cut the cost by 10%."
        with pytest.raises(ConflictError):
            client.projects.update(project=first)

        assert client.projects.get_by_id(id=project.id).goal.content == "Cut the cost by 5%."
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)


def test_update_keeps_the_goal_change_when_a_later_acl_change_fails(
    client: Albert, seeded_locations, seed_prefix: str
):
    """Test that update() raises when the ACL change fails and the goal change stays stored."""
    with skip_when_project_intent_off(new_fields=("Goal",)):
        project = client.projects.create(
            project=Project(
                description=f"{seed_prefix} - Project With Failed ACL Change",
                locations=[EntityLink(id=seeded_locations[0].id)],
                goal=ProjectGoal(content="Cut the cost of the base formula."),
            )
        )
    try:
        current = client.projects.get_by_id(id=project.id)
        acl_before = [(entry.id, entry.fgc) for entry in current.acl or []]

        current.goal.content = "Cut the cost by 10%."
        # The platform refuses an ACL entry for a user that does not exist.
        current.acl = [
            *(current.acl or []),
            ACL(id="USR999999999", fgc=AccessControlLevel.PROJECT_VIEWER),
        ]
        with pytest.raises(BadRequestError):
            client.projects.update(project=current)

        stored = client.projects.get_by_id(id=project.id)
        assert stored.goal.content == "Cut the cost by 10%."
        assert [(entry.id, entry.fgc) for entry in stored.acl or []] == acl_before
    finally:
        with suppress(NotFoundError):
            client.projects.delete(id=project.id)


def test_reference_projects_lifecycle(client: Albert, seeded_locations, seed_prefix: str):
    """Test adding, listing and removing a reference project."""
    host = client.projects.create(
        project=Project(
            description=f"{seed_prefix} - Reference Host Project",
            locations=[EntityLink(id=seeded_locations[0].id)],
        )
    )
    source = None
    reference_added = False
    try:
        source = client.projects.create(
            project=Project(
                description=f"{seed_prefix} - Reference Source Project",
                locations=[EntityLink(id=seeded_locations[0].id)],
            )
        )
        with skip_when_project_intent_off(new_fields=(), reference_route=True):
            added = client.projects.add_reference_project(
                project_id=host.id, ref_project_id=source.id
            )
        reference_added = True
        assert added.project_id == host.id
        assert added.ref_project_id == source.id
        assert added.origin == ReferenceProjectOrigin.USER

        listed = client.projects.get_all_reference_projects(project_id=host.id)
        assert [(r.ref_project_id, r.origin) for r in listed] == [
            (source.id, ReferenceProjectOrigin.USER)
        ]

        with pytest.raises(ConflictError):
            client.projects.add_reference_project(project_id=host.id, ref_project_id=source.id)

        client.projects.delete_reference_project(project_id=host.id, ref_project_id=source.id)
        assert client.projects.get_all_reference_projects(project_id=host.id) == []
    finally:
        if reference_added:
            with suppress(NotFoundError):
                client.projects.delete_reference_project(
                    project_id=host.id, ref_project_id=source.id
                )
        for project in (host, source):
            if project is None:
                continue
            with suppress(NotFoundError):
                client.projects.delete(id=project.id)
