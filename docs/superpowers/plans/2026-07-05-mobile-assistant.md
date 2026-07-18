# Mobile Assistant Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first AI assistant page under `/mobile-app/assistant`.

**Architecture:** Reuse existing `AssistantPanel`, assistant message API, auth context, and page context logic. Wrap the panel in mobile-specific chrome instead of reusing the desktop `AssistantPage`.

**Tech Stack:** Next.js App Router, React, TypeScript, existing assistant modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/assistant` route.
- Add a mobile assistant page that renders the real `AssistantPanel` in compact mode.
- Keep desktop `AssistantPage` untouched.
- Do not add mobile run replay in this phase.

## Files

- Create `frontend/src/app/mobile-app/assistant-static.test.ts`.
- Create `frontend/src/app/mobile-app/assistant/page.tsx`.
- Create `frontend/src/features/mobile-app/pages/MobileAssistantPage.tsx`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/assistant-static.test.ts` asserting the route imports `MobileAssistantPage`, does not import desktop `AssistantPage`, and the mobile page renders `AssistantPanel` with `compact`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/assistant-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/assistant/page.tsx`.

### Task 2: Mobile Assistant Page

- [ ] Create `MobileAssistantPage.tsx`.
- [ ] Render a phone-first header and `AssistantPanel compact`.
- [ ] Do not add desktop run replay or absolute-position desktop actions.

### Task 3: Verification and Log

- [ ] Export `MobileAssistantPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/assistant` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred run replay.

## Self-Review

- Spec coverage: covers mobile access to the real assistant conversation surface. Defers run replay to a later mobile admin view.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileAssistantPage`; page uses existing `AssistantPanel`.
