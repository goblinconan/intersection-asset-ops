import { useState, type FormEvent } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";

const NAV_GROUPS = [
  {
    section: "总览",
    items: [{ to: "/", label: "平台概览" }],
  },
  {
    section: "规划",
    items: [
      { to: "/planning", label: "自动规划" },
      { to: "/intersections", label: "路口管理" },
    ],
  },
  {
    section: "资产",
    items: [
      { to: "/orgs", label: "组织与区域" },
      { to: "/sites", label: "路口与位置" },
      { to: "/models", label: "分类与型号" },
      { to: "/assets", label: "资产台账" },
    ],
  },
  {
    section: "网络",
    items: [
      { to: "/network", label: "网络资源" },
      { to: "/topology", label: "拓扑" },
    ],
  },
  {
    section: "运维",
    items: [
      { to: "/monitoring", label: "设备状态" },
      { to: "/alerts", label: "实时告警" },
      { to: "/work-orders", label: "工单" },
    ],
  },
  {
    section: "自动化与库存",
    items: [
      { to: "/automation", label: "自动化执行" },
      { to: "/inventory", label: "备件库存" },
    ],
  },
  {
    section: "智能与可视",
    items: [
      { to: "/screen", label: "运行大屏" },
      { to: "/ai-insights", label: "智能辅助" },
    ],
  },
  {
    section: "资源",
    items: [
      { to: "/pools", label: "地址池" },
      { to: "/vlans", label: "VLAN" },
      { to: "/subnets", label: "地址段" },
      { to: "/devices", label: "设备" },
    ],
  },
  {
    section: "运营",
    items: [
      { to: "/imports", label: "批量导入" },
      { to: "/change-requests", label: "变更审批" },
      { to: "/audit-logs", label: "审计日志" },
      { to: "/settings", label: "系统设置" },
    ],
  },
  {
    section: "检索",
    items: [{ to: "/search", label: "全局搜索" }],
  },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [keyword, setKeyword] = useState("");

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = keyword.trim();
    navigate(trimmed ? `/search?q=${encodeURIComponent(trimmed)}` : "/search");
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">IA</span>
          <div className="brand-text">
            <strong>IAOMP</strong>
            <small>路口综合资产运维平台</small>
          </div>
        </div>
        <nav className="nav">
          {NAV_GROUPS.map((group) => (
            <div className="nav-group" key={group.section}>
              <p className="nav-section">{group.section}</p>
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/"}
                  className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}
                >
                  {item.label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span>一期 900 个路口</span>
          <span>规划 · 实施 · 审计</span>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <form className="topbar-search" onSubmit={handleSearch}>
            <input
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="搜索路口、CIDR、设备或 IP"
              aria-label="全局搜索"
            />
            <button type="submit" className="btn btn-ghost btn-sm">
              搜索
            </button>
          </form>
          <div className="user-box">
            <div className="user-meta">
              <strong>{user?.display_name ?? user?.username ?? "未登录"}</strong>
              <span>{user?.roles.join(" / ")}</span>
            </div>
            <button type="button" className="btn btn-ghost btn-sm" onClick={logout}>
              退出
            </button>
          </div>
        </header>
        <main className="content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
