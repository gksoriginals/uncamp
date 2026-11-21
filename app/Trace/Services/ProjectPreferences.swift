import Foundation

/// Canonical project Trace prefs under `.trace/preferences.json` (mode + suppressed items).
/// Migrates legacy `project-mode.json` and `suppressed-items.json` on first read/write.
enum ProjectPreferences {
    static let relativePath = ".trace/preferences.json"
    static let legacyModePath = ".trace/project-mode.json"
    static let legacySuppressPath = ".trace/suppressed-items.json"
    static let schemaVersion = 1

    struct File: Codable {
        var schema_version: Int
        var updated_at: String
        var mode: String
        var suppressed_items: [SuppressedItems.Entry]
    }

    static func fileURL(projectRoot: String) -> URL {
        URL(fileURLWithPath: projectRoot, isDirectory: true).appendingPathComponent(relativePath)
    }

    static func load(projectRoot: String, fileManager: FileManager = .default) -> File {
        let url = fileURL(projectRoot: projectRoot)
        if let data = try? Data(contentsOf: url),
           let decoded = try? JSONDecoder().decode(File.self, from: data) {
            let mode = ProjectMode.parse(decoded.mode).rawValue
            let file = File(
                schema_version: schemaVersion,
                updated_at: decoded.updated_at,
                mode: mode,
                suppressed_items: decoded.suppressed_items.filter {
                    !$0.location.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                }
            )
            // Persist canonical default|record_only when legacy discovery|full was on disk.
            if decoded.mode != mode {
                try? write(file, projectRoot: projectRoot, fileManager: fileManager)
            }
            return file
        }

        let mode = legacyMode(projectRoot: projectRoot, fileManager: fileManager)
        let suppressed = legacySuppressed(projectRoot: projectRoot, fileManager: fileManager)
        let file = File(
            schema_version: schemaVersion,
            updated_at: ISO8601DateFormatter().string(from: Date()),
            mode: mode.rawValue,
            suppressed_items: suppressed
        )
        let root = URL(fileURLWithPath: projectRoot, isDirectory: true)
        let hasLegacy = fileManager.fileExists(atPath: root.appendingPathComponent(legacyModePath).path)
            || fileManager.fileExists(atPath: root.appendingPathComponent(legacySuppressPath).path)
        if hasLegacy || mode != .standard || !suppressed.isEmpty {
            try? write(file, projectRoot: projectRoot, fileManager: fileManager)
        }
        return file
    }

    @discardableResult
    static func write(_ file: File, projectRoot: String, fileManager: FileManager = .default) throws -> URL {
        let url = fileURL(projectRoot: projectRoot)
        try fileManager.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        var payload = file
        payload.schema_version = schemaVersion
        payload.updated_at = ISO8601DateFormatter().string(from: Date())
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        try encoder.encode(payload).write(to: url, options: .atomic)
        return url
    }

    static func update(
        projectRoot: String,
        mode: ProjectMode? = nil,
        suppressed: [SuppressedItems.Entry]? = nil,
        fileManager: FileManager = .default
    ) throws {
        var file = load(projectRoot: projectRoot, fileManager: fileManager)
        let previous = ProjectMode.parse(file.mode)
        if let mode { file.mode = mode.rawValue }
        if let suppressed { file.suppressed_items = suppressed }
        try write(file, projectRoot: projectRoot, fileManager: fileManager)
        if let mode, previous == .recordOnly, mode == .standard {
            try ReconcileHint.request(
                projectRoot: projectRoot,
                fromMode: .recordOnly,
                toMode: .standard,
                fileManager: fileManager
            )
        }
    }

    private static func legacyMode(projectRoot: String, fileManager: FileManager) -> ProjectMode {
        let url = URL(fileURLWithPath: projectRoot, isDirectory: true)
            .appendingPathComponent(legacyModePath)
        guard let data = try? Data(contentsOf: url),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let raw = obj["mode"] as? String else {
            return .standard
        }
        return ProjectMode.parse(raw)
    }

    private static func legacySuppressed(projectRoot: String, fileManager: FileManager) -> [SuppressedItems.Entry] {
        let url = URL(fileURLWithPath: projectRoot, isDirectory: true)
            .appendingPathComponent(legacySuppressPath)
        guard let data = try? Data(contentsOf: url),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let rows = obj["items"] as? [[String: Any]] else {
            return []
        }
        return rows.compactMap { row in
            guard let location = row["location"] as? String, !location.isEmpty else { return nil }
            return SuppressedItems.Entry(
                what_id: row["what_id"] as? String,
                location: location,
                name: row["name"] as? String,
                suppressed_at: row["suppressed_at"] as? String
            )
        }
    }
}
