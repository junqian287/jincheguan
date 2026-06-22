export type BrandStatus = "启用" | "停用";
export type BrandStatusFilter = BrandStatus | "全部";

export interface Brand {
  id: string;
  name: string;
  status: BrandStatus;
  created_at: string;
  updated_at: string;
}

export interface BrandCreatePayload {
  name: string;
}

export interface BrandUpdatePayload {
  name?: string;
  status?: BrandStatus;
}
