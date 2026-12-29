import os

import pytest

from albert.client import Albert
from albert.resources.descriptors import DescriptorFamily
from albert.resources.molecular_descriptors import MolecularDescriptorMixingBasis

# Comma-separated inventory ids with a composition (raw materials) to calculate for.
INVENTORY_IDS_ENV = "ALBERT_MOLECULAR_DESCRIPTOR_INVENTORY_IDS"


@pytest.fixture(scope="module")
def descriptor_inventory_ids() -> list[str]:
    """The inventory ids to calculate for, or skip when the env var is unset."""
    ids = [part.strip() for part in os.environ.get(INVENTORY_IDS_ENV, "").split(",")]
    ids = [part for part in ids if part]
    if not ids:
        pytest.skip(f"{INVENTORY_IDS_ENV} is not set")
    return ids


def test_calculate_returns_one_result_per_id_in_request_order(
    client: Albert, descriptor_inventory_ids: list[str]
) -> None:
    """Test that results match the requested ids in order, with coverage in range."""
    calculated = client.molecular_descriptors.calculate(inventory_ids=descriptor_inventory_ids)

    assert [result.inventory_id for result in calculated.results] == descriptor_inventory_ids
    assert calculated.mixing.basis == MolecularDescriptorMixingBasis.MASS
    assert all(0 <= result.coverage <= 1 for result in calculated.results)


def test_calculate_named_descriptor_returns_its_value_and_unit(
    client: Albert, descriptor_inventory_ids: list[str]
) -> None:
    """Test that an explicit name is calculated and returned with its unit."""
    calculated = client.molecular_descriptors.calculate(
        inventory_ids=descriptor_inventory_ids, names=["MolecularWeight"]
    )

    succeeded = [result for result in calculated.results if result.reason is None]
    if not succeeded:
        pytest.skip("None of the given inventory ids has a calculable composition.")
    for result in succeeded:
        assert len(result.values) == 1
        weight = result.values[0]
        assert weight.descriptor_id == "MolecularWeight"
        assert weight.unit == "Da"
        assert isinstance(weight.value, float)


def test_calculate_by_family_returns_only_that_family(
    client: Albert, descriptor_inventory_ids: list[str]
) -> None:
    """Test that a family expands to its descriptors and nothing else."""
    calculated = client.molecular_descriptors.calculate(
        inventory_ids=descriptor_inventory_ids,
        families=[DescriptorFamily.PHYSICOCHEMICAL],
    )

    family_names = {
        item.name
        for item in client.descriptors.list_info(all=True)
        if "physicochemical" in item.families
    }
    for result in calculated.results:
        if result.reason is not None:
            continue
        assert result.values
        assert {value.descriptor_id for value in result.values} <= family_names


def test_calculate_echoes_the_mole_basis(
    client: Albert, descriptor_inventory_ids: list[str]
) -> None:
    """Test that the mole basis is applied and echoed back."""
    calculated = client.molecular_descriptors.calculate(
        inventory_ids=descriptor_inventory_ids,
        basis=MolecularDescriptorMixingBasis.MOLE,
    )

    assert calculated.mixing.basis == MolecularDescriptorMixingBasis.MOLE
