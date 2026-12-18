import { useState, type ReactNode } from "react";

import { formatNumber, formatPercent } from "../utils/format";

const STATUS_LABELS: Record<string, string> = {
  PLANNING: "规划中",
  PLANNED: "待实施",
  PENDING_NETWORK: "待网络实施",
  ACTIVE: "已启用",
  SUSPENDED: "已暂停",
  DISABLED: "已停用",
  AVAILABLE: "可用",
  IN_USE: "使用中",
  RESERVED: "保留",
  RELEASED: "已释放",
  ONLINE: "在线",
  OFFLINE: "离线",
  FAULT: "故障",
  RETIRED: "已退役",
  SUCCESS: "成功",
  RUNNING: "执行中",
  UPLOADED: "已上传",
  VALIDATING: "校验中",
  READY: "待提交",
  COMMITTING: "提交中",
  COMMITTED: "已提交",
  FAILED: "校验未通过",
  ROLLED_BACK: "已回滚",
  ERROR: "错误",
  WARNING: "提示",
  DRAFT: "草稿",
  PENDING: "待审批",
  APPROVED: "审批通过",
  REJECTED: "已驳回",
  IMPLEMENTED: "已实施",
  CANCELLED: "已取消",
};

export function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status;
}

export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge badge-${status.toLowerCase()}`}>{statusLabel(status)}</span>;
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header">
      <div>
        <h1>{title}</h1>
        {subtitle ? <p className="page-subtitle">{subtitle}</p> : null}
      </div>
      {actions ? <div className="page-actions">{actions}</div> : null}
    </header>
  );
}

export function ProgressBar({ value, showLabel = true }: { value: number; showLabel?: boolean }) {
  const ratio = Math.max(0, Math.min(value, 1));
  const tone = ratio >= 0.9 ? "danger" : ratio >= 0.75 ? "warn" : "brand";
  return (
    <div className="progress">
      <div className={`progress-track progress-${tone}`}>
        <div className="progress-fill" style={{ width: `${Math.max(ratio * 100, 2)}%` }} />
      </div>
      {showLabel ? <span className="progress-label">{formatPercent(ratio)}</span> : null}
    </div>
  );
}

export function Pagination({
  page,
  pages,
  total,
  onChange,
}: {
  page: number;
  pages: number;
  total: number;
  onChange: (page: number) => void;
}) {
  return (
    <div className="pagination">
      <span className="pagination-total">共 {formatNumber(total)} 条</span>
      <div className="pagination-controls">
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={page <= 1}
          onClick={() => onChange(page - 1)}
        >
          上一页
        </button>
        <span className="pagination-page">
          第 {page} / {Math.max(pages, 1)} 页
        </span>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          disabled={page >= pages}
          onClick={() => onChange(page + 1)}
        >
          下一页
        </button>
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  hint,
  action,
}: {
  title: string;
  hint?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <p className="empty-title">{title}</p>
      {hint ? <p className="empty-hint">{hint}</p> : null}
      {action ? <div className="empty-action">{action}</div> : null}
    </div>
  );
}

export function LoadingBlock({ label = "加载中…" }: { label?: string }) {
  return <div className="loading-block">{label}</div>;
}

export function ErrorBlock({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div className="error-block">
      <p>{error.message}</p>
      {onRetry ? (
        <button type="button" className="btn btn-ghost btn-sm" onClick={onRetry}>
          重试
        </button>
      ) : null}
    </div>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint ? <span className="field-hint">{hint}</span> : null}
    </label>
  );
}

export function MetaItem({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="meta-item">
      <span className="meta-label">{label}</span>
      <span className="meta-value">{children}</span>
    </div>
  );
}

export function Modal({
  title,
  onClose,
  children,
  footer,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="modal-backdrop" role="presentation" onClick={onClose}>
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(event) => event.stopPropagation()}
      >
        <header className="modal-header">
          <h2>{title}</h2>
          <button type="button" className="modal-close" aria-label="关闭" onClick={onClose}>
            ×
          </button>
        </header>
        <div className="modal-body">{children}</div>
        {footer ? <footer className="modal-footer">{footer}</footer> : null}
      </div>
    </div>
  );
}

export function ReasonModal({
  title,
  label,
  placeholder,
  confirmText = "确认",
  working = false,
  onCancel,
  onConfirm,
}: {
  title: string;
  label: string;
  placeholder?: string;
  confirmText?: string;
  working?: boolean;
  onCancel: () => void;
  onConfirm: (reason: string) => void;
}) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  function submit() {
    const trimmed = reason.trim();
    if (trimmed.length < 2) {
      setError("请填写至少 2 个字的原因，将写入审计日志");
      return;
    }
    onConfirm(trimmed);
  }

  return (
    <Modal
      title={title}
      onClose={onCancel}
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onCancel} disabled={working}>
            取消
          </button>
          <button type="button" className="btn btn-primary" onClick={submit} disabled={working}>
            {working ? "处理中…" : confirmText}
          </button>
        </>
      }
    >
      <Field label={label} hint="原因会记录到审计日志，便于后续追溯">
        <input
          value={reason}
          maxLength={500}
          autoFocus
          placeholder={placeholder}
          onChange={(event) => setReason(event.target.value)}
        />
      </Field>
      {error ? <p className="form-error">{error}</p> : null}
    </Modal>
  );
}
