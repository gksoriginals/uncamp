import Foundation
import Combine
import CryptoKit

/// Reads skill-owned markdown stores. Home never starts a model call or scan.
@MainActor
final class TraceStore: ObservableObject {
    @Published var projects: [ProjectIndexRow] = []
    @Published var itemsByProject: [String: [ItemInstruction]] = [:]
    @Published var decideLater: [DecideLaterItem] = []
    @Published var activity = ActivitySummary.make(events: [], journal: [])
    @Published var loadError: String?
    @Published var hasCompletedSetup: Bool
    @Published var skillsOptIn: SkillsOptIn
    @Published var settings: AppDatabase.Settings
    @Published var journal: [JournalEntry] = []
    @Published var runHistory: [RunHistoryEntry] = []
    @Published private(set) var latestTraceChangeAtByProject: [String: Date] = [:]
    @Published private(set) var sessionsByProject: [String: [SessionRecord]] = [:]
    @Published private(set) var statusTotals: TraceStatusTotals?

    @Published private(set) var isRefreshing = false
    private var refreshRevision = 0
    private var isLoadingStatusTotals = false
    private var lastStatusTotalsRefreshAt: Date?

    private let fileManager: FileManager
    let database: AppDatabase

    init(fileManager: FileManager = .default, database: AppDatabase = .shared) {
        self.fileManager = fileManager
        self.database = database
        self.hasCompletedSetup = UserDefaults.standard.bool(forKey: "trace.hasCompletedSetup")
        self.skillsOptIn = SkillsOptIn.load()
        self.settings = database.loadSettings()
        self.journal = database.loadJournal()
        self.runHistory = database.loadRunHistory()
    }

    var traceHome: URL {
        if let env = ProcessInfo.processInfo.environment["TRACE_HOME"], !env.isEmpty {
            return URL(fileURLWithPath: env, isDirectory: true)
        }
        return fileManager.homeDirectoryForCurrentUser.appendingPathComponent(".trace", isDirectory: true)
    }

    var indexURL: URL {
        let md = traceHome.appendingPathComponent("index.md")
        if fileManager.fileExists(atPath: md.path) { return md }
        let json = traceHome.appendingPathComponent("index.json")
        if fileManager.fileExists(atPath: json.path) { return json }
        return md
    }

    func refresh(reloadSettings: Bool = true) {
        refreshStatusTotalsIfNeeded()
        refreshRevision += 1
        loadError = nil
        journal = database.loadJournal()
        runHistory = database.loadRunHistory()
        if reloadSettings { settings = database.loadSettings() }
        do {
            if reloadSettings { settings = try database.readSettings() }
            journal = try database.checkedJournal()
        } catch {
            loadError = "Local settings or recovery journal could not be read: \(error.localizedDescription)"
            return
        }
        do {
            let index = try MarkdownStore.parseIndex(at: indexURL)
            projects = index.projects.filter { row in
                guard !(row.opt_out ?? false), !row.isThrowawayClone else { return false }
                let root = projectRoot(for: row)
                let isRepo = fileManager.fileExists(atPath: URL(fileURLWithPath: root).appendingPathComponent(".git").path)
                let containsIndexedChild = index.projects.contains { other in
                    other.id != row.id && projectRoot(for: other).hasPrefix(root + "/")
                }
                return isRepo || !containsIndexedChild
            }.map { row in
                var copy = row
                let root = projectRoot(for: row)
                copy.mode = ProjectMode.read(projectRoot: root, fileManager: fileManager).rawValue
                return copy
            }
            var queue: [DecideLaterItem] = []
            var projectItems: [String: [ItemInstruction]] = [:]
            var activityEvents: [MemoryEvent] = []
            var latestChanges: [String: Date] = [:]
            var sessions: [String: [SessionRecord]] = [:]
            for project in projects {
                let events = loadMemory(for: project)
                if let latest = latestTraceChange(events: events, projectId: project.id) {
                    latestChanges[project.id] = latest
                }
                projectItems[project.id] = ItemInstruction.current(
                    events: events, projectRoot: projectRoot(for: project)
                )
                activityEvents.append(contentsOf: events.map { event in
                    var event = event
                    if event.project?.id == nil { event.project = .init(id: project.id, consumers: nil) }
                    return event
                })
                let projectQueue = loadQueue(for: project)
                queue.append(contentsOf: projectQueue.filter {
                    ["open", "planned", "deferred"].contains($0.status ?? "")
                })
                sessions[project.id] = SessionStore.load(projectRoot: projectRoot(for: project), fileManager: fileManager)
            }
            itemsByProject = projectItems
            decideLater = queue.sorted { ($0.last_observed ?? "") > ($1.last_observed ?? "") }
            activity = ActivitySummary.make(events: activityEvents, journal: journal)
            latestTraceChangeAtByProject = latestChanges
            sessionsByProject = sessions
        } catch {
            loadError = error.localizedDescription
            projects = []
            itemsByProject = [:]
            decideLater = []
            activity = ActivitySummary.make(events: [], journal: journal)
            latestTraceChangeAtByProject = [:]
            sessionsByProject = [:]
        }
    }

    func latestSession(for projectId: String) -> SessionRecord? {
        sessionsByProject[projectId]?.first
    }

    /// Re-read the full local corpus; never use last-open timestamps to skip older records.
    func refreshAutomatically() async {
        guard !isRefreshing else { return }
        isRefreshing = true
        refreshStatusTotalsIfNeeded()
        let revision = refreshRevision
        defer { isRefreshing = false }
        loadError = nil
        journal = database.loadJournal()
        runHistory = database.loadRunHistory()
        do {
            journal = try database.checkedJournal()
        } catch {
            loadError = "Local settings or recovery journal could not be read: \(error.localizedDescription)"
            return
        }
        do {
            let source = indexURL
            let index = try await Task.detached(priority: .utility) {
                try MarkdownStore.parseIndex(at: source)
            }.value
            guard revision == refreshRevision, !Task.isCancelled else { return }
            let refreshedProjects = index.projects.filter { row in
                guard !(row.opt_out ?? false), !row.isThrowawayClone else { return false }
                let root = projectRoot(for: row)
                let isRepo = fileManager.fileExists(atPath: URL(fileURLWithPath: root).appendingPathComponent(".git").path)
                let containsIndexedChild = index.projects.contains { other in
                    other.id != row.id && projectRoot(for: other).hasPrefix(root + "/")
                }
                return isRepo || !containsIndexedChild
            }.map { row in
                var copy = row
                copy.mode = ProjectMode.read(projectRoot: projectRoot(for: row), fileManager: fileManager).rawValue
                return copy
            }
            var queue: [DecideLaterItem] = []
            var projectItems: [String: [ItemInstruction]] = [:]
            var activityEvents: [MemoryEvent] = []
            var latestChanges: [String: Date] = [:]
            var sessions: [String: [SessionRecord]] = [:]
            for project in refreshedProjects {
                let (events, projectQueue) = await Task.detached(priority: .utility) { [self] in
                    (loadMemory(for: project), loadQueue(for: project))
                }.value
                guard revision == refreshRevision, !Task.isCancelled else { return }
                if let latest = latestTraceChange(events: events, projectId: project.id) {
                    latestChanges[project.id] = latest
                }
                projectItems[project.id] = ItemInstruction.current(
                    events: events, projectRoot: projectRoot(for: project)
                )
                activityEvents.append(contentsOf: events.map { event in
                    var event = event
                    if event.project?.id == nil { event.project = .init(id: project.id, consumers: nil) }
                    return event
                })
                queue.append(contentsOf: projectQueue.filter {
                    ["open", "planned", "deferred"].contains($0.status ?? "")
                })
                sessions[project.id] = SessionStore.load(projectRoot: projectRoot(for: project), fileManager: fileManager)
            }
            projects = refreshedProjects
            itemsByProject = projectItems
            decideLater = queue.sorted { ($0.last_observed ?? "") > ($1.last_observed ?? "") }
            activity = ActivitySummary.make(events: activityEvents, journal: journal)
            latestTraceChangeAtByProject = latestChanges
            sessionsByProject = sessions
        } catch {
            guard revision == refreshRevision, !Task.isCancelled else { return }
            loadError = error.localizedDescription
            projects = []
            itemsByProject = [:]
            decideLater = []
            activity = ActivitySummary.make(events: [], journal: journal)
            latestTraceChangeAtByProject = [:]
            sessionsByProject = [:]
        }
    }

    private func refreshStatusTotalsIfNeeded() {
        guard !isLoadingStatusTotals,
              lastStatusTotalsRefreshAt.map({ Date().timeIntervalSince($0) >= 60 }) ?? true else { return }
        isLoadingStatusTotals = true
        Task { [weak self] in
            let refreshed = await Task.detached(priority: .utility) {
                TraceStatusTotals.readFromCLI()
            }.value
            guard let self else { return }
            self.statusTotals = refreshed
            self.lastStatusTotalsRefreshAt = Date()
            self.isLoadingStatusTotals = false
        }
    }

    func markSetupComplete() {
        hasCompletedSetup = true
        UserDefaults.standard.set(true, forKey: "trace.hasCompletedSetup")
        skillsOptIn.save()
        try? database.saveSettings(settings)
        refresh()
    }

    func recordRun(_ entry: RunHistoryEntry) {
        try? database.appendRunHistory(entry)
        runHistory = database.loadRunHistory()
    }

    /// Runs that touched this project (newest first).
    func runs(for projectId: String) -> [RunHistoryEntry] {
        runHistory.filter { $0.projectIds.contains(projectId) }
    }

    /// Add a selected root after setup and seed it into the project index.
    func addSelectedRoot(_ root: String) {
        let normalized = URL(fileURLWithPath: root, isDirectory: true).path
        guard !settings.selectedRoots.contains(normalized) else {
            seedProjectsFromSelectedRoots()
            return
        }
        settings.selectedRoots.append(normalized)
        try? database.saveSettings(settings)
        seedProjectsFromSelectedRoots()
    }

    /// Remove a selected root from settings and the project index (Setup/Settings).
    func removeSelectedRoot(_ root: String) {
        settings.selectedRoots.removeAll { $0 == root }
        settings.optedOutProjects.removeAll { $0 == root }
        try? database.saveSettings(settings)
        let remaining = projects.filter { project in
            let roots = project.roots ?? [projectRoot(for: project)]
            return !roots.contains(root)
        }
        try? MarkdownStore.writeIndex(
            ProjectIndexFile(schema_version: 1, projects: remaining),
            at: indexURL
        )
        refresh()
    }

    /// Completely removes a project from tracking (Unconfigure from Home).
    func removeProject(_ project: ProjectIndexRow) {
        let root = projectRoot(for: project)
        settings.selectedRoots.removeAll { $0 == root || root == $0 + "/" || $0 == root + "/" }
        try? database.saveSettings(settings)
        let remaining = projects.filter { $0.id != project.id }
        try? MarkdownStore.writeIndex(
            ProjectIndexFile(schema_version: 1, projects: remaining),
            at: indexURL
        )
        refresh()
    }

    /// Persist a discovery dismiss / project opt-out so it survives relaunch (ADR-0038).
    @discardableResult
    func setOptedOut(_ path: String, optedOut: Bool) -> String {
        let normalized = ProjectDiscovery.canonicalPath(path)
        settings.optedOutProjects = settings.optedOutProjects
            .map(ProjectDiscovery.canonicalPath)
        if optedOut {
            if !settings.optedOutProjects.contains(where: { $0.compare(normalized, options: [.caseInsensitive, .literal]) == .orderedSame }) {
                settings.optedOutProjects.append(normalized)
            }
        } else {
            settings.optedOutProjects.removeAll {
                ProjectDiscovery.canonicalPath($0).compare(normalized, options: [.caseInsensitive, .literal]) == .orderedSame
            }
        }
        try? database.saveSettings(settings)
        return normalized
    }

    /// Setup bootstrap: write selected roots into `~/.trace/index.md` so Home/Run have projects
    /// before skills have a chance to upsert. Skills remain the ongoing index writers.
    func seedProjectsFromSelectedRoots() {
        let roots = settings.selectedRoots
        guard !roots.isEmpty else {
            refresh()
            return
        }
        var byId: [String: ProjectIndexRow] = Dictionary(
            uniqueKeysWithValues: projects.map { ($0.id, $0) }
        )
        let now = ISO8601DateFormatter().string(from: Date())
        for selected in roots {
            let selectedURL = URL(fileURLWithPath: selected, isDirectory: true)
            let children = (try? fileManager.contentsOfDirectory(at: selectedURL, includingPropertiesForKeys: nil)) ?? []
            let nested = children.filter { fileManager.fileExists(atPath: $0.appendingPathComponent(".git").path) }
            let projectRoots = fileManager.fileExists(atPath: selectedURL.appendingPathComponent(".git").path)
                ? [selected] : (nested.isEmpty ? [selected] : nested.map(\.path))
            for root in projectRoots {
            let url = URL(fileURLWithPath: root, isDirectory: true)
            let existing = byId.values.first { $0.roots?.contains(root) == true }
            let digest = SHA256.hash(data: Data(root.utf8)).prefix(4)
                .map { String(format: "%02x", $0) }.joined()
            let id = existing?.id ?? "\(url.lastPathComponent)-\(digest)"
            let memory = url.appendingPathComponent(".trace/memory", isDirectory: true)
            try? fileManager.createDirectory(at: memory, withIntermediateDirectories: true)
            let optOut = settings.optedOutProjects.contains(root)
            let detected = ProjectDiscovery.detectAgents(at: url, fileManager: fileManager)
            let projectAgents = !detected.isEmpty ? detected.map(\.rawValue) : [settings.preferredAgent]
            // Disk `.trace/project-mode.json` is source of truth (index may omit mode).
            let diskMode = ProjectMode.read(projectRoot: root, fileManager: fileManager).rawValue
            byId[id] = ProjectIndexRow(
                id: id,
                display_name: url.lastPathComponent,
                roots: [root],
                memory_log: memory.path,
                memory_dir: memory.path,
                opt_out: optOut,
                updated_at: now,
                agents: existing?.agents ?? projectAgents,
                mode: diskMode
            )
            }
        }
        let file = ProjectIndexFile(schema_version: 1, projects: byId.values.sorted { $0.id < $1.id })
        try? MarkdownStore.writeIndex(file, at: indexURL)
        refresh()
    }

    func updateQueueStatus(id: String, status: String) {
        // Local Keep/Defer: rewrite decide-later.md (product) and decide-later.json together
        for project in projects {
            var items = loadQueue(for: project)
            guard let idx = items.firstIndex(where: { $0.id == id }) else { continue }
            if let projectId = items[idx].project_id, !projectId.isEmpty, projectId != project.id {
                continue
            }
            items[idx].status = status
            let base = queueURL(for: project).deletingLastPathComponent()
            do {
                try MarkdownStore.writeDecideLater(items: items, baseDirectory: base)
            } catch {
                loadError = error.localizedDescription
                return
            }
        }
        refresh()
    }

    /// Create `.trace/memory`, keep Decide-later scaffold, and ignore `.trace/` locally (never commit).
    func ensureProjectTraceFiles(at projectRoot: String) {
        let root = URL(fileURLWithPath: projectRoot, isDirectory: true)
        let trace = root.appendingPathComponent(".trace", isDirectory: true)
        let memory = trace.appendingPathComponent("memory", isDirectory: true)
        try? fileManager.createDirectory(at: memory, withIntermediateDirectories: true)
        let prefsURL = root.appendingPathComponent(ProjectPreferences.relativePath)
        if !fileManager.fileExists(atPath: prefsURL.path) {
            // Migrate legacy mode/suppress files or seed default mode.
            _ = ProjectPreferences.load(projectRoot: projectRoot, fileManager: fileManager)
            if !fileManager.fileExists(atPath: prefsURL.path) {
                try? ProjectMode.write(.standard, projectRoot: projectRoot, fileManager: fileManager)
            }
        }
        let exclude = root.appendingPathComponent(".git/info/exclude")
        if fileManager.fileExists(atPath: exclude.path),
           let text = try? String(contentsOf: exclude, encoding: .utf8),
           !text.split(separator: "\n", omittingEmptySubsequences: false).map(String.init).contains(".trace/") {
            let suffix = text.hasSuffix("\n") || text.isEmpty ? ".trace/\n" : "\n.trace/\n"
            try? (text + suffix).write(to: exclude, atomically: true, encoding: .utf8)
        }
    }

    /// Persist default|record_only for one project and refresh Home binding.
    func setProjectMode(_ mode: ProjectMode, for project: ProjectIndexRow) {
        let root = projectRoot(for: project)
        do {
            try ProjectMode.write(mode, projectRoot: root, fileManager: fileManager)
        } catch {
            loadError = "Could not save project mode: \(error.localizedDescription)"
            return
        }
        if let idx = projects.firstIndex(where: { $0.id == project.id }) {
            projects[idx].mode = mode.rawValue
        }
        // Keep index row in sync when present.
        if var index = try? MarkdownStore.parseIndex(at: indexURL),
           let i = index.projects.firstIndex(where: { $0.id == project.id }) {
            index.projects[i].mode = mode.rawValue
            try? MarkdownStore.writeIndex(index, at: indexURL)
        }
    }

    func hasCoverageReceipt(for project: ProjectIndexRow) -> Bool {
        loadMemory(for: project).contains { event in
            event.event_type == "coverage_receipt" && event.review != nil
        }
    }

    func events(for projectId: String) -> [MemoryEvent] {
        guard let project = projects.first(where: { $0.id == projectId }) else { return [] }
        return loadMemory(for: project)
    }

    nonisolated func projectRoot(for project: ProjectIndexRow) -> String {
        if let root = project.roots?.first, !root.isEmpty { return root }
        let mem = project.memory_log
        return URL(fileURLWithPath: mem).deletingLastPathComponent().deletingLastPathComponent().path
    }

    nonisolated private func memoryURL(for project: ProjectIndexRow) -> URL {
        let path = project.memory_log
        let url = URL(fileURLWithPath: path)
        if path.hasSuffix(".jsonl") {
            return url.deletingLastPathComponent().appendingPathComponent("memory", isDirectory: true)
        }
        return url
    }

    nonisolated private func loadMemory(for project: ProjectIndexRow) -> [MemoryEvent] {
        let fileManager = FileManager.default
        let url = memoryURL(for: project)
        if url.hasDirectoryPath || url.pathExtension.isEmpty || !url.path.contains(".") {
            let dir = fileManager.fileExists(atPath: url.path) ? url : URL(fileURLWithPath: project.memory_log)
            if dir.pathExtension == "jsonl", let text = try? String(contentsOf: dir, encoding: .utf8) {
                return text.split(separator: "\n").compactMap {
                    try? JSONDecoder().decode(MemoryEvent.self, from: Data($0.utf8))
                }
            }
            return MarkdownStore.parseMemoryDir(at: dir.pathExtension == "jsonl"
                ? dir.deletingLastPathComponent().appendingPathComponent("memory")
                : dir)
        }
        if url.pathExtension == "jsonl" {
            guard let text = try? String(contentsOf: url, encoding: .utf8) else { return [] }
            return text.split(separator: "\n").compactMap {
                try? JSONDecoder().decode(MemoryEvent.self, from: Data($0.utf8))
            }
        }
        return MarkdownStore.parseMemoryDir(at: url)
    }

    nonisolated private func queueURL(for project: ProjectIndexRow) -> URL {
        let mem = URL(fileURLWithPath: project.memory_log)
        let base = mem.pathExtension == "jsonl" || mem.pathExtension == "md"
            ? mem.deletingLastPathComponent()
            : mem.deletingLastPathComponent()
        let md = base.appendingPathComponent("decide-later.md")
        if FileManager.default.fileExists(atPath: md.path) { return md }
        return base.appendingPathComponent("decide-later.json")
    }

    nonisolated private func loadQueue(for project: ProjectIndexRow) -> [DecideLaterItem] {
        MarkdownStore.parseDecideLater(at: queueURL(for: project))
    }

    private func latestTraceChange(events: [MemoryEvent], projectId: String) -> Date? {
        let memoryDates = events.compactMap { ActivitySummary.date($0.created?.at) }
        let journalDates = journal
            .filter { $0.projectId == projectId && ($0.outcome == "moved" || $0.restoredAt != nil) }
            .compactMap { ActivitySummary.date($0.restoredAt ?? $0.at) }
        return (memoryDates + journalDates).max()
    }
}

struct TraceStatusTotals: Decodable {
    let backToBaseline: Int
    let sessions: Int
    let processesStopped: Int
    let diskReclaimed: Int
    let avgTraceTokens: Double

    private enum CodingKeys: String, CodingKey {
        case backToBaseline = "back_to_baseline"
        case sessions
        case processesStopped = "processes_stopped"
        case diskReclaimed = "disk_reclaimed"
        case avgTraceTokens = "avg_trace_tokens"
    }

    private struct StatusResponse: Decodable {
        let contract: String
        let contract_version: String
        let totals: TraceStatusTotals
    }

    static func readFromCLI() -> TraceStatusTotals? {
        guard let executable = AgentPath.resolve("tracectl") else { return nil }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: executable)
        process.arguments = ["status", "--json"]
        process.environment = AgentPath.processEnvironment()
        let output = Pipe()
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        do {
            try process.run()
            let data = output.fileHandleForReading.readDataToEndOfFile()
            process.waitUntilExit()
            guard process.terminationStatus == 0 else { return nil }
            let response = try JSONDecoder().decode(StatusResponse.self, from: data)
            guard response.contract == "trace.cli/status",
                  response.contract_version.split(separator: ".").first == "1" else { return nil }
            return response.totals
        } catch {
            return nil
        }
    }
}
