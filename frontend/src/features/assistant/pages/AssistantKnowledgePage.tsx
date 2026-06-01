"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowLeft, RefreshCw, Trash2 } from "lucide-react";
import { toast } from "sonner";
import {
  deleteAssistantKnowledge,
  listAssistantKnowledge,
  upsertAssistantKnowledge,
} from "@/features/assistant/api/assistant";
import { setAssistantPageContextOverride } from "@/features/assistant/lib/pageContext";
import type { AssistantKnowledgeArticle } from "@/features/assistant/types/assistant";

export function AssistantKnowledgePage() {
  const [articles, setArticles] = useState<AssistantKnowledgeArticle[]>([]);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [selectedArticleKey, setSelectedArticleKey] = useState<string | null>(null);

  async function loadArticles() {
    setLoading(true);
    try {
      const response = await listAssistantKnowledge();
      setArticles(response.items);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "AI 知识库加载失败");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadArticles();
  }, []);

  const selectedArticle = useMemo(
    () => articles.find((item) => item.key === selectedArticleKey) ?? null,
    [articles, selectedArticleKey]
  );

  useEffect(() => {
    if (selectedArticleKey && !selectedArticle) {
      setSelectedArticleKey(null);
    }
  }, [selectedArticle, selectedArticleKey]);

  useEffect(() => {
    return setAssistantPageContextOverride({
      resource_type: "knowledge_article",
      resource_id: selectedArticle?.key ?? null,
      filters: {
        knowledge_key: selectedArticle?.key ?? null,
        title: selectedArticle?.title ?? null,
        source: selectedArticle?.source ?? "全部",
        tags: selectedArticle?.tags ?? [],
      },
    });
  }, [selectedArticle]);

  async function saveArticle() {
    if (!title.trim() || !content.trim()) {
      toast.error("请填写标题和内容");
      return;
    }
    setSaving(true);
    try {
      await upsertAssistantKnowledge({
        title: title.trim(),
        content: content.trim(),
        tags: parseTags(tagsText),
      });
      setTitle("");
      setContent("");
      setTagsText("");
      await loadArticles();
      toast.success("已保存 AI 知识");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "AI 知识库保存失败");
    } finally {
      setSaving(false);
    }
  }

  async function deleteArticle(key: string) {
    try {
      await deleteAssistantKnowledge(key);
      setSelectedArticleKey((current) => (current === key ? null : current));
      await loadArticles();
      toast.success("已删除 AI 知识");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "AI 知识库删除失败");
    }
  }

  const customCount = useMemo(() => articles.filter((item) => item.source === "custom").length, [articles]);

  return (
    <div className="flex h-full min-h-0 flex-col bg-white">
      <header className="flex h-16 shrink-0 items-center justify-between border-b border-[var(--color-hairline)] px-6">
        <div className="flex min-w-0 items-center gap-3">
          <Link href="/assistant" className="btn-ghost h-9 w-9 p-0" aria-label="返回 AI 助理">
            <ArrowLeft size={17} />
          </Link>
          <div className="min-w-0">
            <h1 className="truncate text-[16px] font-semibold text-[var(--color-ink)]">AI 知识库</h1>
            <p className="truncate text-[12px] text-[var(--color-ink-subtle)]">
              {articles.length} 条知识，{customCount} 条门店自定义
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => void loadArticles()}
          disabled={loading}
          className="btn-secondary h-9 gap-2 px-3 text-[13px]"
        >
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} />
          刷新
        </button>
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-[360px_minmax(0,1fr)] gap-6 overflow-auto px-6 py-5 max-lg:grid-cols-1">
        <section className="space-y-3">
          <div>
            <label className="mb-1 block text-[12px] font-medium text-[var(--color-ink-muted)]">标题</label>
            <input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              className="h-10 w-full rounded-lg border border-[var(--color-hairline-strong)] px-3 text-[13px] outline-none focus:border-[var(--color-ink)]"
              placeholder="例如：门店到货 SOP"
            />
          </div>
          <div>
            <label className="mb-1 block text-[12px] font-medium text-[var(--color-ink-muted)]">标签</label>
            <input
              value={tagsText}
              onChange={(event) => setTagsText(event.target.value)}
              className="h-10 w-full rounded-lg border border-[var(--color-hairline-strong)] px-3 text-[13px] outline-none focus:border-[var(--color-ink)]"
              placeholder="用逗号分隔"
            />
          </div>
          <div>
            <label className="mb-1 block text-[12px] font-medium text-[var(--color-ink-muted)]">内容</label>
            <textarea
              value={content}
              onChange={(event) => setContent(event.target.value)}
              rows={10}
              className="w-full resize-none rounded-lg border border-[var(--color-hairline-strong)] px-3 py-2 text-[13px] leading-6 outline-none focus:border-[var(--color-ink)]"
              placeholder="写清楚这条规则或流程，AI 会在对应租户内检索使用。"
            />
          </div>
          <button
            type="button"
            onClick={() => void saveArticle()}
            disabled={saving}
            className="btn-primary h-10 w-full text-[13px]"
          >
            {saving ? "保存中" : "保存知识"}
          </button>
        </section>

        <section className="min-w-0">
          {articles.length === 0 ? (
            <div className="rounded-xl border border-[var(--color-hairline)] px-5 py-10 text-center text-[14px] text-[var(--color-ink-muted)]">
              {loading ? "正在加载" : "暂时没有知识条目"}
            </div>
          ) : (
            <div className="divide-y divide-[var(--color-hairline)] overflow-hidden rounded-xl border border-[var(--color-hairline)]">
              {articles.map((item) => (
                <article
                  key={`${item.source}:${item.key}`}
                  tabIndex={0}
                  data-selected={item.key === selectedArticleKey}
                  onClick={() => setSelectedArticleKey(item.key)}
                  onFocus={() => setSelectedArticleKey(item.key)}
                  className={`cursor-pointer px-5 py-4 outline-none transition ${
                    item.key === selectedArticleKey
                      ? "bg-[var(--color-surface-muted)]"
                      : "hover:bg-[var(--color-surface-muted)] focus:bg-[var(--color-surface-muted)]"
                  }`}
                >
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-[14px] font-semibold text-[var(--color-ink)]">{item.title}</h2>
                        <span className="rounded-full bg-[var(--color-surface-muted)] px-2 py-0.5 text-[11px] text-[var(--color-ink-muted)]">
                          {item.source === "custom" ? "自定义" : "内置"}
                        </span>
                      </div>
                      {item.tags.length ? (
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {item.tags.map((tag) => (
                            <span key={tag} className="rounded-full border border-[var(--color-hairline)] px-2 py-0.5 text-[11px] text-[var(--color-ink-muted)]">
                              {tag}
                            </span>
                          ))}
                        </div>
                      ) : null}
                    </div>
                    {item.source === "custom" ? (
                      <button
                        type="button"
                        onClick={(event) => {
                          event.stopPropagation();
                          void deleteArticle(item.key);
                        }}
                        className="btn-ghost h-8 w-8 p-0 text-red-600"
                        aria-label={`删除 ${item.title}`}
                      >
                        <Trash2 size={15} />
                      </button>
                    ) : null}
                  </div>
                  <p className="mt-3 whitespace-pre-wrap text-[13px] leading-6 text-[var(--color-ink-muted)]">{item.content}</p>
                </article>
              ))}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

function parseTags(value: string) {
  return value
    .split(/[,，、\s]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}
