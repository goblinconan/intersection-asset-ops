import { App as AntApp, ConfigProvider } from "antd";
import zhCN from "antd/locale/zh_CN";
import { Route, Routes } from "react-router-dom";

import { RequireAuth } from "./auth/RequireAuth";
import Layout from "./components/Layout";
import AssetsPage from "./pages/AssetsPage";
import AuditLogsPage from "./pages/AuditLogsPage";
import ChangeRequestsPage from "./pages/ChangeRequestsPage";
import DashboardPage from "./pages/DashboardPage";
import DeviceDetailPage from "./pages/DeviceDetailPage";
import DevicesPage from "./pages/DevicesPage";
import ImportsPage from "./pages/ImportsPage";
import IntersectionDetailPage from "./pages/IntersectionDetailPage";
import IntersectionsPage from "./pages/IntersectionsPage";
import ModelsPage from "./pages/ModelsPage";
import NetworkResourcesPage from "./pages/NetworkResourcesPage";
import NotFoundPage from "./pages/NotFoundPage";
import OrgsPage from "./pages/OrgsPage";
import PlanningPage from "./pages/PlanningPage";
import PoolsPage from "./pages/PoolsPage";
import SearchPage from "./pages/SearchPage";
import SitesPage from "./pages/SitesPage";
import SubnetDetailPage from "./pages/SubnetDetailPage";
import SubnetsPage from "./pages/SubnetsPage";
import SystemSettingsPage from "./pages/SystemSettingsPage";
import TopologyPage from "./pages/TopologyPage";
import VlansPage from "./pages/VlansPage";

export default function App() {
  return (
    <ConfigProvider locale={zhCN}>
      <AntApp>
        <RequireAuth>
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<DashboardPage />} />
              <Route path="intersections" element={<IntersectionsPage />} />
              <Route path="intersections/:id" element={<IntersectionDetailPage />} />
              <Route path="planning" element={<PlanningPage />} />
              <Route path="pools" element={<PoolsPage />} />
              <Route path="vlans" element={<VlansPage />} />
              <Route path="subnets" element={<SubnetsPage />} />
              <Route path="subnets/:id" element={<SubnetDetailPage />} />
              <Route path="devices" element={<DevicesPage />} />
              <Route path="devices/:id" element={<DeviceDetailPage />} />
              <Route path="orgs" element={<OrgsPage />} />
              <Route path="sites" element={<SitesPage />} />
              <Route path="models" element={<ModelsPage />} />
              <Route path="assets" element={<AssetsPage />} />
              <Route path="network" element={<NetworkResourcesPage />} />
              <Route path="topology" element={<TopologyPage />} />
              <Route path="imports" element={<ImportsPage />} />
              <Route path="change-requests" element={<ChangeRequestsPage />} />
              <Route path="audit-logs" element={<AuditLogsPage />} />
              <Route path="settings" element={<SystemSettingsPage />} />
              <Route path="search" element={<SearchPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </RequireAuth>
      </AntApp>
    </ConfigProvider>
  );
}
