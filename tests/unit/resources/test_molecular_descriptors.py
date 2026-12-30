"""Unit tests for molecular descriptor values parsing."""

import pytest

from albert.resources.molecular_descriptors import (
    MolecularDescriptorItemReason,
    MolecularDescriptorMixing,
    MolecularDescriptorMixingBasis,
    MolecularDescriptorOmittedReason,
    MolecularDescriptorValue,
    MolecularDescriptorValues,
    MolecularDescriptorValuesResult,
    OmittedMolecularDescriptor,
)


@pytest.mark.parametrize(
    "reason",
    [
        "noStructure",
        "formulaNotSupported",
        "tooManyComponents",
        "invalidStructure",
        "moleculeTooLarge",
        "molarMassUnavailable",
    ],
)
def test_result_parses_each_item_reason(reason: str) -> None:
    """Test that every item reason parses to its enum member."""
    parsed = MolecularDescriptorValuesResult.model_validate(
        {
            "inventoryId": "INVA205",
            "coverage": 0,
            "values": [],
            "omitted": [],
            "reason": reason,
        }
    )

    assert parsed.reason == MolecularDescriptorItemReason(reason)


@pytest.mark.parametrize("reason", ["notMixable", "componentFailed"])
def test_omitted_descriptor_parses_each_reason(reason: str) -> None:
    """Test that every omitted reason parses to its enum member."""
    parsed = OmittedMolecularDescriptor.model_validate(
        {"descriptorId": "NHToNCRatio", "reason": reason}
    )

    assert parsed.reason == MolecularDescriptorOmittedReason(reason)


def test_value_parses_a_scalar() -> None:
    """Test that a scalar value parses as a float with its unit."""
    parsed = MolecularDescriptorValue.model_validate(
        {"descriptorId": "MolecularWeight", "value": 200.0, "unit": "Da"}
    )

    assert parsed == MolecularDescriptorValue(
        descriptor_id="MolecularWeight", value=200.0, unit="Da"
    )


def test_value_parses_a_vector() -> None:
    """Test that a vector value parses as a list of floats."""
    parsed = MolecularDescriptorValue.model_validate(
        {"descriptorId": "MorganFingerprint", "value": [0.0, 1.5, 2.0], "unit": None}
    )

    assert parsed.value == [0.0, 1.5, 2.0]


def test_value_defaults_a_missing_unit_to_none() -> None:
    """Test that a value without a unit parses with unit None."""
    parsed = MolecularDescriptorValue.model_validate({"descriptorId": "NumAtoms", "value": 9.0})

    assert parsed.unit is None


def test_result_parses_failed_cas_ids_when_present() -> None:
    """Test that failed CAS ids parse when the calculation names them."""
    parsed = MolecularDescriptorValuesResult.model_validate(
        {
            "inventoryId": "INVA205",
            "coverage": 0.7,
            "values": [],
            "omitted": [],
            "reason": "invalidStructure",
            "failedCasIds": ["CAS123456"],
        }
    )

    assert parsed.failed_cas_ids == ["CAS123456"]


def test_result_defaults_missing_reason_and_failed_cas_ids_to_none() -> None:
    """Test that a successful item parses with reason and failed CAS ids None."""
    parsed = MolecularDescriptorValuesResult.model_validate(
        {
            "inventoryId": "INVA205",
            "coverage": 1.0,
            "values": [{"descriptorId": "MolecularWeight", "value": 200.0, "unit": "Da"}],
            "omitted": [],
        }
    )

    assert parsed.reason is None
    assert parsed.failed_cas_ids is None


def test_values_round_trip_in_wire_format() -> None:
    """Test that the envelope dumps to the wire shape and parses back."""
    calculated = MolecularDescriptorValues(
        results=[
            MolecularDescriptorValuesResult(
                inventory_id="INVA205",
                coverage=0.7,
                values=[
                    MolecularDescriptorValue(
                        descriptor_id="MolecularWeight", value=200.0, unit="Da"
                    )
                ],
                omitted=[
                    OmittedMolecularDescriptor(
                        descriptor_id="NHToNCRatio",
                        reason=MolecularDescriptorOmittedReason.NOT_MIXABLE,
                    )
                ],
            ),
            MolecularDescriptorValuesResult(
                inventory_id="INVA301",
                coverage=0,
                values=[],
                omitted=[],
                reason=MolecularDescriptorItemReason.FORMULA_NOT_SUPPORTED,
            ),
        ],
        mixing=MolecularDescriptorMixing(basis=MolecularDescriptorMixingBasis.MASS),
    )

    wire = calculated.model_dump(by_alias=True, mode="json", exclude_none=True)

    assert wire == {
        "results": [
            {
                "inventoryId": "INVA205",
                "coverage": 0.7,
                "values": [{"descriptorId": "MolecularWeight", "value": 200.0, "unit": "Da"}],
                "omitted": [{"descriptorId": "NHToNCRatio", "reason": "notMixable"}],
            },
            {
                "inventoryId": "INVA301",
                "coverage": 0,
                "values": [],
                "omitted": [],
                "reason": "formulaNotSupported",
            },
        ],
        "mixing": {"basis": "mass"},
    }
    assert MolecularDescriptorValues.model_validate(wire) == calculated
