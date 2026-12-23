"""Unit tests for SubstanceV4 resource models."""

from albert.resources.substance_v4 import SubstanceV4Identifier


def test_identifier_accepts_inciname() -> None:
    """Test that inciname is a valid identifier type for creating substances."""
    identifier = SubstanceV4Identifier(attributeName="inciname", value="Aqua")

    assert identifier.model_dump(by_alias=True) == {"attributeName": "inciname", "value": "Aqua"}
