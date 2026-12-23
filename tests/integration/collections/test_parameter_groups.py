from contextlib import suppress

import pytest

from albert.client import Albert
from albert.core.shared.enums import PaginationMode
from albert.core.shared.models.base import EntityLink
from albert.exceptions import BadRequestError, NotFoundError
from albert.resources.parameter_groups import (
    DataType,
    EnumValidationValue,
    ParameterCategory,
    ParameterGroup,
    ParameterGroupSearchItem,
    ParameterValue,
    PGType,
    ValueValidation,
)
from albert.resources.parameters import SpecialParameterType
from albert.resources.tags import Tag
from albert.resources.units import Unit
from tests.utils.wait import poll_until

pytestmark = pytest.mark.xdist_group("datatemplates")


def assert_valid_parameter_groups(
    items: list[ParameterGroupSearchItem | ParameterGroup],
    expected_type: type,
):
    """Assert that items are valid ParameterGroup or ParameterGroupSearchItem instances."""
    assert items, "Expected at least one item"
    for pg in items[:10]:
        assert isinstance(pg, expected_type)
        assert isinstance(pg.id, str) and pg.id
        assert isinstance(pg.name, str) and pg.name


def test_get_by_id(client: Albert, seeded_parameter_groups: list[ParameterGroup]):
    pg = client.parameter_groups.get_by_id(id=seeded_parameter_groups[0].id)
    assert isinstance(pg, ParameterGroup)
    assert pg.id == seeded_parameter_groups[0].id
    assert pg.name == seeded_parameter_groups[0].name


def test_get_by_ids(client: Albert, seeded_parameter_groups: list[ParameterGroup]):
    ids = [x.id for x in seeded_parameter_groups]
    pg = client.parameter_groups.get_by_ids(ids=ids)
    assert isinstance(pg, list)
    assert len(pg) == len(seeded_parameter_groups)
    assert {group.id for group in pg} == set(ids)
    expected_by_id = {group.id: group for group in seeded_parameter_groups}
    for group in pg:
        assert isinstance(group, ParameterGroup)
        assert group.id in expected_by_id
        assert group.name == expected_by_id[group.id].name


def test_parameter_group_get_all(
    client: Albert, seed_prefix: str, seeded_parameter_groups: list[ParameterGroup]
):
    """Test get_all for fully hydrated Parameter Groups."""
    seeded_ids = {group.id for group in seeded_parameter_groups}
    results = poll_until(
        lambda: [
            group
            for group in client.parameter_groups.get_all(text=seed_prefix, max_items=100)
            if group.id in seeded_ids
        ]
    )
    assert_valid_parameter_groups(results, ParameterGroup)


def test_parameter_group_search_uses_cursor_pagination(
    client: Albert, seed_prefix: str, monkeypatch: pytest.MonkeyPatch
):
    """Test cursor search returns every scoped match exactly once and stops early."""
    monkeypatch.setattr("albert.core.pagination.DEFAULT_LIMIT", 1)
    tag = None
    parameter_groups = []
    try:
        tag = client.tags.create(tag=Tag(tag=f"{seed_prefix}-cursor-pagination"))
        for suffix in ("first", "second"):
            parameter_groups.append(
                client.parameter_groups.create(
                    parameter_group=ParameterGroup(
                        name=f"{seed_prefix}-cursor-{suffix}",
                        type=PGType.GENERAL,
                        tags=[tag],
                    )
                )
            )
        group_ids = {group.id for group in parameter_groups}

        def search_all_matches():
            results = client.parameter_groups.search(tags=[tag.tag])
            matches = [item for item in results if item.id in group_ids]
            assert results.mode is PaginationMode.SEARCH_AFTER
            assert results.json["limit"] == 1
            return matches

        matches = poll_until(
            search_all_matches,
            predicate=lambda items: {item.id for item in items} == group_ids,
        )
        assert {item.id for item in matches} == group_ids
        assert len(matches) == len(group_ids)

        early_results = client.parameter_groups.search(tags=[tag.tag], max_items=1)
        assert len(list(early_results)) == 1
        assert early_results.has_more
    finally:
        for group in parameter_groups:
            with suppress(NotFoundError):
                client.parameter_groups.delete(id=group.id)
        if tag is not None:
            with suppress(NotFoundError):
                client.tags.delete(id=tag.id)


def test_parameter_group_search(
    client: Albert, seed_prefix: str, seeded_parameter_groups: list[ParameterGroup]
):
    """Test POST search with owner, tags, parameters, and additional fields."""
    seeded = next(
        (pg for pg in seeded_parameter_groups if pg.tags and pg.parameters),
        None,
    )
    assert seeded is not None, "Expected a seeded parameter group with tags and parameters"
    pg = client.parameter_groups.get_by_id(id=seeded.id)
    tag = pg.tags[0].tag or pg.tags[0].id
    parameter = pg.parameters[0].name
    assert tag and parameter

    hits = poll_until(
        lambda: [
            hit
            for hit in client.parameter_groups.search(
                text=seed_prefix,
                additional_field=["owner", "tags", "parameters", "createdByName"],
                max_items=50,
            )
            if hit.id == pg.id and hit.owner
        ]
    )
    assert hits, "Expected seeded parameter group with owner in search"
    owner = hits[0].owner[0].name or hits[0].owner[0].id
    assert owner

    results = poll_until(
        lambda: [
            hit
            for hit in client.parameter_groups.search(
                text=seed_prefix,
                owner=[owner],
                types=[pg.type],
                tags=[tag],
                parameters=[parameter],
                additional_field=["owner", "tags", "createdByName"],
                max_items=50,
            )
            if hit.id == pg.id
        ]
    )
    assert_valid_parameter_groups(results, ParameterGroupSearchItem)
    assert results[0].id == pg.id


def test_parameter_group_search_with_source_field_keeps_results_readable(
    client: Albert, seed_prefix: str, seeded_parameter_groups: list[ParameterGroup]
):
    """Test that a field selection without the name still returns each group with its name."""
    seeded = {pg.id: pg for pg in seeded_parameter_groups}
    hits = poll_until(
        lambda: [
            hit
            for hit in client.parameter_groups.search(
                text=seed_prefix, source_field=["albertId"], max_items=50
            )
            if hit.id in seeded
        ]
    )
    assert hits, "Expected seeded parameter groups in the narrowed search results"

    for hit in hits:
        assert hit.name == seeded[hit.id].name


def test_hydrate_pg(client: Albert, seed_prefix: str, seeded_parameter_groups):
    # Filter to this worker's seeds: text search is fuzzy (tokenized) and can rank
    # unrelated or deleted parameter groups
    seeded_ids = {pg.id for pg in seeded_parameter_groups}
    pgs = poll_until(
        lambda: [
            pg
            for pg in client.parameter_groups.search(text=seed_prefix, max_items=100)
            if pg.id in seeded_ids
        ]
    )
    assert pgs, "Expected at least one pg in search results"

    for pg in pgs:
        hydrated = pg.hydrate()

        # identity checks
        assert hydrated.id == pg.id
        assert hydrated.name == pg.name


def test_dupe_raises_error(client: Albert, seeded_parameter_groups: list[ParameterGroup]):
    pg = seeded_parameter_groups[0].model_copy(update={"id": None})
    # reset audit fields
    pg._created = None
    pg._updated = None
    pg.parameters = []
    with pytest.raises(BadRequestError):
        client.parameter_groups.create(parameter_group=pg)


def test_create_rejects_family_only_parameter_before_writes(
    client: Albert,
    seed_prefix: str,
    seeded_parameters,
    seeded_units: list[Unit],
    seeded_unit_families: dict[str, str],
):
    """Test that invalid new parameters do not create a group or tags."""
    name = f"{seed_prefix} - Invalid create"
    tag = f"{seed_prefix}-invalid-create"
    unit = seeded_units[0]

    with pytest.raises(ValueError, match="without unit"):
        client.parameter_groups.create(
            parameter_group=ParameterGroup(
                name=name,
                type=PGType.GENERAL,
                tags=[Tag(tag=tag)],
                parameters=[
                    ParameterValue(
                        parameter=seeded_parameters[0],
                        unit_family=EntityLink(id=seeded_unit_families[unit.id]),
                    )
                ],
            )
        )

    assert client.parameter_groups.get_by_name(name=name) is None
    assert not client.tags.exists(tag=tag)


def test_update_rejects_family_only_parameter_before_writes(
    client: Albert,
    seed_prefix: str,
    seeded_parameters,
    seeded_units: list[Unit],
    seeded_unit_families: dict[str, str],
):
    """Test that invalid parameter updates do not create tags or change the group."""
    tag = f"{seed_prefix}-invalid-update"
    unit = seeded_units[0]
    pg = None
    try:
        pg = client.parameter_groups.create(
            parameter_group=ParameterGroup(
                name=f"{seed_prefix} - Invalid update",
                type=PGType.GENERAL,
            )
        )
        pg = client.parameter_groups.get_by_id(id=pg.id)
        pg.parameters = [
            ParameterValue(
                parameter=seeded_parameters[0],
                unit_family=EntityLink(id=seeded_unit_families[unit.id]),
            )
        ]
        pg.tags = [Tag(tag=tag)]

        with pytest.raises(ValueError, match="without unit"):
            client.parameter_groups.update(parameter_group=pg)

        unchanged = client.parameter_groups.get_by_id(id=pg.id)
        assert not unchanged.parameters
        assert not unchanged.tags
        assert not client.tags.exists(tag=tag)
    finally:
        if pg is not None:
            with suppress(NotFoundError):
                client.parameter_groups.delete(id=pg.id)


def test_duplicate(
    client: Albert, seeded_parameter_groups: list[ParameterGroup], seed_prefix: str
):
    """Test duplicating a parameter group creates a copy with a new ID."""
    source = seeded_parameter_groups[0]
    copy = client.parameter_groups.duplicate(id=source.id, name=f"{seed_prefix} - PG Duplicate")
    try:
        assert isinstance(copy, ParameterGroup)
        assert copy.id and copy.id != source.id
        assert copy.name == f"{seed_prefix} - PG Duplicate"
    finally:
        with suppress(NotFoundError):
            client.parameter_groups.delete(id=copy.id)


def test_update(
    client: Albert,
    seeded_parameter_groups: list[ParameterGroup],
    seed_prefix: str,
):
    pg = [x for x in seeded_parameter_groups if "metadata" in x.name.lower()][0]
    new_name = f"{seed_prefix}-new name"
    pg.name = new_name
    pg.description = f"{seed_prefix}-new description"

    updated_pg = client.parameter_groups.update(parameter_group=pg)

    assert updated_pg.name == new_name
    assert updated_pg.id == pg.id
    assert updated_pg.description == f"{seed_prefix}-new description"


def test_update_tags(
    client: Albert, seeded_parameter_groups: list[ParameterGroup], seeded_tags: list[Tag]
):
    pg = seeded_parameter_groups[0]
    original_tags = [x.id for x in pg.tags]

    new_tag = [x for x in seeded_tags if x.id not in original_tags][0]
    pg.tags.append(new_tag)
    updated_pg = client.parameter_groups.update(parameter_group=pg)
    assert updated_pg is not None
    assert new_tag.id in [x.id for x in updated_pg.tags]
    assert len(updated_pg.tags) == len(original_tags) + 1


def test_update_validations(client: Albert, seeded_parameter_groups: list[ParameterGroup]):
    pg = [x for x in seeded_parameter_groups if "Numbers Parameter Group" in x.name][0]
    pg = client.parameter_groups.get_by_id(id=pg.id)
    param = pg.parameters[0]  # Parameter with number validation

    assert param.validation[0].datatype == DataType.NUMBER
    assert param.validation[0].min == "0"
    assert param.validation[0].max == "100"

    # Update validation
    param.validation[0] = ValueValidation(datatype=DataType.STRING)
    param.value = "Updated Value"
    updated_pg = client.parameter_groups.update(parameter_group=pg)

    assert updated_pg is not None
    updated_param = updated_pg.parameters[0]
    assert updated_param.validation[0].datatype == DataType.STRING
    assert updated_param.value == "Updated Value"


def test_enum_validation_creation(client: Albert, seeded_parameter_groups: list[ParameterGroup]):
    pg = [x for x in seeded_parameter_groups if "Enums Parameter Group" in x.name][0]
    pg = client.parameter_groups.get_by_id(id=pg.id)
    param = pg.parameters[2]  # Parameter with enum validation

    assert param.validation[0].datatype == DataType.ENUM
    assert len(param.validation[0].value) == 2
    assert param.validation[0].value[0].text == "Option1"
    assert param.validation[0].value[1].text == "Option2"


def test_enum_validation_addition(client: Albert, seeded_parameter_groups: list[ParameterGroup]):
    pg = [x for x in seeded_parameter_groups if "Enums Parameter Group" in x.name][0]
    pg = client.parameter_groups.get_by_id(id=pg.id)
    param = pg.parameters[2]  # Parameter with enum validation
    initial_enum_count = len(param.validation[0].value)
    # Add a new enum value
    param.validation[0].value.append(EnumValidationValue(text="Option3"))
    updated_pg = client.parameter_groups.update(parameter_group=pg)

    assert updated_pg is not None
    updated_param = updated_pg.parameters[2]
    assert len(updated_param.validation[0].value) == initial_enum_count + 1
    # make sure it was added to the enum

    assert "Option3" in [x.text for x in updated_param.validation[0].value]
    for param in updated_pg.parameters:
        if (
            not param.validation
            or len(param.validation) == 0
            or param.validation[0].datatype != DataType.ENUM
        ):
            continue
        for v in param.validation[0].value:
            assert v.id is not None


def test_enum_validation_removal(client: Albert, seeded_parameter_groups: list[ParameterGroup]):
    pg = [x for x in seeded_parameter_groups if "Enums Parameter Group" in x.name][0]
    # get current state of the pg
    pg = client.parameter_groups.get_by_id(id=pg.id)
    param = pg.parameters[2]  # Parameter with enum validation

    initial_enum_count = len(param.validation[0].value)

    # Remove an enum value
    param.validation[0].value.pop(1)
    updated_pg = client.parameter_groups.update(parameter_group=pg)

    assert updated_pg is not None
    updated_param = updated_pg.parameters[2]
    assert len(updated_param.validation[0].value) == initial_enum_count - 1
    assert updated_param.validation[0].value[0].text == "Option1"


def test_enum_validation_update(client: Albert, seeded_parameter_groups: list[ParameterGroup]):
    pg = [x for x in seeded_parameter_groups if "Enums Parameter Group" in x.name][0]
    param = pg.parameters[2]  # Parameter with enum validation

    old_options = [x.text for x in param.validation[0].value]

    # Replace the entire enum validation
    param.validation[0].value = [
        EnumValidationValue(text="NewOption1"),
        EnumValidationValue(text="NewOption2"),
    ]
    updated_pg = client.parameter_groups.update(parameter_group=pg)

    assert updated_pg is not None
    updated_param = updated_pg.parameters[2]
    assert len(updated_param.validation[0].value) == 2
    new_options = [x.text for x in updated_param.validation[0].value]
    assert "NewOption1" in new_options
    assert "NewOption2" in new_options
    for old in old_options:
        assert old not in new_options


def test_update_units(
    client: Albert,
    seed_prefix: str,
    seeded_parameters,
    seeded_units: list[Unit],
    seeded_unit_families: dict[str, str],
):
    original_unit = seeded_units[0]
    new_unit = seeded_units[2]
    pg = None
    try:
        pg = client.parameter_groups.create(
            parameter_group=ParameterGroup(
                name=f"{seed_prefix} - Unit update",
                type=PGType.GENERAL,
                parameters=[
                    ParameterValue(
                        parameter=seeded_parameters[0],
                        unit=EntityLink(id=original_unit.id),
                        unit_family=EntityLink(id=seeded_unit_families[original_unit.id]),
                    )
                ],
            )
        )
        pg = client.parameter_groups.get_by_id(id=pg.id)
        param = pg.parameters[0]
        param.unit = EntityLink(id=new_unit.id)
        param.unit_family = EntityLink(id=seeded_unit_families[new_unit.id])

        updated_pg = client.parameter_groups.update(parameter_group=pg)

        updated_param = updated_pg.parameters[0]
        assert updated_param.unit.id == new_unit.id
        assert updated_param.unit.id != original_unit.id
        assert updated_param.unit_family.id == seeded_unit_families[new_unit.id]
    finally:
        if pg is not None:
            with suppress(NotFoundError):
                client.parameter_groups.delete(id=pg.id)


def test_unit_pair_clearing(
    client: Albert,
    seed_prefix: str,
    seeded_parameters,
    seeded_units: list[Unit],
    seeded_unit_families: dict[str, str],
):
    """Test rejecting family-only clearing and clearing a complete unit pair."""
    unit = seeded_units[0]
    pg = None
    try:
        pg = client.parameter_groups.create(
            parameter_group=ParameterGroup(
                name=f"{seed_prefix} - Pair clearing",
                type=PGType.GENERAL,
                parameters=[
                    ParameterValue(
                        parameter=seeded_parameters[0],
                        unit=EntityLink(id=unit.id),
                        unit_family=EntityLink(id=seeded_unit_families[unit.id]),
                    )
                ],
            )
        )
        pg = client.parameter_groups.get_by_id(id=pg.id)
        parameter = pg.parameters[0]
        assert parameter.unit.id == unit.id
        assert parameter.unit_family.id == seeded_unit_families[unit.id]

        parameter.unit_family = None
        with pytest.raises(ValueError, match="without also clearing unit"):
            client.parameter_groups.update(parameter_group=pg)

        parameter.unit = None
        cleared = client.parameter_groups.update(parameter_group=pg)
        assert cleared.parameters[0].unit is None
        assert cleared.parameters[0].unit_family is None
    finally:
        if pg is not None:
            with suppress(NotFoundError):
                client.parameter_groups.delete(id=pg.id)


def test_update_required(client: Albert, seeded_parameter_groups: list[ParameterGroup]):
    """Test setting and unsetting the required flag on a parameter in a parameter group."""
    pg = client.parameter_groups.get_by_id(id=seeded_parameter_groups[0].id)
    param = pg.parameters[0]
    assert not param.required

    param.required = True
    updated_pg = client.parameter_groups.update(parameter_group=pg)
    updated_param = next(x for x in updated_pg.parameters if x.id == param.id)
    assert updated_param.required is True

    updated_param.required = False
    restored_pg = client.parameter_groups.update(parameter_group=updated_pg)
    restored_param = next(x for x in restored_pg.parameters if x.id == param.id)
    assert not restored_param.required


def test_new_parameter_enum_ids_populated(
    client: Albert,
    seeded_parameter_groups: list[ParameterGroup],
    seeded_parameters,
):
    """Test that enum IDs are assigned when a new parameter with ENUM validation is added via update."""
    pg = [x for x in seeded_parameter_groups if "Enums Parameter Group" in x.name][0]
    pg = client.parameter_groups.get_by_id(id=pg.id)

    pg.parameters.append(
        ParameterValue(
            parameter=seeded_parameters[4],
            validation=[
                ValueValidation(
                    datatype=DataType.ENUM,
                    value=[
                        EnumValidationValue(text="EnumRepro1"),
                        EnumValidationValue(text="EnumRepro2"),
                    ],
                )
            ],
        )
    )
    updated_pg = client.parameter_groups.update(parameter_group=pg)

    new_param = next(p for p in updated_pg.parameters if p.id == seeded_parameters[4].id)
    assert new_param.validation[0].datatype == DataType.ENUM
    assert len(new_param.validation[0].value) == 2
    for v in new_param.validation[0].value:
        assert v.id is not None, f"Enum value '{v.text}' has no ID"


def test_update_keeps_repeated_parameter_rows(
    client: Albert, seed_prefix: str, static_consumeable_parameter
):
    """Test that renaming a group keeps every row of a parameter used more than once."""
    pg = client.parameter_groups.create(
        parameter_group=ParameterGroup(
            name=f"{seed_prefix} - Repeated Rows PG",
            type=PGType.GENERAL,
            parameters=[
                ParameterValue(
                    parameter=static_consumeable_parameter,
                    category=ParameterCategory.SPECIAL,
                    short_name=short_name,
                )
                for short_name in ("Mold 1", "Mold 2", "Mold 3")
            ],
        )
    )
    try:
        fetched = client.parameter_groups.get_by_id(id=pg.id)
        before = sorted((p.sequence, p.short_name) for p in fetched.parameters)
        assert len(before) == 3
        payload = fetched.model_dump(by_alias=True, exclude_none=True)
        payload["name"] = f"{seed_prefix} - Repeated Rows PG renamed"
        resent = ParameterGroup(**payload)
        assert all(p.sequence is None for p in resent.parameters)

        updated = client.parameter_groups.update(parameter_group=resent)

        assert updated.name == f"{seed_prefix} - Repeated Rows PG renamed"
        assert sorted((p.sequence, p.short_name) for p in updated.parameters) == before
    finally:
        with suppress(NotFoundError):
            client.parameter_groups.delete(id=pg.id)


def test_create_with_special_type_saves_special_parameter(
    client: Albert, seed_prefix: str, static_consumeable_parameter
):
    """Test that creating a group with a special_type parameter saves that parameter (AI-3305)."""
    pg = client.parameter_groups.create(
        parameter_group=ParameterGroup(
            name=f"{seed_prefix} - Special Type Create PG",
            type=PGType.GENERAL,
            parameters=[
                ParameterValue(
                    parameter=static_consumeable_parameter,
                    category=ParameterCategory.SPECIAL,
                    special_type=SpecialParameterType.CONSUMABLES,
                    short_name="Substrate",
                )
            ],
        )
    )
    try:
        fetched = client.parameter_groups.get_by_id(id=pg.id)

        assert [(p.id, p.category, p.short_name) for p in fetched.parameters] == [
            (static_consumeable_parameter.id, ParameterCategory.SPECIAL, "Substrate")
        ]
    finally:
        with suppress(NotFoundError):
            client.parameter_groups.delete(id=pg.id)


def test_update_appends_special_parameter_with_special_type(
    client: Albert, seed_prefix: str, static_consumeable_parameter
):
    """Test that appending a special_type parameter on update saves it (AI-3305)."""
    pg = client.parameter_groups.create(
        parameter_group=ParameterGroup(
            name=f"{seed_prefix} - Special Type Append PG",
            type=PGType.GENERAL,
            parameters=[
                ParameterValue(
                    parameter=static_consumeable_parameter,
                    category=ParameterCategory.SPECIAL,
                    short_name="Mold",
                )
            ],
        )
    )
    try:
        fetched = client.parameter_groups.get_by_id(id=pg.id)
        fetched.parameters.append(
            ParameterValue(
                id=static_consumeable_parameter.id,
                category=ParameterCategory.SPECIAL,
                special_type=SpecialParameterType.CONSUMABLES,
                short_name="Substrate",
            )
        )

        client.parameter_groups.update(parameter_group=fetched)

        reread = client.parameter_groups.get_by_id(id=pg.id)
        assert sorted(p.short_name for p in reread.parameters) == ["Mold", "Substrate"]
    finally:
        with suppress(NotFoundError):
            client.parameter_groups.delete(id=pg.id)
