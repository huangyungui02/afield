import UIKit
import WebKit

enum ShellTabId: String {
    case explore
    case me

    var rootPath: String {
        switch self {
        case .explore: return "/"
        case .me: return "/me"
        }
    }
}

enum ShellTheme {
    // Matches --background (#f8f5ef) and --primary (#465d43) in layout.css.
    static let background = UIColor(red: 248.0 / 255.0, green: 245.0 / 255.0, blue: 239.0 / 255.0, alpha: 1)
    static let tint = UIColor(red: 70.0 / 255.0, green: 93.0 / 255.0, blue: 67.0 / 255.0, alpha: 1)
    static let foreground = UIColor(red: 48.0 / 255.0, green: 61.0 / 255.0, blue: 48.0 / 255.0, alpha: 1)
}

final class WebHostViewController: UIViewController {
    var routePath: String
    let tabId: ShellTabId
    private(set) var prefersLargeTitle: Bool
    private(set) var rightItemId: String?

    var onRightItemTap: ((String) -> Void)?
    var onSafeAreaChange: ((UIEdgeInsets) -> Void)?

    // Each host owns a permanent non-scrolling UIScrollView as its UIKit contentScrollView
    // so iOS 26+ UINavigationBar hosts its Large Title here instead of inside the shared WKScrollView.
    private let scrollContainerView = UIScrollView()
    let webContainerView = UIView()
    private var snapshotView: UIView?
    private var loadingCoverView: UIView?

    init(
        path: String,
        tabId: ShellTabId,
        title: String,
        large: Bool,
        rightItemId: String?,
        isRoot: Bool
    ) {
        self.routePath = path
        self.tabId = tabId
        self.prefersLargeTitle = large
        self.rightItemId = rightItemId
        super.init(nibName: nil, bundle: nil)
        self.hidesBottomBarWhenPushed = !isRoot
        self.navigationItem.title = title
        self.navigationItem.largeTitleDisplayMode = large ? .always : .never
        self.navigationItem.backButtonDisplayMode = .minimal
        self.navigationItem.rightBarButtonItem = makeRightBarButton(id: rightItemId)
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = ShellTheme.background

        scrollContainerView.translatesAutoresizingMaskIntoConstraints = false
        scrollContainerView.backgroundColor = ShellTheme.background
        scrollContainerView.isScrollEnabled = false
        scrollContainerView.bounces = false
        scrollContainerView.showsVerticalScrollIndicator = false
        scrollContainerView.showsHorizontalScrollIndicator = false
        scrollContainerView.contentInsetAdjustmentBehavior = .never
        view.addSubview(scrollContainerView)
        NSLayoutConstraint.activate([
            scrollContainerView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            scrollContainerView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            scrollContainerView.topAnchor.constraint(equalTo: view.topAnchor),
            scrollContainerView.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])

        webContainerView.translatesAutoresizingMaskIntoConstraints = false
        webContainerView.backgroundColor = ShellTheme.background
        scrollContainerView.addSubview(webContainerView)
        NSLayoutConstraint.activate([
            webContainerView.leadingAnchor.constraint(equalTo: scrollContainerView.frameLayoutGuide.leadingAnchor),
            webContainerView.trailingAnchor.constraint(equalTo: scrollContainerView.frameLayoutGuide.trailingAnchor),
            webContainerView.topAnchor.constraint(equalTo: scrollContainerView.frameLayoutGuide.topAnchor),
            webContainerView.bottomAnchor.constraint(equalTo: scrollContainerView.frameLayoutGuide.bottomAnchor)
        ])

        setContentScrollView(scrollContainerView, for: .top)
        setContentScrollView(scrollContainerView, for: .bottom)
    }

    override func viewSafeAreaInsetsDidChange() {
        super.viewSafeAreaInsetsDidChange()
        onSafeAreaChange?(view.safeAreaInsets)
    }

    func configureBar(title: String?, rightItemId: String?, large: Bool?) {
        if let title, navigationItem.title != title {
            navigationItem.title = title
        }
        if let large, prefersLargeTitle != large {
            prefersLargeTitle = large
            navigationItem.largeTitleDisplayMode = large ? .always : .never
        }
        if self.rightItemId != rightItemId {
            self.rightItemId = rightItemId
            navigationItem.rightBarButtonItem = makeRightBarButton(id: rightItemId)
        }
    }

    func attachWebView(_ webView: WKWebView, showLoadingCover: Bool) {
        loadViewIfNeeded()

        if webView.superview !== webContainerView {
            webView.removeFromSuperview()
            webView.translatesAutoresizingMaskIntoConstraints = false
            webContainerView.insertSubview(webView, at: 0)
            NSLayoutConstraint.activate([
                webView.leadingAnchor.constraint(equalTo: webContainerView.leadingAnchor),
                webView.trailingAnchor.constraint(equalTo: webContainerView.trailingAnchor),
                webView.topAnchor.constraint(equalTo: webContainerView.topAnchor),
                webView.bottomAnchor.constraint(equalTo: webContainerView.bottomAnchor)
            ])
        }

        if showLoadingCover && snapshotView == nil {
            installLoadingCover()
        }

        // Keep any existing snapshot on top of webView until JS signals routeRendered.
        if let snapshotView {
            webContainerView.bringSubviewToFront(snapshotView)
        }
        if let loadingCoverView {
            webContainerView.bringSubviewToFront(loadingCoverView)
        }

        onSafeAreaChange?(view.safeAreaInsets)
    }

    func captureSnapshot() {
        loadViewIfNeeded()
        guard webContainerView.bounds.width > 0, webContainerView.bounds.height > 0 else { return }

        // Snapshot webContainerView (webView + ComposerView), excluding UIKit's Large Title in scrollContainerView.
        guard let snapshot = webContainerView.snapshotView(afterScreenUpdates: false) else { return }
        snapshotView?.removeFromSuperview()
        snapshot.translatesAutoresizingMaskIntoConstraints = false
        snapshot.isUserInteractionEnabled = false
        webContainerView.addSubview(snapshot)
        NSLayoutConstraint.activate([
            snapshot.leadingAnchor.constraint(equalTo: webContainerView.leadingAnchor),
            snapshot.trailingAnchor.constraint(equalTo: webContainerView.trailingAnchor),
            snapshot.topAnchor.constraint(equalTo: webContainerView.topAnchor),
            snapshot.bottomAnchor.constraint(equalTo: webContainerView.bottomAnchor)
        ])
        snapshotView = snapshot
    }

    var hasSnapshot: Bool {
        snapshotView != nil
    }

    func revealWebView() {
        loadingCoverView?.removeFromSuperview()
        loadingCoverView = nil

        guard let snapshot = snapshotView else { return }
        snapshotView = nil
        UIView.animate(withDuration: 0.12, animations: {
            snapshot.alpha = 0
        }, completion: { _ in
            snapshot.removeFromSuperview()
        })
    }

    func clearSnapshotImmediately() {
        loadingCoverView?.removeFromSuperview()
        loadingCoverView = nil
        snapshotView?.removeFromSuperview()
        snapshotView = nil
    }

    private func installLoadingCover() {
        guard loadingCoverView == nil else { return }
        let cover = UIView()
        cover.translatesAutoresizingMaskIntoConstraints = false
        cover.backgroundColor = ShellTheme.background
        cover.isUserInteractionEnabled = false
        webContainerView.addSubview(cover)
        NSLayoutConstraint.activate([
            cover.leadingAnchor.constraint(equalTo: webContainerView.leadingAnchor),
            cover.trailingAnchor.constraint(equalTo: webContainerView.trailingAnchor),
            cover.topAnchor.constraint(equalTo: webContainerView.topAnchor),
            cover.bottomAnchor.constraint(equalTo: webContainerView.bottomAnchor)
        ])
        loadingCoverView = cover
    }

    private func makeRightBarButton(id: String?) -> UIBarButtonItem? {
        guard let id else { return nil }
        let symbolName: String
        let label: String
        switch id {
        case "new-journey":
            symbolName = "square.and.pencil"
            label = "开始一段旅行"
        case "travel-cart":
            symbolName = "checklist"
            label = "打开行程清单"
        default:
            return nil
        }

        let item = UIBarButtonItem(
            image: UIImage(systemName: symbolName),
            style: .plain,
            target: self,
            action: #selector(handleRightItemTap)
        )
        item.accessibilityLabel = label
        return item
    }

    @objc private func handleRightItemTap() {
        guard let rightItemId else { return }
        onRightItemTap?(rightItemId)
    }
}
