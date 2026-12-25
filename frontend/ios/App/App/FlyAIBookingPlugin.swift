import Capacitor
import UIKit
import WebKit

final class BookingViewController: CAPBridgeViewController {
    private static var didHideAccessoryBar = false

    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(FlyAIBookingPlugin())
        bridge?.registerPluginInstance(NativeMapPlugin())
        bridge?.registerPluginInstance(NativeComposerPlugin())
        bridge?.registerPluginInstance(NativeSheetPlugin())
        Self.hideKeyboardAccessoryBar()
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

final class FlyAIBookingPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "FlyAIBookingPlugin"
    let jsName = "FlyAIBooking"
    let pluginMethods: [CAPPluginMethod] = []

    override func shouldOverrideLoad(_ navigationAction: WKNavigationAction) -> NSNumber? {
        guard navigationAction.navigationType == .linkActivated,
              navigationAction.targetFrame?.isMainFrame != false,
              let url = navigationAction.request.url,
              url.scheme == "https", url.host == "router.feizhu.com", url.port == nil,
              url.path == "/multi/webview" || url.path.hasPrefix("/ws/") else {
            return nil
        }

        Task { @MainActor in
            if let appURL = await Self.taobaoURL(for: url),
               await UIApplication.shared.open(appURL) {
                return
            }
            await UIApplication.shared.open(url)
        }
        return true
    }

    private static func taobaoURL(for bookingURL: URL) async -> URL? {
        let request = URLRequest(url: bookingURL, timeoutInterval: 3)
        guard let (_, response) = try? await URLSession.shared.data(for: request, delegate: StopAtRedirect()),
              let redirect = response as? HTTPURLResponse,
              (300..<400).contains(redirect.statusCode),
              let location = redirect.value(forHTTPHeaderField: "Location"),
              let productURL = URL(string: location),
              productURL.scheme == "https", productURL.host == "outfliggys.m.taobao.com",
              productURL.port == nil, productURL.path.hasPrefix("/app/trip/") else {
            return nil
        }

        // Use the same Taobao route as the FlyAI landing page, with the original product parameters.
        var appURL = URLComponents()
        appURL.scheme = "tbopen"
        appURL.host = "m.taobao.com"
        appURL.path = "/tbopen/index.html"
        appURL.queryItems = [
            URLQueryItem(name: "h5Url", value: productURL.absoluteString),
            URLQueryItem(name: "action", value: "ali.open.nav"),
            URLQueryItem(name: "module", value: "h5")
        ]
        appURL.percentEncodedQuery = appURL.percentEncodedQuery?.replacingOccurrences(of: "+", with: "%2B")
        return appURL.url
    }
}

private final class StopAtRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(
        _ session: URLSession,
        task: URLSessionTask,
        willPerformHTTPRedirection response: HTTPURLResponse,
        newRequest request: URLRequest,
        completionHandler: @escaping (URLRequest?) -> Void
    ) {
        completionHandler(nil)
    }
}
