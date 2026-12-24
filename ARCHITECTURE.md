# Architecture — Twiggy Genie

## System Overview

```mermaid
flowchart LR
    User["User / Evaluator"] --> UI["React Vite Frontend"]
    User --> MCPClient["MCP Client (Streamable HTTP)"]
    UI --> API["FastAPI Backend"]
    API --> Agent["LangGraph Genie Agent"]
    Agent --> Commerce["Commerce & Guardrails Service"]
    MCPClient --> MCP["FastMCP Server (/mcp)"]
    MCP --> Commerce
    Commerce --> DB[("PostgreSQL (asyncpg)")]
```

## Components
- **FastAPI Backend (`backend/app/main.py`):** Hosts REST endpoints (`/api/auth/*`, `/api/profile`, `/api/eval/token`, `/api/commerce/*`, `/api/chat/*`) and mounts the `FastMCP` server at `/mcp`.
- **MCP Server (`backend/app/mcp_server/`):** Exposes the 8 commerce tools over Streamable HTTP with per-user Bearer token authentication.
- **Guardrails (`backend/app/guardrails.py`):** Deterministic Python checks for diet/allergen compliance, restaurant open status, expiring `confirmation_id` tied to cart hash, and high-value (> ₹2,000) re-confirmation.
- **Order Simulator (`backend/app/services/order_simulator.py`):** Timestamp-based lifecycle progression (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`).
- **LangGraph Agent (`backend/app/agent/`):** Tool-calling agent with SSE streaming and collapsible tool-call trace.
- **React Frontend (`frontend/`):** Minimalist dark-theme split UI (chat + tool trace on left, live cart + order tracker on right).

## Database Schema
Defined in `backend/app/models.py` (PostgreSQL via SQLAlchemy async + `asyncpg`):
- **`users`**: User accounts and isolated evaluator users (`id`, `email`, `hashed_password`, `name`, `diet`, `allergens` JSON, `city`, `budget`, `address_lat`, `address_lng`, `is_eval`, `created_at`).
- **`restaurants`**: Seeded restaurant catalog (`id`, `name`, `city`, `cuisine`, `description`, `lat`, `lng`, `rating`, `open_hours`, `is_open`, `price_band`).
- **`dishes`**: Menu items linked to `restaurants.id` (`id`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens` JSON, `price`, `prep_minutes`, `rating`).
- **`cart_items`**: Active single-restaurant cart lines per user (`id`, `user_id`, `restaurant_id`, `dish_id`, `quantity`, unique `(user_id, dish_id)`).
- **`order_confirmations`**: Expiring checkout tokens bound to cart state (`id`, `user_id`, `cart_hash`, `total_amount`, `requires_high_value_confirm`, `expires_at`, `used`, `created_at`).
- **`orders`** & **`order_items`**: Placed orders (`status`, `total_amount`, `eta_minutes`, `confirmation_id`, `placed_at`, `cancelled_at`) and immutable line-item price snapshots.

## Key Trade-offs
- **Code-level guardrails over prompt-only rules:** All dietary, allergen, closed-restaurant, cart-hash, and > ₹2,000 confirmation checks live in `app/guardrails.py` and are invoked by `app/services/commerce.py`, so both REST (`/api/commerce/*`), LangGraph tools, and MCP (`/mcp`) share identical enforcement.
- **`ContextVar` Bearer auth for `/mcp`:** `BearerAuthMCPMiddleware` validates the JWT at the ASGI layer and binds `user_id` into a `ContextVar`, keeping MCP tool signatures clean without exposing `user_id` or `token` as tool parameters.
- **Timestamp-driven order simulation:** Order progression (`PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED`) is computed deterministically from `placed_at` and `eta_minutes` on read, avoiding background worker complexity while remaining stateless and testable.
