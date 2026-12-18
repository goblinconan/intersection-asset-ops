/** 运行大屏（P5）：站点坐标点位、设备在线分布与运维压力总览。 */

import { Button, Card, Empty, Space, Tag } from "antd";

import { gisApi, type GisSite } from "../api/gis";
import { useQuery } from "../api/useQuery";
import { formatDateTime } from "../utils/format";

const WIDTH = 1000;
const HEIGHT = 480;
const PAD = 60;

interface Point {
  site: GisSite;
  x: number;
  y: number;
  radius: number;
  color: string;
}

function project(sites: GisSite[]): Point[] {
  const mapped = sites.filter(
    (site) => site.longitude !== null && site.latitude !== null,
  ) as (GisSite & { longitude: number; latitude: number })[];
  if (mapped.length === 0) return [];
  const lons = mapped.map((site) => site.longitude);
  const lats = mapped.map((site) => site.latitude);
  const [minLon, maxLon] = [Math.min(...lons), Math.max(...lons)];
  const [minLat, maxLat] = [Math.min(...lats), Math.max(...lats)];
  const spanLon = Math.max(maxLon - minLon, 0.0001);
  const spanLat = Math.max(maxLat - minLat, 0.0001);
  return mapped.map((site) => {
    const x = PAD + ((site.longitude - minLon) / spanLon) * (WIDTH - PAD * 2);
    const y = HEIGHT - PAD - ((site.latitude - minLat) / spanLat) * (HEIGHT - PAD * 2);
    const color =
      site.offline_count > 0 ? "#ff4d4f" : site.open_alerts > 0 ? "#faad14" : "#52c41a";
    return {
      site,
      x: mapped.length === 1 ? WIDTH / 2 : x,
      y: mapped.length === 1 ? HEIGHT / 2 : y,
      radius: 6 + Math.min(site.asset_count, 30) / 3,
      color,
    };
  });
}

export default function ScreenPage() {
  const overview = useQuery(() => gisApi.overview(), []);
  const summary = overview.data?.summary;
  const sites = overview.data?.sites ?? [];
  const points = project(sites);
  const unmapped = sites.length - points.length;

  const metricItems = [
    { label: "站点", value: summary?.sites ?? 0, color: "#e6f4ff" },
    { label: "资产", value: summary?.assets ?? 0, color: "#e6f4ff" },
    { label: "在线", value: summary?.online ?? 0, color: "#52c41a" },
    { label: "离线", value: summary?.offline ?? 0, color: "#ff4d4f" },
    { label: "未处理告警", value: summary?.open_alerts ?? 0, color: "#faad14" },
    { label: "未闭环工单", value: summary?.open_work_orders ?? 0, color: "#69b1ff" },
    { label: "缺货备件", value: summary?.low_stock_parts ?? 0, color: "#ff7a45" },
    { label: "待处理建议", value: summary?.new_recommendations ?? 0, color: "#b37feb" },
  ];

  const offlineSites = sites
    .filter((site) => site.offline_count > 0)
    .sort((a, b) => b.offline_count - a.offline_count)
    .slice(0, 6);

  const pressureSites = [...sites]
    .sort((a, b) => b.open_alerts + b.open_work_orders - (a.open_alerts + a.open_work_orders))
    .filter((site) => site.open_alerts + site.open_work_orders > 0)
    .slice(0, 6);

  return (
    <Space direction="vertical" size="middle" style={{ width: "100%" }}>
      <Card
        styles={{
          body: {
            background: "linear-gradient(135deg, #0b1f33 0%, #12395c 60%, #1b4b74 100%)",
            borderRadius: 8,
          },
        }}
      >
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 18,
          }}
        >
          <div style={{ color: "#fff", fontSize: 22, fontWeight: 600, letterSpacing: 1 }}>
            路口综合运维运行大屏
          </div>
          <Space>
            <span style={{ color: "#8fb8d8", fontSize: 12 }}>
              更新于 {formatDateTime(overview.data?.updated_at)}
            </span>
            <Button size="small" onClick={() => overview.reload()}>
              刷新
            </Button>
          </Space>
        </div>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(8, minmax(0, 1fr))",
            gap: 12,
          }}
        >
          {metricItems.map((item) => (
            <div
              key={item.label}
              style={{
                background: "rgba(255,255,255,0.06)",
                border: "1px solid rgba(143,184,216,0.25)",
                borderRadius: 6,
                padding: "12px 14px",
              }}
            >
              <div style={{ color: "#8fb8d8", fontSize: 12 }}>{item.label}</div>
              <div style={{ color: item.color, fontSize: 26, fontWeight: 600, lineHeight: 1.4 }}>
                {item.value}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card title="站点分布（坐标点位示意）" extra={<span>未标注坐标 {unmapped} 个</span>}>
        {points.length === 0 ? (
          <Empty description="暂无带坐标的站点，请在路口/站点档案中补充经纬度" />
        ) : (
          <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} style={{ width: "100%", height: "auto" }}>
            <rect x={0} y={0} width={WIDTH} height={HEIGHT} fill="#f7fbff" rx={6} />
            {Array.from({ length: 9 }).map((_, index) => (
              <line
                key={`v-${index}`}
                x1={PAD + (index * (WIDTH - PAD * 2)) / 8}
                y1={PAD / 2}
                x2={PAD + (index * (WIDTH - PAD * 2)) / 8}
                y2={HEIGHT - PAD / 2}
                stroke="#dbeafe"
                strokeDasharray="4 6"
              />
            ))}
            {Array.from({ length: 7 }).map((_, index) => (
              <line
                key={`h-${index}`}
                x1={PAD / 2}
                y1={PAD + (index * (HEIGHT - PAD * 2)) / 6}
                x2={WIDTH - PAD / 2}
                y2={PAD + (index * (HEIGHT - PAD * 2)) / 6}
                stroke="#dbeafe"
                strokeDasharray="4 6"
              />
            ))}
            {points.map(({ site, x, y, radius, color }) => (
              <g key={site.id}>
                <circle cx={x} cy={y} r={radius + 4} fill={color} opacity={0.16} />
                <circle cx={x} cy={y} r={radius} fill={color} opacity={0.9}>
                  <title>
                    {`${site.name}（${site.code}）
资产 ${site.asset_count} · 离线 ${site.offline_count}
告警 ${site.open_alerts} · 工单 ${site.open_work_orders}`}
                  </title>
                </circle>
                <text x={x + radius + 6} y={y + 4} fontSize={12} fill="#1f3b57">
                  {site.name}
                </text>
              </g>
            ))}
            <text x={PAD / 2} y={24} fontSize={12} fill="#6b8aa8">
              点位大小表示资产数量，红色为存在离线设备，橙色为存在未处理告警
            </text>
          </svg>
        )}
      </Card>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <Card title="离线站点关注">
          {offlineSites.length === 0 ? (
            <Empty description="暂无离线设备" />
          ) : (
            offlineSites.map((site) => (
              <div
                key={site.id}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  padding: "8px 0",
                  borderBottom: "1px solid #f0f0f0",
                }}
              >
                <span>
                  {site.code} {site.name}
                </span>
                <Space>
                  <Tag color="red">离线 {site.offline_count}</Tag>
                  <Tag>资产 {site.asset_count}</Tag>
                </Space>
              </div>
            ))
          )}
        </Card>
        <Card title="告警与工单压力">
          {pressureSites.length === 0 ? (
            <Empty description="暂无未处理告警或工单" />
          ) : (
            pressureSites.map((site) => (
              <div
                key={site.id}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  padding: "8px 0",
                  borderBottom: "1px solid #f0f0f0",
                }}
              >
                <span>
                  {site.code} {site.name}
                </span>
                <Space>
                  <Tag color="orange">告警 {site.open_alerts}</Tag>
                  <Tag color="blue">工单 {site.open_work_orders}</Tag>
                </Space>
              </div>
            ))
          )}
        </Card>
      </div>
    </Space>
  );
}
