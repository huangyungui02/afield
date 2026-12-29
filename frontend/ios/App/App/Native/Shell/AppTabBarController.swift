import UIKit
import WebKit

final class AppTabBarController: UITabBarController, UITabBarControllerDelegate, UINavigationControllerDelegate, UIGestureRecognizerDelegate {
    var onTabSelect: ((ShellTabId, String, String) -> Void)?
    var onPopCommitted: ((String, ShellTabId, String) -> Void)?
    var onNavItemTap: ((String) -> Void)?
    var onSafeAreaChange: ((UIEdgeInsets) -> Void)?

    var interactivePopEnabled = true

    private weak var webView: WKWebView?
    private(set) weak var currentHost: WebHostViewController?

    private let exploreNav: UINavigationController
    private let meNav: UINavigationController

    private var pendingRenderToken: String?
    private var renderTimeoutWorkItem: DispatchWorkItem?
    private var isProgrammaticPop = false

    init(webView: WKWebView?, initialTab: ShellTabId) {
        self.webView = webView

        let exploreRoot = WebHostViewController(
            path: "/",
            tabId: .explore,
            title: "探索",
            large: true,
            rightItemId: "new-journey",
            isRoot: true
        )
        let meRoot = WebHostViewController(
            path: "/me",
            tabId: .me,
            title: "我的",
            large: true,
            rightItemId: nil,
            isRoot: true
        )

        self.exploreNav = UINavigationController(rootViewController: exploreRoot)
        self.meNav = UINavigationController(rootViewController: meRoot)

        super.init(nibName: nil, bundle: nil)

        configureNavigationController(exploreNav, title: "探索", symbol: "safari", selectedSymbol: "safari.fill")
        configureNavigationController(meNav, title: "我的", symbol: "person", selectedSymbol: "person.fill")

        wireHost(exploreRoot)
        wireHost(meRoot)

        viewControllers = [exploreNav, meNav]
        delegate = self
        tabBar.tintColor = ShellTheme.tint
        selectedIndex = initialTab == .me ? 1 : 0
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = ShellTheme.background
        attachToActiveTop(showLoadingCover: false, token: nil)
    }

    var activeTabId: ShellTabId {
        selectedIndex == 1 ? .me : .explore
    }

    var activeNavigationController: UINavigationController {
        selectedIndex == 1 ? meNav : exploreNav
    }

    func push(path: String, title: String, rightItemId: String?, token: String?) {
        let nav = activeNavigationController
        guard let fromVC = nav.topViewController as? WebHostViewController else { return }

        if fromVC.routePath == path {
            replace(path: path, title: title, rightItemId: rightItemId, large: nil, token: token)
            return
        }

        fromVC.captureSnapshot()

        let toVC = WebHostViewController(
            path: path,
            tabId: activeTabId,
            title: title,
            large: false,
            rightItemId: rightItemId,
            isRoot: false
        )
        wireHost(toVC)
        attachWebView(to: toVC, showLoadingCover: true, token: token)
        nav.pushViewController(toVC, animated: true)
    }

    func replace(path: String, title: String?, rightItemId: String?, large: Bool?, token: String?) {
        guard let topVC = activeNavigationController.topViewController as? WebHostViewController else { return }
        topVC.routePath = path
        topVC.configureBar(title: title, rightItemId: rightItemId, large: large)
        if let token, !token.isEmpty {
            armRenderTimeout(token: token)
        } else {
            topVC.revealWebView()
        }
    }

    func pop(animated: Bool, token: String?) {
        let nav = activeNavigationController
        guard nav.viewControllers.count > 1 else {
            if let token, !token.isEmpty {
                routeRendered(token: token)
            }
            return
        }

        isProgrammaticPop = true
        if let token, !token.isEmpty {
            armRenderTimeout(token: token)
        }
        nav.popViewController(animated: animated)
    }

    func selectTab(_ tab: ShellTabId, token: String?) {
        let targetIndex = tab == .me ? 1 : 0
        if selectedIndex == targetIndex {
            if let token, !token.isEmpty {
                routeRendered(token: token)
            }
            return
        }

        currentHost?.captureSnapshot()
        selectedIndex = targetIndex
        attachToActiveTop(showLoadingCover: !(activeTopHost?.hasSnapshot ?? false), token: token)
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
        if let interactivePopEnabled {
            self.interactivePopEnabled = interactivePopEnabled
        }
        let nav = activeNavigationController
        if let hidden, nav.isNavigationBarHidden != hidden {
            nav.setNavigationBarHidden(hidden, animated: false)
        }
        guard let topVC = nav.topViewController as? WebHostViewController else { return }
        if let path, !path.isEmpty, topVC.routePath != path {
            return
        }
        topVC.configureBar(
            title: title,
            rightItemId: updateRightItem ? rightItemId : topVC.rightItemId,
            large: large
        )
    }

    func routeRendered(token: String?) {
        if let token, !token.isEmpty, let pending = pendingRenderToken, token != pending {
            return
        }
        renderTimeoutWorkItem?.cancel()
        renderTimeoutWorkItem = nil
        pendingRenderToken = nil
        currentHost?.revealWebView()
    }

    // MARK: - UITabBarControllerDelegate

    func tabBarController(_ tabBarController: UITabBarController, shouldSelect viewController: UIViewController) -> Bool {
        if viewController === selectedViewController {
            return true
        }
        currentHost?.captureSnapshot()
        return true
    }

    func tabBarController(_ tabBarController: UITabBarController, didSelect viewController: UIViewController) {
        guard let nav = viewController as? UINavigationController,
              let targetVC = nav.topViewController as? WebHostViewController else {
            return
        }
        if targetVC === currentHost {
            return
        }

        let token = UUID().uuidString
        attachWebView(to: targetVC, showLoadingCover: !targetVC.hasSnapshot, token: token)
        onTabSelect?(targetVC.tabId, targetVC.routePath, token)
    }

    // MARK: - UINavigationControllerDelegate

    func navigationController(
        _ navigationController: UINavigationController,
        willShow viewController: UIViewController,
        animated: Bool
    ) {
        guard let toVC = viewController as? WebHostViewController else { return }

        guard let coordinator = navigationController.transitionCoordinator else {
            if currentHost !== toVC {
                completePopTransition(to: toVC)
            }
            return
        }

        let fromVC = coordinator.viewController(forKey: .from) as? WebHostViewController
        let isPop = fromVC != nil && !navigationController.viewControllers.contains(fromVC!)

        guard isPop else { return }

        coordinator.animate(alongsideTransition: nil) { [weak self] context in
            guard let self else { return }
            if context.isCancelled {
                // Interactive swipe was cancelled; keep currentHost and JS untouched.
                return
            }
            self.completePopTransition(to: toVC)
        }
    }

    func navigationController(
        _ navigationController: UINavigationController,
        didShow viewController: UIViewController,
        animated: Bool
    ) {
        guard let shownVC = viewController as? WebHostViewController else { return }
        // Safety net for non-interactive transitions where coordinator completion did not move the webView.
        if currentHost !== shownVC {
            completePopTransition(to: shownVC)
        }
    }

    // MARK: - UIGestureRecognizerDelegate

    func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        guard interactivePopEnabled else { return false }
        let nav = activeNavigationController
        return nav.viewControllers.count > 1 && nav.transitionCoordinator == nil
    }

    // MARK: - Private helpers

    private var activeTopHost: WebHostViewController? {
        activeNavigationController.topViewController as? WebHostViewController
    }

    private func configureNavigationController(
        _ nav: UINavigationController,
        title: String,
        symbol: String,
        selectedSymbol: String
    ) {
        nav.navigationBar.prefersLargeTitles = true
        nav.navigationBar.tintColor = ShellTheme.tint
        nav.delegate = self
        nav.interactivePopGestureRecognizer?.delegate = self
        nav.tabBarItem = UITabBarItem(
            title: title,
            image: UIImage(systemName: symbol),
            selectedImage: UIImage(systemName: selectedSymbol)
        )
    }

    private func wireHost(_ host: WebHostViewController) {
        host.onRightItemTap = { [weak self] itemId in
            self?.onNavItemTap?(itemId)
        }
        host.onSafeAreaChange = { [weak self, weak host] insets in
            guard let self, let host, self.currentHost === host else { return }
            self.onSafeAreaChange?(insets)
        }
    }

    private func attachToActiveTop(showLoadingCover: Bool, token: String?) {
        guard let topVC = activeTopHost else { return }
        attachWebView(to: topVC, showLoadingCover: showLoadingCover, token: token)
    }

    private func attachWebView(to host: WebHostViewController, showLoadingCover: Bool, token: String?) {
        guard let webView else { return }
        currentHost = host
        host.attachWebView(webView, showLoadingCover: showLoadingCover)
        if let token, !token.isEmpty {
            armRenderTimeout(token: token)
        } else if !showLoadingCover && !host.hasSnapshot {
            host.clearSnapshotImmediately()
        }
    }

    private func completePopTransition(to targetVC: WebHostViewController) {
        let programmatic = isProgrammaticPop
        isProgrammaticPop = false

        if programmatic {
            attachWebView(to: targetVC, showLoadingCover: false, token: pendingRenderToken)
            if pendingRenderToken == nil {
                targetVC.revealWebView()
            }
            return
        }

        let token = UUID().uuidString
        attachWebView(to: targetVC, showLoadingCover: !targetVC.hasSnapshot, token: token)
        onPopCommitted?(targetVC.routePath, targetVC.tabId, token)
    }

    private func armRenderTimeout(token: String) {
        renderTimeoutWorkItem?.cancel()
        pendingRenderToken = token
        let work = DispatchWorkItem { [weak self] in
            guard let self, self.pendingRenderToken == token else { return }
            self.pendingRenderToken = nil
            self.currentHost?.revealWebView()
        }
        renderTimeoutWorkItem = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25, execute: work)
    }
}
