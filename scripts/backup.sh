#!/usr/bin/env bash
# IAOMP 生产库全量备份
# - pg_dump 自定义格式（-Fc），同时生成 SHA256 与关键表行数清单
# - 备份完成登记 public.backup_records，并按保留期清理本地旧备份
# 用法：bash scripts/backup.sh
# 环境变量：BACKUP_CONTAINER / BACKUP_DIR / RETENTION_DAYS，缺省读取 deploy/.env.prod
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -f deploy/.env.prod ]]; then
    # shellcheck disable=SC1091
    set -a
    source deploy/.env.prod
    set +a
fi

CONTAINER="${BACKUP_CONTAINER:-iao-prod-db}"
DB="${POSTGRES_DB:-asset_ops}"
DB_USER="${POSTGRES_USER:-iao}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
OUT_DIR="${BACKUP_DIR:-backups}"

# 备份完整性核对的关键表：覆盖旧库、资产、网络、工单、巡检与审计
MANIFEST_TABLES=(
    public.organizations
    public.intersections
    public.devices
    public.device_ips
    asset.assets
    ipam.prefixes
    ipam.ip_addresses
    itsm.work_orders
    inspection.inspection_tasks
    audit_logs
    alembic_version
)

psql_scalar() {
    docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB" -tAc "$1" | tr -d '\r' | sed 's/^ *//;s/ *$//'
}

mkdir -p "$OUT_DIR"
TS="$(date +%Y%m%d-%H%M%S)"
FILE="$OUT_DIR/iao-${DB}-${TS}.dump"
START_SECONDS=$(date +%s)

echo "[1/5] 导出数据库 ${DB} ..."
docker exec "$CONTAINER" pg_dump -U "$DB_USER" -d "$DB" -Fc --no-owner --no-privileges >"$FILE"
SIZE=$(stat -c %s "$FILE")
if [[ "$SIZE" -le 0 ]]; then
    echo "备份文件为空，终止" >&2
    exit 1
fi

echo "[2/5] 计算校验和与逐表行数 ..."
SHA=$(sha256sum "$FILE" | awk '{print $1}')
printf '%s  %s\n' "$SHA" "$(basename "$FILE")" >"$FILE.sha256"
: >"$FILE.manifest.tsv"
for table in "${MANIFEST_TABLES[@]}"; do
    if [[ "$table" == "alembic_version" ]]; then
        # 迁移版本记录值本身，而不是行数，便于恢复后核对版本
        value=$(psql_scalar "SELECT version_num FROM public.alembic_version")
    else
        value=$(psql_scalar "SELECT count(*) FROM ${table}")
    fi
    printf '%s\t%s\n' "$table" "$value" >>"$FILE.manifest.tsv"
done

echo "[3/5] 校验备份可读取 ..."
docker cp "$FILE" "$CONTAINER:/tmp/iao_backup_check.dump" >/dev/null
OBJECTS=$(docker exec "$CONTAINER" pg_restore --list /tmp/iao_backup_check.dump | grep -c ';' || true)
docker exec "$CONTAINER" rm -f /tmp/iao_backup_check.dump
if [[ "$OBJECTS" -le 0 ]]; then
    echo "pg_restore 无法解析备份文件，终止" >&2
    exit 1
fi

echo "[4/5] 登记备份记录 ..."
ELAPSED=$(( $(date +%s) - START_SECONDS ))
docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB" -v ON_ERROR_STOP=1 -q -c "
INSERT INTO public.backup_records
    (backup_type, status, started_at, finished_at, size_bytes, storage_path, checksum,
     retention_until, message, triggered_by)
VALUES
    ('FULL', 'SUCCESS', now() - interval '${ELAPSED} seconds', now(), ${SIZE},
     '${FILE}', '${SHA}', now() + interval '${RETENTION_DAYS} days',
     'pg_dump 全量备份（脚本）', 'scripts/backup.sh')
"

echo "[5/5] 清理超过 ${RETENTION_DAYS} 天的本地备份 ..."
REMOVED=$(find "$OUT_DIR" -maxdepth 1 -type f -name 'iao-*.dump*' -mtime +"$RETENTION_DAYS" -print -delete | wc -l)

echo "备份完成"
echo "  文件：${FILE}"
echo "  大小：${SIZE} 字节"
echo "  SHA256：${SHA}"
echo "  可读对象：${OBJECTS} 个"
echo "  清理旧文件：${REMOVED} 个（保留 ${RETENTION_DAYS} 天）"
