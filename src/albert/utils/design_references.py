import warnings

from albert.core.utils import find_stack_level


def references_params(*, key: str | None, component: str | None) -> dict[str, str]:
    """Validate the ``get_references`` arguments and return the query parameters.

    Raises ``ValueError`` unless exactly one of ``key`` and ``component`` is given, and
    warns when the deprecated ``component`` is used.
    """
    if (key is None) == (component is None):
        raise ValueError("Pass exactly one of 'key' or 'component'.")
    if component is not None:
        warnings.warn(
            "'component' is deprecated; pass 'key' (any ID in the document) instead.",
            DeprecationWarning,
            stacklevel=find_stack_level(),
        )
        return {"component": component}
    return {"key": key}
