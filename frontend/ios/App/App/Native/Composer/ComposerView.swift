import UIKit

final class ComposerView: UIView, UITextViewDelegate {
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
