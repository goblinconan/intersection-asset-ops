import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { apiGet, apiPost, errorMessage } from "../api/client";
import type { Options, IntersectionSummary, Page } from "../api/types";
import { useQuery } from "../api/useQuery";
import { PLANNING_ROLES, useAuth } from "../auth/AuthProvider";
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
import { formatDateTime, formatNumber } from "../utils/format";

const PAGE_SIZE = 20;

export default function IntersectionsPage() {
  const { hasAnyRole } = useAuth();
  const navigate = useNavigate();
  const canPlan = hasAnyRole(PLANNING_ROLES);

  const [keywordInput, setKeywordInput] = useState("");
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState("");
  const [regionId, setRegionId] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);

  const optionsQuery = useQuery(() => apiGet<Options>("/options"), []);
  const listQuery = useQuery(
    () =>
      apiGet<Page<IntersectionSummary>>("/intersections", {
        keyword,
        status,
        region_id: regionId,
        page,
        page_size: PAGE_SIZE,
      }),
    [keyword, status, regionId, page],
  );

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setKeyword(keywordInput.trim());
    setPage(1);
  }

  const pages = listQuery.data?.pages ?? 0;

  return (
    <div className="page">
      <PageHeader
        title="路口管理"
        subtitle="查询路口基础信息、所属区域与地址资源规模"
        actions={
          canPlan ? (
            <button type="button" className="btn btn-primary" onClick={() => setCreating(true)}>
              新建路口
            </button>
          ) : null
        }
      />

      <section className="card">
        <form className="toolbar" onSubmit={applyFilters}>
          <input
            className="toolbar-input"
            value={keywordInput}
            onChange={(event) => setKeywordInput(event.target.value)}
            placeholder="按编码或名称搜索"
            aria-label="路口关键字"
          />
          <select
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
            aria-label="路口状态"
          >
            <option value="">全部状态</option>
            <option value="PLANNING">规划中</option>
            <option value="ACTIVE">已启用</option>
            <option value="SUSPENDED">已暂停</option>
            <option value="DISABLED">已停用</option>
          </select>
          <select
            value={regionId}
            onChange={(event) => {
              setRegionId(event.target.value);
              setPage(1);
            }}
            aria-label="所属区域"
          >
            <option value="">全部区域</option>
            {(optionsQuery.data?.regions ?? []).map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </select>
          <button type="submit" className="btn btn-ghost">
            查询
          </button>
          {(keyword || status || regionId) && (
            <button
              type="button"
              className="btn btn-link"
              onClick={() => {
                setKeyword("");
                setKeywordInput("");
                setStatus("");
                setRegionId("");
                setPage(1);
              }}
            >
              清空
            </button>
          )}
        </form>

        {listQuery.error ? (
          <ErrorBlock error={listQuery.error} onRetry={listQuery.reload} />
        ) : listQuery.loading && !listQuery.data ? (
          <LoadingBlock />
        ) : !listQuery.data || listQuery.data.items.length === 0 ? (
          <EmptyState
            title="没有匹配的路口"
            hint="调整筛选条件，或新建一个路口后开始自动规划"
          />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>路口编码</th>
                    <th>名称</th>
                    <th>所属区域</th>
                    <th>状态</th>
                    <th className="align-right">网络</th>
                    <th className="align-right">地址段</th>
                    <th className="align-right">设备</th>
                    <th>更新时间</th>
                    <th className="align-right">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {listQuery.data.items.map((item) => (
                    <tr key={item.id}>
                      <td className="mono">
                        <Link className="link" to={`/intersections/${item.id}`}>
                          {item.code}
                        </Link>
                      </td>
                      <td>
                        <span className="cell-main">{item.name}</span>
                        {item.description ? <span className="cell-sub">{item.description}</span> : null}
                      </td>
                      <td>{item.region?.name ?? "—"}</td>
                      <td>
                        <StatusBadge status={item.status} />
                      </td>
                      <td className="align-right mono">{formatNumber(item.network_count)}</td>
                      <td className="align-right mono">{formatNumber(item.subnet_count)}</td>
                      <td className="align-right mono">{formatNumber(item.device_count)}</td>
                      <td className="cell-sub">{formatDateTime(item.updated_at)}</td>
                      <td className="align-right">
                        <div className="row-actions">
                          <Link className="btn btn-link btn-sm" to={`/intersections/${item.id}`}>
                            详情
                          </Link>
                          {canPlan ? (
                            <Link
                              className="btn btn-link btn-sm"
                              to={`/planning?intersection=${item.id}`}
                            >
                              规划
                            </Link>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pages={pages} total={listQuery.data.total} onChange={setPage} />
          </>
        )}
      </section>

      {creating ? (
        <CreateIntersectionModal
          regions={optionsQuery.data?.regions ?? []}
          onClose={() => setCreating(false)}
          onCreated={(intersection) => {
            setCreating(false);
            navigate(`/intersections/${intersection.id}`);
          }}
        />
      ) : null}
    </div>
  );
}

function CreateIntersectionModal({
  regions,
  onClose,
  onCreated,
}: {
  regions: Options["regions"];
  onClose: () => void;
  onCreated: (intersection: IntersectionSummary) => void;
}) {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [regionId, setRegionId] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const created = await apiPost<IntersectionSummary>("/intersections", {
        code: code.trim(),
        name: name.trim(),
        region_id: regionId || null,
        description: description.trim() || null,
      });
      onCreated(created);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      title="新建路口"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            取消
          </button>
          <button type="submit" form="create-intersection" className="btn btn-primary" disabled={submitting}>
            {submitting ? "提交中…" : "创建路口"}
          </button>
        </>
      }
    >
      <form id="create-intersection" className="form-grid" onSubmit={handleSubmit}>
        <Field label="路口编码">
          <input
            value={code}
            onChange={(event) => setCode(event.target.value)}
            placeholder="如 TJ-HP-0001"
            required
            minLength={2}
            maxLength={50}
            pattern="[A-Za-z0-9_-]+"
          />
        </Field>
        <Field label="路口名称">
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="如 南京路与曲阜道交口"
            required
            minLength={2}
            maxLength={200}
          />
        </Field>
        <Field label="所属区域">
          <select value={regionId} onChange={(event) => setRegionId(event.target.value)}>
            <option value="">暂不指定</option>
            {regions.map((region) => (
              <option key={region.id} value={region.id}>
                {region.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="说明">
          <textarea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            rows={3}
            maxLength={500}
            placeholder="路口位置、建设单位等补充信息"
          />
        </Field>
        {error ? <p className="form-error">{error}</p> : null}
      </form>
    </Modal>
  );
}
