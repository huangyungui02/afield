import Capacitor
import UIKit
import WebKit

final class NativeShellViewController: CAPBridgeViewController {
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
