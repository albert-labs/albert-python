from albert.collections.base import BaseCollection
from albert.core.session import AlbertSession
from albert.exceptions import AlbertException
from albert.resources.report_templates import (
    ReportTemplate,
    ReportTemplateCategory,
)


class ReportTemplateCollection(BaseCollection):
    """Manage Report Templates in the Albert platform.

    A Report Template defines a reusable report configuration: the report type it
    is based on, its available filters, and its default column, chart, and
    metadata state. Templates are the catalog of report types that can be run via
    [`ReportCollection`][albert.collections.reports.ReportCollection]. Each template belongs
    to a [`ReportTemplateCategory`][albert.resources.report_templates.ReportTemplateCategory]
    (``analytics``, ``datascience``, or ``reports``).

    This collection is read-only: it retrieves and lists existing templates.

    This collection is accessed as ``client.report_templates``.

    !!! example
        ```python
        from albert import Albert
        from albert.resources.report_templates import ReportTemplateCategory

        client = Albert()
        templates = client.report_templates.get_all(
            category=ReportTemplateCategory.ANALYTICS
        )
        for template in templates:
            print(template.id, template.name)
        ```

    Parameters
    ----------
    session : AlbertSession
        The authenticated Albert session used for API calls.

    Attributes
    ----------
    base_path : str
        The base API route for report template requests.

    Methods
    -------
    get_by_id(id) -> ReportTemplate
        Get a single report template by its ID.
    get_all(category=None) -> list[ReportTemplate]
        List all report templates, optionally filtered by category.
    """

    _api_version = "v3"
    _updatable_attributes = {}

    def __init__(self, *, session: AlbertSession):
        """Initialize a ReportTemplateCollection.

        Parameters
        ----------
        session : AlbertSession
            The authenticated Albert session used for API calls.
        """
        super().__init__(session=session)
        self.base_path = f"/api/{ReportTemplateCollection._api_version}/reporttemplates"

    def get_by_id(self, *, id: str) -> ReportTemplate:
        """Get a single report template by its ID.

        !!! example
            ```python
            template = client.report_templates.get_by_id(id="...")
            ```

        Parameters
        ----------
        id : str
            The ID of the report template to retrieve, bare (``RET22``) or qualified
            (``ALB#RET25``). A qualified ID and its bare form are different templates.

        Returns
        -------
        ReportTemplate
            The fully populated report template.

        Raises
        ------
        AlbertException
            If no template has the qualified ID.
        """
        if "#" in id:
            # A qualified ID cannot be addressed directly, and its bare form names a
            # different template (ALB#RET25 is not RET25), so match it in the listing.
            template = self._find_by_qualified_id(templates=self.get_all(), id=id)
            if template is None:
                raise AlbertException(f"No report template has the ID {id!r}.")
            return template
        url = f"{self.base_path}/{id}"
        response = self.session.get(url)
        return ReportTemplate(**response.json())

    @staticmethod
    def _find_by_qualified_id(
        *, templates: list[ReportTemplate], id: str
    ) -> ReportTemplate | None:
        """Return the template whose ID equals ``id`` exactly, or None."""
        return next((template for template in templates if template.id == id), None)

    def get_all(
        self,
        *,
        category: ReportTemplateCategory | None = None,
    ) -> list[ReportTemplate]:
        """List all report templates, optionally filtered by category.

        !!! example
            ```python
            from albert.resources.report_templates import ReportTemplateCategory

            templates = client.report_templates.get_all(
                category=ReportTemplateCategory.DATASCIENCE
            )
            ```

        Parameters
        ----------
        category : ReportTemplateCategory | None, optional
            Restrict the results to a single template category. If omitted, all
            categories are returned.

        Returns
        -------
        list[ReportTemplate]
            The matching report templates.
        """
        params = {}
        if category:
            params["category"] = category

        # This microservice has no pagination
        response = self.session.get(self.base_path, params=params)
        return [ReportTemplate(**item) for item in response.json()["Items"]]
