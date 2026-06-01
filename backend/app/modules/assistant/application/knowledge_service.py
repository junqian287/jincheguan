from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.assistant.application.capability_registry import ASSISTANT_CAPABILITIES
from app.modules.assistant.application.memory_service import AssistantMemoryService
from app.modules.identity.domain.user import User


ASSISTANT_KNOWLEDGE_BASE_VERSION = "knowledge-2026-05-23-1"
CUSTOM_KNOWLEDGE_MEMORY_TYPE = "knowledge_article"


@dataclass(frozen=True)
class AssistantKnowledgeArticle:
    key: str
    title: str
    content: str
    tags: tuple[str, ...]
    source: str
    priority: int = 0


class AssistantKnowledgeService:
    def __init__(self, db: AsyncSession, current_user: User) -> None:
        self.db = db
        self.current_user = current_user
        self.memory = AssistantMemoryService(db, current_user)

    async def answer(self, *, query: str) -> str:
        normalized_query = query.strip()
        hits = await self.search(normalized_query, limit=3)
        if not hits:
            return _default_knowledge_answer()

        lines: list[str] = []
        for hit in hits:
            lines.append(hit.content)
        return "\n\n".join(_dedupe_text(lines))

    async def answer_article_list(self, *, source: str = "全部", limit: int = 20) -> str:
        articles = await self.list_articles()
        normalized_source = source if source in {"全部", "内置", "自定义"} else "全部"
        if normalized_source == "内置":
            articles = [item for item in articles if item.source == "builtin"]
        elif normalized_source == "自定义":
            articles = [item for item in articles if item.source == "custom"]

        if not articles:
            if normalized_source == "自定义":
                return "当前还没有自定义 AI 知识。"
            return "当前还没有可查看的 AI 知识。"

        source_label = "AI 知识" if normalized_source == "全部" else f"{normalized_source} AI 知识"
        lines = [f"当前共有 {len(articles)} 条{source_label}。"]
        for index, item in enumerate(articles[:limit], start=1):
            source_text = "自定义" if item.source == "custom" else "内置"
            tags = "、".join(item.tags) if item.tags else "未设置标签"
            lines.append(f"{index}. {item.title}（{source_text}，key：{item.key}，标签：{tags}）")
        if len(articles) > limit:
            lines.append(f"还有 {len(articles) - limit} 条未显示，可以告诉我标题或关键词继续查。")
        return "\n".join(lines)

    async def search(self, query: str, *, limit: int = 3) -> list[AssistantKnowledgeArticle]:
        articles = [*_builtin_articles(), *await self._load_custom_articles()]
        if not query.strip():
            return sorted(articles, key=lambda item: item.priority, reverse=True)[:limit]

        scored = [
            (_score_article(query, article), article)
            for article in articles
        ]
        scored = [(score, article) for score, article in scored if score > 0]
        scored.sort(key=lambda item: (item[0], item[1].priority), reverse=True)
        return [article for _, article in scored[:limit]]

    async def list_articles(self) -> list[AssistantKnowledgeArticle]:
        return sorted(
            [*_builtin_articles(), *await self._load_custom_articles()],
            key=lambda item: (item.source == "custom", item.priority, item.key),
            reverse=True,
        )

    async def upsert_custom_article(
        self,
        *,
        key: str,
        title: str,
        content: str,
        tags: list[str],
    ) -> AssistantKnowledgeArticle:
        normalized_key = _normalize_article_key(key or title)
        article = AssistantKnowledgeArticle(
            key=normalized_key,
            title=title.strip()[:120],
            content=content.strip()[:4000],
            tags=tuple(_normalize_tags(tags)),
            source="custom",
            priority=100,
        )
        await self.memory.upsert_memory(
            memory_type=CUSTOM_KNOWLEDGE_MEMORY_TYPE,
            memory_key=article.key,
            value={
                "title": article.title,
                "content": article.content,
                "tags": list(article.tags),
            },
            source="custom",
        )
        await self.db.flush()
        return article

    async def delete_custom_article(self, *, key: str) -> bool:
        return await self.memory.delete_memory(
            memory_type=CUSTOM_KNOWLEDGE_MEMORY_TYPE,
            memory_key=_normalize_article_key(key),
        )

    async def _load_custom_articles(self) -> list[AssistantKnowledgeArticle]:
        rows = await self.memory.list_memories(CUSTOM_KNOWLEDGE_MEMORY_TYPE, limit=200)
        articles: list[AssistantKnowledgeArticle] = []
        for key, value in rows.items():
            title = str(value.get("title") or key).strip()
            content = str(value.get("content") or "").strip()
            if not content:
                continue
            raw_tags = value.get("tags")
            tags = tuple(str(item).strip() for item in raw_tags if str(item).strip()) if isinstance(raw_tags, list) else ()
            articles.append(
                AssistantKnowledgeArticle(
                    key=key,
                    title=title[:120],
                    content=content[:4000],
                    tags=tags,
                    source="custom",
                    priority=100,
                )
            )
        return articles


def _builtin_articles() -> list[AssistantKnowledgeArticle]:
    capability_text = "；".join(
        f"{item.name}：{item.description}"
        for item in ASSISTANT_CAPABILITIES
    )
    return [
        AssistantKnowledgeArticle(
            key="ai-architecture",
            title="AI Agent 架构边界",
            content=(
                "金车管的 AI 助理是 ERP 的受控操作层，不是直接连数据库的聊天机器人。"
                "主 Agent 负责理解意图、拆解任务和选择工具；Tool Gateway 负责参数校验、权限校验、风险等级和审计；"
                "真实业务动作必须通过 ERP 后端服务完成。用户没有权限看的数据，AI 也不能看；用户没有权限做的动作，AI 也不能做。"
            ),
            tags=("AI", "Agent", "权限", "架构", "审计", "租户"),
            source="builtin",
            priority=90,
        ),
        AssistantKnowledgeArticle(
            key="stock-in-photo-flow",
            title="拍照入库流程",
            content=(
                "拍照入库的流程是：在 AI 助理里上传车辆标签图片并说“入库”，系统识别车架号、车型和颜色，"
                "匹配已有车型和颜色后调用采购入库服务完成入库。仓库默认用主仓库，供应商默认沿用该车型历史入库供应商；"
                "如果消息里指定仓库或供应商，则按用户说明处理。缺车型、颜色或进价时，AI 会缺什么问什么。"
            ),
            tags=("入库", "OCR", "车架号", "车型", "颜色", "进价", "供应商", "仓库"),
            source="builtin",
            priority=95,
        ),
        AssistantKnowledgeArticle(
            key="product-create-flow",
            title="商品资料创建规则",
            content=(
                "新增整车商品至少需要品牌、车型名称、车辆大类和颜色；三轮车还需要车型分类。"
                "AI 创建整车时会自动准备颜色组，并把缺失颜色补到商品颜色里。价格不是创建车型的强制项，后续可以在商品资料里维护。"
            ),
            tags=("商品", "车型", "颜色", "价格", "三轮车", "两轮车"),
            source="builtin",
            priority=85,
        ),
        AssistantKnowledgeArticle(
            key="business-query-scope",
            title="经营查询能力范围",
            content=(
                "AI 可以查询库存、库存风险、经营总览、本月收入支出、经营收支流水、采购入库明细、销售出库明细、"
                "采购退货换货明细、销售退货换货明细、应收应付、商品资料、仓库、往来对象、单据状态、车辆交付状态、后台用户权限、审计日志和经营参数。"
                "也可以查询文件上传格式、大小限制和当前账号是否有对应上传权限。"
                "涉及真实数据时，AI 会调用受控工具查询当前 ERP 数据，不会凭空猜测。"
            ),
            tags=("库存", "库存风险", "经营", "财务", "收支明细", "采购明细", "销售明细", "退货", "换货", "应收", "应付", "单据", "车辆状态", "权限", "审计", "经营参数", "文件"),
            source="builtin",
            priority=80,
        ),
        AssistantKnowledgeArticle(
            key="file-upload-scope",
            title="文件上传能力范围",
            content=(
                "系统支持上传车辆图片、头像、财务附件和往来对象附件。车辆图片只支持 jpg、png、webp；"
                "财务附件和往来对象附件支持 pdf、Word、Excel、txt、csv 以及 jpg、png、webp。"
                "AI 可以查询上传格式、大小限制和当前账号上传权限。"
                "AI 聊天入口当前只把上传图片用于车辆标签识别和拍照入库；还没有接入文件列表查询、任意文件解析或替用户整理附件的能力。"
            ),
            tags=("文件", "上传", "附件", "图片", "财务附件", "往来对象附件", "车辆图片", "PDF", "Excel", "Word"),
            source="builtin",
            priority=82,
        ),
        AssistantKnowledgeArticle(
            key="risk-boundary",
            title="高风险动作边界",
            content=(
                "高风险动作不能由 AI 绕过业务流程直接执行，例如审批付款、修改价格、调整库存、删除关键业务数据、修改客户信用额度。"
                "这类动作必须走原页面确认、审批流或人工复核，并保留审计记录。"
            ),
            tags=("高风险", "审批", "付款", "价格", "库存", "删除", "确认"),
            source="builtin",
            priority=100,
        ),
    ]


def _score_article(query: str, article: AssistantKnowledgeArticle) -> int:
    terms = _tokenize(query)
    if not terms:
        return 0
    haystack = f"{article.title} {' '.join(article.tags)} {article.content}".casefold()
    score = 0
    for term in terms:
        if term in haystack:
            score += 3 if term in article.tags else 1
    return score + article.priority // 20 if score else 0


def _tokenize(value: str) -> list[str]:
    normalized = value.casefold()
    tokens = [item for item in re.split(r"[\s，,。；;、/？?：:（）()]+", normalized) if item]
    keywords = re.findall(
        r"(入库|出库|采购|销售|退货|换货|库存|库存风险|低库存|缺货|财务|收支|流水|明细|利润|应收|应付|单据|车型|商品|颜色|车架号|"
        r"文件|上传|附件|图片|PDF|Excel|Word|权限|审计|日志|经营参数|支付方式|收支分类|OCR|权限|越权|租户|隔离|审批|付款|价格|删除|确认|高风险|流程|怎么用|规则|AI|Agent)",
        value,
        flags=re.IGNORECASE,
    )
    return _dedupe_text([*tokens, *keywords])


def _normalize_article_key(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9_\-\u4e00-\u9fff]+", "-", value.strip())
    normalized = normalized.strip("-")[:80]
    return normalized or "knowledge"


def _normalize_tags(tags: list[str]) -> list[str]:
    result: list[str] = []
    for tag in tags:
        value = str(tag).strip(" ，,。；;、")
        if value and len(value) <= 30:
            result.append(value)
    return _dedupe_text(result)[:20]


def _dedupe_text(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def _default_knowledge_answer() -> str:
    return (
        "我还没有检索到对应的系统知识。你可以换个说法问流程、权限、库存、财务、入库或商品资料；"
        "如果这是门店自己的规则，可以把它维护进 AI 知识库，之后我就能按租户单独使用。"
    )
