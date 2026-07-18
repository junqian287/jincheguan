import test from "node:test";
import assert from "node:assert/strict";

import {
  addOrActivatePageTab,
  buildPageTabFromRoute,
  closePageTab,
  type PageTab,
} from "./workspaceTabs";

const dashboard: PageTab = {
  key: "/dashboard",
  href: "/dashboard",
  pathname: "/dashboard",
  title: "经营总览",
  pinned: true,
};

test("function pages are deduplicated by pathname even when query params change", () => {
  const stockIn = buildPageTabFromRoute("/stock-in", "filter=todo");
  const next = addOrActivatePageTab([dashboard, stockIn], buildPageTabFromRoute("/stock-in", "filter=done"));

  assert.equal(next.tabs.length, 2);
  assert.equal(next.activeKey, "/stock-in");
  assert.equal(next.tabs[1].href, "/stock-in?filter=done");
});

test("detail routes can open multiple tabs by keeping the identifying query", () => {
  const firstOrder = buildPageTabFromRoute("/purchase-documents", "kind=stock_in&id=order-a");
  const secondOrder = buildPageTabFromRoute("/purchase-documents", "kind=stock_in&id=order-b");
  const next = addOrActivatePageTab([dashboard, firstOrder], secondOrder);

  assert.equal(next.tabs.length, 3);
  assert.equal(next.activeKey, "/purchase-documents?kind=stock_in&id=order-b");
  assert.deepEqual(
    next.tabs.map((tab) => tab.key),
    ["/dashboard", "/purchase-documents?kind=stock_in&id=order-a", "/purchase-documents?kind=stock_in&id=order-b"]
  );
});

test("closing the active tab activates its nearest neighbor and keeps pinned dashboard", () => {
  const tabs: PageTab[] = [
    dashboard,
    buildPageTabFromRoute("/inventory/vehicles", ""),
    buildPageTabFromRoute("/stock-in", ""),
  ];
  const next = closePageTab(tabs, "/stock-in", "/stock-in");

  assert.equal(next.tabs.length, 2);
  assert.equal(next.activeHref, "/inventory/vehicles");

  const afterPinnedClose = closePageTab(next.tabs, "/dashboard", "/inventory/vehicles");
  assert.equal(afterPinnedClose.tabs.length, 2);
  assert.equal(afterPinnedClose.activeHref, "/inventory/vehicles");
});
