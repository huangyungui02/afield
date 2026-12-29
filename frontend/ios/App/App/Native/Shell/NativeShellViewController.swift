import Capacitor
import UIKit
import WebKit

enum ShellMode {
    case standalone
    case tabs
}

final class NativeShellViewController: CAPBridgeViewController {
    private static var didHideAccessoryBar = false

    private weak var shellPlugin: NativeShellPlugin?
    private var tabController: AppTabBarController?
    private var mode: ShellMode = .standalone
    private var lastSyncedTop: CGFloat = -1
    private var lastSyncedBottom: CGFloat = -1

    override func viewDidLoad() {
        super.viewDidLoad()
        // CAPBridgeViewController sets `self.view = webView`. Replace `self.view`
        // with a dedicated container UIView so `webView` can be reparented freely
        // between standalone mode and UITabBarController / UINavigationController hosts.
        let rootContainer = UIView()
        rootContainer.backgroundColor = ShellTheme.background
        self.view = rootContainer
        attachWebViewToRoot()
        configureWebViewAppearance()
    }

    override func viewSafeAreaInsetsDidChange() {
        super.viewSafeAreaInsetsDidChange()
        if mode == .standalone {
            syncSafeAreaInsets(view.safeAreaInsets)
        }
    }

    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(FlyAIBookingPlugin())
        bridge?.registerPluginInstance(NativeMapPlugin())
        bridge?.registerPluginInstance(NativeComposerPlugin())
        bridge?.registerPluginInstance(NativeSheetPlugin())
        bridge?.registerPluginInstance(NativeShellPlugin())
        configureWebViewAppearance()
        Self.hideKeyboardAccessoryBar()
    }

    var topMostViewController: UIViewController {
        var current: UIViewController = self
        while let presented = current.presentedViewController {
            current = presented
        }
        return current
    }

    func bindPlugin(_ plugin: NativeShellPlugin) {
        shellPlugin = plugin
    }

    func setMode(_ nextMode: ShellMode, initialTab: ShellTabId) {
        if nextMode == mode {
            if nextMode == .tabs {
                tabController?.selectTab(initialTab, token: nil)
            }
            return
        }

        mode = nextMode
        switch nextMode {
        case .standalone:
            teardownTabController()
            attachWebViewToRoot()
            syncSafeAreaInsets(view.safeAreaInsets)
        case .tabs:
            installTabController(initialTab: initialTab)
        }
    }

    func push(path: String, title: String, rightItemId: String?, token: String?) {
        tabController?.push(path: path, title: title, rightItemId: rightItemId, token: token)
    }

    func replace(path: String, title: String?, rightItemId: String?, large: Bool?, token: String?) {
        tabController?.replace(path: path, title: title, rightItemId: rightItemId, large: large, token: token)
    }

    func pop(animated: Bool, token: String?) {
        tabController?.pop(animated: animated, token: token)
    }

    func selectTab(_ tab: ShellTabId, token: String?) {
        tabController?.selectTab(tab, token: token)
    }

    func updateTopBar(
        path: String?,
        title: String?,
        rightItemId: String?,
        updateRightItem: Bool,
        large: Bool?,
        hidden: Bool?,
        interactivePopEnabled: Bool?
    ) {
        tabController?.updateTopBar(
            path: path,
            title: title,
            rightItemId: rightItemId,
            updateRightItem: updateRightItem,
            large: large,
            hidden: hidden,
            interactivePopEnabled: interactivePopEnabled
        )
    }

    func routeRendered(token: String?) {
        tabController?.routeRendered(token: token)
    }

    private func configureWebViewAppearance() {
        guard let webView else { return }
        webView.backgroundColor = ShellTheme.background
        webView.isOpaque = false
        webView.scrollView.backgroundColor = ShellTheme.background
        webView.scrollView.contentInsetAdjustmentBehavior = .never
    }

    private func installTabController(initialTab: ShellTabId) {
        teardownTabController()
        let controller = AppTabBarController(webView: webView, initialTab: initialTab)
        controller.onTabSelect = { [weak self] id, path, token in
            self?.shellPlugin?.emitTabSelect(id: id, path: path, token: token)
        }
        controller.onPopCommitted = { [weak self] path, tab, token in
            self?.shellPlugin?.emitPopCommitted(path: path, tab: tab, token: token)
        }
        controller.onNavItemTap = { [weak self] itemId in
            self?.shellPlugin?.emitNavItemTap(id: itemId)
        }
        controller.onSafeAreaChange = { [weak self] insets in
            self?.syncSafeAreaInsets(insets)
        }

        addChild(controller)
        controller.view.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(controller.view)
        NSLayoutConstraint.activate([
            controller.view.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            controller.view.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            controller.view.topAnchor.constraint(equalTo: view.topAnchor),
            controller.view.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
        controller.didMove(toParent: self)
        tabController = controller
    }

    private func teardownTabController() {
        guard let controller = tabController else { return }
        controller.willMove(toParent: nil)
        controller.view.removeFromSuperview()
        controller.removeFromParent()
        tabController = nil
    }

    private func attachWebViewToRoot() {
        guard let webView else { return }
        if webView.superview !== view {
            webView.removeFromSuperview()
            webView.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(webView)
            NSLayoutConstraint.activate([
                webView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
                webView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
                webView.topAnchor.constraint(equalTo: view.topAnchor),
                webView.bottomAnchor.constraint(equalTo: view.bottomAnchor)
            ])
        }
    }

    private func syncSafeAreaInsets(_ insets: UIEdgeInsets) {
        let top = insets.top.rounded()
        let bottom = insets.bottom.rounded()
        guard top != lastSyncedTop || bottom != lastSyncedBottom else { return }
        lastSyncedTop = top
        lastSyncedBottom = bottom
        let script = """
        document.documentElement.style.setProperty('--native-shell-top', '\(Int(top))px');
        document.documentElement.style.setProperty('--native-shell-bottom', '\(Int(bottom))px');
        """
        webView?.evaluateJavaScript(script, completionHandler: nil)
    }

    private static func hideKeyboardAccessoryBar() {
        guard !didHideAccessoryBar else { return }
        didHideAccessoryBar = true

        let className = ["WK", "Content", "View"].joined()
        guard let targetClass = NSClassFromString(className),
              let method = class_getInstanceMethod(
                  targetClass,
                  #selector(getter: UIResponder.inputAccessoryView)
              ) else {
            return
        }
        let block: @convention(block) (AnyObject) -> UIView? = { _ in nil }
        method_setImplementation(method, imp_implementationWithBlock(block))
    }
}
