import json
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from app.agent.graph import stream_agent_events
from app.auth import get_current_user
from app.models import User

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1)


class ChatStreamRequest(BaseModel):
    messages: list[ChatMessage] = Field(..., min_length=1)


@router.post("/stream")
async def chat_stream(
    payload: ChatStreamRequest,
    current_user: User = Depends(get_current_user),
) -> EventSourceResponse:
    """Stream LangGraph agent tool calls, tool results, and text tokens over SSE."""
    history = [{"role": m.role, "content": m.content} for m in payload.messages]

    async def event_generator():
        try:
            async for item in stream_agent_events(user=current_user, history=history):
                yield {
                    "event": item["event"],
                    "data": json.dumps(item["data"]),
                }
        except Exception as exc:
            yield {
                "event": "error",
                "data": json.dumps({"message": str(exc)}),
            }

    return EventSourceResponse(event_generator())