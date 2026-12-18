import { useState, type FormEvent } from "react";

import { apiGet } from "../api/client";
import type { Options, Page, VlanSummary } from "../api/types";
import { useQuery } from "../api/useQuery";
import {
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  PageHeader,
  Pagination,
  StatusBadge,
} from "../components/ui";
import { formatNumber } from "../utils/format";

const PAGE_SIZE = 20;

export default function VlansPage() {
  const [keywordInput, setKeywordInput] = useState("");
  const [keyword, setKeyword] = useState("");
  const [domainId, setDomainId] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);

  const optionsQuery = useQuery(() => apiGet<Options>("/options"), []);
  const listQuery = useQuery(
    () =>
      apiGet<Page<VlanSummary>>("/vlans", {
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
        title="VLAN 资源"
        subtitle="同一网络域内 VLAN 唯一，不同网络域可复用；锁定后规划调整不会自动变更"
      />

      <section className="card">
        <form className="toolbar" onSubmit={applyFilters}>
          <input
            className="toolbar-input"
            value={keywordInput}
            onChange={(event) => setKeywordInput(event.target.value)}
            placeholder="按 VLAN 编号或名称搜索"
            aria-label="VLAN 关键字"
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
            aria-label="VLAN 状态"
          >
            <option value="">全部状态</option>
            <option value="AVAILABLE">可用</option>
            <option value="IN_USE">使用中</option>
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
          <EmptyState title="没有匹配的 VLAN" hint="VLAN 会在自动规划提交时按网络域自动分配" />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>VLAN</th>
                    <th>名称</th>
                    <th>网络域</th>
                    <th>所属路口</th>
                    <th>网络状态</th>
                    <th>状态</th>
                    <th>锁定</th>
                    <th className="align-right">地址段</th>
                  </tr>
                </thead>
                <tbody>
                  {listQuery.data.items.map((vlan) => (
                    <tr key={vlan.id}>
                      <td className="mono">{vlan.vlan_id}</td>
                      <td>{vlan.vlan_name || "—"}</td>
                      <td>{vlan.network_domain?.code ?? "—"}</td>
                      <td>
                        {vlan.intersection ? (
                          <>
                            <span className="cell-main mono">{vlan.intersection.code}</span>
                            <span className="cell-sub">{vlan.intersection.name}</span>
                          </>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        {vlan.network_status ? <StatusBadge status={vlan.network_status} /> : "—"}
                      </td>
                      <td>
                        <StatusBadge status={vlan.status} />
                      </td>
                      <td>{vlan.locked ? "已锁定" : "未锁定"}</td>
                      <td className="align-right mono">{formatNumber(vlan.subnet_count)}</td>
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
    </div>
  );
}
