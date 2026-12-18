import { Link } from "react-router-dom";

import { apiGet } from "../api/client";
import type { DashboardSummary } from "../api/types";
import { useQuery } from "../api/useQuery";
import { ErrorBlock, LoadingBlock, PageHeader, ProgressBar, StatusBadge } from "../components/ui";
import { formatDateTime, formatNumber } from "../utils/format";

export default function DashboardPage() {
  const { data, loading, error, reload } = useQuery(
    () => apiGet<DashboardSummary>("/dashboard/summary"),
    [],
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

  const activeIntersections = data.intersections.by_status["ACTIVE"] ?? 0;
  const activeSubnets = data.subnets.by_status["ACTIVE"] ?? 0;
  const pendingSubnets = data.subnets.by_status["PENDING_NETWORK"] ?? 0;
  const onlineDevices = data.devices.by_status["ONLINE"] ?? 0;
  const topUsage = data.pools.top_usage[0];
  const subnetStatusEntries = Object.entries(data.subnets.by_status).sort(
    (left, right) => right[1] - left[1],
  );

  return (
    <div className="page">
      <PageHeader
        title="平台概览"
        subtitle="一期 900 个路口 · 地址规划、实施确认与运维全景"
        actions={
          <div className="page-actions">
            <Link className="btn btn-primary" to="/planning">
              发起自动规划
            </Link>
            <Link className="btn btn-ghost" to="/search">
              全局搜索
            </Link>
          </div>
        }
      />

      <section className="stat-grid">
        <article className="stat-card">
          <span className="stat-label">路口总数</span>
          <strong className="stat-value">{formatNumber(data.intersections.total)}</strong>
          <span className="stat-hint">已启用 {formatNumber(activeIntersections)} 个</span>
        </article>
        <article className="stat-card">
          <span className="stat-label">地址段</span>
          <strong className="stat-value">{formatNumber(data.subnets.total)}</strong>
          <span className="stat-hint">
            已启用 {formatNumber(activeSubnets)} · 待网络实施 {formatNumber(pendingSubnets)}
          </span>
        </article>
        <article className="stat-card">
          <span className="stat-label">设备</span>
          <strong className="stat-value">{formatNumber(data.devices.total)}</strong>
          <span className="stat-hint">在线 {formatNumber(onlineDevices)} 台</span>
        </article>
        <article className="stat-card">
          <span className="stat-label">地址池</span>
          <strong className="stat-value">{formatNumber(data.pools.total)}</strong>
          <span className="stat-hint">
            {topUsage
              ? `最高占用 ${topUsage.code} · ${(topUsage.utilization * 100).toFixed(1)}%`
              : "暂无地址池"}
          </span>
        </article>
      </section>

      <div className="grid-2">
        <section className="card">
          <header className="card-header">
            <div>
              <h2>地址池占用</h2>
              <p>按已划分地址段的可用地址计算</p>
            </div>
            <Link className="link" to="/pools">
              查看全部
            </Link>
          </header>
          {data.pools.top_usage.length === 0 ? (
            <p className="card-empty">暂无地址池数据</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th>地址池</th>
                  <th>CIDR</th>
                  <th className="col-progress">占用</th>
                  <th className="align-right">已用 / 总量</th>
                </tr>
              </thead>
              <tbody>
                {data.pools.top_usage.map((pool) => (
                  <tr key={pool.id}>
                    <td>
                      <span className="cell-main">{pool.code}</span>
                      <span className="cell-sub">{pool.name}</span>
                    </td>
                    <td className="mono">{pool.cidr}</td>
                    <td className="col-progress">
                      <ProgressBar value={pool.utilization} />
                    </td>
                    <td className="align-right mono">
                      {formatNumber(pool.used_addresses)} / {formatNumber(pool.total_capacity)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>

        <section className="card">
          <header className="card-header">
            <div>
              <h2>地址段状态</h2>
              <p>规划、实施与停用分布</p>
            </div>
          </header>
          <div className="status-list">
            {subnetStatusEntries.map(([status, count]) => (
              <div className="status-row" key={status}>
                <StatusBadge status={status} />
                <span className="status-count">{formatNumber(count)}</span>
              </div>
            ))}
          </div>
          <div className="divider" />
          <header className="card-header">
            <div>
              <h2>最近创建的地址段</h2>
              <p>按创建时间倒序</p>
            </div>
          </header>
          {data.recent_subnets.length === 0 ? (
            <p className="card-empty">还没有地址段，先发起一次自动规划</p>
          ) : (
            <ul className="timeline">
              {data.recent_subnets.map((subnet) => (
                <li key={subnet.id}>
                  <div>
                    <Link className="link mono" to={`/subnets/${subnet.id}`}>
                      {subnet.cidr}
                    </Link>
                    <span className="cell-sub">
                      {subnet.intersection.code} · {subnet.intersection.name}
                    </span>
                  </div>
                  <div className="timeline-meta">
                    <StatusBadge status={subnet.status} />
                    <span className="cell-sub">{formatDateTime(subnet.created_at)}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
