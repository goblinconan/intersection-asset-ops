import { useAuth } from "../auth/AuthProvider";

export default function LoginPage() {
  const { authEnabled, login } = useAuth();

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-brand">
          <span className="brand-mark">IP</span>
          <span>Intersection IPAM</span>
        </div>
        <h1>智慧交通路口 IP 地址规划与运维平台</h1>
        <p className="login-desc">
          统一身份认证接入后即可查询路口、地址池、VLAN、地址段与设备，执行自动规划与 Sub 扩容。
        </p>
        <ul className="login-points">
          <li>自动规划：按设备量推导掩码、网关与 VLAN</li>
          <li>全量追踪：规划、实施确认与审计留痕</li>
          <li>全局检索：路口、网段、设备 IP 一屏定位</li>
        </ul>
        {authEnabled ? (
          <button type="button" className="btn btn-primary btn-lg" onClick={login}>
            使用统一认证登录
          </button>
        ) : (
          <p className="login-note">
            当前已关闭认证（VITE_AUTH_ENABLED=false），请确认后端同样处于本地开发模式。
          </p>
        )}
        <p className="login-foot">开发环境账号：planner / ops / approver / viewer（密码 Ipam@12345）</p>
      </div>
    </div>
  );
}
