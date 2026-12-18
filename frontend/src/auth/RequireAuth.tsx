import type { ReactNode } from "react";

import { useAuth } from "../auth/AuthProvider";
import LoginPage from "../pages/LoginPage";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { ready, authenticated } = useAuth();

  if (!ready) {
    return <div className="boot-screen">正在校验登录状态…</div>;
  }
  if (!authenticated) {
    return <LoginPage />;
  }
  return <>{children}</>;
}
