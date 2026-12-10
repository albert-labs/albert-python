from __future__ import annotations

from uuid import UUID

from pydantic import Field

from albert.core.base import BaseAlbertModel


class ChatSessionRef(BaseAlbertModel):
    """A chat session to notify when an asynchronous job finishes.

    Both identifiers are required. They are issued by the chat platform and
    are normally supplied automatically by the agent runtime; a script calling the
    SDK directly has no reason to construct one.
    """

    source_session_id: UUID = Field(alias="sourceSessionId")
    """The originating frontend session identifier."""

    chat_session_id: str = Field(alias="chatSessionId")
    """The chat session identifier (``SES…``) that receives the completion message."""
