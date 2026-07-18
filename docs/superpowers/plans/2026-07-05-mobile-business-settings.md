# Mobile Business Settings Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first business settings page under `/mobile-app/settings`.

**Architecture:** Reuse existing company settings API, hooks, mutation, and backend validation. Render stock warning and finance dictionaries as mobile form sections instead of shrinking the desktop settings page.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing admin company-settings modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/settings` route-specific page for business settings.
- Add a mobile settings page with permission gate, default stock warning, income categories, expense categories, and payment methods.
- Support saving through existing `useUpdateCompanySettings`.
- Keep desktop `BusinessSettingsPage` and `SettingsPage` untouched.

## Files

- Create `frontend/src/app/mobile-app/business-settings-static.test.ts`.
- Create `frontend/src/app/mobile-app/settings/page.tsx`.
- Create `frontend/src/features/mobile-app/pages/MobileBusinessSettingsPage.tsx`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/business-settings-static.test.ts` asserting the route imports `MobileBusinessSettingsPage`, does not import desktop settings pages, and the mobile page references `useCompanySettings(canManageSettings)`, `useUpdateCompanySettings`, and `hasPermission(user, "business_settings.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/business-settings-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/settings/page.tsx`.

### Task 2: Mobile Business Settings Page

- [ ] Create `MobileBusinessSettingsPage.tsx`.
- [ ] Use `useCompanySettings(canManageSettings)` and `useUpdateCompanySettings`.
- [ ] Render mobile form sections for stock warning and finance dictionaries.
- [ ] Preserve newline-to-array conversion from the desktop page.
- [ ] Render no-permission, loading, save, and validation states.

### Task 3: Verification and Log

- [ ] Export `MobileBusinessSettingsPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/settings` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, and verification.

## Self-Review

- Spec coverage: covers editable business parameters used by finance and inventory. Defers broader system tabs to dedicated mobile pages.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileBusinessSettingsPage`; payload uses existing `CompanySettingsPayload`.
