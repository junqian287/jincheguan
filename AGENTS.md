# AGENTS.md

This file is the entry point for agents working in this repository. It is intentionally short. Treat it as a map, not a full manual.

## Project

- Name: `EV Precision ERP`
- Domain: electric vehicle inventory / stock / sales management
- Status: evolving project; some architecture and product rules are still being clarified during implementation
- Primary goal for agents: make safe, incremental changes that fit the current codebase and leave behind clearer structure than before

## Repo Layout

- `backend/`: FastAPI backend
- `backend/app/api/v1/`: HTTP routes
- `backend/app/services/`: business logic
- `backend/app/models/`: SQLAlchemy models
- `backend/app/schemas/`: Pydantic schemas
- `backend/app/core/`: config, database, shared backend infrastructure
- `backend/tests/`: backend tests
- `frontend/`: Next.js frontend
- `frontend/src/app/`: app router pages
- `frontend/src/components/`: UI and business components
- `frontend/src/lib/`: API client, hooks, schemas, shared frontend helpers
- `docker-compose.yml`: local full-stack development entry point
- `README.md`: human-oriented quick start

## Working Style

- This repo was not fully designed up front. Do not assume missing documentation means freedom to redesign broadly.
- Prefer incremental improvements over large rewrites.
- Preserve working behavior unless the task explicitly requires a change.
- When you discover an implicit rule, document it near the code or in repo docs instead of relying on memory.
- When architecture is unclear, follow existing patterns in the touched area first, then leave the code slightly more structured than you found it.

## Source Of Truth

- The codebase is the current source of truth.
- `README.md` is the current setup guide.
- If code, docs, and behavior disagree, trust running code and update docs accordingly.
- Avoid inventing product rules. If a rule is not visible in code, tests, or docs, treat it as uncertain.

## Backend Notes

- Backend framework: FastAPI
- Database access: SQLAlchemy async
- Migration tool: Alembic
- Local services expected by backend: PostgreSQL, Redis, MinIO
- Keep route handlers thin when practical; business logic should prefer service-layer code over route-level accumulation
- Validate API request and response shapes through schemas instead of passing loose dictionaries across boundaries

## Frontend Notes

- Frontend framework: Next.js App Router
- Current UI areas visible in repo: inventory, stock, shared layout
- Shared frontend logic should prefer `frontend/src/lib/`
- Reuse existing component patterns in `frontend/src/components/` before introducing a new pattern
- Avoid mixing API shape normalization deep inside presentation components when it can live in lib/hooks/api layers

## Common Commands

Repository root:

```bash
cp .env.example .env
docker-compose up -d
docker-compose exec backend alembic upgrade head
```

Backend local development:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

Frontend local development:

```bash
cd frontend
npm install
npm run dev
```

## Validation

- Backend tests currently exist under `backend/tests/`
- Example backend test target:

```bash
cd backend
pytest
```

- Frontend currently has lint configured:

```bash
cd frontend
npm run lint
```

- For non-trivial changes, run the narrowest relevant checks first, then broader checks if the area is stable

## Change Boundaries

- Do not rewrite unrelated modules while touching one feature
- Do not replace existing libraries or frameworks unless the task requires it
- Do not silently change API contracts used by the frontend and backend together
- If a change affects both frontend and backend, verify both sides of the contract
- Prefer adding small docs and tests alongside behavior changes when the touched area lacks clarity

## Documentation Expectations

- If you make a structural decision that future agents will need, document it in the repo
- Prefer short factual docs over long speculative docs
- Good candidates for future docs:
  - current architecture map
  - business rules for inventory and stock
  - API conventions
  - known technical debt

## When Unsure

- Follow the existing local pattern in the files you touch
- Minimize blast radius
- Leave explicit TODOs only when necessary and only with enough context to be actionable
- If a requested change exposes a larger missing design, solve the requested scope first and document the gap
