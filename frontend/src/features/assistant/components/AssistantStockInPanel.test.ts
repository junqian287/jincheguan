import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const panelPath = join(
  process.cwd(),
  "src",
  "features",
  "assistant",
  "components",
  "AssistantStockInPanel.tsx",
);
const assistantApiPath = join(process.cwd(), "src", "features", "assistant", "api", "assistant.ts");

test("image-only stock-in submit keeps fallback intent out of visible user text", () => {
  const source = readFileSync(panelPath, "utf8");
  const submitStart = source.indexOf("async function submitMessage()");
  const submitEnd = source.indexOf("async function runAssistantMessage", submitStart);

  assert.notEqual(submitStart, -1);
  assert.notEqual(submitEnd, -1);

  const submitBlock = source.slice(submitStart, submitEnd);

  assert.match(submitBlock, /const requestPrompt = trimmed \|\| "入库";/);
  assert.match(submitBlock, /content: trimmed,/);
  assert.match(submitBlock, /await runAssistantMessage\(filesForRequest, requestPrompt\);/);
  assert.equal(submitBlock.includes("content: requestPrompt"), false);
});

test("chat bubble does not render empty user message text for attachment-only sends", () => {
  const source = readFileSync(panelPath, "utf8");

  assert.match(
    source,
    /message\.content\.trim\(\) \? <p className="whitespace-pre-wrap break-words">\{message\.content\}<\/p> : null/,
  );
});

test("assistant message request is abortable", () => {
  const source = readFileSync(assistantApiPath, "utf8");
  const dispatchStart = source.indexOf("export async function dispatchAssistantMessage");
  const dispatchEnd = source.indexOf("export async function updateAssistantDraft", dispatchStart);

  assert.notEqual(dispatchStart, -1);
  assert.notEqual(dispatchEnd, -1);

  const dispatchBlock = source.slice(dispatchStart, dispatchEnd);

  assert.match(dispatchBlock, /signal\?: AbortSignal;/);
  assert.match(dispatchBlock, /signal: input\.signal,/);
});

test("composer send button switches to stop while assistant request is pending", () => {
  const source = readFileSync(panelPath, "utf8");
  const composerStart = source.indexOf("function ChatComposer");

  assert.notEqual(composerStart, -1);

  const composerBlock = source.slice(composerStart);

  assert.match(composerBlock, /onStop: \(\) => void;/);
  assert.match(composerBlock, /aria-label=\{pending \? "停止生成" : "发送"\}/);
  assert.match(composerBlock, /title=\{pending \? "停止生成" : "发送"\}/);
  assert.match(composerBlock, /<Square size=\{13\} fill="currentColor" strokeWidth=\{0\} \/>/);
  assert.match(composerBlock, /<ArrowUp size=\{21\} strokeWidth=\{2\.4\} \/>/);
  assert.equal(composerBlock.includes("<Send "), false);
  assert.equal(composerBlock.includes("disabled={pending}"), false);
});

test("aborted assistant requests do not append failure messages", () => {
  const source = readFileSync(panelPath, "utf8");
  const runStart = source.indexOf("async function runAssistantMessage");
  const runEnd = source.indexOf("function appendAssistantDraftResult", runStart);

  assert.notEqual(runStart, -1);
  assert.notEqual(runEnd, -1);

  const runBlock = source.slice(runStart, runEnd);

  assert.match(runBlock, /const abortController = new AbortController\(\);/);
  assert.match(runBlock, /assistantRequestAbortRef\.current = abortController;/);
  assert.match(runBlock, /signal: abortController\.signal,/);
  assert.match(runBlock, /if \(isAbortError\(error\)\) \{\s*return;\s*\}/);
});

test("empty assistant state only renders a time based greeting line", () => {
  const source = readFileSync(panelPath, "utf8");
  const emptyStart = source.indexOf("function EmptyChatState");
  const emptyEnd = source.indexOf("function ChatThread", emptyStart);

  assert.notEqual(emptyStart, -1);
  assert.notEqual(emptyEnd, -1);

  const emptyBlock = source.slice(emptyStart, emptyEnd);

  assert.match(emptyBlock, /const greeting = getAssistantTimeGreeting\(\);/);
  assert.match(emptyBlock, /const greetingText = assistantDisplayName \? `\$\{greeting\}，\$\{assistantDisplayName\}` : greeting;/);
  assert.match(emptyBlock, /\{greetingText\}/);
  assert.equal(emptyBlock.includes("<Bot"), false);
  assert.equal(emptyBlock.includes("金车管 AI 助手"), false);
  assert.equal(emptyBlock.includes("prompts.map"), false);
  assert.equal(emptyBlock.includes("onPromptSelect"), false);
});

test("stock-in draft review does not render nested card frames", () => {
  const source = readFileSync(panelPath, "utf8");
  const draftStart = source.indexOf("function EditableStockInDraftCard");
  const rowStart = source.indexOf("function StockInDraftReviewRow", draftStart);
  const rowEnd = source.indexOf("function DraftField", rowStart);

  assert.notEqual(draftStart, -1);
  assert.notEqual(rowStart, -1);
  assert.notEqual(rowEnd, -1);

  const draftBlock = source.slice(draftStart, rowStart);
  const rowBlock = source.slice(rowStart, rowEnd);

  assert.equal(draftBlock.includes("rounded-lg border"), false);
  assert.equal(rowBlock.includes("rounded-lg border"), false);
  assert.equal(rowBlock.includes("来源："), false);
  assert.equal(rowBlock.includes("识别："), false);
  assert.match(draftBlock, /className="mt-3 space-y-3"/);
  assert.match(draftBlock, /className="max-h-\[420px\] overflow-auto border-y border-\[var\(--color-hairline\)\]"/);
  assert.match(rowBlock, /className="min-w-\[760px\] border-t border-\[var\(--color-hairline\)\] bg-\[var\(--color-surface-muted\)\] px-3 py-3"/);
});

test("stock-in supplier and warehouse fields do not overlap in chat width", () => {
  const source = readFileSync(panelPath, "utf8");
  const draftStart = source.indexOf("function EditableStockInDraftCard");
  const rowStart = source.indexOf("function StockInDraftReviewRow", draftStart);

  assert.notEqual(draftStart, -1);
  assert.notEqual(rowStart, -1);

  const draftBlock = source.slice(draftStart, rowStart);

  assert.match(draftBlock, /className="grid gap-2 xl:grid-cols-2"/);
  assert.match(draftBlock, /className="grid min-w-0 gap-1 text-\[12px\] text-\[var\(--color-ink-muted\)\]"/);
  assert.match(draftBlock, /className="h-9 w-full min-w-0 rounded-md border border-\[var\(--color-hairline\)\]/);
  assert.equal(draftBlock.includes("sm:grid-cols-2"), false);
});
