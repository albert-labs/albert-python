import pytest

from albert.utils.design_references import references_params


@pytest.mark.parametrize(
    "kwargs",
    [{"key": None, "component": None}, {"key": "INV1", "component": "ingredients/INV1"}],
)
def test_references_params_rejects_both_or_neither(kwargs):
    """Test that exactly one of key and component is required."""
    with pytest.raises(ValueError, match="exactly one"):
        references_params(**kwargs)


def test_references_params_sends_the_key():
    """Test that a key is passed through as the lookup parameter."""
    assert references_params(key="DAT01#PRM07#UNI12", component=None) == {
        "key": "DAT01#PRM07#UNI12"
    }


def test_references_params_warns_on_deprecated_component():
    """Test that component still works and warns, attributed to the caller."""
    with pytest.warns(DeprecationWarning, match="deprecated") as record:
        params = references_params(key=None, component="ingredients/INV1")

    assert params == {"component": "ingredients/INV1"}
    assert record[0].filename == __file__
