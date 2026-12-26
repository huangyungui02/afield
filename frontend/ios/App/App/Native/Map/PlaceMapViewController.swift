import MapKit
import UIKit

final class PlaceMapViewController: UIViewController {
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
