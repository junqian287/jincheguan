# Mobile Finance Accounts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first phone-first finance accounts module under `/mobile-app/finance/accounts`.

**Architecture:** Reuse the existing accounts API, hooks, types, and backend validation. Render wallet accounts, balances, recent transactions, account create/edit, and adjustment actions as mobile cards and inline forms instead of shrinking the desktop table and dialogs.

**Tech Stack:** Next.js App Router, React, TypeScript, TanStack Query, existing finance account API modules, node:test static tests, ESLint.

---

## Scope

- Add `/mobile-app/finance/accounts` route.
- Add a mobile accounts page with permission gate, balance stats, search, account cards, selected account transactions, create/edit form, and adjustment form.
- Add optional query `enabled` support to account hooks, keeping the default enabled for existing desktop callers.
- Keep desktop `AccountsPage` untouched.
- Do not implement export, statement reconciliation, account deletion, or advanced transaction filters in this phase.

## Files

- Create `frontend/src/app/mobile-app/finance/accounts/page.tsx`.
- Create `frontend/src/app/mobile-app/finance-accounts-static.test.ts`.
- Create `frontend/src/features/mobile-app/pages/MobileFinanceAccountsPage.tsx`.
- Modify `frontend/src/features/finance/hooks/useAccounts.ts`.
- Modify `frontend/src/features/mobile-app/index.ts`.
- Modify `docs/AI_LOG.md`.

## Tasks

### Task 1: Route and Static Guard

- [ ] Create `frontend/src/app/mobile-app/finance-accounts-static.test.ts` asserting the route imports `MobileFinanceAccountsPage`, does not import desktop `AccountsPage`, and the mobile page references account hooks and `hasPermission(user, "accounts.manage")`.
- [ ] Run `cd frontend && node --import tsx --test src/app/mobile-app/finance-accounts-static.test.ts`; expected failure because route/page do not exist yet.
- [ ] Create route wrapper `frontend/src/app/mobile-app/finance/accounts/page.tsx`.

### Task 2: Mobile Accounts Page

- [ ] Add optional `enabled` arguments to `useAccounts`, `useAccountStats`, and `useAccountTransactions`.
- [ ] Create `MobileFinanceAccountsPage.tsx`.
- [ ] Use `useAccounts(accountSearch, canManageAccounts)`, `useAccountStats(canManageAccounts)`, and `useAccountTransactions(selectedAccount?.id, canManageAccounts)`.
- [ ] Render total balance, enabled account count, month income, and month expense cards.
- [ ] Render account search and account cards with balance, type, status, holder, institution, and remark.
- [ ] Render selected account recent transaction cards.
- [ ] Render create/edit form with name, type, institution, holder, initial balance, status, and remark.
- [ ] Render adjustment form with income/expense direction, amount, and remark.

### Task 3: Verification and Log

- [ ] Export `MobileFinanceAccountsPage`.
- [ ] Run focused mobile static tests.
- [ ] Run `cd frontend && npm run test` and `cd frontend && npm run lint`.
- [ ] Use Playwright mobile viewport to verify `/mobile-app/finance/accounts` redirects unauthenticated users to login with `next`.
- [ ] Append `docs/AI_LOG.md` with scope, files, verification, and deferred account features.

## Self-Review

- Spec coverage: covers mobile account list, balances, transactions, create/edit, adjustment, and permission gating. Defers exports, deletion, and advanced reconciliation.
- Placeholder scan: no TODO/TBD placeholders.
- Type consistency: route imports `MobileFinanceAccountsPage`; forms use `AccountPayload` and `AccountAdjustPayload`.
