from albert.collections.descriptors import _calculate_payload, _mixtures_payload
from albert.resources.descriptors import (
    DescriptorFamily,
    MixtureBasis,
    MixtureComponent,
    MixtureDescriptors,
    MixtureFailureReason,
    MixtureInput,
    MixtureOmissionReason,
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
    assert _calculate_payload(smiles=["CCO"], names=None, families=None, presets=None) == {
        "smiles": ["CCO"]
    }


def test_calculate_payload_sends_names_and_family_values() -> None:
    """Names and families are combined, and a family is sent as its wire value."""
    payload = _calculate_payload(
        smiles=["CCO"],
        names=["MolecularWeight"],
        families=[DescriptorFamily.COMPOSITION],
        presets=None,
    )
    assert payload == {
        "smiles": ["CCO"],
        "config": {"names": ["MolecularWeight"], "families": ["composition"]},
    }


def test_calculate_payload_keeps_an_explicit_empty_selection() -> None:
    """An empty list is the caller's selection, so it is sent rather than omitted."""
    payload = _calculate_payload(smiles=["CCO"], names=[], families=None, presets=None)
    assert payload["config"] == {"names": []}


def test_mixtures_payload_serializes_composition_and_basis() -> None:
    """Each mixture sends its id and composition, and the basis is always sent."""
    payload = _mixtures_payload(
        mixtures=[_mixture()], names=None, families=None, presets=None, basis=MixtureBasis.MASS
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
        "basis": "mass",
    }


def test_mixtures_payload_sends_selection_and_mass_basis() -> None:
    """Names and families combine like calculate, and the mass basis is sent as its value."""
    payload = _mixtures_payload(
        mixtures=[_mixture()],
        names=["MolecularWeight"],
        families=[DescriptorFamily.COMPOSITION],
        presets=None,
        basis=MixtureBasis.MASS,
    )
    assert payload["config"] == {"names": ["MolecularWeight"], "families": ["composition"]}
    assert payload["basis"] == "mass"


def test_mixtures_payload_omits_config_and_unset_id() -> None:
    """No selection leaves the service on its defaults, and a mixture without id omits it."""
    mixture = MixtureInput(composition=[MixtureComponent(smiles="CCO", weight=100)])
    payload = _mixtures_payload(
        mixtures=[mixture], names=None, families=None, presets=None, basis=MixtureBasis.MOLE
    )
    assert payload == {
        "mixtures": [{"composition": [{"smiles": "CCO", "weight": 100}]}],
        "basis": "mole",
    }


def test_calculate_payload_sends_presets() -> None:
    """Presets are sent as given and union with names on the service."""
    payload = _calculate_payload(
        smiles=["CCO"], names=["OxygenCount"], families=None, presets=["surface_asd"]
    )
    assert payload["config"] == {"names": ["OxygenCount"], "presets": ["surface_asd"]}


def test_mixtures_payload_sends_presets() -> None:
    payload = _mixtures_payload(
        mixtures=[_mixture()],
        names=None,
        families=None,
        presets=["silicon_network"],
        basis=MixtureBasis.MASS,
    )
    assert payload["config"] == {"presets": ["silicon_network"]}


def test_mixture_descriptors_parses_omitted_reasons() -> None:
    """Omissions arrive as name plus reason and parse into the enum."""
    result = MixtureDescriptors.model_validate(
        {
            "id": "INV1",
            "basis": "mass",
            "fractions": [1.0],
            "descriptors": [],
            "omitted": [
                {"name": "NHToNCRatio", "reason": "notMixable"},
                {"name": "HBondAcceptorCount", "reason": "componentFailed"},
            ],
        }
    )
    assert result.omitted[0].reason is MixtureOmissionReason.NOT_MIXABLE
    assert result.omitted[1].reason is MixtureOmissionReason.COMPONENT_FAILED


def test_mixture_descriptors_parses_a_failed_mixture() -> None:
    """A mixture that could not be calculated carries its reason and the positions."""
    result = MixtureDescriptors.model_validate(
        {
            "id": "INV1",
            "basis": "mass",
            "fractions": [],
            "descriptors": [],
            "omitted": [],
            "reason": "invalidStructure",
            "failed_components": [1, 2],
        }
    )
    assert result.reason is MixtureFailureReason.INVALID_STRUCTURE
    assert result.failed_components == [1, 2]


def test_mixture_descriptors_without_a_failure_defaults_to_none() -> None:
    """A successful result, including one from a service without these fields, has no reason."""
    result = MixtureDescriptors.model_validate(
        {"id": "INV1", "basis": "mass", "fractions": [1.0], "descriptors": []}
    )
    assert result.reason is None
    assert result.failed_components == []
