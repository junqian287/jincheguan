from pydantic import BaseModel, Field


class StockInVinOcrAssistResult(BaseModel):
    provider: str = "dashscope"
    model: str | None = None
    request_id: str | None = None
    raw_text: str | None = None
    suggested_vin: str | None = None
    normalized_vin: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=100)
    is_duplicate: bool = False
    duplicate_order_no: str | None = None
    can_apply: bool = False
    needs_review: bool = True
    warnings: list[str] = Field(default_factory=list)


class StockInVinOcrResult(BaseModel):
    provider: str = "aliyun_ocr"
    request_id: str | None = None
    raw_vin: str | None = None
    normalized_vin: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=100)
    is_duplicate: bool = False
    duplicate_order_no: str | None = None
    can_apply: bool = False
    needs_review: bool = True
    warnings: list[str] = Field(default_factory=list)
    assistant_result: StockInVinOcrAssistResult | None = None
