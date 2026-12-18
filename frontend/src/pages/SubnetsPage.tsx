import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { apiGet } from "../api/client";
import type { Options, Page, SubnetSummary } from "../api/types";
import { useQuery } from "../api/useQuery";
import {
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  PageHeader,
  Pagination,
  ProgressBar,
  StatusBadge,
} from "../components/ui";
import { formatNumber } from "../utils/format";

const PAGE_SIZE = 20;

export default function SubnetsPage() {
  const [keywordInput, setKeywordInput] = useState("");
  const [keyword, setKeyword] = useState("");
  const [domainId, setDomainId] = useState("");
  const [subnetType, setSubnetType] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);

  const optionsQuery = useQuery(() => apiGet<Options>("/options"), []);
  const listQuery = useQuery(
    () =>
      apiGet<Page<SubnetSummary>>("/subnets", {
        keyword,
        network_domain_id: domainId,
        subnet_type: subnetType,
        status,
        page,
        page_size: PAGE_SIZE,
      }),
    [keyword, domainId, subnetType, status, page],
  );

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setKeyword(keywordInput.trim());
    setPage(1);
  }

  return (
    <div className="page">
      <PageHeader
        title="地址段"
        subtitle="主地址段与 Sub 扩容段独立成行；规划段需网络实施确认后才能承载设备"
      />

      <section className="card">
        <form className="toolbar" onSubmit={applyFilters}>
          <input
            className="toolbar-input"
            value={keywordInput}
            onChange={(event) => setKeywordInput(event.target.value)}
            placeholder="按 CIDR 或地址段编号搜索"
            aria-label="地址段关键字"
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
            value={subnetType}
            onChange={(event) => {
              setSubnetType(event.target.value);
              setPage(1);
            }}
            aria-label="地址段类型"
          >
            <option value="">全部类型</option>
            <option value="PRIMARY">主地址段</option>
            <option value="SUB">Sub 扩容</option>
          </select>
          <select
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
            aria-label="地址段状态"
          >
            <option value="">全部状态</option>
            <option value="PLANNED">待实施</option>
            <option value="PENDING_NETWORK">待网络实施</option>
            <option value="ACTIVE">已启用</option>
            <option value="DISABLED">已停用</option>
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
          <EmptyState title="没有匹配的地址段" hint="先创建路口并完成自动规划" />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>CIDR</th>
                    <th>地址段编号</th>
                    <th>路口</th>
                    <th>VLAN</th>
                    <th>类型</th>
                    <th>状态</th>
                    <th className="col-progress">容量</th>
                    <th className="align-right">已分配</th>
                    <th className="align-right">剩余</th>
                    <th className="align-right">操作</th>
                  </tr>
                </thead>
                <tbody>
                  {listQuery.data.items.map((subnet) => (
                    <tr key={subnet.id}>
                      <td className="mono">
                        <Link className="link" to={`/subnets/${subnet.id}`}>
                          {subnet.cidr}
                        </Link>
                      </td>
                      <td className="mono cell-sub">{subnet.subnet_code ?? "—"}</td>
                      <td>
                        {subnet.intersection ? (
                          <>
                            <span className="cell-main mono">{subnet.intersection.code}</span>
                            <span className="cell-sub">{subnet.intersection.name}</span>
                          </>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="mono">{subnet.vlan?.vlan_id ?? "—"}</td>
                      <td>{subnet.subnet_type === "PRIMARY" ? "主地址段" : "Sub 扩容"}</td>
                      <td>
                        <StatusBadge status={subnet.status} />
                      </td>
                      <td className="col-progress">
                        <ProgressBar value={subnet.utilization} />
                      </td>
                      <td className="align-right mono">
                        {formatNumber(subnet.allocated_count)} / {formatNumber(subnet.usable_count)}
                      </td>
                      <td className="align-right mono">{formatNumber(subnet.remaining_capacity)}</td>
                      <td className="align-right">
                        <Link className="btn btn-link btn-sm" to={`/subnets/${subnet.id}`}>
                          详情
                        </Link>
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
    </div>
  );
}
