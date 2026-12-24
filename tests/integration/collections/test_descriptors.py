import pytest

from albert.client import Albert
from albert.exceptions import BadRequestError
from albert.resources.descriptors import (
    DescriptorFamily,
    MixtureComponent,
    MixtureInput,
    MixtureOmissionReason,
    NumericListDescriptorValue,
)


def test_list_descriptor_info_includes_families_and_units(client: Albert) -> None:
    """The catalog returns families, units, and the 3D flag."""
    items = {item.name: item for item in client.descriptors.list_info(all=True)}
    weight = items["MolecularWeight"]
    assert weight.unit == "Da"
    assert "physicochemical" in weight.families
    assert weight.requires_3d is False
    assert items["RadiusOfGyration"].requires_3d is True


def test_list_descriptor_info_defaults_are_a_subset(client: Albert) -> None:
    """all=False returns only the descriptors marked default."""
    defaults = client.descriptors.list_info(all=False)
    assert defaults
    assert all(item.default for item in defaults)
    assert len(defaults) < len(client.descriptors.list_info(all=True))


def test_calculate_descriptors_by_family_returns_units(client: Albert) -> None:
    """A family expands to its descriptors, and each value carries its unit."""
    results = client.descriptors.calculate(smiles=["CCO"], families=[DescriptorFamily.COMPOSITION])
    assert len(results) == 1
    assert results[0].descriptors
    assert all(item.unit == "count" for item in results[0].descriptors)


def test_calculate_named_descriptor_returns_its_unit(client: Albert) -> None:
    """An explicit name is calculated and returned with the catalog unit."""
    results = client.descriptors.calculate(smiles=["CCO"], names=["MolecularWeight"])
    assert len(results[0].descriptors) == 1
    weight = results[0].descriptors[0]
    assert weight.name == "MolecularWeight"
    assert weight.unit == "Da"
    assert isinstance(weight.value.value, float)


def test_calculate_named_fingerprint_returns_numeric_list(client: Albert) -> None:
    """Test that a named fingerprint is returned as a numeric list."""
    results = client.descriptors.calculate(smiles=["CCO"], names=["MACCSKeys"])

    assert len(results) == 1
    fingerprint = results[0].descriptors
    assert len(fingerprint) == 1
    assert fingerprint[0].name == "MACCSKeys"
    assert isinstance(fingerprint[0].value, NumericListDescriptorValue)
    assert isinstance(fingerprint[0].value.value[0], float)


def test_calculate_returns_smiles_in_input_order(client: Albert) -> None:
    """Test that results keep the submitted SMILES in input order."""
    results = client.descriptors.calculate(smiles=["OCC", "NCC"], names=["MolecularWeight"])

    assert [molecule.smiles for molecule in results] == ["OCC", "NCC"]
    assert [molecule.descriptors[0].name for molecule in results] == [
        "MolecularWeight",
        "MolecularWeight",
    ]


def test_calculate_unknown_name_is_rejected(client: Albert) -> None:
    """An unknown descriptor name is a 400 from the service."""
    with pytest.raises(BadRequestError):
        client.descriptors.calculate(smiles=["CCO"], names=["NotADescriptor"])


@pytest.mark.xfail(
    reason="Mixture averaging rolls out with the platform's next descriptor-service release (ML-2298)",
    strict=True,
)
def test_calculate_mixtures_averages_over_composition(client: Albert) -> None:
    """Test that a mixture's descriptors are averaged over its constituents."""
    results = client.descriptors.calculate_mixtures(
        mixtures=[
            MixtureInput(
                id="blend",
                composition=[
                    MixtureComponent(smiles="CCO", weight=70),
                    MixtureComponent(smiles="O", weight=30),
                ],
            ),
            MixtureInput(composition=[MixtureComponent(smiles="CCO", weight=100)]),
        ],
        names=["MolecularWeight"],
    )
    assert [r.id for r in results] == ["blend", None]
    blend, pure = results
    assert blend.basis.value == "mass"
    assert blend.fractions == pytest.approx([0.7, 0.3])
    assert pure.fractions == [1.0]
    ethanol, water = (
        r.descriptors[0].value.value
        for r in client.descriptors.calculate(smiles=["CCO", "O"], names=["MolecularWeight"])
    )
    assert blend.descriptors[0].value.value == pytest.approx(0.7 * ethanol + 0.3 * water)
    assert pure.descriptors[0].value.value == pytest.approx(ethanol)


@pytest.mark.xfail(
    reason="Mixture averaging rolls out with the platform's next descriptor-service release (ML-2298)",
    strict=True,
)
def test_calculate_mixtures_by_preset_reports_omission_reasons(client: Albert) -> None:
    """A preset expands to its bundle; non-averagable members are omitted with their reason."""
    results = client.descriptors.calculate_mixtures(
        mixtures=[
            MixtureInput(composition=[MixtureComponent(smiles="C[Si](C)(C)OC", weight=100)]),
        ],
        presets=["silicon_network"],
    )
    (result,) = results
    assert "SiliconCount" in {d.name for d in result.descriptors}
    reasons = {o.name: o.reason for o in result.omitted}
    assert reasons["AverageSiOxidationState"] is MixtureOmissionReason.NOT_MIXABLE


@pytest.mark.xfail(
    reason="Preset membership on the descriptor catalog rolls out with the next descriptor-service release (ML-2298)",
    strict=True,
)
def test_list_descriptor_info_includes_presets(client: Albert) -> None:
    """Test that catalog entries carry their application preset tags."""
    items = {item.name: item for item in client.descriptors.list_info(all=True)}
    assert set(items["PrimaryAmineCount"].presets) == {"nitrogen_aminosilane", "surface_asd"}
    assert items["MolecularWeight"].presets == []
