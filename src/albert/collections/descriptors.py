from typing import Any

from pydantic import validate_call

from albert.collections.base import BaseCollection
from albert.core.session import AlbertSession
from albert.resources.descriptors import (
    CalculateDescriptorsResponse,
    CalculateMixturesResponse,
    DescriptorFamily,
    DescriptorInfo,
    DescriptorInfoList,
    MixtureBasis,
    MixtureDescriptors,
    MixtureInput,
    MoleculeDescriptors,
)


def _calculate_payload(
    *,
    smiles: list[str],
    names: list[str] | None,
    families: list[DescriptorFamily] | None,
    presets: list[str] | None,
) -> dict[str, Any]:
    """Build the calculate request body.

    ``names``, ``families`` and ``presets`` are omitted when the caller did not pass
    them, so the service falls back to its default descriptors. An empty list is sent
    as given.
    """
    payload: dict[str, Any] = {"smiles": smiles}
    config = _selection_config(names=names, families=families, presets=presets)
    if config:
        payload["config"] = config
    return payload


def _selection_config(
    *, names: list[str] | None, families: list[DescriptorFamily] | None, presets: list[str] | None
) -> dict[str, Any]:
    """Build the descriptor selection config, omitting unset names, families and presets."""
    config: dict[str, Any] = {}
    if names is not None:
        config["names"] = names
    if families is not None:
        config["families"] = [family.value for family in families]
    if presets is not None:
        config["presets"] = presets
    return config


def _mixtures_payload(
    *,
    mixtures: list[MixtureInput],
    names: list[str] | None,
    families: list[DescriptorFamily] | None,
    presets: list[str] | None,
    basis: MixtureBasis,
) -> dict[str, Any]:
    """Build the mixture calculate request body.

    ``names``, ``families`` and ``presets`` follow the same omission rules as
    ``_calculate_payload``. ``basis`` is always sent so the caller's choice is explicit
    on the wire.
    """
    payload: dict[str, Any] = {
        "mixtures": [
            mixture.model_dump(by_alias=True, mode="json", exclude_none=True)
            for mixture in mixtures
        ],
        "basis": basis.value,
    }
    config = _selection_config(names=names, families=families, presets=presets)
    if config:
        payload["config"] = config
    return payload


class DescriptorCollection(BaseCollection):
    """Calculate molecular descriptors and read the descriptor catalog.

    Descriptors are numeric features of a molecule, computed from SMILES. The catalog
    lists every descriptor with its families, unit, and whether it needs a 3D conformer.
    Calculate accepts explicit names, feature families, or both. When neither is given,
    the service calculates its default set.

    Families differ in size and cost. ``fingerprints_ml`` is 2214 values per molecule
    (prefer ``MACCSKeys``, or one Morgan vector, by name). ``shape_3d`` embeds a 3D
    conformer, which is slower and can return a null value. A small baseline is
    ``physicochemical`` plus ``composition`` or ``functional_groups``.

    Preset bundles (``surface_asd``, ``silicon_network``, ``nitrogen_aminosilane``) are
    curated descriptor sets for a workflow; pass them in ``presets``.

    This collection is accessed as ``client.descriptors``.

    !!! example
        ```python
        from albert import Albert
        from albert.resources.descriptors import DescriptorFamily

        client = Albert()
        catalog = client.descriptors.list_info()
        print(catalog[0].name, catalog[0].unit)

        results = client.descriptors.calculate(
            smiles=["CCO"],
            families=[DescriptorFamily.COMPOSITION],
        )
        print(results[0].descriptors[0].name, results[0].descriptors[0].value.value)
        ```

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for descriptor requests.

    Methods
    -------
    list_info(all=True) -> list[DescriptorInfo]
        List catalog entries. ``all=False`` returns only the default descriptors.
    calculate(smiles, names=None, families=None, presets=None) -> list[MoleculeDescriptors]
        Calculate descriptors for each SMILES.
    calculate_mixtures(mixtures, names=None, families=None, presets=None, basis=MixtureBasis.MASS) -> list[MixtureDescriptors]
        Calculate composition-averaged descriptors for each mixture.
    """

    _api_version = "v3"

    def __init__(self, *, session: AlbertSession):
        """Initialize a DescriptorCollection.

        Parameters
        ----------
        session : AlbertSession
            The authenticated Albert session used for API calls.
        """
        super().__init__(session=session)
        self.base_path = f"/api/{DescriptorCollection._api_version}/ai/chem/descriptors"

    @validate_call
    def list_info(self, *, all: bool = True) -> list[DescriptorInfo]:
        """List descriptors in the catalog.

        Use these catalog entries to discover valid descriptor names, feature families,
        units, and requirements for
        [`calculate()`][albert.collections.descriptors.DescriptorCollection.calculate].

        !!! example
            ```python
            items = client.descriptors.list_info(all=False)
            [item.name for item in items if item.default]
            ```

        Parameters
        ----------
        all : bool, optional
            When True (the default), return every descriptor. When False, return only
            the descriptors calculated when ``calculate`` is called with no names and
            no families.

        Returns
        -------
        list[DescriptorInfo]
            Catalog entries, each with its families, unit, and ``requires_3d`` flag.
        """
        response = self.session.get(f"{self.base_path}/info", params={"all": all})
        return DescriptorInfoList.model_validate(response.json()).items

    @validate_call
    def calculate(
        self,
        *,
        smiles: list[str],
        names: list[str] | None = None,
        families: list[DescriptorFamily] | None = None,
        presets: list[str] | None = None,
    ) -> list[MoleculeDescriptors]:
        """Calculate descriptors for each SMILES string.

        Use
        [`list_info()`][albert.collections.descriptors.DescriptorCollection.list_info]
        to discover valid descriptor names, feature families, presets, units, and
        requirements such as 3D conformers.

        Pass ``names``, ``families``, ``presets``, or any combination. They are
        combined. When none is given, the service calculates its default descriptors.

        When starting from another platform record, pass its available SMILES field, such
        as ``cas_smiles`` on a Substance or InventoryItem, in ``smiles``. Descriptors are
        calculated without being persisted or attached to that record.

        !!! example
            ```python
            descriptor_info = client.descriptors.list_info(all=True)
            names = [item.name for item in descriptor_info if item.default]

            results = client.descriptors.calculate(
                smiles=["CCO", "CCN"],
                names=names,
            )

            for molecule in results:
                values = {
                    descriptor.name: descriptor.value.value
                    for descriptor in molecule.descriptors
                    if descriptor.value.value is not None
                }
                print(molecule.smiles, values)
            ```

        Parameters
        ----------
        smiles : list[str]
            One or more SMILES strings representing the molecules to calculate.
        names : list[str], optional
            Descriptor names from the catalog. Unknown names are rejected.
        families : list[DescriptorFamily], optional
            Feature families to include. ``fingerprints_ml`` returns many values per
            molecule. ``shape_3d`` is slower and individual values may be null.
        presets : list[str], optional
            Preset bundles to include, combined with ``names`` and ``families``.
            Unknown presets are rejected.

        Returns
        -------
        list[MoleculeDescriptors]
            One result per input SMILES, in input order. Each result repeats the
            submitted SMILES and the calculated descriptors. A null scalar or list
            component means that value could not be calculated.
        """
        payload = _calculate_payload(
            smiles=smiles, names=names, families=families, presets=presets
        )
        response = self.session.post(self.base_path, json=payload, retry_safe=True)
        return CalculateDescriptorsResponse.model_validate(response.json()).results

    @validate_call
    def calculate_mixtures(
        self,
        *,
        mixtures: list[MixtureInput],
        names: list[str] | None = None,
        families: list[DescriptorFamily] | None = None,
        presets: list[str] | None = None,
        basis: MixtureBasis = MixtureBasis.MASS,
    ) -> list[MixtureDescriptors]:
        """Calculate composition-averaged descriptors for each mixture.

        Descriptors are per-molecule. This method averages them over a mixture's
        constituents, weighted by the constituent amounts, so a raw material with
        several CAS constituents gets one value per descriptor.

        The default ``MASS`` basis averages by weight fraction, matching how
        formulation features are conventionally mixed. The ``MOLE`` basis averages
        by number fraction (what fraction of molecules is each constituent) and
        gives the number-average molecular weight. Each result echoes the
        fractions used, in the order the constituents were submitted.

        Fingerprints and other descriptors with many values per molecule, and
        ``shape_3d`` descriptors, cannot be averaged and are rejected. A descriptor
        whose value (any component, for a small vector) could not be calculated for
        a constituent is left out of that mixture's results and listed in ``omitted``
        with its reason, as is one that cannot be averaged. Every returned value is
        complete.

        A constituent with an invalid SMILES or a very large molecule does not fail
        the call: only the mixtures that contain it come back without values, with
        ``reason`` set and ``failed_components`` giving the constituent positions.
        Check ``reason`` on each result before reading its values.

        !!! example
            ```python
            from albert import Albert
            from albert.resources.descriptors import MixtureComponent, MixtureInput

            client = Albert()
            results = client.descriptors.calculate_mixtures(
                mixtures=[
                    MixtureInput(
                        id="INV1",
                        composition=[
                            MixtureComponent(smiles="CCO", weight=70),
                            MixtureComponent(smiles="O", weight=30),
                        ],
                    )
                ],
                names=["MolecularWeight", "HBondAcceptorCount"],
            )
            print(results[0].fractions, results[0].descriptors[0].value.value)
            ```

        Parameters
        ----------
        mixtures : list[MixtureInput]
            One entry per mixture, each with its constituent SMILES and weights. The
            weights of a mixture are normalized, so any consistent scale works (for
            example percent composition).
        names : list[str], optional
            Descriptor names from the catalog. Unknown names are rejected.
        families : list[DescriptorFamily], optional
            Feature families to include, combined with ``names``. When no selection
            is given, the service calculates its default descriptors.
        presets : list[str], optional
            Preset bundles to include, combined with ``names`` and ``families``.
            Unknown presets are rejected.
        basis : MixtureBasis, optional
            ``MixtureBasis.MASS`` (the default) or ``MixtureBasis.MOLE``.

        Returns
        -------
        list[MixtureDescriptors]
            One result per input mixture, in input order. Each result carries its
            submitted ``id``, the fractions used, and the averaged descriptors.
        """
        payload = _mixtures_payload(
            mixtures=mixtures, names=names, families=families, presets=presets, basis=basis
        )
        response = self.session.post(f"{self.base_path}/mixtures", json=payload, retry_safe=True)
        return CalculateMixturesResponse.model_validate(response.json()).results
