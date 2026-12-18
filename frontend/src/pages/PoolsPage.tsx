import { useState, type FormEvent } from "react";

import { apiGet, apiPost, errorMessage } from "../api/client";
import type { Options, Page, PoolSummary } from "../api/types";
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
  ProgressBar,
  StatusBadge,
} from "../components/ui";
import { formatNumber } from "../utils/format";

const PAGE_SIZE = 20;

export default function PoolsPage() {
  const { hasAnyRole } = useAuth();
  const canPlan = hasAnyRole(PLANNING_ROLES);
  const [keywordInput, setKeywordInput] = useState("");
  const [keyword, setKeyword] = useState("");
  const [domainId, setDomainId] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);

  const optionsQuery = useQuery(() => apiGet<Options>("/options"), []);
  const listQuery = useQuery(
    () =>
      apiGet<Page<PoolSummary>>("/pools", {
        keyword,
        network_domain_id: domainId,
        status,
        page,
        page_size: PAGE_SIZE,
      }),
    [keyword, domainId, status, page],
  );

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setKeyword(keywordInput.trim());
    setPage(1);
  }

  return (
    <div className="page">
      <PageHeader
        title="地址池"
        subtitle="路口地址段的唯一来源，按网络域隔离并防止网段重叠"
        actions={
          canPlan ? (
            <button type="button" className="btn btn-primary" onClick={() => setCreating(true)}>
              新建地址池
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
            placeholder="按编码、名称或 CIDR 搜索"
            aria-label="地址池关键字"
          />
          <select
            value={domainId}
            onChange={(event) => {
              setDomainId(event.target.value);
              setPage(1);
            }}
            aria-label="网络域"
          >
            <option value="">全部网络域</option>
            {(optionsQuery.data?.network_domains ?? []).map((domain) => (
              <option key={domain.id} value={domain.id}>
                {domain.code} · {domain.name}
              </option>
            ))}
          </select>
          <select
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
            aria-label="地址池状态"
          >
            <option value="">全部状态</option>
            <option value="ACTIVE">可用</option>
            <option value="RESERVED">保留</option>
            <option value="DISABLED">停用</option>
          </select>
          <button type="submit" className="btn btn-ghost">
            查询
          </button>
        </form>

        {listQuery.error ? (
          <ErrorBlock error={listQuery.error} onRetry={listQuery.reload} />
        ) : listQuery.loading && !listQuery.data ? (
          <LoadingBlock />
        ) : !listQuery.data || listQuery.data.items.length === 0 ? (
          <EmptyState title="没有匹配的地址池" hint="地址池数据由系统初始化或后续批次维护" />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>地址池</th>
                    <th>CIDR</th>
                    <th>网络域</th>
                    <th>状态</th>
                    <th className="align-right">子网数</th>
                    <th className="col-progress">占用</th>
                    <th className="align-right">已用 / 总量</th>
                    <th className="align-right">剩余</th>
                  </tr>
                </thead>
                <tbody>
                  {listQuery.data.items.map((pool) => (
                    <tr key={pool.id}>
                      <td>
                        <span className="cell-main">{pool.code}</span>
                        <span className="cell-sub">{pool.name}</span>
                      </td>
                      <td className="mono">
                        {pool.cidr}
                        <span className="cell-sub">/{pool.prefix_length}</span>
                      </td>
                      <td>{pool.network_domain?.code ?? "—"}</td>
                      <td>
                        <StatusBadge status={pool.status} />
                      </td>
                      <td className="align-right mono">{formatNumber(pool.subnet_count)}</td>
                      <td className="col-progress">
                        <ProgressBar value={pool.utilization} />
                      </td>
                      <td className="align-right mono">
                        {formatNumber(pool.used_addresses)} / {formatNumber(pool.total_capacity)}
                      </td>
                      <td className="align-right mono">{formatNumber(pool.remaining_addresses)}</td>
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

      {creating ? (
        <CreatePoolModal
          domains={optionsQuery.data?.network_domains ?? []}
          onClose={() => setCreating(false)}
          onCreated={() => {
            setCreating(false);
            listQuery.reload();
          }}
        />
      ) : null}
    </div>
  );
}

function CreatePoolModal({
  domains,
  onClose,
  onCreated,
}: {
  domains: Options["network_domains"];
  onClose: () => void;
  onCreated: () => void;
}) {
  const [domainId, setDomainId] = useState(domains[0]?.id ?? "");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [cidr, setCidr] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await apiPost("/pools", {
        network_domain_id: domainId,
        code: code.trim(),
        name: name.trim(),
        cidr: cidr.trim(),
        description: description.trim() || null,
      });
      onCreated();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      title="新建地址池"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            取消
          </button>
          <button type="submit" form="create-pool" className="btn btn-primary" disabled={submitting}>
            {submitting ? "提交中…" : "创建地址池"}
          </button>
        </>
      }
    >
      <form id="create-pool" className="form-grid" onSubmit={handleSubmit}>
        <Field label="网络域">
          <select
            value={domainId}
            onChange={(event) => setDomainId(event.target.value)}
            required
          >
            <option value="">选择网络域</option>
            {domains
              .filter((domain) => domain.status === "ACTIVE")
              .map((domain) => (
                <option key={domain.id} value={domain.id}>
                  {domain.code} · {domain.name}
                </option>
              ))}
          </select>
        </Field>
        <Field label="地址池编码">
          <input
            value={code}
            onChange={(event) => setCode(event.target.value)}
            placeholder="如 POOL-TRAFFIC-A"
            required
            minLength={2}
            maxLength={50}
            pattern="[A-Za-z0-9_-]+"
          />
        </Field>
        <Field label="地址池名称">
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="如 交通设备专网地址池"
            required
            minLength={2}
            maxLength={200}
          />
        </Field>
        <Field label="CIDR" hint="必须按前缀对齐，例如 10.10.0.0/16；同一网络域内不得与现有池重叠">
          <input
            value={cidr}
            onChange={(event) => setCidr(event.target.value)}
            placeholder="10.10.0.0/16"
            required
            minLength={9}
            maxLength={18}
          />
        </Field>
        <Field label="说明">
          <textarea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            rows={2}
            maxLength={500}
            placeholder="用途、责任单位等补充信息"
          />
        </Field>
        {error ? <p className="form-error">{error}</p> : null}
      </form>
    </Modal>
  );
}
