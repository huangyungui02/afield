# 出走 Afield

**Go Somewhere. Find Yourself.**

出走是为想独自旅行的人设计的 AI 旅行伙伴，从一个还没成形的念头开始。

> 最近想一个人出去走走。想换个地方待几天，至于去哪儿、做什么，还没想好。

出走想陪你找到一个值得出发的理由，按自己的节奏度过一段对你有意义的旅程。也许是去山里安静住两晚，也许是到陌生小镇看看当地人怎么过日子。想体验什么、想留下些什么，都由你决定。更多见 [出走产品愿景](docs/product-vision.md)。

## 当前版本

目前只实现了基础旅行规划，提供网页和个人 iOS 客户端。你可以在对话里看看有哪些地方可去，查询交通、住宿和路线，并在确认交通和住宿后按需安排每天。有已核实点位的行程可以在地图上查看。

## 本地启动

安装 Docker Engine 或 Docker Desktop，并确认 `docker compose version` 可用。以下命令从仓库根目录运行。

```bash
cp .env.example .env
openssl rand -hex 32
```

将生成的随机值填入 `.env` 的 `JWT_SECRET_KEY`，并填写以下配置。初次使用可以保留模板中的其他默认值。

| 配置项 | 填写内容 |
| --- | --- |
| `INITIAL_USERNAME`、`INITIAL_PASSWORD` | 初始账号。用户名支持字母、数字、下划线、点和连字符，统一转为小写；密码为 8 至 128 个字符。 |
| `JWT_SECRET_KEY` | 至少 32 个字符的随机签名密钥。 |
| `DASHSCOPE_API_KEY` | [阿里云百炼 API Key](https://help.aliyun.com/zh/model-studio/get-api-key)。默认模型为 `qwen4-max`，默认接入地址为北京地域；使用其他地域或业务空间时按控制台配置 `DASHSCOPE_BASE_URL`。 |
| `AMAP_MAPS_API_KEY` | 地点和路线查询使用的[高德 Web 服务 Key](https://console.amap.com/)。 |
| `AMAP_JSAPI_KEY`、`AMAP_JSAPI_SECURITY_CODE` | 每日行程地图使用的[高德 Web 端 JS API Key 和安全密钥](https://lbs.amap.com/api/javascript-api-v2/guide/abc/jscode)。Key 在构建时写入前端，安全密钥由地图代理使用。按实际访问地址配置 Key 的域名限制，换 Key 后重新构建前端。 |
| `QWEATHER_API_HOST`、`QWEATHER_API_KEY` | [和风天气控制台](https://console.qweather.com/)分配的 API Host 和 Key。Host 只填域名。 |
| `FLYAI_API_KEY`（可选） | 飞猪查询凭据。可先试用，正式 Key 的获取方式见[飞猪快速开始](https://flyai.open.fliggy.com/docs/quickstart)。 |

凭据保存在后端运行环境，请勿提交 `.env`。本地和生产 Compose 都会为业务数据库及 DBOS 设置容器内的 PostgreSQL 连接地址。其他可选项见 [.env.example](.env.example)。

```bash
docker compose up --build -d
```

安装了 just 1.52 或更新版本时，也可以用以下命令启动。

```bash
just up
```

打开 <http://127.0.0.1:5173>，用初始账号登录。后端启动时创建该账号，已有同名账号会保留原密码。其他人可凭邀请码注册。在侧栏选择「邀请好友」即可复制邀请码或注册链接，打开链接会自动填入邀请码。

首次构建会下载依赖。Compose 启动 PostgreSQL、执行数据库迁移，再启动 FastAPI 和托管静态前端的 Caddy。镜像已包含飞猪 CLI。本地 API 文档位于 <http://127.0.0.1:7932/docs>。

## Docker 生产部署

在服务器上准备同样的 `.env`，将 `DOMAIN` 改为指向服务器的真实域名，并开放公网 TCP 80、443。生产环境由 Caddy 托管静态页面、代理 API 并申请和续期 HTTPS 证书。

在服务器上安装 Docker Compose 后，从仓库根目录启动生产环境。Compose 会先运行数据库迁移，再启动后端。

```bash
docker compose -f compose.prod.yml up -d --build
```

也可以运行 `just prod-up`。

打开 `https://你的域名` 登录，可用 `https://你的域名/api/health` 检查后端。网页和 API 共用域名，后端和数据库端口留在 Compose 网络内。生产项目名为 `afield`，本地项目名为 `afield-dev`，两份 Compose 分别运行并使用各自的数据卷。

更新代码或 `.env` 后，等正在生成的回复结束，再运行部署命令。

## iOS 个人客户端

可在 Mac 上通过 Xcode 安装到 iPhone 模拟器，或为个人设备签名安装。App 连接同一个后端，使用同一账号即可查看网页中的旅行。模拟器、HTTPS 后端和真机构建步骤见 [iOS 使用说明](docs/ios.md)。

## 当前限制

- 推荐目前依据这次对话里表达的偏好。长期个人偏好、跨旅程记忆，以及基于这些信息的个性化推荐尚未实现。
- 行程地图、景点和酒店介绍、购物袋、行程编辑等功能仍待完善。
- 独立的旅行手记、照片和地点归档尚未实现。
- 规划较复杂的行程时，助手可能需要多次查询交通、住宿和路线，等待时间会更长。
- 住宿候选取决于飞猪的查询结果，民宿和客栈的覆盖随目的地而异。售票期外可能查不到班次或票价。
- 旅途中可在对话里询问路线和临时调整安排。自动定位与实时导航仍属于后续方向。
- 当前按单节点、单后端进程部署。同版本服务重启后可以继续未完成的回复，中断中的模型或工具请求可能重试。详见 [会话执行与恢复](docs/chat-recovery.md)。
