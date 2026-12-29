import Capacitor
import UIKit

final class NativeShellPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "NativeShellPlugin"
    let jsName = "NativeShell"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "setMode", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "push", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "replace", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "pop", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "selectTab", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "updateTopBar", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "routeRendered", returnType: CAPPluginReturnPromise)
    ]

    private var shellController: NativeShellViewController? {
        bridge?.viewController as? NativeShellViewController
    }

    override func load() {
        DispatchQueue.main.async {
            self.shellController?.bindPlugin(self)
        }
    }

    func emitTabSelect(id: ShellTabId, path: String, token: String) {
        notifyListeners("tabSelect", data: [
            "id": id.rawValue,
            "path": path,
            "token": token
        ])
    }

    func emitPopCommitted(path: String, tab: ShellTabId, token: String) {
        notifyListeners("popCommitted", data: [
            "path": path,
            "tab": tab.rawValue,
            "token": token
        ])
    }

    func emitNavItemTap(id: String) {
        notifyListeners("navItemTap", data: ["id": id])
    }

    @objc func setMode(_ call: CAPPluginCall) {
        let modeString = call.getString("mode") ?? "standalone"
        let initialTab = ShellTabId(rawValue: call.getString("initialTab") ?? "explore") ?? .explore

        DispatchQueue.main.async {
            guard let shell = self.shellController else {
                call.reject("Missing NativeShellViewController")
                return
            }
            shell.bindPlugin(self)
            shell.setMode(modeString == "tabs" ? .tabs : .standalone, initialTab: initialTab)
            call.resolve()
        }
    }

    @objc func push(_ call: CAPPluginCall) {
        guard let path = call.getString("path") else {
            call.reject("Missing path")
            return
        }
        let title = call.getString("title") ?? ""
        let rightItem = call.getString("rightItem")
        let token = call.getString("token")

        DispatchQueue.main.async {
            guard let shell = self.shellController else {
                call.reject("Missing NativeShellViewController")
                return
            }
            shell.push(path: path, title: title, rightItemId: rightItem, token: token)
            call.resolve()
        }
    }

    @objc func replace(_ call: CAPPluginCall) {
        guard let path = call.getString("path") else {
            call.reject("Missing path")
            return
        }
        let title = call.getString("title")
        let rightItem = call.getString("rightItem")
        let large = call.getBool("large")
        let token = call.getString("token")

        DispatchQueue.main.async {
            guard let shell = self.shellController else {
                call.reject("Missing NativeShellViewController")
                return
            }
            shell.replace(path: path, title: title, rightItemId: rightItem, large: large, token: token)
            call.resolve()
        }
    }

    @objc func pop(_ call: CAPPluginCall) {
        let animated = call.getBool("animated") ?? true
        let token = call.getString("token")

        DispatchQueue.main.async {
            guard let shell = self.shellController else {
                call.reject("Missing NativeShellViewController")
                return
            }
            shell.pop(animated: animated, token: token)
            call.resolve()
        }
    }

    @objc func selectTab(_ call: CAPPluginCall) {
        guard let rawId = call.getString("id"), let tab = ShellTabId(rawValue: rawId) else {
            call.reject("Invalid tab id")
            return
        }
        let token = call.getString("token")

        DispatchQueue.main.async {
            guard let shell = self.shellController else {
                call.reject("Missing NativeShellViewController")
                return
            }
            shell.selectTab(tab, token: token)
            call.resolve()
        }
    }

    @objc func updateTopBar(_ call: CAPPluginCall) {
        let path = call.getString("path")
        let title = call.getString("title")
        let updateRightItem = call.options["rightItem"] != nil
        let rightItem = call.getString("rightItem")
        let large = call.getBool("large")
        let hidden = call.getBool("hidden")
        let interactivePopEnabled = call.getBool("interactivePopEnabled")

        DispatchQueue.main.async {
            guard let shell = self.shellController else {
                call.reject("Missing NativeShellViewController")
                return
            }
            shell.updateTopBar(
                path: path,
                title: title,
                rightItemId: rightItem,
                updateRightItem: updateRightItem,
                large: large,
                hidden: hidden,
                interactivePopEnabled: interactivePopEnabled
            )
            call.resolve()
        }
    }

    @objc func routeRendered(_ call: CAPPluginCall) {
        let token = call.getString("token")
        DispatchQueue.main.async {
            self.shellController?.routeRendered(token: token)
            call.resolve()
        }
    }
}
