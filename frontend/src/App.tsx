import { App as AntApp, ConfigProvider } from "antd";
import zhCN from "antd/locale/zh_CN";
import { Route, Routes } from "react-router-dom";

import { RequireAuth } from "./auth/RequireAuth";
import Layout from "./components/Layout";
import AlertsPage from "./pages/AlertsPage";
import AiInsightsPage from "./pages/AiInsightsPage";
import AssetsPage from "./pages/AssetsPage";
import AuditLogsPage from "./pages/AuditLogsPage";
import AutomationPage from "./pages/AutomationPage";
import ChangeRequestsPage from "./pages/ChangeRequestsPage";
import DashboardPage from "./pages/DashboardPage";
import DeviceDetailPage from "./pages/DeviceDetailPage";
import DevicesPage from "./pages/DevicesPage";
import ImportsPage from "./pages/ImportsPage";
import IntersectionDetailPage from "./pages/IntersectionDetailPage";
import IntersectionsPage from "./pages/IntersectionsPage";
import InventoryPage from "./pages/InventoryPage";
import ModelsPage from "./pages/ModelsPage";
import MonitoringPage from "./pages/MonitoringPage";
import NetworkResourcesPage from "./pages/NetworkResourcesPage";
import NotFoundPage from "./pages/NotFoundPage";
import OrgsPage from "./pages/OrgsPage";
import PlanningPage from "./pages/PlanningPage";
import PoolsPage from "./pages/PoolsPage";
import SearchPage from "./pages/SearchPage";
import ScreenPage from "./pages/ScreenPage";
import SitesPage from "./pages/SitesPage";
import SubnetDetailPage from "./pages/SubnetDetailPage";
import SubnetsPage from "./pages/SubnetsPage";
import SystemSettingsPage from "./pages/SystemSettingsPage";
import TopologyPage from "./pages/TopologyPage";
import VlansPage from "./pages/VlansPage";
import WorkOrdersPage from "./pages/WorkOrdersPage";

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
              <Route path="monitoring" element={<MonitoringPage />} />
              <Route path="alerts" element={<AlertsPage />} />
              <Route path="work-orders" element={<WorkOrdersPage />} />
              <Route path="automation" element={<AutomationPage />} />
              <Route path="inventory" element={<InventoryPage />} />
              <Route path="ai-insights" element={<AiInsightsPage />} />
              <Route path="screen" element={<ScreenPage />} />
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
