import pytest
from pydantic import ValidationError

from albert.resources.parameter_groups import (
    DataType,
    Operator,
    ParameterGroup,
    ParameterGroupSearchItem,
    ParameterValue,
)
from albert.resources.parameters import Parameter, ParameterCategory


def test_parameter_value_requires_id_or_parameter():
    """Test that a ParameterValue must be given either an id or a parameter object."""
    with pytest.raises(ValidationError):
        ParameterValue(value="500")


def test_parameter_value_populates_fields_from_parameter():
    """Test that supplying a parameter object populates id, category, and name."""
    parameter = Parameter(name="Temperature", albertId="PRM123", category="Normal")
    value = ParameterValue(parameter=parameter, value="500")

    assert value.id == "PRM123"
    assert value.category == ParameterCategory.NORMAL
    assert value.name == "Temperature"
    # `parameter` itself is excluded from serialization
    assert "parameter" not in value.model_dump(by_alias=True, exclude_none=True)


def test_parameter_value_malformed_dict_value_coerced_to_none():
    """Test that a malformed dict value with no id is coerced to None (IN-10)."""
    value = ParameterValue(id="PRM123", value={"foo": "bar"})
    assert value.value is None


def test_parameter_value_valid_dict_value_passes_through():
    """Test that a dict value with an id is not coerced away."""
    value = ParameterValue.model_construct(id="PRM123", value={"id": "INV1"})
    assert value.value == {"id": "INV1"}


def test_parameter_group_search_item_sanitizes_owner_tags_acl_team_missing_id():
    """Test that entity-link list fields without an id are dropped from search items."""
    raw = {
        "albertId": "PRG23111",
        "name": "sdfgfdgd",
        "owner": [{}, {"id": "USR1", "name": "Alice"}],
        "tags": [{"id": "TAG1"}, {}],
        "acl": [{}],
        "team": [{"id": "USR2"}, {}],
    }
    item = ParameterGroupSearchItem(**raw)
    assert [o.id for o in item.owner] == ["USR1"]
    assert [t.id for t in item.tags] == ["TAG1"]
    assert item.acl == []
    assert [t.id for t in item.team] == ["USR2"]


def test_parameter_group_search_item_sanitize_entity_link_lists_passes_non_list_through():
    """Test that a non-list value for owner/tags/acl/team is left untouched."""
    item = ParameterGroupSearchItem(
        name="x", albertId="PRG1", owner=None, tags=None, acl=None, team=None
    )
    assert item.owner is None
    assert item.tags is None


def test_parameter_group_search_item_sanitizes_empty_entity_link_metadata():
    """Some tenants have parameter-group metadata whose entity-link fields were
    cleared server-side to `[{}]` instead of `[]`, which fails `MetadataItem`
    validation.
    """
    raw = {
        "albertId": "PRG23111",
        "name": "sdfgfdgd",
        "metadata": {
            "AdvCTDSTPT_1": [{}],
            "AdvPGLSPTINV_2": [{}],
            "ADVNUMPTPG_1": 23,
            "ADVNUMPTPG_2": 445,
        },
    }
    item = ParameterGroupSearchItem(**raw)
    assert item.metadata["AdvCTDSTPT_1"] == []
    assert item.metadata["AdvPGLSPTINV_2"] == []
    assert item.metadata["ADVNUMPTPG_1"] == 23
    assert item.metadata["ADVNUMPTPG_2"] == 445


def test_parameter_group_metadata_non_dict_value_is_left_to_type_validation():
    """Test that a non-dict metadata value bypasses sanitization and fails normal type checks."""
    with pytest.raises(ValidationError):
        ParameterGroup(name="x", metadata=[1, 2, 3])


def test_parameter_group_sanitizes_empty_entity_link_metadata():
    """Same defect as above but against the hydrated ParameterGroup model."""
    raw = {
        "albertId": "PRG23111",
        "name": "sdfgfdgd",
        "class": "shared",
        "Metadata": {
            "AdvCTDSTPT_1": [{}],
            "bareEmptyLink": {},
            "ADVNUMPTPG_1": 23,
        },
    }
    pg = ParameterGroup(**raw)
    assert pg.metadata["AdvCTDSTPT_1"] == []
    assert "bareEmptyLink" not in pg.metadata
    assert pg.metadata["ADVNUMPTPG_1"] == 23


@pytest.mark.parametrize(
    ("datatype", "operator", "value"),
    [
        ("date", "after", "2026-06-02"),
        ("date", "before", "2026-06-02"),
        ("timestamp", "after", "2026-06-02T08:00:00+00:00"),
        ("timestamp", "before", "2026-06-02T08:00:00+00:00"),
    ],
)
def test_parameter_value_accepts_date_validation_operators(datatype, operator, value):
    """Test that a date or timestamp validation with before or after parses and round-trips."""
    rule = {"datatype": datatype, "operator": operator, "value": value}
    parsed = ParameterValue.model_validate({"id": "PRM1396", "validation": [rule]})

    assert parsed.validation[0].datatype == DataType(datatype)
    assert parsed.validation[0].operator == Operator(operator)
    dumped = parsed.validation[0].model_dump(by_alias=True, mode="json", exclude_none=True)
    assert dumped == rule


# Properties of `Parameter` in api-parametergroup `rest/parametergroup.yaml`, which sets
# `additionalProperties: false`. Any other key is a 400 (AI-3305).
PARAMETER_GROUP_API_PARAMETER_KEYS = {
    "id",
    "name",
    "originalName",
    "category",
    "categoryName",
    "shortName",
    "originalShortName",
    "required",
    "value",
    "validation",
    "Unit",
    "UnitFamily",
    "sequence",
    "Added",
}


def test_parameter_value_special_type_parses_but_is_not_serialized():
    """Test that special_type is read from a payload but never sent (AI-3305)."""
    value = ParameterValue.model_validate(
        {"id": "PRM4", "category": "Special", "specialType": "Consumables"}
    )

    assert value.special_type == "Consumables"
    assert "specialType" not in value.model_dump(by_alias=True, exclude_none=True)


def test_parameter_group_with_special_type_dumps_api_valid_parameters():
    """Test that a group with a special_type parameter dumps only keys the API accepts."""
    group = ParameterGroup(
        name="Coating",
        type="batch",
        Parameters=[
            ParameterValue(
                id="PRM4",
                category="Special",
                special_type="Consumables",
                short_name="Substrate Consumable",
            )
        ],
    )

    dumped = group.model_dump(by_alias=True, exclude_none=True, mode="json")

    for parameter in dumped["Parameters"]:
        assert set(parameter) <= PARAMETER_GROUP_API_PARAMETER_KEYS


def test_parameter_value_special_type_not_in_json_schema():
    """Test that specialType is hidden from the JSON schema the agent tools are built from."""
    assert "specialType" not in ParameterValue.model_json_schema(by_alias=True)["properties"]
    assert "specialType" not in str(ParameterGroup.model_json_schema(by_alias=True))
