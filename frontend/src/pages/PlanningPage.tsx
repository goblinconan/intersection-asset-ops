import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { apiGet, apiPost, errorMessage } from "../api/client";
import type { Options, PlanPreview, PlanRequest } from "../api/types";
import { useQuery } from "../api/useQuery";
import { PLANNING_ROLES, useAuth } from "../auth/AuthProvider";
import {
  ErrorBlock,
  Field,
  LoadingBlock,
  PageHeader,
  ProgressBar,
} from "../components/ui";
import { formatNumber, formatPercent } from "../utils/format";

export default function PlanningPage() {
  const [searchParams] = useSearchParams();
  const { hasAnyRole } = useAuth();
  const canPlan = hasAnyRole(PLANNING_ROLES);
  const optionsQuery = useQuery(() => apiGet<Options>("/options"), []);

  const [intersectionId, setIntersectionId] = useState(searchParams.get("intersection") ?? "");
  const [domainId, setDomainId] = useState("");
  const [poolId, setPoolId] = useState("");
  const [inputMode, setInputMode] = useState<"TOTAL" | "BY_TYPE">("TOTAL");
  const [deviceCount, setDeviceCount] = useState("60");
  const [typeCounts, setTypeCounts] = useState<Record<string, string>>({});
  const [growthRate, setGrowthRate] = useState("");
  const [reservedCount, setReservedCount] = useState("0");
  const [vlanMode, setVlanMode] = useState<"AUTO" | "EXPLICIT">("AUTO");
  const [vlanId, setVlanId] = useState("");

  const [preview, setPreview] = useState<PlanPreview | null>(null);
  const [committed, setCommitted] = useState<PlanPreview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [committing, setCommitting] = useState(false);

  const options = optionsQuery.data;
  const pools = useMemo(
    () => (options?.pools ?? []).filter((pool) => !domainId || pool.network_domain_id === domainId),
    [options, domainId],
  );

  useEffect(() => {
    setPreview(null);
    setCommitted(null);
    setPreviewError(null);
  }, [
    intersectionId,
    domainId,
    poolId,
    inputMode,
    deviceCount,
    typeCounts,
    growthRate,
    reservedCount,
    vlanMode,
    vlanId,
  ]);

  function buildRequest(): PlanRequest | null {
    setPreviewError(null);
    if (!intersectionId || !domainId || !poolId) {
      setPreviewError("请先选择路口、网络域与地址池");
      return null;
    }
    const body: PlanRequest = {
      intersection_id: intersectionId,
      network_domain_id: domainId,
      pool_id: poolId,
      reserved_count: Number(reservedCount) || 0,
      vlan_mode: vlanMode,
      vlan_id: vlanMode === "EXPLICIT" ? Number(vlanId) : null,
    };
    if (inputMode === "TOTAL") {
      const count = Number(deviceCount);
      if (!Number.isFinite(count) || count < 1) {
        setPreviewError("设备总数需为不小于 1 的整数");
        return null;
      }
      body.device_count = Math.floor(count);
    } else {
      const counts: Record<string, number> = {};
      for (const [code, raw] of Object.entries(typeCounts)) {
        const value = Number(raw);
        if (raw.trim() !== "" && Number.isFinite(value) && value > 0) {
          counts[code] = Math.floor(value);
        }
      }
      if (Object.keys(counts).length === 0) {
        setPreviewError("至少为一种设备类型填写数量");
        return null;
      }
      body.device_counts = counts;
    }
    if (growthRate.trim() !== "") {
      const rate = Number(growthRate) / 100;
      if (!Number.isFinite(rate) || rate < 0 || rate > 1) {
        setPreviewError("扩容系数需在 0% ~ 100% 之间");
        return null;
      }
      body.growth_rate = rate;
    }
    if (Math.floor(Number(reservedCount) || 0) < 0 || Number(reservedCount) > 30) {
      setPreviewError("额外保留地址需在 0 ~ 30 之间");
      return null;
    }
    if (vlanMode === "EXPLICIT") {
      const vlan = Number(vlanId);
      if (!Number.isInteger(vlan) || vlan < 1 || vlan > 4094) {
        setPreviewError("指定 VLAN 需为 1 ~ 4094 的整数");
        return null;
      }
    }
    return body;
  }

  async function handlePreview() {
    const body = buildRequest();
    if (!body) {
      return;
    }
    setPreviewing(true);
    try {
      const result = await apiPost<PlanPreview>("/ipam/plan", body);
      setPreview(result);
      setCommitted(null);
    } catch (reason) {
      setPreviewError(errorMessage(reason));
    } finally {
      setPreviewing(false);
    }
  }

  async function handleCommit() {
    if (!canPlan) {
      return;
    }
    const body = buildRequest();
    if (!body) {
      return;
    }
    setCommitting(true);
    try {
      const result = await apiPost<PlanPreview>("/ipam/plan/commit", body);
      setPreview(result);
      setCommitted(result);
    } catch (reason) {
      setPreviewError(errorMessage(reason));
    } finally {
      setCommitting(false);
    }
  }

  if (optionsQuery.loading && !options) {
    return <LoadingBlock />;
  }
  if (optionsQuery.error) {
    return <ErrorBlock error={optionsQuery.error} onRetry={optionsQuery.reload} />;
  }
  if (!options) {
    return null;
  }

  return (
    <div className="page">
      <PageHeader
        title="自动规划"
        subtitle="按设备数量与扩容系数推导掩码、网关、VLAN 与地址段，确认后进入待实施状态"
      />

      {!canPlan ? (
        <div className="notice notice-info">
          当前账号可查看与预览规划结果，提交规划需要 PLANNER、SYSTEM_ADMIN 或 SUPER_ADMIN 角色。
        </div>
      ) : null}

      <div className="plan-grid">
        <section className="card">
          <header className="card-header">
            <div>
              <h2>规划参数</h2>
              <p>已占用的 CIDR 与 VLAN 会自动避让</p>
            </div>
          </header>

          <div className="form-grid">
            <Field label="路口">
              <select
                value={intersectionId}
                onChange={(event) => setIntersectionId(event.target.value)}
              >
                <option value="">选择路口</option>
                {options.intersections.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.code} · {item.name}
                  </option>
                ))}
              </select>
            </Field>

            <Field label="网络域">
              <select
                value={domainId}
                onChange={(event) => {
                  setDomainId(event.target.value);
                  setPoolId("");
                }}
              >
                <option value="">选择网络域</option>
                {options.network_domains
                  .filter((item) => item.status === "ACTIVE")
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.code} · {item.name}
                    </option>
                  ))}
              </select>
            </Field>

            <Field label="地址池" hint="仅显示所选网络域下的可用地址池">
              <select value={poolId} onChange={(event) => setPoolId(event.target.value)}>
                <option value="">选择地址池</option>
                {pools
                  .filter((pool) => pool.status === "ACTIVE")
                  .map((pool) => (
                    <option key={pool.id} value={pool.id}>
                      {pool.code} · {pool.cidr}
                    </option>
                  ))}
              </select>
            </Field>

            <Field label="设备需求录入方式">
              <div className="segmented">
                <button
                  type="button"
                  className={inputMode === "TOTAL" ? "active" : ""}
                  onClick={() => setInputMode("TOTAL")}
                >
                  按总数
                </button>
                <button
                  type="button"
                  className={inputMode === "BY_TYPE" ? "active" : ""}
                  onClick={() => setInputMode("BY_TYPE")}
                >
                  按设备类型
                </button>
              </div>
            </Field>

            {inputMode === "TOTAL" ? (
              <Field label="设备总数" hint="包含信号机、电子警察、视频监控等全部设备">
                <input
                  type="number"
                  min={1}
                  step={1}
                  value={deviceCount}
                  onChange={(event) => setDeviceCount(event.target.value)}
                />
              </Field>
            ) : (
              <div className="type-counts">
                {options.device_types.map((deviceType) => (
                  <label className="type-count" key={deviceType.id}>
                    <span>{deviceType.name}</span>
                    <input
                      type="number"
                      min={0}
                      step={1}
                      placeholder="0"
                      value={typeCounts[deviceType.code] ?? ""}
                      onChange={(event) =>
                        setTypeCounts((current) => ({
                          ...current,
                          [deviceType.code]: event.target.value,
                        }))
                      }
                    />
                  </label>
                ))}
              </div>
            )}

            <div className="form-row">
              <Field label="扩容系数（%）" hint="留空则使用系统参数，默认 20%">
                <input
                  type="number"
                  min={0}
                  max={100}
                  step={1}
                  placeholder="20"
                  value={growthRate}
                  onChange={(event) => setGrowthRate(event.target.value)}
                />
              </Field>
              <Field label="额外保留地址" hint="网关之外需预留的地址数量，0 ~ 30">
                <input
                  type="number"
                  min={0}
                  max={30}
                  step={1}
                  value={reservedCount}
                  onChange={(event) => setReservedCount(event.target.value)}
                />
              </Field>
            </div>

            <Field label="VLAN 分配">
              <div className="segmented">
                <button
                  type="button"
                  className={vlanMode === "AUTO" ? "active" : ""}
                  onClick={() => setVlanMode("AUTO")}
                >
                  自动分配
                </button>
                <button
                  type="button"
                  className={vlanMode === "EXPLICIT" ? "active" : ""}
                  onClick={() => setVlanMode("EXPLICIT")}
                >
                  指定 VLAN
                </button>
              </div>
            </Field>

            {vlanMode === "EXPLICIT" ? (
              <Field label="VLAN ID" hint="1 ~ 4094，需在该网络域内未被占用">
                <input
                  type="number"
                  min={1}
                  max={4094}
                  step={1}
                  value={vlanId}
                  onChange={(event) => setVlanId(event.target.value)}
                />
              </Field>
            ) : null}
          </div>

          {previewError ? <p className="form-error">{previewError}</p> : null}

          <div className="form-actions">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handlePreview}
              disabled={previewing}
            >
              {previewing ? "推演中…" : "预览规划结果"}
            </button>
            <span className="cell-sub">预览不会写入数据库</span>
          </div>
        </section>

        <section className="card">
          <header className="card-header">
            <div>
              <h2>规划结果</h2>
              <p>确认后生成 PLANNED 地址段与待用 VLAN</p>
            </div>
          </header>

          {!preview ? (
            <div className="preview-placeholder">
              <p>填写左侧参数后点击「预览规划结果」</p>
              <p className="cell-sub">系统会展示推荐掩码、网关、可用范围与地址池占用</p>
            </div>
          ) : (
            <div className="preview">
              {committed ? (
                <div className="notice notice-success">
                  <strong>规划已提交</strong>
                  <span>
                    地址段 {committed.created?.subnet_code ?? committed.subnet.cidr} 已创建，状态为待实施，需网络实施确认后启用。
                  </span>
                  <div className="notice-actions">
                    {committed.created ? (
                      <Link className="btn btn-sm btn-ghost" to={`/subnets/${committed.created.subnet_id}`}>
                        查看地址段
                      </Link>
                    ) : null}
                    <Link
                      className="btn btn-sm btn-ghost"
                      to={`/intersections/${committed.intersection.id}`}
                    >
                      查看路口
                    </Link>
                  </div>
                </div>
              ) : null}

              <div className="preview-hero">
                <span className="preview-label">推荐地址段</span>
                <strong className="preview-cidr mono">{preview.subnet.cidr}</strong>
                <span className="cell-sub">
                  网关 {preview.subnet.gateway_ip} · 掩码 {preview.subnet.subnet_mask}
                </span>
              </div>

              <div className="preview-metrics">
                <div>
                  <span className="meta-label">掩码</span>
                  <strong>/{preview.planning.prefix_length}</strong>
                </div>
                <div>
                  <span className="meta-label">设备容量</span>
                  <strong>{formatNumber(preview.planning.device_capacity)}</strong>
                </div>
                <div>
                  <span className="meta-label">扩容后需求</span>
                  <strong>{formatNumber(preview.planning.expected_devices)}</strong>
                </div>
                <div>
                  <span className="meta-label">VLAN</span>
                  <strong>
                    {preview.vlan.vlan_id}
                    <span className="cell-sub">{preview.vlan.is_new ? " 新建" : " 复用"}</span>
                  </strong>
                </div>
              </div>

              <dl className="detail-list">
                <div>
                  <dt>网络地址</dt>
                  <dd className="mono">{preview.subnet.network_address}</dd>
                </div>
                <div>
                  <dt>广播地址</dt>
                  <dd className="mono">{preview.subnet.broadcast_address}</dd>
                </div>
                <div>
                  <dt>可用范围</dt>
                  <dd className="mono">
                    {preview.subnet.usable_start} ~ {preview.subnet.usable_end}
                  </dd>
                </div>
                <div>
                  <dt>地址池</dt>
                  <dd className="mono">
                    {preview.pool.code} · {preview.pool.cidr}
                  </dd>
                </div>
                <div>
                  <dt>扩容系数</dt>
                  <dd>{formatPercent(preview.planning.growth_rate, 0)}</dd>
                </div>
                <div>
                  <dt>额外保留</dt>
                  <dd>{formatNumber(preview.planning.reserved_count)}</dd>
                </div>
              </dl>

              <div className="pool-usage">
                <div className="pool-usage-head">
                  <span>地址池占用</span>
                  <span className="mono">
                    {formatNumber(preview.pool_usage.used_addresses)} /{" "}
                    {formatNumber(preview.pool_usage.total_addresses)}
                  </span>
                </div>
                <ProgressBar value={preview.pool_usage.utilization} />
                <p className="cell-sub">{preview.pool_usage.recommendation}</p>
              </div>

              {preview.warnings.length > 0 ? (
                <ul className="warning-list">
                  {preview.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              ) : null}

              <div className="form-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleCommit}
                  disabled={!canPlan || committing || Boolean(committed)}
                >
                  {committing ? "提交中…" : "提交规划"}
                </button>
                <button type="button" className="btn btn-ghost" onClick={handlePreview} disabled={previewing}>
                  重新推演
                </button>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
