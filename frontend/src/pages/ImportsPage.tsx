import { useState, type FormEvent } from "react";

import { apiDownload, apiGet, apiPost, apiUpload, errorMessage } from "../api/client";
import type {
  ImportJobDetail,
  ImportJobSummary,
  ImportMode,
  ImportSectionSummary,
  Page,
} from "../api/types";
import { useQuery } from "../api/useQuery";
import { PLANNING_ROLES, useAuth } from "../auth/AuthProvider";
import {
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  MetaItem,
  PageHeader,
  Pagination,
  StatusBadge,
} from "../components/ui";
import { formatDateTime, formatNumber } from "../utils/format";

const PAGE_SIZE = 10;

const MODE_LABELS: Record<ImportMode, string> = {
  CREATE: "仅新增（CREATE）",
  UPDATE: "仅更新（UPDATE）",
  INCREMENTAL: "增量（INCREMENTAL）",
};

function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function formatSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function ImportsPage() {
  const { hasAnyRole } = useAuth();
  const canImport = hasAnyRole(PLANNING_ROLES);

  const [mode, setMode] = useState<ImportMode>("CREATE");
  const [file, setFile] = useState<File | null>(null);
  const [job, setJob] = useState<ImportJobDetail | null>(null);
  const [page, setPage] = useState(1);
  const [uploading, setUploading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const historyQuery = useQuery(
    () => apiGet<Page<ImportJobSummary>>("/imports", { page, page_size: PAGE_SIZE }),
    [page],
  );

  async function handleTemplate() {
    setActionError(null);
    try {
      const { blob, filename } = await apiDownload("/imports/template");
      saveBlob(blob, filename ?? "intersection-import-template.xlsx");
    } catch (reason) {
      setActionError(errorMessage(reason));
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setActionError("请先选择 .xlsx 文件");
      return;
    }
    const formData = new FormData();
    formData.append("file", file);
    formData.append("mode", mode);
    setUploading(true);
    setActionError(null);
    try {
      const detail = await apiUpload<ImportJobDetail>("/imports", formData);
      setJob(detail);
      historyQuery.reload();
    } catch (reason) {
      setActionError(errorMessage(reason));
    } finally {
      setUploading(false);
    }
  }

  async function handleCommit() {
    if (!job) {
      return;
    }
    if (!window.confirm(`确认提交导入任务 ${job.job_no}？提交失败会整体回滚。`)) {
      return;
    }
    setBusy(true);
    setActionError(null);
    try {
      const detail = await apiPost<ImportJobDetail>(`/imports/${job.id}/commit`);
      setJob(detail);
      historyQuery.reload();
    } catch (reason) {
      setActionError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function handleReport(target: ImportJobDetail) {
    setActionError(null);
    try {
      const { blob, filename } = await apiDownload(`/imports/${target.id}/error-report`);
      saveBlob(blob, filename ?? `import-errors-${target.job_no}.csv`);
    } catch (reason) {
      setActionError(errorMessage(reason));
    }
  }

  async function openJob(item: ImportJobSummary) {
    setBusy(true);
    setActionError(null);
    try {
      setJob(await apiGet<ImportJobDetail>(`/imports/${item.id}`));
    } catch (reason) {
      setActionError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  const sections = [job?.sections.intersections, job?.sections.devices].filter(
    (section): section is ImportSectionSummary => Boolean(section),
  );

  return (
    <div className="page">
      <PageHeader
        title="批量导入"
        subtitle="使用 Excel 模板批量维护路口与设备：先预校验，再原子提交，失败整体回滚"
        actions={
          <button type="button" className="btn btn-ghost" onClick={handleTemplate}>
            下载导入模板
          </button>
        }
      />

      {actionError ? <p className="notice notice-info">{actionError}</p> : null}

      {canImport ? (
        <section className="card">
          <header className="card-header">
            <div>
              <h3>上传 Excel</h3>
              <p>支持 .xlsx，单文件不超过 10MB；上传后立即生成校验结果，不会写入业务数据</p>
            </div>
          </header>
          <form className="toolbar" onSubmit={handleUpload}>
            <input
              type="file"
              accept=".xlsx"
              aria-label="选择 Excel 文件"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
            <select
              value={mode}
              aria-label="导入模式"
              onChange={(event) => setMode(event.target.value as ImportMode)}
            >
              {Object.entries(MODE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <button type="submit" className="btn btn-primary" disabled={uploading}>
              {uploading ? "校验中…" : "上传并预校验"}
            </button>
          </form>
        </section>
      ) : (
        <p className="notice notice-info">当前账号为只读角色，可下载模板和查看导入历史，但不能上传或提交。</p>
      )}

      {busy && !job ? <LoadingBlock label="加载任务详情…" /> : null}

      {job ? (
        <section className="section">
          <div className="section-header">
            <h2>当前任务</h2>
            <span className="inline-meta">
              <StatusBadge status={job.status} />
              <span className="cell-sub">
                {job.job_no} · {job.file_name}（{formatSize(job.file_size)}）
              </span>
            </span>
          </div>
          <article className="card">
            {job.message ? (
              <p className={`notice ${job.status === "COMMITTED" || job.status === "READY" ? "notice-success" : "notice-info"}`}>
                {job.message}
              </p>
            ) : null}
            <div className="meta-grid">
              <MetaItem label="导入模式">{MODE_LABELS[job.mode]}</MetaItem>
              <MetaItem label="数据行">{formatNumber(job.total_rows)}</MetaItem>
              <MetaItem label="有效行">{formatNumber(job.valid_rows)}</MetaItem>
              <MetaItem label="错误行">{formatNumber(job.error_rows)}</MetaItem>
              <MetaItem label="提示行">{formatNumber(job.warning_rows)}</MetaItem>
              <MetaItem label="提交人">{job.created_by ?? "—"}</MetaItem>
              <MetaItem label="上传时间">{formatDateTime(job.created_at)}</MetaItem>
              <MetaItem label="完成时间">{formatDateTime(job.finished_at)}</MetaItem>
            </div>

            <div className="row-actions">
              {job.can_commit && canImport ? (
                <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={handleCommit}>
                  {busy ? "提交中…" : "提交导入"}
                </button>
              ) : null}
              {job.error_total > 0 ? (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => handleReport(job)}
                >
                  下载错误报告（{formatNumber(job.error_total)}）
                </button>
              ) : null}
            </div>

            {sections.length > 0 ? (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>工作表</th>
                      <th className="align-right">数据行</th>
                      <th className="align-right">有效</th>
                      <th className="align-right">新增</th>
                      <th className="align-right">更新</th>
                      <th className="align-right">错误</th>
                      <th className="align-right">提示</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sections.map((section) => (
                      <tr key={section.sheet}>
                        <td>{section.sheet}</td>
                        <td className="align-right mono">{formatNumber(section.rows)}</td>
                        <td className="align-right mono">{formatNumber(section.valid)}</td>
                        <td className="align-right mono">{formatNumber(section.create)}</td>
                        <td className="align-right mono">{formatNumber(section.update)}</td>
                        <td className="align-right mono">{formatNumber(section.errors)}</td>
                        <td className="align-right mono">{formatNumber(section.warnings)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </article>

          {job.errors.length > 0 ? (
            <article className="card">
              <header className="card-header">
                <div>
                  <h3>校验明细</h3>
                  <p>
                    共 {formatNumber(job.error_total)} 条，当前展示前 {formatNumber(job.errors.length)} 条
                  </p>
                </div>
              </header>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>工作表</th>
                      <th className="align-right">行号</th>
                      <th>列</th>
                      <th>级别</th>
                      <th>错误码</th>
                      <th>说明</th>
                      <th>原始值</th>
                    </tr>
                  </thead>
                  <tbody>
                    {job.errors.map((item) => (
                      <tr key={item.id}>
                        <td>{item.sheet_name}</td>
                        <td className="align-right mono">{item.row_number}</td>
                        <td>{item.column_name ?? "—"}</td>
                        <td>
                          <StatusBadge status={item.severity} />
                        </td>
                        <td className="mono cell-sub">{item.error_code}</td>
                        <td>{item.message}</td>
                        <td className="mono cell-sub">{item.raw_value ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </article>
          ) : null}
        </section>
      ) : null}

      <section className="section">
        <div className="section-header">
          <h2>导入历史</h2>
          <span className="cell-sub">每次上传都会留存校验结果与错误报告</span>
        </div>
        <article className="card">
          {historyQuery.error ? (
            <ErrorBlock error={historyQuery.error} onRetry={historyQuery.reload} />
          ) : historyQuery.loading && !historyQuery.data ? (
            <LoadingBlock />
          ) : !historyQuery.data || historyQuery.data.items.length === 0 ? (
            <EmptyState title="还没有导入任务" hint="下载模板填写后上传，即可在这里查看校验与提交记录" />
          ) : (
            <>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>任务编号</th>
                      <th>文件</th>
                      <th>模式</th>
                      <th>状态</th>
                      <th className="align-right">有效 / 错误 / 提示</th>
                      <th>提交人</th>
                      <th>创建时间</th>
                      <th className="align-right">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {historyQuery.data.items.map((item) => (
                      <tr key={item.id}>
                        <td className="mono">{item.job_no}</td>
                        <td>
                          <span className="cell-main">{item.file_name}</span>
                          <span className="cell-sub">{formatSize(item.file_size)}</span>
                        </td>
                        <td>{MODE_LABELS[item.mode]}</td>
                        <td>
                          <StatusBadge status={item.status} />
                        </td>
                        <td className="align-right mono">
                          {formatNumber(item.valid_rows)} / {formatNumber(item.error_rows)} /{" "}
                          {formatNumber(item.warning_rows)}
                        </td>
                        <td>{item.created_by ?? "—"}</td>
                        <td className="cell-sub">{formatDateTime(item.created_at)}</td>
                        <td className="align-right">
                          <button
                            type="button"
                            className="btn btn-link btn-sm"
                            disabled={busy}
                            onClick={() => openJob(item)}
                          >
                            查看
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                page={page}
                pages={historyQuery.data.pages}
                total={historyQuery.data.total}
                onChange={setPage}
              />
            </>
          )}
        </article>
      </section>
    </div>
  );
}
