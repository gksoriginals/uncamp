import Foundation

/// Per-item suppressions in `.trace/preferences.json` → `suppressed_items`.
/// Home minus hides the row and skills skip all action until restored.
enum SuppressedItems {
    /// Legacy path retained for migrate-on-read.
    static let relativePath = ProjectPreferences.legacySuppressPath
    static let schemaVersion = ProjectPreferences.schemaVersion

    struct Entry: Codable, Identifiable, Hashable {
        var what_id: String?
        var location: String
        var name: String?
        var suppressed_at: String?

        var id: String { "\(what_id ?? "")|\(location)" }

        var displayName: String {
            if let name, !name.isEmpty { return name }
            if CategoryRegistry.isKindLocation(location),
               let kind = CategoryRegistry.kindId(fromLocation: location) {
                return CategoryRegistry.category(id: kind, projectRoot: "/").title
            }
            return URL(fileURLWithPath: location).lastPathComponent
        }
    }

    static func load(projectRoot: String, fileManager: FileManager = .default) -> [Entry] {
        ProjectPreferences.load(projectRoot: projectRoot, fileManager: fileManager).suppressed_items
    }

    @discardableResult
    static func write(_ items: [Entry], projectRoot: String, fileManager: FileManager = .default) throws -> URL {
        try ProjectPreferences.update(projectRoot: projectRoot, suppressed: items, fileManager: fileManager)
        return ProjectPreferences.fileURL(projectRoot: projectRoot)
    }

    static func isSuppressed(
        projectRoot: String,
        location: String?,
        whatId: String? = nil,
        kind: String? = nil,
        name: String = "",
        fileManager: FileManager = .default
    ) -> Bool {
        let rows = load(projectRoot: projectRoot, fileManager: fileManager)
        guard !rows.isEmpty else { return false }
        let loc = (location ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let wid = whatId?.trimmingCharacters(in: .whitespacesAndNewlines)
        for row in rows {
            if let wid, let rowId = row.what_id, !rowId.isEmpty, rowId == wid {
                return true
            }
            guard !loc.isEmpty else { continue }
            if row.location == loc {
                if CategoryRegistry.isKindLocation(loc) { return true }
                if let rowId = row.what_id, !rowId.isEmpty {
                    continue
                }
                return true
            }
            if let suppressedKind = CategoryRegistry.kindId(fromLocation: row.location) {
                let targetKind: String?
                if CategoryRegistry.isKindLocation(loc) {
                    targetKind = CategoryRegistry.kindId(fromLocation: loc)
                } else if let kind, !kind.isEmpty {
                    targetKind = kind
                } else if loc.hasPrefix("/") {
                    targetKind = CategoryRegistry.suggestKind(name: name, path: loc)
                } else {
                    targetKind = nil
                }
                if targetKind == suppressedKind { return true }
            }
            if row.what_id == nil, loc.hasPrefix("/"), row.location.hasPrefix("/") {
                let suppressed = row.location.hasSuffix("/") ? String(row.location.dropLast()) : row.location
                if loc == suppressed || loc.hasPrefix(suppressed + "/") {
                    return true
                }
            }
        }
        return false
    }

    /// Expand a Home row into durable suppress keys (never store `coalesce:` ids).
    static func keys(for item: ItemInstruction) -> [Entry] {
        let now = ISO8601DateFormatter().string(from: Date())
        if item.path.hasPrefix("coalesce:") || (item.memberPaths.count > 1 && CategoryRegistry.isKindLocation(item.path)) {
            if item.memberPaths.count > 1 {
                return item.memberPaths.map {
                    Entry(what_id: nil, location: $0, name: item.name, suppressed_at: now)
                }
            }
        }
        if item.isKindScoped || CategoryRegistry.isKindLocation(item.path) {
            let kind = CategoryRegistry.kindId(fromLocation: item.path) ?? item.categoryId
            let whatId = item.id.hasPrefix("coalesce:") ? item.event.what?.id : item.id
            return [Entry(
                what_id: whatId,
                location: CategoryRegistry.kindLocation(kind),
                name: item.name,
                suppressed_at: now
            )]
        }
        if item.memberPaths.count > 1 {
            return item.memberPaths.map {
                Entry(what_id: nil, location: $0, name: item.name, suppressed_at: now)
            }
        }
        let whatId = item.isLegacy ? item.event.what?.id : (item.id.hasPrefix("coalesce:") ? nil : item.id)
        return [Entry(what_id: whatId, location: item.path, name: item.name, suppressed_at: now)]
    }

    static func suppress(_ item: ItemInstruction, projectRoot: String, fileManager: FileManager = .default) throws {
        var items = load(projectRoot: projectRoot, fileManager: fileManager)
        for key in keys(for: item) {
            if let idx = items.firstIndex(where: { $0.location == key.location && $0.what_id == key.what_id }) {
                if let name = key.name { items[idx].name = name }
                items[idx].suppressed_at = key.suppressed_at
            } else {
                items.append(key)
            }
        }
        try write(items, projectRoot: projectRoot, fileManager: fileManager)
    }

    static func unsuppress(location: String, whatID: String? = nil, projectRoot: String, fileManager: FileManager = .default) throws {
        var items = load(projectRoot: projectRoot, fileManager: fileManager)
        if let whatID {
            items.removeAll { $0.what_id == whatID }
        } else {
            items.removeAll { $0.location == location }
        }
        try write(items, projectRoot: projectRoot, fileManager: fileManager)
    }
}
