import Keycloak from "keycloak-js";

/** 是否启用统一认证；本地可置 VITE_AUTH_ENABLED=false 跳过登录。 */
export const authEnabled = import.meta.env.VITE_AUTH_ENABLED !== "false";

export const keycloak = new Keycloak({
  url: import.meta.env.VITE_KEYCLOAK_URL ?? "http://127.0.0.1:18083",
  realm: import.meta.env.VITE_KEYCLOAK_REALM ?? "intersection-asset-ops",
  clientId: import.meta.env.VITE_KEYCLOAK_CLIENT_ID ?? "iao-web",
});
