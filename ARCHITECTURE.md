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
_To be detailed as `backend/app/models.py` is implemented._

## Key Trade-offs
_To be documented during implementation and evaluation._
