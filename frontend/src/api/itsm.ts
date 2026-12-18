/** P3 工单接口：建档、更新、状态流转与统计。 */

import { apiGet, apiPatch, apiPost } from "./client";
import type { Page } from "./assetMaster";

export interface Incident {
  id: string;
  alert_id: string | null;
  work_order_id: string | null;
  title: string;
  root_cause: string | null;
  impact: string | null;
  status: "OPEN" | "INVESTIGATING" | "RESOLVED" | "CLOSED";
  created_at: string;
}

export interface WorkOrder {
  id: string;
  code: string;
  asset_id: string | null;
  asset_no: string | null;
  asset_name: string | null;
  alert_id: string | null;
  alert_title: string | null;
  work_order_type: "FAULT" | "MAINTENANCE" | "SERVICE_REQUEST" | "INSPECTION";
  title: string;
  description: string | null;
  priority: "LOW" | "MEDIUM" | "HIGH" | "URGENT";
  status: "OPEN" | "ASSIGNED" | "IN_PROGRESS" | "PENDING_VERIFY" | "CLOSED" | "CANCELLED";
  assignee: string | null;
  reporter: string | null;
  due_at: string | null;
  closed_at: string | null;
  resolution: string | null;
  created_at: string;
  updated_at: string;
  incidents?: Incident[];
}

export interface WorkOrderSummary {
  total: number;
  by_status: Record<string, number>;
  by_priority: Record<string, number>;
  overdue: number;
}

const BASE = "/work-orders";

export const itsmApi = {
  list: (params?: Record<string, unknown>) => apiGet<Page<WorkOrder>>(BASE, params),
  summary: () => apiGet<WorkOrderSummary>(`${BASE}/summary`),
  detail: (id: string) => apiGet<WorkOrder>(`${BASE}/${id}`),
  create: (body: Record<string, unknown>) => apiPost<WorkOrder>(BASE, body),
  update: (id: string, body: Record<string, unknown>) =>
    apiPatch<WorkOrder>(`${BASE}/${id}`, body),
  transition: (id: string, body: Record<string, unknown>) =>
    apiPost<WorkOrder>(`${BASE}/${id}/transitions`, body),
};
