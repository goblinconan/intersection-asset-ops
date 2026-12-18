SHELL := /bin/bash
COMPOSE := docker compose -f deploy/docker-compose.dev.yml --env-file .env
BACKEND := backend
FRONTEND := frontend
ANDROID := android
ANDROID_SDK ?= $(HOME)/android-sdk
PNPM ?= pnpm
API_HOST ?= 127.0.0.1
API_PORT ?= 8010
KEYCLOAK_BASE ?= $(shell sed -n 's/^KEYCLOAK_BASE_URL=//p' .env 2>/dev/null | tail -n 1)
KEYCLOAK_URL ?= $(if $(KEYCLOAK_BASE),$(KEYCLOAK_BASE),http://127.0.0.1:18083)
KEYCLOAK_REALM ?= intersection-asset-ops
KEYCLOAK_CLIENT ?= iao-web
KEYCLOAK_DEV_PASSWORD ?= Ipam@12345

.DEFAULT_GOAL := help

.PHONY: help env install dev-up dev-down dev-logs auth-logs migrate migrate-down revision seed api test lint fmt check token web-install web web-build web-lint web-test android-build android-test

help:
	@echo "IAOMP 开发命令"
	@echo "  make env           复制 .env.example 为 .env（已存在则跳过）"
	@echo "  make install       安装后端依赖（uv，Python 3.13）"
	@echo "  make dev-up        启动开发数据库与 Keycloak（55434 / 18083）"
	@echo "  make dev-down      停止开发依赖容器"
	@echo "  make dev-logs      查看数据库日志"
	@echo "  make auth-logs     查看 Keycloak 日志"
	@echo "  make token u=NAME  获取开发用户令牌（默认密码 Ipam@12345）"
	@echo "  make migrate       Alembic 升级到 head"
	@echo "  make migrate-down  Alembic 回退到 base"
	@echo "  make revision m=  生成迁移脚本"
	@echo "  make seed          写入基础字典数据（B1 起生效）"
	@echo "  make api           启动 API（热重载，8010）"
	@echo "  make web-install   安装前端依赖（pnpm）"
	@echo "  make web           启动 Web 管理端（Vite，5174）"
	@echo "  make web-build     构建 Web 管理端"
	@echo "  make web-lint      前端 ESLint 检查"
	@echo "  make web-test      前端单元测试（vitest）"
	@echo "  make android-build 构建 Android Debug APK（需 JDK 17 与 ANDROID_HOME）"
	@echo "  make android-test  运行 Android 单元测试"
	@echo "  make test          运行后端测试"
	@echo "  make lint          ruff 检查"
	@echo "  make fmt           ruff 格式化"
	@echo "  make check         lint + test"

env:
	@test -f .env || (cp .env.example .env && echo ".env 已创建，请按需修改")

install: env
	cd $(BACKEND) && uv sync --all-groups

dev-up: env
	$(COMPOSE) up -d
	@echo "等待 PostgreSQL 就绪..."
	@for i in $$(seq 1 30); do \
		if $(COMPOSE) exec -T db pg_isready -U $${POSTGRES_USER:-iao} -d $${POSTGRES_DB:-asset_ops} >/dev/null 2>&1; then \
			echo "PostgreSQL 就绪：127.0.0.1:55434"; break; \
		fi; sleep 1; \
	done
	@echo "等待 Keycloak 就绪（首次启动需初始化 realm）..."
	@for i in $$(seq 1 60); do \
		if curl -fsS $(KEYCLOAK_URL)/realms/$(KEYCLOAK_REALM)/.well-known/openid-configuration >/dev/null 2>&1; then \
			echo "Keycloak 就绪：$(KEYCLOAK_URL)（realm: $(KEYCLOAK_REALM)）"; exit 0; \
		fi; sleep 2; \
	done; echo "Keycloak 启动超时，请执行 make auth-logs 查看"; exit 1

dev-down:
	$(COMPOSE) down

dev-logs:
	$(COMPOSE) logs -f --tail=100 db

auth-logs:
	$(COMPOSE) logs -f --tail=100 keycloak

token: env
	@test -n "$(u)" || (echo "用法：make token u=planner（可用用户：admin/sysadmin/planner/ops/approver/viewer）" && exit 1)
	@curl -s -X POST $(KEYCLOAK_URL)/realms/$(KEYCLOAK_REALM)/protocol/openid-connect/token \
		-H 'Content-Type: application/x-www-form-urlencoded' \
		-d grant_type=password \
		-d client_id=$(KEYCLOAK_CLIENT) \
		-d username=$(u) \
		-d password=$(KEYCLOAK_DEV_PASSWORD)

migrate: env
	cd $(BACKEND) && uv run alembic upgrade head

migrate-down: env
	cd $(BACKEND) && uv run alembic downgrade base

revision: env
	@test -n "$(m)" || (echo "用法：make revision m=\"描述\"" && exit 1)
	cd $(BACKEND) && uv run alembic revision --autogenerate -m "$(m)"

seed: env
	cd $(BACKEND) && uv run python -m app.seeds

api: env
	cd $(BACKEND) && uv run uvicorn app.main:app --reload --host $(API_HOST) --port $(API_PORT)

web-install:
	cd $(FRONTEND) && $(PNPM) install

web:
	cd $(FRONTEND) && $(PNPM) dev

web-build:
	cd $(FRONTEND) && $(PNPM) build

web-lint:
	cd $(FRONTEND) && $(PNPM) lint

web-test:
	cd $(FRONTEND) && $(PNPM) test

android-build:
	cd $(ANDROID) && ANDROID_HOME=$(ANDROID_SDK) ./gradlew :app:assembleDebug

android-test:
	cd $(ANDROID) && ANDROID_HOME=$(ANDROID_SDK) ./gradlew :app:testDebugUnitTest

test:
	cd $(BACKEND) && uv run pytest

lint:
	cd $(BACKEND) && uv run ruff check .

fmt:
	cd $(BACKEND) && uv run ruff format .

check: lint test
