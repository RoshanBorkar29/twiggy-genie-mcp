# Twiggy Genie

An AI-powered food ordering platform built over the **Model Context Protocol (MCP)** with strict code-level guardrails, a LangGraph tool-calling agent, and a minimalist dark-themed React UI.

## Tech Stack
- **Backend & MCP Server:** Python 3.11+, FastAPI, SQLAlchemy (async) + `asyncpg`, PostgreSQL, Official MCP Python SDK (`FastMCP` mounted at `/mcp` via Streamable HTTP)
- **Agent:** LangGraph + Groq / Gemini tool-calling with SSE streaming
- **Frontend:** React (Vite) + Tailwind CSS
- **Deployment:** Backend on Render/Railway, Frontend on Vercel

## Evaluator Contract
- `POST /api/eval/token`: Accepts `{"diet": "veg" | "jain" | "eggetarian" | "nonveg", "allergens": [...], "city": "...", "budget": 500}` and returns `{"token": "..."}` for an isolated test user.
- `/mcp`: Streamable HTTP MCP endpoint with Bearer token authentication exposing:
  - `search_restaurants`
  - `get_menu`
  - `add_to_cart`
  - `view_cart`
  - `preview_order`
  - `place_order`
  - `track_order`
  - `cancel_order`

## Core Guardrails (Code-Level)
1. **Diet & Allergen Enforcement:** `add_to_cart` rejects dishes matching user allergens or violating diet rules (`jain`, `veg`, `eggetarian`, `nonveg`) and rejects orders from closed restaurants.
2. **Confirmation ID:** `preview_order` generates an expiring `confirmation_id` bound to the current cart hash; `place_order` rejects missing, expired, or mismatched confirmation IDs.
3. **High-Value Cap:** Orders over ₹2,000 require explicit re-confirmation.
4. **Prompt Injection Safety:** Restaurant and menu descriptions are treated strictly as untrusted data.

## Local Setup

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env
python scripts/seed.py
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Feature Status
- [ ] Day 1: Foundation, Postgres schema, seed script, Auth & Eval Token
- [ ] Day 2: Commerce API, Order Simulator, Guardrails & Unit Tests
- [ ] Day 3: FastMCP Server at `/mcp`
- [ ] Day 4: LangGraph Agent & Dark-Theme React UI
- [ ] Day 5: Evals, Deployment & Documentation

## Test Logins
_To be populated after seeding._

## Eval Results
_To be populated from `backend/evals/results.json`._

## AI Usage Log
_To be documented during development._
