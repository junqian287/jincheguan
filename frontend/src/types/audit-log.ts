export interface AuditLog {
  id: string;
  owner_user_id: string;
  actor_user_id: string;
  actor_name: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  resource_no: string | null;
  resource_name: string | null;
  summary: string | null;
  detail: Record<string, unknown> | null;
  created_at: string;
}

export interface AuditLogListResponse {
  total: number;
  items: AuditLog[];
}

export interface AuditLogFilters {
  action: string;
  resource_type: string;
  search: string;
  start_date: string;
  end_date: string;
  skip?: number;
  limit?: number;
}
