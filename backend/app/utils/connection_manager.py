from __future__ import annotations

"""
Vibely Backend - WebSocket Connection Manager

Manages active WebSocket connections grouped by conversation.

Responsibilities:
- accept/register connections
- remove disconnected connections
- send events to one user
- broadcast events to conversation members
- check connection status
- count active connections

No database queries, authentication, or business logic belong here.
"""

import logging
from collections import defaultdict
from uuid import UUID

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
   

    def __init__(self) -> None:
        self._connections: dict[
            UUID,
            dict[UUID, WebSocket],
        ] = defaultdict(dict)

    # -----------------------------------------------------------------------
    # Connect
    # -----------------------------------------------------------------------

    async def connect(
        self,
        conversation_id: UUID,
        user_id: UUID,
        websocket: WebSocket,
    ) -> None:
        """
        Accept a WebSocket connection and register it.
        """

        await websocket.accept()

        self._connections[conversation_id][user_id] = websocket

        logger.info(
            "WebSocket connected: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

    # -----------------------------------------------------------------------
    # Disconnect
    # -----------------------------------------------------------------------

    def disconnect(
        self,
        conversation_id: UUID,
        user_id: UUID,
    ) -> None:
        """
        Remove a user's connection from a conversation.

        Safe to call multiple times.
        """

        conversation_connections = self._connections.get(
            conversation_id
        )

        if not conversation_connections:
            return

        conversation_connections.pop(user_id, None)

        if not conversation_connections:
            self._connections.pop(
                conversation_id,
                None,
            )

        logger.info(
            "WebSocket disconnected: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

    # -----------------------------------------------------------------------
    # Send to one user
    # -----------------------------------------------------------------------

    async def send_to_user(
        self,
        conversation_id: UUID,
        user_id: UUID,
        data: dict,
    ) -> None:
        """
        Send a JSON event to a specific connected user.
        """

        websocket = self._connections.get(
            conversation_id,
            {},
        ).get(user_id)

        if websocket is None:
            return

        try:
            await websocket.send_json(data)

        except Exception:
            logger.warning(
                "Failed to send WebSocket event: "
                "conversation_id=%s user_id=%s",
                conversation_id,
                user_id,
            )

            self.disconnect(
                conversation_id,
                user_id,
            )

    # -----------------------------------------------------------------------
    # Broadcast
    # -----------------------------------------------------------------------

    async def broadcast(
        self,
        conversation_id: UUID,
        data: dict,
        exclude_user_id: UUID | None = None,
    ) -> None:
        """
        Broadcast a JSON event to all currently connected users
        in a conversation.

        Optionally excludes one user.
        """

        conversation_connections = self._connections.get(
            conversation_id,
            {},
        )

        disconnected_users: list[UUID] = []

        for user_id, websocket in list(
            conversation_connections.items()
        ):
            if (
                exclude_user_id is not None
                and user_id == exclude_user_id
            ):
                continue

            try:
                await websocket.send_json(data)

            except Exception:
                disconnected_users.append(user_id)

        for user_id in disconnected_users:
            self.disconnect(
                conversation_id,
                user_id,
            )

    # -----------------------------------------------------------------------
    # Check connection
    # -----------------------------------------------------------------------

    def is_connected(
        self,
        conversation_id: UUID,
        user_id: UUID,
    ) -> bool:
        """
        Return True when the user has an active WebSocket connection
        in the given conversation.
        """

        return user_id in self._connections.get(
            conversation_id,
            {},
        )

    # -----------------------------------------------------------------------
    # Count active connections
    # -----------------------------------------------------------------------

    def count_connections(
        self,
        conversation_id: UUID,
    ) -> int:
        """
        Return the number of currently connected users
        in a conversation.
        """

        return len(
            self._connections.get(
                conversation_id,
                {},
            )
        )

    # -----------------------------------------------------------------------
    # Get connected users
    # -----------------------------------------------------------------------

    def get_connected_users(
        self,
        conversation_id: UUID,
    ) -> list[UUID]:
        """
        Return IDs of all currently connected users
        in a conversation.
        """

        return list(
            self._connections.get(
                conversation_id,
                {},
            ).keys()
        )

    # -----------------------------------------------------------------------
    # Disconnect all users from conversation
    # -----------------------------------------------------------------------

    async def disconnect_conversation(
        self,
        conversation_id: UUID,
    ) -> None:
        """
        Close and remove all WebSocket connections
        belonging to a conversation.
        """

        conversation_connections = self._connections.get(
            conversation_id,
            {},
        )

        for user_id, websocket in list(
            conversation_connections.items()
        ):
            try:
                await websocket.close()
            except Exception:
                logger.warning(
                    "Failed to close WebSocket: "
                    "conversation_id=%s user_id=%s",
                    conversation_id,
                    user_id,
                )

            self.disconnect(
                conversation_id,
                user_id,
            )


# ---------------------------------------------------------------------------
# Shared connection manager instance
# ---------------------------------------------------------------------------

connection_manager = ConnectionManager()