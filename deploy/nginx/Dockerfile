# IAOMP 统一入口镜像：构建 Web 静态资源并由 Nginx 提供静态站点与反向代理
# 构建上下文为仓库根目录：docker build -f deploy/nginx/Dockerfile -t iao-gateway:1.0.0 .
FROM node:22-alpine AS build

WORKDIR /web

# 国内构建使用镜像源；frontend/.npmrc 已固化 registry，此处兜底
ENV npm_config_registry=https://registry.npmmirror.com

# 固定 pnpm 版本，避免新版默认的发布龄策略拒绝已锁定的依赖
RUN npm install -g pnpm@10.34.10 --registry=https://registry.npmmirror.com

COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY frontend/ ./

# 前端在构建期固化认证地址：默认走统一入口，可用构建参数覆盖
ARG VITE_KEYCLOAK_URL=http://localhost:8090
ENV VITE_KEYCLOAK_URL=${VITE_KEYCLOAK_URL}

RUN pnpm build

FROM nginx:1.27-alpine

COPY deploy/nginx/nginx.conf /etc/nginx/nginx.conf
COPY deploy/nginx/conf.d/iao.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -qO- http://127.0.0.1/healthz || exit 1
