import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { apiGet, apiPost, errorMessage } from "../api/client";
import type {
  BindingMutationResult,
  DeviceBindingRecord,
  DeviceDetail,
  Page,
  SubnetSummary,
} from "../api/types";
import { useQuery } from "../api/useQuery";
import { OPERATION_ROLES, useAuth } from "../auth/AuthProvider";
import {
  EmptyState,
  ErrorBlock,
  Field,
  LoadingBlock,
  MetaItem,
  PageHeader,
  ReasonModal,
  StatusBadge,
} from "../components/ui";
import { formatDateTime } from "../utils/format";

export default function DeviceDetailPage() {
  const { id = "" } = useParams();
  const { hasAnyRole } = useAuth();
  const canOperate = hasAnyRole(OPERATION_ROLES);
  const { data, loading, error, reload } = useQuery(
    () => apiGet<DeviceDetail>(`/devices/${id}`),
    [id],
  );
  const subnetQuery = useQuery<Page<SubnetSummary> | null>(
    () =>
      data?.intersection
        ? apiGet<Page<SubnetSummary>>("/subnets", {
            intersection_id: data.intersection.id,
            page_size: 100,
          })
        : Promise.resolve(null),
    [data?.intersection?.id],
  );

  const [subnetId, setSubnetId] = useState("");
  const [ipAddress, setIpAddress] = useState("");
  const [reason, setReason] = useState("设备上线分配地址");
  const [notice, setNotice] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const [releaseTarget, setReleaseTarget] = useState<DeviceBindingRecord | null>(null);

  if (loading && !data) {
    return <LoadingBlock />;
  }
  if (error) {
    return <ErrorBlock error={error} onRetry={reload} />;
  }
  if (!data) {
    return null;
  }

  const availableSubnets = (subnetQuery.data?.items ?? []).filter(
    (subnet) => subnet.status !== "DISABLED",
  );
  const selectedSubnetId = subnetId || availableSubnets[0]?.id || "";
  const activeBinding = data.bindings.find((binding) => binding.binding_status === "ACTIVE");

  async function handleBind() {
    setFormError(null);
    setNotice(null);
    if (!selectedSubnetId) {
      setFormError("请选择分配地址的地址段");
      return;
    }
    if (!ipAddress.trim()) {
      setFormError("请填写需要分配的 IP 地址");
      return;
    }
    if (reason.trim().length < 2) {
      setFormError("请填写分配原因（至少 2 个字）");
      return;
    }
    setWorking(true);
    try {
      const result = await apiPost<BindingMutationResult>(`/devices/${id}/ips`, {
        subnet_id: selectedSubnetId,
        ip_address: ipAddress.trim(),
        reason: reason.trim(),
      });
      const released = result.released.length;
      setNotice(
        released > 0
          ? `已完成换址，原地址 ${result.released[0].ip_address} 已释放`
          : `已分配 IP ${result.binding.ip_address}`,
      );
      setIpAddress("");
      reload();
      subnetQuery.reload();
    } catch (failure) {
      setFormError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  async function handleRelease(releaseReason: string) {
    if (!releaseTarget) {
      return;
    }
    setFormError(null);
    setNotice(null);
    setWorking(true);
    try {
      await apiPost(`/devices/${id}/ips/${releaseTarget.id}/release`, {
        reason: releaseReason,
      });
      setNotice(`已释放 IP ${releaseTarget.ip_address ?? ""}`);
      setReleaseTarget(null);
      reload();
      subnetQuery.reload();
    } catch (failure) {
      setFormError(errorMessage(failure));
      setReleaseTarget(null);
    } finally {
      setWorking(false);
    }
  }

  return (
    <div className="page">
      <Link className="back-link" to="/devices">
        ← 返回设备列表
      </Link>
      <PageHeader
        title={data.device_name}
        subtitle={
          <span className="inline-meta">
            <span className="mono">{data.device_code}</span>
            <StatusBadge status={data.status} />
            {data.intersection ? (
              <Link className="link" to={`/intersections/${data.intersection.id}`}>
                {data.intersection.code} · {data.intersection.name}
              </Link>
            ) : null}
            <span className="mono">当前 IP：{data.ip_address ?? "未分配"}</span>
          </span>
        }
      />

      {notice ? <div className="notice notice-success">{notice}</div> : null}

      <div className="grid-2">
        <section className="card">
          <header className="card-header">
            <div>
              <h2>设备台账</h2>
              <p>设备基础信息与所属路口</p>
            </div>
          </header>
          <div className="meta-grid">
            <MetaItem label="设备类型">{data.device_type?.name ?? "—"}</MetaItem>
            <MetaItem label="厂商 / 型号">
              {[data.manufacturer, data.model].filter(Boolean).join(" / ") || "—"}
            </MetaItem>
            <MetaItem label="序列号">{data.serial_number ?? "—"}</MetaItem>
            <MetaItem label="MAC 地址">{data.mac_address ?? "—"}</MetaItem>
            <MetaItem label="创建时间">{formatDateTime(data.created_at)}</MetaItem>
            <MetaItem label="最近更新">{formatDateTime(data.updated_at)}</MetaItem>
            <MetaItem label="说明">{data.description ?? "—"}</MetaItem>
          </div>
        </section>

        <section className="card">
          <header className="card-header">
            <div>
              <h2>分配 / 换址</h2>
              <p>设备已有生效绑定时，提交新地址会自动结束旧绑定</p>
            </div>
          </header>
          {canOperate ? (
            <>
              <div className="form-grid">
                <Field label="地址段" hint="仅显示设备所在路口的地址段">
                  <select
                    value={selectedSubnetId}
                    onChange={(event) => setSubnetId(event.target.value)}
                  >
                    {availableSubnets.length === 0 ? (
                      <option value="">路口暂无可用地址段</option>
                    ) : (
                      availableSubnets.map((subnet) => (
                        <option key={subnet.id} value={subnet.id}>
                          {subnet.cidr} · 剩余 {subnet.remaining_capacity}
                        </option>
                      ))
                    )}
                  </select>
                </Field>
                <Field label="IP 地址">
                  <input
                    value={ipAddress}
                    maxLength={45}
                    placeholder="如 10.10.0.10"
                    onChange={(event) => setIpAddress(event.target.value)}
                  />
                </Field>
                <Field label="分配原因">
                  <input
                    value={reason}
                    maxLength={500}
                    onChange={(event) => setReason(event.target.value)}
                  />
                </Field>
              </div>
              {formError ? <p className="form-error">{formError}</p> : null}
              <div className="form-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleBind}
                  disabled={working || availableSubnets.length === 0}
                >
                  {working ? "处理中…" : activeBinding ? "确认换址" : "分配地址"}
                </button>
                {activeBinding ? (
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => setReleaseTarget(activeBinding)}
                    disabled={working}
                  >
                    释放当前地址
                  </button>
                ) : null}
              </div>
            </>
          ) : (
            <p className="card-empty">当前账号无地址维护权限，需 OPS 及以上角色</p>
          )}
        </section>
      </div>

      <section className="section">
        <div className="section-header">
          <h2>IP 绑定历史</h2>
          <span className="cell-sub">换址与释放均保留记录，支持追溯</span>
        </div>
        <div className="card">
          {data.bindings.length === 0 ? (
            <EmptyState title="暂无 IP 绑定" hint="在上方为该设备分配地址" />
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>IP 地址</th>
                    <th>地址段</th>
                    <th>绑定状态</th>
                    <th>生效时间</th>
                    <th>失效时间</th>
                    <th>原因</th>
                    <th>操作人</th>
                    <th aria-label="操作" />
                  </tr>
                </thead>
                <tbody>
                  {data.bindings.map((binding) => (
                    <tr key={binding.id}>
                      <td className="mono">{binding.ip_address ?? "—"}</td>
                      <td>
                        <span className="cell-main mono">{binding.subnet?.cidr ?? "—"}</span>
                        <span className="cell-sub">{binding.subnet?.subnet_code ?? ""}</span>
                      </td>
                      <td>
                        <StatusBadge status={binding.binding_status} />
                      </td>
                      <td className="cell-sub">{formatDateTime(binding.valid_from)}</td>
                      <td className="cell-sub">{formatDateTime(binding.valid_to)}</td>
                      <td className="cell-sub">{binding.change_reason ?? "—"}</td>
                      <td className="cell-sub">{binding.created_by ?? "—"}</td>
                      <td>
                        {canOperate && binding.binding_status === "ACTIVE" ? (
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              onClick={() => setReleaseTarget(binding)}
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

      {releaseTarget ? (
        <ReasonModal
          title="释放 IP 绑定"
          label="释放原因"
          placeholder="如 设备退役、地址调整"
          confirmText="确认释放"
          working={working}
          onCancel={() => setReleaseTarget(null)}
          onConfirm={handleRelease}
        />
      ) : null}
    </div>
  );
}
