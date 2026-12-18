# Intersection IPAM —— 智慧交通路口 IP 地址规划与运维管理平台

一期 900 个路口，单路口 60+ 设备，模块化单体 + PostgreSQL + React + Android。

当前进度：**B1 数据模型与迁移**（18 张核心业务表、Alembic 初始迁移、幂等基础数据；B2 起进入 IPAM 核心引擎）。

## 端口约定（本机已占用 80/443/8081/5432，故统一重映射）

| 用途 | 端口 |
|---|---|
| FastAPI（开发直连） | 8000 |
| Web 开发服务（Vite） | 5173 |
| PostgreSQL（容器映射） | 55433 |
| Keycloak | 8082 |
| Nginx 统一入口（生产形态） | 8090 |

## 环境要求

- Arch Linux WSL2，Docker 29+（含 compose 插件）
- uv（管理 Python 3.13 与虚拟环境）
- Node 22+ 与 pnpm（B4 起使用）

## 包源说明（本机实测）

`pypi.org` 与 Docker Hub 直连不可用，因此：

- Python 依赖走阿里云镜像，已固化在 `backend/pyproject.toml` 的 `[[tool.uv.index]]`；
- Docker 镜像走本机已配置的 registry 镜像；
- 前端依赖（B4 起）使用 `https://registry.npmmirror.com`。

## 快速开始

```bash
cp .env.example .env          # 首次执行
make install                  # 创建 backend/.venv 并安装依赖
make dev-up                   # 启动开发数据库（PG17，127.0.0.1:55433）
make migrate                  # Alembic 升级到最新版本
make seed                     # 写入基础字典数据（幂等）
make api                      # 启动 API：http://127.0.0.1:8000
```

自检：

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/health/ready     # 校验数据库连通
```

## 常用命令

| 命令 | 说明 |
|---|---|
| `make dev-up` / `make dev-down` | 启停开发数据库 |
| `make migrate` / `make migrate-down` | Alembic 升级 / 回退到 base |
| `make revision m="msg"` | 生成迁移脚本 |
| `make api` | 本地启动 API（热重载） |
| `make test` | 运行后端测试 |
| `make lint` | ruff 静态检查 |
| `make fmt` | ruff 格式化 |

## 目录结构

```
backend/     FastAPI 应用、迁移、测试
database/    DDL 参考、种子数据、初始化脚本
deploy/      docker-compose、nginx、keycloak、pgbackrest
frontend/    React 管理端（B4 起）
android/     Kotlin Compose 查询端（B7 起）
templates/   Excel 模板（B5 起）
docs/        架构、数据库、API、部署、验收文档
```

## 交付边界

本仓库为逐批交付的在建工程。规划记录默认进入 `PLANNED`，必须由网络实施方确认（SVI 第二地址、路由、ACL、DHCP、ARP）后才允许转 `ACTIVE`；生产上线前需完成真实地址池审核、备份恢复演练与企业 IdP 联调。
