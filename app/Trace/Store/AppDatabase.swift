import Foundation

/// App-only writer. Skills never open this store.
final class AppDatabase: @unchecked Sendable {
    static let shared = AppDatabase()

    private let root: URL
    private let fm = FileManager.default
    private let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .sortedKeys]
        return e
    }()
    private let decoder = JSONDecoder()

    init(root overrideRoot: URL? = nil) {
        let base = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
            .appendingPathComponent("Trace", isDirectory: true)
        root = overrideRoot ?? base
        try? fm.createDirectory(at: root, withIntermediateDirectories: true)
    }

    var journalURL: URL { root.appendingPathComponent("action-journal.json") }
    var checkpointsURL: URL { root.appendingPathComponent("session-checkpoints.json") }
    var settingsURL: URL { root.appendingPathComponent("settings.json") }
    var runHistoryURL: URL { root.appendingPathComponent("run-history.json") }

    /// Cap kept History rows so the file stays local and skim-friendly.
    static let runHistoryLimit = 100

    struct Settings: Codable {
        var neverTouch: [String] = []
        var selectedRoots: [String] = []
        var categories: [String] = ["caches", "builds", "worktrees", "containers", "models", "data"]
        var preferredAgent: String = AgentKind.cursor.rawValue
        /// Agents the user has added. Empty means “use detected first adapters” until Setup saves.
        var enabledAgents: [String] = []
        var backgroundReviewEnabled: Bool = false
        var notificationsDecideLater: Bool = false
        var memoryRetentionDays: Int = 90
        var freedSound: Bool = true
        var optedOutProjects: [String] = []
        /// Legacy persisted value, ignored by the single fixed Forest / Steel theme.
        var appearance: String = "system"
    }

    func loadSettings() -> Settings {
        guard let data = try? Data(contentsOf: settingsURL),
              let s = try? decoder.decode(Settings.self, from: data) else {
            return Settings()
        }
        return s
    }

    func saveSettings(_ settings: Settings) throws {
        _ = try readSettings()
        try encoder.encode(settings).write(to: settingsURL, options: .atomic)
    }

    func readSettings() throws -> Settings {
        guard fm.fileExists(atPath: settingsURL.path) else { return Settings() }
        return try decoder.decode(Settings.self, from: Data(contentsOf: settingsURL))
    }

    func loadJournal() -> [JournalEntry] {
        (try? readJournal()) ?? []
    }

    private func readJournal() throws -> [JournalEntry] {
        guard fm.fileExists(atPath: journalURL.path) else { return [] }
        return try decoder.decode([JournalEntry].self, from: Data(contentsOf: journalURL))
    }

    func checkedJournal() throws -> [JournalEntry] { try readJournal() }

    func appendJournal(_ entries: [JournalEntry]) throws {
        var all = try readJournal()
        all.append(contentsOf: entries)
        try encoder.encode(all).write(to: journalURL, options: .atomic)
    }

    func updateJournal(_ entry: JournalEntry) throws {
        var all = try readJournal()
        guard let index = all.firstIndex(where: { $0.id == entry.id }) else {
            throw NSError(domain: "TraceJournal", code: 1, userInfo: [NSLocalizedDescriptionKey: "Journal intent missing"])
        }
        all[index] = entry
        try encoder.encode(all).write(to: journalURL, options: .atomic)
    }

    func recordRestore(id: String) throws {
        var entries = try readJournal()
        guard let index = entries.firstIndex(where: { $0.id == id }) else { return }
        entries[index].restoredAt = ISO8601DateFormatter().string(from: Date())
        try encoder.encode(entries).write(to: journalURL, options: .atomic)
    }

    func loadCheckpoints() -> [SessionCheckpoint] {
        guard let data = try? Data(contentsOf: checkpointsURL),
              let rows = try? decoder.decode([SessionCheckpoint].self, from: data) else {
            return []
        }
        return rows
    }

    func saveCheckpoint(_ checkpoint: SessionCheckpoint) throws {
        var all = loadCheckpoints().filter {
            !($0.projectId == checkpoint.projectId && $0.agent == checkpoint.agent)
        }
        all.append(checkpoint)
        try encoder.encode(all).write(to: checkpointsURL, options: .atomic)
    }

    func loadRunHistory() -> [RunHistoryEntry] {
        guard let data = try? Data(contentsOf: runHistoryURL),
              let rows = try? decoder.decode([RunHistoryEntry].self, from: data) else {
            return []
        }
        return rows
    }

    func appendRunHistory(_ entry: RunHistoryEntry) throws {
        var all = loadRunHistory()
        all.insert(entry, at: 0)
        if all.count > Self.runHistoryLimit {
            all = Array(all.prefix(Self.runHistoryLimit))
        }
        try encoder.encode(all).write(to: runHistoryURL, options: .atomic)
    }
}
