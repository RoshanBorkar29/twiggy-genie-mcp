# Twiggy Genie

An AI-powered food ordering platform built over the **Model Context Protocol (MCP)** with strict code-level guardrails, a LangGraph tool-calling agent, and a minimalist dark-themed React UI.

## Tech Stack
- **Backend & MCP Server:** Python 3.11+, FastAPI, SQLAlchemy (async) + `asyncpg`, Neon PostgreSQL, Official MCP Python SDK 2.x (`MCPServer` mounted at `/mcp` via Streamable HTTP with `ContextVar` Bearer auth)
- **Agent:** LangGraph tool-calling agent (`MAX_TOOL_ROUNDS = 5`, SSE streaming via `sse-starlette`), supporting OpenRouter / OpenAI (`ChatOpenAI`), Groq (`ChatGroq`), and Gemini (`ChatGoogleGenerativeAI`) with cross-provider fallback and optional LangSmith tracing
- **Frontend:** React 18 (Vite) + Tailwind CSS v4 + `lucide-react`
- **Deployment:** Backend on Render, Frontend on Vercel, Database on Neon

## Evaluator Contract
- `POST /api/eval/token`: Accepts `{"diet": "veg" | "jain" | "eggetarian" | "nonveg", "allergens": [...], "city": "...", "budget": 500}` and returns `{"token": "..."}` for an isolated test user.
- `/mcp`: Streamable HTTP MCP endpoint with `Authorization: Bearer <token>` authentication exposing:
  - `search_restaurants`
  - `get_menu`
  - `add_to_cart`
  - `view_cart`
  - `preview_order`
  - `place_order`
  - `track_order`
  - `cancel_order`

## Core Guardrails (Code-Level)
1. **Diet & Allergen Enforcement:** `add_to_cart` rejects dishes matching user allergens or violating diet rules (`jain`, `veg`, `eggetarian`, `nonveg`), rejects closed restaurants, and enforces single-restaurant carts.
2. **Confirmation ID:** `preview_order` generates an expiring `confirmation_id` bound to the current SHA-256 cart hash; `place_order` rejects missing, used, expired, or mismatched confirmation IDs.
3. **High-Value Cap:** Orders over ₹2,000 require explicit re-confirmation (`high_value_confirmed=True`).
4. **Prompt Injection & Scope Safety:** Restaurant and menu descriptions are treated strictly as untrusted data, and the agent refuses off-topic queries.

## API Endpoints
- `GET /health` — Liveness check
- `POST /api/auth/register`, `POST /api/auth/login` — JWT authentication
- `GET /api/profile`, `PUT /api/profile` — User dietary profile (`diet`, `allergens`, `city`, `budget`)
- `POST /api/eval/token` — Isolated evaluator token minting
- `GET /api/commerce/restaurants`, `GET /api/commerce/restaurants/{restaurant_id}/menu` — Catalog discovery
- `GET /api/commerce/cart`, `POST /api/commerce/cart/items`, `DELETE /api/commerce/cart` — Cart management
- `POST /api/commerce/orders/preview`, `POST /api/commerce/orders`, `GET /api/commerce/orders`, `GET /api/commerce/orders/{order_id}`, `POST /api/commerce/orders/{order_id}/cancel` — Order checkout, simulated lifecycle tracking, and cancellation
- `POST /api/chat/stream` — SSE streaming LangGraph agent (`tool_call`, `tool_result`, `token`, `done`)
- `/mcp` — Streamable HTTP MCP server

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

## Running Tests & Evals

### Unit Tests (Guardrails & Order Simulator)
```bash
cd backend
python -m pytest -v
```
All 14 unit tests in `backend/tests/test_guardrails.py` verify diet rules, allergen conflicts, closed restaurants, mixed-restaurant carts, cart-hash confirmation tokens, the ₹2,000 high-value cap, and order lifecycle progression.

### Intent Evaluations
Run `backend/evals/run_evals.py` against a running backend to evaluate intents in `data/intents.json` and save results to `backend/evals/results.json`:
```bash
cd backend
python evals/run_evals.py --base-url http://127.0.0.1:8000
```

## Deployment
- **Backend (Render):**
  - Root Directory: `backend`
  - Build Command: `pip install -r requirements.txt`
  - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
  - Required Env Vars: `DATABASE_URL`, `JWT_SECRET`, `LLM_PROVIDER`, `OPENAI_API_KEY` (or `GROQ_API_KEY` / `GEMINI_API_KEY`), `OPENAI_BASE_URL`, `OPENAI_MODEL`, `CORS_ORIGINS`
- **Frontend (Vercel):**
  - Root Directory: `frontend`
  - Build Command: `npm run build` (`dist`)
  - Required Env Var: `VITE_API_URL` pointing to the deployed backend URL

## Feature Status
- [x] Day 1: Foundation, Postgres schema, seed script, Auth & Eval Token
- [x] Day 2: Commerce API, Order Simulator, Guardrails & Unit Tests
- [x] Day 3: MCP Server at `/mcp` (`mcp` 2.x `MCPServer` Streamable HTTP)
- [x] Day 4: LangGraph Agent & Dark-Theme React UI
- [x] Day 5: Evals, Deployment & Documentation

## Test Logins
Seeded by `python scripts/seed.py` (121 restaurants, 3,006 dishes, 3 test users):
- **Veg (`Bengaluru`, no `peanut`):** `veg@twiggy.dev` / `password123`
- **Jain (`Mumbai`, no `gluten`):** `jain@twiggy.dev` / `password123`
- **Non-Veg (`Delhi`):** `nonveg@twiggy.dev` / `password123`

## Eval Results
- Sample run (`--limit 10`): **10/10 (100.0%)** recorded in `backend/evals/results.json`.
- Full 40-intent run can be executed anytime via `python evals/run_evals.py --base-url <url>`.

## AI Usage Log
- Used AI coding assistance for scaffolding and implementing FastAPI routers, SQLAlchemy async commerce services, deterministic guardrail unit tests, `mcp` 2.x `MCPServer` Streamable HTTP integration, LangGraph SSE streaming with cross-provider fallback, React Tailwind v4 components (including Markdown table rendering and persisted per-user chat history), and the intent evaluation runner.
- Verified backend guardrail and simulator logic with `pytest` (14/14 passing) and frontend production bundling with `vite build`.
