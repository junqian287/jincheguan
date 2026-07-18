# Mobile Users Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first users and permissions board under `/mobile-app/settings/users`.

**Architecture:** Reuse existing user API and `useUsers`. Render staff stats, search, status/role cards, and permission summaries instead of shrinking the desktop user management page.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing auth user modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/settings/users` route.
- Add a mobile users page with permission gate, stats, search, user cards, and permission chips.
- Keep desktop `SystemUsersPage` untouched.
- Do not implement create/edit/reset password in this phase.

## Files

- Create `frontend/src/app/mobile-app/users-static.test.ts`.
- Create `frontend/src/app/mobile-app/settings/users/page.tsx`.
- Create `frontend/src/features/mobile-app/pages/MobileUsersPage.tsx`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/users-static.test.ts` asserting the route imports `MobileUsersPage`, does not import desktop `SystemUsersPage`, and the mobile page references `useUsers(search, canManageUsers)` plus `hasPermission(user, "users.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/users-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/settings/users/page.tsx`.

### Task 2: Mobile Users Page

- [ ] Create `MobileUsersPage.tsx`.
- [ ] Use `useUsers(search, canManageUsers)`.
- [ ] Render total/enabled/admin stats.
- [ ] Render search and mobile user cards with role, status, phone, last login, and permissions.
- [ ] Render no-permission, loading, empty, and error states.

### Task 3: Verification and Log

- [ ] Export `MobileUsersPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/settings/users` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred write actions.

## Self-Review

- Spec coverage: covers mobile staff visibility and permission review. Defers account-changing operations to later mobile forms.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileUsersPage`; hook uses existing auth user types.
