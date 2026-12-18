import { useState, type FormEvent } from "react";

import { apiGet, apiPost, errorMessage } from "../api/client";
import type { ChangeRequestItem, ChangeRequestType, Page } from "../api/types";
import { useQuery } from "../api/useQuery";
import {
  APPROVAL_ROLES,
  CHANGE_REQUEST_ROLES,
  OPERATION_ROLES,
  useAuth,
} from "../auth/AuthProvider";
import {
  EmptyState,
  ErrorBlock,
  Field,
  LoadingBlock,
  Modal,
  PageHeader,
  Pagination,
  StatusBadge,
} from "../components/ui";
import { formatDateTime } from "../utils/format";

const PAGE_SIZE = 20;

const TYPE_LABELS: Record<ChangeRequestType, string> = {
  IP_CHANGE: "IP 变更",
  SUB_EXPANSION: "Sub 扩容",
  VLAN_ADJUST: "VLAN 调整",
  DEVICE_OFFLINE: "设备下线",
};

const TARGET_LABELS: Record<string, string> = {
  DEVICE: "设备",
  SUBNET: "地址段",
  NETWORK: "路口网络",
  VLAN: "VLAN",
};

const STATUS_OPTIONS: Array<[string, string]> = [
  ["DRAFT", "草稿"],
  ["PENDING", "待审批"],
  ["APPROVED", "审批通过"],
  ["REJECTED", "已驳回"],
  ["IMPLEMENTED", "已实施"],
  ["CANCELLED", "已取消"],
];

// 只有这两类变更无法自动执行，实施时必须回填执行结果
const NOTE_REQUIRED_TYPES: ChangeRequestType[] = ["VLAN_ADJUST", "DEVICE_OFFLINE"];

type Scope = "MINE" | "PENDING_APPROVAL" | "ALL";
type ActionKind = "submit" | "approve" | "reject" | "cancel" | "implement";

const ACTION_TITLES: Record<ActionKind, string> = {
  submit: "提交审批",
  approve: "审批通过",
  reject: "审批驳回",
  cancel: "撤销变更单",
  implement: "确认实施完成",
};

const ACTION_HINTS: Record<ActionKind, string> = {
  submit: "提交后进入审批环节，草稿将被锁定，不能再编辑",
  approve: "审批意见可选，将记录到审计日志",
  reject: "请填写驳回理由，便于申请人补充依据",
  cancel: "请填写撤销原因，将记录到审计日志",
  implement: "请填写实施说明，IP 变更与 Sub 扩容将由系统自动执行",
};

export default function ChangeRequestsPage() {
  const { user, hasAnyRole } = useAuth();
  const canApply = hasAnyRole(CHANGE_REQUEST_ROLES);
  const canApprove = hasAnyRole(APPROVAL_ROLES);
  const canOperate = hasAnyRole(OPERATION_ROLES);

  const [scope, setScope] = useState<Scope>("MINE");
  const [status, setStatus] = useState("");
  const [requestType, setRequestType] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<ChangeRequestItem | null>(null);
  const [action, setAction] = useState<ActionKind | null>(null);
  const [comment, setComment] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [working, setWorking] = useState(false);

  const [createOpen, setCreateOpen] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [formType, setFormType] = useState<ChangeRequestType>("IP_CHANGE");
  const [formTargetType, setFormTargetType] = useState("DEVICE");
  const [formTargetId, setFormTargetId] = useState("");
  const [formDeviceId, setFormDeviceId] = useState("");
  const [formSubnetId, setFormSubnetId] = useState("");
  const [formIp, setFormIp] = useState("");
  const [formDeviceCount, setFormDeviceCount] = useState("50");
  const [formGrowthRate, setFormGrowthRate] = useState("");
  const [formNote, setFormNote] = useState("");
  const [formBefore, setFormBefore] = useState("");
  const [formReason, setFormReason] = useState("");

  const listQuery = useQuery(
    () =>
      apiGet<Page<ChangeRequestItem>>("/change-requests", {
        scope,
        status,
        request_type: requestType,
        page,
        page_size: PAGE_SIZE,
      }),
    [scope, status, requestType, page],
  );

  function switchScope(next: Scope) {
    setScope(next);
    setPage(1);
  }

  function switchType(next: ChangeRequestType) {
    setFormType(next);
    setFormTargetType(
      next === "IP_CHANGE" || next === "DEVICE_OFFLINE"
        ? "DEVICE"
        : next === "SUB_EXPANSION"
          ? "SUBNET"
          : "NETWORK",
    );
  }

  function resetForm() {
    setFormError(null);
    setFormType("IP_CHANGE");
    setFormTargetType("DEVICE");
    setFormTargetId("");
    setFormDeviceId("");
    setFormSubnetId("");
    setFormIp("");
    setFormDeviceCount("50");
    setFormGrowthRate("");
    setFormNote("");
    setFormBefore("");
    setFormReason("");
  }

  async function submitCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    if (formReason.trim().length < 2) {
      setFormError("请填写变更原因（至少 2 个字）");
      return;
    }
    const targetId =
      formType === "IP_CHANGE"
        ? formDeviceId.trim()
        : formType === "SUB_EXPANSION"
          ? formSubnetId.trim()
          : formTargetId.trim();
    if (!targetId) {
      setFormError("请填写目标对象 ID");
      return;
    }

    let beforeValue: unknown = null;
    if (formBefore.trim()) {
      try {
        beforeValue = JSON.parse(formBefore);
      } catch {
        setFormError("变更前值不是合法 JSON");
        return;
      }
    }

    let afterValue: Record<string, unknown> | null = null;
    if (formType === "IP_CHANGE") {
      if (!formSubnetId.trim() || !formIp.trim()) {
        setFormError("IP 变更需填写设备 ID、地址段 ID 与新 IP");
        return;
      }
      afterValue = {
        device_id: formDeviceId.trim(),
        subnet_id: formSubnetId.trim(),
        ip_address: formIp.trim(),
      };
    } else if (formType === "SUB_EXPANSION") {
      const count = Number(formDeviceCount);
      if (!Number.isInteger(count) || count < 1) {
        setFormError("新增设备数需为不小于 1 的整数");
        return;
      }
      afterValue = { subnet_id: formSubnetId.trim(), device_count: count };
      if (formGrowthRate.trim() !== "") {
        const rate = Number(formGrowthRate);
        if (!Number.isFinite(rate) || rate < 0 || rate > 100) {
          setFormError("扩容系数需在 0% ~ 100% 之间");
          return;
        }
        afterValue.growth_rate = rate / 100;
      }
    } else if (formNote.trim()) {
      afterValue = { note: formNote.trim() };
    }

    setWorking(true);
    try {
      await apiPost<ChangeRequestItem>("/change-requests", {
        request_type: formType,
        target_type: formTargetType,
        target_id: targetId,
        before_value: beforeValue,
        after_value: afterValue,
        reason: formReason.trim(),
      });
      resetForm();
      setCreateOpen(false);
      listQuery.reload();
    } catch (failure) {
      setFormError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  function openAction(kind: ActionKind) {
    setAction(kind);
    setComment("");
    setActionError(null);
  }

  async function runAction() {
    if (!selected || !action) {
      return;
    }
    setActionError(null);
    const trimmed = comment.trim();
    const needsText =
      action === "reject" ||
      action === "cancel" ||
      (action === "implement" && NOTE_REQUIRED_TYPES.includes(selected.request_type));
    if (needsText && trimmed.length < 2) {
      setActionError("请填写至少 2 个字的说明");
      return;
    }

    let body: unknown;
    if (action === "approve") {
      body = { comment: trimmed || undefined };
    } else if (action === "reject") {
      body = { comment: trimmed };
    } else if (action === "cancel") {
      body = { reason: trimmed };
    } else if (action === "implement") {
      body = { note: trimmed || undefined };
    }

    setWorking(true);
    try {
      const updated = await apiPost<ChangeRequestItem>(
        `/change-requests/${selected.id}/${action}`,
        body,
      );
      setSelected(updated);
      setAction(null);
      setComment("");
      listQuery.reload();
    } catch (failure) {
      setActionError(errorMessage(failure));
    } finally {
      setWorking(false);
    }
  }

  const isApplicant = Boolean(selected && user && selected.applicant?.id === user.subject);
  const isSuperAdmin = Boolean(user?.roles.includes("SUPER_ADMIN"));
  const canManage = isApplicant || isSuperAdmin;
  const isSelfApplicant = isApplicant;

  const actionButtons = selected ? (
    <>
      {selected.status === "DRAFT" && canApply && canManage ? (
        <>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => openAction("submit")}
            disabled={working}
          >
            提交审批
          </button>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => openAction("cancel")}
            disabled={working}
          >
            撤销
          </button>
        </>
      ) : null}
      {selected.status === "PENDING" && canApprove && !isSelfApplicant ? (
        <>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => openAction("approve")}
            disabled={working}
          >
            通过
          </button>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => openAction("reject")}
            disabled={working}
          >
            驳回
          </button>
        </>
      ) : null}
      {selected.status === "PENDING" && canApply && canManage ? (
        <button
          type="button"
          className="btn btn-ghost"
          onClick={() => openAction("cancel")}
          disabled={working}
        >
          撤销
        </button>
      ) : null}
      {selected.status === "APPROVED" && canOperate ? (
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => openAction("implement")}
          disabled={working}
        >
          确认实施
        </button>
      ) : null}
    </>
  ) : null;

  return (
    <div className="page">
      <PageHeader
        title="变更审批"
        subtitle="IP 变更、Sub 扩容、VLAN 调整与设备下线需双人复核后实施"
        actions={
          canApply ? (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => {
                resetForm();
                setCreateOpen(true);
              }}
            >
              新建变更
            </button>
          ) : null
        }
      />

      <section className="card">
        <div className="toolbar toolbar-wrap">
          <div className="segmented">
            <button
              type="button"
              className={scope === "MINE" ? "active" : ""}
              onClick={() => switchScope("MINE")}
            >
              我的申请
            </button>
            {canApprove ? (
              <button
                type="button"
                className={scope === "PENDING_APPROVAL" ? "active" : ""}
                onClick={() => switchScope("PENDING_APPROVAL")}
              >
                待我审批
              </button>
            ) : null}
            <button
              type="button"
              className={scope === "ALL" ? "active" : ""}
              onClick={() => switchScope("ALL")}
            >
              全部单据
            </button>
          </div>
          <select
            value={status}
            aria-label="状态筛选"
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
          >
            <option value="">全部状态</option>
            {STATUS_OPTIONS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <select
            value={requestType}
            aria-label="类型筛选"
            onChange={(event) => {
              setRequestType(event.target.value);
              setPage(1);
            }}
          >
            <option value="">全部类型</option>
            {Object.entries(TYPE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>

        {listQuery.error ? (
          <ErrorBlock error={listQuery.error} onRetry={listQuery.reload} />
        ) : listQuery.loading && !listQuery.data ? (
          <LoadingBlock />
        ) : !listQuery.data || listQuery.data.items.length === 0 ? (
          <EmptyState
            title="没有匹配的变更单"
            hint={scope === "MINE" ? "点击右上角「新建变更」发起申请" : "调整筛选条件后再试"}
          />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>单号</th>
                    <th>类型</th>
                    <th>目标对象</th>
                    <th>申请人</th>
                    <th>状态</th>
                    <th>创建时间</th>
                    <th aria-label="详情" />
                  </tr>
                </thead>
                <tbody>
                  {listQuery.data.items.map((item) => (
                    <tr key={item.id}>
                      <td className="mono">{item.request_no}</td>
                      <td>{TYPE_LABELS[item.request_type] ?? item.request_type}</td>
                      <td>
                        <span className="cell-main">
                          {TARGET_LABELS[item.target_type] ?? item.target_type}
                        </span>
                        <span className="cell-sub mono">{item.target_id ?? "—"}</span>
                      </td>
                      <td>{item.applicant?.name ?? "—"}</td>
                      <td>
                        <StatusBadge status={item.status} />
                      </td>
                      <td className="cell-sub">{formatDateTime(item.created_at)}</td>
                      <td>
                        <div className="row-actions">
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={() => {
                              setSelected(item);
                              setAction(null);
                            }}
                          >
                            详情
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              page={page}
              pages={listQuery.data.pages}
              total={listQuery.data.total}
              onChange={setPage}
            />
          </>
        )}
      </section>

      {createOpen ? (
        <Modal
          title="新建变更申请"
          onClose={() => setCreateOpen(false)}
          footer={
            <>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => setCreateOpen(false)}
                disabled={working}
              >
                取消
              </button>
              <button
                type="submit"
                form="change-request-form"
                className="btn btn-primary"
                disabled={working}
              >
                {working ? "提交中…" : "保存草稿"}
              </button>
            </>
          }
        >
          <form id="change-request-form" onSubmit={submitCreate}>
            <div className="form-grid">
              <Field label="变更类型">
                <select
                  value={formType}
                  onChange={(event) => switchType(event.target.value as ChangeRequestType)}
                >
                  {Object.entries(TYPE_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="目标对象类型">
                <select
                  value={formTargetType}
                  onChange={(event) => setFormTargetType(event.target.value)}
                >
                  {Object.entries(TARGET_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </Field>

              {formType === "IP_CHANGE" ? (
                <>
                  <Field label="设备 ID" hint="在设备详情页地址栏中获取">
                    <input
                      value={formDeviceId}
                      onChange={(event) => setFormDeviceId(event.target.value)}
                      placeholder="设备 UUID"
                    />
                  </Field>
                  <Field label="地址段 ID">
                    <input
                      value={formSubnetId}
                      onChange={(event) => setFormSubnetId(event.target.value)}
                      placeholder="地址段 UUID"
                    />
                  </Field>
                  <Field label="新 IP 地址" hint="需位于目标地址段内且未被占用">
                    <input
                      value={formIp}
                      maxLength={45}
                      onChange={(event) => setFormIp(event.target.value)}
                      placeholder="如 10.10.0.20"
                    />
                  </Field>
                </>
              ) : formType === "SUB_EXPANSION" ? (
                <>
                  <Field label="基准地址段 ID" hint="沿用该地址段所在路口网络与 VLAN">
                    <input
                      value={formSubnetId}
                      onChange={(event) => setFormSubnetId(event.target.value)}
                      placeholder="地址段 UUID"
                    />
                  </Field>
                  <Field label="新增设备数">
                    <input
                      type="number"
                      min={1}
                      step={1}
                      value={formDeviceCount}
                      onChange={(event) => setFormDeviceCount(event.target.value)}
                    />
                  </Field>
                  <Field label="扩容系数（%）" hint="留空使用系统参数">
                    <input
                      type="number"
                      min={0}
                      max={100}
                      step={1}
                      value={formGrowthRate}
                      onChange={(event) => setFormGrowthRate(event.target.value)}
                      placeholder="默认"
                    />
                  </Field>
                </>
              ) : (
                <>
                  <Field label="目标对象 ID" hint="如设备或路口网络的 UUID">
                    <input
                      value={formTargetId}
                      onChange={(event) => setFormTargetId(event.target.value)}
                      placeholder="目标对象 UUID"
                    />
                  </Field>
                  <Field label="实施说明" hint="线下执行结果，实施时回填">
                    <input
                      value={formNote}
                      maxLength={500}
                      onChange={(event) => setFormNote(event.target.value)}
                      placeholder="如 调整 VLAN 310 至 320"
                    />
                  </Field>
                </>
              )}

              <Field label="变更原因" hint="至少 2 个字，写入审计日志">
                <input
                  value={formReason}
                  maxLength={1000}
                  onChange={(event) => setFormReason(event.target.value)}
                  placeholder="如 新增电子警察需扩充地址容量"
                />
              </Field>
              <Field label="变更前值（JSON，可选）" hint="用于详情对照，如 {&quot;ip_address&quot;: &quot;10.10.0.2&quot;}">
                <textarea
                  rows={3}
                  value={formBefore}
                  onChange={(event) => setFormBefore(event.target.value)}
                  placeholder='{"ip_address": "10.10.0.2"}'
                />
              </Field>
            </div>
            {formError ? <p className="form-error">{formError}</p> : null}
          </form>
        </Modal>
      ) : null}

      {selected && !action ? (
        <Modal
          title={`变更单 ${selected.request_no}`}
          onClose={() => {
            setSelected(null);
            setAction(null);
          }}
          footer={
            <>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => {
                  setSelected(null);
                  setAction(null);
                }}
              >
                关闭
              </button>
              {actionButtons}
            </>
          }
        >
          <dl className="detail-list">
            <div>
              <dt>状态</dt>
              <dd>
                <StatusBadge status={selected.status} />
              </dd>
            </div>
            <div>
              <dt>变更类型</dt>
              <dd>{TYPE_LABELS[selected.request_type] ?? selected.request_type}</dd>
            </div>
            <div>
              <dt>目标对象</dt>
              <dd className="mono">
                {TARGET_LABELS[selected.target_type] ?? selected.target_type} /{" "}
                {selected.target_id ?? "—"}
              </dd>
            </div>
            <div>
              <dt>申请人</dt>
              <dd>{selected.applicant?.name ?? "—"}</dd>
            </div>
            <div>
              <dt>审批人</dt>
              <dd>{selected.reviewer?.name ?? "—"}</dd>
            </div>
            <div>
              <dt>提交时间</dt>
              <dd>{formatDateTime(selected.created_at)}</dd>
            </div>
            <div>
              <dt>审批时间</dt>
              <dd>{formatDateTime(selected.reviewed_at)}</dd>
            </div>
            <div>
              <dt>实施时间</dt>
              <dd>{formatDateTime(selected.implemented_at)}</dd>
            </div>
            <div>
              <dt>变更原因</dt>
              <dd>{selected.reason}</dd>
            </div>
            <div>
              <dt>审批意见</dt>
              <dd>{selected.review_comment ?? "—"}</dd>
            </div>
            <div>
              <dt>撤销原因</dt>
              <dd>{selected.cancel_reason ?? "—"}</dd>
            </div>
            <div>
              <dt>实施说明</dt>
              <dd>{selected.implementation_note ?? "—"}</dd>
            </div>
          </dl>
          <p className="field-label">变更前</p>
          <pre className="json-block">{JSON.stringify(selected.before_value, null, 2)}</pre>
          <p className="field-label">变更后</p>
          <pre className="json-block">{JSON.stringify(selected.after_value, null, 2)}</pre>
        </Modal>
      ) : null}

      {selected && action ? (
        <Modal
          title={ACTION_TITLES[action]}
          onClose={() => setAction(null)}
          footer={
            <>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => setAction(null)}
                disabled={working}
              >
                取消
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={runAction}
                disabled={working}
              >
                {working ? "处理中…" : ACTION_TITLES[action]}
              </button>
            </>
          }
        >
          <p className="card-empty">{ACTION_HINTS[action]}</p>
          {action !== "submit" ? (
            <Field
              label={
                action === "reject"
                  ? "驳回理由"
                  : action === "cancel"
                    ? "撤销原因"
                    : action === "implement"
                      ? "实施说明"
                      : "审批意见（可选）"
              }
            >
              <textarea
                rows={3}
                maxLength={1000}
                autoFocus
                value={comment}
                onChange={(event) => setComment(event.target.value)}
              />
            </Field>
          ) : null}
          {actionError ? <p className="form-error">{actionError}</p> : null}
        </Modal>
      ) : null}
    </div>
  );
}
