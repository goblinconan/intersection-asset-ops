-- 开发库初始化：仅安装业务所需的 PostgreSQL 扩展。
-- 时区与校验参数在 docker-compose.dev.yml 中设置。
-- 该脚本只在数据卷首次创建时执行；已有库通过 Alembic 迁移维护。

CREATE EXTENSION IF NOT EXISTS btree_gist;
