# 生产部署（P7）

面向单机 Docker Compose 的生产化部署说明。开发环境见 README 的 `make dev-up`，本文件只描述生产栈。

## 1. 拓扑

```
                 ┌──────────────────────────────┐
  浏览器 / 移动端 │  Nginx 统一入口  127.0.0.1:8090 │
                 └───────┬──────────────┬────────┘
             /           │              │  /realms /resources
             ▼           ▼              ▼
       Web 静态资源    FastAPI API    Keycloak 26.1
      （镜像内置）      api:8000      keycloak:8080
                          │              │
                          ▼              ▼
                    PostgreSQL 17 + PostGIS（db:5432）
                    业务库 asset_ops     认证库 keycloak
```

- 只有 `gateway` 映射宿主端口（默认 `127.0.0.1:8090`）；数据库、Keycloak、API 只在 compose 内网可达。
- `migrate` 为一次性任务，在 API 启动前执行 `alembic upgrade head`；失败时 API 不会启动。
- 数据库首次创建数据卷时执行 `database/init`：安装扩展并创建 Keycloak 独立库。

## 2. 文件清单

| 文件 | 作用 |
|---|---|
| `deploy/docker-compose.prod.yml` | 生产编排（db / keycloak / migrate / api / gateway） |
| `deploy/env.prod.example` | 生产变量模板（口令、对外地址、版本） |
| `deploy/nginx/Dockerfile` | 构建前端静态资源并打包 Nginx 入口镜像 |
| `deploy/nginx/nginx.conf`、`deploy/nginx/conf.d/iao.conf` | 入口路由、反代、缓存与安全响应头 |
| `backend/Dockerfile` | 后端镜像（Python 3.13 + uv 锁定依赖） |
| `database/init/01-extensions.sql` | PostGIS / btree_gist / pgcrypto / ltree |
| `database/init/02-create-keycloak-db.sql` | 首次初始化时创建 Keycloak 独立库 |

## 3. 前置条件

- Docker 27+（含 compose v2）
- 宿主可访问镜像源（首次构建需要拉取 `python:3.13-slim`、`node:22-alpine`、`nginx:1.27-alpine`）
- `8090` 端口空闲；生产域名或负载均衡地址已知

## 4. 首次部署

```bash
cp deploy/env.prod.example deploy/.env.prod
# 修改：POSTGRES_PASSWORD、KEYCLOAK_ADMIN_PASSWORD、PUBLIC_BASE_URL
make prod-config          # 校验编排与变量
make prod-up              # 构建镜像并启动，等待入口 /healthz 就绪
make prod-seed            # 写入基础字典（组织/区域/网络域/监控源/备件/巡检计划，幂等）
make smoke                # 接口与页面冒烟
```

启动后访问：

- 管理端：`http://<PUBLIC_BASE_URL 主机>:8090/`
- 接口文档：`http://<主机>:8090/api/docs`
- 健康检查：`/health`、`/health/ready`、`/healthz`
- Keycloak 管理控制台：`http://<主机>:8090/realms/intersection-asset-ops` 认证，管理端点 `/admin/` 默认不对入口暴露，需要时临时端口转发或运维通道访问

## 5. 关键变量

| 变量 | 说明 |
|---|---|
| `PUBLIC_BASE_URL` | 对外地址，同时作为 Keycloak `KC_HOSTNAME`、令牌 `iss`、CORS 来源与前端认证地址 |
| `POSTGRES_PASSWORD` | 业务库与 Keycloak 库共用账号口令 |
| `KEYCLOAK_ADMIN_PASSWORD` | Keycloak 引导管理员口令 |
| `KEYCLOAK_DB` | Keycloak 独立库名，默认 `keycloak` |
| `GATEWAY_PORT` | 入口宿主端口，默认 `8090` |
| `APP_VERSION` | 镜像标签与 `/health` 返回的版本号 |

生产环境 `AUTH_ENABLED` 在编排中固定为 `true`；后端会拒绝在非 local/test/dev 环境关闭认证。

### 内外地址分离

API 容器通过 `KEYCLOAK_BASE_URL=http://keycloak:8080` 拉取 JWKS，而令牌 `iss` 为 `PUBLIC_BASE_URL` 拼接 realm。两者由 `KEYCLOAK_ISSUER_URL` 区分：

```yaml
KEYCLOAK_BASE_URL: http://keycloak:8080
KEYCLOAK_ISSUER_URL: ${PUBLIC_BASE_URL}/realms/intersection-asset-ops
```

若把 Keycloak 直接暴露为独立域名，应保持 `PUBLIC_BASE_URL` 与浏览器实际访问地址一致，并同步更新 `deploy/keycloak/realm-export.json` 中 `iao-web` 的回跳地址（当前已包含 `5174` 与 `8090` 两套端口）。

## 6. 日常操作

```bash
make prod-ps                      # 查看状态
make prod-logs                    # 跟踪全部日志
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env.prod logs -f api
make backup                       # 备份（见运维手册）
make restore                      # 恢复到演练库并核对
make smoke                        # 冒烟
```

## 7. 升级与回滚

升级：

```bash
git pull
make prod-config
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env.prod up -d --build
# migrate 服务自动执行 alembic upgrade head
make smoke
```

回滚：

1. 镜像回滚：把 `APP_VERSION` 改回上一版本并重新 `up -d`（镜像标签需保留）。
2. 数据库回滚：使用升级前的备份执行恢复；`alembic downgrade` 仅在确认无新数据写入时使用。
3. 回滚后必须重新执行 `make smoke` 与一次恢复演练核对。

## 8. 安全基线

- 所有口令通过 `deploy/.env.prod` 注入，该文件不入库；轮换后重启 `api`、`keycloak`。
- 入口仅监听 `127.0.0.1`，对外由宿主 Nginx/负载均衡做 TLS 终止；不要在 compose 中直接暴露 8090 到公网。
- 生产库不做公网端口映射；运维访问通过宿主 `docker exec` 或跳板机。
- 审计日志与备份记录只追加，业务写操作必须经 Keycloak 令牌与角色校验。
- 旧库（`55433/ipam`）在切换完成后置为只读，保留一个备份周期后再下线。
