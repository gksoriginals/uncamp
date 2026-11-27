import Foundation
import Combine

/// Decodes the CLI status contract and keeps app-owned presentation state.
@MainActor
final class TraceStore: ObservableObject {
    @Published var projects: [ProjectIndexRow] = []
    @Published var itemsByProject: [String: [ItemInstruction]] = [:]
    private var itemsByProjectRoot: [String: [ItemInstruction]] = [:]
    @Published var decideLater: [DecideLaterItem] = []
    @Published var activity = ActivitySummary.make(events: [], journal: [])
    @Published var loadError: String?
    @Published var hasCompletedSetup: Bool
    @Published var skillsOptIn: SkillsOptIn
    @Published var settings: AppDatabase.Settings
    @Published var journal: [JournalEntry] = []
    @Published var runHistory: [RunHistoryEntry] = []
    @Published private(set) var sessionsByProject: [String: [SessionInsight]] = [:]
    @Published private(set) var eventsByProject: [String: [MemoryEvent]] = [:]
    @Published private(set) var latestTraceChangeAtByProject: [String: Date] = [:]
    @Published private(set) var statusTotals: TraceStatusTotals?
    @Published private(set) var insights: InsightsSnapshot?
    private var categoriesByProject: [String: [String: ItemCategory]] = [:]
    private(set) var isRefreshing = false
    private var lastRefreshAt: Date?
    private var hasLoadedPreferences = false

    let database: AppDatabase
    let cliClient: TraceCLIClient

    init(database: AppDatabase = .shared, cliClient: TraceCLIClient = TraceCLIClient()) {
        self.database = database
        self.cliClient = cliClient
        hasCompletedSetup = UserDefaults.standard.bool(forKey: "trace.hasCompletedSetup")
        skillsOptIn = SkillsOptIn.load()
        settings = database.loadSettings()
        journal = database.loadJournal()
        runHistory = database.loadRunHistory()
    }

    func refresh(reloadSettings: Bool = true) async {
        prepareRefresh(reloadSettings: reloadSettings)
        if reloadSettings { await loadAppPreferences() }
        do {
            let response = try await cliClient.status()
            try applyStatus(data: response.data)
            await loadSessionInsights()
            loadError = nil
        } catch {
            applyRefreshError(error)
        }
    }

    private func prepareRefresh(reloadSettings: Bool) {
        let nextJournal = database.loadJournal()
        if journal != nextJournal { journal = nextJournal }
        let nextRunHistory = database.loadRunHistory()
        if runHistory != nextRunHistory { runHistory = nextRunHistory }
        if reloadSettings {
            let nextSettings = database.loadSettings()
            if settings != nextSettings { settings = nextSettings }
        }
    }

    private func applyStatus(data: Data) throws {
        let decoder = JSONDecoder()
        let status: TraceStatusResponse
        do {
            status = try decoder.decode(TraceStatusResponse.self, from: data)
        } catch let error as DecodingError {
            throw TraceStatusPayloadError(error)
        }
        let nextProjects = uniqueProjects(status.projects)
        if projects != nextProjects { projects = nextProjects }
        if statusTotals != status.totals { statusTotals = status.totals }
        let nextInsights = status.insights.map(InsightsSnapshot.init(status:))
        if insights != nextInsights { insights = nextInsights }

        let projectByRoot = Dictionary(uniqueKeysWithValues: nextProjects.map {
            (normalizedProjectRoot(projectRoot(for: $0)), $0)
        })
        categoriesByProject = Dictionary(uniqueKeysWithValues: nextProjects.map { project in
            let categories = CategoryRegistry.load(projectRoot: projectRoot(for: project))
            return (project.id, Dictionary(uniqueKeysWithValues: categories.map { ($0.id, $0) }))
        })

        var projectedEvents: [String: [MemoryEvent]] = [:]
        for entry in status.activity {
            guard let root = entry.project,
                  let project = projectByRoot[normalizedProjectRoot(root)] else { continue }
            projectedEvents[project.id, default: []].append(entry.memoryEvent)
        }
        if eventsByProject != projectedEvents { eventsByProject = projectedEvents }

        var projectedItemsByRoot: [String: [ItemInstruction]] = [:]
        var seenItemRows = Set<String>()
        for row in status.items {
            let root = normalizedProjectRoot(row.project)
            guard projectByRoot[root] != nil else { continue }
            let identity = "\(root)\u{0}\(row.id)\u{0}\(row.path)"
            guard seenItemRows.insert(identity).inserted else { continue }
            let path = row.path
            projectedItemsByRoot[root, default: []].append(ItemInstruction(
                id: row.id,
                name: row.name,
                action: row.action,
                path: path,
                event: row.event,
                isLegacy: row.legacy,
                categoryId: row.kind,
                isKindScoped: path.hasPrefix("category:"),
                memberPaths: row.member_paths ?? [],
                anchor: row.anchor
            ))
        }
        itemsByProjectRoot = projectedItemsByRoot
        let nextItemsByProject = Dictionary(uniqueKeysWithValues: nextProjects.map { project in
            let root = normalizedProjectRoot(projectRoot(for: project))
            return (project.id, projectedItemsByRoot[root] ?? [])
        })
        if itemsByProject != nextItemsByProject { itemsByProject = nextItemsByProject }
        if decideLater != status.decide_later { decideLater = status.decide_later }

        let projectIDByRoot = Dictionary(uniqueKeysWithValues: nextProjects.map {
            (normalizedProjectRoot(projectRoot(for: $0)), $0.id)
        })
        var latestByProject: [String: Date] = [:]
        for entry in status.activity {
            guard let root = entry.project.map(normalizedProjectRoot),
                  let projectID = projectIDByRoot[root],
                  let date = ActivitySummary.date(entry.at),
                  date > (latestByProject[projectID] ?? .distantPast) else { continue }
            latestByProject[projectID] = date
        }
        if latestTraceChangeAtByProject != latestByProject {
            latestTraceChangeAtByProject = latestByProject
        }
        let nextActivity = ActivitySummary.make(events: status.activity.map(\.memoryEvent), journal: journal)
        if activity != nextActivity { activity = nextActivity }
    }

    private func loadSessionInsights() async {
        let roots = projects.map { ($0.id, projectRoot(for: $0)) }
        let loaded = await Task.detached(priority: .utility) {
            roots.map { projectID, root in
                (projectID, SessionStore.loadInsights(projectRoot: root))
            }
        }.value
        let next = Dictionary(uniqueKeysWithValues: loaded)
        if sessionsByProject != next { sessionsByProject = next }
    }

    private func applyRefreshError(_ error: Error) {
        let hasLastGoodData = !projects.isEmpty || insights != nil || !eventsByProject.isEmpty
        loadError = hasLastGoodData
            ? "Showing the last loaded data. \(error.localizedDescription)"
            : error.localizedDescription
    }

    func uniqueProjects(_ candidates: [ProjectIndexRow]) -> [ProjectIndexRow] {
        var seenProjectIDs = Set<String>()
        var seenProjectRoots = Set<String>()
        return candidates.filter { project in
            guard !project.isThrowawayClone, project.opt_out != true else { return false }
            let root = projectRoot(for: project)
            let normalizedRoot = normalizedProjectRoot(root)
            return seenProjectIDs.insert(project.id).inserted
                && seenProjectRoots.insert(normalizedRoot).inserted
        }
    }

    func category(id: String, for project: ProjectIndexRow) -> ItemCategory {
        categoriesByProject[project.id]?[id] ?? CategoryRegistry.defaultCategory(id: id)
    }

    func items(for project: ProjectIndexRow) -> [ItemInstruction] {
        itemsByProject[project.id] ?? itemsByProjectRoot[normalizedProjectRoot(projectRoot(for: project))] ?? []
    }

    private func normalizedProjectRoot(_ root: String) -> String {
        URL(fileURLWithPath: root).standardizedFileURL.path
    }

    private func loadAppPreferences() async {
        guard let response = try? await cliClient.runJSON(["prefs", "app-get", "--json"]) else { return }
        applyAppPreferences(data: response.data)
    }

    private func applyAppPreferences(data: Data) {
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let values = object["preferences"] as? [String: Any] else { return }
        var nextSettings = settings
        nextSettings.selectedRoots = values["project_roots"] as? [String] ?? nextSettings.selectedRoots
        nextSettings.optedOutProjects = values["opted_out_projects"] as? [String] ?? nextSettings.optedOutProjects
        nextSettings.preferredAgent = values["preferred_agent"] as? String ?? nextSettings.preferredAgent
        nextSettings.enabledAgents = values["enabled_agents"] as? [String] ?? nextSettings.enabledAgents
        nextSettings.neverTouch = values["never_touch"] as? [String] ?? nextSettings.neverTouch
        var nextSkillsOptIn = skillsOptIn
        if let skills = values["skills_by_agent"] as? [String: [String]] {
            nextSkillsOptIn = SkillsOptIn(agents: skills.mapValues { names in
                AgentSkillsOptIn(hygienicSetup: names.contains("trace-hygienic-setup") || names.contains("hygienic-setup"),
                                 sessionEnd: names.contains("trace-session-end") || names.contains("session-end-cleanup"),
                                 memoryWriter: names.contains("trace-memory-writer") || names.contains("memory-writer"))
            })
        }
        if settings != nextSettings { settings = nextSettings }
        if skillsOptIn != nextSkillsOptIn { skillsOptIn = nextSkillsOptIn }
    }

    func refreshAutomaticallyIfStale(minInterval: TimeInterval) async {
        if let lastRefreshAt, Date().timeIntervalSince(lastRefreshAt) < minInterval {
            return
        }
        await refreshAutomatically(isBackgroundTick: true)
    }

    func refreshAutomatically(isBackgroundTick: Bool = false) async {
        guard !isRefreshing else { return }
        isRefreshing = true
        defer {
            isRefreshing = false
            lastRefreshAt = Date()
        }
        await prepareRefreshAsync(reloadSettings: true)
        if !isBackgroundTick || !hasLoadedPreferences {
            await loadAppPreferences()
            hasLoadedPreferences = true
        }
        do {
            let response = try await cliClient.status()
            try applyStatus(data: response.data)
            if !isBackgroundTick || sessionsByProject.isEmpty {
                await loadSessionInsights()
            }
            loadError = nil
        } catch {
            applyRefreshError(error)
        }
    }

    private func prepareRefreshAsync(reloadSettings: Bool) async {
        let db = database
        let loaded = await Task.detached(priority: .utility) {
            (
                db.loadJournal(),
                db.loadRunHistory(),
                reloadSettings ? db.loadSettings() : nil
            )
        }.value
        if journal != loaded.0 { journal = loaded.0 }
        if runHistory != loaded.1 { runHistory = loaded.1 }
        if let nextSettings = loaded.2, settings != nextSettings { settings = nextSettings }
    }

    func markSetupComplete() async {
        hasCompletedSetup = true
        UserDefaults.standard.set(true, forKey: "trace.hasCompletedSetup")
        await refresh()
    }

    func events(for projectId: String) -> [MemoryEvent] { eventsByProject[projectId] ?? [] }

    nonisolated func projectRoot(for project: ProjectIndexRow) -> String {
        if let root = project.roots?.first, !root.isEmpty { return root }
        let memory = project.memory_log
        return URL(fileURLWithPath: memory).deletingLastPathComponent().deletingLastPathComponent().path
    }
}

private struct TraceStatusPayloadError: LocalizedError {
    let decodingError: DecodingError

    init(_ decodingError: DecodingError) {
        self.decodingError = decodingError
    }

    var errorDescription: String? {
        let path: [any CodingKey]
        let problem: String
        switch decodingError {
        case .keyNotFound(let key, let context):
            path = context.codingPath + [key]
            problem = "is missing"
        case .typeMismatch(_, let context):
            path = context.codingPath
            problem = "has an unexpected value type"
        case .valueNotFound(_, let context):
            path = context.codingPath
            problem = "is missing a required value"
        case .dataCorrupted(let context):
            path = context.codingPath
            problem = "contains invalid data"
        @unknown default:
            return "Trace returned status data the app couldn't read. Try again."
        }

        let location = path.reduce(into: "") { result, key in
            if let index = key.intValue {
                result += "[\(index)]"
            } else {
                if !result.isEmpty { result += "." }
                result += key.stringValue
            }
        }
        let field = location.isEmpty ? "the status response" : "`\(location)`"
        return "Trace returned status data the app couldn't read: \(field) \(problem). Try again; if it persists, update the Trace app and its installer together."
    }
}

private struct TraceStatusResponse: Decodable {
    let contract: String
    let contract_version: String
    let projects: [ProjectIndexRow]
    let items: [StatusItem]
    let decide_later: [DecideLaterItem]
    let activity: [StatusActivity]
    let totals: TraceStatusTotals
    let insights: StatusInsightsPayload?
}

private struct StatusItem: Decodable {
    let id: String
    let name: String
    let action: String
    let path: String
    let legacy: Bool
    let kind: String
    let event: MemoryEvent
    let project: String
    let member_paths: [String]?
    let anchor: String?
}

private struct StatusActivity: Decodable {
    let event_id: String
    let event_type: String?
    let status: String?
    let correction_of: String?
    let claim: String?
    let action: String?
    let why: String?
    let at: String?
    let path: String?
    let project: String?
    let project_id: String?
    let resource_id: StatusResourceID?
    let resource_kind: String?
    let bytes: Int?
    let completeness: String?
    let runtime_identity: MemoryEvent.RuntimeIdentity?
    let cleanup: MemoryEvent.CleanupRef?
    let proposal: MemoryEvent.ProposalRef?
    let review: MemoryEvent.ReviewRef?
    let agent_harness: String?
    let agent_session_id: String?

    var memoryEvent: MemoryEvent {
        MemoryEvent(
            schema_version: nil, event_id: event_id, event_type: event_type, action: action,
            status: status,
            what: MemoryEvent.What(id: resource_id?.value, kind: resource_kind, location: path,
                                   bytes: bytes, completeness: completeness,
                                   runtime_identity: runtime_identity),
            why: why, claim: claim,
            agent: MemoryEvent.AgentRef(harness: agent_harness, session_id: agent_session_id),
            project: MemoryEvent.ProjectRef(id: project_id, consumers: nil),
            created: MemoryEvent.CreatedRef(at: at, source: nil),
            can_go_when: nil, evidence_ids: nil, correction_of: correction_of,
            attribution: nil, cleanup: cleanup, proposal: proposal, review: review,
            resource_observation: nil
        )
    }
}

/// Historical process receipts may serialize a numeric PID as the resource ID.
/// Normalize JSON string and integer identifiers at the app boundary.
private struct StatusResourceID: Decodable {
    let value: String

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if let string = try? container.decode(String.self) {
            value = string
        } else if let integer = try? container.decode(Int64.self) {
            value = String(integer)
        } else {
            throw DecodingError.typeMismatch(
                String.self,
                DecodingError.Context(codingPath: decoder.codingPath,
                                      debugDescription: "Expected a string or integer resource identifier")
            )
        }
    }
}

struct TraceStatusTotals: Decodable, Equatable {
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
}
