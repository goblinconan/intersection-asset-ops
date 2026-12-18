#!/usr/bin/env bash
# IAOMP 部署冒烟：统一入口、健康探针、认证与核心只读接口
# 用法：bash scripts/smoke.sh [--base-url http://127.0.0.1:8090]
# 账号来自开发域内置用户，可用 SMOKE_USER / SMOKE_PASSWORD 覆盖
set -uo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8090}"
SMOKE_USER="${SMOKE_USER:-sysadmin}"
SMOKE_PASSWORD="${SMOKE_PASSWORD:-Ipam@12345}"
REALM="${KEYCLOAK_REALM:-intersection-asset-ops}"
CLIENT_ID="${KEYCLOAK_CLIENT_ID:-iao-web}"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --base-url)
            BASE_URL="$2"
            shift 2
            ;;
        -h | --help)
            sed -n '2,5p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        *)
            echo "未知参数：$1" >&2
            exit 2
            ;;
    esac
done
BASE_URL="${BASE_URL%/}"

BODY_FILE=$(mktemp)
trap 'rm -f "$BODY_FILE"' EXIT
PASS=0
FAIL=0

ok() {
    echo "PASS  $1"
    PASS=$((PASS + 1))
}

ng() {
    echo "FAIL  $1"
    FAIL=$((FAIL + 1))
}

request() { # method url [token] -> 输出 HTTP 状态码，响应体写入 BODY_FILE
    local method=$1 url=$2 token=${3:-}
    local args=(-sS -o "$BODY_FILE" -w '%{http_code}' -X "$method")
    if [[ -n "$token" ]]; then
        args+=(-H "Authorization: Bearer $token")
    fi
    curl "${args[@]}" "$url" 2>/dev/null || echo "000"
}

expect_status() { # 名称 地址 [期望码] [令牌]
    local name=$1 url=$2 expected=${3:-200} token=${4:-}
    local code
    code=$(request GET "$url" "$token")
    if [[ "$code" == "$expected" ]]; then
        ok "$name ($code)"
    else
        ng "$name (期望 $expected，实际 $code)"
    fi
}

expect_body() { # 名称 期望包含的文本
    local name=$1 pattern=$2
    if grep -q -- "$pattern" "$BODY_FILE"; then
        ok "$name"
    else
        ng "$name（响应缺少 ${pattern}）"
    fi
}

echo "冒烟目标：${BASE_URL}"

# 1. 入口与探针
expect_status "统一入口存活" "$BASE_URL/healthz"
expect_body "入口存活内容" "ok"
expect_status "应用健康检查" "$BASE_URL/health"
expect_body "应用版本信息" "version"
expect_status "数据库就绪探针" "$BASE_URL/health/ready"
expect_body "数据库连通" "ready"

# 2. 认证端点
expect_status "OIDC 发现文档" "$BASE_URL/realms/${REALM}/.well-known/openid-configuration"
expect_body "OIDC issuer" "issuer"

# 3. 令牌与身份
TOKEN_CODE=$(curl -sS -o "$BODY_FILE" -w '%{http_code}' \
    -d "grant_type=password" -d "client_id=${CLIENT_ID}" \
    -d "username=${SMOKE_USER}" -d "password=${SMOKE_PASSWORD}" \
    "$BASE_URL/realms/${REALM}/protocol/openid-connect/token" 2>/dev/null || echo "000")
TOKEN=$(sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p' "$BODY_FILE" | head -n 1)
if [[ "$TOKEN_CODE" == "200" && -n "$TOKEN" ]]; then
    ok "开发账号获取令牌 ($TOKEN_CODE)"
else
    ng "开发账号获取令牌 (期望 200，实际 $TOKEN_CODE)"
fi

if [[ -n "$TOKEN" ]]; then
    expect_status "当前用户身份" "$BASE_URL/api/v1/auth/me" 200 "$TOKEN"
    expect_body "身份用户名" "$SMOKE_USER"

    # 4. 核心只读接口（P1–P6 各模块）
    for path in \
        "/api/v1/orgs/organizations?page=1&page_size=1" \
        "/api/v1/sites?page=1&page_size=1" \
        "/api/v1/models?page=1&page_size=1" \
        "/api/v1/assets?page=1&page_size=1" \
        "/api/v1/ipam/domains?page=1&page_size=1" \
        "/api/v1/ipam/prefixes?page=1&page_size=1" \
        "/api/v1/monitoring/sources?page=1&page_size=1" \
        "/api/v1/alerts?page=1&page_size=1" \
        "/api/v1/work-orders?page=1&page_size=1" \
        "/api/v1/automation/templates?page=1&page_size=1" \
        "/api/v1/inventory/warehouses?page=1&page_size=1" \
        "/api/v1/ai/recommendations?page=1&page_size=1" \
        "/api/v1/gis/overview" \
        "/api/v1/inspection/plans?page=1&page_size=1" \
        "/api/v1/system/backups?page=1&page_size=1"; do
        expect_status "接口 ${path%%\?*}" "${BASE_URL}${path}" 200 "$TOKEN"
    done
else
    ng "认证接口冒烟（未取得令牌，跳过）"
fi

# 5. 前端静态资源
expect_status "前端首页" "$BASE_URL/"
expect_body "前端挂载节点" 'id="root"'
expect_status "接口文档" "$BASE_URL/api/docs"

echo "----------------------------------------"
echo "冒烟结果：通过 ${PASS}，失败 ${FAIL}"
if [[ "$FAIL" -gt 0 ]]; then
    exit 1
fi
echo "冒烟通过：${BASE_URL}"
