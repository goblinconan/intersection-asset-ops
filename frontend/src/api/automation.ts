/** P4 自动化接口：模板与执行申请审批流。 */

import { apiGet, apiPatch, apiPost } from "./client";
import type { OptionItem, Page } from "./assetMaster";

export interface AutomationTemplate {
  id: string;
  code: string;
  name: string;
  action_type: "CONFIG_PUSH" | "SCRIPT" | "PATCH_UPGRADE" | "HEALTH_CHECK";
  risk_level: "LOW" | "MEDIUM" | "HIGH";
  target_scope: string | null;
  content: string | null;
  status: "ACTIVE" | "DISABLED";
  description: string | null;
  execution_count?: number;
  created_at: string;
  updated_at: string;
}

export interface AutomationExecution {
  id: string;
  code: string;
  template_id: string | null;
  template_code: string | null;
  template_name: string | null;
  action_type: string | null;
  risk_level: string | null;
  asset_id: string | null;
  asset_no: string | null;
  asset_name: string | null;
  title: string;
  parameters: Record<string, unknown> | null;
  status:
    | "PENDING_APPROVAL"
    | "APPROVED"
    | "REJECTED"
    | "RUNNING"
    | "SUCCEEDED"
    | "FAILED"
    | "CANCELLED";
  requested_by: string | null;
  approved_by: string | null;
  approved_at: string | null;
  executed_at: string | null;
  finished_at: string | null;
  result: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExecutionSummary {
  total: number;
  by_status: Record<string, number>;
  pending_approval: number;
}

const BASE = "/automation";

export const automationApi = {
  templates: (params?: Record<string, unknown>) =>
    apiGet<Page<AutomationTemplate>>(`${BASE}/templates`, params),
  createTemplate: (body: Record<string, unknown>) =>
    apiPost<AutomationTemplate>(`${BASE}/templates`, body),
  updateTemplate: (id: string, body: Record<string, unknown>) =>
    apiPatch<AutomationTemplate>(`${BASE}/templates/${id}`, body),
  templateOptions: () => apiGet<OptionItem[]>(`${BASE}/templates/options`),

  executions: (params?: Record<string, unknown>) =>
    apiGet<Page<AutomationExecution>>(`${BASE}/executions`, params),
  executionDetail: (id: string) => apiGet<AutomationExecution>(`${BASE}/executions/${id}`),
  createExecution: (body: Record<string, unknown>) =>
    apiPost<AutomationExecution>(`${BASE}/executions`, body),
  executionSummary: () => apiGet<ExecutionSummary>(`${BASE}/executions/summary`),
  approve: (id: string, body?: Record<string, unknown>) =>
    apiPost<AutomationExecution>(`${BASE}/executions/${id}/approve`, body),
  reject: (id: string, body?: Record<string, unknown>) =>
    apiPost<AutomationExecution>(`${BASE}/executions/${id}/reject`, body),
  cancel: (id: string, body?: Record<string, unknown>) =>
    apiPost<AutomationExecution>(`${BASE}/executions/${id}/cancel`, body),
  start: (id: string) => apiPost<AutomationExecution>(`${BASE}/executions/${id}/start`),
  finish: (id: string, body: Record<string, unknown>) =>
    apiPost<AutomationExecution>(`${BASE}/executions/${id}/finish`, body),
};
