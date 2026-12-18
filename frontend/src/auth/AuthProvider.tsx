import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { apiGet, configureApi } from "../api/client";
import type { UserProfile } from "../api/types";
import { authEnabled, keycloak } from "./keycloak";

export const PLANNING_ROLES = ["SUPER_ADMIN", "SYSTEM_ADMIN", "PLANNER"];
export const OPERATION_ROLES = ["SUPER_ADMIN", "SYSTEM_ADMIN", "OPS"];
export const APPROVAL_ROLES = ["SUPER_ADMIN", "APPROVER"];
export const CHANGE_REQUEST_ROLES = ["SUPER_ADMIN", "SYSTEM_ADMIN", "PLANNER", "OPS"];

interface AuthContextValue {
  ready: boolean;
  authenticated: boolean;
  user: UserProfile | null;
  authEnabled: boolean;
  login: () => void;
  logout: () => void;
  hasAnyRole: (roles: string[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  const [user, setUser] = useState<UserProfile | null>(null);
  const initialized = useRef(false);

  const loadUser = useCallback(async () => {
    const profile = await apiGet<UserProfile>("/auth/me");
    setUser(profile);
  }, []);

  useEffect(() => {
    if (initialized.current) {
      return;
    }
    initialized.current = true;

    configureApi({
      getToken: async () => {
        if (!authEnabled) {
          return null;
        }
        try {
          await keycloak.updateToken(30);
        } catch {
          return null;
        }
        return keycloak.token ?? null;
      },
      onUnauthorized: () => {
        if (!authEnabled) {
          return;
        }
        setAuthenticated(false);
        setUser(null);
      },
    });

    if (!authEnabled) {
      loadUser()
        .then(() => setAuthenticated(true))
        .catch(() => setAuthenticated(false))
        .finally(() => setReady(true));
      return;
    }

    keycloak.onTokenExpired = () => {
      keycloak.updateToken(60).catch(() => {
        setAuthenticated(false);
        setUser(null);
      });
    };

    keycloak
      .init({ onLoad: "check-sso", pkceMethod: "S256", checkLoginIframe: false })
      .then(async (isAuthenticated) => {
        if (isAuthenticated) {
          await loadUser().catch(() => undefined);
          setAuthenticated(true);
        }
      })
      .catch(() => setAuthenticated(false))
      .finally(() => setReady(true));
  }, [loadUser]);

  const login = useCallback(() => {
    void keycloak.login({ redirectUri: window.location.href });
  }, []);

  const logout = useCallback(() => {
    if (!authEnabled) {
      return;
    }
    void keycloak.logout({ redirectUri: window.location.origin });
  }, []);

  const hasAnyRole = useCallback(
    (roles: string[]) => Boolean(user && roles.some((role) => user.roles.includes(role))),
    [user],
  );

  const value = useMemo<AuthContextValue>(
    () => ({ ready, authenticated, user, authEnabled, login, logout, hasAnyRole }),
    [ready, authenticated, user, login, logout, hasAnyRole],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth 必须在 AuthProvider 内使用");
  }
  return context;
}
