#!/usr/bin/env bash
# P7 迁移演练：旧库 ipam 全量转储 -> 新建演练库 -> Alembic 迁移 -> 核对报告
set -euo pipefail

REPO=/home/archuser/projects/intersection-asset-ops
DUMP=/tmp/ipam_legacy.dump
DRILL_DB=asset_ops_legacy_drill

docker exec ipam-dev-db pg_dump -U ipam -d ipam -Fc -f /tmp/ipam_legacy.dump
docker cp ipam-dev-db:/tmp/ipam_legacy.dump "$DUMP"
echo "转储大小: $(stat -c %s "$DUMP") 字节"

docker exec iao-dev-db psql -U iao -d postgres -c "DROP DATABASE IF EXISTS ${DRILL_DB}" >/dev/null
docker exec iao-dev-db psql -U iao -d postgres -c "CREATE DATABASE ${DRILL_DB}" >/dev/null

docker cp "$DUMP" iao-dev-db:/tmp/ipam_legacy.dump
docker exec iao-dev-db pg_restore -U iao -d "$DRILL_DB" --no-owner --no-privileges /tmp/ipam_legacy.dump

echo "--- 恢复后的旧库版本 ---"
docker exec iao-dev-db psql -U iao -d "$DRILL_DB" -tAc "select version_num from alembic_version"
echo "--- 旧表行数 ---"
docker exec iao-dev-db psql -U iao -d "$DRILL_DB" -tAc \
  "select 'organizations='||count(*) from public.organizations union all
   select 'intersections='||count(*) from public.intersections union all
   select 'devices='||count(*) from public.devices union all
   select 'device_ips='||count(*) from public.device_ips union all
   select 'subnets='||count(*) from public.subnets"

cd "$REPO/backend"
export DATABASE_URL="postgresql+psycopg://iao:iao_dev_pwd@127.0.0.1:55434/${DRILL_DB}"
uv run alembic upgrade head
uv run alembic check
uv run python -m app.tools.legacy_migration verify --report ../reports/legacy-verify-rehearsal.json
