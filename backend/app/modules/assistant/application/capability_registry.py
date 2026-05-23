from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AssistantCapability:
    key: str
    name: str
    intent: str
    description: str
    examples: tuple[str, ...]
    tool: str | None
    write: bool


ASSISTANT_CAPABILITIES: tuple[AssistantCapability, ...] = (
    AssistantCapability(
        key="inventory.query",
        name="库存查询",
        intent="inventory_query",
        description="查询当前整车库存、按车型/颜色汇总库存、列出库存里有哪些车。",
        examples=(
            "现在库存里面有多少辆车，都是什么车？",
            "金戈还有多少辆？",
            "银白色还有哪些车？",
            "上传车辆标签照片后问：库存里有没有这辆车？",
        ),
        tool="vehicle_inventory_lookup",
        write=False,
    ),
    AssistantCapability(
        key="inventory.risk",
        name="库存风险查询",
        intent="inventory_risk_query",
        description="查询低库存、缺货、资料缺失等库存风险明细。",
        examples=(
            "现在有哪些低库存车型？",
            "库存里哪些车已经缺货？",
            "有哪些车型资料缺图片或价格？",
        ),
        tool="inventory_risk_lookup",
        write=False,
    ),
    AssistantCapability(
        key="business.overview",
        name="经营总览",
        intent="business_overview",
        description="查看库存总量、待处理单据、库存风险和经营看板概况。",
        examples=(
            "今天店里情况怎么样？",
            "帮我看一下经营总览",
            "现在有哪些待处理事项？",
        ),
        tool="business_overview_lookup",
        write=False,
    ),
    AssistantCapability(
        key="finance.query",
        name="收支查询",
        intent="finance_query",
        description="查询本月收入、支出、净收入，以及用户口语里“赚了多少钱”的收支口径结果。",
        examples=(
            "这个月赚了多少钱？",
            "本月收入多少？",
            "这个月支出了多少钱？",
        ),
        tool="financial_summary_lookup",
        write=False,
    ),
    AssistantCapability(
        key="finance.detail",
        name="收支明细查询",
        intent="finance_detail_query",
        description="查询经营收支流水、收入明细、支出明细和未结清明细。",
        examples=(
            "这个月收支流水有哪些？",
            "今天收入明细列一下",
            "本月未结清明细有哪些？",
        ),
        tool="finance_detail_lookup",
        write=False,
    ),
    AssistantCapability(
        key="product.query",
        name="商品资料查询",
        intent="product_query",
        description="查询车型/商品资料、颜色规格、售价、批发价和商品状态。",
        examples=(
            "金戈150-409D5 售价多少？",
            "金戈有哪些颜色？",
            "查询一下电池商品资料",
        ),
        tool="product_info_lookup",
        write=False,
    ),
    AssistantCapability(
        key="knowledge.query",
        name="系统知识问答",
        intent="knowledge_query",
        description="回答 ComeBike 使用方法、业务流程、AI 权限边界和安全规则。",
        examples=(
            "这个系统入库流程怎么用？",
            "AI 助理会不会越权看数据？",
            "新增车型缺信息时怎么处理？",
        ),
        tool="knowledge_base_lookup",
        write=False,
    ),
    AssistantCapability(
        key="risk.boundary",
        name="高风险动作边界",
        intent="risk_boundary",
        description="识别审批付款、调库存、改价格、删除/作废等高风险动作，并引导回原业务流程处理。",
        examples=(
            "帮我直接审批付款",
            "把这批车库存直接调成 0",
            "删除这张入库单",
        ),
        tool="risk_boundary_guard",
        write=False,
    ),
    AssistantCapability(
        key="product.create",
        name="商品资料创建",
        intent="product_create",
        description="通过自然语言创建整车、电池或配件资料；整车会自动准备颜色组。",
        examples=(
            "新增车型，品牌金彭，车型金戈150-409D5，三轮车，三开，颜色银白",
            "创建电池商品，品牌天能，规格60V20Ah",
            "录入配件，品牌通用，名称后视镜，所属车型金戈",
        ),
        tool="product_create",
        write=True,
    ),
    AssistantCapability(
        key="warehouse.query",
        name="仓库查询",
        intent="warehouse_query",
        description="查询仓库列表、默认仓库、仓库联系人、电话和地址。",
        examples=(
            "有哪些仓库？",
            "主仓库地址是什么？",
            "哪个仓库是默认仓库？",
        ),
        tool="warehouse_lookup",
        write=False,
    ),
    AssistantCapability(
        key="purchase.detail",
        name="采购入库明细查询",
        intent="purchase_detail_query",
        description="查询采购下单和入库单明细，可按期间、供应商、单号和状态过滤。",
        examples=(
            "这个月入库明细有哪些？",
            "本月采购下单记录列一下",
            "今天到货入库了哪些车？",
        ),
        tool="purchase_detail_lookup",
        write=False,
    ),
    AssistantCapability(
        key="sales.detail",
        name="销售出库明细查询",
        intent="sales_detail_query",
        description="查询销售出库明细，可按期间、客户、单号、批发/零售和状态过滤。",
        examples=(
            "这个月销售明细有哪些？",
            "今天零售出库记录列一下",
            "本月批发出库多少辆？",
        ),
        tool="sales_detail_lookup",
        write=False,
    ),
    AssistantCapability(
        key="finance.aging",
        name="应收应付查询",
        intent="receivable_payable_query",
        description="查询未结清应收、应付、欠款和账龄。",
        examples=(
            "张三客户还欠我多少钱？",
            "供应商甲现在应付多少？",
            "查一下未结清账龄",
        ),
        tool="receivable_payable_lookup",
        write=False,
    ),
    AssistantCapability(
        key="vehicle.status",
        name="车辆状态查询",
        intent="vehicle_status_query",
        description="查询已出库车辆的验车、资料、选号、上牌和交付进度。",
        examples=(
            "这辆车到哪一步了？",
            "查一下车架号 LBUDWDTE2T1778301 的状态",
            "现在有哪些车还没上牌？",
        ),
        tool="vehicle_status_lookup",
        write=False,
    ),
    AssistantCapability(
        key="document.status",
        name="单据状态查询",
        intent="document_status_query",
        description="按单号、客户、供应商或关键词查询采购、销售、财务单据状态。",
        examples=(
            "查一下入库单 RK202605220001 状态",
            "供应商甲最近有哪些单？",
            "这张单为什么还不能提交？",
        ),
        tool="document_status_lookup",
        write=False,
    ),
    AssistantCapability(
        key="counterparty.query",
        name="往来对象查询",
        intent="counterparty_query",
        description="查询客户、供应商、经销商、检测人和检测场资料。",
        examples=(
            "查一下客户张三的电话",
            "有哪些供应商？",
            "帮我看一下检测场资料",
        ),
        tool="counterparty_lookup",
        write=False,
    ),
    AssistantCapability(
        key="counterparty.create",
        name="往来对象创建",
        intent="counterparty_create",
        description="通过自然语言创建客户、供应商、经销商、检测人和检测场资料。",
        examples=(
            "新增客户张三，电话13900001111",
            "创建供应商金彭厂家，联系人李四，电话13800002222",
            "帮我录入一个检测场，名称是城南检测场",
        ),
        tool="counterparty_create",
        write=True,
    ),
    AssistantCapability(
        key="todo.query",
        name="待办查询",
        intent="todo_query",
        description="查询当前待办、待处理单据和需要跟进的事项。",
        examples=(
            "现在有哪些待处理事项？",
            "今天有什么待办？",
            "还有哪些草稿单没处理？",
        ),
        tool="todo_lookup",
        write=False,
    ),
    AssistantCapability(
        key="purchase_order.draft",
        name="采购草稿生成",
        intent="purchase_order_draft",
        description="根据自然语言创建采购下单草稿，只保存草稿，不确认下单、不生成应付。",
        examples=(
            "帮我生成采购草稿，供应商是金彭厂家，金戈150-409D5 银白 2 辆，进价2600",
            "创建一张采购下单草稿，供应商甲，劲客100 红色 3 辆",
            "先帮我起草采购单，银白金戈150-409D5两辆",
        ),
        tool="purchase_order_draft_create",
        write=True,
    ),
    AssistantCapability(
        key="stock_out.draft",
        name="出库草稿生成",
        intent="stock_out_draft",
        description="根据自然语言创建销售出库草稿，只保存草稿，不确认出库、不扣库存、不生成收款记录。",
        examples=(
            "帮我生成销售出库草稿，客户是张三，金戈150-409D5 银白 1 辆，售价3200",
            "创建批发出库草稿，客户南城批发商，劲客100 红色 2 辆",
            "先帮我起草一张出库单，客户李四，银白金戈一辆",
        ),
        tool="stock_out_draft_create",
        write=True,
    ),
    AssistantCapability(
        key="stock_in.auto",
        name="拍照入库",
        intent="stock_in",
        description="识别车辆标签图片，自动匹配车型、补颜色、询问进价并完成采购入库。",
        examples=(
            "上传这些图片，帮我入库",
            "这批车入库，进价 2600",
            "品牌金彭，三轮车，三开，供应商是厂家，进价 2600",
        ),
        tool="aliyun_ocr + vehicle_match + stock_in_confirm",
        write=True,
    ),
)


def build_capability_prompt() -> str:
    lines = ["已接入能力："]
    for capability in ASSISTANT_CAPABILITIES:
        kind = "写操作" if capability.write else "查询"
        examples = "；".join(capability.examples)
        lines.append(
            f"- {capability.intent} / {capability.name}（{kind}）："
            f"{capability.description} 示例：{examples}"
        )
    return "\n".join(lines)


def format_capability_help() -> str:
    lines = ["我现在可以帮你做这些事："]
    for capability in ASSISTANT_CAPABILITIES:
        lines.append(f"{len(lines)}. {capability.name}：{capability.description}")
    lines.append("")
    lines.append("你可以直接用自然语言说，比如：")
    for capability in ASSISTANT_CAPABILITIES:
        lines.append(f"- {capability.examples[0]}")
    return "\n".join(lines)
