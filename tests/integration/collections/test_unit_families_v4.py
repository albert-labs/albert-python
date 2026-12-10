import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress

import pytest

from albert.client import Albert
from albert.core.shared.enums import OrderBy
from albert.exceptions import NotFoundError, PreconditionFailedError
from albert.resources.unit_families_v4 import (
    UnitFamilyV4,
    UnitFamilyV4Lookup,
    UnitFamilyV4Origin,
    UnitFamilyV4SearchItem,
    UnitFamilyV4Type,
)
from tests.utils.wait import poll_until


def _suffix() -> str:
    return uuid.uuid4().hex[:8]


def _get_family_or_empty(client: Albert, id: str) -> list:
    with suppress(NotFoundError):
        return [client.unit_families_v4.get_by_id(id=id)]
    return []


def test_create_get_update_delete_convertible(client: Albert, seed_prefix: str):
    """Test the full lifecycle of a convertible unit family created from a reference unit."""
    family = client.unit_families_v4.create(
        unit_family=UnitFamilyV4(
            name=f"{seed_prefix} - Mass {_suffix()}",
            type=UnitFamilyV4Type.CONVERTIBLE,
            ref_unit="kg",
        )
    )
    try:
        assert family.id
        assert family.origin == UnitFamilyV4Origin.CUSTOM
        assert family.si_unit == "kg"
        assert family.dimension

        fetched = poll_until(lambda: _get_family_or_empty(client, family.id))
        assert fetched and fetched[0].id == family.id
        assert fetched[0].units is not None

        wrong_family = fetched[0].model_copy(deep=True)
        wrong_family.id = "UNF0"
        with pytest.raises(ValueError, match="id cannot be changed"):
            client.unit_families_v4.update(unit_family=wrong_family)

        fetched[0].description = "Updated by the SDK test suite"
        updated = client.unit_families_v4.update(unit_family=fetched[0])
        assert updated.description == "Updated by the SDK test suite"
    finally:
        with suppress(NotFoundError):
            client.unit_families_v4.delete(id=family.id)


def test_update_rejects_stale_family_version(client: Albert, seed_prefix: str):
    """Test that a stale family update preserves the first writer's changes."""
    family = client.unit_families_v4.create(
        unit_family=UnitFamilyV4(
            name=f"{seed_prefix} - Stale Family {_suffix()}",
            type=UnitFamilyV4Type.NON_CONVERTIBLE,
        )
    )
    try:
        fetched = poll_until(lambda: _get_family_or_empty(client, family.id))[0]
        stale = fetched.model_copy(deep=True)

        fetched.description = "First writer"
        client.unit_families_v4.update(unit_family=fetched)
        stale.description = "Stale writer"
        with pytest.raises(PreconditionFailedError):
            client.unit_families_v4.update(unit_family=stale)

        latest = poll_until(
            lambda: _get_family_or_empty(client, family.id),
            predicate=lambda records: records and records[0].description == "First writer",
        )
        assert latest[0].description == "First writer"
    finally:
        with suppress(NotFoundError):
            client.unit_families_v4.delete(id=family.id)


def test_create_convertible_by_expression(client: Albert, seed_prefix: str):
    """Test creating a convertible family from a unit expression."""
    family = client.unit_families_v4.create(
        unit_family=UnitFamilyV4(
            name=f"{seed_prefix} - Force {_suffix()}",
            type=UnitFamilyV4Type.CONVERTIBLE,
            unit_expression="kg*m/s^2",
        )
    )
    try:
        assert family.si_unit
        assert family.type == UnitFamilyV4Type.CONVERTIBLE
    finally:
        with suppress(NotFoundError):
            client.unit_families_v4.delete(id=family.id)


def test_search_and_get_by_ids(client: Albert, seed_prefix: str):
    """Test creator filters and bulk retrieval for a private family."""
    family = client.unit_families_v4.create(
        unit_family=UnitFamilyV4(
            name=f"{seed_prefix} - Count {_suffix()}", type=UnitFamilyV4Type.NON_CONVERTIBLE
        )
    )
    try:
        found = poll_until(
            lambda: [
                f
                for f in client.unit_families_v4.search(text=seed_prefix, max_items=100)
                if f.id == family.id
            ]
        )
        assert found, "Expected the created family in search results"
        assert isinstance(found[0], UnitFamilyV4SearchItem)
        fetched = poll_until(lambda: _get_family_or_empty(client, family.id))[0]
        created = fetched.created
        assert created and created.by and created.by_name

        by_creator_name = poll_until(
            lambda: [
                f
                for f in client.unit_families_v4.search(
                    text=seed_prefix, created_by=[created.by_name], max_items=100
                )
                if f.id == family.id
            ]
        )
        assert [f.id for f in by_creator_name] == [family.id]
        assert [
            f
            for f in client.unit_families_v4.search(
                text=seed_prefix, created_by=[created.by], max_items=100
            )
            if f.id == family.id
        ] == []

        assert client.unit_families_v4.get_by_ids(ids=[]) == []
        by_ids = poll_until(lambda: client.unit_families_v4.get_by_ids(ids=[family.id]))
        assert [f.id for f in by_ids] == [family.id]
    finally:
        with suppress(NotFoundError):
            client.unit_families_v4.delete(id=family.id)


def test_get_by_ids_crosses_chunk_boundary(client: Albert):
    """Test that bulk retrieval crosses the 100-ID boundary and omits unknown IDs."""
    known = list(
        client.unit_families_v4.search(origin=[UnitFamilyV4Origin.ALBERT_MANAGED], max_items=2)
    )
    assert len(known) == 2
    expected = {known[0].id, known[1].id}
    ids = [known[0].id] + [str(uuid.uuid4()) for _ in range(99)] + [known[1].id]

    results = client.unit_families_v4.get_by_ids(ids=ids)

    assert {family.id for family in results} == expected


def test_search_filters(client: Albert):
    """Test type and origin filters and search-specific fields on unit family search."""
    results = list(
        client.unit_families_v4.search(
            type=[UnitFamilyV4Type.CONVERTIBLE],
            origin=[UnitFamilyV4Origin.ALBERT_MANAGED],
            max_items=10,
        )
    )
    assert results
    assert any(family.units for family in results)
    for family in results:
        assert family.type == UnitFamilyV4Type.CONVERTIBLE
        assert family.origin == UnitFamilyV4Origin.ALBERT_MANAGED
        assert all(unit.symbol for unit in family.units)
        assert all(isinstance(name, str) for name in family.same_si_basis_families)


def test_search_pagination(client: Albert, seed_prefix: str):
    """Test that family search crosses a page boundary and retains result metadata."""
    page_size = 100
    query = uuid.uuid4().hex
    families = []

    def create_family(index: int) -> UnitFamilyV4:
        return client.unit_families_v4.create(
            unit_family=UnitFamilyV4(
                name=f"{seed_prefix} - {query} - {index:03d}",
                type=UnitFamilyV4Type.NON_CONVERTIBLE,
            )
        )

    try:
        with ThreadPoolExecutor(max_workers=8) as executor:
            create_futures = [
                executor.submit(create_family, index) for index in range(page_size + 2)
            ]

        errors = []
        for future in create_futures:
            if future.exception() is None:
                families.append(future.result())
            else:
                errors.append(future.exception())
        if errors:
            raise errors[0]

        expected_families = sorted(families, key=lambda family: family.name)
        expected_ids = {family.id for family in expected_families}

        def search(max_items: int):
            return client.unit_families_v4.search(
                text=query,
                sort_by="name",
                order_by=OrderBy.ASCENDING,
                max_items=max_items,
            )

        poll_until(
            lambda: list(search(len(families))),
            predicate=lambda results: {family.id for family in results} == expected_ids,
            timeout=60.0,
        )

        paginator = search(page_size + 1)
        results = list(paginator)

        assert [family.id for family in results] == [
            family.id for family in expected_families[: page_size + 1]
        ]
        assert all(isinstance(family, UnitFamilyV4SearchItem) for family in results)
        assert paginator.total == len(families)
        assert paginator.has_more is True
    finally:

        def delete_family(family: UnitFamilyV4) -> None:
            with suppress(NotFoundError):
                client.unit_families_v4.delete(id=family.id)

        with ThreadPoolExecutor(max_workers=8) as executor:
            delete_futures = [executor.submit(delete_family, family) for family in families]
        for future in delete_futures:
            future.result()


def test_lookup(client: Albert):
    """Test name lookup returns a UnitFamilyV4Lookup."""
    result = client.unit_families_v4.lookup(name="Mass")
    assert isinstance(result, UnitFamilyV4Lookup)
    assert result.exists is True

    result = client.unit_families_v4.lookup(name=f"does-not-exist-{_suffix()}")
    assert result.exists is False


def test_lookup_name_ignores_case(client: Albert, seed_prefix: str):
    """Test that unit family name lookup ignores case."""
    family = client.unit_families_v4.create(
        unit_family=UnitFamilyV4(
            name=f"{seed_prefix} - Case Family {_suffix()}",
            type=UnitFamilyV4Type.NON_CONVERTIBLE,
        )
    )
    try:
        exact = poll_until(
            lambda: client.unit_families_v4.lookup(name=family.name),
            predicate=lambda result: result.exists,
        )
        assert exact.similar_matches == []

        folded = poll_until(
            lambda: client.unit_families_v4.lookup(name=family.name.upper()),
            predicate=lambda result: result.exists,
        )
        assert folded.similar_matches == []
    finally:
        with suppress(NotFoundError):
            client.unit_families_v4.delete(id=family.id)
