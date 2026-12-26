# 开发约定

## 项目范围

- 首版聚焦想暂时离开日常、一个人亲近自然、寻找宁静或新鲜体验的独自旅行者。产品原则和演进方向见 [出走产品愿景](docs/product-vision.md)。
- 保持单 Agent，支持国内多目的地串联、火车、飞机、大巴、自驾、打车或轮渡各段交通（含换乘，支持单程、往返或异地结束），以及酒店住宿。
- 完整旅行依次了解体验、出行条件和已有预订，在出发地或意向区域限定的范围内推荐候选景点，再确定交通方式和预算，依次推荐交通和住宿。用户在聊天中确认基础安排后，按需规划每日行程并展示当天的门票。修改基础安排后重新确认。
- 确认采用方案与实际购买分别记录。用户通过真实预订链接自行购买；不实现代下单、支付或乘客证件存储。

## 实现原则

- 保持代码简洁，优先官方示例、API 和集成，避免重复实现框架已有能力。使用前核对已安装版本；[PydanticAI 官方参考](https://pydantic.dev/docs/ai/llms.txt)。
- 不为测试方便牺牲正式代码的简洁性，不添加仅供测试使用的可选参数、注入入口、分支或抽象。测试替身与依赖替换放在测试侧，优先使用 pytest fixture、monkeypatch、框架原生测试机制和官方测试模型；正式代码的扩展点必须有实际业务需求。
- 前端位于 frontend，使用 Svelte 5 + TypeScript + SvelteKit，样式使用 Tailwind CSS 和 shadcn-svelte，使用静态 SPA 构建与客户端路由；聊天使用官方 AI SDK，不自行实现流协议。后端位于 `app/`，使用 FastAPI 与官方 `VercelAIAdapter`，只提供 API。运行容器版时由 Caddy 托管静态 SPA，前端也可打包为个人 iOS App。本地用 `just up` 启动整套容器，用 `just logs` 查看日志，用 `just down` 停止容器。热重载开发用 `just dev`，在 Docker 中启动 PostgreSQL 并应用迁移，再在宿主机启动 Vite 和 Uvicorn。用 `just migrate` 单独更新本地数据库。生产环境用 `just prod-up`、`just prod-logs` 和 `just prod-down` 管理。业务 API 使用 PyJWT 签发的 JWT 令牌对和数据库登录会话，按用户隔离，模型及旅游服务密钥只留在后端。
- iOS App 采用 Native Shell + 单 WebView 架构。导航栏、Tab Bar、Sheet 和聊天输入框等交互优先使用系统原生组件与材质，通过 Capacitor 插件接入。SvelteKit 负责路由、页面内容及业务状态，Web 端使用对应的 Svelte 组件。
- 历史由后端 PostgreSQL 管理，使用官方 Harness `PostgresConversationStore`。业务数据使用 SQLAlchemy AsyncSession，和会话存储共用 `TravelStore` 持有的 asyncpg 连接池；浏览器提交的历史不能替代服务端记录。
- MCP 使用官方 `MCP` capability；高德 MCP 仅挂载到地图 Agent，通过工具白名单开放地点搜索、周边搜索、ID 详情和路线规划。飞猪查询使用 Harness `Skills` 及其内置的 `read_skill_file` 读取随应用发布的上游 Skill 和参考文档，由专用工具 `call_flyai` 统一执行 CLI。
- 飞猪查询成功后，按上游返回结构直接保存和读取结果，无需额外清洗或校验。需要附加本地标识时保留原有字段，展示所需的格式化在渲染时处理。
- 回复使用 DBOS 工作流和官方 `DBOSDurability` capability，队列控制并发与会话去重，原生持久流保存事件；当前保持单节点、单进程和 PostgreSQL，不维护内存运行注册表。
- 不自建 Agent 调度器、Skill 加载器、MCP 客户端、checkpoint 框架或通用工具抽象。
- 默认使用百炼 `qwen4-max`，通过 `OpenAIResponsesModel` / `AlibabaProvider` 接入，开启思考（reasoning effort 为 high），使用官方 `WebSearch` capability 启用原生搜索。
- 时间等动态信息通过工具按需获取，避免注入不断变化的系统指令。
- `app/agents/skills/flyai/` 尽量保留上游内容；更新时在 `app/agents/skills/UPSTREAM.md` 记录来源与本地变更，不为调整措辞改写上游 Skill 或官方工具描述。

## 界面风格

- 界面简约、文艺、优雅，延续现有暖色底、自然色和衬线标题。用留白、字号和对齐建立层次，少用套叠卡片、重边框、阴影和装饰性文字。
- 引导和偏好编辑应像回答几个自然的问题，或在一页纸上自由书写。用细横线或轻分隔提示输入位置，给题目和段落留出明确间距，避免密集堆叠带框字段。示例文字要比题目和实际输入更小、更淡。
- 优先复用现有组件与主题色。移动端保持实际输入清晰易读、按钮易点，键盘聚焦可见，短屏能滚动到操作区。保留可访问的控件名称和必要的状态反馈。

## 文件组织

- `app/main.py` 负责应用装配与资源生命周期；`routes/` 放 HTTP 路由，并在各自的 `APIRouter` 上声明鉴权等共同依赖；`dependencies.py` 实现鉴权、应用资源读取等 FastAPI 依赖，不在应用工厂中内嵌这些依赖。
- 数据库映射类使用单数名称（如 `User`、`Conversation`），表名使用对应的复数 snake_case（如 `users`、`conversations`），不添加 `Record` 或 `Row` 后缀。
- `agents/` 集中管理 Agent 装配、地图 Agent、工具与提示词，`chat/` 集中管理聊天执行与恢复，`db/` 负责存储，`models/` 定义业务模型，`settings.py` 统一配置。功能相关代码就近组织，不为简单逻辑增加通用层或过度拆文件。
- 前端页面放 `frontend/src/routes/`，功能代码按业务组织在 `src/lib/features/`，共用 UI 放 `src/lib/components/`，Capacitor 桥接放 `src/lib/native/`，Swift 原生组件按功能组织在 `ios/App/App/Native/`。存在两套 UI 时由功能组件统一管理业务状态与平台选择，分别维护必要的 Web 和原生实现；框架生成文件与构建产物不手动维护。

## 提示词与工具

- 系统指令、工具描述和参数说明应自然连贯，符合真实旅行咨询流程。先明确需求，再确定交通和住宿；已知信息不重复询问。
- 系统指令描述整体流程和信息边界；工具描述说明用途、调用时机、所需信息及结果如何影响下一步，避免重复堆砌限制。
- 工具调用自然衔接用户当前的决定，面向用户的回复聚焦旅行安排，不暴露内部状态、参数或执行步骤。
- 价格、库存、时刻和预订链接以真实查询结果为依据，已有预订可依据用户提供的信息。缺失和失败要明确说明，不编造数据或宣称购买成功。

## 配置与凭据

- 环境配置统一使用 Pydantic Settings，凭据使用 `SecretStr`，不直接调用 `os.getenv` 或 `load_dotenv`。
- 密钥只放环境变量或本地 `.env`，不得写入代码、文档示例、测试快照或日志。

## 文档与验证

- 用 `just format` 格式化代码，用 `just check` 运行 Ruff、前端 lint 和类型检查。按改动范围也可单独运行对应命令。修改路由、预渲染、依赖或构建配置时，以及发布前，单独运行 `just build` 验证生产构建。
- 简单改动若通过阅读差异即可确认影响，例如修改文案或调整尚未接入的模型字段，直接检查差异即可，跳过测试。复杂改动按影响范围运行相关用例，涉及交互行为变化时运行相关浏览器测试，影响多个模块或关键流程时再运行全量测试。
- README 面向首次接触项目的开源用户，优先说明用途、环境准备、安装配置、启动、使用示例和实际限制，确保命令与配置可照做。
- README 只保留简短开发入口；架构、框架 API 和内部状态等必要细节放在对应代码或单独文档，不加入调试过程和本次开发记录。
- 测试使用官方 `FunctionModel` / `TestModel` 和本地替身，默认不访问真实模型、地图或飞猪服务。需要运行全量后端测试时使用 `uv run python -m pytest -q`，区分离线验证与真实服务联调结果。
