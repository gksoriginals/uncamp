import Foundation
import Combine

/// Decodes the CLI status contract and keeps app-owned presentation state.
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
    @Published private(set) var eventsByProject: [String: [MemoryEvent]] = [:]
    @Published private(set) var latestTraceChangeAtByProject: [String: Date] = [:]
    @Published private(set) var sessionsByProject: [String: [SessionRecord]] = [:]
    @Published private(set) var statusTotals: TraceStatusTotals?
    @Published private(set) var isRefreshing = false

    let database: AppDatabase

    init(database: AppDatabase = .shared) {
        self.database = database
        hasCompletedSetup = UserDefaults.standard.bool(forKey: "trace.hasCompletedSetup")
        skillsOptIn = SkillsOptIn.load()
        settings = database.loadSettings()
        journal = database.loadJournal()
        runHistory = database.loadRunHistory()
        loadAppPreferences()
    }

    func refresh(reloadSettings: Bool = true) {
        loadError = nil
        journal = database.loadJournal()
        runHistory = database.loadRunHistory()
        if reloadSettings { settings = database.loadSettings(); loadAppPreferences() }
        do {
            let response = try TraceCLIClient().status()
            let decoder = JSONDecoder()
            let status = try decoder.decode(TraceStatusResponse.self, from: response.data)
            projects = status.projects.filter { !$0.isThrowawayClone && $0.opt_out != true }
            statusTotals = status.totals

            let projectByRoot = Dictionary(uniqueKeysWithValues: projects.map { (projectRoot(for: $0), $0) })
            var projectedEvents: [String: [MemoryEvent]] = [:]
            for document in status.events {
                guard let root = document.trace_project_root,
                      let project = projectByRoot[root] else { continue }
                projectedEvents[project.id, default: []].append(document.event)
            }
            eventsByProject = projectedEvents

            var projectedItems: [String: [ItemInstruction]] = [:]
            for row in status.items {
                guard let project = projectByRoot[row.project] else { continue }
                let path = row.path
                projectedItems[project.id, default: []].append(ItemInstruction(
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
            itemsByProject = projectedItems
            decideLater = status.decide_later
            var sessionRows: [SessionRecord] = []
            for project in projects {
                let root = projectRoot(for: project)
                if let scoped = try? TraceCLIClient().status(project: root),
                   let payload = try? decoder.decode(TraceStatusResponse.self, from: scoped.data) {
                    sessionRows.append(contentsOf: payload.sessions.map(\.session))
                } else {
                    sessionRows.append(contentsOf: status.sessions.filter { $0.project == root }.map(\.session))
                }
            }
            let groupedSessions = Dictionary(grouping: sessionRows, by: { $0.project_root ?? "" })
            sessionsByProject = Dictionary(uniqueKeysWithValues: projects.compactMap { project in
                guard let sessions = groupedSessions[projectRoot(for: project)] else { return nil }
                return (project.id, sessions.sorted { ($0.started_at ?? "") > ($1.started_at ?? "") })
            })
            latestTraceChangeAtByProject = Dictionary(uniqueKeysWithValues: projects.compactMap { project in
                guard let latest = status.activity
                    .filter({ $0.project == projectRoot(for: project) })
                    .compactMap({ ActivitySummary.date($0.at) }).max() else { return nil }
                return (project.id, latest)
            })
            activity = ActivitySummary.make(events: status.events.map(\.event), journal: journal)
        } catch {
            loadError = error.localizedDescription
            projects = []; eventsByProject = [:]; itemsByProject = [:]; decideLater = []
            activity = ActivitySummary.make(events: [], journal: journal)
            latestTraceChangeAtByProject = [:]; sessionsByProject = [:]; statusTotals = nil
        }
    }

    private func loadAppPreferences() {
        guard let response = try? TraceCLIClient().runJSON(["prefs", "app-get", "--json"]),
              let values = response.object["preferences"] as? [String: Any] else { return }
        settings.selectedRoots = values["project_roots"] as? [String] ?? settings.selectedRoots
        settings.optedOutProjects = values["opted_out_projects"] as? [String] ?? settings.optedOutProjects
        settings.preferredAgent = values["preferred_agent"] as? String ?? settings.preferredAgent
        settings.enabledAgents = values["enabled_agents"] as? [String] ?? settings.enabledAgents
        settings.neverTouch = values["never_touch"] as? [String] ?? settings.neverTouch
        settings.backgroundReviewEnabled = values["background_review_enabled"] as? Bool ?? settings.backgroundReviewEnabled
        if let skills = values["skills_by_agent"] as? [String: [String]] {
            skillsOptIn = SkillsOptIn(agents: skills.mapValues { names in
                AgentSkillsOptIn(hygienicSetup: names.contains("hygienic-setup"),
                                 sessionEnd: names.contains("session-end-cleanup"),
                                 memoryWriter: names.contains("memory-writer"))
            })
        }
    }

    func latestSession(for projectId: String) -> SessionRecord? { sessionsByProject[projectId]?.first }

    func refreshAutomatically() async {
        guard !isRefreshing else { return }
        isRefreshing = true
        defer { isRefreshing = false }
        refresh()
        await Task.yield()
    }

    func markSetupComplete() {
        hasCompletedSetup = true
        UserDefaults.standard.set(true, forKey: "trace.hasCompletedSetup")
        refresh()
    }

    func recordRun(_ entry: RunHistoryEntry) {
        try? database.appendRunHistory(entry)
        runHistory = database.loadRunHistory()
    }

    func runs(for projectId: String) -> [RunHistoryEntry] { runHistory.filter { $0.projectIds.contains(projectId) } }

    func hasCoverageReceipt(for project: ProjectIndexRow) -> Bool {
        eventsByProject[project.id, default: []].contains { $0.event_type == "coverage_receipt" && $0.review != nil }
    }

    func events(for projectId: String) -> [MemoryEvent] { eventsByProject[projectId] ?? [] }

    nonisolated func projectRoot(for project: ProjectIndexRow) -> String {
        if let root = project.roots?.first, !root.isEmpty { return root }
        let memory = project.memory_log
        return URL(fileURLWithPath: memory).deletingLastPathComponent().deletingLastPathComponent().path
    }
}

private struct TraceStatusResponse: Decodable {
    let contract: String
    let contract_version: String
    let projects: [ProjectIndexRow]
    let items: [StatusItem]
    let decide_later: [DecideLaterItem]
    let activity: [StatusActivity]
    let events: [StatusEvent]
    let sessions: [StatusSession]
    let totals: TraceStatusTotals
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
    let at: String?
    let project: String?
}

private struct StatusSession: Decodable {
    let project: String
    let session: SessionRecord

    private enum CodingKeys: String, CodingKey {
        case project, session_id, host, started_at, health, back_to_baseline
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        if var detailed = try? SessionRecord(from: decoder) {
            project = try container.decodeIfPresent(String.self, forKey: .project) ?? detailed.project_root ?? ""
            detailed.project_root = project
            if detailed.agent == nil { detailed.agent = try container.decodeIfPresent(String.self, forKey: .host) }
            session = detailed
            return
        }
        project = try container.decode(String.self, forKey: .project)
        let passed = try container.decodeIfPresent(Bool.self, forKey: .back_to_baseline) ?? false
        let label = try container.decodeIfPresent(String.self, forKey: .health) ?? "No score yet"
        session = SessionRecord(
            schema_version: nil,
            session_id: try container.decode(String.self, forKey: .session_id),
            project_id: nil,
            project_root: project,
            agent: try container.decodeIfPresent(String.self, forKey: .host),
            started_at: try container.decodeIfPresent(String.self, forKey: .started_at),
            ended_at: nil,
            health: SessionHealth(score: nil, reliability: nil, reason: nil, passed: passed,
                                  off_count: 0, label: label),
            late_open: nil,
            tokens: nil,
            outside_project: nil,
            dimensions: nil,
            stopped: nil,
            kept: nil
        )
    }
}

private struct StatusEvent: Decodable {
    let event: MemoryEvent
    let trace_project_root: String?

    private enum CodingKeys: String, CodingKey { case trace_project_root }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        event = try MemoryEvent(from: decoder)
        trace_project_root = try container.decodeIfPresent(String.self, forKey: .trace_project_root)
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
}
