# 出走 Afield Web

前端使用 SvelteKit 构建静态 SPA，通过官方 AI SDK 连接 FastAPI。开发时由 Vite 代理 API，生产静态文件位于 `frontend/build/`，由 Caddy 托管。

## 本地开发

从仓库根目录运行 `docker compose up --build`，打开 <http://127.0.0.1:5173>。Compose 同时启动 PostgreSQL、后端和带热更新的 Vite 前端。后端凭据和初始账号配置见 [根目录 README](../README.md#本地启动)。

## 检查与构建

在宿主机运行下列命令需要 Node.js 22.18+ 和 pnpm 10。若通过 Corepack 管理 pnpm，先运行 `corepack enable`。以下命令从仓库根目录执行。

```bash
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend check
pnpm --dir frontend build
```

## 浏览器测试

先按 [后端测试说明](../README.md#参与开发) 启动临时 PostgreSQL 并运行 `uv sync`。Playwright 会自行启动测试后端和 Vite 前端，使用本地模型和旅游服务替身。

```bash
pnpm --dir frontend exec playwright install chromium
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/postgres pnpm --dir frontend test:e2e
```

页面位于 `src/routes/`，聊天功能位于 `src/lib/chat/`，共享组件位于 `src/lib/components/`。个人 iOS 客户端的构建步骤见 [iOS 使用说明](../docs/ios.md)。
