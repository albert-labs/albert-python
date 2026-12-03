"""Shared helpers for the design-space integration tests."""

import uuid

import pytest

from albert.client import Albert
from albert.resources.design_spaces import DesignSpace

ignore_in_ten0 = pytest.mark.skip(
    reason="Design functionality is not available in the TEN0 test environment.",
)

builder_not_deployed = pytest.mark.skip(
    reason="Design-space builder is not available in the TEN0 test environment.",
)


def create_space(client: Albert, parent_id: str, name_suffix: str) -> DesignSpace:
    """Create a private empty draft design space for one test."""
    return client.design_spaces.create(
        name=f"TEST - {name_suffix} {uuid.uuid4()}",
        parent_id=parent_id,
        description="SDK integration test space.",
    )
