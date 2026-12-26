import MapKit

extension CLLocationCoordinate2D {
    // AMap returns GCJ-02 coordinates; Apple MapKit expects WGS-84 and applies its own
    // offset on mainland China map tiles, so invert GCJ-02 before passing coordinates to MapKit.
    static func fromGCJ02(latitude: Double, longitude: Double) -> CLLocationCoordinate2D {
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
