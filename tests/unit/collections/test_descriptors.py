from albert.collections.descriptors import _calculate_payload, _mixtures_payload
from albert.resources.descriptors import (
    DescriptorFamily,
    MixtureBasis,
    MixtureComponent,
    MixtureInput,
)


def _mixture() -> MixtureInput:
    return MixtureInput(
        id="INV1",
        composition=[
            MixtureComponent(smiles="CCO", weight=70),
            MixtureComponent(smiles="O", weight=30),
        ],
    )


def test_calculate_payload_omits_config_when_no_selection() -> None:
    """No names and no families leaves the service on its default descriptor set."""
    assert _calculate_payload(smiles=["CCO"], names=None, families=None) == {"smiles": ["CCO"]}


def test_calculate_payload_sends_names_and_family_values() -> None:
    """Names and families are combined, and a family is sent as its wire value."""
    payload = _calculate_payload(
        smiles=["CCO"],
        names=["MolecularWeight"],
        families=[DescriptorFamily.COMPOSITION],
    )
    assert payload == {
        "smiles": ["CCO"],
        "config": {"names": ["MolecularWeight"], "families": ["composition"]},
    }


def test_calculate_payload_keeps_an_explicit_empty_selection() -> None:
    """An empty list is the caller's selection, so it is sent rather than omitted."""
    payload = _calculate_payload(smiles=["CCO"], names=[], families=None)
    assert payload["config"] == {"names": []}


def test_mixtures_payload_serializes_composition_and_basis() -> None:
    """Each mixture sends its id and composition, and the basis is always sent."""
    payload = _mixtures_payload(
        mixtures=[_mixture()], names=None, families=None, basis=MixtureBasis.MOLE
    )
    assert payload == {
        "mixtures": [
            {
                "id": "INV1",
                "composition": [
                    {"smiles": "CCO", "weight": 70},
                    {"smiles": "O", "weight": 30},
                ],
            }
        ],
        "basis": "mole",
    }


def test_mixtures_payload_sends_selection_and_mass_basis() -> None:
    """Names and families combine like calculate, and the mass basis is sent as its value."""
    payload = _mixtures_payload(
        mixtures=[_mixture()],
        names=["MolecularWeight"],
        families=[DescriptorFamily.COMPOSITION],
        basis=MixtureBasis.MASS,
    )
    assert payload["config"] == {"names": ["MolecularWeight"], "families": ["composition"]}
    assert payload["basis"] == "mass"


def test_mixtures_payload_omits_config_and_unset_id() -> None:
    """No selection leaves the service on its defaults, and a mixture without id omits it."""
    mixture = MixtureInput(composition=[MixtureComponent(smiles="CCO", weight=100)])
    payload = _mixtures_payload(
        mixtures=[mixture], names=None, families=None, basis=MixtureBasis.MOLE
    )
    assert "config" not in payload
    assert payload["mixtures"] == [{"composition": [{"smiles": "CCO", "weight": 100}]}]
