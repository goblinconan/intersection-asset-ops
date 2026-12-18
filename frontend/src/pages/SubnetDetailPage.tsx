import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { apiGet, apiPost, errorMessage } from "../api/client";
import type {
  IpReservation,
  ReservationMutationResult,
  SubnetDetail,
  SupplementPlan,
} from "../api/types";
import { useQuery } from "../api/useQuery";
import { OPERATION_ROLES, PLANNING_ROLES, useAuth } from "../auth/AuthProvider";
import {
  EmptyState,
  ErrorBlock,
  Field,
  LoadingBlock,
  MetaItem,
  PageHeader,
  ProgressBar,
  ReasonModal,
  StatusBadge,
} from "../components/ui";
import { formatDateTime, formatNumber, formatPercent } from "../utils/format";

const ACTIVATABLE = ["PLANNED", "PENDING_NETWORK"];

export default function SubnetDetailPage() {
  const { id = "" } = useParams();
  const { hasAnyRole } = useAuth();
  const canPlan = hasAnyRole(PLANNING_ROLES);
  const canOperate = hasAnyRole(OPERATION_ROLES);
  const { data, loading, error, reload } = useQuery(
    () => apiGet<SubnetDetail>(`/subnets/${id}`),
    [id],
  );

  const [deviceCount, setDeviceCount] = useState("10");
  const [growthRate, setGrowthRate] = useState("");
  const [reason, setReason] = useState("新增路口设备");
  const [plan, setPlan] = useState<SupplementPlan | null>(null);
  const [planError, setPlanError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const [reservationIp, setReservationIp] = useState("");
  const [reservationReason, setReservationReason] = useState("互联地址");
  const [releaseTarget, setReleaseTarget] = useState<IpReservation | null>(null);

  if (loading && !data) {
    return <LoadingBlock />;
  }
  if (error) {
    return <ErrorBlock error={error} onRetry={reload} />;
  }
  if (!data) {
    return null;
  }

  async function requestSupplement(dryRun: boolean) {
    setPlanError(null);
    setNotice(null);
    if (reason.trim().length < 2) {
      setPlanError("请填写扩容原因（至少 2 个字）");
      return;
    }
    const count = Number(deviceCount);
    if (!Number.isInteger(count) || count < 1) {
      setPlanError("新增设备数需为不小于 1 的整数");
      return;
    }
    if (growthRate.trim() !== "") {
      const rate = Number(growthRate);
      if (!Number.isFinite(rate) || rate < 0 || rate > 100) {
        setPlanError("扩容系数需在 0% ~ 100% 之间");
        return;
      }
    }
    setWorking(true);
    try {
      const result = await apiPost<SupplementPlan>(
        `/subnets/${id}/supplements?dry_run=${dryRun}`,
        {
          device_count: count,
          growth_rate: growthRate.trim() === "" ? null : Number(growthRate) / 100,
          reason: reason.trim(),
        },
      );
      setPlan(result);
      if (!dryRun) {
        setNotice(
          `已创建补充地址段 ${result.created?.subnet_code ?? result.subnet.cidr}，状态为待网络实施`,
        );
        reload();
      }
    } catch (failure) {
      setPlanError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  async function handleActivate() {
    setPlanError(null);
    setNotice(null);
    setWorking(true);
    try {
      await apiPost(`/subnets/${id}/activate`, {});
      setNotice("网络实施已确认，地址段转为已启用");
      reload();
    } catch (failure) {
      setPlanError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  async function handleReserve() {
    setPlanError(null);
    setNotice(null);
    if (!reservationIp.trim()) {
      setPlanError("请填写需要保留的 IP 地址");
      return;
    }
    if (reservationReason.trim().length < 2) {
      setPlanError("请填写保留原因（至少 2 个字）");
      return;
    }
    setWorking(true);
    try {
      const result = await apiPost<ReservationMutationResult>(
        `/subnets/${id}/reservations`,
        { ip_address: reservationIp.trim(), reason: reservationReason.trim() },
      );
      setNotice(`已保留地址 ${result.reservation.ip_address}`);
      setReservationIp("");
      reload();
    } catch (failure) {
      setPlanError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  async function handleReleaseReservation(reason: string) {
    if (!releaseTarget) {
      return;
    }
    setPlanError(null);
    setNotice(null);
    setWorking(true);
    try {
      await apiPost(`/subnets/${id}/reservations/${releaseTarget.id}/release`, { reason });
      setNotice(`已释放保留地址 ${releaseTarget.ip_address}`);
      setReleaseTarget(null);
      reload();
    } catch (failure) {
      setPlanError(errorMessage(failure));
      setReleaseTarget(null);
    } finally {
      setWorking(false);
    }
  }

  return (
    <div className="page">
      <Link className="back-link" to="/subnets">
        ← 返回地址段列表
      </Link>
      <PageHeader
        title={data.cidr}
        subtitle={
          <span className="inline-meta">
            <StatusBadge status={data.status} />
            <span>{data.subnet_type === "PRIMARY" ? "主地址段" : "Sub 扩容段"}</span>
            {data.intersection ? (
              <Link className="link" to={`/intersections/${data.intersection.id}`}>
                {data.intersection.code} · {data.intersection.name}
              </Link>
            ) : null}
          </span>
        }
        actions={
          canOperate && ACTIVATABLE.includes(data.status) ? (
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleActivate}
              disabled={working}
            >
              确认网络实施
            </button>
          ) : null
        }
      />

      {notice ? <div className="notice notice-success">{notice}</div> : null}

      <section className="card">
        <div className="meta-grid">
          <MetaItem label="地址段编号">{data.subnet_code ?? "—"}</MetaItem>
          <MetaItem label="网络域">{data.network_domain?.code ?? "—"}</MetaItem>
          <MetaItem label="VLAN">{data.vlan ? `${data.vlan.vlan_id}（${data.vlan.vlan_name || "未命名"}）` : "—"}</MetaItem>
          <MetaItem label="地址池">
            {data.pool ? `${data.pool.code} · ${data.pool.cidr}` : "—"}
          </MetaItem>
          <MetaItem label="创建人">{data.created_by ?? "—"}</MetaItem>
          <MetaItem label="创建时间">{formatDateTime(data.created_at)}</MetaItem>
          <MetaItem label="最近更新">{formatDateTime(data.updated_at)}</MetaItem>
          <MetaItem label="说明">{data.description ?? "—"}</MetaItem>
        </div>
      </section>

      <div className="grid-2">
        <section className="card">
          <header className="card-header">
            <div>
              <h2>网段与容量</h2>
              <p>网关地址与保留地址不参与设备分配</p>
            </div>
            <ProgressBar value={data.utilization} />
          </header>
          <dl className="detail-list">
            <div>
              <dt>网络地址</dt>
              <dd className="mono">{data.network_address}</dd>
            </div>
            <div>
              <dt>子网掩码</dt>
              <dd className="mono">
                {data.subnet_mask}（/{data.prefix_length}）
              </dd>
            </div>
            <div>
              <dt>网关地址</dt>
              <dd className="mono">{data.gateway_ip}</dd>
            </div>
            <div>
              <dt>广播地址</dt>
              <dd className="mono">{data.broadcast_address}</dd>
            </div>
            <div>
              <dt>可用范围</dt>
              <dd className="mono">
                {data.usable_start} ~ {data.usable_end}
              </dd>
            </div>
            <div>
              <dt>总地址数</dt>
              <dd className="mono">{formatNumber(data.total_addresses)}</dd>
            </div>
            <div>
              <dt>可分配地址</dt>
              <dd className="mono">{formatNumber(data.usable_count)}</dd>
            </div>
            <div>
              <dt>已分配 / 保留</dt>
              <dd className="mono">
                {formatNumber(data.allocated_count)} / {formatNumber(data.reserved_count)}
              </dd>
            </div>
            <div>
              <dt>剩余可分配</dt>
              <dd className="mono">{formatNumber(data.remaining_capacity)}</dd>
            </div>
            <div>
              <dt>使用率</dt>
              <dd>{formatPercent(data.utilization)}</dd>
            </div>
          </dl>
        </section>

        <section className="card">
          <header className="card-header">
            <div>
              <h2>Sub 扩容</h2>
              <p>容量不足时按新增需求新建独立补充地址段，沿用原 VLAN</p>
            </div>
          </header>
          {canPlan ? (
            <>
              <div className="form-grid">
                <Field label="新增设备数" hint="本次需要额外承载的设备数量">
                  <input
                    type="number"
                    min={1}
                    step={1}
                    value={deviceCount}
                    onChange={(event) => setDeviceCount(event.target.value)}
                  />
                </Field>
                <Field label="扩容系数（%）" hint="留空使用系统参数">
                  <input
                    type="number"
                    min={0}
                    max={100}
                    step={1}
                    placeholder="默认"
                    value={growthRate}
                    onChange={(event) => setGrowthRate(event.target.value)}
                  />
                </Field>
                <Field label="扩容原因">
                  <input
                    value={reason}
                    maxLength={500}
                    onChange={(event) => setReason(event.target.value)}
                    placeholder="如 新增电子警察 4 套"
                  />
                </Field>
              </div>
              {planError ? <p className="form-error">{planError}</p> : null}
              <div className="form-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => requestSupplement(true)}
                  disabled={working}
                >
                  {working ? "处理中…" : "预览扩容"}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => requestSupplement(false)}
                  disabled={working}
                >
                  提交扩容
                </button>
              </div>
            </>
          ) : (
            <p className="card-empty">当前账号无扩容权限，需 PLANNER 及以上角色</p>
          )}

          {plan ? (
            <div className="supplement-result">
              <div className="supplement-head">
                <strong className="mono">{plan.subnet.cidr}</strong>
                <span className="cell-sub">
                  {plan.dry_run ? "预览结果（未落库）" : "已创建补充地址段"}
                </span>
              </div>
              <dl className="detail-list compact">
                <div>
                  <dt>网关</dt>
                  <dd className="mono">{plan.subnet.gateway_ip}</dd>
                </div>
                <div>
                  <dt>VLAN</dt>
                  <dd className="mono">{plan.vlan.vlan_id}（沿用）</dd>
                </div>
                <div>
                  <dt>地址段编号</dt>
                  <dd className="mono">{plan.subnet_code}</dd>
                </div>
                <div>
                  <dt>新增设备 / 额外需求</dt>
                  <dd>
                    {formatNumber(plan.planning.device_count)} /{" "}
                    {formatNumber(plan.planning.additional_devices)}
                  </dd>
                </div>
                <div>
                  <dt>现有剩余容量</dt>
                  <dd>{formatNumber(plan.planning.remaining_capacity)}</dd>
                </div>
              </dl>
            </div>
          ) : null}
        </section>
      </div>

      <section className="section">
        <div className="section-header">
          <h2>保留地址</h2>
          <span className="cell-sub">网关、互联地址等不可分配给设备的地址</span>
        </div>
        <div className="card">
          {canOperate ? (
            <>
              <div className="form-grid">
                <Field label="IP 地址" hint="需位于本地址段可用范围内">
                  <input
                    value={reservationIp}
                    maxLength={45}
                    placeholder="如 10.10.0.250"
                    onChange={(event) => setReservationIp(event.target.value)}
                  />
                </Field>
                <Field label="保留原因">
                  <input
                    value={reservationReason}
                    maxLength={500}
                    onChange={(event) => setReservationReason(event.target.value)}
                  />
                </Field>
              </div>
              <div className="form-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleReserve}
                  disabled={working}
                >
                  {working ? "处理中…" : "新增保留地址"}
                </button>
              </div>
            </>
          ) : null}

          {data.reservations.length === 0 ? (
            <p className="card-empty">暂无保留地址</p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>IP 地址</th>
                    <th>原因</th>
                    <th>状态</th>
                    <th>创建人</th>
                    <th>创建时间</th>
                    <th aria-label="操作" />
                  </tr>
                </thead>
                <tbody>
                  {data.reservations.map((reservation) => (
                    <tr key={reservation.id}>
                      <td className="mono">{reservation.ip_address}</td>
                      <td>{reservation.reason}</td>
                      <td>
                        <StatusBadge status={reservation.status} />
                      </td>
                      <td>{reservation.created_by ?? "—"}</td>
                      <td className="cell-sub">{formatDateTime(reservation.created_at)}</td>
                      <td>
                        {canOperate && reservation.status === "RESERVED" ? (
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              onClick={() => setReleaseTarget(reservation)}
                              disabled={working}
                            >
                              释放
                            </button>
                          </div>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>

      <section className="section">
        <div className="section-header">
          <h2>设备 IP 绑定</h2>
          <span className="cell-sub">保留历史绑定，支持设备换址追溯</span>
        </div>
        <div className="card">
          {data.device_bindings.length === 0 ? (
            <EmptyState title="暂无设备绑定" hint="设备地址分配在后续批次提供" />
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>IP 地址</th>
                    <th>设备</th>
                    <th>绑定状态</th>
                    <th>生效时间</th>
                    <th>失效时间</th>
                    <th>原因</th>
                  </tr>
                </thead>
                <tbody>
                  {data.device_bindings.map((binding) => (
                    <tr key={binding.id}>
                      <td className="mono">{binding.ip_address ?? "—"}</td>
                      <td>
                        <span className="cell-main mono">{binding.device.device_code}</span>
                        <span className="cell-sub">{binding.device.device_name}</span>
                      </td>
                      <td>
                        <StatusBadge status={binding.binding_status} />
                      </td>
                      <td className="cell-sub">{formatDateTime(binding.valid_from)}</td>
                      <td className="cell-sub">{formatDateTime(binding.valid_to)}</td>
                      <td className="cell-sub">{binding.change_reason ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>

      {releaseTarget ? (
        <ReasonModal
          title="释放保留地址"
          label="释放原因"
          placeholder="如 地址规划调整"
          confirmText="确认释放"
          working={working}
          onCancel={() => setReleaseTarget(null)}
          onConfirm={handleReleaseReservation}
        />
      ) : null}
    </div>
  );
}
