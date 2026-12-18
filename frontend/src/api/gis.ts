/** P5 GIS 与运行大屏接口。 */

import { apiGet } from "./client";

export interface GisSite {
  id: string;
  code: string;
  name: string;
  status: string;
  longitude: number | null;
  latitude: number | null;
  address: string | null;
  asset_count: number;
  online_count: number;
  offline_count: number;
  unknown_count: number;
  no_data_count: number;
  open_alerts: number;
  open_work_orders: number;
}

export interface GisSummary {
  sites: number;
  mapped_sites: number;
  assets: number;
  online: number;
  offline: number;
  unknown: number;
  no_data: number;
  open_alerts: number;
  open_work_orders: number;
  low_stock_parts: number;
  new_recommendations: number;
}

export interface GisOverview {
  summary: GisSummary;
  sites: GisSite[];
  updated_at: string;
}

export const gisApi = {
  overview: () => apiGet<GisOverview>("/gis/overview"),
};
