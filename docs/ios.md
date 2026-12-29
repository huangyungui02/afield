# 出走 Afield 个人 iOS 客户端

客户端将 SvelteKit 静态页面打包进 Capacitor，连接同一个 FastAPI 后端；聊天、回复恢复与行程仍由后端保存。App 仅在个人设备安装，不做分发；使用账号密码登录，业务数据按用户隔离。同一前端也由生产 Caddy 托管，可直接使用浏览器登录。

默认 Bundle Identifier 为 `com.afield.personal`。iOS 原生导航壳（双 TabBar、原生 Navigation Stack 与单 `WKWebView` 复用）的设计与实现细节见 [iOS Native Shell 架构与实现](ios-native-shell.md)。

## 本地 iPhone 模拟器

安装 iOS 模拟器运行时，按[本地启动说明](../README.md#本地启动)配置根目录 `.env`，并按下文安装前端依赖。然后从仓库根目录运行以下命令。

```bash
just up
just ios-simulator
```

`just ios-simulator` 使用 `http://localhost:5173` 构建前端。Capacitor 会同步前端，并在你选定的 iPhone 模拟器上安装和启动 App。后端 `CORS_ORIGINS` 需包含 `capacitor://localhost`。模拟器构建无需设置前端环境变量，切回 HTTPS 后端时按下文执行 `just ios-sync`。

## 准备 HTTPS 后端

按 [README 的生产部署步骤](../README.md#docker-生产部署)，用 `just prod-up` 部署前端、后端与 Caddy，配置真实域名和服务端 `JWT_SECRET_KEY`。开放 80、443，后端 7932 只在容器网络内可访问。Caddy 自动申请并续期证书，FastAPI 不托管网页。

后端 `.env` 保留 iOS WebView 来源：

```dotenv
CORS_ORIGINS=["capacitor://localhost"]
```

跨域配置允许 WebView 发送请求，业务接口仍统一校验访问令牌；健康检查和 CORS 预检无需令牌。修改服务端配置后执行生产 Compose 的 `up -d` 重新创建容器。

## 配置和构建客户端

需要 macOS、Xcode 27+ 和已安装的 iOS SDK，以及 Node.js 24+ 和 pnpm 10。工程使用 Capacitor 9 和 Swift Package Manager，支持 iOS 16+，首次编译会从本地 npm 依赖编译 Capacitor 源码。

```bash
pnpm --dir frontend install --frozen-lockfile
cp frontend/.env.example frontend/.env.local
```

在 `frontend/.env.local` 填写后端地址（不含 `/api`）：

```dotenv
VITE_API_BASE_URL=https://travel.example.com
```

这个地址也用于生成网页邀请链接，需能访问 Caddy 托管的网页。JWT 签名密钥与旅游服务密钥始终留在后端。登录后 access token 只存在内存，refresh token 使用 `@aparajita/capacitor-secure-storage` 保存到 iOS Keychain。初始账号由后端启动时根据 `.env` 中的 `INITIAL_USERNAME` 和 `INITIAL_PASSWORD` 自动创建，其他用户可凭邀请码注册。

本地网页调试使用 `just dev`，Vite 将 API 请求代理到本地后端。用 `just up` 运行容器版时，Caddy 提供同源 API 代理。网页使用 localStorage 保存 refresh token。

```bash
just ios-sync
just ios-open
```

`just ios-sync` 先构建静态页面，再同步到已纳入仓库的 `frontend/ios` 工程。修改前端或后端地址后需要重新执行。无需再次运行 `cap add ios`。

在 Xcode 中选择 App scheme 和 iPhone 模拟器，点击 Run。真机运行需要在 Signing & Capabilities 选择自己的 Team，并将 Bundle Identifier 改为自己可用的标识；同时更新 `frontend/capacitor.config.ts` 中的 `appId`，保持一致。

也可执行 `pnpm --dir frontend ios:run` 选择设备。手机的 `localhost` 指手机自身；只有模拟器可用 Mac 的本机地址。推荐模拟器和真机统一使用可访问的 HTTPS 后端，不开启全局 HTTP 放行。

## 验证

依次检查新建会话、流式回复、切换会话、停止回复、发送文字确认并规划行程，以及删除会话；生成期间切到后台再返回，检查历史和回复流能恢复。预订链接需在真机检查是否能打开目标页面。

App 的页面随安装包提供，但查询和聊天需要连接后端。个人安装按上文配置签名，TestFlight 和 App Store 分发尚未配置。

在项目根目录的 `.env` 填写 `AMAP_JSAPI_KEY`，使 `just ios-sync` 将它写入客户端。部署服务器的根目录 `.env` 填写同一个 Key 和 `AMAP_JSAPI_SECURITY_CODE`，供 Caddy 转发高德地图请求。在高德控制台核对 Key 的域名配置。换 Key 后重新构建网页和 iOS App，并更新服务器的代理配置。部署后在网页和真机打开一张含两个已核实地点的新行程卡片，检查底图和点位。如果底图加载失败，仍可查看站点并在高德地图中打开已核实的地点。

启动时若显示无法连接服务器，检查构建时的 `VITE_API_BASE_URL`、设备网络、HTTPS 证书，以及后端是否允许 `capacitor://localhost` 跨域来源。登录失效时重新输入账号密码。修改前端配置后重新执行 `just ios-sync` 并在 Xcode 中安装。

保留 `capacitor.config.ts` 中的 `server.appStartPath: '/'`，让入口为 `capacitor://localhost/`。无路径入口 `capacitor://localhost` 在根布局请求失败时会触发 SvelteKit 重载，表现为白屏、闪烁和重复的 `WebView loaded`。
