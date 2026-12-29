import pytest

from albert.collections.molecular_descriptors import _calculate_payload
from albert.resources.descriptors import DescriptorFamily
from albert.resources.molecular_descriptors import MolecularDescriptorMixingBasis


def test_calculate_payload_defaults_to_the_mass_basis() -> None:
    """With no selection, only the ids and the mass basis are sent."""
    assert _calculate_payload(
        inventory_ids=["INVA102"],
        names=None,
        families=None,
        basis=MolecularDescriptorMixingBasis.MASS,
    ) == {"inventoryIds": ["INVA102"], "mixing": {"basis": "mass"}}


def test_calculate_payload_sends_names_as_descriptor_refs() -> None:
    """Each name is sent as a descriptor reference by id."""
    payload = _calculate_payload(
        inventory_ids=["INVA102"],
        names=["MolecularWeight", "NumAtoms"],
        families=None,
        basis=MolecularDescriptorMixingBasis.MASS,
    )

    assert payload["descriptors"] == [{"id": "MolecularWeight"}, {"id": "NumAtoms"}]


def test_calculate_payload_sends_family_wire_values_and_the_mole_basis() -> None:
    """A family is sent as its wire value, and the mole basis is sent as given."""
    payload = _calculate_payload(
        inventory_ids=["INVA102"],
        names=None,
        families=[DescriptorFamily.PHYSICOCHEMICAL, DescriptorFamily.COMPOSITION],
        basis=MolecularDescriptorMixingBasis.MOLE,
    )

    assert payload["families"] == ["physicochemical", "composition"]
    assert payload["mixing"] == {"basis": "mole"}


def test_calculate_payload_keeps_an_explicit_empty_selection() -> None:
    """An empty list is the caller's selection, so it is sent rather than omitted."""
    payload = _calculate_payload(
        inventory_ids=["INVA102"],
        names=[],
        families=None,
        basis=MolecularDescriptorMixingBasis.MASS,
    )

    assert payload["descriptors"] == []


def test_calculate_payload_rejects_no_ids() -> None:
    """An empty id list is rejected before any call."""
    with pytest.raises(ValueError, match="1 to 300"):
        _calculate_payload(
            inventory_ids=[],
            names=None,
            families=None,
            basis=MolecularDescriptorMixingBasis.MASS,
        )


def test_calculate_payload_rejects_more_than_300_ids() -> None:
    """The platform calculates at most 300 inventory items in one call."""
    ids = [f"INV{i}" for i in range(301)]

    with pytest.raises(ValueError, match="1 to 300"):
        _calculate_payload(
            inventory_ids=ids,
            names=None,
            families=None,
            basis=MolecularDescriptorMixingBasis.MASS,
        )


def test_calculate_payload_accepts_300_ids() -> None:
    """The 300-id platform maximum is accepted."""
    ids = [f"INV{i}" for i in range(300)]

    payload = _calculate_payload(
        inventory_ids=ids,
        names=None,
        families=None,
        basis=MolecularDescriptorMixingBasis.MASS,
    )

    assert payload["inventoryIds"] == ids


def test_calculate_payload_rejects_duplicate_ids() -> None:
    """Duplicate ids are rejected before any call, and the message names them."""
    with pytest.raises(ValueError, match="must be unique.*INVA1"):
        _calculate_payload(
            inventory_ids=["INVA1", "INVA2", "INVA1"],
            names=None,
            families=None,
            basis=MolecularDescriptorMixingBasis.MASS,
        )
