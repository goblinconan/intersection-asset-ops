-- 开发库初始化：仅安装业务所需的 PostgreSQL 扩展。
-- 时区与校验参数在 docker-compose.dev.yml 中设置。
-- 该脚本只在数据卷首次创建时执行；已有库通过 Alembic 迁移维护。

-- 资产与生命周期模型所需的约束与通用函数
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 路口与设备的空间位置、区域范围查询
CREATE EXTENSION IF NOT EXISTS postgis;

-- 组织/区域层级（可选能力，先启用便于后续建模）
CREATE EXTENSION IF NOT EXISTS ltree;
