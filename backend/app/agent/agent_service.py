import json
import logging
import re
from contextlib import asynccontextmanager
from typing import Any, Optional
import httpx
from google.genai import types
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.gemini_client import GeminiClient, mcp_tools_to_gemini_declarations
from app.core.config import settings
from app.models import Conversation, ConversationMessage, User

MAX_TOOL_ROUNDS = 6
HIGH_VALUE_THRESHOLD = 2000.0

NEGATIVE_INTENT_RE = re.compile(
    r"\b(no|don't|dont|do\s+not|cancel|stop|maybe\s+later|not\s+now|never\s+mind|reject)\b",
    re.IGNORECASE,
)
AFFIRMATIVE_INTENT_RE = re.compile(
    r"\b(yes|confirm|place\s+order|place\s+the\s+order|go\s+ahead|proceed)\b",
    re.IGNORECASE,
)


def _unwrap_exception(exc: BaseException) -> BaseException:
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    return exc


def _parse_confirmation_intent(text: str) -> str:
    """
    Conservative confirmation intent parser:
    - Returns 'reject' if any negative/hesitation phrase is present.
    - Returns 'confirm' only if an explicit affirmative phrase is present without negative phrases.
    - Returns 'neutral' otherwise (e.g. 'okay', 'maybe', questions).
    """
    cleaned = (text or "").strip()
    if NEGATIVE_INTENT_RE.search(cleaned):
        return "reject"
    if AFFIRMATIVE_INTENT_RE.search(cleaned):
        return "confirm"
    return "neutral"


@asynccontextmanager
async def default_mcp_session_factory(bearer_token: str):
    mcp_url = f"{settings.BACKEND_URL.rstrip('/')}/mcp/"
    headers = {"Authorization": f"Bearer {bearer_token}"}
    async with httpx.AsyncClient(headers=headers, timeout=30.0) as http_client:
        async with streamable_http_client(mcp_url, http_client=http_client) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session


async def run_agent_chat(
    db: AsyncSession,
    user: User,
    bearer_token: str,
    message: str,
    conversation_id: Optional[int] = None,
    gemini_client: Optional[GeminiClient] = None,
    mcp_session_factory: Any = None,
) -> dict:
    # 1. Load or create conversation with strict user isolation
    if conversation_id is not None:
        conv = (
            await db.execute(
                select(Conversation)
                .options(selectinload(Conversation.messages))
                .where(Conversation.id == conversation_id, Conversation.user_id == user.id)
            )
        ).scalar_one_or_none()
        if conv is None:
            raise LookupError("Conversation not found.")
    else:
        conv = Conversation(user_id=user.id, confirmation_state="NONE", messages=[])
        db.add(conv)
        await db.flush()

    # 2. Advance confirmation state machine based on new user message
    intent = _parse_confirmation_intent(message)
    if intent == "reject":
        conv.confirmation_state = "NONE"
        conv.last_confirmation_id = None
        conv.last_preview_total = None
    elif intent == "confirm":
        if conv.confirmation_state == "AWAITING_ORDER_CONFIRMATION":
            if conv.last_preview_total is not None and conv.last_preview_total > HIGH_VALUE_THRESHOLD:
                conv.confirmation_state = "AWAITING_HIGH_VALUE_CONFIRMATION"
            else:
                conv.confirmation_state = "CONFIRMED"
        elif conv.confirmation_state == "AWAITING_HIGH_VALUE_CONFIRMATION":
            conv.confirmation_state = "CONFIRMED"

    # Build Gemini contents from persisted history + new user message
    contents: list[types.Content] = []
    for m in conv.messages:
        contents.append(types.Content(role=m.role, parts=[types.Part.from_text(text=m.content)]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=message)]))

    db.add(ConversationMessage(conversation_id=conv.id, role="user", content=message))

    client = gemini_client or GeminiClient()
    factory = mcp_session_factory or default_mcp_session_factory

    actions: list[dict] = []
    tool_summaries: list[str] = []
    seen_tool_calls: set[str] = set()
    previewed_in_current_turn = False
    requires_confirmation = conv.confirmation_state in (
        "AWAITING_ORDER_CONFIRMATION",
        "AWAITING_HIGH_VALUE_CONFIRMATION",
    )
    confirmation_type: Optional[str] = (
        "high_value"
        if conv.confirmation_state == "AWAITING_HIGH_VALUE_CONFIRMATION"
        else ("normal" if conv.confirmation_state == "AWAITING_ORDER_CONFIRMATION" else None)
    )
    reply_text = ""

    try:
        async with factory(bearer_token) as mcp_session:
            tools_resp = await mcp_session.list_tools()
            gemini_tools = mcp_tools_to_gemini_declarations(tools_resp.tools)

            for _round in range(MAX_TOOL_ROUNDS):
                response = await client.generate_turn(contents, gemini_tools)
                candidate = response.candidates[0]
                contents.append(candidate.content)

                function_calls = [
                    p.function_call for p in candidate.content.parts if getattr(p, "function_call", None)
                ]
                if not function_calls:
                    reply_text = "".join(
                        p.text for p in candidate.content.parts if getattr(p, "text", None)
                    ).strip()
                    if not reply_text and actions:
                        summary_parts = [f"{a['tool']} ({a['status']})" for a in actions]
                        reply_text = f"Completed actions: {', '.join(summary_parts)}."
                    break

                tool_response_parts: list[types.Part] = []
                for fc in function_calls:
                    tool_name = fc.name
                    tool_args = dict(fc.args) if fc.args else {}

                    # Backend-enforced state-machine safeguards
                    blocked_reason: Optional[str] = None
                    if tool_name == "place_order":
                        if previewed_in_current_turn:
                            blocked_reason = "Cannot place_order in the same turn as preview_order. Wait for user confirmation."
                        elif conv.confirmation_state != "CONFIRMED" or not conv.last_confirmation_id:
                            blocked_reason = (
                                f"Cannot place_order in state '{conv.confirmation_state}'. "
                                "Explicit user confirmation is required."
                            )
                        elif tool_args.get("confirmation_id") != conv.last_confirmation_id:
                            blocked_reason = "Cannot place_order: confirmation_id does not match the latest preview."
                        elif (
                            conv.last_preview_total is not None
                            and conv.last_preview_total > HIGH_VALUE_THRESHOLD
                            and not tool_args.get("high_value_confirmed", False)
                        ):
                            blocked_reason = (
                                f"Cannot place_order: total ₹{conv.last_preview_total:.2f} exceeds ₹2,000 "
                                "and requires high_value_confirmed=true."
                            )

                    if blocked_reason:
                        result_payload = {"error": blocked_reason}
                        actions.append({"tool": tool_name, "status": "blocked", "reason": blocked_reason})
                    else:
                        call_key = f"{tool_name}:{json.dumps(tool_args, sort_keys=True)}"
                        if call_key in seen_tool_calls:
                            result_payload = {
                                "note": "Already executed with identical arguments in this turn. Use the previous result to answer the user."
                            }
                            tool_response_parts.append(
                                types.Part.from_function_response(name=tool_name, response=result_payload)
                            )
                            continue
                        seen_tool_calls.add(call_key)
                        try:
                            mcp_res = await mcp_session.call_tool(tool_name, tool_args)
                            raw_text = "".join(
                                c.text for c in mcp_res.content if getattr(c, "text", None)
                            )
                            try:
                                result_payload = json.loads(raw_text) if raw_text else {}
                            except json.JSONDecodeError:
                                result_payload = {"text": raw_text}

                            if getattr(mcp_res, "isError", False):
                                actions.append({"tool": tool_name, "status": "error"})
                            else:
                                actions.append({"tool": tool_name, "status": "ok"})
                                tool_summaries.append(
                                    json.dumps({"tool": tool_name, "args": tool_args, "result": result_payload})
                                )
                                if tool_name == "add_to_cart":
                                    conv.confirmation_state = "NONE"
                                    conv.last_confirmation_id = None
                                    conv.last_preview_total = None
                                    requires_confirmation = False
                                    confirmation_type = None
                                elif tool_name == "preview_order" and "confirmation_id" in result_payload:
                                    previewed_in_current_turn = True
                                    conv.last_confirmation_id = result_payload["confirmation_id"]
                                    conv.last_preview_total = float(result_payload.get("total_amount", 0.0))
                                    conv.confirmation_state = "AWAITING_ORDER_CONFIRMATION"
                                    requires_confirmation = True
                                    confirmation_type = (
                                        "high_value"
                                        if result_payload.get("requires_renewed_confirmation")
                                        else "normal"
                                    )
                                elif tool_name == "place_order" and "order_id" in result_payload:
                                    conv.confirmation_state = "NONE"
                                    conv.last_confirmation_id = None
                                    conv.last_preview_total = None
                                    requires_confirmation = False
                                    confirmation_type = None
                        except Exception as exc:
                            result_payload = {"error": f"Tool execution failed: {type(exc).__name__}"}
                            actions.append({"tool": tool_name, "status": "error"})

                    tool_response_parts.append(
                        types.Part.from_function_response(name=tool_name, response=result_payload)
                    )

                contents.append(types.Content(role="user", parts=tool_response_parts))
            else:
                reply_text = "I reached the maximum number of steps for this request. Please try again."
    except Exception as exc:
        logging.getLogger(__name__).exception("Agent execution failed")
        await db.rollback()
        inner = _unwrap_exception(exc)
        raise RuntimeError(f"Agent execution failed: {type(inner).__name__}: {inner}") from exc

    persisted_reply = reply_text
    if tool_summaries:
        persisted_reply = f"[Tools: {'; '.join(tool_summaries)}]\n{reply_text}"
    db.add(ConversationMessage(conversation_id=conv.id, role="model", content=persisted_reply))
    await db.commit()

    return {
        "conversation_id": conv.id,
        "reply": reply_text,
        "actions": actions,
        "requires_confirmation": requires_confirmation,
        "confirmation_type": confirmation_type,
    }
