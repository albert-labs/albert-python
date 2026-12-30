from typing import Any

from pydantic import validate_call

from albert.collections.base import BaseCollection
from albert.core.session import AlbertSession
from albert.core.shared.identifiers import InventoryId
from albert.resources.descriptors import DescriptorFamily
from albert.resources.molecular_descriptors import (
    MolecularDescriptorMixingBasis,
    MolecularDescriptorValues,
)

# The platform calculates at most 300 inventory items in one call.
_MAX_INVENTORY_IDS = 300


def _calculate_payload(
    *,
    inventory_ids: list[str],
    names: list[str] | None,
    families: list[DescriptorFamily] | None,
    basis: MolecularDescriptorMixingBasis,
) -> dict[str, Any]:
    """Build the calculate body, checking the inventory ids.

    One call accepts 1 to 300 unique inventory ids. ``names`` and ``families``
    are omitted when the caller did not pass them, so the default descriptor set
    is calculated; an empty list is sent as given.
    """
    if not 1 <= len(inventory_ids) <= _MAX_INVENTORY_IDS:
        raise ValueError(
            f"inventory_ids must contain 1 to {_MAX_INVENTORY_IDS} ids; got {len(inventory_ids)}."
        )
    duplicates = sorted({item_id for item_id in inventory_ids if inventory_ids.count(item_id) > 1})
    if duplicates:
        raise ValueError(f"inventory_ids must be unique; duplicates: {', '.join(duplicates)}.")

    payload: dict[str, Any] = {
        "inventoryIds": inventory_ids,
        "mixing": {"basis": basis.value},
    }
    if names is not None:
        payload["descriptors"] = [{"id": name} for name in names]
    if families is not None:
        payload["families"] = [family.value for family in families]
    return payload


class MolecularDescriptorCollection(BaseCollection):
    """Calculate molecular descriptor values of inventory items (🧪 Beta).

    Values are computed for the items themselves, averaged over each item's
    composition: the parts of the item that resolve to a structure contribute in
    proportion to their mass (``basis="mass"``) or mole fraction
    (``basis="mole"``). ``coverage`` on each result says what fraction of the
    item's mass resolved, so a result with low coverage describes only part of
    the item. Nothing is stored.

    Pass descriptor ``names``, ``families``, or both. When neither is given, the
    default descriptor set is calculated. Use
    [`client.descriptors.list_info()`][albert.collections.descriptors.DescriptorCollection.list_info]
    to discover valid descriptor names and feature families.

    This collection is accessed as ``client.molecular_descriptors``.

    !!! warning "Beta Feature!"
        Please do not use in production or without explicit guidance from Albert. You might otherwise have a bad experience.
        This feature currently falls outside of the Albert support contract, but we'd love your feedback!

    !!! example
        ```python
        from albert import Albert

        client = Albert()
        calculated = client.molecular_descriptors.calculate(
            inventory_ids=["INVA102", "INVA205"],
            names=["MolecularWeight"],
        )
        result = calculated.results[0]
        result.coverage
        # 1.0
        result.values[0].value
        # 200.0
        ```

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for molecular descriptor requests.

    Methods
    -------
    calculate(inventory_ids, names=None, families=None, basis="mass") -> MolecularDescriptorValues
        Calculate descriptor values for inventory items, averaged over each item's composition.
    """

    _api_version = "v4"

    def __init__(self, *, session: AlbertSession):
        """Initialize a MolecularDescriptorCollection.

        Parameters
        ----------
        session : AlbertSession
            The authenticated Albert session used for API calls.
        """
        super().__init__(session=session)
        self.base_path = (
            f"/api/{MolecularDescriptorCollection._api_version}/design/molecular-descriptor-values"
        )

    @validate_call
    def calculate(
        self,
        *,
        inventory_ids: list[InventoryId],
        names: list[str] | None = None,
        families: list[DescriptorFamily] | None = None,
        basis: MolecularDescriptorMixingBasis = MolecularDescriptorMixingBasis.MASS,
    ) -> MolecularDescriptorValues:
        """Calculate molecular descriptor values for inventory items.

        Each result averages the descriptors over the item's composition on the
        given basis and reports the resolved mass share as ``coverage``. One
        call accepts 1 to 300 unique inventory ids; larger lists must be split
        by the caller.

        !!! example
            ```python
            from albert.resources.descriptors import DescriptorFamily
            from albert.resources.molecular_descriptors import MolecularDescriptorMixingBasis

            calculated = client.molecular_descriptors.calculate(
                inventory_ids=["INVA102"],
                families=[DescriptorFamily.PHYSICOCHEMICAL],
                basis=MolecularDescriptorMixingBasis.MOLE,
            )
            for result in calculated.results:
                if result.reason is not None:
                    print(result.inventory_id, "skipped:", result.reason.value)
                else:
                    print(result.inventory_id, result.coverage)
            ```

        Parameters
        ----------
        inventory_ids : list[InventoryId]
            The inventory items to calculate for (format ``INV...``), 1 to 300
            unique ids.
        names : list[str], optional
            Descriptor names from the catalog. Unknown names, and descriptors
            that cannot be averaged over a composition, are rejected.
        families : list[DescriptorFamily], optional
            Feature families to include. Combined with ``names``; with neither
            given, the default descriptor set is calculated.
        basis : MolecularDescriptorMixingBasis, optional
            Averaging basis. ``mass`` (the default) weights constituents by mass
            fraction, ``mole`` by mole fraction.

        Returns
        -------
        MolecularDescriptorValues
            One result per requested inventory id, in the order requested, plus
            the applied basis. An item nothing could be calculated for carries
            its ``reason`` and, when known, the ``failed_cas_ids`` behind it.

        Raises
        ------
        ValueError
            When ``inventory_ids`` is empty, holds duplicates, or has more than
            300 ids.
        """
        payload = _calculate_payload(
            inventory_ids=inventory_ids,
            names=names,
            families=families,
            basis=basis,
        )
        response = self.session.post(self.base_path, json=payload, retry_safe=True)
        return MolecularDescriptorValues.model_validate(response.json())
