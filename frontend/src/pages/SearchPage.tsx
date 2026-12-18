import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { apiGet } from "../api/client";
import type { SearchResult } from "../api/types";
import { useQuery } from "../api/useQuery";
import {
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  PageHeader,
  StatusBadge,
} from "../components/ui";

export default function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const query = searchParams.get("q")?.trim() ?? "";
  const [keyword, setKeyword] = useState(query);

  useEffect(() => {
    setKeyword(query);
  }, [query]);

  const { data, loading, error, reload } = useQuery<SearchResult | null>(
    () => (query ? apiGet<SearchResult>("/search", { q: query }) : Promise.resolve(null)),
    [query],
  );

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = keyword.trim();
    setSearchParams(trimmed ? { q: trimmed } : {});
  }

  const total = data
    ? data.intersections.length +
      data.subnets.length +
      data.devices.length +
      data.ip_bindings.length
    : 0;

  return (
    <div className="page">
      <PageHeader title="全局搜索" subtitle="同时检索路口、地址段、设备与设备 IP" />

      <section className="card">
        <form className="search-bar" onSubmit={handleSubmit}>
          <input
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            placeholder="输入路口编码、CIDR、设备编号或 IP，例如 10.10.1 或 TJ-HP"
            aria-label="搜索关键字"
            autoFocus
          />
          <button type="submit" className="btn btn-primary">
            搜索
          </button>
        </form>
        {query ? (
          <p className="cell-sub">
            关键字「{query}」共命中 {total} 条结果
          </p>
        ) : null}
      </section>

      {!query ? (
        <EmptyState title="输入关键字开始检索" hint="支持编码、名称、CIDR 前缀与 IP 前缀匹配" />
      ) : error ? (
        <ErrorBlock error={error} onRetry={reload} />
      ) : loading && !data ? (
        <LoadingBlock />
      ) : !data || total === 0 ? (
        <EmptyState title="没有找到匹配结果" hint="尝试更短的关键字，或检查编码与网段是否正确" />
      ) : (
        <div className="search-results">
          {data.intersections.length > 0 ? (
            <section className="card">
              <header className="card-header">
                <div>
                  <h2>路口</h2>
                  <p>{data.intersections.length} 条</p>
                </div>
              </header>
              <ul className="result-list">
                {data.intersections.map((item) => (
                  <li key={item.id}>
                    <div>
                      <Link className="link mono" to={`/intersections/${item.id}`}>
                        {item.code}
                      </Link>
                      <span className="cell-sub">{item.name}</span>
                    </div>
                    <StatusBadge status={item.status} />
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {data.subnets.length > 0 ? (
            <section className="card">
              <header className="card-header">
                <div>
                  <h2>地址段</h2>
                  <p>{data.subnets.length} 条</p>
                </div>
              </header>
              <ul className="result-list">
                {data.subnets.map((item) => (
                  <li key={item.id}>
                    <div>
                      <Link className="link mono" to={`/subnets/${item.id}`}>
                        {item.cidr}
                      </Link>
                      <span className="cell-sub">
                        {item.intersection.code} · 网关 {item.gateway_ip} · VLAN {item.vlan_id}
                      </span>
                    </div>
                    <div className="inline-meta">
                      <StatusBadge status={item.status} />
                      <span className="cell-sub">
                        {item.subnet_type === "PRIMARY" ? "主地址段" : "Sub 扩容"}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {data.devices.length > 0 ? (
            <section className="card">
              <header className="card-header">
                <div>
                  <h2>设备</h2>
                  <p>{data.devices.length} 条</p>
                </div>
              </header>
              <ul className="result-list">
                {data.devices.map((item) => (
                  <li key={item.id}>
                    <div>
                      <span className="cell-main mono">{item.device_code}</span>
                      <span className="cell-sub">
                        {item.device_name} · {item.intersection.code} · {item.device_type?.name ?? "未分类"}
                      </span>
                    </div>
                    <div className="inline-meta">
                      <span className="mono cell-sub">{item.ip_address ?? "未分配 IP"}</span>
                      <StatusBadge status={item.status} />
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {data.ip_bindings.length > 0 ? (
            <section className="card">
              <header className="card-header">
                <div>
                  <h2>设备 IP</h2>
                  <p>{data.ip_bindings.length} 条</p>
                </div>
              </header>
              <ul className="result-list">
                {data.ip_bindings.map((item) => (
                  <li key={item.id}>
                    <div>
                      <span className="cell-main mono">{item.ip_address ?? "—"}</span>
                      <span className="cell-sub">
                        {item.device.device_code} · {item.device.device_name} ·{" "}
                        {item.intersection.code}
                      </span>
                    </div>
                    <div className="inline-meta">
                      <Link className="link mono" to={`/subnets/${item.subnet.id}`}>
                        {item.subnet.cidr}
                      </Link>
                      <StatusBadge status={item.binding_status} />
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </div>
      )}
    </div>
  );
}
