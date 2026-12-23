import uuid
from contextlib import suppress

import pytest

from albert.client import Albert
from albert.exceptions import NotFoundError, PreconditionFailedError
from albert.resources.unit_families_v4 import UnitFamilyV4, UnitFamilyV4Type
from albert.resources.units import Unit, UnitCategory
from albert.resources.units_v4 import (
    UnitFamilyV4Ref,
    UnitV4,
    UnitV4Compatible,
    UnitV4Lookup,
    UnitV4Origin,
    UnitV4Type,
)
from tests.utils.wait import poll_until


def _suffix() -> str:
    return uuid.uuid4().hex[:8]


def _get_unit_or_empty(client: Albert, id: str) -> list:
    with suppress(NotFoundError):
        return [client.units_v4.get_by_id(id=id)]
    return []


def test_create_get_update_delete_convertible(client: Albert, seed_prefix: str):
    """Test the full lifecycle of a convertible unit created from a reference unit."""
    suffix = _suffix()
    unit = client.units_v4.create(
        unit=UnitV4(
            name=f"{seed_prefix} - Kilogram {suffix}",
            symbol=f"kg{suffix}",
            type=UnitV4Type.CONVERTIBLE,
            ref_unit="kg",
        )
    )
    try:
        assert unit.id
        assert unit.type == UnitV4Type.CONVERTIBLE
        assert unit.origin == UnitV4Origin.CUSTOM
        assert unit.si_unit == "kg"
        assert unit.si_value is not None
        assert unit.unit_families

        fetched = poll_until(lambda: _get_unit_or_empty(client, unit.id))
        assert fetched and fetched[0].id == unit.id

        wrong_unit = fetched[0].model_copy(deep=True)
        wrong_unit.id = "UNI0"
        with pytest.raises(ValueError, match="id cannot be changed"):
            client.units_v4.update(unit=wrong_unit)

        fetched[0].description = "Updated by the SDK test suite"
        fetched[0].synonyms = ["kilo", "kilos"]
        updated = client.units_v4.update(unit=fetched[0])
        assert updated.description == "Updated by the SDK test suite"
        assert set(updated.synonyms or []) == {"kilo", "kilos"}
    finally:
        with suppress(NotFoundError):
            client.units_v4.delete(id=unit.id)


def test_update_rejects_stale_unit_version(client: Albert, seed_prefix: str):
    """Test that a stale unit update preserves the first writer's changes."""
    suffix = _suffix()
    unit = client.units_v4.create(
        unit=UnitV4(
            name=f"{seed_prefix} - Stale Unit {suffix}",
            symbol=f"stale{suffix}",
            type=UnitV4Type.CONVERTIBLE,
            ref_unit="kg",
        )
    )
    try:
        fetched = poll_until(lambda: _get_unit_or_empty(client, unit.id))[0]
        stale = fetched.model_copy(deep=True)

        fetched.description = "First writer"
        client.units_v4.update(unit=fetched)
        stale.description = "Stale writer"
        with pytest.raises(PreconditionFailedError):
            client.units_v4.update(unit=stale)

        latest = poll_until(
            lambda: _get_unit_or_empty(client, unit.id),
            predicate=lambda records: records and records[0].description == "First writer",
        )
        assert latest[0].description == "First writer"
    finally:
        with suppress(NotFoundError):
            client.units_v4.delete(id=unit.id)


def test_create_non_convertible_with_family(client: Albert, seed_prefix: str):
    """Test creating a non-convertible unit linked to a private unit family."""
    suffix = _suffix()
    family = client.unit_families_v4.create(
        unit_family=UnitFamilyV4(
            name=f"{seed_prefix} - Count {suffix}", type=UnitFamilyV4Type.NON_CONVERTIBLE
        )
    )
    unit = None
    try:
        unit = client.units_v4.create(
            unit=UnitV4(
                name=f"{seed_prefix} - Batch {suffix}",
                symbol=f"batch{suffix}",
                type=UnitV4Type.NON_CONVERTIBLE,
                unit_families=[UnitFamilyV4Ref(id=family.id)],
            )
        )
        assert unit.type == UnitV4Type.NON_CONVERTIBLE
        assert unit.si_unit is None
        assert {f.id for f in unit.unit_families or []} == {family.id}

        fetched = poll_until(lambda: _get_unit_or_empty(client, unit.id))[0]
        fetched.description = "Updated without changing families"
        updated = client.units_v4.update(unit=fetched)
        assert updated.description == "Updated without changing families"
        assert {f.id for f in updated.unit_families or []} == {family.id}
        assert {f.name for f in updated.unit_families or []} == {family.name}
    finally:
        with suppress(NotFoundError):
            if unit is not None:
                client.units_v4.delete(id=unit.id)
        with suppress(NotFoundError):
            client.unit_families_v4.delete(id=family.id)


def test_update_convertible_rejects_family_change(client: Albert, seed_prefix: str):
    """Test that changing unit families on a convertible unit raises before any request."""
    suffix = _suffix()
    unit = client.units_v4.create(
        unit=UnitV4(
            name=f"{seed_prefix} - Gram {suffix}",
            symbol=f"g{suffix}",
            type=UnitV4Type.CONVERTIBLE,
            ref_unit="g",
        )
    )
    try:
        fetched = poll_until(lambda: _get_unit_or_empty(client, unit.id))[0]
        fetched.unit_families = [UnitFamilyV4Ref(id="UNF-does-not-matter")]
        with pytest.raises(ValueError):
            client.units_v4.update(unit=fetched)
    finally:
        with suppress(NotFoundError):
            client.units_v4.delete(id=unit.id)


def test_setup_legacy_unit_and_chain_update(client: Albert, seed_prefix: str):
    """Test setting up a v3-created legacy unit and updating the returned record."""
    suffix = _suffix()
    symbol = f"legacy{suffix}"
    family = client.unit_families_v4.create(
        unit_family=UnitFamilyV4(
            name=f"{seed_prefix} - Legacy Count {suffix}",
            type=UnitFamilyV4Type.NON_CONVERTIBLE,
        )
    )
    legacy_unit = None
    try:
        legacy_unit = client.units.create(
            unit=Unit(
                name=f"{seed_prefix} - Legacy Unit {suffix}",
                symbol=symbol,
                category=UnitCategory.OTHER,
            )
        )
        # A legacy unit can take longer to become visible than the default poll window.
        fetched = poll_until(lambda: _get_unit_or_empty(client, legacy_unit.id), timeout=120)[0]
        assert fetched.origin == UnitV4Origin.CUSTOM_LEGACY
        assert fetched.type is None

        fetched.description = "Legacy setup regression"
        with pytest.raises(ValueError, match=r"setup\(\)"):
            client.units_v4.update(unit=fetched)

        fetched.symbol = symbol
        fetched.type = UnitV4Type.NON_CONVERTIBLE
        fetched.unit_families = [UnitFamilyV4Ref(id=family.id)]
        wrong_unit = fetched.model_copy(deep=True)
        wrong_unit.id = "UNI0"
        with pytest.raises(ValueError, match="id cannot be changed"):
            client.units_v4.setup(unit=wrong_unit, unit_family_id=family.id)

        set_up = client.units_v4.setup(unit=fetched, unit_family_id=family.id)

        assert set_up.id == legacy_unit.id
        assert set_up.type == UnitV4Type.NON_CONVERTIBLE
        assert set_up.origin == UnitV4Origin.CUSTOM
        assert set_up.symbol == symbol
        assert {f.id for f in set_up.unit_families or []} == {family.id}

        with pytest.raises(ValueError, match="only once"):
            client.units_v4.setup(unit=set_up, unit_family_id=family.id)

        set_up.description = "Updated after legacy setup"
        updated = client.units_v4.update(unit=set_up)
        assert updated.description == "Updated after legacy setup"
        assert {f.id for f in updated.unit_families or []} == {family.id}

        updated.unit_families = []
        cleared = client.units_v4.update(unit=updated)
        assert cleared.unit_families == []
    finally:
        if legacy_unit is not None:
            with suppress(NotFoundError):
                client.units.delete(id=legacy_unit.id)
        with suppress(NotFoundError):
            client.unit_families_v4.delete(id=family.id)


def test_search_and_get_by_ids(client: Albert, seed_prefix: str):
    """Test creator filters and bulk retrieval for a private unit."""
    suffix = _suffix()
    unit = client.units_v4.create(
        unit=UnitV4(
            name=f"{seed_prefix} - Meter {suffix}",
            symbol=f"m{suffix}",
            type=UnitV4Type.CONVERTIBLE,
            ref_unit="m",
        )
    )
    try:
        found = poll_until(
            lambda: [
                u
                for u in client.units_v4.search(text=seed_prefix, max_items=100)
                if u.id == unit.id
            ]
        )
        assert found, "Expected the created unit in search results"
        fetched = poll_until(lambda: _get_unit_or_empty(client, unit.id))[0]
        created = fetched.created
        assert created and created.by and created.by_name

        by_creator_name = poll_until(
            lambda: [
                u
                for u in client.units_v4.search(
                    text=seed_prefix, created_by=[created.by_name], max_items=100
                )
                if u.id == unit.id
            ]
        )
        assert [u.id for u in by_creator_name] == [unit.id]
        assert [
            u
            for u in client.units_v4.search(
                text=seed_prefix, created_by=[created.by], max_items=100
            )
            if u.id == unit.id
        ] == []

        assert client.units_v4.get_by_ids(ids=[]) == []
        by_ids = poll_until(lambda: client.units_v4.get_by_ids(ids=[unit.id]))
        assert [u.id for u in by_ids] == [unit.id]
    finally:
        with suppress(NotFoundError):
            client.units_v4.delete(id=unit.id)


def test_get_by_ids_crosses_chunk_boundary(client: Albert):
    """Test that bulk retrieval crosses the 100-ID boundary and omits unknown IDs."""
    known = list(client.units_v4.search(origin=[UnitV4Origin.ALBERT_MANAGED], max_items=2))
    assert len(known) == 2
    expected = {known[0].id, known[1].id}
    ids = [known[0].id] + [str(uuid.uuid4()) for _ in range(99)] + [known[1].id]

    results = client.units_v4.get_by_ids(ids=ids)

    assert {unit.id for unit in results} == expected


def test_search_pagination(client: Albert):
    """Test that unit search crosses a page boundary and retains result metadata."""
    paginator = client.units_v4.search(max_items=101)
    results = list(paginator)

    assert len(results) == 101
    assert len({unit.id for unit in results}) == 101
    assert all(isinstance(unit, UnitV4) for unit in results)
    assert paginator.total is not None and paginator.total > 100
    assert paginator.has_more is True


def test_lookup(client: Albert):
    """Test symbol and name lookups return a UnitV4Lookup."""
    result = client.units_v4.lookup(symbol="kg")
    assert isinstance(result, UnitV4Lookup)
    assert result.exists is True

    result = client.units_v4.lookup(name=f"does-not-exist-{_suffix()}")
    assert result.exists is False


def test_lookup_case_semantics(client: Albert, seed_prefix: str):
    """Test case handling for unit name and symbol lookups."""
    suffix = _suffix()
    unit = client.units_v4.create(
        unit=UnitV4(
            name=f"{seed_prefix} - Case Unit {suffix}",
            symbol=f"case{suffix}",
            type=UnitV4Type.CONVERTIBLE,
            ref_unit="kg",
        )
    )
    try:
        exact_name = poll_until(
            lambda: client.units_v4.lookup(name=unit.name),
            predicate=lambda result: result.exists,
        )
        assert any(match.id == unit.id for match in exact_name.similar_matches)

        folded_name = poll_until(
            lambda: client.units_v4.lookup(name=unit.name.upper()),
            predicate=lambda result: result.exists,
        )
        assert any(match.id == unit.id for match in folded_name.similar_matches)

        exact_symbol = poll_until(
            lambda: client.units_v4.lookup(symbol=unit.symbol),
            predicate=lambda result: result.exists,
        )
        assert any(match.id == unit.id for match in exact_symbol.similar_matches)

        folded_symbol = poll_until(
            lambda: client.units_v4.lookup(symbol=unit.symbol.upper()),
            predicate=lambda result: any(match.id == unit.id for match in result.similar_matches),
        )
        assert folded_symbol.exists is False
    finally:
        with suppress(NotFoundError):
            client.units_v4.delete(id=unit.id)


def test_lookup_requires_exactly_one_filter(client: Albert):
    """Test that lookup raises when zero or two identifiers are provided."""
    with pytest.raises(ValueError):
        client.units_v4.lookup()
    with pytest.raises(ValueError):
        client.units_v4.lookup(symbol="kg", name="Kilogram")


def test_get_compatible(client: Albert):
    """Test resolving an SI mapping by symbol and by expression."""
    by_symbol = client.units_v4.get_compatible(symbol="g")
    assert isinstance(by_symbol, UnitV4Compatible)
    assert by_symbol.si_unit == "kg"

    by_expression = client.units_v4.get_compatible(expression="1000*g")
    assert by_expression.si_unit == "kg"
    assert by_expression.ref_unit_value == "1000"
    assert by_expression.dimension == "Mass"
    assert any(family.name == "Mass" for family in by_expression.unit_families)


def test_get_compatible_requires_exactly_one_filter(client: Albert):
    """Test that get_compatible raises when zero or two inputs are provided."""
    with pytest.raises(ValueError):
        client.units_v4.get_compatible()
    with pytest.raises(ValueError):
        client.units_v4.get_compatible(symbol="g", expression="1000*g")
