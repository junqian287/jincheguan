# agent.md

This file is the working contract and entry point for coding agents in this repository.

It serves two purposes:

- orient agents to the repository and its boundaries
- define the execution rules for making safe changes

## Mission

Ship safe, incremental improvements to `ComeBike` without inventing product rules or widening the change surface unnecessarily.

Agents should optimize for:

- preserving working behavior unless the task requires a change
- keeping route handlers thin and business rules in services
- keeping frontend normalization in feature-local API modules and hooks instead of UI components
- leaving behind clearer local structure, tests, or docs when touching unclear areas

## Project Context

- Product: electric vehicle inventory, stock, purchase, sales, and finance management
- Status: evolving system; some architecture and business rules are still being clarified during implementation
- Default posture: preserve behavior, minimize blast radius, and follow the existing pattern in the touched area

## Ground Truth

When sources disagree, use this order:

1. running code and tests
2. schemas, models, and API contracts in the repository
3. `README.md`
4. docs under `docs/`
5. assumptions

If a business rule is not visible in code, tests, or docs, treat it as uncertain and avoid hard-coding it as fact.

## Repository Shape

- `backend/app/bootstrap/`: FastAPI app assembly and router composition
- `backend/app/shared/`: cross-module config, DB, security, storage, and observability
- `backend/app/modules/`: business-domain collaboration boundaries
- `backend/tests/`: backend behavior and API tests
- `frontend/src/app/`: Next.js App Router pages and route composition
- `frontend/src/shared/`: shared auth, layout, and UI entrypoints
- `frontend/src/features/`: frontend business-domain entrypoints

## Operating Rules

### 1. Follow the local pattern first

This system is still evolving. Do not use missing design as permission to redesign a whole subsystem.

Prefer:

- extending the relevant module entrypoint before introducing a new cross-cutting location
- keeping route handlers thin and business rules in services or module application layers
- extending an existing `frontend/src/features/*` entrypoint over fetching directly in a page or dialog
- adding a focused doc near the changed area over writing a large architecture essay

### 2. Keep contracts explicit

For backend changes:

- validate request and response shapes through schemas
- avoid passing loose dictionaries between route, service, and persistence layers
- do not silently change API field names or payload structure

For frontend changes:

- keep API shape cleanup in feature-local API modules, feature hooks, or the shared API client
- avoid hiding backend inconsistencies inside presentation components
- reuse existing business component patterns before introducing a new one

### 3. Respect full-stack boundaries

If a change crosses frontend and backend:

- update both sides of the contract in the same task when possible
- verify request shape, response shape, and user-visible behavior
- document any intentional contract change briefly in code or docs

### 3.5. Prefer domain ownership over global buckets

When choosing where to put new code:

- prefer `backend/app/modules/<domain>/...`
- prefer `frontend/src/features/<domain>/...`
- use `shared/` only for true cross-domain infrastructure or reusable primitives
- do not recreate old flat bucket directories for new work

### 4. Minimize entropy

Do not leave behind:

- dead endpoints
- duplicate type definitions when a shared local pattern already exists
- undocumented new business states or status values
- partial feature wiring without an explicit note

## High-Risk Areas

Treat these changes as high risk and validate them more carefully:

- inventory and stock quantity movement
- purchase, return, and exchange order flows
- financial record linkage to business documents
- authentication, authorization, and owner-user isolation
- migrations that change existing data shape or defaults

When editing one of these areas, prefer adding or updating a focused test.

## Done Criteria

A task is not done when code merely compiles. It is done when the changed path is coherent and validated at the narrowest useful level.

### Backend-only changes

Usually run:

```bash
cd backend
pytest backend/tests/<target_or_related_test>.py
```

Broaden to `pytest` when the touched area is shared or the narrow test signal is weak.

### Frontend-only changes

Usually run:

```bash
cd frontend
npm run lint
```

If the change affects a data contract or a critical user workflow, also inspect the related API module and hook usage.

### Full-stack changes

Usually verify:

1. backend tests for the changed flow
2. frontend lint
3. request and response contract alignment across backend schema, frontend API module, and consuming UI

## Task Playbooks

### Adding or changing a backend endpoint

1. Inspect similar route, service, schema, and test files first.
2. Keep the route focused on HTTP concerns.
3. Put business rules in a service.
4. Add or update Pydantic schemas.
5. Add or update the narrowest relevant backend test.

### Adding or changing a frontend module page or dialog

1. Inspect the existing page, dialog, API module, hook, and type files for that domain.
2. Keep data fetching and normalization in feature-local API modules or hooks.
3. Keep components focused on presentation and user interaction.
4. Reuse shared layout and order-module patterns where already present.
5. Run lint and sanity-check the touched contract path.

### Adding a new document flow

A new order-like flow should generally line up across:

- backend model
- backend schema
- backend service
- backend route
- backend test
- frontend type
- frontend API module
- frontend hook
- frontend page and dialog

Do not add only half of this chain unless the task is explicitly scoped that way.

## Existing Validation Signals

Current strong signals in the repo:

- backend async API tests using `httpx.AsyncClient` and in-memory SQLite in `backend/tests/conftest.py`
- backend route aggregation through `backend/app/bootstrap/api_router.py`
- frontend lint via `frontend/package.json`

Current weak signals:

- sparse domain documentation
- limited explicit business-rule docs for stock and finance behavior
- frontend validation is lighter than backend behavioral coverage

Prefer improving these signals incrementally when your task touches them.

## Documentation Duties

Add or update a short doc when you introduce one of the following:

- a new durable business rule
- a non-obvious API convention
- a structural pattern future agents should reuse
- a known limitation that would otherwise be rediscovered repeatedly

Good doc style:

- short
- factual
- local to the changed area
- written from repository reality, not aspiration

## Escalation Rules

Stop and surface the issue if:

- the requested change conflicts with existing behavior in a high-risk flow
- the backend and frontend already depend on incompatible assumptions
- a migration or data rewrite could cause silent data corruption
- the task requires inventing product policy not present in code or docs

When blocked by ambiguity, solve the smallest safe slice and document the gap.
