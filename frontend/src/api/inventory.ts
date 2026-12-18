/** P4 库存接口：仓库、备件、库存明细与出入库。 */

import { apiGet, apiPatch, apiPost } from "./client";
import type { OptionItem, Page } from "./assetMaster";

export interface Warehouse {
  id: string;
  code: string;
  name: string;
  site_id: string | null;
  site_name: string | null;
  manager: string | null;
  status: "ACTIVE" | "DISABLED";
  description: string | null;
  item_count?: number;
  total_quantity?: number;
  created_at: string;
  updated_at: string;
}

export interface SparePart {
  id: string;
  code: string;
  name: string;
  category: string;
  specification: string | null;
  unit: string;
  min_stock: number;
  total_quantity: number;
  low_stock: boolean;
  status: "ACTIVE" | "DISABLED";
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface StockItem {
  id: string;
  part_id: string;
  part_code: string | null;
  part_name: string | null;
  unit: string | null;
  warehouse_id: string;
  warehouse_code: string | null;
  warehouse_name: string | null;
  quantity: number;
  location: string | null;
  updated_at: string;
}

export interface StockMovement {
  id: string;
  part_id: string;
  part_code: string | null;
  part_name: string | null;
  unit: string | null;
  warehouse_id: string;
  warehouse_name: string | null;
  movement_type: "INBOUND" | "OUTBOUND" | "ADJUST";
  quantity: number;
  before_quantity: number;
  after_quantity: number;
  work_order_id: string | null;
  work_order_code: string | null;
  operator: string | null;
  occurred_at: string;
  remark: string | null;
  created_at: string;
}

export interface InventorySummary {
  parts: number;
  warehouses: number;
  total_quantity: number;
  low_stock: number;
  movements_today: number;
}

const BASE = "/inventory";

export const inventoryApi = {
  summary: () => apiGet<InventorySummary>(`${BASE}/summary`),

  warehouses: (params?: Record<string, unknown>) =>
    apiGet<Page<Warehouse>>(`${BASE}/warehouses`, params),
  createWarehouse: (body: Record<string, unknown>) =>
    apiPost<Warehouse>(`${BASE}/warehouses`, body),
  updateWarehouse: (id: string, body: Record<string, unknown>) =>
    apiPatch<Warehouse>(`${BASE}/warehouses/${id}`, body),
  warehouseOptions: () => apiGet<OptionItem[]>(`${BASE}/warehouses/options`),

  parts: (params?: Record<string, unknown>) => apiGet<Page<SparePart>>(`${BASE}/parts`, params),
  createPart: (body: Record<string, unknown>) => apiPost<SparePart>(`${BASE}/parts`, body),
  updatePart: (id: string, body: Record<string, unknown>) =>
    apiPatch<SparePart>(`${BASE}/parts/${id}`, body),
  partOptions: () => apiGet<OptionItem[]>(`${BASE}/parts/options`),

  stockItems: (params?: Record<string, unknown>) =>
    apiGet<Page<StockItem>>(`${BASE}/stock-items`, params),
  movements: (params?: Record<string, unknown>) =>
    apiGet<Page<StockMovement>>(`${BASE}/movements`, params),

  inbound: (body: Record<string, unknown>) =>
    apiPost<StockMovement>(`${BASE}/stock/inbound`, body),
  outbound: (body: Record<string, unknown>) =>
    apiPost<StockMovement>(`${BASE}/stock/outbound`, body),
  adjust: (body: Record<string, unknown>) =>
    apiPost<StockMovement>(`${BASE}/stock/adjust`, body),
};
