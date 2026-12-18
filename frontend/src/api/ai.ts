/** P5 智能辅助接口：规则引擎建议。 */

import { apiGet, apiPatch, apiPost } from "./client";
import type { Page } from "./assetMaster";

export interface Recommendation {
  id: string;
  rule_code: string;
  dedup_key: string;
  category: "ALERT" | "DEVICE" | "INVENTORY" | "WORK_ORDER";
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  title: string;
  summary: string;
  evidence: Record<string, unknown> | null;
  asset_id: string | null;
  status: "NEW" | "ACKNOWLEDGED" | "DISMISSED" | "RESOLVED";
  handled_by: string | null;
  handled_at: string | null;
  generated_at: string;
  created_at: string;
}

export interface RecommendationSummary {
  total: number;
  new: number;
  by_status: Record<string, number>;
  by_category: Record<string, number>;
  by_severity: Record<string, number>;
}

export interface GenerateResult {
  active: number;
  created: number;
  updated: number;
  resolved: number;
  generated_at: string;
}

const BASE = "/ai/recommendations";

export const aiApi = {
  list: (params?: Record<string, unknown>) => apiGet<Page<Recommendation>>(BASE, params),
  summary: () => apiGet<RecommendationSummary>(`${BASE}/summary`),
  generate: () => apiPost<GenerateResult>(`${BASE}/generate`),
  handle: (id: string, status: "ACKNOWLEDGED" | "DISMISSED") =>
    apiPatch<Recommendation>(`${BASE}/${id}`, { status }),
};
