SHELL := /bin/bash
COMPOSE := docker compose -f deploy/docker-compose.dev.yml --env-file .env
BACKEND := backend
API_HOST ?= 127.0.0.1
API_PORT ?= 8000

.DEFAULT_GOAL := help

.PHONY: help env install dev-up dev-down dev-logs migrate migrate-down revision seed api test lint fmt check

help:
	@echo "Intersection IPAM 开发命令"
	@echo "  make env           复制 .env.example 为 .env（已存在则跳过）"
	@echo "  make install       安装后端依赖（uv，Python 3.13）"
	@echo "  make dev-up        启动开发数据库（PG17 -> 127.0.0.1:55433）"
	@echo "  make dev-down      停止开发数据库"
	@echo "  make dev-logs      查看数据库日志"
	@echo "  make migrate       Alembic 升级到 head"
	@echo "  make migrate-down  Alembic 回退到 base"
	@echo "  make revision m=  生成迁移脚本"
	@echo "  make seed          写入基础字典数据（B1 起生效）"
	@echo "  make api           启动 API（热重载，8000）"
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
		if $(COMPOSE) exec -T db pg_isready -U $${POSTGRES_USER:-ipam} -d $${POSTGRES_DB:-ipam} >/dev/null 2>&1; then \
			echo "PostgreSQL 就绪：127.0.0.1:55433"; exit 0; \
		fi; sleep 1; \
	done; echo "PostgreSQL 启动超时，请执行 make dev-logs 查看"; exit 1

dev-down:
	$(COMPOSE) down

dev-logs:
	$(COMPOSE) logs -f --tail=100 db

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

test:
	cd $(BACKEND) && uv run pytest

lint:
	cd $(BACKEND) && uv run ruff check .

fmt:
	cd $(BACKEND) && uv run ruff format .

check: lint test
