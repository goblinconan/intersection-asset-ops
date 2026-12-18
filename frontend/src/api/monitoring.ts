/** P3 监控与告警接口：监控源、资产映射、状态快照与告警。 */

import { apiGet, apiPatch, apiPost } from "./client";
import type { OptionItem, Page } from "./assetMaster";

export interface MonitorSource {
  id: string;
  code: string;
  name: string;
  source_type: "ZABBIX" | "LIBRENMS" | "SNMP" | "MANUAL";
  endpoint: string | null;
  status: "ACTIVE" | "DISABLED";
  description: string | null;
  mapping_count?: number;
  alert_count?: number;
  snapshot_count?: number;
  created_at: string;
  updated_at: string;
}

export interface AssetMapping {
  id: string;
  asset_id: string;
  asset_no: string | null;
  asset_name: string | null;
  source_id: string;
  source_code: string | null;
  source_name: string | null;
  external_id: string;
  status: "ACTIVE" | "DISABLED";
  description: string | null;
  created_at: string;
}

export interface StatusSnapshot {
  id: string;
  asset_id: string;
  asset_no: string | null;
  asset_name: string | null;
  source_id: string;
  source_name: string | null;
  state: "ONLINE" | "OFFLINE" | "UNKNOWN";
  checked_at: string;
  latency_ms: number | null;
  message: string | null;
  created_at: string;
}

export interface MonitoringSummary {
  sources: number;
  active_sources: number;
  mappings: number;
  snapshots: number;
  open_alerts: number;
  devices: {
    ONLINE: number;
    OFFLINE: number;
    UNKNOWN: number;
    NO_DATA: number;
    total: number;
  };
}

export interface Alert {
  id: string;
  source_id: string;
  source_name: string | null;
  asset_id: string | null;
  asset_no: string | null;
  asset_name: string | null;
  external_id: string;
  title: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | "INFO";
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED" | "CLOSED";
  occurred_at: string;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
  resolved_at: string | null;
  description: string | null;
  work_order_id: string | null;
  work_order_code: string | null;
  incident_id: string | null;
  created_at: string;
}

export interface AlertSummary {
  total: number;
  by_status: Record<string, number>;
  by_severity: Record<string, number>;
  unresolved: number;
}

const MON = "/monitoring";

export const monitoringApi = {
  summary: () => apiGet<MonitoringSummary>(`${MON}/summary`),

  sources: (params?: Record<string, unknown>) =>
    apiGet<Page<MonitorSource>>(`${MON}/sources`, params),
  createSource: (body: Record<string, unknown>) =>
    apiPost<MonitorSource>(`${MON}/sources`, body),
  updateSource: (id: string, body: Record<string, unknown>) =>
    apiPatch<MonitorSource>(`${MON}/sources/${id}`, body),
  sourceOptions: () => apiGet<OptionItem[]>(`${MON}/sources/options`),

  mappings: (params?: Record<string, unknown>) =>
    apiGet<Page<AssetMapping>>(`${MON}/mappings`, params),
  createMapping: (body: Record<string, unknown>) =>
    apiPost<AssetMapping>(`${MON}/mappings`, body),
  updateMapping: (id: string, body: Record<string, unknown>) =>
    apiPatch<AssetMapping>(`${MON}/mappings/${id}`, body),

  snapshots: (params?: Record<string, unknown>) =>
    apiGet<Page<StatusSnapshot>>(`${MON}/snapshots`, params),
  reportSnapshot: (body: Record<string, unknown>) =>
    apiPost<StatusSnapshot>(`${MON}/snapshots`, body),
};

export const alertApi = {
  list: (params?: Record<string, unknown>) => apiGet<Page<Alert>>("/alerts", params),
  summary: () => apiGet<AlertSummary>("/alerts/summary"),
  detail: (id: string) => apiGet<Alert>(`/alerts/${id}`),
  report: (body: Record<string, unknown>) =>
    apiPost<{ created: boolean; alert: Alert }>("/alerts", body),
  acknowledge: (id: string) => apiPost<Alert>(`/alerts/${id}/acknowledge`),
  resolve: (id: string, body?: Record<string, unknown>) =>
    apiPost<Alert>(`/alerts/${id}/resolve`, body),
  toWorkOrder: (id: string, body: Record<string, unknown>) =>
    apiPost<{ alert: Alert; work_order: Record<string, unknown> }>(
      `/alerts/${id}/work-order`,
      body,
    ),
};
