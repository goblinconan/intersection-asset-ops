import { Route, Routes } from "react-router-dom";

import { RequireAuth } from "./auth/RequireAuth";
import Layout from "./components/Layout";
import DashboardPage from "./pages/DashboardPage";
import DevicesPage from "./pages/DevicesPage";
import ImportsPage from "./pages/ImportsPage";
import IntersectionDetailPage from "./pages/IntersectionDetailPage";
import IntersectionsPage from "./pages/IntersectionsPage";
import NotFoundPage from "./pages/NotFoundPage";
import PlanningPage from "./pages/PlanningPage";
import PoolsPage from "./pages/PoolsPage";
import SearchPage from "./pages/SearchPage";
import SubnetDetailPage from "./pages/SubnetDetailPage";
import SubnetsPage from "./pages/SubnetsPage";
import VlansPage from "./pages/VlansPage";

export default function App() {
  return (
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
          <Route path="imports" element={<ImportsPage />} />
          <Route path="search" element={<SearchPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </RequireAuth>
  );
}
