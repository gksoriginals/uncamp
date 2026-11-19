import Foundation

/// Durable Trace state that must never be a cleanup / Home Item candidate.
enum TraceState {
    /// Paths under a project's `.trace/` or the app Application Support store.
    static func isProtected(_ location: String?) -> Bool {
        guard let location, !location.isEmpty else { return false }
        if CategoryRegistry.isKindLocation(location) { return false }
        guard location.hasPrefix("/") else { return false }
        let expanded = (location as NSString).expandingTildeInPath
        let path = URL(fileURLWithPath: expanded).standardizedFileURL.path
        let parts = URL(fileURLWithPath: path).pathComponents
        if parts.contains(".trace") { return true }
        let marker = "/Library/Application Support/Trace"
        if path.contains(marker) || path.hasSuffix("Application Support/Trace") {
            return true
        }
        return false
    }
}
