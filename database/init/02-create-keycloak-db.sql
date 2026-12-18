-- 生产初始化：Keycloak 使用独立数据库，与业务库隔离。
-- 只在数据卷首次创建时执行；已有环境请手工建库。
SELECT 'CREATE DATABASE keycloak'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'keycloak')\gexec
