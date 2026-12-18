/** P2 网络资源与拓扑接口。 */

import { apiGet, apiPatch, apiPost } from "./client";
import type { OptionItem, Page } from "./assetMaster";

export interface NetworkDomain {
  id: string;
  code: string;
  name: string;
  status: "ACTIVE" | "DISABLED";
  description: string | null;
  pool_count: number;
  vlan_count: number;
}

export interface AddressPool {
  id: string;
  network_domain_id: string;
  network_domain_name: string | null;
  code: string;
  name: string;
  cidr: string;
  prefix_length: number;
  status: "ACTIVE" | "RESERVED" | "DISABLED";
  prefix_count: number;
}

export interface Vlan {
  id: string;
  network_domain_id: string;
  network_domain_name: string | null;
  vlan_id: number;
  name: string;
  status: "AVAILABLE" | "IN_USE" | "RESERVED" | "DISABLED";
  locked: boolean;
  prefix_count: number;
}

export interface PrefixCapacity {
  usable: number;
  assigned: number;
  reserved: number;
  available: number;
  usage_percent: number;
}

export interface Prefix {
  id: string;
  code: string | null;
  pool_id: string;
  pool_code: string | null;
  vlan_id: string | null;
  vlan_tag: number | null;
  site_id: string | null;
  site_name: string | null;
  prefix: string;
  prefix_length: number;
  role: "PRIMARY" | "SUB";
  sequence: number;
  gateway: string | null;
  status: "PLANNED" | "PENDING_NETWORK" | "ACTIVE" | "DISABLED";
  capacity: PrefixCapacity;
}

export interface IpBinding {
  id: string;
  asset_id: string | null;
  asset_name: string | null;
  interface_id: string | null;
  status: "ACTIVE" | "RELEASED";
  bound_at: string;
  released_at: string | null;
  note: string | null;
}

export interface IpAddress {
  id: string;
  prefix_id: string;
  prefix: string | null;
  address: string;
  status: "AVAILABLE" | "RESERVED" | "ASSIGNED" | "RELEASED";
  description: string | null;
  active_binding: IpBinding | null;
  bindings?: IpBinding[];
  history?: { id: string; action: string; occurred_at: string; note: string | null }[];
}

export interface TopologyInterface {
  id: string;
  asset_id: string;
  asset_name: string | null;
  name: string;
  mac: string | null;
  speed_mbps: number | null;
  status: "UP" | "DOWN" | "DISABLED";
}

export interface TopologyLink {
  id: string;
  a_interface_id: string;
  a_interface_name: string | null;
  a_asset_name: string | null;
  b_interface_id: string;
  b_interface_name: string | null;
  b_asset_name: string | null;
  status: "PLANNED" | "UP" | "DOWN" | "DISABLED";
}

export interface TopologyGraph {
  nodes: {
    id: string;
    label: string;
    status: string;
    site_id: string | null;
    interfaces: { id: string; name: string; status: string }[];
  }[];
  edges: {
    id: string;
    source: string;
    target: string;
    source_interface: string;
    target_interface: string;
    status: string;
  }[];
}

const BASE = "/ipam";
const TOPO = "/topology";

export const networkApi = {
  summary: () => apiGet<Record<string, number>>(`${BASE}/summary`),
  domainOptions: () => apiGet<OptionItem[]>(`${BASE}/domains/options`),

  pools: (params?: Record<string, unknown>) => apiGet<Page<AddressPool>>(`${BASE}/pools`, params),
  createPool: (body: Record<string, unknown>) => apiPost<AddressPool>(`${BASE}/pools`, body),
  poolOptions: (params?: Record<string, unknown>) =>
    apiGet<OptionItem[]>(`${BASE}/pools/options`, params),

  vlans: (params?: Record<string, unknown>) => apiGet<Page<Vlan>>(`${BASE}/vlans`, params),
  createVlan: (body: Record<string, unknown>) => apiPost<Vlan>(`${BASE}/vlans`, body),

  prefixes: (params?: Record<string, unknown>) =>
    apiGet<Page<Prefix>>(`${BASE}/prefixes`, params),
  createPrefix: (body: Record<string, unknown>) => apiPost<Prefix>(`${BASE}/prefixes`, body),
  prefixOptions: (params?: Record<string, unknown>) =>
    apiGet<OptionItem[]>(`${BASE}/prefixes/options`, params),

  addresses: (params?: Record<string, unknown>) =>
    apiGet<Page<IpAddress>>(`${BASE}/addresses`, params),
  createAddress: (body: Record<string, unknown>) =>
    apiPost<IpAddress>(`${BASE}/addresses`, body),
  bindAddress: (id: string, body: Record<string, unknown>) =>
    apiPost<IpAddress>(`${BASE}/addresses/${id}/bind`, body),
  releaseAddress: (id: string, body: Record<string, unknown>) =>
    apiPost<IpAddress>(`${BASE}/addresses/${id}/release`, body),

  interfaces: (params?: Record<string, unknown>) =>
    apiGet<Page<TopologyInterface>>(`${TOPO}/interfaces`, params),
  createInterface: (body: Record<string, unknown>) =>
    apiPost<TopologyInterface>(`${TOPO}/interfaces`, body),
  interfaceOptions: (params?: Record<string, unknown>) =>
    apiGet<OptionItem[]>(`${TOPO}/interfaces/options`, params),

  links: (params?: Record<string, unknown>) => apiGet<Page<TopologyLink>>(`${TOPO}/links`, params),
  createLink: (body: Record<string, unknown>) => apiPost<TopologyLink>(`${TOPO}/links`, body),
  updateLink: (id: string, body: Record<string, unknown>) =>
    apiPatch<TopologyLink>(`${TOPO}/links/${id}`, body),
  graph: (params?: Record<string, unknown>) =>
    apiGet<TopologyGraph>(`${TOPO}/graph`, params),
};
