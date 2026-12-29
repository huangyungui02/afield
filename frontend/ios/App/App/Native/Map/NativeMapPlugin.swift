import Capacitor
import MapKit
import UIKit

final class NativeMapPlugin: CAPPlugin, CAPBridgedPlugin {
    let identifier = "NativeMapPlugin"
    let jsName = "NativeMap"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "openPlace", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "openItinerary", returnType: CAPPluginReturnPromise)
    ]

    @objc func openPlace(_ call: CAPPluginCall) {
        guard let name = call.getString("name"),
              let latitude = call.getDouble("latitude"),
              let longitude = call.getDouble("longitude") else {
            call.reject("Missing place name or coordinates")
            return
        }
        let address = call.getString("address")
        let coordinate = CLLocationCoordinate2D.fromAMap(latitude: latitude, longitude: longitude)

        DispatchQueue.main.async {
            let root = self.bridge?.viewController
            guard let presenter = (root as? NativeShellViewController)?.topMostViewController ?? root else {
                call.reject("Missing view controller")
                return
            }
            let mapController = PlaceMapViewController(
                name: name,
                address: address,
                coordinate: coordinate
            )
            let navigation = UINavigationController(rootViewController: mapController)
            navigation.modalPresentationStyle = .fullScreen
            presenter.present(navigation, animated: true) {
                call.resolve()
            }
        }
    }

    @objc func openItinerary(_ call: CAPPluginCall) {
        guard let title = call.getString("title"),
              let date = call.getString("date"),
              let rawItems = call.getArray("items"),
              let data = try? JSONSerialization.data(withJSONObject: rawItems),
              let items = try? JSONDecoder().decode([ItineraryMapItem].self, from: data) else {
            call.reject("Invalid itinerary")
            return
        }

        DispatchQueue.main.async {
            let root = self.bridge?.viewController
            guard let presenter = (root as? NativeShellViewController)?.topMostViewController ?? root,
                  presenter.presentedViewController == nil,
                  presenter.viewIfLoaded?.window != nil else {
                call.reject("Missing available view controller")
                return
            }
            let controller = ItineraryMapViewController(title: title, date: date, items: items) { useWeb in
                call.resolve(["useWeb": useWeb])
            }
            let navigation = UINavigationController(rootViewController: controller)
            navigation.modalPresentationStyle = .fullScreen
            presenter.present(navigation, animated: true)
        }
    }
}
