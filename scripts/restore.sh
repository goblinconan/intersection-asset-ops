#!/usr/bin/env bash
# IAOMP 备份恢复与核对
# 默认恢复到演练库 asset_ops_restore_drill，不触碰生产库；
# 若需覆盖生产库必须先显式传入 --target <生产库名> --allow-overwrite。
# 用法：
#   bash scripts/restore.sh                       # 使用最近一次备份
#   bash scripts/restore.sh --backup backups/xx.dump --target asset_ops_restore_drill
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f deploy/.env.prod ]]; then
    # shellcheck disable=SC1091
    set -a
    source deploy/.env.prod
    set +a
fi

CONTAINER="${RESTORE_CONTAINER:-iao-prod-db}"
SOURCE_DB="${POSTGRES_DB:-asset_ops}"
DB_USER="${POSTGRES_USER:-iao}"
BACKUP_FILE="${BACKUP_FILE:-}"
TARGET_DB="asset_ops_restore_drill"
ALLOW_OVERWRITE=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --backup)
            BACKUP_FILE="$2"
            shift 2
            ;;
        --target)
            TARGET_DB="$2"
            shift 2
            ;;
        --container)
            CONTAINER="$2"
            shift 2
            ;;
        --allow-overwrite)
            ALLOW_OVERWRITE=true
            shift
            ;;
        -h | --help)
            sed -n '2,8p' "${BASH_SOURCE[0]}"
            exit 0
            ;;
        *)
            echo "未知参数：$1" >&2
            exit 2
            ;;
    esac
done

if [[ -z "$BACKUP_FILE" ]]; then
    BACKUP_FILE=$(ls -1t backups/iao-*.dump 2>/dev/null | head -n 1 || true)
fi
if [[ -z "$BACKUP_FILE" || ! -f "$BACKUP_FILE" ]]; then
    echo "未找到备份文件，请先执行 bash scripts/backup.sh 或用 --backup 指定" >&2
    exit 1
fi
if [[ "$TARGET_DB" == "$SOURCE_DB" && "$ALLOW_OVERWRITE" != "true" ]]; then
    echo "拒绝覆盖生产库 ${TARGET_DB}：如确需覆盖请追加 --allow-overwrite" >&2
    exit 1
fi

echo "[1/6] 校验备份校验和 ..."
ACTUAL_SHA=$(sha256sum "$BACKUP_FILE" | awk '{print $1}')
if [[ -f "$BACKUP_FILE.sha256" ]]; then
    EXPECTED_SHA=$(awk '{print $1}' "$BACKUP_FILE.sha256")
    if [[ "$EXPECTED_SHA" != "$ACTUAL_SHA" ]]; then
        echo "校验和不匹配：期望 ${EXPECTED_SHA}，实际 ${ACTUAL_SHA}" >&2
        exit 1
    fi
    echo "  SHA256 匹配：${ACTUAL_SHA}"
else
    echo "  未找到校验和文件，跳过比对（实际 ${ACTUAL_SHA}）"
fi

if [[ ! -f "$BACKUP_FILE.manifest.tsv" ]]; then
    echo "缺少行数清单 ${BACKUP_FILE}.manifest.tsv，无法核对恢复结果" >&2
    exit 1
fi

echo "[2/6] 重建演练库 ${TARGET_DB} ..."
docker exec "$CONTAINER" psql -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 -q \
    -c "DROP DATABASE IF EXISTS \"${TARGET_DB}\""
docker exec "$CONTAINER" psql -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 -q \
    -c "CREATE DATABASE \"${TARGET_DB}\""

echo "[3/6] 恢复备份到 ${TARGET_DB} ..."
START_SECONDS=$(date +%s)
docker cp "$BACKUP_FILE" "$CONTAINER:/tmp/iao_restore.dump" >/dev/null
docker exec "$CONTAINER" pg_restore -U "$DB_USER" -d "$TARGET_DB" \
    --no-owner --no-privileges --exit-on-error /tmp/iao_restore.dump
docker exec "$CONTAINER" rm -f /tmp/iao_restore.dump
ELAPSED=$(( $(date +%s) - START_SECONDS ))

echo "[4/6] 逐表核对行数 ..."
FAILED=0
while IFS=$'\t' read -r table expected; do
    if [[ "$table" == "alembic_version" ]]; then
        # 版本号在第 5 步单独核对
        continue
    fi
    actual=$(docker exec "$CONTAINER" psql -U "$DB_USER" -d "$TARGET_DB" -tAc \
        "SELECT count(*) FROM ${table}" | tr -d '\r' | sed 's/^ *//;s/ *$//')
    if [[ "$actual" == "$expected" ]]; then
        printf '  PASS  %-38s %s\n' "$table" "$actual"
    else
        printf '  FAIL  %-38s 期望 %s，实际 %s\n' "$table" "$expected" "$actual"
        FAILED=$((FAILED + 1))
    fi
done <"$BACKUP_FILE.manifest.tsv"

echo "[5/6] 核对迁移版本 ..."
BACKUP_REVISION=$(awk -F'\t' '$1 == "alembic_version" {print $2}' "$BACKUP_FILE.manifest.tsv")
RESTORED_REVISION=$(docker exec "$CONTAINER" psql -U "$DB_USER" -d "$TARGET_DB" -tAc \
    "SELECT version_num FROM public.alembic_version" | tr -d '\r' | sed 's/^ *//;s/ *$//')
if [[ -n "$BACKUP_REVISION" && "$BACKUP_REVISION" == "$RESTORED_REVISION" ]]; then
    echo "  PASS  迁移版本一致：${RESTORED_REVISION}"
else
    echo "  FAIL  迁移版本不一致：备份 ${BACKUP_REVISION:-未知}，恢复后 ${RESTORED_REVISION:-未知}" >&2
    FAILED=$((FAILED + 1))
fi

echo "[6/6] 恢复结论 ..."
if [[ "$FAILED" -gt 0 ]]; then
    echo "恢复失败：${FAILED} 张表行数不一致" >&2
    exit 1
fi
echo "恢复成功：${TARGET_DB}，耗时 ${ELAPSED} 秒，核对表全部一致"
echo "演练库保留在 ${CONTAINER}:${TARGET_DB}，确认后可执行 DROP DATABASE 清理"
