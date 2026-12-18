import { useState } from "react";

import { apiGet, apiPatch, errorMessage } from "../api/client";
import type { BackupRecordItem, Page, SystemConfigItem } from "../api/types";
import { useQuery } from "../api/useQuery";
import { OPERATION_ROLES, useAuth } from "../auth/AuthProvider";
import {
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  PageHeader,
  Pagination,
  StatusBadge,
} from "../components/ui";
import { formatDateTime } from "../utils/format";

const PAGE_SIZE = 20;

const BACKUP_TYPE_LABELS: Record<string, string> = {
  FULL: "全量备份",
  DIFF: "差异备份",
  INCR: "增量备份",
  WAL_ARCHIVE: "WAL 归档",
  EXCEL_SNAPSHOT: "Excel 快照",
  CONFIG: "配置备份",
};

function formatBytes(bytes: number | null): string {
  if (bytes === null || bytes === undefined) {
    return "—";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

function displayValue(config: SystemConfigItem): string {
  if (config.value_type === "JSON") {
    return JSON.stringify(config.value, null, 2);
  }
  return config.value === null || config.value === undefined ? "" : String(config.value);
}

export default function SystemSettingsPage() {
  const { hasAnyRole } = useAuth();
  const canManage = hasAnyRole(OPERATION_ROLES);

  const configsQuery = useQuery(
    () => (canManage ? apiGet<{ items: SystemConfigItem[] }>("/system/configs") : Promise.resolve(null)),
    [canManage],
  );
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const [configError, setConfigError] = useState<string | null>(null);
  const [configNotice, setConfigNotice] = useState<string | null>(null);

  const [backupType, setBackupType] = useState("");
  const [backupStatus, setBackupStatus] = useState("");
  const [backupPage, setBackupPage] = useState(1);
  const backupsQuery = useQuery(
    () =>
      canManage
        ? apiGet<Page<BackupRecordItem>>("/system/backups", {
            backup_type: backupType,
            status: backupStatus,
            page: backupPage,
            page_size: PAGE_SIZE,
          })
        : Promise.resolve(null),
    [canManage, backupType, backupStatus, backupPage],
  );

  if (!canManage) {
    return (
      <div className="page">
        <PageHeader title="系统设置" subtitle="系统参数与备份记录" />
        <div className="card">
          <p className="card-empty">当前账号无系统管理权限，需 OPS 及以上角色</p>
        </div>
      </div>
    );
  }

  function parseDraft(config: SystemConfigItem, raw: string): unknown {
    switch (config.value_type) {
      case "INT": {
        const value = Number(raw);
        if (raw.trim() === "" || !Number.isInteger(value)) {
          throw new Error("请输入整数");
        }
        return value;
      }
      case "NUMBER": {
        const value = Number(raw);
        if (raw.trim() === "" || Number.isNaN(value)) {
          throw new Error("请输入数值");
        }
        return value;
      }
      case "BOOL":
        return raw === "true";
      case "JSON": {
        if (raw.trim() === "") {
          throw new Error("请输入 JSON 值");
        }
        try {
          return JSON.parse(raw);
        } catch {
          throw new Error("JSON 格式不合法，请检查括号与引号");
        }
      }
      default:
        return raw;
    }
  }

  async function saveConfig(config: SystemConfigItem) {
    setConfigError(null);
    setConfigNotice(null);
    const raw = drafts[config.key] ?? displayValue(config);
    let value: unknown;
    try {
      value = parseDraft(config, raw);
    } catch (failure) {
      setConfigError(`${config.key}：${errorMessage(failure)}`);
      return;
    }
    setSavingKey(config.key);
    try {
      await apiPatch(`/system/configs/${encodeURIComponent(config.key)}`, { value });
      setConfigNotice(`参数 ${config.key} 已更新`);
      setDrafts((current) => {
        const next = { ...current };
        delete next[config.key];
        return next;
      });
      configsQuery.reload();
    } catch (failure) {
      setConfigError(errorMessage(failure));
    } finally {
      setSavingKey(null);
    }
  }

  const configs = configsQuery.data?.items ?? [];

  return (
    <div className="page">
      <PageHeader title="系统设置" subtitle="规划规则参数与备份执行记录，参数变更写入审计日志" />

      {configNotice ? <div className="notice notice-success">{configNotice}</div> : null}
      {configError ? <div className="notice notice-error">{configError}</div> : null}

      <section className="section">
        <div className="section-header">
          <h2>系统参数</h2>
          <span className="cell-sub">只读参数由部署配置维护，不允许在线修改</span>
        </div>
        <div className="card">
          {configsQuery.error ? (
            <ErrorBlock error={configsQuery.error} onRetry={configsQuery.reload} />
          ) : configsQuery.loading && !configsQuery.data ? (
            <LoadingBlock />
          ) : configs.length === 0 ? (
            <EmptyState title="暂无系统参数" hint="执行种子脚本后可见默认参数" />
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>参数</th>
                    <th>说明</th>
                    <th>类型</th>
                    <th>取值</th>
                    <th>最近更新</th>
                    <th aria-label="操作" />
                  </tr>
                </thead>
                <tbody>
                  {configs.map((config) => (
                    <tr key={config.key}>
                      <td className="mono">{config.key}</td>
                      <td className="cell-sub">
                        {config.description ?? "—"}
                        {config.editable ? null : (
                          <span className="badge badge-disabled">只读</span>
                        )}
                      </td>
                      <td className="cell-sub">{config.value_type}</td>
                      <td>
                        {config.editable ? (
                          config.value_type === "JSON" ? (
                            <textarea
                              rows={3}
                              value={drafts[config.key] ?? displayValue(config)}
                              onChange={(event) =>
                                setDrafts((current) => ({
                                  ...current,
                                  [config.key]: event.target.value,
                                }))
                              }
                            />
                          ) : config.value_type === "BOOL" ? (
                            <select
                              value={drafts[config.key] ?? displayValue(config)}
                              onChange={(event) =>
                                setDrafts((current) => ({
                                  ...current,
                                  [config.key]: event.target.value,
                                }))
                              }
                            >
                              <option value="true">是</option>
                              <option value="false">否</option>
                            </select>
                          ) : (
                            <input
                              type={
                                config.value_type === "INT" || config.value_type === "NUMBER"
                                  ? "number"
                                  : "text"
                              }
                              value={drafts[config.key] ?? displayValue(config)}
                              onChange={(event) =>
                                setDrafts((current) => ({
                                  ...current,
                                  [config.key]: event.target.value,
                                }))
                              }
                            />
                          )
                        ) : (
                          <span className="mono">{displayValue(config)}</span>
                        )}
                      </td>
                      <td className="cell-sub">
                        {config.updated_by ?? "—"}
                        <span>{formatDateTime(config.updated_at)}</span>
                      </td>
                      <td>
                        {config.editable ? (
                          <div className="row-actions">
                            <button
                              type="button"
                              className="btn btn-ghost btn-sm"
                              onClick={() => saveConfig(config)}
                              disabled={savingKey === config.key}
                            >
                              {savingKey === config.key ? "保存中…" : "保存"}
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
          <h2>备份记录</h2>
          <span className="cell-sub">备份由运维脚本执行，平台展示执行结果与留存位置</span>
        </div>
        <div className="card">
          <div className="toolbar toolbar-wrap">
            <select
              value={backupType}
              onChange={(event) => {
                setBackupType(event.target.value);
                setBackupPage(1);
              }}
              aria-label="备份类型"
            >
              <option value="">全部类型</option>
              {Object.entries(BACKUP_TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <select
              value={backupStatus}
              onChange={(event) => {
                setBackupStatus(event.target.value);
                setBackupPage(1);
              }}
              aria-label="备份状态"
            >
              <option value="">全部状态</option>
              <option value="RUNNING">执行中</option>
              <option value="SUCCESS">成功</option>
              <option value="FAILED">失败</option>
            </select>
          </div>

          {backupsQuery.error ? (
            <ErrorBlock error={backupsQuery.error} onRetry={backupsQuery.reload} />
          ) : backupsQuery.loading && !backupsQuery.data ? (
            <LoadingBlock />
          ) : !backupsQuery.data || backupsQuery.data.items.length === 0 ? (
            <EmptyState title="暂无备份记录" hint="运维脚本执行备份后在此查看结果" />
          ) : (
            <>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>类型</th>
                      <th>状态</th>
                      <th>开始时间</th>
                      <th>结束时间</th>
                      <th>大小</th>
                      <th>存储位置</th>
                      <th>触发人</th>
                      <th>说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    {backupsQuery.data.items.map((record) => (
                      <tr key={record.id}>
                        <td>{BACKUP_TYPE_LABELS[record.backup_type] ?? record.backup_type}</td>
                        <td>
                          <StatusBadge status={record.status} />
                        </td>
                        <td className="cell-sub">{formatDateTime(record.started_at)}</td>
                        <td className="cell-sub">{formatDateTime(record.finished_at)}</td>
                        <td className="mono">{formatBytes(record.size_bytes)}</td>
                        <td className="mono cell-sub">{record.storage_path ?? "—"}</td>
                        <td className="cell-sub">{record.triggered_by ?? "—"}</td>
                        <td className="cell-sub">{record.message ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={backupPage}
                pages={backupsQuery.data.pages}
                total={backupsQuery.data.total}
                onChange={setBackupPage}
              />
            </>
          )}
        </div>
      </section>
    </div>
  );
}
