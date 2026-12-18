import { useState, type FormEvent } from "react";

import { apiGet } from "../api/client";
import type { AuditLogItem, Page } from "../api/types";
import { useQuery } from "../api/useQuery";
import { OPERATION_ROLES, useAuth } from "../auth/AuthProvider";
import {
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  Modal,
  PageHeader,
  Pagination,
} from "../components/ui";
import { formatDateTime } from "../utils/format";

const PAGE_SIZE = 20;

const OPERATION_LABELS: Record<string, string> = {
  CREATE: "新建",
  UPDATE: "更新",
  DELETE: "删除",
  EXPAND: "扩容",
  IMPORT: "导入",
  EXPORT: "导出",
  APPROVE: "审批",
  LOGIN: "登录",
  LOGOUT: "登出",
};

const BUSINESS_LABELS: Record<string, string> = {
  subnet: "地址段",
  pool: "地址池",
  vlan: "VLAN",
  intersection: "路口",
  device: "设备",
  device_ip: "设备 IP",
  ip_reservation: "保留地址",
  system_config: "系统参数",
  import_job: "导入任务",
};

function toIso(value: string): string | undefined {
  if (!value) {
    return undefined;
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

function summarize(value: unknown): string {
  if (value === null || value === undefined) {
    return "—";
  }
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return `${value.length} 项变更`;
  }
  return Object.keys(value as Record<string, unknown>).join(", ");
}

export default function AuditLogsPage() {
  const { hasAnyRole } = useAuth();
  const canView = hasAnyRole(OPERATION_ROLES);
  const [operatorInput, setOperatorInput] = useState("");
  const [operator, setOperator] = useState("");
  const [operationType, setOperationType] = useState("");
  const [businessType, setBusinessType] = useState("");
  const [startedAt, setStartedAt] = useState("");
  const [endedAt, setEndedAt] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<AuditLogItem | null>(null);

  const listQuery = useQuery(
    () =>
      canView
        ? apiGet<Page<AuditLogItem>>("/audit-logs", {
            operator,
            operation_type: operationType,
            business_type: businessType,
            started_at: toIso(startedAt),
            ended_at: toIso(endedAt),
            page,
            page_size: PAGE_SIZE,
          })
        : Promise.resolve(null),
    [canView, operator, operationType, businessType, startedAt, endedAt, page],
  );

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setOperator(operatorInput.trim());
    setPage(1);
  }

  if (!canView) {
    return (
      <div className="page">
        <PageHeader title="审计日志" subtitle="记录关键业务变更与操作人" />
        <div className="card">
          <p className="card-empty">当前账号无审计日志查看权限，需 OPS 及以上角色</p>
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <PageHeader title="审计日志" subtitle="按操作人、类型与时间范围追溯业务变更" />

      <section className="card">
        <form className="toolbar toolbar-wrap" onSubmit={applyFilters}>
          <input
            className="toolbar-input"
            value={operatorInput}
            onChange={(event) => setOperatorInput(event.target.value)}
            placeholder="操作人账号，支持模糊匹配"
            aria-label="操作人"
          />
          <select
            value={operationType}
            onChange={(event) => {
              setOperationType(event.target.value);
              setPage(1);
            }}
            aria-label="操作类型"
          >
            <option value="">全部操作</option>
            {Object.entries(OPERATION_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <select
            value={businessType}
            onChange={(event) => {
              setBusinessType(event.target.value);
              setPage(1);
            }}
            aria-label="业务类型"
          >
            <option value="">全部业务</option>
            {Object.entries(BUSINESS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <input
            type="datetime-local"
            value={startedAt}
            onChange={(event) => {
              setStartedAt(event.target.value);
              setPage(1);
            }}
            aria-label="起始时间"
          />
          <input
            type="datetime-local"
            value={endedAt}
            onChange={(event) => {
              setEndedAt(event.target.value);
              setPage(1);
            }}
            aria-label="结束时间"
          />
          <button type="submit" className="btn btn-ghost">
            查询
          </button>
        </form>

        {listQuery.error ? (
          <ErrorBlock error={listQuery.error} onRetry={listQuery.reload} />
        ) : listQuery.loading && !listQuery.data ? (
          <LoadingBlock />
        ) : !listQuery.data || listQuery.data.items.length === 0 ? (
          <EmptyState title="没有匹配的审计记录" hint="调整筛选条件后再试" />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>时间</th>
                    <th>操作人</th>
                    <th>操作</th>
                    <th>业务对象</th>
                    <th>原因</th>
                    <th>变更内容</th>
                    <th aria-label="详情" />
                  </tr>
                </thead>
                <tbody>
                  {listQuery.data.items.map((log) => (
                    <tr key={log.id}>
                      <td className="cell-sub">{formatDateTime(log.created_at)}</td>
                      <td>{log.operator_name ?? "—"}</td>
                      <td>{OPERATION_LABELS[log.operation_type] ?? log.operation_type}</td>
                      <td>
                        <span className="cell-main">
                          {BUSINESS_LABELS[log.business_type] ?? log.business_type}
                        </span>
                        <span className="cell-sub mono">{log.business_id}</span>
                      </td>
                      <td className="cell-sub">{log.operation_reason ?? "—"}</td>
                      <td className="cell-sub">{summarize(log.new_value)}</td>
                      <td>
                        <div className="row-actions">
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            onClick={() => setSelected(log)}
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

      {selected ? (
        <Modal title="审计详情" onClose={() => setSelected(null)}>
          <dl className="detail-list">
            <div>
              <dt>操作时间</dt>
              <dd>{formatDateTime(selected.created_at)}</dd>
            </div>
            <div>
              <dt>操作人</dt>
              <dd>{selected.operator_name ?? "—"}</dd>
            </div>
            <div>
              <dt>操作类型</dt>
              <dd>{OPERATION_LABELS[selected.operation_type] ?? selected.operation_type}</dd>
            </div>
            <div>
              <dt>业务对象</dt>
              <dd className="mono">
                {selected.business_type} / {selected.business_id}
              </dd>
            </div>
            <div>
              <dt>操作原因</dt>
              <dd>{selected.operation_reason ?? "—"}</dd>
            </div>
            <div>
              <dt>请求标识</dt>
              <dd className="mono">{selected.request_id ?? "—"}</dd>
            </div>
          </dl>
          <p className="field-label">变更前</p>
          <pre className="json-block">{JSON.stringify(selected.old_value, null, 2)}</pre>
          <p className="field-label">变更后</p>
          <pre className="json-block">{JSON.stringify(selected.new_value, null, 2)}</pre>
        </Modal>
      ) : null}
    </div>
  );
}
