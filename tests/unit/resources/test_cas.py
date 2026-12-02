"""Unit tests for the Cas resource model wire format."""

from albert.resources.cas import Cas


def test_cas_parses_linked_substance_id() -> None:
    """Test that a payload's substanceId is exposed as substance_id."""
    cas = Cas.model_validate({"number": "7732-18-5", "substanceId": "SUB123"})

    assert cas.substance_id == "SUB123"


def test_cas_substance_id_defaults_to_none_when_absent() -> None:
    """Test that a payload without substanceId parses with substance_id None."""
    cas = Cas.model_validate({"number": "7732-18-5"})

    assert cas.substance_id is None


def test_cas_substance_id_wire_round_trip() -> None:
    """Test that substance_id serializes to substanceId and round-trips."""
    cas = Cas(number="7732-18-5", substance_id="SUB123")

    dumped = cas.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert dumped["substanceId"] == "SUB123"
    assert Cas.model_validate(dumped).substance_id == "SUB123"
