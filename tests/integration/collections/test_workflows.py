import pytest

from albert import Albert
from albert.resources.facet import FacetItem
from albert.resources.parameters import ParameterCategory
from albert.resources.workflows import Workflow, WorkflowSearchItem
from tests.utils.wait import poll_until

pytestmark = pytest.mark.xdist_group("tasks")


def test_workflow_get_all_with_pagination(client: Albert, seeded_workflows: list[Workflow]):
    fetched = client.workflows.get_by_ids(ids=[wf.id for wf in seeded_workflows[:10]])
    assert fetched, "Expected seeded workflows"
    for x in fetched:
        assert isinstance(x, Workflow)


def test_get_by_id(client: Albert, seeded_workflows: list[Workflow]):
    wf = seeded_workflows[0]
    retrieved_wf = client.workflows.get_by_id(id=wf.id)
    assert retrieved_wf.id == wf.id


def test_create_returns_populated_workflow(client: Albert, seeded_workflows: list[Workflow]):
    """Test that create returns fully populated matched workflows."""
    wf = seeded_workflows[0].model_copy()
    wf.id = None
    wf.status = None

    [matched] = client.workflows.create(workflows=[wf])
    assert matched.id == seeded_workflows[0].id
    assert matched.name
    assert matched.parameter_group_setpoints


def test_create_accepts_fetched_workflow_with_interval_combinations(
    client: Albert, seeded_workflows: list[Workflow]
):
    """Test that re-creating a fetched intervalized workflow drops its read-only combinations."""
    fetched = [client.workflows.get_by_id(id=wf.id) for wf in seeded_workflows]
    interval_wf = next((wf for wf in fetched if wf.interval_combinations), None)
    assert interval_wf, "Expected a seeded workflow with interval combinations"

    original_id = interval_wf.id
    interval_wf.id = None
    interval_wf.status = None

    [matched] = client.workflows.create(workflows=[interval_wf])
    assert matched.id == original_id


def test_create_fallback_for_nameless_matched_workflow(client: Albert):
    """Test create falls back to get_by_id for matched workflows without parameter groups."""
    [wf] = client.workflows.create(workflows=[Workflow(name="anything")])
    assert wf.id == "WFL1"
    assert wf.name is None or isinstance(wf.name, str)
    assert wf.parameter_group_setpoints == []


def test_workflow_search_basic(client: Albert, seeded_workflows: list[Workflow]):
    """Test search returns WorkflowSearchItem results with WFL ids."""
    seeded_ids = {workflow.id for workflow in seeded_workflows}
    results = poll_until(
        lambda: [
            workflow
            for workflow in client.workflows.search(ids=list(seeded_ids), max_items=10)
            if workflow.id in seeded_ids
        ]
    )
    assert results, "Expected at least one workflow search result"
    for item in results:
        assert isinstance(item, WorkflowSearchItem)
        assert item.id.startswith("WFL")
        assert item.name


def test_workflow_search_with_source_field_keeps_results_readable(
    client: Albert, seeded_workflows: list[Workflow]
):
    """Test that a field selection of only the ID still returns each workflow with its name."""
    seeded = {workflow.id: workflow for workflow in seeded_workflows}
    results = poll_until(
        lambda: [
            workflow
            for workflow in client.workflows.search(
                ids=list(seeded), source_field=["albertId"], max_items=10
            )
            if workflow.id in seeded
        ]
    )
    assert results, "Expected seeded workflows in the narrowed search results"

    for item in results:
        assert item.name == seeded[item.id].name


def test_workflow_search_by_text(
    client: Albert, seed_prefix: str, seeded_workflows: list[Workflow]
):
    """Test text search scoped to seed_prefix finds seeded workflows."""
    seeded_ids = {wf.id for wf in seeded_workflows}
    hits = poll_until(
        lambda: [
            item
            for item in client.workflows.search(text=seed_prefix, max_items=100)
            if item.id in seeded_ids
        ]
    )
    assert hits, "Expected at least one seeded workflow in text search results"


def test_workflow_search_by_ids(client: Albert, seeded_workflows: list[Workflow]):
    """Test search by workflow ids returns seeded workflows."""
    seeded_ids = {wf.id for wf in seeded_workflows}
    hits = poll_until(
        lambda: [
            item
            for item in client.workflows.search(ids=[wf.id for wf in seeded_workflows])
            if item.id in seeded_ids
        ]
    )
    assert hits, "Expected at least one seeded workflow in id search results"
    assert {item.id for item in hits}.issubset(seeded_ids)


def test_workflow_search_hydrate(
    client: Albert, seed_prefix: str, seeded_workflows: list[Workflow]
):
    """Test hydrating a search hit returns a full Workflow."""
    seeded_ids = {wf.id for wf in seeded_workflows}
    hits = poll_until(
        lambda: [
            item
            for item in client.workflows.search(text=seed_prefix, max_items=100)
            if item.id in seeded_ids
        ]
    )
    assert hits, "Expected at least one seeded workflow in search results"

    hydrated = hits[0].hydrate()
    assert isinstance(hydrated, Workflow)
    assert hydrated.id == hits[0].id
    assert hydrated.name == hits[0].name


def test_workflow_search_by_parameter_groups(
    client: Albert,
    seeded_workflows: list[Workflow],
):
    """Test search by parameter group name scoped to seeded workflow ids."""
    wf = client.workflows.get_by_id(id=seeded_workflows[0].id)
    assert wf.parameter_group_setpoints, "Seeded workflow should have parameter groups"
    group_name = wf.parameter_group_setpoints[0].parameter_group_name

    seeded_ids = {item.id for item in seeded_workflows}
    hits = poll_until(
        lambda: [
            item
            for item in client.workflows.search(
                ids=[wf.id],
                parameter_groups=group_name,
                max_items=100,
            )
            if item.id in seeded_ids
        ],
        timeout=60.0,
    )
    assert hits, "Expected at least one seeded workflow matching parameter group filter"


def test_create_strips_short_name_on_normal_parameters(
    client: Albert, seeded_workflows: list[Workflow]
):
    """Test create drops short_name on Normal parameters instead of failing."""
    wf = seeded_workflows[0].model_copy(deep=True)
    wf.id = None
    wf.status = None

    normal_setpoint = wf.parameter_group_setpoints[0].parameter_setpoints[0]
    assert normal_setpoint.category != ParameterCategory.SPECIAL
    normal_setpoint.short_name = "SDK-162 strip me"

    [matched] = client.workflows.create(workflows=[wf])
    assert matched.id == seeded_workflows[0].id


def test_workflow_search_with_facet_list(
    client: Albert, seed_prefix: str, seeded_workflows: list[Workflow]
):
    """Test search accepts facet_list and still returns seeded workflows."""
    seeded_ids = {wf.id for wf in seeded_workflows}
    hits = poll_until(
        lambda: [
            item
            for item in client.workflows.search(
                text=seed_prefix, facet_list=["parameterGroup"], max_items=100
            )
            if item.id in seeded_ids
        ]
    )
    assert hits, "Expected at least one seeded workflow in facet search results"


def test_get_all_facets(client: Albert, seed_prefix: str, seeded_workflows: list[Workflow]):
    """Test get_all_facets returns facet groups for a scoped workflow query."""
    facets = poll_until(
        lambda: client.workflows.get_all_facets(text=seed_prefix, facet_list=["parameterGroup"]),
        timeout=60.0,
    )
    assert facets, "Expected at least one facet for the seeded workflows"
    for facet in facets:
        assert isinstance(facet, FacetItem)
