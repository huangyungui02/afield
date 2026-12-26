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
        let coordinate = Self.gcj02ToWgs84(latitude: latitude, longitude: longitude)

        DispatchQueue.main.async {
            guard let presenter = self.bridge?.viewController else {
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
            guard let presenter = self.bridge?.viewController,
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

    // AMap returns GCJ-02 coordinates; Apple MapKit expects WGS-84 and applies its own
    // offset on mainland China map tiles, so invert GCJ-02 before passing coordinates to MapKit.
    static func gcj02ToWgs84(latitude: Double, longitude: Double) -> CLLocationCoordinate2D {
        guard isInChina(latitude: latitude, longitude: longitude) else {
            return CLLocationCoordinate2D(latitude: latitude, longitude: longitude)
        }

        var wgsLat = latitude
        var wgsLng = longitude
        for _ in 0..<3 {
            let (mappedLat, mappedLng) = wgs84ToGcj02(latitude: wgsLat, longitude: wgsLng)
            wgsLat += latitude - mappedLat
            wgsLng += longitude - mappedLng
        }
        return CLLocationCoordinate2D(latitude: wgsLat, longitude: wgsLng)
    }

    private static func isInChina(latitude: Double, longitude: Double) -> Bool {
        longitude >= 72.004 && longitude <= 137.8347 && latitude >= 0.8293 && latitude <= 55.8271
    }

    private static func wgs84ToGcj02(latitude: Double, longitude: Double) -> (Double, Double) {
        let a = 6378245.0
        let ee = 0.00669342162296594323

        var dLat = transformLat(x: longitude - 105.0, y: latitude - 35.0)
        var dLng = transformLng(x: longitude - 105.0, y: latitude - 35.0)
        let radLat = latitude / 180.0 * .pi
        var magic = sin(radLat)
        magic = 1 - ee * magic * magic
        let sqrtMagic = sqrt(magic)
        dLat = (dLat * 180.0) / ((a * (1 - ee)) / (magic * sqrtMagic) * .pi)
        dLng = (dLng * 180.0) / (a / sqrtMagic * cos(radLat) * .pi)
        return (latitude + dLat, longitude + dLng)
    }

    private static func transformLat(x: Double, y: Double) -> Double {
        var result = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * sqrt(abs(x))
        result += (20.0 * sin(6.0 * x * .pi) + 20.0 * sin(2.0 * x * .pi)) * 2.0 / 3.0
        result += (20.0 * sin(y * .pi) + 40.0 * sin(y / 3.0 * .pi)) * 2.0 / 3.0
        result += (160.0 * sin(y / 12.0 * .pi) + 320.0 * sin(y * .pi / 30.0)) * 2.0 / 3.0
        return result
    }

    private static func transformLng(x: Double, y: Double) -> Double {
        var result = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * sqrt(abs(x))
        result += (20.0 * sin(6.0 * x * .pi) + 20.0 * sin(2.0 * x * .pi)) * 2.0 / 3.0
        result += (20.0 * sin(x * .pi) + 40.0 * sin(x / 3.0 * .pi)) * 2.0 / 3.0
        result += (150.0 * sin(x / 12.0 * .pi) + 300.0 * sin(x / 30.0 * .pi)) * 2.0 / 3.0
        return result
    }
}

private final class PlaceMapViewController: UIViewController {
    private let placeName: String
    private let placeAddress: String?
    private let coordinate: CLLocationCoordinate2D
    private let mapView = MKMapView()

    init(name: String, address: String?, coordinate: CLLocationCoordinate2D) {
        self.placeName = name
        self.placeAddress = address
        self.coordinate = coordinate
        super.init(nibName: nil, bundle: nil)
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        navigationItem.title = placeName
        navigationItem.leftBarButtonItem = UIBarButtonItem(
            barButtonSystemItem: .close,
            target: self,
            action: #selector(dismissSelf)
        )
        navigationItem.rightBarButtonItem = UIBarButtonItem(
            title: "在地图中打开",
            style: .plain,
            target: self,
            action: #selector(openInAppleMaps)
        )

        mapView.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(mapView)
        NSLayoutConstraint.activate([
            mapView.topAnchor.constraint(equalTo: view.topAnchor),
            mapView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            mapView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            mapView.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])

        let annotation = MKPointAnnotation()
        annotation.coordinate = coordinate
        annotation.title = placeName
        annotation.subtitle = placeAddress
        mapView.addAnnotation(annotation)

        let region = MKCoordinateRegion(
            center: coordinate,
            latitudinalMeters: 1200,
            longitudinalMeters: 1200
        )
        mapView.setRegion(region, animated: false)
        mapView.selectAnnotation(annotation, animated: false)
    }

    @objc private func dismissSelf() {
        dismiss(animated: true)
    }

    @objc private func openInAppleMaps() {
        let item = MKMapItem(placemark: MKPlacemark(coordinate: coordinate))
        item.name = placeName
        item.openInMaps(launchOptions: nil)
    }
}
