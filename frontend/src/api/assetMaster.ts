/** 资产主数据接口：组织、区域、路口、机房、机柜、分类、型号与资产台账。 */

import { apiGet, apiPatch, apiPost } from "./client";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface OptionItem {
  id: string;
  code?: string | null;
  name?: string | null;
  level?: number;
  vendor?: string;
  model?: string;
  asset_no?: string;
  status?: string;
  category_id?: string | null;
  cidr?: string;
  prefix?: string;
  role?: string;
  vlan_id?: number;
  network_domain_id?: string;
  asset_id?: string;
}

export interface Organization {
  id: string;
  code: string;
  name: string;
  parent_id: string | null;
  org_type: "GOV" | "COMPANY" | "DEPARTMENT";
  status: "ACTIVE" | "DISABLED";
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface Region {
  id: string;
  code: string;
  name: string;
  parent_id: string | null;
  level: number;
  organization_id: string | null;
  organization_name: string | null;
  status: "ACTIVE" | "DISABLED";
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface Rack {
  id: string;
  room_id: string;
  rack_code: string;
  name: string | null;
  u_height: number;
  status: "ACTIVE" | "DISABLED";
  description: string | null;
}

export interface Room {
  id: string;
  site_id: string;
  room_code: string;
  name: string | null;
  floor: string | null;
  status: "ACTIVE" | "DISABLED";
  description: string | null;
  racks?: Rack[];
}

export interface Site {
  id: string;
  code: string;
  name: string;
  region_id: string | null;
  region_name: string | null;
  organization_id: string | null;
  organization_name: string | null;
  address: string | null;
  longitude: number | null;
  latitude: number | null;
  status: "PLANNING" | "ACTIVE" | "SUSPENDED" | "DISABLED";
  description: string | null;
  room_count: number;
  asset_count: number;
  created_at: string;
  updated_at: string;
}

export interface SiteDetail extends Site {
  rooms: Room[];
  asset_summary: { total: number; by_status: Record<string, number> };
}

export interface AssetCategory {
  id: string;
  code: string;
  name: string;
  parent_id: string | null;
  description: string | null;
  asset_count: number;
  model_count: number;
}

export interface DeviceModel {
  id: string;
  vendor: string;
  model: string;
  category_id: string | null;
  category_name: string | null;
  description: string | null;
  asset_count: number;
}

export type AssetStatus =
  | "DRAFT"
  | "REGISTERED"
  | "IN_STOCK"
  | "ASSIGNED"
  | "INSTALLING"
  | "ACTIVE"
  | "MAINTENANCE"
  | "RETIRED"
  | "DISPOSED";

export interface LifecycleEvent {
  id: string;
  event_type: string;
  from_status: string | null;
  to_status: string | null;
  operator: string | null;
  reason: string | null;
  occurred_at: string;
}

export interface Assignment {
  id: string;
  org_id: string | null;
  org_name: string | null;
  custodian: string | null;
  status: "ACTIVE" | "RETURNED";
  assigned_at: string;
  returned_at: string | null;
  note: string | null;
}

export interface Asset {
  id: string;
  asset_no: string;
  name: string;
  serial_no: string | null;
  category_id: string | null;
  category_name: string | null;
  model_id: string | null;
  model_label: string | null;
  site_id: string | null;
  site_name: string | null;
  room_id: string | null;
  room_name: string | null;
  rack_id: string | null;
  rack_name: string | null;
  organization_id: string | null;
  organization_name: string | null;
  status: AssetStatus;
  purchased_at: string | null;
  warranty_end: string | null;
  installed_at: string | null;
  description: string | null;
  custodian: string | null;
}

export interface AssetDetail extends Asset {
  allowed_transitions: AssetStatus[];
  events: LifecycleEvent[];
  assignments: Assignment[];
}

export const ASSET_STATUS_LABELS: Record<AssetStatus, string> = {
  DRAFT: "草稿",
  REGISTERED: "已登记",
  IN_STOCK: "在库",
  ASSIGNED: "已领用",
  INSTALLING: "安装中",
  ACTIVE: "在用",
  MAINTENANCE: "维护中",
  RETIRED: "已退役",
  DISPOSED: "已处置",
};

const BASE = "/assets";
const ORG_BASE = "/orgs";
const SITE_BASE = "/sites";
const MODEL_BASE = "/models";

export const assetMasterApi = {
  // ===== 组织与区域 =====
  listOrganizations: (params?: Record<string, unknown>) =>
    apiGet<Page<Organization>>(`${ORG_BASE}/organizations`, params),
  createOrganization: (body: Record<string, unknown>) =>
    apiPost<Organization>(`${ORG_BASE}/organizations`, body),
  updateOrganization: (id: string, body: Record<string, unknown>) =>
    apiPatch<Organization>(`${ORG_BASE}/organizations/${id}`, body),
  listRegions: (params?: Record<string, unknown>) =>
    apiGet<Page<Region>>(`${ORG_BASE}/regions`, params),
  createRegion: (body: Record<string, unknown>) => apiPost<Region>(`${ORG_BASE}/regions`, body),
  updateRegion: (id: string, body: Record<string, unknown>) =>
    apiPatch<Region>(`${ORG_BASE}/regions/${id}`, body),
  orgOptions: () =>
    apiGet<{ organizations: OptionItem[]; regions: OptionItem[] }>(`${ORG_BASE}/options`),

  // ===== 路口与位置 =====
  listSites: (params?: Record<string, unknown>) => apiGet<Page<Site>>(SITE_BASE, params),
  getSite: (id: string) => apiGet<SiteDetail>(`${SITE_BASE}/${id}`),
  createSite: (body: Record<string, unknown>) => apiPost<SiteDetail>(SITE_BASE, body),
  updateSite: (id: string, body: Record<string, unknown>) =>
    apiPatch<SiteDetail>(`${SITE_BASE}/${id}`, body),
  siteOptions: () => apiGet<OptionItem[]>(`${SITE_BASE}/options`),
  createRoom: (siteId: string, body: Record<string, unknown>) =>
    apiPost<Room>(`${SITE_BASE}/${siteId}/rooms`, body),
  updateRoom: (siteId: string, roomId: string, body: Record<string, unknown>) =>
    apiPatch<Room>(`${SITE_BASE}/${siteId}/rooms/${roomId}`, body),
  createRack: (siteId: string, roomId: string, body: Record<string, unknown>) =>
    apiPost<Rack>(`${SITE_BASE}/${siteId}/rooms/${roomId}/racks`, body),
  updateRack: (siteId: string, roomId: string, rackId: string, body: Record<string, unknown>) =>
    apiPatch<Rack>(`${SITE_BASE}/${siteId}/rooms/${roomId}/racks/${rackId}`, body),

  // ===== 分类与型号 =====
  listCategories: (params?: Record<string, unknown>) =>
    apiGet<Page<AssetCategory>>(`${MODEL_BASE}/categories`, params),
  createCategory: (body: Record<string, unknown>) =>
    apiPost<AssetCategory>(`${MODEL_BASE}/categories`, body),
  updateCategory: (id: string, body: Record<string, unknown>) =>
    apiPatch<AssetCategory>(`${MODEL_BASE}/categories/${id}`, body),
  listModels: (params?: Record<string, unknown>) =>
    apiGet<Page<DeviceModel>>(MODEL_BASE, params),
  createModel: (body: Record<string, unknown>) => apiPost<DeviceModel>(MODEL_BASE, body),
  updateModel: (id: string, body: Record<string, unknown>) =>
    apiPatch<DeviceModel>(`${MODEL_BASE}/${id}`, body),
  modelOptions: () =>
    apiGet<{ categories: OptionItem[]; models: OptionItem[] }>(`${MODEL_BASE}/options`),

  // ===== 资产台账 =====
  listAssets: (params?: Record<string, unknown>) => apiGet<Page<Asset>>(BASE, params),
  getAsset: (id: string) => apiGet<AssetDetail>(`${BASE}/${id}`),
  createAsset: (body: Record<string, unknown>) => apiPost<AssetDetail>(BASE, body),
  updateAsset: (id: string, body: Record<string, unknown>) =>
    apiPatch<AssetDetail>(`${BASE}/${id}`, body),
  transitionAsset: (id: string, body: { to_status: AssetStatus; reason: string }) =>
    apiPost<AssetDetail>(`${BASE}/${id}/transitions`, body),
  assignAsset: (id: string, body: Record<string, unknown>) =>
    apiPost<AssetDetail>(`${BASE}/${id}/assign`, body),
  returnAsset: (id: string, body: Record<string, unknown>) =>
    apiPost<AssetDetail>(`${BASE}/${id}/return`, body),
  assetOptions: (params?: Record<string, unknown>) =>
    apiGet<OptionItem[]>(`${BASE}/options`, params),
  assetSummary: () =>
    apiGet<{ total: number; by_status: Record<string, number> }>(`${BASE}/summary`),
};
