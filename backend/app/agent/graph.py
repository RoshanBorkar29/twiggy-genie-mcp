from collections.abc import AsyncGenerator
from functools import lru_cache
import json
from typing import Annotated, Any, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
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


@lru_cache(maxsize=1)
def _get_cached_groq_models() -> tuple[ChatGroq, ...]:
    """Cache base ChatGroq clients to reuse HTTP keep-alive connections across turns."""
    settings = get_settings()
    if not settings.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not set.")
    models = ("qwen/qwen3.8-27b", "openai/gpt-oss-20b", "openai/gpt-oss-120b")
    return tuple(
        ChatGroq(
            model=model_name,
            api_key=settings.GROQ_API_KEY,
            temperature=0.2,
            max_retries=0,
            request_timeout=20.0,
        )
        for model_name in models
    )


@lru_cache(maxsize=1)
def _get_cached_openai_model() -> ChatOpenAI:
    """Cache ChatOpenAI client (supports OpenAI and OpenRouter) to reuse connections."""
    settings = get_settings()
    if not settings.OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is not set.")
    base_url = settings.OPENAI_BASE_URL.strip() or (
        "https://openrouter.ai/api/v1"
        if settings.OPENAI_API_KEY.startswith("sk-or-v1-")
        else None
    )
    return ChatOpenAI(
        model=settings.OPENAI_MODEL,
        api_key=settings.OPENAI_API_KEY,
        base_url=base_url,
        temperature=0.2,
        max_retries=1,
        request_timeout=20.0,
    )


def _build_llm() -> BaseChatModel:
    """Instantiate or return the cached primary chat model (OpenAI, Groq, or Gemini)."""
    settings = get_settings()
    provider = settings.LLM_PROVIDER.strip().lower()

    if provider == "openai":
        return _get_cached_openai_model()

    if provider == "gemini":
        if not settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not set.")
        return ChatGoogleGenerativeAI(
            model="gemini-2.5-flash",
            google_api_key=settings.GEMINI_API_KEY,
            temperature=0.2,
        )

    return _get_cached_groq_models()[0]


def _build_llm_no_tools():
    """Return cached primary/fallback models without tools for final-answer enforcement."""
    settings = get_settings()
    provider = settings.LLM_PROVIDER.strip().lower()
    if provider == "openai":
        primary = _get_cached_openai_model()
        return primary.with_fallbacks(list(_get_cached_groq_models())) if settings.GROQ_API_KEY else primary
    if provider == "gemini":
        return _build_llm()

    models = _get_cached_groq_models()
    return models[0].with_fallbacks(list(models[1:]))


def _build_llm_with_tools(tools: list):
    """Bind tools to cached primary/fallback models for 413/429 resilience."""
    settings = get_settings()
    provider = settings.LLM_PROVIDER.strip().lower()
    if provider == "openai":
        primary = _get_cached_openai_model().bind_tools(tools)
        if settings.GROQ_API_KEY:
            return primary.with_fallbacks([m.bind_tools(tools) for m in _get_cached_groq_models()])
        return primary
    if provider == "gemini":
        return _build_llm().bind_tools(tools)

    bound_models = [model.bind_tools(tools) for model in _get_cached_groq_models()]
    return bound_models[0].with_fallbacks(bound_models[1:])


def build_user_tools(user: User) -> list:
    """Create the 8 commerce tools bound to the authenticated user."""

    @tool
    async def search_restaurants(
        city: str | None = None,
        cuisine: str | None = None,
        query: str | None = None,
        veg_type: str | None = None,
        open_only: bool = False,
        max_price_band: int | None = None,
        limit: int = 8,
    ) -> dict[str, Any]:
        """Search restaurants by city, cuisine, keyword, veg_type ('veg', 'egg', 'nonveg'), open status, or price band (1-4)."""
        async with AsyncSessionLocal() as db:
            restaurants = await commerce.search_restaurants(
                db=db,
                city=city,
                cuisine=cuisine,
                query=query,
                veg_type=veg_type,
                open_only=open_only,
                max_price_band=max_price_band,
                limit=min(limit, 10),
            )
        return {
            "restaurants": [
                {
                    "id": r.id,
                    "name": r.name,
                    "cuisine": r.cuisine,
                    "rating": r.rating,
                    "price_range": r.price_range,
                    "open_hours": r.open_hours,
                    "is_open": r.is_open,
                }
                for r in restaurants
            ]
        }

    @tool
    async def search_dishes(
        query: str | None = None,
        city: str | None = None,
        veg_type: str | None = None,
        open_only: bool = True,
        max_price: int | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search dishes by name and/or veg_type ('veg', 'egg', 'nonveg') across restaurants."""
        async with AsyncSessionLocal() as db:
            dishes = await commerce.search_dishes(
                db=db,
                query=query,
                city=city,
                veg_type=veg_type,
                open_only=open_only,
                max_price=max_price,
                limit=min(limit, 12),
            )
            if not dishes and city and query:
                available_cities = await commerce.find_dish_cities(db=db, query=query)
                return {"dishes": [], "available_in_cities": available_cities}
        return {"dishes": dishes}

    @tool
    async def get_menu(restaurant_id: str) -> dict[str, Any]:
        """Get a restaurant's details and top dishes."""
        try:
            async with AsyncSessionLocal() as db:
                menu = await commerce.get_menu(db=db, restaurant_id=restaurant_id)
            return {
                "restaurant": {
                    "id": menu.restaurant.id,
                    "name": menu.restaurant.name,
                    "cuisine": menu.restaurant.cuisine,
                    "rating": menu.restaurant.rating,
                    "open_hours": menu.restaurant.open_hours,
                    "is_open": menu.restaurant.is_open,
                },
                "dishes": [
                    {
                        "id": d.id,
                        "name": d.name,
                        "veg_type": d.veg_type,
                        "jain_friendly": d.jain_friendly,
                        "allergens": d.allergens,
                        "price": d.price,
                        "prep_minutes": d.prep_minutes,
                        "rating": d.rating,
                    }
                    for d in menu.dishes[:12]
                ],
            }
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
        search_dishes,
        get_menu,
        add_to_cart,
        view_cart,
        preview_order,
        place_order,
        track_order,
        cancel_order,
    ]


MAX_TOOL_ROUNDS = 5


def _count_turn_tool_rounds(messages: list[AnyMessage]) -> int:
    """Count how many tool-calling rounds have executed since the latest HumanMessage."""
    rounds = 0
    for msg in reversed(messages):
        if isinstance(msg, HumanMessage):
            break
        if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None):
            rounds += 1
    return rounds


def build_agent_graph(user: User):
    """Compile the LangGraph tool-calling agent for the given user."""
    tools = build_user_tools(user)
    llm_with_tools = _build_llm_with_tools(tools)
    llm_no_tools = _build_llm_no_tools()
    system_message = SystemMessage(content=build_system_prompt(user))

    async def agent_node(state: AgentState) -> dict[str, list[AnyMessage]]:
        if _count_turn_tool_rounds(state["messages"]) >= MAX_TOOL_ROUNDS:
            stop_hint = SystemMessage(
                content=(
                    "Tool limit reached for this turn. Do NOT call any more tools and do NOT "
                    "claim any cart or order action succeeded unless its tool actually ran and "
                    "succeeded. Summarize what you found so far and ask the user to continue."
                )
            )
            response = await llm_no_tools.ainvoke([system_message, *state["messages"], stop_hint])
            return {"messages": [response]}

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
    """Convert recent role/content dicts into LangChain messages, capping size for token limits."""
    messages: list[AnyMessage] = []
    recent = history[-4:]
    for idx, msg in enumerate(recent):
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "assistant":
            if idx < len(recent) - 1 and len(content) > 500:
                content = content[:500] + "…"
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

    try:
        async for event in graph.astream_events(
            {"messages": lc_messages},
            config={"recursion_limit": 20},
            version="v2",
        ):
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
    except GraphRecursionError:
        fallback_msg = "\n\nI reached the step limit for this request—please try a more specific restaurant or dish name."
        full_response += fallback_msg
        yield {"event": "token", "data": {"content": fallback_msg}}

    yield {"event": "done", "data": {"content": full_response}}