import Capacitor
import UIKit
import WebKit

final class NativeComposerPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "NativeComposerPlugin"
    let jsName = "NativeComposer"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "update", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "hide", returnType: CAPPluginReturnPromise)
    ]

    private var composer: ComposerView?
    private var composerID: String?
    private var revision = 0
    private var frame = CGRect.zero
    private var leading: NSLayoutConstraint?
    private var top: NSLayoutConstraint?
    private var width: NSLayoutConstraint?
    private var height: NSLayoutConstraint?
    private var keyboardBottom: NSLayoutConstraint?
    private var keyboardFrame: CGRect?
    private var lastHeight: CGFloat?
    private var lastKeyboardOffset: CGFloat?

    override func load() {
        NotificationCenter.default.addObserver(
            self, selector: #selector(keyboardChanged(_:)),
            name: UIResponder.keyboardWillChangeFrameNotification, object: nil
        )
        NotificationCenter.default.addObserver(
            self, selector: #selector(keyboardChanged(_:)),
            name: UIResponder.keyboardDidChangeFrameNotification, object: nil
        )
        NotificationCenter.default.addObserver(
            self, selector: #selector(contentSizeChanged),
            name: UIContentSizeCategory.didChangeNotification, object: nil
        )
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    override func shouldOverrideLoad(_ navigationAction: WKNavigationAction) -> NSNumber? {
        // A document reload or logout can discard the JavaScript component before
        // its destruction callback reaches the bridge.
        if navigationAction.targetFrame?.isMainFrame == true,
           let target = navigationAction.request.url, let current = bridge?.webView?.url,
           target.scheme == current.scheme, target.host == current.host, target.port == current.port,
           navigationAction.navigationType == .reload || target.path != current.path || target.query != current.query {
            DispatchQueue.main.async { self.removeComposer() }
        }
        return nil
    }

    @objc func update(_ call: CAPPluginCall) {
        guard let id = call.getString("id"),
              let text = call.getString("text"),
              let revision = call.getInt("revision"),
              let rect = call.getObject("frame"),
              let x = rect["x"] as? Double, let y = rect["y"] as? Double,
              let width = rect["width"] as? Double, let height = rect["height"] as? Double,
              [x, y, width, height].allSatisfy({ $0.isFinite }),
              width > 0, height > 0 else {
            call.reject("Invalid composer state or frame")
            return
        }

        DispatchQueue.main.async {
            guard let webView = self.bridge?.webView, let host = webView.superview else {
                call.reject("Missing WebView container")
                return
            }
            if self.composerID != id || self.composer?.superview !== host {
                self.removeComposer()
                self.composerID = id
                self.revision = revision
                self.attachComposer(to: host, above: webView)
            }
            guard let composer = self.composer else {
                call.reject("Missing composer")
                return
            }
            self.frame = CGRect(x: x, y: y, width: width, height: height)
            // An update can arrive after the user has already typed another character.
            // Only apply externally supplied text when it matches the current edit revision.
            if revision == self.revision {
                composer.setText(text)
                composer.awaitingSubmit = false
            }
            composer.configure(
                placeholder: call.getString("placeholder") ?? "",
                busy: call.getBool("busy") ?? false,
                canStop: call.getBool("canStop") ?? false
            )
            self.updateLayout()
            call.resolve()
        }
    }

    @objc func hide(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            if self.composerID == call.getString("id") {
                self.removeComposer()
            }
            call.resolve()
        }
    }

    private func attachComposer(to host: UIView, above webView: WKWebView) {
        let view = ComposerView()
        view.translatesAutoresizingMaskIntoConstraints = false
        view.onChange = { [weak self] text in
            guard let self, let id = self.composerID else { return }
            self.revision += 1
            self.notifyListeners("textChange", data: [
                "id": id, "text": text, "revision": self.revision
            ])
            self.updateLayout()
        }
        view.onSubmit = { [weak self] text in
            guard let self, let id = self.composerID else { return }
            self.revision += 1
            self.notifyListeners("submit", data: [
                "id": id, "text": text, "revision": self.revision
            ])
            self.updateLayout()
        }
        view.onStop = { [weak self] in
            guard let self, let id = self.composerID else { return }
            self.notifyListeners("stop", data: ["id": id])
        }
        host.insertSubview(view, aboveSubview: webView)
        leading = view.leadingAnchor.constraint(equalTo: webView.leadingAnchor)
        top = view.topAnchor.constraint(equalTo: webView.topAnchor)
        top?.priority = .defaultHigh
        width = view.widthAnchor.constraint(equalToConstant: 1)
        height = view.heightAnchor.constraint(equalToConstant: 52)
        keyboardBottom = view.bottomAnchor.constraint(lessThanOrEqualTo: host.keyboardLayoutGuide.topAnchor, constant: -8)
        NSLayoutConstraint.activate([leading, top, width, height, keyboardBottom].compactMap { $0 })
        composer = view
    }

    private func removeComposer() {
        composer?.endEditing(true)
        NSLayoutConstraint.deactivate([leading, top, width, height, keyboardBottom].compactMap { $0 })
        leading = nil
        top = nil
        width = nil
        height = nil
        keyboardBottom = nil
        composer?.removeFromSuperview()
        composer = nil
        composerID = nil
        lastHeight = nil
        lastKeyboardOffset = nil
    }

    private func updateLayout() {
        guard let composer, let id = composerID, let webView = bridge?.webView,
              let host = composer.superview else { return }
        let composerHeight = composer.height(for: frame.width)
        leading?.constant = frame.minX
        top?.constant = frame.minY
        width?.constant = frame.width
        height?.constant = composerHeight

        // Reserve in the WebView any part of the composer displaced by the keyboard.
        // The native keyboard layout guide owns the actual on-screen position.
        var bottom = host.safeAreaLayoutGuide.layoutFrame.maxY
        if let keyboardFrame, let window = host.window {
            let keyboard = host.convert(keyboardFrame, from: window.screen.coordinateSpace)
            if keyboard.intersects(host.bounds) {
                bottom = min(bottom, keyboard.minY)
            }
        }
        let desiredBottom = webView.convert(CGPoint(x: frame.minX, y: frame.minY + composerHeight), to: host).y
        let offset = max(0, desiredBottom - bottom + 8)
        guard composerHeight != lastHeight || offset != lastKeyboardOffset else { return }
        lastHeight = composerHeight
        lastKeyboardOffset = offset
        notifyListeners("layout", data: ["id": id, "height": composerHeight, "keyboardOffset": offset])
    }

    @objc private func keyboardChanged(_ notification: Notification) {
        keyboardFrame = (notification.userInfo?[UIResponder.keyboardFrameEndUserInfoKey] as? NSValue)?.cgRectValue
        updateLayout()
    }

    @objc private func contentSizeChanged() {
        updateLayout()
    }
}
