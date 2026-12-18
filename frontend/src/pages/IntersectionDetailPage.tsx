import { Link, useParams } from "react-router-dom";

import { apiGet } from "../api/client";
import type { IntersectionDetail } from "../api/types";
import { useQuery } from "../api/useQuery";
import { PLANNING_ROLES, useAuth } from "../auth/AuthProvider";
import {
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  MetaItem,
  PageHeader,
  ProgressBar,
  StatusBadge,
} from "../components/ui";
import { formatDateTime, formatNumber } from "../utils/format";

export default function IntersectionDetailPage() {
  const { id = "" } = useParams();
  const { hasAnyRole } = useAuth();
  const canPlan = hasAnyRole(PLANNING_ROLES);
  const { data, loading, error, reload } = useQuery(
    () => apiGet<IntersectionDetail>(`/intersections/${id}`),
    [id],
  );

  if (loading && !data) {
    return <LoadingBlock />;
  }
  if (error) {
    return <ErrorBlock error={error} onRetry={reload} />;
  }
  if (!data) {
    return null;
  }

  return (
    <div className="page">
      <Link className="back-link" to="/intersections">
        ← 返回路口列表
      </Link>
      <PageHeader
        title={`${data.code} · ${data.name}`}
        subtitle={
          <span className="inline-meta">
            <StatusBadge status={data.status} />
            <span>{data.region?.name ?? "未指定区域"}</span>
            <span>创建于 {formatDateTime(data.created_at)}</span>
          </span>
        }
        actions={
          canPlan ? (
            <Link className="btn btn-primary" to={`/planning?intersection=${data.id}`}>
              发起规划
            </Link>
          ) : null
        }
      />

      <section className="card">
        <div className="meta-grid">
          <MetaItem label="路口编码">{data.code}</MetaItem>
          <MetaItem label="所属区域">{data.region?.name ?? "—"}</MetaItem>
          <MetaItem label="经度">{data.longitude ?? "—"}</MetaItem>
          <MetaItem label="纬度">{data.latitude ?? "—"}</MetaItem>
          <MetaItem label="网络数">{formatNumber(data.networks.length)}</MetaItem>
          <MetaItem label="设备数">{formatNumber(data.device_summary.total)}</MetaItem>
          <MetaItem label="最近更新">{formatDateTime(data.updated_at)}</MetaItem>
          <MetaItem label="说明">{data.description ?? "—"}</MetaItem>
        </div>
      </section>

      <section className="section">
        <div className="section-header">
          <h2>路口网络与地址段</h2>
          <span className="cell-sub">补充地址段（Sub）独立成行，沿用原 VLAN</span>
        </div>
        {data.networks.length === 0 ? (
          <EmptyState
            title="该路口还没有规划网络"
            hint="从自动规划开始，按设备数量推导掩码、网关与 VLAN"
            action={
              canPlan ? (
                <Link className="btn btn-primary" to={`/planning?intersection=${data.id}`}>
                  去规划
                </Link>
              ) : null
            }
          />
        ) : (
          data.networks.map((network) => (
            <article className="card network-card" key={network.id}>
              <header className="card-header">
                <div>
                  <h3>
                    {network.network_domain.code} · {network.network_domain.name}
                  </h3>
                  <p>
                    VLAN {network.vlan.vlan_id}
                    {network.vlan.vlan_name ? `（${network.vlan.vlan_name}）` : ""} ·{" "}
                    {network.subnets.length} 个地址段
                  </p>
                </div>
                <div className="inline-meta">
                  <StatusBadge status={network.status} />
                  <StatusBadge status={network.vlan.status} />
                </div>
              </header>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>地址段</th>
                      <th>CIDR</th>
                      <th>网关</th>
                      <th>类型</th>
                      <th>状态</th>
                      <th className="col-progress">容量</th>
                      <th className="align-right">已分配 / 可用</th>
                      <th className="align-right">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {network.subnets.map((subnet) => (
                      <tr key={subnet.id}>
                        <td className="mono cell-sub">{subnet.subnet_code ?? "—"}</td>
                        <td className="mono">
                          <Link className="link" to={`/subnets/${subnet.id}`}>
                            {subnet.cidr}
                          </Link>
                        </td>
                        <td className="mono">{subnet.gateway_ip}</td>
                        <td>{subnet.subnet_type === "PRIMARY" ? "主地址段" : "Sub 扩容"}</td>
                        <td>
                          <StatusBadge status={subnet.status} />
                        </td>
                        <td className="col-progress">
                          <ProgressBar value={subnet.utilization} />
                        </td>
                        <td className="align-right mono">
                          {formatNumber(subnet.allocated_count)} / {formatNumber(subnet.usable_count)}
                        </td>
                        <td className="align-right">
                          <Link className="btn btn-link btn-sm" to={`/subnets/${subnet.id}`}>
                            详情
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </article>
          ))
        )}
      </section>

      <section className="section">
        <div className="section-header">
          <h2>设备</h2>
          <span className="cell-sub">当前路口登记的设备与在用地址</span>
        </div>
        <div className="card">
          {data.devices.length === 0 ? (
            <p className="card-empty">该路口暂未登记设备</p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>设备编号</th>
                    <th>设备名称</th>
                    <th>类型</th>
                    <th>状态</th>
                    <th>当前 IP</th>
                    <th>厂商 / 型号</th>
                  </tr>
                </thead>
                <tbody>
                  {data.devices.map((device) => (
                    <tr key={device.id}>
                      <td className="mono">{device.device_code}</td>
                      <td>{device.device_name}</td>
                      <td>{device.device_type?.name ?? "—"}</td>
                      <td>
                        <StatusBadge status={device.status} />
                      </td>
                      <td className="mono">{device.ip_address ?? "—"}</td>
                      <td className="cell-sub">
                        {[device.manufacturer, device.model].filter(Boolean).join(" / ") || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
