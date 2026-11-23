import Foundation

/// Decoded project preference entry returned by `tracectl prefs get --json`.
enum SuppressedItems {
    struct Entry: Decodable, Identifiable, Hashable {
        let what_id: String?
        let location: String
        let name: String?
        let suppressed_at: String?

        var id: String { "\(what_id ?? "")|\(location)" }

        var displayName: String {
            if let name, !name.isEmpty { return name }
            return URL(fileURLWithPath: location).lastPathComponent
        }
    }
}
