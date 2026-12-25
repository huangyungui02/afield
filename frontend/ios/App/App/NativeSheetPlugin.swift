import Capacitor
import UIKit
import WebKit

final class NativeSheetPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "NativeSheetPlugin"
    let jsName = "NativeSheet"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "show", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "hide", returnType: CAPPluginReturnPromise)
    ]

    private var sheetID: String?
    private var controls: UIView?

    override func shouldOverrideLoad(_ navigationAction: WKNavigationAction) -> NSNumber? {
        if navigationAction.targetFrame?.isMainFrame == true,
           let target = navigationAction.request.url, let current = bridge?.webView?.url,
           target.scheme == current.scheme, target.host == current.host, target.port == current.port,
           navigationAction.navigationType == .reload || target.path != current.path || target.query != current.query {
            DispatchQueue.main.async { self.removeControls() }
        }
        return nil
    }

    @objc func show(_ call: CAPPluginCall) {
        guard let id = call.getString("id"),
              let grabber = rect(call.getObject("grabber")),
              let close = rect(call.getObject("close")) else {
            call.reject("Invalid sheet controls")
            return
        }
        DispatchQueue.main.async {
            guard let webView = self.bridge?.webView, let host = webView.superview else {
                call.reject("Missing WebView container")
                return
            }
            self.removeControls()
            let controls = UIView(frame: webView.convert(webView.bounds, to: host))
            // The DOM owns focus, accessibility and pointer input, including dragging.
            controls.isUserInteractionEnabled = false
            controls.accessibilityElementsHidden = true
            let handle = UIView(frame: grabber)
            handle.backgroundColor = .tertiaryLabel
            handle.layer.cornerRadius = grabber.height / 2
            controls.addSubview(handle)

            let glass: UIVisualEffectView
            if #available(iOS 26.0, *) {
                glass = UIVisualEffectView(effect: UIGlassEffect(style: .regular))
                glass.cornerConfiguration = .capsule()
            } else {
                glass = UIVisualEffectView(effect: UIBlurEffect(style: .systemMaterial))
                glass.layer.cornerRadius = close.height / 2
                glass.clipsToBounds = true
            }
            glass.frame = close
            let image = UIImageView(image: UIImage(systemName: "xmark", withConfiguration: UIImage.SymbolConfiguration(pointSize: 15, weight: .semibold)))
            image.tintColor = .label
            image.contentMode = .center
            image.frame = glass.bounds
            glass.contentView.addSubview(image)
            controls.addSubview(glass)
            host.addSubview(controls)
            self.controls = controls
            self.sheetID = id
            call.resolve()
        }
    }

    @objc func hide(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            if self.sheetID == call.getString("id") { self.removeControls() }
            call.resolve()
        }
    }

    private func removeControls() {
        controls?.removeFromSuperview()
        controls = nil
        sheetID = nil
    }

    private func rect(_ object: JSObject?) -> CGRect? {
        guard let object,
              let x = object["x"] as? Double, let y = object["y"] as? Double,
              let width = object["width"] as? Double, let height = object["height"] as? Double,
              [x, y, width, height].allSatisfy({ $0.isFinite }), width > 0, height > 0 else { return nil }
        return CGRect(x: x, y: y, width: width, height: height)
    }
}
