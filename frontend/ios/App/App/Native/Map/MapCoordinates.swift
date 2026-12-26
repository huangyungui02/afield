import MapKit

extension CLLocationCoordinate2D {
    // Mainland China MapKit uses GCJ-02 map coordinates from AMap.
    static func fromAMap(latitude: Double, longitude: Double) -> CLLocationCoordinate2D {
        CLLocationCoordinate2D(latitude: latitude, longitude: longitude)
    }
}
