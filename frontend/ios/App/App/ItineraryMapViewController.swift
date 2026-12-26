import MapKit
import SwiftUI
import UIKit

struct ItineraryMapItem: Decodable {
    struct Place: Decodable {
        let id: String
        let name: String
        let latitude: Double
        let longitude: Double

        var coordinate: CLLocationCoordinate2D {
            NativeMapPlugin.gcj02ToWgs84(latitude: latitude, longitude: longitude)
        }
    }

    let title: String
    let time: String
    let description: String
    let place: Place?
}

private final class ItinerarySelection: ObservableObject {
    @Published var index: Int?
}

private final class ItineraryAnnotation: MKPointAnnotation {
    let firstIndex: Int
    var selectedIndex: Int?

    init(place: ItineraryMapItem.Place, index: Int) {
        firstIndex = index
        super.init()
        coordinate = place.coordinate
        title = place.name
    }

    var number: String { String((selectedIndex ?? firstIndex) + 1) }
}

final class ItineraryMapViewController: UIViewController, MKMapViewDelegate {
    private let date: String
    private let items: [ItineraryMapItem]
    private let onClose: (Bool) -> Void
    private let mapView = MKMapView()
    private let selection = ItinerarySelection()
    private var annotationsByIndex: [Int: ItineraryAnnotation] = [:]
    private weak var stopSheet: UIViewController?
    private var mediumMapFrame: CGRect?
    private var didPresentStops = false
    private var closing = false

    init(title: String, date: String, items: [ItineraryMapItem], onClose: @escaping (Bool) -> Void) {
        self.date = date
        self.items = items
        self.onClose = onClose
        super.init(nibName: nil, bundle: nil)
        self.title = title
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        navigationItem.leftBarButtonItem = UIBarButtonItem(
            barButtonSystemItem: .close, target: self, action: #selector(close)
        )
        navigationItem.leftBarButtonItem?.accessibilityLabel = "关闭地图"
        navigationItem.rightBarButtonItem = UIBarButtonItem(
            title: "高德地图", style: .plain, target: self, action: #selector(openWebMap)
        )
        mapView.delegate = self
        mapView.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(mapView)
        NSLayoutConstraint.activate([
            mapView.topAnchor.constraint(equalTo: view.topAnchor),
            mapView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            mapView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            mapView.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])

        var byPlace: [String: ItineraryAnnotation] = [:]
        for (index, item) in items.enumerated() {
            guard let place = item.place, CLLocationCoordinate2DIsValid(place.coordinate) else { continue }
            let annotation = byPlace[place.id] ?? ItineraryAnnotation(place: place, index: index)
            byPlace[place.id] = annotation
            annotationsByIndex[index] = annotation
        }
        mapView.addAnnotations(Array(byPlace.values))
    }

    override func viewDidAppear(_ animated: Bool) {
        super.viewDidAppear(animated)
        guard !didPresentStops else { return }
        didPresentStops = true
        let list = ItineraryStopList(items: items, selection: selection) { [weak self] index in
            self?.select(index, center: true)
        }
        let content = UIHostingController(rootView: list)
        content.navigationItem.title = "行程 · \(date)"
        content.navigationItem.rightBarButtonItem = UIBarButtonItem(
            barButtonSystemItem: .close, target: self, action: #selector(close)
        )
        content.navigationItem.rightBarButtonItem?.accessibilityLabel = "关闭地图"
        let sheet = UINavigationController(rootViewController: content)
        sheet.modalPresentationStyle = .pageSheet
        sheet.isModalInPresentation = true
        if let presentation = sheet.sheetPresentationController {
            presentation.detents = [.medium(), .large()]
            presentation.selectedDetentIdentifier = .medium
            presentation.largestUndimmedDetentIdentifier = .medium
            presentation.prefersGrabberVisible = true
            presentation.prefersScrollingExpandsWhenScrolledToEdge = false
            presentation.prefersEdgeAttachedInCompactHeight = true
        }
        stopSheet = sheet
        present(sheet, animated: true) { [weak self] in
            guard let self else { return }
            self.mediumMapFrame = self.visibleMapFrame
            self.fitAnnotations()
        }
    }

    private var visibleMapFrame: CGRect {
        var frame = mapView.bounds.inset(by: mapView.safeAreaInsets)
        if let sheet = stopSheet?.view, sheet.window != nil {
            let covered = mapView.convert(sheet.bounds, from: sheet).intersection(frame)
            if !covered.isNull, covered.minY > frame.minY + 80 {
                frame.size.height = covered.minY - frame.minY
            }
        }
        return frame
    }

    private func fitAnnotations() {
        let points = mapView.annotations.map { MKMapPoint($0.coordinate) }
        guard !points.isEmpty else { return }
        var rect = MKMapRect.null
        for point in points {
            let radius = MKMapPointsPerMeterAtLatitude(point.coordinate.latitude) * 350
            rect = rect.union(MKMapRect(x: point.x - radius, y: point.y - radius,
                                       width: radius * 2, height: radius * 2))
        }
        let frame = visibleMapFrame
        mapView.setVisibleMapRect(rect, edgePadding: UIEdgeInsets(
            top: frame.minY + 24, left: frame.minX + 24,
            bottom: mapView.bounds.maxY - frame.maxY + 24,
            right: mapView.bounds.maxX - frame.maxX + 24
        ), animated: false)
    }

    private func select(_ index: Int, center: Bool) {
        let old = selection.index.flatMap { annotationsByIndex[$0] }
        let next = annotationsByIndex[index]
        selection.index = index
        if old !== next {
            old?.selectedIndex = nil
            if let old {
                mapView.deselectAnnotation(old, animated: false)
                updateMarker(old)
            }
        }
        if let next {
            next.selectedIndex = index
            updateMarker(next)
            if center {
                let frame: CGRect
                if let presentation = stopSheet?.sheetPresentationController,
                   presentation.selectedDetentIdentifier == .large {
                    frame = mediumMapFrame ?? visibleMapFrame
                    presentation.animateChanges { presentation.selectedDetentIdentifier = .medium }
                } else {
                    frame = visibleMapFrame
                    mediumMapFrame = frame
                }
                // Place the marker above the medium sheet while keeping the current zoom.
                let target = MKMapPoint(mapView.convert(CGPoint(x: frame.midX, y: frame.midY), toCoordinateFrom: mapView))
                let center = MKMapPoint(mapView.centerCoordinate)
                let point = MKMapPoint(next.coordinate)
                mapView.setCenter(MKMapPoint(x: point.x + center.x - target.x,
                                             y: point.y + center.y - target.y).coordinate, animated: true)
            }
            if !mapView.selectedAnnotations.contains(where: { $0 === next }) {
                mapView.selectAnnotation(next, animated: false)
            }
        }
    }

    private func updateMarker(_ annotation: ItineraryAnnotation) {
        guard let marker = mapView.view(for: annotation) as? MKMarkerAnnotationView else { return }
        configure(marker, annotation: annotation)
    }

    private func configure(_ marker: MKMarkerAnnotationView, annotation: ItineraryAnnotation) {
        marker.glyphText = annotation.number
        marker.markerTintColor = annotation.selectedIndex == nil ? .systemGray : UIColor(red: 0.27, green: 0.36, blue: 0.26, alpha: 1)
        marker.glyphTintColor = .white
        marker.displayPriority = .required
        marker.titleVisibility = .adaptive
        marker.subtitleVisibility = .hidden
        marker.canShowCallout = false
    }

    func mapView(_ mapView: MKMapView, viewFor annotation: MKAnnotation) -> MKAnnotationView? {
        guard let annotation = annotation as? ItineraryAnnotation else { return nil }
        let marker = mapView.dequeueReusableAnnotationView(withIdentifier: "stop") as? MKMarkerAnnotationView
            ?? MKMarkerAnnotationView(annotation: annotation, reuseIdentifier: "stop")
        marker.annotation = annotation
        configure(marker, annotation: annotation)
        return marker
    }

    func mapView(_ mapView: MKMapView, didSelect view: MKAnnotationView) {
        guard let annotation = view.annotation as? ItineraryAnnotation else { return }
        let index = annotation.selectedIndex ?? annotation.firstIndex
        if selection.index != index { select(index, center: false) }
    }

    @objc private func close() { dismissMap(useWeb: false) }

    @objc private func openWebMap() { dismissMap(useWeb: true) }

    private func dismissMap(useWeb: Bool) {
        guard !closing else { return }
        closing = true
        navigationController?.presentingViewController?.dismiss(animated: true) { [onClose] in
            onClose(useWeb)
        }
    }
}

private struct ItineraryStopList: View {
    let items: [ItineraryMapItem]
    @ObservedObject var selection: ItinerarySelection
    let onSelect: (Int) -> Void
    private let tint = Color(red: 0.27, green: 0.36, blue: 0.26)

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 0) {
                    ForEach(items.indices, id: \.self) { index in
                        let item = items[index]
                        let selected = selection.index == index
                        VStack(alignment: .leading, spacing: 8) {
                            Button { onSelect(index) } label: {
                                HStack(alignment: .top, spacing: 12) {
                                    Text("\(index + 1)")
                                        .font(.footnote.weight(.semibold).monospacedDigit())
                                        .frame(width: 26, height: 26)
                                        .foregroundStyle(selected ? Color.white : Color.secondary)
                                        .background(selected ? tint : Color.secondary.opacity(0.1), in: Circle())
                                    VStack(alignment: .leading, spacing: 4) {
                                        Text(item.title).fontWeight(.medium).foregroundStyle(.primary)
                                        Text(item.time + (item.place.map { " · " + $0.name } ?? ""))
                                            .font(.footnote).foregroundStyle(.secondary)
                                    }
                                    Spacer(minLength: 0)
                                }
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .accessibilityAddTraits(selected ? .isSelected : [])
                            if selected, !item.description.isEmpty {
                                Text((try? AttributedString(markdown: item.description,
                                    options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)))
                                    ?? AttributedString(item.description))
                                    .font(.subheadline)
                                    .foregroundStyle(.secondary)
                                    .padding(.leading, 38)
                            }
                        }
                        .padding(12)
                        .background(selected ? tint.opacity(0.08) : Color.clear, in: RoundedRectangle(cornerRadius: 12))
                        .id(index)
                    }
                }
                .padding(.horizontal, 8)
                .padding(.bottom, 12)
            }
            .onChange(of: selection.index) { index in
                if let index { withAnimation { proxy.scrollTo(index, anchor: .top) } }
            }
        }
    }
}
