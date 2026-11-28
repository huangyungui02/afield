# 账号和登录

账号使用用户名和密码，PyJWT 签发 HS256 JWT，pwdlib 使用 Argon2 哈希密码。服务端 `JWT_SECRET_KEY` 至少 32 个字符，使用 `openssl rand -hex 32` 生成，不传入前端。更换签名密钥会使旧令牌失效。

- `POST /api/auth/register`：JSON `username`、`password`、`invite_code`，成功返回 201 和令牌对。未知或已停用账号的邀请码返回 400，用户名已被使用返回 409。
- `POST /api/auth/login`：JSON `username`、`password`，返回 `access_token`、`refresh_token` 和 `token_type`。
- `POST /api/auth/refresh`：JSON `refresh_token`，返回新的令牌对；旧 refresh token 失效。
- `GET /api/auth/me`：使用 access token 返回当前用户的 ID、用户名和专属邀请码。
- `POST /api/auth/logout`：使用 access token，撤销当前登录会话。

access token 有效期 15 分钟。每次登录创建一条 `auth_sessions`，最终到期时间为登录后 30 天，刷新不延长最终期限。数据库仅保存当前 refresh token 的 SHA-256 摘要。两个令牌携带用户 `sub` 和会话 `sid`，接口严格区分令牌类型。

刷新时按用户、登录会话顺序加行锁，校验当前摘要并原子轮换。旧令牌重用返回 401。客户端合并同一页面内的并发刷新，业务请求认证失败最多刷新重试一次。浏览器使用单个标签页；当前未实现跨标签页的刷新协调。

业务请求校验 JWT 后，查询有效登录会话和启用的用户。退出会撤销当前登录会话，停用用户后其访问令牌立即失效。聊天会话通过 `user_id` 归属用户，商品、方案与工作流操作均先检查会话归属。已提交的后台回复不因退出而取消。

iOS refresh token 保存在 Keychain；access token 只保存在内存。网页 refresh token 保存在 localStorage。IndexedDB 聊天缓存按用户分库，旧的无归属缓存不再读取。

在 `.env` 中配置必填的 `INITIAL_USERNAME` 和 `INITIAL_PASSWORD`，后端启动时自动创建初始用户，已有同名用户时跳过。初始用户和注册用户使用相同的用户名及密码规则。用户名统一转小写，密码为 8 至 128 个字符，数据库只保存 Argon2 哈希。

每个账号创建时随机生成唯一邀请码。启用账号的邀请码可重复使用，停用账号后其邀请码失效。网页邀请链接使用 `/register?invite=…`，打开后自动填入邀请码。注册时在同一事务中创建用户和登录会话。公网部署应在入口为登录和注册接口设置限流。
