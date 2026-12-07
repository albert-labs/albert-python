"""Unit tests for the Cas resource model wire format."""

import pytest
from pydantic import ValidationError

from albert.resources.cas import Cas


def test_cas_parses_linked_substance_id() -> None:
    """Test that a payload's substanceId is exposed as substance_id."""
    cas = Cas.model_validate({"number": "7732-18-5", "substanceId": "SUB123"})

    assert cas.substance_id == "SUB123"


def test_cas_substance_id_defaults_to_none_when_absent() -> None:
    """Test that a payload without substanceId parses with substance_id None."""
    cas = Cas.model_validate({"number": "7732-18-5"})

    assert cas.substance_id is None


def test_cas_substance_id_is_never_serialized() -> None:
    """Test that substance_id stays out of dumps so it is never sent back on writes."""
    cas = Cas.model_validate({"number": "7732-18-5", "substanceId": "SUB123"})

    dumped = cas.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert "substanceId" not in dumped
    assert "substance_id" not in dumped


def test_cas_substance_id_is_read_only() -> None:
    """Test that assigning substance_id raises instead of mutating the entry."""
    cas = Cas.model_validate({"number": "7732-18-5", "substanceId": "SUB123"})

    with pytest.raises(ValidationError):
        cas.substance_id = "SUB456"
