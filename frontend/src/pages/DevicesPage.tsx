import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { apiGet } from "../api/client";
import type { DeviceSummary, Options, Page } from "../api/types";
import { useQuery } from "../api/useQuery";
import {
  EmptyState,
  ErrorBlock,
  LoadingBlock,
  PageHeader,
  Pagination,
  StatusBadge,
} from "../components/ui";

const PAGE_SIZE = 20;

export default function DevicesPage() {
  const [keywordInput, setKeywordInput] = useState("");
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState("");
  const [typeId, setTypeId] = useState("");
  const [intersectionId, setIntersectionId] = useState("");
  const [page, setPage] = useState(1);

  const optionsQuery = useQuery(() => apiGet<Options>("/options"), []);
  const listQuery = useQuery(
    () =>
      apiGet<Page<DeviceSummary>>("/devices", {
        keyword,
        status,
        device_type_id: typeId,
        intersection_id: intersectionId,
        page,
        page_size: PAGE_SIZE,
      }),
    [keyword, status, typeId, intersectionId, page],
  );

  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setKeyword(keywordInput.trim());
    setPage(1);
  }

  return (
    <div className="page">
      <PageHeader title="设备" subtitle="路口设备台账与当前在用地址，换址保留历史绑定" />

      <section className="card">
        <form className="toolbar toolbar-wrap" onSubmit={applyFilters}>
          <input
            className="toolbar-input"
            value={keywordInput}
            onChange={(event) => setKeywordInput(event.target.value)}
            placeholder="按设备编号或名称搜索"
            aria-label="设备关键字"
          />
          <select
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
            aria-label="设备状态"
          >
            <option value="">全部状态</option>
            <option value="PLANNED">待安装</option>
            <option value="ONLINE">在线</option>
            <option value="OFFLINE">离线</option>
            <option value="FAULT">故障</option>
            <option value="RETIRED">已退役</option>
          </select>
          <select
            value={typeId}
            onChange={(event) => {
              setTypeId(event.target.value);
              setPage(1);
            }}
            aria-label="设备类型"
          >
            <option value="">全部类型</option>
            {(optionsQuery.data?.device_types ?? []).map((deviceType) => (
              <option key={deviceType.id} value={deviceType.id}>
                {deviceType.name}
              </option>
            ))}
          </select>
          <select
            value={intersectionId}
            onChange={(event) => {
              setIntersectionId(event.target.value);
              setPage(1);
            }}
            aria-label="所属路口"
          >
            <option value="">全部路口</option>
            {(optionsQuery.data?.intersections ?? []).map((intersection) => (
              <option key={intersection.id} value={intersection.id}>
                {intersection.code} · {intersection.name}
              </option>
            ))}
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
          <EmptyState title="没有匹配的设备" hint="设备台账在后续批次支持批量导入与维护" />
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>设备编号</th>
                    <th>设备名称</th>
                    <th>类型</th>
                    <th>路口</th>
                    <th>状态</th>
                    <th>当前 IP</th>
                    <th>厂商 / 型号</th>
                  </tr>
                </thead>
                <tbody>
                  {listQuery.data.items.map((device) => (
                    <tr key={device.id}>
                      <td className="mono">
                        <Link className="link" to={`/devices/${device.id}`}>
                          {device.device_code}
                        </Link>
                      </td>
                      <td>{device.device_name}</td>
                      <td>{device.device_type?.name ?? "—"}</td>
                      <td>
                        {device.intersection ? (
                          <>
                            <span className="cell-main mono">{device.intersection.code}</span>
                            <span className="cell-sub">{device.intersection.name}</span>
                          </>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <StatusBadge status={device.status} />
                      </td>
                      <td className="mono">{device.ip_address ?? "—"}</td>
                      <td className="cell-sub">
                        {[device.manufacturer, device.model].filter(Boolean).join(" / ") || "—"}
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
