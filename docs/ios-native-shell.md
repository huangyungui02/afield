# iOS Native Shell 架构与实现

iOS 客户端采用 **Native Shell + 单 `WKWebView` 复用** 架构：系统原生 `UITabBarController` 与双 `UINavigationController` 负责导航栏、Large Title、底部 TabBar、Liquid Glass 材质和跟手边缘侧滑返回，SvelteKit 静态 SPA 负责页面内容、路由与业务状态。

多端分工：
- 桌面 Web（`>= 768px`）：左侧 `TravelSidebar` + 右侧主内容区。
- 手机 Web（`< 768px`）：轻量底部双 TabBar（探索 / 我的）+ 顶部返回栏。
- iOS 原生 App：由 `frontend/ios/App/App/Native/Shell/` 提供的私有 Native Shell 接管导航与转场，通过 `NativeShell` Capacitor 插件与前端同步。

## 视图控制器层级

`NativeShellViewController`（继承 `CAPBridgeViewController`）保持为整个 App 的根控制器，不改动 SwiftUI 入口 [CapacitorView.swift](../frontend/ios/App/App/CapacitorView.swift)。

```mermaid
flowchart TD
    Root["NativeShellViewController (CAPBridgeViewController)"]
    Standalone["standalone 模式 (/login, /register, /onboarding): WKWebView 铺满根容器"]
    Tab["AppTabBarController (UITabBarController, child VC)"]
    ExploreNav["exploreNav (UINavigationController)"]
    MeNav["meNav (UINavigationController)"]
    ExploreRoot["WebHostViewController ('/', Large Title: 探索)"]
    ChatVC["WebHostViewController ('/chat/:id' 或 '/new', hidesBottomBarWhenPushed = true)"]
    DetailVC["WebHostViewController ('/chat/:id/pois|hotels/:itemId')"]
    MeRoot["WebHostViewController ('/me', Large Title: 我的)"]
    SubMeVC["WebHostViewController ('/settings/preferences' 或 '/invite', hidesBottomBarWhenPushed = true)"]

    Root --> Standalone
    Root --> Tab
    Tab --> ExploreNav
    Tab --> MeNav
    ExploreNav --> ExploreRoot --> ChatVC --> DetailVC
    MeNav --> MeRoot --> SubMeVC
```

两个关键实现约束：

1. **根视图容器隔离**：`CAPBridgeViewController.loadView()` 默认将 `self.view` 直接设为 `WKWebView`。`NativeShellViewController.viewDidLoad()` 在 `super.viewDidLoad()` 后将 `self.view` 替换为独立容器 `UIView`，再把 `webView` 挂载到容器内，使 `webView` 能在 `standalone` 与各个 `WebHostViewController` 之间自由搬迁而不破坏窗口视图树。
2. **独立 `contentScrollView` 解耦 Large Title**：在 iOS 26+ 下，`UINavigationBar` 会将 `_UINavigationBarLargeTitleView` 挂入 VC 的 `contentScrollView` 内；若多个 `UINavigationController` 共享 `WKWebView.scrollView`，切 Tab 或返回时会导致大标题丢失或快照叠影。每个 `WebHostViewController` 因此持有各自永不搬迁的非滚动 `scrollContainerView`（`UIScrollView`，`isScrollEnabled = false`，`contentInsetAdjustmentBehavior = .never`）并绑定 `setContentScrollView(scrollContainerView, for: .top / .bottom)`；`webContainerView` 固定在 `scrollContainerView.frameLayoutGuide` 内，用于承接 `WKWebView`、`NativeComposer` 与过渡快照。

## 单 WebView 复用与转场状态机

为避免原生导航栈与 SvelteKit 路由相互触发循环，采用**单向主导规则**：
- **前进（Push / Replace / 前端主动 Pop / 跨 Tab 跳转）**：由前端在 `beforeNavigate`（或详情页浅路由入口）调用 `NativeShell` 驱动原生栈。
- **后退（点原生返回按钮 / 边缘侧滑返回）与点击底部 TabBar**：由 UIKit 驱动，提交完成后发事件给前端同步 SvelteKit 路由。

### Push 与首帧握手

1. 前端发起路由前进，调用 `NativeShell.push({ path, title, rightItem, token })`。
2. 原生对当前栈顶 `fromVC.webContainerView` 截取静态快照（含 `NativeComposer` 等原生覆盖层，不含 Large Title），创建目标 `toVC`（`hidesBottomBarWhenPushed = true`），将 `webView` 搬入 `toVC.webContainerView` 并盖上暖色背景遮罩（`#f8f5ef`），再执行 `nav.pushViewController(toVC, animated: true)`。
3. 前端完成渲染并在 `afterNavigate` 后经过两帧 `requestAnimationFrame` 调用 `NativeShell.routeRendered({ token })`，原生撤除遮罩（兜底超时 250ms 防止死锁）。

### Pop 与跟手边缘侧滑

- 侧滑拖动期间，`TopVC` 仍持有活的 `WKWebView` 与 `NativeComposer`，随手势以原生帧率整体右滑；`PrevVC` 在底层展示静态快照。
- 若中途松手取消（`transitionCoordinator` 回调 `context.isCancelled == true`）：不搬动 `webView`、不向前端发事件，输入草稿、滚动位置与流式回复原封不动。
- 若滑过阈值提交（`!context.isCancelled`）：原生将 `webView` 搬回 `PrevVC.webContainerView`（置于 `snapshotView` 下方），发出 `popCommitted({ path, tab, token })`；前端同步路由并在首帧后调用 `routeRendered({ token })`，原生将 `snapshotView` 淡出移除。

### Replace 与 Tab 切换

- **Replace**（如 `/new` 发送首条消息创建会话后切到 `/chat/[id]`）：同级路由跳转调用 `NativeShell.replace`，原地更新栈顶 `WebHostViewController` 的 `routePath`、标题和右侧按钮，不压入新 VC，后续侧滑一步直接回到「探索」。
- **Tab 切换**：`tabBarController(_:shouldSelect:)` 在切走前对旧 Tab 栈顶截快照；`didSelect` 将 `webView` 搬到目标 Tab 栈顶并发出 `tabSelect({ id, path, token })`，前端 `goto(path, { replaceState: true })` 首帧就绪后撤除快照。

## DOM 生命周期策略

- **轻量页面**（`探索 / 我的` ↔ `/new`、`/chat/[id]`、`/settings/preferences`、`/invite`）：走标准 SvelteKit 文件系统路由与 `load()` 生命周期，离开时由原生快照承接视觉，返回后从内存缓存重新渲染并在首帧后撤除快照。
- **聊天页 ↔ POI / 酒店详情页**：沿用 [ChatStack.svelte](../frontend/src/routes/chat/[id]/ChatStack.svelte) 的浅路由（`shallow: true` + `preloadData` + 直达 URL 刷新兜底）。进入详情页时隐藏聊天页 DOM 保留在内存中，同时调用 `NativeShell.push` 推入三级详情 VC；从详情页侧滑返回提交后，前端执行 `window.history.back()` 立即恢复聊天页 DOM，完整保留滚动位置、封面图、流式回复与草稿。

## Native ↔ JS 桥接协议

插件注册名：`NativeShell`（实现见 [NativeShellPlugin.swift](../frontend/ios/App/App/Native/Shell/NativeShellPlugin.swift)，前端封装见 [shell.svelte.ts](../frontend/src/lib/native/shell.svelte.ts)）。

### 方法（JS → Native）

| 方法 | 参数 | 说明 |
| --- | --- | --- |
| `setMode` | `{ mode: 'standalone' \| 'tabs', initialTab?: 'explore' \| 'me' }` | 在独立页面与双 Tab 壳之间切换 |
| `push` | `{ path, title?, rightItem?, token? }` | 向当前 Tab 导航栈推入新 `WebHostViewController` |
| `replace` | `{ path, title?, rightItem?, large?, token? }` | 原地更新当前栈顶 VC 元信息与导航栏 |
| `pop` | `{ animated?, token? }` | 前端主动触发返回（如删除当前会话后退回列表） |
| `selectTab` | `{ id: 'explore' \| 'me', token? }` | 前端主动切换 Tab |
| `updateTopBar` | `{ path?, title?, rightItem?, large?, hidden?, interactivePopEnabled? }` | 按 `path` 校验并 diff 更新标题、右侧按钮、导航栏显隐与侧滑开关 |
| `routeRendered` | `{ token? }` | 通知原生首帧绘制完成，撤除快照或遮罩 |

### 事件（Native → JS）

| 事件 | 载荷 | 说明 |
| --- | --- | --- |
| `tabSelect` | `{ id: 'explore' \| 'me', path: string, token: string }` | 用户点击原生 TabBar 切换标签 |
| `navItemTap` | `{ id: 'new-journey' \| 'travel-cart' }` | 用户点击导航栏右侧按钮 |
| `popCommitted` | `{ path: string, tab: 'explore' \| 'me', token: string }` | 用户点击返回按钮或完成边缘侧滑返回 |

### 安全区与已有原生插件配合

- **安全区变量**：`NativeShellViewController` 监听活跃 VC 的 `viewSafeAreaInsetsDidChange()`，向 WebView 同步 `--native-shell-top` 与 `--native-shell-bottom` CSS 变量，供 [layout.css](../frontend/src/routes/layout.css) 中的 `[data-navigation-content]` 与 `[data-tabbar-content]` 使用，同时 `webView.scrollView.contentInsetAdjustmentBehavior = .never` 避免与页面内部滚动容器产生双重留白。
- **原生输入框（[NativeComposerPlugin.swift](../frontend/ios/App/App/Native/Composer/NativeComposerPlugin.swift)）**：挂载于 `webView.superview`（即聊天页 VC 的 `webContainerView`），push、pop 与边缘侧滑时自动与聊天页同步移动，键盘避让由 `keyboardLayoutGuide` 接管。
- **原生地图（[NativeMapPlugin.swift](../frontend/ios/App/App/Native/Map/NativeMapPlugin.swift)）**：通过 `NativeShellViewController.topMostViewController` 弹出全屏地图控制器，确保在 Tab 壳与已有弹层之上正常展示。
- **原生 Sheet 控件（[NativeSheetPlugin.swift](../frontend/ios/App/App/Native/Sheet/NativeSheetPlugin.swift)）**：挂于 `webView.superview`；弹层打开时前端通过 `updateTopBar({ hidden: true, interactivePopEnabled: false })` 临时隐藏导航栏并禁用边缘侧滑，避免误触返回。

## 文件位置

- `frontend/ios/App/App/Native/Shell/NativeShellViewController.swift`：根控制器、插件注册、`standalone` ↔ `tabs` 切换与安全区同步。
- `frontend/ios/App/App/Native/Shell/AppTabBarController.swift`：双 Tab、`UINavigationController` 栈管理与 `transitionCoordinator` 状态机。
- `frontend/ios/App/App/Native/Shell/WebHostViewController.swift`：单页容器 VC、独立 `scrollContainerView`、导航栏 diff 配置与快照管理。
- `frontend/ios/App/App/Native/Shell/NativeShellPlugin.swift`：Capacitor 插件桥接。
- `frontend/src/lib/native/shell.svelte.ts`：前端路由同步、`NativeShell` 桥接与弹层感知。
