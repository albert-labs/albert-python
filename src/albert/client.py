from __future__ import annotations

import os
from collections.abc import Mapping

from pydantic import SecretStr

from albert.collections.activities import ActivityCollection
from albert.collections.attachments import AttachmentCollection
from albert.collections.attributes import AttributeCollection
from albert.collections.batch_data import BatchDataCollection
from albert.collections.btdataset import BTDatasetCollection
from albert.collections.btinsight import BTInsightCollection
from albert.collections.btmodel import BTModelCollection, BTModelSessionCollection
from albert.collections.cas import CasCollection
from albert.collections.chat_flags import ChatFlagCollection
from albert.collections.chat_folders import ChatFolderCollection
from albert.collections.chat_messages import ChatMessageCollection
from albert.collections.chat_sessions import ChatSessionCollection
from albert.collections.companies import CompanyCollection
from albert.collections.custom_fields import CustomFieldCollection
from albert.collections.custom_templates import CustomTemplatesCollection
from albert.collections.data_columns import DataColumnCollection
from albert.collections.data_templates import DataTemplateCollection
from albert.collections.descriptors import DescriptorCollection
from albert.collections.design_candidate_sets import DesignCandidateSetCollection
from albert.collections.design_candidates import DesignCandidateCollection
from albert.collections.design_model_configs import DesignModelConfigCollection
from albert.collections.design_runs import DesignRunCollection, DesignRunV4Collection
from albert.collections.design_spaces import DesignSpaceCollection
from albert.collections.entity_types import EntityTypeCollection
from albert.collections.files import FileCollection
from albert.collections.hazards import HazardsCollection
from albert.collections.inventory import InventoryCollection
from albert.collections.label_templates import LabelTemplateCollection
from albert.collections.links import LinksCollection
from albert.collections.lists import ListsCollection
from albert.collections.localizations import LocalizationCollection
from albert.collections.locations import LocationCollection
from albert.collections.lots import LotCollection
from albert.collections.notebooks import NotebookCollection
from albert.collections.notes import NotesCollection
from albert.collections.parameter_groups import ParameterGroupCollection
from albert.collections.parameters import ParameterCollection
from albert.collections.pdf_generator import PDFGeneratorCollection
from albert.collections.personalization import PersonalizationCollection
from albert.collections.pricings import PricingCollection
from albert.collections.product_design import ProductDesignCollection
from albert.collections.projects import ProjectCollection
from albert.collections.property_data import PropertyDataCollection
from albert.collections.report_templates import ReportTemplateCollection
from albert.collections.reports import ReportCollection
from albert.collections.roles import RoleCollection
from albert.collections.sds import SDSCollection
from albert.collections.smart_datasets import SmartDatasetCollection
from albert.collections.storage_classes import StorageClassesCollection
from albert.collections.storage_locations import StorageLocationsCollection
from albert.collections.substance import SubstanceCollection
from albert.collections.substance_v4 import SubstanceV4Collection
from albert.collections.synthesis import SynthesisCollection
from albert.collections.tags import TagCollection
from albert.collections.targets import TargetCollection
from albert.collections.tasks import TaskCollection
from albert.collections.teams import TeamCollection
from albert.collections.un_numbers import UnNumberCollection
from albert.collections.unit_families_v4 import UnitFamilyV4Collection
from albert.collections.units import UnitCollection
from albert.collections.units_v4 import UnitV4Collection
from albert.collections.users import UserCollection
from albert.collections.views import ViewCollection
from albert.collections.workflows import WorkflowCollection
from albert.collections.worksheets import WorksheetCollection
from albert.core.async_session import AsyncAlbertSession
from albert.core.auth.credentials import AlbertClientCredentials
from albert.core.auth.sso import DEFAULT_LOGIN_TIMEOUT, AlbertSSOClient
from albert.core.proxy import ProxyResolver
from albert.core.session import DEFAULT_TIMEOUT, AlbertSession
from albert.utils._auth import default_albert_base_url


class Albert:
    """
    Main client for interacting with the Albert API.

    This class manages authentication and access to API resource collections.
    It supports token-based, SSO, and client credentials authentication via a unified interface.

    Parameters
    ----------
    base_url : str, optional
        The base URL of the Albert API. If not provided, the URL from ``auth_manager`` is used
        when available, otherwise the ``ALBERT_BASE_URL`` environment variable or
        "https://app.albertinvent.com".
    token : str, optional
        A static token for authentication. If provided, it overrides any `auth_manager`.
        Defaults to the "ALBERT_TOKEN" environment variable.
    auth_manager : AlbertClientCredentials | AlbertSSOClient, optional
        An authentication manager for OAuth2-based authentication flows.
        Ignored if `token` is provided. Supplying either proxy option replaces
        the manager's proxy configuration; omitting both preserves it.
    retries : int, optional
        Maximum number of retries for failed HTTP requests.
    timeout : float | tuple[float, float], optional
        Default timeout in seconds applied to every call. Accepts a single
        float (applied to both connect and read) or a ``(connect, read)`` tuple.
        Defaults to ``DEFAULT_TIMEOUT`` (10 s connect, 300 s read). Pass ``None``
        for no timeout. Ignored if `session` is provided.
    headers : Mapping[str, str], optional
        Extra headers applied to every call. Ignored if `session` is provided.
    proxies : Mapping[str, str], optional
        Static proxy URLs keyed by scheme, for example
        ``{"https": "http://proxy.company.com:8080"}``. Applied to every call,
        including file uploads. Ignored if `session` is provided.
    proxy_resolver : ProxyResolver, optional
        A callable that decides, for each call, which proxy to use. Called
        with the full destination URL and returns the proxy URL for that
        call, or ``None`` for a direct connection. Applied to every call,
        including file uploads. Ignored if `session` is provided.
    session : AlbertSession, optional
        A fully configured session instance. If provided, `base_url`, `token`, and `auth_manager`
        are all ignored.

    Attributes
    ----------
    session : AlbertSession
        The internal session used for authenticated requests.
    projects : ProjectCollection
        Access to project-related API methods.
    tags : TagCollection
        Access to tag-related API methods.
    inventory : InventoryCollection
        Access to inventory-related API methods.
    companies : CompanyCollection
        Access to company-related API methods.

    Helpers
    -------------------
    - `from_token`: Create a client using a static token.
    - `from_sso`: Create a client using interactive browser-based SSO login.
    - `from_client_credentials`: Create a client using OAuth2 client credentials.
    """

    def __init__(
        self,
        *,
        base_url: str | None = None,
        token: str | None = None,
        auth_manager: AlbertClientCredentials | AlbertSSOClient | None = None,
        retries: int | None = None,
        timeout: float | tuple[float, float] | None = DEFAULT_TIMEOUT,
        headers: Mapping[str, str] | None = None,
        proxies: Mapping[str, str] | None = None,
        proxy_resolver: ProxyResolver | None = None,
        session: AlbertSession | None = None,
    ):
        if auth_manager and base_url and base_url != auth_manager.base_url:
            raise ValueError("`base_url` must match the URL used by the auth manager.")

        resolved_base_url = (
            base_url
            or (auth_manager.base_url if auth_manager else None)
            or default_albert_base_url()
        )

        self.session = session or AlbertSession(
            base_url=resolved_base_url,
            token=token or os.getenv("ALBERT_TOKEN"),
            auth_manager=auth_manager,
            retries=retries,
            timeout=timeout,
            headers=headers,
            proxies=proxies,
            proxy_resolver=proxy_resolver,
        )

    @classmethod
    def from_token(
        cls,
        *,
        base_url: str | None,
        token: str,
        timeout: float | tuple[float, float] | None = DEFAULT_TIMEOUT,
        headers: Mapping[str, str] | None = None,
        proxies: Mapping[str, str] | None = None,
        proxy_resolver: ProxyResolver | None = None,
    ) -> Albert:
        """Create an Albert client using a static token for authentication.

        Parameters
        ----------
        base_url : str | None
            The base URL of the Albert API. Defaults to the ``ALBERT_BASE_URL`` environment
            variable or "https://app.albertinvent.com".
        token : str
            The static token used for authentication.
        timeout : float | tuple[float, float] | None, optional
            Default timeout in seconds applied to every call.
        headers : Mapping[str, str] | None, optional
            Extra headers applied to every call.
        proxies : Mapping[str, str] | None, optional
            Static proxy URLs keyed by scheme, applied to every call.
        proxy_resolver : ProxyResolver | None, optional
            A callable deciding, for each call, which proxy to use. Called with
            the full destination URL and returns the proxy URL for that call,
            or ``None`` for a direct connection.

        Returns
        -------
        Albert
            An authenticated Albert client.
        """
        return cls(
            base_url=base_url,
            token=token,
            timeout=timeout,
            headers=headers,
            proxies=proxies,
            proxy_resolver=proxy_resolver,
        )

    @classmethod
    def from_sso(
        cls,
        *,
        base_url: str | None,
        email: str,
        port: int = 5000,
        tenant_id: str | None = None,
        retries: int | None = None,
        timeout: float | tuple[float, float] | None = DEFAULT_TIMEOUT,
        headers: Mapping[str, str] | None = None,
        proxies: Mapping[str, str] | None = None,
        proxy_resolver: ProxyResolver | None = None,
        login_timeout: int = DEFAULT_LOGIN_TIMEOUT,
    ) -> Albert:
        """Create an Albert client using interactive OAuth2 SSO login.

        Parameters
        ----------
        base_url : str | None
            The base URL of the Albert API. Defaults to the ``ALBERT_BASE_URL`` environment
            variable or "https://app.albertinvent.com".
        email : str
            The email address used to initiate the SSO login.
        port : int, optional
            The starting port for the local redirect server (default is 5000).
        tenant_id : str | None, optional
            Tenant ID to scope the SSO login.
        retries : int | None, optional
            Maximum number of retries for failed HTTP requests.
        timeout : float | tuple[float, float] | None, optional
            Default timeout in seconds applied to every API request made by the client.
            Does not affect the SSO login; use `login_timeout` for that.
        headers : Mapping[str, str] | None, optional
            Extra headers sent with every request.
        proxies : Mapping[str, str] | None, optional
            Static proxy URLs keyed by scheme, applied to every call, including
            the SSO login and token refresh calls.
        proxy_resolver : ProxyResolver | None, optional
            A callable deciding, for each call, which proxy to use. Called with
            the full destination URL and returns the proxy URL for that call,
            or ``None`` for a direct connection. Applied to every call,
            including the SSO login and token refresh calls.
        login_timeout : int, optional
            Seconds to wait for the user to complete the browser login (default is 120).

        Returns
        -------
        Albert
            An authenticated Albert client.
        """
        resolved_base_url = base_url or default_albert_base_url()
        oauth = AlbertSSOClient(
            base_url=resolved_base_url, email=email, proxies=proxies, proxy_resolver=proxy_resolver
        )
        oauth.authenticate(minimum_port=port, tenant_id=tenant_id, timeout=login_timeout)
        return cls(
            auth_manager=oauth,
            retries=retries,
            timeout=timeout,
            headers=headers,
            proxies=proxies,
            proxy_resolver=proxy_resolver,
        )

    @classmethod
    def from_client_credentials(
        cls,
        *,
        base_url: str | None,
        client_id: str,
        client_secret: str,
        retries: int | None = None,
        timeout: float | tuple[float, float] | None = DEFAULT_TIMEOUT,
        headers: Mapping[str, str] | None = None,
        proxies: Mapping[str, str] | None = None,
        proxy_resolver: ProxyResolver | None = None,
    ) -> Albert:
        """Create an Albert client using client credentials authentication.

        Parameters
        ----------
        base_url : str | None
            The base URL of the Albert API. Defaults to the ``ALBERT_BASE_URL`` environment
            variable or "https://app.albertinvent.com".
        client_id : str
            The client ID used for authentication.
        client_secret : str
            The client secret used for authentication.
        retries : int | None, optional
            Maximum number of retries for failed HTTP requests.
        timeout : float | tuple[float, float] | None, optional
            Default timeout in seconds applied to every call.
        headers : Mapping[str, str] | None, optional
            Extra headers applied to every call.
        proxies : Mapping[str, str] | None, optional
            Static proxy URLs keyed by scheme, applied to every call, including
            token refresh calls.
        proxy_resolver : ProxyResolver | None, optional
            A callable deciding, for each call, which proxy to use. Called with
            the full destination URL and returns the proxy URL for that call,
            or ``None`` for a direct connection. Applied to every call,
            including token refresh calls.

        Returns
        -------
        Albert
            An authenticated Albert client.
        """
        resolved_base_url = base_url or default_albert_base_url()
        creds = AlbertClientCredentials(
            id=client_id,
            secret=SecretStr(client_secret),
            base_url=resolved_base_url,
            proxies=proxies,
            proxy_resolver=proxy_resolver,
        )
        return cls(
            auth_manager=creds,
            retries=retries,
            timeout=timeout,
            headers=headers,
            proxies=proxies,
            proxy_resolver=proxy_resolver,
        )

    @property
    def projects(self) -> ProjectCollection:
        return ProjectCollection(session=self.session)

    @property
    def activities(self) -> ActivityCollection:
        return ActivityCollection(session=self.session)

    @property
    def attachments(self) -> AttachmentCollection:
        return AttachmentCollection(session=self.session)

    @property
    def attributes(self) -> AttributeCollection:
        return AttributeCollection(session=self.session)

    @property
    def design_runs(self) -> DesignRunCollection:
        return DesignRunCollection(session=self.session)

    @property
    def design_runs_v4(self) -> DesignRunV4Collection:
        """Design runs against the v4 design service."""
        return DesignRunV4Collection(session=self.session)

    @property
    def design_candidate_sets(self) -> DesignCandidateSetCollection:
        """Design candidate sets on the v4 design service."""
        return DesignCandidateSetCollection(session=self.session)

    @property
    def design_candidates(self) -> DesignCandidateCollection:
        """Design candidates on the v4 design service."""
        return DesignCandidateCollection(session=self.session)

    @property
    def design_model_configs(self) -> DesignModelConfigCollection:
        """Design model configs on the v4 design service."""
        return DesignModelConfigCollection(session=self.session)

    @property
    def design_spaces(self) -> DesignSpaceCollection:
        """Design spaces on the v4 design service."""
        return DesignSpaceCollection(session=self.session)

    @property
    def tags(self) -> TagCollection:
        return TagCollection(session=self.session)

    @property
    def teams(self) -> TeamCollection:
        return TeamCollection(session=self.session)

    @property
    def targets(self) -> TargetCollection:
        return TargetCollection(session=self.session)

    @property
    def inventory(self) -> InventoryCollection:
        return InventoryCollection(session=self.session)

    @property
    def companies(self) -> CompanyCollection:
        return CompanyCollection(session=self.session)

    @property
    def lots(self) -> LotCollection:
        return LotCollection(session=self.session)

    @property
    def synthesis(self) -> SynthesisCollection:
        return SynthesisCollection(session=self.session)

    @property
    def units(self) -> UnitCollection:
        return UnitCollection(session=self.session)

    @property
    def units_v4(self) -> UnitV4Collection:
        return UnitV4Collection(session=self.session)

    @property
    def unit_families_v4(self) -> UnitFamilyV4Collection:
        return UnitFamilyV4Collection(session=self.session)

    @property
    def cas_numbers(self) -> CasCollection:
        return CasCollection(session=self.session)

    @property
    def data_columns(self) -> DataColumnCollection:
        return DataColumnCollection(session=self.session)

    @property
    def data_templates(self) -> DataTemplateCollection:
        return DataTemplateCollection(session=self.session)

    @property
    def descriptors(self) -> DescriptorCollection:
        return DescriptorCollection(session=self.session)

    @property
    def un_numbers(self) -> UnNumberCollection:
        return UnNumberCollection(session=self.session)

    @property
    def users(self) -> UserCollection:
        return UserCollection(session=self.session)

    @property
    def views(self) -> ViewCollection:
        return ViewCollection(session=self.session)

    @property
    def entity_types(self) -> EntityTypeCollection:
        return EntityTypeCollection(session=self.session)

    @property
    def locations(self) -> LocationCollection:
        return LocationCollection(session=self.session)

    @property
    def lists(self) -> ListsCollection:
        return ListsCollection(session=self.session)

    @property
    def localizations(self) -> LocalizationCollection:
        return LocalizationCollection(session=self.session)

    @property
    def notebooks(self) -> NotebookCollection:
        return NotebookCollection(session=self.session)

    @property
    def notes(self) -> NotesCollection:
        return NotesCollection(session=self.session)

    @property
    def custom_fields(self) -> CustomFieldCollection:
        return CustomFieldCollection(session=self.session)

    @property
    def reports(self) -> ReportCollection:
        return ReportCollection(session=self.session)

    @property
    def report_templates(self) -> ReportTemplateCollection:
        return ReportTemplateCollection(session=self.session)

    @property
    def roles(self) -> RoleCollection:
        return RoleCollection(session=self.session)

    @property
    def worksheets(self) -> WorksheetCollection:
        return WorksheetCollection(session=self.session)

    @property
    def tasks(self) -> TaskCollection:
        return TaskCollection(session=self.session)

    @property
    def custom_templates(self) -> CustomTemplatesCollection:
        return CustomTemplatesCollection(session=self.session)

    @property
    def label_templates(self) -> LabelTemplateCollection:
        return LabelTemplateCollection(session=self.session)

    @property
    def pdf_generator(self) -> PDFGeneratorCollection:
        return PDFGeneratorCollection(session=self.session)

    @property
    def parameter_groups(self) -> ParameterGroupCollection:
        return ParameterGroupCollection(session=self.session)

    @property
    def parameters(self) -> ParameterCollection:
        return ParameterCollection(session=self.session)

    @property
    def personalization(self) -> PersonalizationCollection:
        return PersonalizationCollection(session=self.session)

    @property
    def property_data(self) -> PropertyDataCollection:
        return PropertyDataCollection(session=self.session)

    @property
    def product_design(self) -> ProductDesignCollection:
        return ProductDesignCollection(session=self.session)

    @property
    def sds(self) -> SDSCollection:
        return SDSCollection(session=self.session)

    @property
    def storage_locations(self) -> StorageLocationsCollection:
        return StorageLocationsCollection(session=self.session)

    @property
    def pricings(self) -> PricingCollection:
        return PricingCollection(session=self.session)

    @property
    def files(self) -> FileCollection:
        return FileCollection(session=self.session)

    @property
    def workflows(self) -> WorkflowCollection:
        return WorkflowCollection(session=self.session)

    @property
    def btdatasets(self) -> BTDatasetCollection:
        return BTDatasetCollection(session=self.session)

    @property
    def btmodelsessions(self) -> BTModelSessionCollection:
        return BTModelSessionCollection(session=self.session)

    @property
    def btmodels(self) -> BTModelCollection:
        return BTModelCollection(session=self.session)

    @property
    def btinsights(self) -> BTInsightCollection:
        return BTInsightCollection(session=self.session)

    @property
    def smart_datasets(self) -> SmartDatasetCollection:
        return SmartDatasetCollection(session=self.session)

    @property
    def substances(self) -> SubstanceCollection:
        return SubstanceCollection(session=self.session)

    @property
    def substances_v4(self) -> SubstanceV4Collection:
        return SubstanceV4Collection(session=self.session)

    @property
    def links(self) -> LinksCollection:
        return LinksCollection(session=self.session)

    @property
    def batch_data(self) -> BatchDataCollection:
        return BatchDataCollection(session=self.session)

    @property
    def storage_classes(self) -> StorageClassesCollection:
        return StorageClassesCollection(session=self.session)

    @property
    def hazards(self) -> HazardsCollection:
        return HazardsCollection(session=self.session)


class AsyncAlbert:
    """
    Async client for interacting with the Albert chat API (🧪 Beta).

    !!! warning "Beta Feature!"
        Please do not use in production or without explicit guidance from Albert. You might otherwise have a bad experience.
        This feature currently falls outside of the Albert support contract, but we'd love your feedback!

    Uses ``httpx.AsyncClient`` under the hood and must be closed when no longer
    needed, either by calling ``await client.aclose()`` or by using the client
    as an async context manager (``async with AsyncAlbert(...) as client``).

    Parameters
    ----------
    base_url : str, optional
        The base URL of the Albert API. Falls back to the ``ALBERT_BASE_URL``
        environment variable or "https://app.albertinvent.com".
    token : str, optional
        A static JWT token. Ignored when ``auth_manager`` is provided.
        Defaults to the ``ALBERT_TOKEN`` environment variable.
    auth_manager : AlbertClientCredentials | AlbertSSOClient, optional
        An authentication manager for OAuth2-based token refresh.
        Ignored if ``token`` is provided.
    session : AsyncAlbertSession, optional
        A fully configured async session. When provided, ``base_url``, ``token``,
        and ``auth_manager`` are all ignored.

    Attributes
    ----------
    session : AsyncAlbertSession
        The internal async session used for authenticated requests.
    chat_sessions : ChatSessionCollection
        Access to chat session API methods.
    chat_messages : ChatMessageCollection
        Access to chat message API methods.
    chat_folders : ChatFolderCollection
        Access to chat folder API methods.
    chat_flags : ChatFlagCollection
        Access to chat flag API methods.

    Examples
    --------
    One-off usage with an async context manager:

    ```python
    async with AsyncAlbert(base_url=..., token=...) as client:
        sessions = [s async for s in client.chat_sessions.get_all()]
    ```

    Long-lived client via FastAPI lifespan:

    ```python
    @asynccontextmanager
    async def lifespan(app):
        app.state.albert = AsyncAlbert(base_url=..., token=...)
        yield
        await app.state.albert.aclose()
    ```
    """

    def __init__(
        self,
        *,
        base_url: str | None = None,
        token: str | None = None,
        auth_manager: AlbertClientCredentials | AlbertSSOClient | None = None,
        headers: Mapping[str, str] | None = None,
        session: AsyncAlbertSession | None = None,
    ):
        if session is not None:
            self.session = session
            return

        if auth_manager and base_url and base_url != auth_manager.base_url:
            raise ValueError("`base_url` must match the URL used by the auth manager.")

        resolved_base_url = (
            base_url
            or (auth_manager.base_url if auth_manager else None)
            or default_albert_base_url()
        )

        self.session = AsyncAlbertSession(
            base_url=resolved_base_url,
            token=token or os.getenv("ALBERT_TOKEN"),
            auth_manager=auth_manager,
            headers=headers,
        )

    @classmethod
    def from_token(
        cls,
        *,
        base_url: str | None = None,
        token: str,
        headers: Mapping[str, str] | None = None,
    ) -> AsyncAlbert:
        """
        Create an AsyncAlbert client using a static token for authentication.

        Parameters
        ----------
        base_url : str | None, optional
            The base URL of the Albert API. Falls back to the ``ALBERT_BASE_URL``
            environment variable or "https://app.albertinvent.com".
        token : str
            A static JWT token used for all requests.
        headers : Mapping[str, str], optional
            Extra headers applied to every request the client makes.

        Returns
        -------
        AsyncAlbert
            A configured async client authenticated with the given token.
        """
        return cls(base_url=base_url, token=token, headers=headers)

    @classmethod
    def from_client_credentials(
        cls,
        *,
        base_url: str | None = None,
        client_id: str,
        client_secret: str,
        headers: Mapping[str, str] | None = None,
    ) -> AsyncAlbert:
        """
        Create an AsyncAlbert client using client credentials authentication.

        Parameters
        ----------
        base_url : str | None, optional
            The base URL of the Albert API. Falls back to the ``ALBERT_BASE_URL``
            environment variable or "https://app.albertinvent.com".
        client_id : str
            The OAuth2 client ID.
        client_secret : str
            The OAuth2 client secret.
        headers : Mapping[str, str], optional
            Extra headers applied to every request the client makes.

        Returns
        -------
        AsyncAlbert
            A configured async client that refreshes tokens automatically.
        """
        resolved_base_url = base_url or default_albert_base_url()
        creds = AlbertClientCredentials(
            id=client_id,
            secret=SecretStr(client_secret),
            base_url=resolved_base_url,
        )
        return cls(auth_manager=creds, headers=headers)

    @property
    def chat_sessions(self) -> ChatSessionCollection:
        return ChatSessionCollection(session=self.session)

    @property
    def chat_messages(self) -> ChatMessageCollection:
        return ChatMessageCollection(session=self.session)

    @property
    def chat_folders(self) -> ChatFolderCollection:
        return ChatFolderCollection(session=self.session)

    @property
    def chat_flags(self) -> ChatFlagCollection:
        return ChatFlagCollection(session=self.session)

    async def aclose(self) -> None:
        """Close the underlying HTTP client."""
        await self.session.aclose()

    async def __aenter__(self) -> AsyncAlbert:
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.aclose()
