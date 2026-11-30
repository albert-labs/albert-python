from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field, ModelWrapValidatorHandler, PrivateAttr, model_validator
from typing_extensions import Self

from albert.core.base import BaseAlbertModel
from albert.core.session import AlbertSession
from albert.core.shared.enums import Status
from albert.exceptions import AlbertException


class AuditFields(BaseAlbertModel):
    """The audit fields for a resource"""

    by: str = Field(default=None)
    by_name: str | None = Field(default=None, alias="byName")
    at: datetime | None = Field(default=None)


class EntityLink(BaseAlbertModel):
    id: str
    name: str | None = Field(default=None, exclude=True)
    category: str | None = Field(default=None, exclude=True)

    def to_entity_link(self) -> EntityLink:
        # Convience method to return self, so you can call this method on objects that are already entity links
        return self


class EntityLinkWithName(EntityLink):
    """EntityLink that includes the name field in serialization."""

    name: str | None = Field(default=None, exclude=False)


class LocalizedNames(BaseAlbertModel):
    de: str | None = None
    ja: str | None = None
    zh: str | None = None
    es: str | None = None


class BaseResource(BaseAlbertModel):
    """The base resource for all Albert resources."""

    status: Status | str | None = Field(default=None, union_mode="left_to_right")
    """The status of the resource, optional."""

    # Read-only fields
    created: AuditFields | None = Field(
        default=None,
        alias="Created",
        frozen=True,
    )
    """Audit fields for the creation of the resource, optional."""
    updated: AuditFields | None = Field(
        default=None,
        alias="Updated",
        frozen=True,
    )
    """Audit fields for the update of the resource, optional."""

    def to_entity_link(self) -> EntityLink:
        if id := getattr(self, "id", None):
            return EntityLink(id=id)
        raise AlbertException(
            "A non-null 'id' is required to create an entity link. "
            "Ensure the linked object is registered and has a valid 'id'."
        )

    def to_entity_link_with_name(self) -> EntityLinkWithName:
        if id := getattr(self, "id", None):
            return EntityLinkWithName(id=id, name=getattr(self, "name", None))
        raise AlbertException(
            "A non-null 'id' is required to create an entity link. "
            "Ensure the linked object is registered and has a valid 'id'."
        )


class BaseSessionResource(BaseResource):
    _session: AlbertSession | None = PrivateAttr(default=None)

    @model_validator(mode="wrap")
    @classmethod
    def _bind_session(cls, data: Any, handler: ModelWrapValidatorHandler[Self]) -> Self:
        # Bind the session inside validation so subclass ``mode="after"`` validators
        # that propagate it to nested resources can already see it.
        instance = handler(data)
        if isinstance(data, dict) and "session" in data:
            instance._session = data["session"]
        return instance

    @property
    def session(self) -> AlbertSession | None:
        return self._session
