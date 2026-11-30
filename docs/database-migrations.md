# 数据库迁移

开发和生产 Compose 的 `migrate` 服务在 PostgreSQL 就绪后运行 `alembic upgrade head`。迁移成功后 API 才启动。Alembic 使用 `DATABASE_URL`，管理 `app.db.tables.Base` 中的业务表。DBOS 使用自身的迁移管理系统表。

## 接管已有数据库

基线版本 `0001` 对应引入 Alembic 前的业务表。如果旧版本已初始化数据库，请在第一次升级时执行以下步骤。新数据库直接走 Compose 的正常启动流程。

1. 等当前回复结束，停止 API 写入，备份 PostgreSQL 并确认可以恢复。
2. 在隔离环境恢复一份备份，用 Alembic 基线创建空库作为参照，核对两边的业务表、列、索引和约束。可用 `pg_dump --schema-only --schema=public --exclude-table=public.alembic_version --no-owner --no-privileges` 比较结构。核对后，可在恢复副本上试跑 `alembic stamp 0001`、`alembic upgrade head`、`alembic check`，再确认已有会话和账号仍能读取。
3. 确认旧数据库符合基线后，用新版本镜像登记 `0001`，再启动服务。以下是生产命令。开发环境使用相同命令，省略 `-f compose.prod.yml`。

```bash
docker compose -f compose.prod.yml build migrate
docker compose -f compose.prod.yml run --rm migrate alembic stamp 0001
docker compose -f compose.prod.yml up -d --build
docker compose -f compose.prod.yml logs migrate
```

`stamp 0001` 只写版本记录。若备份副本与基线存在结构差异，先查明差异并补齐，再接管原库。后续版本由 `upgrade head` 应用增量迁移。

## 新增迁移

更新业务表模型后，在项目根目录使用指向已升级的开发数据库的 `DATABASE_URL` 生成迁移。

```bash
uv run alembic revision --autogenerate -m "describe schema change"
uv run alembic upgrade head
uv run alembic check
```

提交前审查生成的迁移，尤其是删除和重命名操作，并在有数据的测试库验证升级。需要预览 SQL 时运行 `uv run alembic upgrade <当前版本>:head --sql`。
