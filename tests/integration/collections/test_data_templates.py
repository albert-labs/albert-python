from contextlib import suppress
from pathlib import Path
from uuid import uuid4

import pandas as pd
import pytest

from albert import Albert
from albert.core.shared.enums import PaginationMode
from albert.core.shared.models.base import EntityLink
from albert.exceptions import ForbiddenError, InternalServerError, NotFoundError
from albert.resources.attachments import Attachment, AttachmentCategory
from albert.resources.data_columns import DataColumn
from albert.resources.data_templates import (
    Axis,
    CurveDataEntityLink,
    CurveExample,
    DataColumnValue,
    DataTemplate,
    DataTemplateSearchItem,
)
from albert.resources.lists import ListItemCategory
from albert.resources.parameter_groups import (
    DataType,
    EnumValidationValue,
    Operator,
    ParameterCategory,
    ParameterValue,
    ValueValidation,
)
from albert.resources.parameters import Parameter, SpecialParameterType
from albert.resources.tags import Tag
from albert.resources.units import Unit
from albert.resources.units_v4 import UnitV4, UnitV4Origin
from albert.resources.users import User
from tests.utils.wait import poll_until

pytestmark = pytest.mark.xdist_group("datatemplates")


def assert_valid_data_template_items(
    items: list[DataTemplate | DataTemplateSearchItem], expected_type: type
):
    """Assert that returned items are valid DataTemplate or SearchItem instances."""
    assert items, f"No {expected_type.__name__} items returned"
    for item in items[:10]:
        assert isinstance(item, expected_type), (
            f"Expected {expected_type.__name__}, got {type(item).__name__}"
        )
        assert isinstance(item.name, str)
        assert isinstance(item.id, str)
        assert item.id.startswith("DAT")


def test_data_template_get_all_basic(
    client: Albert, seed_prefix: str, seeded_data_templates: list[DataTemplate]
):
    """Test get_all returns hydrated DataTemplate results."""
    seeded_ids = {template.id for template in seeded_data_templates}
    results = poll_until(
        lambda: [
            template
            for template in client.data_templates.get_all(name=seed_prefix, max_items=100)
            if template.id in seeded_ids
        ]
    )
    assert_valid_data_template_items(results, DataTemplate)


def test_data_template_search(
    client: Albert, seed_prefix: str, seeded_data_templates: list[DataTemplate]
):
    """Test search filters and additional fields."""
    seeded_ids = {dt.id for dt in seeded_data_templates}
    hits = poll_until(
        lambda: [
            dt
            for dt in client.data_templates.search(
                name=seed_prefix,
                additional_field=["owner", "tags", "createdByName", "standards"],
                max_items=50,
            )
            if dt.id in seeded_ids
        ]
    )
    assert hits, "Expected seeded data templates in search results"

    candidate = next(
        (
            dt
            for dt in hits
            if (dt.owner and len(dt.owner) > 0)
            and (dt.tags and len(dt.tags) > 0)
            and (dt.data_columns and len(dt.data_columns) > 0)
        ),
        None,
    )
    if candidate is None:
        assert_valid_data_template_items(hits, DataTemplateSearchItem)
        return

    owner = candidate.owner[0].name or candidate.owner[0].id
    tag = candidate.tags[0].tag or candidate.tags[0].id
    data_column = candidate.data_columns[0].name or candidate.data_columns[0].id

    assert owner is not None
    assert tag is not None
    assert data_column is not None

    standard_org = None
    if candidate.standards and len(candidate.standards) > 0:
        standard_org = candidate.standards[0].get("standardOrganization")

    results = poll_until(
        lambda: [
            dt
            for dt in client.data_templates.search(
                name=seed_prefix,
                owner=[owner],
                tags=[tag],
                data_columns=[data_column],
                standard_organization=[standard_org] if standard_org else None,
                additional_field=["owner", "tags", "createdByName", "standards"],
                max_items=10,
            )
            if dt.id == candidate.id
        ]
    )
    assert_valid_data_template_items(results, DataTemplateSearchItem)


def test_data_template_search_with_source_field_keeps_results_readable(
    client: Albert, seed_prefix: str, seeded_data_templates: list[DataTemplate]
):
    """Test that a field selection without the ID still returns each template with its ID."""
    seeded = {dt.id: dt for dt in seeded_data_templates}
    hits = poll_until(
        lambda: [
            dt
            for dt in client.data_templates.search(
                name=seed_prefix, source_field=["name"], max_items=50
            )
            if dt.id in seeded
        ]
    )
    assert hits, "Expected seeded data templates in the narrowed search results"

    for dt in hits:
        assert dt.name == seeded[dt.id].name


def test_data_template_search_uses_cursor_pagination(
    client: Albert, seed_prefix: str, monkeypatch: pytest.MonkeyPatch
):
    """Test search returns scoped matches exactly once across cursor pages."""
    monkeypatch.setattr("albert.core.pagination.DEFAULT_LIMIT", 1)
    search_token = uuid4().hex
    data_templates = []
    try:
        for suffix in ("first", "second"):
            data_templates.append(
                client.data_templates.create(
                    data_template=DataTemplate(
                        name=f"{seed_prefix}-{search_token}-cursor-{suffix}"
                    )
                )
            )
        template_ids = [template.id for template in data_templates]

        def search_all_matches():
            results = client.data_templates.search(name=search_token)
            matches = list(results)
            assert results.mode == PaginationMode.SEARCH_AFTER
            assert results.json["limit"] == 1
            scoped_matches = [item for item in matches if item.id in template_ids]
            return scoped_matches, results.has_more, results.json["searchAfter"]

        matches, has_more, final_cursor = poll_until(
            search_all_matches,
            predicate=lambda result: sorted(item.id for item in result[0]) == sorted(template_ids),
        )
        assert sorted(item.id for item in matches) == sorted(template_ids)
        assert not has_more
        assert final_cursor

        early_results = client.data_templates.search(name=search_token, max_items=1)
        assert len(list(early_results)) == 1
        assert early_results.has_more
    finally:
        for template in data_templates:
            with suppress(NotFoundError):
                client.data_templates.delete(id=template.id)


def test_data_template_get_by_name(client: Albert, seeded_data_templates: list[DataTemplate]):
    """Test get_by_name returns a hydrated match or None if not found."""
    name = seeded_data_templates[0].name
    expected_id = seeded_data_templates[0].id

    results = poll_until(
        lambda: (
            [found] if (found := client.data_templates.get_by_name(name=name)) is not None else []
        )
    )
    assert results, "Expected get_by_name to find seeded data template"
    result = results[0]
    assert result.name == name
    assert result.id == expected_id

    chaos_name = "thisIsNotAValidNamethisIsNotAValidNamethisIsNotAValidNamethisIsNotAValidName"
    assert client.data_templates.get_by_name(name=chaos_name) is None


def test_get_by_id(client: Albert, seeded_data_templates: list[DataTemplate]):
    """Test retrieving a data template by its ID and verifying its attributes."""
    dt = client.data_templates.get_by_id(id=seeded_data_templates[0].id)
    assert dt.name == seeded_data_templates[0].name
    assert dt.id == seeded_data_templates[0].id


def test_get_by_ids(client: Albert, seeded_data_templates: list[DataTemplate]):
    """Test retrieving multiple data templates by their IDs."""
    ids = [x.id for x in seeded_data_templates]
    dt = client.data_templates.get_by_ids(ids=ids)
    assert len(dt) == len(seeded_data_templates)
    assert {template.id for template in dt} == set(ids)
    expected_by_id = {template.id: template for template in seeded_data_templates}
    for template in dt:
        assert template.id in expected_by_id
        assert template.name == expected_by_id[template.id].name


def test_duplicate(client: Albert, seeded_data_templates: list[DataTemplate], seed_prefix: str):
    """Test duplicating a data template creates a copy with a new ID."""
    source = seeded_data_templates[0]
    copy = client.data_templates.duplicate(id=source.id, name=f"{seed_prefix} - DT Duplicate")
    try:
        assert isinstance(copy, DataTemplate)
        assert copy.id and copy.id != source.id
        assert copy.name == f"{seed_prefix} - DT Duplicate"
    finally:
        with suppress(NotFoundError):
            client.data_templates.delete(id=copy.id)


def test_update_tags(
    client: Albert, seeded_data_templates: list[DataTemplate], seeded_tags: list[Tag]
):
    """Test updating tags on a data template."""
    dt = seeded_data_templates[0]  # "Data Template 1"
    original_tags = [x.tag for x in dt.tags]

    new_tag = [x for x in seeded_tags if x.tag not in original_tags][0]
    dt.tags = dt.tags + [new_tag]

    updated_dt = client.data_templates.update(data_template=dt)
    assert updated_dt is not None
    assert new_tag.tag in [x.tag for x in updated_dt.tags]
    assert len(updated_dt.tags) == len(original_tags) + 1


def test_update_owner(
    client: Albert,
    seeded_data_templates: list[DataTemplate],
    static_user: User,
):
    """Test updating owner for data templates."""
    dt = next(x for x in seeded_data_templates if "ACL Data Template" in x.name)
    dt = client.data_templates.get_by_id(
        id=dt.id
    )  # Get hydrated to ensure users_with_access is populated
    original_acl = dt.users_with_access or []
    original_ids = {entry.id for entry in original_acl if getattr(entry, "id", None)}

    user_to_add = None
    for user in client.users.search(max_items=50):
        if not user.id or user.id == static_user.id or user.id in original_ids:
            continue
        try:
            user_to_add = client.users.get_by_id(id=user.id)
            break
        except (NotFoundError, ForbiddenError):
            continue

    if user_to_add is None:
        pytest.skip("No eligible user returned by users.search() for ACL update.")

    dt.users_with_access = [*original_acl, user_to_add]
    updated_dt = client.data_templates.update(data_template=dt)
    assert updated_dt.users_with_access is not None
    assert user_to_add.id in [entry.id for entry in updated_dt.users_with_access]

    updated_dt.users_with_access = original_acl
    restored_dt = client.data_templates.update(data_template=updated_dt)
    assert restored_dt.users_with_access is not None
    assert user_to_add.id not in [entry.id for entry in restored_dt.users_with_access]


def test_update_metadata(client: Albert, seeded_data_templates: list[DataTemplate]):
    """Test updating metadata on a data template."""
    dt = next(
        (x for x in seeded_data_templates if "Parameters Metadata Data Template" in x.name),
        None,
    )
    assert dt is not None
    assert dt.parameter_values

    original_ids = sorted([p.id for p in dt.parameter_values])
    original_sequences = sorted([p.sequence for p in dt.parameter_values if p.sequence])

    dt.metadata = dt.metadata or {}
    metadata_key = "test_datatemplates_string_field"
    assert metadata_key in dt.metadata
    dt.metadata[metadata_key] = "SDK metadata test value"

    updated_dt = client.data_templates.update(data_template=dt)

    assert updated_dt.metadata is not None
    assert updated_dt.metadata.get(metadata_key) == "SDK metadata test value"
    assert updated_dt.parameter_values is not None
    assert sorted([p.id for p in updated_dt.parameter_values]) == original_ids
    assert (
        sorted([p.sequence for p in updated_dt.parameter_values if p.sequence])
        == original_sequences
    )


def test_update_validations(client: Albert, seeded_data_templates: list[DataTemplate]):
    """Test updating validations on a data template."""
    dt = seeded_data_templates[2]
    column = [
        x
        for x in dt.data_column_values
        if (len(x.validation) > 0 and x.validation[0].datatype == DataType.ENUM)
    ][0]  # Data column with enum validation
    assert column.validation[0].datatype == DataType.ENUM
    assert len(column.validation[0].value) == 2

    # Update validation
    column.validation = [ValueValidation(datatype=DataType.STRING)]
    column.value = "Updated Value"
    updated_dt = client.data_templates.update(data_template=dt)

    assert updated_dt is not None
    updated_column = updated_dt.data_column_values[0]
    assert updated_column.validation[0].datatype == DataType.STRING
    assert updated_column.value == "Updated Value"


def test_date_validation_datatype_on_data_template(
    client: Albert, seeded_data_templates: list[DataTemplate]
):
    """Test that data templates with date validation datatype deserialize correctly."""
    dt = seeded_data_templates[2]
    column = dt.data_column_values[0]
    original_validation = column.validation
    original_value = column.value

    column.validation = [
        ValueValidation(
            datatype=DataType.DATE,
            min="2026-01-01",
            max="2026-12-31",
            operator=Operator.BETWEEN,
        )
    ]
    column.value = "2026-05-21"
    updated_dt = client.data_templates.update(data_template=dt)

    assert updated_dt is not None
    updated_column = next(
        x for x in updated_dt.data_column_values if x.data_column_id == column.data_column_id
    )
    assert updated_column.validation[0].datatype == DataType.DATE
    assert updated_column.validation[0].min == "2026-01-01"
    assert updated_column.validation[0].max == "2026-12-31"
    assert updated_column.value == "2026-05-21"

    fetched_dt = client.data_templates.get_by_id(id=dt.id)
    fetched_column = next(
        x for x in fetched_dt.data_column_values if x.data_column_id == column.data_column_id
    )
    assert fetched_column.validation[0].datatype == DataType.DATE

    column.validation = original_validation
    column.value = original_value
    client.data_templates.update(data_template=dt)


def test_enum_validation_creation(client: Albert, seeded_data_templates: list[DataTemplate]):
    """Test that enum validation can be created and contains expected values."""
    dt = seeded_data_templates[5]  # "Data Template 1"
    column = [
        x
        for x in dt.data_column_values
        if (len(x.validation) > 0 and x.validation[0].datatype == DataType.ENUM)
    ][0]  # Data column with enum validation

    assert column.validation[0].datatype == DataType.ENUM
    assert len(column.validation[0].value) == 2
    assert column.validation[0].value[0].text == "Option1"
    assert column.validation[0].value[1].text == "Option2"


def test_enum_validation_update(client: Albert, seeded_data_templates: list[DataTemplate]):
    """Test that enum validation options are fully replaced in a data template."""
    dt = seeded_data_templates[5]  # "Data Template 1"
    column = [
        x
        for x in dt.data_column_values
        if (len(x.validation) > 0 and x.validation[0].datatype == DataType.ENUM)
    ][0]  # Data column with enum validation
    old_options = [x.text for x in column.validation[0].value]
    # Replace the entire enum validation
    column.validation[0].value.extend(
        [
            EnumValidationValue(text="NewOption1"),
            EnumValidationValue(text="NewOption2"),
        ]
    )
    updated_dt = client.data_templates.update(data_template=dt)

    refreshed_column = [
        x
        for x in updated_dt.data_column_values
        if (len(x.validation) > 0 and x.validation[0].datatype == DataType.ENUM)
    ][0]
    refreshed_column.value = "NewOption1"
    updated_dt = client.data_templates.update(data_template=updated_dt)
    updated_column = updated_dt.data_column_values[0]
    assert len(updated_column.validation[0].value) == 4
    new_options = [x.text for x in updated_column.validation[0].value]
    assert "NewOption1" in new_options
    assert "NewOption2" in new_options
    for old in old_options:
        assert old in new_options


@pytest.fixture
def calculation_dt(client: Albert, seeded_data_columns: list[DataColumn], seed_prefix: str):
    from contextlib import suppress

    from albert.exceptions import NotFoundError
    from albert.resources.data_templates import DataColumnValue

    # Step 1: create without calculation so the backend doesn't lock in validation=[number]
    dt = client.data_templates.create(
        data_template=DataTemplate(
            name=f"{seed_prefix} - Calculation Test",
            data_column_values=[
                DataColumnValue(data_column=seeded_data_columns[0]),
                DataColumnValue(data_column=seeded_data_columns[2]),
            ],
        )
    )

    # Step 2: add calculation via PATCH — backend clears validation to [] on this path
    col = next(c for c in dt.data_column_values if c.data_column_id == seeded_data_columns[2].id)
    col.calculation = "=COL1"
    dt = client.data_templates.update(data_template=dt)

    yield dt

    with suppress(NotFoundError):
        client.data_templates.delete(id=dt.id)


def test_update_delete_data_column(
    client: Albert, seeded_data_columns: list[DataColumn], seed_prefix: str
):
    """Test removing a data column from a data template via update."""
    dt = client.data_templates.create(
        data_template=DataTemplate(
            name=f"{seed_prefix} - Delete Column Test",
            data_column_values=[
                DataColumnValue(data_column=seeded_data_columns[0]),
                DataColumnValue(data_column=seeded_data_columns[1]),
            ],
        )
    )
    try:
        original_count = len(dt.data_column_values)
        column_to_delete = next(
            x for x in dt.data_column_values if x.data_column_id == seeded_data_columns[1].id
        )

        dt.data_column_values = [
            x for x in dt.data_column_values if x.data_column_id != column_to_delete.data_column_id
        ]
        updated_dt = client.data_templates.update(data_template=dt)

        assert len(updated_dt.data_column_values) == original_count - 1
        assert column_to_delete.data_column_id not in [
            x.data_column_id for x in updated_dt.data_column_values
        ]
        assert seeded_data_columns[0].id in [
            x.data_column_id for x in updated_dt.data_column_values
        ]
    finally:
        with suppress(NotFoundError):
            client.data_templates.delete(id=dt.id)


def test_update_with_existing_and_new_data_columns(
    client: Albert, seeded_data_columns: list[DataColumn], seed_prefix: str
):
    """Test that an update keeps an existing column and adds a new numeric column."""
    existing_column = seeded_data_columns[0]
    new_column = seeded_data_columns[1]
    dt = client.data_templates.create(
        data_template=DataTemplate(
            name=f"{seed_prefix} - Existing and New Column Test",
            data_column_values=[DataColumnValue(data_column=existing_column)],
        )
    )
    try:
        assert new_column.id not in [x.data_column_id for x in dt.data_column_values]
        dt.data_column_values.append(
            DataColumnValue(
                data_column_id=new_column.id,
                name=new_column.name,
                sequence="COL999",
            )
        )

        updated_dt = client.data_templates.update(data_template=dt)

        assert existing_column.id in [x.data_column_id for x in updated_dt.data_column_values]
        added_column = next(
            x for x in updated_dt.data_column_values if x.data_column_id == new_column.id
        )
        assert added_column.sequence is not None
        assert added_column.sequence != "COL999"
        assert added_column.validation == [ValueValidation(datatype=DataType.NUMBER)]
    finally:
        with suppress(NotFoundError):
            client.data_templates.delete(id=dt.id)


def test_update_partial_data_column_list_keeps_omitted_columns_when_not_removing(
    client: Albert, seeded_data_columns: list[DataColumn], seed_prefix: str
):
    """Test that with remove_omitted_rows=False a partial list keeps the unlisted columns."""
    dt = client.data_templates.create(
        data_template=DataTemplate(
            name=f"{seed_prefix} - Partial Column Update Test",
            data_column_values=[
                DataColumnValue(data_column=seeded_data_columns[0]),
                DataColumnValue(data_column=seeded_data_columns[1]),
            ],
        )
    )
    try:
        original_ids = sorted(x.data_column_id for x in dt.data_column_values)
        kept = next(
            x for x in dt.data_column_values if x.data_column_id == seeded_data_columns[0].id
        )

        updated_dt = client.data_templates.update(
            data_template=DataTemplate(id=dt.id, name=dt.name, data_column_values=[kept]),
            remove_omitted_rows=False,
        )

        assert sorted(x.data_column_id for x in updated_dt.data_column_values) == original_ids
    finally:
        with suppress(NotFoundError):
            client.data_templates.delete(id=dt.id)


def test_enum_option_readded_reuses_original_id(
    client: Albert, seeded_data_columns: list[DataColumn], seed_prefix: str
):
    """Test that removing an enum option and re-adding the same text reuses its original ID."""
    dt = client.data_templates.create(
        data_template=DataTemplate(
            name=f"{seed_prefix} - Enum Re-add Test",
            data_column_values=[
                DataColumnValue(
                    data_column=seeded_data_columns[0],
                    validation=[
                        ValueValidation(
                            datatype=DataType.ENUM,
                            value=[
                                EnumValidationValue(text="Keep"),
                                EnumValidationValue(text="Readd"),
                            ],
                        )
                    ],
                )
            ],
        )
    )
    try:
        dt = client.data_templates.get_by_id(id=dt.id)
        original = {x.text: x.id for x in dt.data_column_values[0].validation[0].value}
        assert original["Readd"] is not None

        dt.data_column_values[0].validation[0].value = [
            x for x in dt.data_column_values[0].validation[0].value if x.text != "Readd"
        ]
        removed_dt = client.data_templates.update(data_template=dt)
        assert [x.text for x in removed_dt.data_column_values[0].validation[0].value] == ["Keep"]

        removed_dt.data_column_values[0].validation[0].value.append(
            EnumValidationValue(text="Readd")
        )
        readded_dt = client.data_templates.update(data_template=removed_dt)

        readded = {x.text: x.id for x in readded_dt.data_column_values[0].validation[0].value}
        assert readded == original
    finally:
        with suppress(NotFoundError):
            client.data_templates.delete(id=dt.id)


def test_update_calculation(client: Albert, calculation_dt: DataTemplate):
    """Test updating calculation on a data template data column."""
    column = next(x for x in calculation_dt.data_column_values if x.calculation is not None)

    updated_calculation = "=COL1 * 2"
    column.calculation = updated_calculation

    updated_dt = client.data_templates.update(data_template=calculation_dt)

    assert updated_dt is not None
    updated_column = next(
        x for x in updated_dt.data_column_values if x.sequence == column.sequence
    )
    assert updated_column.calculation == updated_calculation


def test_update_units(client: Albert, seed_prefix: str, static_length_units: dict[str, UnitV4]):
    """Test updating units on a data template."""
    data_column = client.data_columns.create(
        data_column=DataColumn(name=f"{seed_prefix} - Unit update")
    )
    dt = None
    try:
        meter = static_length_units["m"]
        millimeter = static_length_units["mm"]
        family_id = meter.unit_families[0].id
        dt = client.data_templates.create(
            data_template=DataTemplate(
                name=f"{seed_prefix} - Unit update",
                data_column_values=[
                    DataColumnValue(
                        data_column=data_column,
                        value="1",
                        unit=EntityLink(id=meter.id),
                        unit_family=EntityLink(id=family_id),
                    )
                ],
            )
        )
        dt = client.data_templates.get_by_id(id=dt.id)
        column = dt.data_column_values[0]
        original_unit = column.unit

        column.unit = EntityLink(id=millimeter.id)
        column.unit_family = EntityLink(id=family_id)
        updated_dt = client.data_templates.update(data_template=dt)

        updated_column = updated_dt.data_column_values[0]
        assert updated_column.unit.id == millimeter.id
        assert updated_column.unit.id != original_unit.id
        assert updated_column.unit_family.id == family_id
    finally:
        if dt is not None:
            with suppress(NotFoundError):
                client.data_templates.delete(id=dt.id)
        with suppress(NotFoundError):
            client.data_columns.delete(id=data_column.id)


def test_create_rejects_family_only_parameter_before_writes(
    client: Albert,
    seed_prefix: str,
    seeded_parameters: list[Parameter],
    static_length_units: dict[str, UnitV4],
):
    """Test that invalid new parameters do not create a template or tags."""
    name = f"{seed_prefix} - Invalid create"
    tag = f"{seed_prefix}-invalid-create"
    family_id = static_length_units["m"].unit_families[0].id

    with pytest.raises(ValueError, match="without unit"):
        client.data_templates.create(
            data_template=DataTemplate(
                name=name,
                tags=[Tag(tag=tag)],
                parameter_values=[
                    ParameterValue(
                        id=seeded_parameters[0].id,
                        unit_family=EntityLink(id=family_id),
                    )
                ],
            )
        )

    assert client.data_templates.get_by_name(name=name) is None
    assert not client.tags.exists(tag=tag)


def test_update_rejects_family_only_parameter_before_writes(
    client: Albert,
    seed_prefix: str,
    seeded_parameters: list[Parameter],
    static_length_units: dict[str, UnitV4],
):
    """Test that invalid new parameters do not apply other template changes."""
    family_id = static_length_units["m"].unit_families[0].id
    tag = f"{seed_prefix}-invalid-update"
    data_column = client.data_columns.create(
        data_column=DataColumn(name=f"{seed_prefix} - Invalid update column")
    )
    dt = None
    try:
        dt = client.data_templates.create(
            data_template=DataTemplate(name=f"{seed_prefix} - Invalid update")
        )
        original_column_ids = {column.data_column_id for column in dt.data_column_values or []}
        assert data_column.id not in original_column_ids
        dt.data_column_values = [DataColumnValue(data_column=data_column)]
        dt.parameter_values = [
            ParameterValue(
                id=seeded_parameters[0].id,
                unit_family=EntityLink(id=family_id),
            )
        ]
        dt.tags = [Tag(tag=tag)]

        with pytest.raises(ValueError, match="without unit"):
            client.data_templates.update(data_template=dt)

        unchanged = client.data_templates.get_by_id(id=dt.id)
        assert {
            column.data_column_id for column in unchanged.data_column_values or []
        } == original_column_ids
        assert not unchanged.parameter_values
        assert not unchanged.tags
        assert not client.tags.exists(tag=tag)
    finally:
        if dt is not None:
            with suppress(NotFoundError):
                client.data_templates.delete(id=dt.id)
        with suppress(NotFoundError):
            client.data_columns.delete(id=data_column.id)


def test_update_unit_pairs_across_families(
    client: Albert, seed_prefix: str, static_length_units: dict[str, UnitV4]
):
    """Test replacing column and parameter unit pairs with a different family."""
    kilogram = next(
        unit
        for unit in client.units_v4.search(
            text="kg",
            origin=[UnitV4Origin.ALBERT_MANAGED],
            family_name=["Mass"],
            max_items=100,
        )
        if unit.symbol == "kg"
    )
    meter = static_length_units["m"]
    length_family_id = meter.unit_families[0].id
    mass_family_id = kilogram.unit_families[0].id
    data_column = client.data_columns.create(
        data_column=DataColumn(name=f"{seed_prefix} - Pair replacement column")
    )
    parameter = None
    dt = None
    try:
        parameter = client.parameters.create(
            parameter=Parameter(name=f"{seed_prefix} - Pair replacement parameter")
        )
        dt = client.data_templates.create(
            data_template=DataTemplate(
                name=f"{seed_prefix} - Pair replacement",
                data_column_values=[
                    DataColumnValue(
                        data_column=data_column,
                        unit=EntityLink(id=meter.id),
                        unit_family=EntityLink(id=length_family_id),
                    )
                ],
                parameter_values=[
                    ParameterValue(
                        id=parameter.id,
                        unit=EntityLink(id=meter.id),
                        unit_family=EntityLink(id=length_family_id),
                    )
                ],
            )
        )
        dt = client.data_templates.get_by_id(id=dt.id)
        column = dt.data_column_values[0]
        parameter_value = dt.parameter_values[0]
        assert length_family_id != mass_family_id
        assert column.unit.id == meter.id
        assert column.unit_family.id == length_family_id
        assert parameter_value.unit.id == meter.id
        assert parameter_value.unit_family.id == length_family_id
        column.unit = EntityLink(id=kilogram.id)
        column.unit_family = EntityLink(id=mass_family_id)
        parameter_value.unit = EntityLink(id=kilogram.id)
        parameter_value.unit_family = EntityLink(id=mass_family_id)

        updated = client.data_templates.update(data_template=dt)

        updated_column = updated.data_column_values[0]
        updated_parameter = updated.parameter_values[0]
        assert updated_column.unit.id == kilogram.id
        assert updated_column.unit_family.id == mass_family_id
        assert updated_parameter.unit.id == kilogram.id
        assert updated_parameter.unit_family.id == mass_family_id

        updated_column.unit_family = None
        updated_parameter.unit_family = None
        with pytest.raises(ValueError, match="without also clearing unit"):
            client.data_templates.update(data_template=updated)

        updated_column.unit = None
        updated_parameter.unit = None
        cleared = client.data_templates.update(data_template=updated)
        cleared_column = cleared.data_column_values[0]
        cleared_parameter = cleared.parameter_values[0]
        assert cleared_column.unit is None
        assert cleared_column.unit_family is None
        assert cleared_parameter.unit is None
        assert cleared_parameter.unit_family is None
    finally:
        if dt is not None:
            with suppress(NotFoundError):
                client.data_templates.delete(id=dt.id)
        with suppress(NotFoundError):
            client.data_columns.delete(id=data_column.id)
        if parameter is not None:
            with suppress(NotFoundError):
                client.parameters.delete(id=parameter.id)


def test_update_enum_options_with_unit_pair_replacement(
    client: Albert,
    seed_prefix: str,
    seeded_parameters: list[Parameter],
    seeded_units: list[Unit],
    seeded_unit_families: dict[str, str],
):
    """Test that enum options persist when replacing a parameter's unit pair."""
    initial_unit = seeded_units[0]
    replacement_unit = seeded_units[1]
    initial_family_id = seeded_unit_families[initial_unit.id]
    replacement_family_id = seeded_unit_families[replacement_unit.id]
    dt = None
    try:
        dt = client.data_templates.create(
            data_template=DataTemplate(
                name=f"{seed_prefix} - Enum pair replacement",
                parameter_values=[
                    ParameterValue(
                        id=seeded_parameters[2].id,
                        value="OptionA",
                        unit=EntityLink(id=initial_unit.id),
                        unit_family=EntityLink(id=initial_family_id),
                        validation=[
                            ValueValidation(
                                datatype=DataType.ENUM,
                                value=[
                                    EnumValidationValue(text="OptionA"),
                                    EnumValidationValue(text="OptionB"),
                                ],
                            )
                        ],
                    )
                ],
            )
        )
        dt = client.data_templates.get_by_id(id=dt.id)
        parameter = dt.parameter_values[0]
        assert initial_family_id != replacement_family_id
        assert parameter.validation is not None
        parameter.unit = EntityLink(id=replacement_unit.id)
        parameter.unit_family = EntityLink(id=replacement_family_id)
        parameter.validation[0].value = [
            EnumValidationValue(text="OptionA"),
            EnumValidationValue(text="OptionC"),
        ]

        updated = client.data_templates.update(data_template=dt)

        updated_parameter = updated.parameter_values[0]
        assert updated_parameter.unit.id == replacement_unit.id
        assert updated_parameter.unit_family.id == replacement_family_id
        assert updated_parameter.validation is not None
        assert {option.text for option in updated_parameter.validation[0].value} == {
            "OptionA",
            "OptionC",
        }
        assert updated_parameter.value == "OptionA"
    finally:
        if dt is not None:
            with suppress(NotFoundError):
                client.data_templates.delete(id=dt.id)


def test_update_parameters_and_data_columns(
    client: Albert,
    seeded_data_templates: list[DataTemplate],
    seeded_parameters: list[Parameter],
    seeded_data_columns: list[DataColumn],
):
    """Test updating parameters and data columns in a data template."""
    # Find the Parameters Data Template
    dt = next(
        (x for x in seeded_data_templates if "Parameters Data Template" in x.name),
        None,
    )
    assert dt is not None
    # Update parameter value and validation
    assert dt.parameter_values and len(dt.parameter_values) > 0

    inital_length = len(dt.parameter_values)
    param = dt.parameter_values[0]
    param.value = "999.99"
    param.validation = [
        ValueValidation(
            datatype=DataType.NUMBER,
            min="10",
            max="1000",
            operator=Operator.BETWEEN,
        )
    ]
    # Add a new parameter with validation
    new_param = ParameterValue(
        id=seeded_parameters[1].id,  # Use a unique id for the test
        value="555.55",
        validation=[
            ValueValidation(
                datatype=DataType.NUMBER,
                min="1",
                max="999",
                operator=Operator.BETWEEN,
            )
        ],
    )
    dt.parameter_values.append(new_param)
    # Update data column value and validation
    assert dt.data_column_values and len(dt.data_column_values) > 0
    col = next(x for x in dt.data_column_values if x.data_column_id == seeded_data_columns[0].id)
    col.value = "84.0"
    col.validation = [
        ValueValidation(
            datatype=DataType.NUMBER,
            min="10",
            max="200",
            operator=Operator.BETWEEN,
        )
    ]
    # col_sequence = col.sequence

    updated_dt = client.data_templates.update(data_template=dt)

    assert updated_dt is not None
    # Check parameter update
    assert updated_dt.parameter_values[0].value == "999.99"
    assert updated_dt.parameter_values[0].validation[0].min == "10"
    assert updated_dt.parameter_values[0].validation[0].max == "1000"
    # Check new parameter addition

    assert len(updated_dt.parameter_values) == inital_length + 1
    found_new_param = [p for p in updated_dt.parameter_values if p.id == new_param.id][0]
    assert found_new_param.value == "555.55"
    assert found_new_param.validation[0].min == "1"
    assert found_new_param.validation[0].max == "999"
    # Check data column update
    updated_dc = next(
        x for x in updated_dt.data_column_values if x.data_column_id == seeded_data_columns[0].id
    )
    assert updated_dc.value == "84.0"
    assert updated_dc.validation[0].min == "10"
    assert updated_dc.validation[0].max == "200"


def test_update_enum_validations_on_data_column_and_parameter(
    client: Albert,
    seeded_data_templates: list[DataTemplate],
    seeded_data_columns: list[DataColumn],
    seeded_parameters: list[Parameter],
):
    """Test updating enum validations on a data template's data column and parameter."""
    # Find the Enum Validation Data Template
    dt = next(
        (
            x
            for x in seeded_data_templates
            if "Enum Validation Data Template With Parameter" in x.name
        ),
        None,
    )

    assert dt is not None
    # Update data column enum validation
    col = next(
        x
        for x in dt.data_column_values
        if x.validation and x.validation[0].datatype.name == "ENUM"
    )

    assert col.validation is not None and col.validation[0].datatype.name == "ENUM"
    # Add a new enum option and change an existing one
    col_enum_values = col.validation[0].value

    assert isinstance(col_enum_values, list)
    col_enum_values.append(EnumValidationValue(text="OptionC"))
    col_enum_values[1].text = "OptionB-Updated"

    # Update parameter enum validation
    param = next(
        x
        for x in dt.parameter_values
        if (x.validation and x.validation[0].datatype.name == "ENUM")
    )
    assert param.validation and param.validation[0].datatype.name == "ENUM"
    param_enum_values = param.validation[0].value
    param_enum_values[1].text = "ParamOption2-Updated"
    param.value = param_enum_values[0].text
    assert isinstance(param_enum_values, list)
    param_enum_values.append(EnumValidationValue(text="ParamOption3"))
    param.value = "ParamOption3"

    updated_dt = client.data_templates.update(data_template=dt)
    assert updated_dt is not None
    # Check data column enum update
    updated_col = next(
        x for x in updated_dt.data_column_values if x.data_column_id == seeded_data_columns[1].id
    )
    updated_col_enum_texts = [x.text for x in updated_col.validation[0].value]
    assert "OptionC" in updated_col_enum_texts
    assert "OptionB-Updated" in updated_col_enum_texts
    # Check parameter enum update
    updated_param = next(x for x in updated_dt.parameter_values if x.id == seeded_parameters[2].id)
    updated_param_enum_texts = [x.text for x in updated_param.validation[0].value]
    assert "ParamOption3" in updated_param_enum_texts
    assert "ParamOption2-Updated" in updated_param_enum_texts
    assert updated_param.value == "ParamOption3"


def test_hydrate_data_template(client: Albert, seed_prefix: str, seeded_data_templates):
    """Test that data templates can be hydrated correctly."""
    # Filter to this worker's seeds: name search is fuzzy (tokenized) and can rank
    # unrelated or deleted templates
    seeded_ids = {dt.id for dt in seeded_data_templates}
    data_templates = poll_until(
        lambda: [
            dt
            for dt in client.data_templates.search(name=seed_prefix, max_items=100)
            if dt.id in seeded_ids
        ]
    )
    assert data_templates, "Expected at least one data_template in search results"

    for data_template in data_templates:
        hydrated = data_template.hydrate()

        # identity checks
        assert hydrated.id == data_template.id
        assert hydrated.name == data_template.name


def test_update_required_parameter(
    client: Albert,
    seeded_data_templates: list[DataTemplate],
):
    """Test setting and unsetting the required flag on a parameter in a data template."""
    dt = next(
        (x for x in seeded_data_templates if "Parameters Data Template" in x.name),
        None,
    )
    assert dt is not None and dt.parameter_values

    param = dt.parameter_values[0]
    assert not param.required

    param.required = True
    updated_dt = client.data_templates.update(data_template=dt)
    updated_param = next(x for x in updated_dt.parameter_values if x.id == param.id)
    assert updated_param.required is True

    updated_param.required = False
    restored_dt = client.data_templates.update(data_template=updated_dt)
    restored_param = next(x for x in restored_dt.parameter_values if x.id == param.id)
    assert not restored_param.required


def test_add_parameters_enum_ids_populated(
    client: Albert,
    seeded_data_templates: list[DataTemplate],
    seeded_parameters: list[Parameter],
):
    """Test that enum IDs are assigned when parameters with ENUM validation are added via add_parameters."""
    dt = next(
        (x for x in seeded_data_templates if "Parameters Data Template" in x.name),
        None,
    )
    assert dt is not None

    updated_dt = client.data_templates.add_parameters(
        data_template_id=dt.id,
        parameters=[
            ParameterValue(
                id=seeded_parameters[3].id,
                validation=[
                    ValueValidation(
                        datatype=DataType.ENUM,
                        value=[
                            EnumValidationValue(text="EnumA"),
                            EnumValidationValue(text="EnumB"),
                        ],
                    )
                ],
            )
        ],
    )

    added_param = next(
        (p for p in updated_dt.parameter_values if p.id == seeded_parameters[3].id),
        None,
    )
    assert added_param is not None
    assert added_param.validation[0].datatype == DataType.ENUM
    assert len(added_param.validation[0].value) == 2
    for v in added_param.validation[0].value:
        assert v.id is not None, f"Enum value '{v.text}' has no ID"


def test_add_data_columns_default_number_validation(
    client: Albert,
    seeded_data_columns: list[DataColumn],
    seed_prefix: str,
):
    """Test add_data_columns applies NUMBER validation when none is provided."""
    data_column = client.data_columns.create(
        data_column=DataColumn(name=f"{seed_prefix} - default validation column"),
    )
    dt = client.data_templates.create(
        data_template=DataTemplate(
            name=f"{seed_prefix} - default validation template",
            data_column_values=[],
        )
    )
    try:
        updated_dt = client.data_templates.add_data_columns(
            data_template_id=dt.id,
            data_columns=[DataColumnValue(data_column_id=data_column.id)],
        )
        added_column = next(
            col for col in updated_dt.data_column_values if col.data_column_id == data_column.id
        )
        assert added_column.validation
        assert added_column.validation[0].datatype == DataType.NUMBER

        fetched_dt = client.data_templates.get_by_id(id=dt.id)
        fetched_column = next(
            col for col in fetched_dt.data_column_values if col.data_column_id == data_column.id
        )
        assert fetched_column.validation
        assert fetched_column.validation[0].datatype == DataType.NUMBER
    finally:
        with suppress(NotFoundError):
            client.data_templates.delete(id=dt.id)
        with suppress(NotFoundError):
            client.data_columns.delete(id=data_column.id)


def test_upload_and_attach_script_to_data_template(
    client: Albert,
    seeded_data_templates: list[DataTemplate],
    seed_prefix: str,
):
    """Test uploading a script and attaching it to a data template."""
    data_template = seeded_data_templates[0]
    available_extensions = list(
        client.lists.get_all(
            category=ListItemCategory.EXTENSIONS,
            list_type="extensions",
            max_items=1,
        )
    )
    if not available_extensions:
        pytest.skip("No extensions configured in tenant")
    extension = available_extensions[0]

    attachment = client.attachments.upload_and_attach_script_to_data_template(
        data_template_id=data_template.id,
        file_path=Path("tests/data/etl.py"),
        name=f"{seed_prefix} etl script",
        extension_names=[extension.name],
    )
    try:
        assert isinstance(attachment, Attachment)
        assert attachment.parent_id == data_template.id
        assert attachment.category == AttachmentCategory.SCRIPT
        assert attachment.key == f"{data_template.id}/automated_scripts/etl.py"
        assert attachment.metadata is not None
        assert attachment.metadata.extensions is not None
        assert any(ext.id == extension.id for ext in attachment.metadata.extensions)

        by_parent = client.attachments.get_by_parent_ids(parent_ids=[data_template.id])
        attached_ids = {item.id for item in by_parent.get(data_template.id, [])}
        assert attachment.id in attached_ids
    finally:
        with suppress(NotFoundError):
            client.attachments.delete(id=attachment.id)


def test_upload_and_attach_script_to_data_template_unknown_extension(
    client: Albert,
    seeded_data_templates: list[DataTemplate],
    seed_prefix: str,
):
    """Test unknown extension names raise a clear error."""
    data_template = seeded_data_templates[0]
    with pytest.raises(ValueError, match="not found in the extensions list"):
        client.attachments.upload_and_attach_script_to_data_template(
            data_template_id=data_template.id,
            file_path=Path("tests/data/etl.py"),
            name=f"{seed_prefix} invalid extension script",
            extension_names=["not-a-real-extension"],
        )


def test_upload_and_attach_script_to_data_template_requires_py_suffix(
    client: Albert,
    seeded_data_templates: list[DataTemplate],
    seed_prefix: str,
):
    """Test non-Python script files are rejected."""
    data_template = seeded_data_templates[0]
    with pytest.raises(ValueError, match="must have a .py extension"):
        client.attachments.upload_and_attach_script_to_data_template(
            data_template_id=data_template.id,
            file_path=Path("tests/data/dontpanic.jpg"),
            name=f"{seed_prefix} invalid script file",
            extension_names=["csv"],
        )


@pytest.mark.xfail(
    reason="Curve settings update intermittently never persists on test tenants (SUP-2328)",
    strict=False,
)
def test_get_curve_example_round_trip(client: Albert, seed_prefix: str):
    """Test a curve example reads back as the uploaded CSV, and a missing example is None."""
    dt_id = None
    dc_ids = []
    try:
        dc_stress = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - example stress")
        )
        dc_strain = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - example strain")
        )
        dc_curve = client.data_columns.create(
            data_column=DataColumn(name=f"{seed_prefix} - example curve")
        )
        dc_ids = [dc_stress.id, dc_strain.id, dc_curve.id]
        dt = client.data_templates.create(
            data_template=DataTemplate(
                name=f"{seed_prefix} - curve example dt",
                data_column_values=[DataColumnValue(data_column=dc_curve)],
            )
        )
        dt_id = dt.id
        curve_col = dt.data_column_values[0]
        curve_col.validation = [ValueValidation(datatype=DataType.CURVE)]
        curve_col.curve_data = [
            CurveDataEntityLink(id=dc_stress.id, name=dc_stress.name, axis=Axis.X),
            CurveDataEntityLink(id=dc_strain.id, name=dc_strain.name, axis=Axis.Y),
        ]

        client.data_templates.update(data_template=dt)

        assert (
            client.data_templates.get_curve_example(
                data_template_id=dt_id, data_column_id=dc_curve.id
            )
            is None
        )

        client.data_templates.set_curve_example(
            data_template_id=dt_id,
            data_column_id=dc_curve.id,
            example=CurveExample(
                file_path="tests/data/curve_test.csv",
                field_mapping={"Stress": dc_stress.name, "Strain": dc_strain.name},
            ),
        )
        df = client.data_templates.get_curve_example(
            data_template_id=dt_id, data_column_name=dc_curve.name
        )

        expected = pd.read_csv("tests/data/curve_test.csv", dtype=str)
        pd.testing.assert_frame_equal(df.astype(str), expected, check_dtype=False)
    finally:
        if dt_id:
            with suppress(NotFoundError):
                client.data_templates.delete(id=dt_id)
        for dc_id in dc_ids:
            # TODO(backend, SUP-2324): api-datacolumn's delete splices the parent template's
            # column list by the curve child record's missing sequence (findIndex -> -1),
            # emptying it, so the follow-up column delete 500s. Drop InternalServerError once
            # fixed.
            with suppress(NotFoundError, InternalServerError):
                client.data_columns.delete(id=dc_id)


def test_add_parameters_with_special_type_saves_special_parameter(
    client: Albert, seed_prefix: str, static_consumeable_parameter: Parameter
):
    """Test that adding a special_type parameter to a data template saves it (AI-3305)."""
    dt = client.data_templates.create(
        data_template=DataTemplate(name=f"{seed_prefix} - Special Type DT {uuid4().hex[:8]}")
    )
    try:
        client.data_templates.add_parameters(
            data_template_id=dt.id,
            parameters=[
                ParameterValue(
                    parameter=static_consumeable_parameter,
                    category=ParameterCategory.SPECIAL,
                    special_type=SpecialParameterType.CONSUMABLES,
                    short_name="Substrate",
                )
            ],
        )

        fetched = client.data_templates.get_by_id(id=dt.id)
        assert [(p.id, p.category, p.short_name) for p in fetched.parameter_values] == [
            (static_consumeable_parameter.id, ParameterCategory.SPECIAL, "Substrate")
        ]
    finally:
        with suppress(NotFoundError):
            client.data_templates.delete(id=dt.id)
