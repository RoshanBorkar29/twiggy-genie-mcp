from collections.abc import AsyncGenerator
import json
from typing import Annotated, Any, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from app.agent.prompts import build_system_prompt
from app.config import get_settings
from app.database import AsyncSessionLocal
from app.guardrails import GuardrailError
from app.models import User
from app.services import commerce
from app.services.commerce import CommerceError


class AgentState(TypedDict):
    """LangGraph conversation state containing the running message list."""

    messages: Annotated[list[AnyMessage], add_messages]


def _error_dict(exc: GuardrailError | CommerceError) -> dict[str, Any]:
    return {"error": True, "code": exc.code, "message": exc.message}


def _build_llm() -> BaseChatModel:
    """Instantiate the configured chat model (Groq or Gemini)."""
    settings = get_settings()
    provider = settings.LLM_PROVIDER.strip().lower()

    if provider == "gemini":
        if not settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not set.")
        return ChatGoogleGenerativeAI(
            model="gemini-2.5-flash",
            google_api_key=settings.GEMINI_API_KEY,
            temperature=0.2,
        )

    if not settings.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not set.")
    return ChatGroq(
        model="llama-3.3-70b-versatile",
        api_key=settings.GROQ_API_KEY,
        temperature=0.2,
    )


def build_user_tools(user: User) -> list:
    """Create the 8 commerce tools bound to the authenticated user."""

    @tool
    async def search_restaurants(
        city: str | None = None,
        cuisine: str | None = None,
        query: str | None = None,
        open_only: bool = False,
        max_price_band: int | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Search restaurants by city, cuisine, keyword, open status, or price band (1-4)."""
        async with AsyncSessionLocal() as db:
            restaurants = await commerce.search_restaurants(
                db=db,
                city=city,
                cuisine=cuisine,
                query=query,
                open_only=open_only,
                max_price_band=max_price_band,
                limit=limit,
            )
        return {"restaurants": [r.model_dump(mode="json") for r in restaurants]}

    @tool
    async def get_menu(restaurant_id: str) -> dict[str, Any]:
        """Get a restaurant's details and full dish menu."""
        try:
            async with AsyncSessionLocal() as db:
                menu = await commerce.get_menu(db=db, restaurant_id=restaurant_id)
            return menu.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_dict(exc)

    @tool
    async def add_to_cart(dish_id: str, quantity: int = 1) -> dict[str, Any]:
        """Add a dish to the cart (enforces diet, allergen, and open-restaurant guardrails)."""
        try:
            async with AsyncSessionLocal() as db:
                cart = await commerce.add_to_cart(
                    db=db, user=user, dish_id=dish_id, quantity=quantity
                )
            return cart.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_dict(exc)

    @tool
    async def view_cart() -> dict[str, Any]:
        """View all items currently in the cart and the total amount."""
        async with AsyncSessionLocal() as db:
            cart = await commerce.view_cart(db=db, user_id=user.id)
        return cart.model_dump(mode="json")

    @tool
    async def preview_order() -> dict[str, Any]:
        """Preview the cart and generate an expiring confirmation_id bound to the cart hash."""
        try:
            async with AsyncSessionLocal() as db:
                preview = await commerce.preview_order(db=db, user_id=user.id)
            return preview.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_dict(exc)

    @tool
    async def place_order(
        confirmation_id: str,
        high_value_confirmed: bool = False,
    ) -> dict[str, Any]:
        """Place an order using a valid confirmation_id (orders > ₹2,000 require high_value_confirmed=True)."""
        try:
            async with AsyncSessionLocal() as db:
                order = await commerce.place_order(
                    db=db,
                    user_id=user.id,
                    confirmation_id=confirmation_id,
                    high_value_confirmed=high_value_confirmed,
                )
            return order.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_dict(exc)

    @tool
    async def track_order(order_id: str) -> dict[str, Any]:
        """Track the live simulated status of an order by order_id."""
        try:
            async with AsyncSessionLocal() as db:
                order = await commerce.track_order(db=db, user_id=user.id, order_id=order_id)
            return order.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_dict(exc)

    @tool
    async def cancel_order(order_id: str) -> dict[str, Any]:
        """Cancel an order if it is still in a cancellable lifecycle stage."""
        try:
            async with AsyncSessionLocal() as db:
                order = await commerce.cancel_order(db=db, user_id=user.id, order_id=order_id)
            return order.model_dump(mode="json")
        except (GuardrailError, CommerceError) as exc:
            return _error_dict(exc)

    return [
        search_restaurants,
        get_menu,
        add_to_cart,
        view_cart,
        preview_order,
        place_order,
        track_order,
        cancel_order,
    ]


def build_agent_graph(user: User):
    """Compile the LangGraph tool-calling agent for the given user."""
    tools = build_user_tools(user)
    llm_with_tools = _build_llm().bind_tools(tools)
    system_message = SystemMessage(content=build_system_prompt(user))

    async def agent_node(state: AgentState) -> dict[str, list[AnyMessage]]:
        response = await llm_with_tools.ainvoke([system_message, *state["messages"]])
        return {"messages": [response]}

    graph = StateGraph(AgentState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode(tools))

    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")

    return graph.compile()


def _to_langchain_messages(history: list[dict[str, str]]) -> list[AnyMessage]:
    """Convert raw role/content dicts into LangChain HumanMessage / AIMessage objects."""
    messages: list[AnyMessage] = []
    for msg in history:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "assistant":
            messages.append(AIMessage(content=content))
        else:
            messages.append(HumanMessage(content=content))
    return messages


async def stream_agent_events(
    user: User,
    history: list[dict[str, str]],
) -> AsyncGenerator[dict[str, Any], None]:
    """Stream tool_call, tool_result, token, and done events from the LangGraph agent."""
    graph = build_agent_graph(user)
    lc_messages = _to_langchain_messages(history)
    full_response = ""

    async for event in graph.astream_events({"messages": lc_messages}, version="v2"):
        kind = event.get("event")

        if kind == "on_tool_start":
            yield {
                "event": "tool_call",
                "data": {
                    "name": event.get("name", ""),
                    "args": event.get("data", {}).get("input", {}),
                },
            }
        elif kind == "on_tool_end":
            raw_output = event.get("data", {}).get("output")
            content = getattr(raw_output, "content", raw_output)
            if isinstance(content, str):
                try:
                    content = json.loads(content)
                except json.JSONDecodeError:
                    pass
            yield {
                "event": "tool_result",
                "data": {
                    "name": event.get("name", ""),
                    "output": content,
                },
            }
        elif kind == "on_chat_model_stream":
            chunk = event.get("data", {}).get("chunk")
            text = getattr(chunk, "content", "")
            if isinstance(text, str) and text:
                full_response += text
                yield {"event": "token", "data": {"content": text}}

    yield {"event": "done", "data": {"content": full_response}}