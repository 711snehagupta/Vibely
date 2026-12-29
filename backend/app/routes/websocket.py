from __future__ import annotations

"""
Vibely Backend - WebSocket Routes

Real-time conversation messaging.

Responsibilities:
- authenticate the connected user
- verify conversation membership
- accept and manage WebSocket connections
- receive real-time events
- persist messages through message_service
- broadcast messages to connected users
- handle typing indicators
- handle ping/pong
- handle disconnects cleanly

Business logic and database queries are delegated to services.
Connection management is handled by app.utils.connection_manager.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_websocket_user
from app.model.message import Message
from app.model.user import User
from app.schema.message import MessageResponse
from app.services import conversation_member as conversation_member_service
from app.services import message as message_service
from app.services.conversation_member import (
    ConversationMemberServiceError,
)
from app.services.message import (
    ConversationAccessDeniedError,
    ConversationNotFoundError,
    EmptyMessageError,
    InvalidMessageTypeError,
    MessageServiceError,
    UserNotFoundError,
)
from app.utils.connection_manager import connection_manager

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/ws",
    tags=["WebSocket"],
)


# ---------------------------------------------------------------------------
# WebSocket Conversation
# ---------------------------------------------------------------------------

@router.websocket(
    "/conversations/{conversation_id}",
)
async def conversation_websocket(
    websocket: WebSocket,
    conversation_id: UUID,
    current_user: User = Depends(get_websocket_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Real-time WebSocket connection for a conversation.

    Authentication:
        Handled by get_websocket_user.

    Authorization:
        The user must be a member of the conversation.

    Client message format:

        {
            "type": "message",
            "content": "Hello",
            "message_type": "text",
            "media_url": null
        }

    Typing event:

        {
            "type": "typing",
            "is_typing": true
        }

    Ping:

        {
            "type": "ping"
        }
    """

    user_id = current_user.id

    # -----------------------------------------------------------------------
    # Verify conversation membership before accepting connection
    # -----------------------------------------------------------------------

    try:
        is_member = await conversation_member_service.is_conversation_member(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

    except ConversationMemberServiceError:
        logger.exception(
            "Failed to verify WebSocket membership: "
            "conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

        await websocket.close(
            code=1011,
            reason="Unable to verify conversation membership.",
        )
        return

    if not is_member:
        await websocket.close(
            code=1008,
            reason="You are not a member of this conversation.",
        )
        return

    # -----------------------------------------------------------------------
    # Connect and register user
    # -----------------------------------------------------------------------

    try:
        await connection_manager.connect(
            conversation_id=conversation_id,
            user_id=user_id,
            websocket=websocket,
        )

        await websocket.send_json(
            {
                "type": "connection",
                "status": "connected",
                "conversation_id": str(conversation_id),
                "user_id": str(user_id),
            }
        )

        # -------------------------------------------------------------------
        # Receive loop
        # -------------------------------------------------------------------

        while True:
            payload = await websocket.receive_json()

            # ---------------------------------------------------------------
            # Validate payload
            # ---------------------------------------------------------------

            if not isinstance(payload, dict):
                await websocket.send_json(
                    {
                        "type": "error",
                        "error": "Message payload must be a JSON object.",
                    }
                )
                continue

            event_type = payload.get("type")

            if not isinstance(event_type, str):
                await websocket.send_json(
                    {
                        "type": "error",
                        "error": "Event type is required.",
                    }
                )
                continue

            # ---------------------------------------------------------------
            # Ping / Pong
            # ---------------------------------------------------------------

            if event_type == "ping":
                await websocket.send_json(
                    {
                        "type": "pong",
                    }
                )
                continue

            # ---------------------------------------------------------------
            # Typing indicator
            # ---------------------------------------------------------------

            if event_type == "typing":
                is_typing = bool(
                    payload.get(
                        "is_typing",
                        False,
                    )
                )

                await connection_manager.broadcast(
                    conversation_id=conversation_id,
                    data={
                        "type": "typing",
                        "user_id": str(user_id),
                        "is_typing": is_typing,
                    },
                    exclude_user_id=user_id,
                )

                continue

            # ---------------------------------------------------------------
            # Send message
            # ---------------------------------------------------------------

            if event_type == "message":
                content = payload.get("content")

                message_type = payload.get(
                    "message_type",
                    "text",
                )

                media_url = payload.get("media_url")

                # Ensure expected types before sending to service.
                if content is not None and not isinstance(content, str):
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "content must be a string or null.",
                        }
                    )
                    continue

                if not isinstance(message_type, str):
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "message_type must be a string.",
                        }
                    )
                    continue

                if media_url is not None and not isinstance(
                    media_url,
                    str,
                ):
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "media_url must be a string or null.",
                        }
                    )
                    continue

                # -----------------------------------------------------------
                # Persist through message service
                # -----------------------------------------------------------

                try:
                    message = await message_service.create_message(
                        db=db,
                        conversation_id=conversation_id,
                        sender_id=user_id,
                        content=content,
                        message_type=message_type,
                        media_url=media_url,
                    )

                except ConversationNotFoundError:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "Conversation not found.",
                        }
                    )
                    continue

                except UserNotFoundError:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "User not found.",
                        }
                    )
                    continue

                except ConversationAccessDeniedError:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": (
                                "You are not a member "
                                "of this conversation."
                            ),
                        }
                    )
                    continue

                except InvalidMessageTypeError as exc:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": str(exc),
                        }
                    )
                    continue

                except EmptyMessageError as exc:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": str(exc),
                        }
                    )
                    continue

                except MessageServiceError:
                    logger.exception(
                        "Failed to create WebSocket message: "
                        "conversation_id=%s user_id=%s",
                        conversation_id,
                        user_id,
                    )

                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "Unable to send message.",
                        }
                    )
                    continue

                # -----------------------------------------------------------
                # Serialize using existing response schema
                # -----------------------------------------------------------

                try:
                    message_response = MessageResponse.model_validate(
                        message
                    )

                    message_data = message_response.model_dump(
                        mode="json"
                    )

                except Exception:
                    logger.exception(
                        "Failed to serialize WebSocket message: "
                        "message_id=%s",
                        message.id,
                    )

                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "Unable to process sent message.",
                        }
                    )
                    continue

                # -----------------------------------------------------------
                # Broadcast persisted message
                # -----------------------------------------------------------

                await connection_manager.broadcast(
                    conversation_id=conversation_id,
                    data={
                        "type": "message",
                        "message": message_data,
                    },
                )

                continue

            # ---------------------------------------------------------------
            # Unknown event
            # ---------------------------------------------------------------

            await websocket.send_json(
                {
                    "type": "error",
                    "error": "Unsupported WebSocket event type.",
                }
            )

    except WebSocketDisconnect:
        logger.info(
            "WebSocket disconnected: conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

    except Exception:
        logger.exception(
            "Unexpected WebSocket error: "
            "conversation_id=%s user_id=%s",
            conversation_id,
            user_id,
        )

        try:
            await websocket.close(
                code=1011,
                reason="Internal WebSocket error.",
            )
        except Exception:
            pass

    finally:
        # Always remove the connection, regardless of the reason
        # for leaving the receive loop.
        connection_manager.disconnect(
            conversation_id=conversation_id,
            user_id=user_id,
        )