# 会话执行与恢复

应用使用单节点、单进程和 PostgreSQL。`TravelStore` 持有业务数据库，会话历史仍由官方 PydanticAI `ConversationStore` 和 SQLAlchemy AsyncSession 保存；DBOS 系统数据库持有工作流、步骤结果、通知和原生事件流。HTTP 请求和浏览器缓存都不是执行状态的所有者。

## 代码组织

聊天执行集中在 `app/chat/`，路由保留在 `app/routes/`，业务存储保留在 `app/db/`：

| 模块 | 职责 |
| --- | --- |
| `workflows.py` | `Replies` 持有 Agent 与业务存储，提交、执行、停止回复并提供恢复查询；确认和删除共用同一队列 |
| `streams.py` | 记录和读取原生持久事件，恢复中断时的模型消息 |
| `response.py` | 订阅持久事件，交给官方 AI SDK 转换器生成 HTTP 流响应 |
| `retention.py` | 定时清理过期执行历史 |

Agent 只依赖事件记录接口；工作流依赖持久流；HTTP 响应订阅持久流，不参与执行调度。包的 `__init__.py` 不汇总导入，避免 Agent 加载事件记录接口时连带注册工作流。DBOS 持久化的类名、工作流名和步骤名保持稳定，因此这里保留 `Replies` 类名。

## 访问与部署

FastAPI 只提供 API，本地 Compose 启动 Vite 与后端；独立的 `compose.prod.yml` 启动后端、PostgreSQL 与托管静态前端的 Caddy。后端启动必须配置 `JWT_SECRET_KEY`，客户端通过账号密码取得 PyJWT 签发的 JWT 令牌对。普通 API 和官方 AI SDK 的发送、恢复、停止请求统一携带 access token，认证失败时合并刷新并重试一次；refresh token 在 iOS 使用 Keychain 保存。CORS 预检和健康检查不需要令牌，鉴权与用户归属检查在进入业务处理和提交 DBOS 工作流前完成。

## 工作流

`Replies` 是 DBOS 官方 `DBOSConfiguredInstance`，仅持有 Agent 和 TravelStore 两项运行资源，不维护任务、运行集合、锁、取消令牌或内存游标。

发送回复和删除会话进入同一个 DBOS 队列，`deduplication_id` 为会话 ID。活动操作尚未结束时，相同会话的操作返回 409。队列的 `global_concurrency` 来自 `MAX_CONCURRENT_RUNS`，默认 4；容量满时持久排队，不返回原来的 429。删除是短工作流，同样受队列控制。

每轮回复的父工作流负责读服务端历史、保存本轮输入、启动生成子工作流、保存完整或部分结果。生成子工作流使用官方 `DBOSDurability` capability；模型、MCP 和工作区操作由官方集成分步持久化。自定义业务工具、飞猪 CLI、时间查询和标题生成具有明确的 DBOS step 边界。不能把整个 Agent 运行包装成一个 step，否则中断后会重跑整轮。

父工作流持有队列名额和会话去重键，直到历史保存结束。停止请求启动确定 ID 的持久取消工作流，通过 DBOS 消息记录停止意图，取消生成子工作流并等待父工作流保存部分历史。排队中的回复先恢复父工作流处理停止意图，不调用模型。模型与 MCP 异步步骤设置 preemptible，取消无需等待完整网络响应；同步飞猪 CLI 无法被 Python 强制中断，最多等待其 60 秒超时。取消子工作流后其持久写入受 DBOS 的执行归属校验保护。

服务退出由 DBOS 关闭后台执行；工作流保持可恢复，不将所有 running 会话改成 cancelled。同一应用版本重新启动后，DBOS 自动恢复未完成的工作流。已完成步骤重放记录结果，未完成步骤可能重新调用外部服务。未捕获的执行错误成为 ERROR，向用户显示失败，不能宣称所有异常都会自动续跑。

会话与工作流通过包含会话 ID 的 workflow ID 前缀关联；查询限定父工作流名，避免将生成、取消子工作流误认为新一轮回复。运行、排队和终态直接读取 DBOS，业务库的 outcome 只用于历史元数据与没有工作流记录的旧会话；旧会话残留的 running 在接口中视为 cancelled，不影响新 DBOS 工作流恢复。没有另一份内存状态机。

## 持久流与协议

`DBOSDurability(event_stream_handler=...)` 在模型步骤内部接收实时事件。普通 `run_stream()` 在持久工作流内只能得到缓冲后的模型事件，不能用来保留实时 token 输出。

事件存入生成子工作流的 DBOS stream。每次 handler 执行先写一个片段标记，包含 DBOS step ID、该次执行的 attempt ID 和服务端消息快照；随后追加 PydanticAI 原生事件。步骤重试使用新 attempt，重连快照只重放每一步最新 attempt，丢弃中断请求的旧输出。在线订阅检测到同一步的新 attempt 时，通过官方错误事件触发前端自动重新同步，避免拼接两次模型请求的 token。

`app/chat/response.py` 将原生事件交给官方 `VercelAIEventStream.transform_stream()` 和 `streaming_response()`，不自行实现 AI SDK 流协议。HTTP 断开只关闭 DBOS reader，不取消工作流。停止或失败时，`app/chat/streams.py` 使用原生 part/delta 的 `apply` 方法重建最后未完成的模型响应，连同该步骤的消息快照保存到正式历史。流结束前等待父工作流完成保存，避免前端过早刷新。

详情返回本轮初始消息、父工作流 ID 和持久流长度作为追平位置。浏览器从基线重放整条流，AI SDK 负责消息与工具状态。每个已消费的原生事件带 transient `data-progress`，位置为 DBOS offset，不再使用 Redis 时间戳或内存 cursor。恢复时在追平前保留 IndexedDB 预览，追平后切换到实时消息。

## 数据与部署边界

`DATABASE_URL` 指定业务数据库，DBOS 默认使用同一数据库的 `dbos` schema；`DBOS_DATABASE_URL` 可指定独立的 PostgreSQL 数据库。备份和恢复需同时包含业务与执行记录。

`DBOS_RETENTION_DAYS` 默认 7 天。DBOS 原生定时工作流每小时按根工作流的完成时间，分批删除过期终态流程及子流程、步骤结果、流和事件；活动根工作流及其检查点不清理。保留时间从完成时计算，实际删除最多延后一个清理周期，停服期间不执行。过期会话详情没有恢复检查点，直接返回业务库中的最终消息；聊天历史、商品和安排不受影响。删除会话只立即删除业务记录，其执行历史仍按此策略过期。PostgreSQL 通过 autovacuum 回收过期行供后续写入复用。

业务写入使用稳定的方案 ID、商品链接和完整消息快照保持重放幂等，DBOS 并不会把独立业务事务和系统数据库提交变成分布式事务。外部模型或工具在步骤未记成功时可能重复请求；不依赖外部调用恰好一次，不执行支付、下单等不可逆操作。

DBOS 默认根据代码计算应用版本。相同代码重启可以恢复；更新代码前应等待活动回复结束，不能通过随意固定版本号来强行重放不兼容代码。当前部署仍保持单节点、单进程，磁盘损坏和整机不可用需要依靠备份恢复，不能等同于高可用。

## 验证

Python 测试使用真实 DBOS 和 PostgreSQL，模型使用官方 FunctionModel/TestModel，本地工具替身不访问旅游服务。独立进程测试会在模型产生部分输出后分别强制终止进程、正常关闭应用，再启动相同代码，验证已完成工具与模型步骤不重复、未完成模型请求重跑、旧部分输出被替换、用户消息不重复。

浏览器测试覆盖发送、停止、刷新、切换、后台生成、工具卡片和恢复预览。IndexedDB 只作可丢弃缓存，最终历史始终来自服务端。
