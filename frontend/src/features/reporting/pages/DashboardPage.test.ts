import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const dashboardPath = join(
  process.cwd(),
  "src",
  "features",
  "reporting",
  "pages",
  "DashboardPage.tsx"
);

test("dashboard replaces KPI cards with square quick actions", () => {
  const source = readFileSync(dashboardPath, "utf8");

  assert.match(source, /aria-label="快捷入口"/);
  assert.match(source, /\{ label: "新建车型", href: "\/inventory\/vehicles\?action=new"/);
  assert.match(source, /\{ label: "销售出库", href: "\/stock-out"/);
  assert.match(source, /\{ label: "采购入库", href: "\/stock-in"/);
  assert.match(source, /\{ label: "库存查看", href: "\/stock"/);
  assert.equal(source.includes("const kpiCards"), false);
});

test("dashboard keeps complete overview sections instead of a cramped single screen", () => {
  const source = readFileSync(dashboardPath, "utf8");

  assert.equal(source.includes("h-full overflow-hidden"), false);
  assert.equal(source.includes("grid-rows-[auto_auto_minmax(0,1fr)]"), false);
  assert.match(source, /月度销量/);
  assert.match(source, /最近业务单据/);
  assert.match(source, /recent_documents/);
  assert.match(source, /QuantityBar/);
  assert.match(source, /chart-rise/);
});

test("dashboard removes the lower reminder card row", () => {
  const source = readFileSync(dashboardPath, "utf8");

  assert.equal(source.includes("今日待处理"), false);
  assert.equal(source.includes("库存风险排行"), false);
  assert.equal(source.includes("经营提醒"), false);
  assert.equal(source.includes("资料待补充"), false);
});

test("dashboard removes the standalone KPI summary card row", () => {
  const source = readFileSync(dashboardPath, "utf8");

  assert.equal(source.includes("const summaryCards"), false);
  assert.equal(source.includes("库存总量"), false);
  assert.equal(source.includes("库存货值"), false);
  assert.equal(source.includes("待处理单据"), false);
  assert.equal(source.includes("未结清金额"), false);
});

test("dashboard hero keeps daily turnover without compact net metric cards", () => {
  const source = readFileSync(dashboardPath, "utf8");

  assert.match(source, /本日营业额/);
  assert.match(source, /formatCurrency\(data\.hero\.today_sales_amount\)/);
  assert.match(source, /formatSalesChange\(data\.hero\.today_sales_change_rate\)/);
  assert.match(source, /today_sales_change_rate/);
  assert.equal(source.includes("已出库销售额"), false);
  assert.equal(source.includes("仅统计已确认出库的销售单，草稿单不计入"), false);
  assert.equal(source.includes('label="本日净额"'), false);
  assert.equal(source.includes('label="本月净额"'), false);
  assert.equal(source.includes('label="昨日净额"'), false);
  assert.equal(source.includes('label="上月净额"'), false);
  assert.equal(source.includes("function MiniMetric"), false);
  assert.equal(source.includes("<Eyebrow>本月经营净额</Eyebrow>"), false);
});

test("dashboard chart uses sold vehicle quantity instead of income and expense comparison", () => {
  const source = readFileSync(dashboardPath, "utf8");

  assert.match(source, /sales_monthly_trend/);
  assert.match(source, /sales_weekly_trend/);
  assert.match(source, /sold_quantity/);
  assert.match(source, /sales_week_period_label/);
  assert.match(source, /月度销量/);
  assert.match(source, /本周销量/);
  assert.equal(source.includes("月度卖车数量"), false);
  assert.equal(source.includes("本周卖车数量"), false);
  assert.equal(source.includes('type: "income"'), false);
  assert.equal(source.includes('type: "expense"'), false);
  assert.equal(source.includes('kind: "income" | "expense"'), false);
  assert.equal(source.includes('kind === "income"'), false);
});
