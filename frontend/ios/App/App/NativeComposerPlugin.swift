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
        host.addSubview(view)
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

private final class ComposerView: UIView, UITextViewDelegate {
    var onChange: ((String) -> Void)?
    var onSubmit: ((String) -> Void)?
    var onStop: (() -> Void)?
    var awaitingSubmit = false

    private let textView = UITextView()
    private let placeholderLabel = UILabel()
    private let action = UIButton(type: .custom)
    private let actionFill = UIView()
    private let spinner = UIActivityIndicatorView(style: .medium)
    private var busy = false
    private var canStop = false
    private let primary = UIColor(red: 70 / 255, green: 93 / 255, blue: 67 / 255, alpha: 1)
    private let foreground = UIColor(red: 48 / 255, green: 61 / 255, blue: 48 / 255, alpha: 1)

    init() {
        super.init(frame: .zero)
        overrideUserInterfaceStyle = .light
        let glass: UIVisualEffectView
        if #available(iOS 26.0, *) {
            glass = UIVisualEffectView(effect: UIGlassEffect(style: .regular))
            glass.cornerConfiguration = .capsule(maximumRadius: 26)
        } else {
            glass = UIVisualEffectView(effect: UIBlurEffect(style: .systemMaterial))
            glass.layer.cornerRadius = 26
            glass.layer.cornerCurve = .continuous
            glass.clipsToBounds = true
        }
        glass.translatesAutoresizingMaskIntoConstraints = false
        addSubview(glass)

        textView.backgroundColor = .clear
        textView.textColor = foreground
        textView.tintColor = primary
        textView.font = .preferredFont(forTextStyle: .body)
        textView.adjustsFontForContentSizeCategory = true
        textView.textContainerInset = UIEdgeInsets(top: 8, left: 0, bottom: 8, right: 0)
        textView.textContainer.lineFragmentPadding = 0
        textView.accessibilityLabel = "旅行需求"
        textView.delegate = self
        textView.translatesAutoresizingMaskIntoConstraints = false
        glass.contentView.addSubview(textView)

        placeholderLabel.font = textView.font
        placeholderLabel.adjustsFontForContentSizeCategory = true
        placeholderLabel.textColor = .secondaryLabel
        placeholderLabel.isAccessibilityElement = false
        placeholderLabel.isUserInteractionEnabled = false
        placeholderLabel.translatesAutoresizingMaskIntoConstraints = false
        glass.contentView.addSubview(placeholderLabel)

        actionFill.layer.cornerRadius = 16
        actionFill.isUserInteractionEnabled = false
        actionFill.translatesAutoresizingMaskIntoConstraints = false
        glass.contentView.addSubview(actionFill)
        action.addTarget(self, action: #selector(actionTapped), for: .touchUpInside)
        action.translatesAutoresizingMaskIntoConstraints = false
        glass.contentView.addSubview(action)
        spinner.translatesAutoresizingMaskIntoConstraints = false
        spinner.isUserInteractionEnabled = false
        action.addSubview(spinner)

        NSLayoutConstraint.activate([
            glass.leadingAnchor.constraint(equalTo: leadingAnchor),
            glass.trailingAnchor.constraint(equalTo: trailingAnchor),
            glass.topAnchor.constraint(equalTo: topAnchor),
            glass.bottomAnchor.constraint(equalTo: bottomAnchor),
            textView.leadingAnchor.constraint(equalTo: glass.contentView.leadingAnchor, constant: 18),
            textView.trailingAnchor.constraint(equalTo: action.leadingAnchor, constant: -2),
            textView.topAnchor.constraint(equalTo: glass.contentView.topAnchor, constant: 6),
            textView.bottomAnchor.constraint(equalTo: glass.contentView.bottomAnchor, constant: -6),
            placeholderLabel.leadingAnchor.constraint(equalTo: textView.leadingAnchor),
            placeholderLabel.trailingAnchor.constraint(equalTo: textView.trailingAnchor),
            placeholderLabel.topAnchor.constraint(equalTo: textView.topAnchor, constant: 8),
            action.trailingAnchor.constraint(equalTo: glass.contentView.trailingAnchor, constant: -4),
            action.bottomAnchor.constraint(equalTo: glass.contentView.bottomAnchor, constant: -4),
            action.widthAnchor.constraint(equalToConstant: 44),
            action.heightAnchor.constraint(equalToConstant: 44),
            actionFill.centerXAnchor.constraint(equalTo: action.centerXAnchor),
            actionFill.centerYAnchor.constraint(equalTo: action.centerYAnchor),
            actionFill.widthAnchor.constraint(equalToConstant: 32),
            actionFill.heightAnchor.constraint(equalToConstant: 32),
            spinner.centerXAnchor.constraint(equalTo: action.centerXAnchor),
            spinner.centerYAnchor.constraint(equalTo: action.centerYAnchor)
        ])
        updateAction()
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func configure(placeholder: String, busy: Bool, canStop: Bool) {
        placeholderLabel.text = placeholder
        textView.accessibilityHint = placeholder
        self.busy = busy
        self.canStop = canStop
        updateAction()
    }

    func setText(_ text: String) {
        guard textView.text != text, textView.markedTextRange == nil else { return }
        textView.text = text
        textView.selectedRange = NSRange(location: text.utf16.count, length: 0)
        updateAction()
    }

    func height(for width: CGFloat) -> CGFloat {
        let textWidth = max(1, width - 68)
        let needed = textView.sizeThatFits(CGSize(width: textWidth, height: .greatestFiniteMagnitude)).height
        let height = max(52, min(144, ceil(needed + 12)))
        textView.isScrollEnabled = needed + 12 > 144
        return height
    }

    func textViewDidChange(_ textView: UITextView) {
        updateAction()
        onChange?(textView.text)
    }

    private func updateAction() {
        placeholderLabel.isHidden = !textView.text.isEmpty
        let sending = busy || awaitingSubmit
        let stopping = busy && canStop
        action.isEnabled = stopping || (!sending && !textView.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
        action.accessibilityLabel = stopping ? "停止" : "发送"
        actionFill.backgroundColor = stopping ? .clear : primary.withAlphaComponent(action.isEnabled ? 1 : 0.45)
        let loading = sending && !stopping
        let icon = UIImage(
            systemName: stopping ? "stop.fill" : "arrow.up",
            withConfiguration: UIImage.SymbolConfiguration(pointSize: 15, weight: .semibold)
        )?.withTintColor(stopping ? foreground : .white, renderingMode: .alwaysOriginal)
        action.setImage(loading ? nil : icon, for: .normal)
        action.setImage(loading ? nil : icon, for: .disabled)
        if loading { spinner.startAnimating() } else { spinner.stopAnimating() }
    }

    @objc private func actionTapped() {
        if busy && canStop {
            onStop?()
            return
        }
        guard !busy, !awaitingSubmit else { return }
        textView.unmarkText()
        let text = textView.text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        awaitingSubmit = true
        textView.text = ""
        updateAction()
        onSubmit?(text)
    }
}
