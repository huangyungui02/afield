# 出走 Afield Web

前端使用 SvelteKit 构建静态 SPA，通过官方 AI SDK 连接 FastAPI。开发时由 Vite 代理 API，生产静态文件位于 `frontend/build/`，由 Caddy 托管。

## 本地开发

在宿主机安装 Bash、Python 3.14+、uv、Node.js 22.18+ 和 pnpm 10，并按[本地启动说明](../README.md#本地启动)配置 Docker、just 与 `.env`。若通过 Corepack 管理 pnpm，先运行 `corepack enable`。从仓库根目录运行以下命令。

```bash
just install
just dev
```

打开 <http://127.0.0.1:5173>。PostgreSQL 在 Docker 中运行，Vite 和 Uvicorn 在宿主机热重载。从 `just up` 切换到 `just dev` 前先运行 `just down`。需要查询飞猪时，在宿主机安装 `flyai` CLI。

## 检查与构建

用 `just check` 运行项目检查。只检查前端时，可单独运行 `pnpm --dir frontend lint` 和 `pnpm --dir frontend check`。用 `just build` 生成生产用的前端静态站点。

## 浏览器测试

运行 `just install` 后，在另一终端启动临时 PostgreSQL。

```bash
docker run --rm --name afield-test-postgres -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:55432:5432 postgres:18-bookworm
```

Playwright 会自行启动测试后端和 Vite 前端，使用本地模型和旅游服务替身。

```bash
pnpm --dir frontend exec playwright install chromium
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/postgres pnpm --dir frontend test:e2e
```

页面位于 `src/routes/`，业务组件及状态按功能组织在 `src/lib/features/`，共享组件位于 `src/lib/components/`。Capacitor 桥接位于 `src/lib/native/`，Swift 原生组件位于 `ios/App/App/Native/`。个人 iOS 客户端的构建步骤见 [iOS 使用说明](../docs/ios.md)。
