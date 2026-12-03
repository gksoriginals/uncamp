import Foundation

/// `tracectl status --json` insights block composed for the design Insights surface.
struct StatusInsightsPayload: Decodable, Equatable {
    struct KPI: Decodable, Equatable {
        let id: String
        let title: String
        let value: String
        let unit: String
        let detail: String
        let bytes: Int?
        let itemCount: Int?

        private enum CodingKeys: String, CodingKey {
            case id, title, value, unit, detail, bytes
            case itemCount = "item_count"
        }
    }

    struct Baseline: Decodable, Equatable {
        let restored: Int
        let completed: Int
        let percent: Int
        let healthy: Bool
        let subtitle: String
    }

    struct Agent: Decodable, Equatable, Identifiable {
        let host: String
        let title: String
        let sessions: Int
        let trashedBytes: Int
        let meta: String
        var id: String { host }

        private enum CodingKeys: String, CodingKey {
            case host, title, sessions, meta
            case trashedBytes = "trashed_bytes"
        }
    }

    struct SessionOutcome: Decodable, Equatable, Identifiable {
        let sessionId: String
        let project: String
        let projectId: String?
        let projectRoot: String?
        let host: String
        let hostTitle: String
        let outcome: String
        let outcomeLabel: String
        let impact: String
        let trashedBytes: Int?
        let stoppedCount: Int?
        let endedAt: String?
        let startedAt: String?

        var id: String { "\(projectRoot ?? project)-\(sessionId)" }

        private enum CodingKeys: String, CodingKey {
            case project, host, impact
            case sessionId = "session_id"
            case projectId = "project_id"
            case projectRoot = "project_root"
            case hostTitle = "host_title"
            case outcome
            case outcomeLabel = "outcome_label"
            case trashedBytes = "trashed_bytes"
            case stoppedCount = "stopped_count"
            case endedAt = "ended_at"
            case startedAt = "started_at"
        }
    }

    let kpis: [KPI]
    let baseline: Baseline?
    let agents: [Agent]
    let recentOutcomes: [SessionOutcome]
    let sessionOutcomes: [SessionOutcome]?
    let counts: [String: Int]?
    let generatedAt: String?

    private enum CodingKeys: String, CodingKey {
        case kpis, baseline, agents, counts
        case recentOutcomes = "recent_outcomes"
        case sessionOutcomes = "session_outcomes"
        case generatedAt = "generated_at"
    }
}

/// Design Insights surface: KPI strip, baseline ring, agent breakdown, recent outcomes.
struct InsightsSnapshot: Equatable {
    struct KPI: Identifiable, Equatable {
        let id: String
        let title: String
        let value: String
        let unit: String
        let detail: String
        let symbol: String
        let accessibility: String
    }

    struct BaselineHealth: Equatable {
        let restoredCount: Int
        let completedCount: Int
        let percent: Int
        var isHealthy: Bool { percent >= 90 }
        var subtitle: String {
            "\(restoredCount) of \(completedCount) sessions returned cleanly"
        }
    }

    struct AgentBreakdown: Identifiable, Equatable {
        let id: String
        let title: String
        let kind: AgentKind?
        let sessionCount: Int
        let trashedBytes: Int
        var meta: String {
            let sessions = "\(sessionCount) \(sessionCount == 1 ? "session" : "sessions")"
            let bytes = ByteCountFormatter.string(fromByteCount: Int64(trashedBytes), countStyle: .file)
            return "\(sessions) · \(bytes)"
        }
    }

    enum Outcome: String, Equatable {
        case restored = "Restored"
        case review = "Review"
    }

    struct SessionOutcome: Identifiable, Equatable {
        let id: String
        let projectName: String
        let agentKey: String
        let agentTitle: String
        let outcome: Outcome
        let impact: String
        let date: Date
        let whenLabel: String
    }

    let kpis: [KPI]
    let baseline: BaselineHealth?
    let agents: [AgentBreakdown]
    let recent: [SessionOutcome]
    let hasSessions: Bool

    var isEmpty: Bool { kpis.isEmpty && recent.isEmpty && baseline == nil && agents.isEmpty }

    /// Design always shows these four KPI slots, filling missing gains with zeros.
    var displayKPIs: [KPI] {
        let order = ["baseline", "conditions", "workloads", "trash"]
        return order.map { id in
            kpis.first(where: { $0.id == id }) ?? Self.placeholderKPI(id: id)
        }
    }

    var displayBaseline: BaselineHealth {
        baseline ?? BaselineHealth(restoredCount: 0, completedCount: 0, percent: 0)
    }

    private static func placeholderKPI(id: String) -> KPI {
        switch id {
        case "baseline":
            return KPI(
                id: id, title: "Back to Baseline", value: "0", unit: "sessions",
                detail: "No reliable returns yet", symbol: "shield.checkered",
                accessibility: "Reliable completed sessions that returned to baseline"
            )
        case "conditions":
            return KPI(
                id: id, title: "Conditions in Range", value: "0", unit: "readings",
                detail: "CPU · Mem · Disk · Proc", symbol: "waveform.path.ecg",
                accessibility: "Reliable condition readings within tolerance"
            )
        case "workloads":
            return KPI(
                id: id, title: "Workloads Stopped", value: "0", unit: "processes",
                detail: "Verified during project work", symbol: "stop.circle.fill",
                accessibility: "Session-owned workloads stopped at session end"
            )
        default:
            return KPI(
                id: "trash", title: "Moved to Trash", value: "0 B", unit: "0 items",
                detail: "Trashed after approval", symbol: "trash.fill",
                accessibility: "Known positive bytes moved to Trash after approval. This is not a measurement of free space gained"
            )
        }
    }

    init(
        kpis: [KPI],
        baseline: BaselineHealth?,
        agents: [AgentBreakdown],
        recent: [SessionOutcome],
        hasSessions: Bool
    ) {
        self.kpis = kpis
        self.baseline = baseline
        self.agents = agents
        self.recent = recent
        self.hasSessions = hasSessions
    }

    /// Map the CLI-composed Insights payload into the app presentation model.
    init(status: StatusInsightsPayload) {
        kpis = status.kpis.map { row in
            KPI(
                id: row.id,
                title: row.title,
                value: row.value,
                unit: row.unit,
                detail: row.detail,
                symbol: Self.symbol(for: row.id),
                accessibility: Self.accessibility(for: row.id, detail: row.detail)
            )
        }
        if let baseline = status.baseline {
            self.baseline = BaselineHealth(
                restoredCount: baseline.restored,
                completedCount: baseline.completed,
                percent: baseline.percent
            )
        } else {
            baseline = nil
        }
        agents = status.agents.map { row in
            AgentBreakdown(
                id: row.host,
                title: row.title,
                kind: AgentKind(rawValue: row.host),
                sessionCount: row.sessions,
                trashedBytes: row.trashedBytes
            )
        }
        recent = status.recentOutcomes.map { row in
            let date = ActivitySummary.date(row.endedAt ?? row.startedAt) ?? .distantPast
            return SessionOutcome(
                id: row.id,
                projectName: row.project,
                agentKey: row.host,
                agentTitle: row.hostTitle,
                outcome: row.outcome == "restored" ? .restored : .review,
                impact: row.impact,
                date: date,
                whenLabel: InsightsComposer.relativeWhen(date)
            )
        }
        hasSessions = (status.counts?["sessions_completed"] ?? status.sessionOutcomes?.count ?? recent.count) > 0
            || baseline != nil
            || !kpis.isEmpty
    }

    private static func symbol(for id: String) -> String {
        switch id {
        case "baseline": return "shield.checkered"
        case "conditions": return "waveform.path.ecg"
        case "workloads": return "stop.circle.fill"
        case "trash": return "trash.fill"
        default: return "chart.bar.fill"
        }
    }

    private static func accessibility(for id: String, detail: String) -> String {
        switch id {
        case "baseline": return "Reliable completed sessions that returned to baseline"
        case "conditions": return "Reliable condition readings within tolerance. \(detail)"
        case "workloads": return "Session-owned workloads stopped at session end"
        case "trash": return "Known positive bytes moved to Trash after approval. This is not a measurement of free space gained"
        default: return detail
        }
    }
}

enum InsightsComposer {
    private static let conditionOrder = ["cpu_percent", "memory_bytes", "disk_bytes", "processes"]

    static func relativeWhen(_ date: Date) -> String {
        let formatter = RelativeDateTimeFormatter()
        formatter.unitsStyle = .abbreviated
        return formatter.localizedString(for: date, relativeTo: .now)
    }

    static func normalizeAgent(_ value: String) -> String {
        let raw = value.trimmingCharacters(in: .whitespacesAndNewlines)
            .lowercased()
            .replacingOccurrences(of: "_", with: "-")
            .replacingOccurrences(of: " ", with: "-")
        switch raw {
        case "claude", "claude-code", "anthropic": return "claude"
        case "codex", "codex-cli", "openai": return "codex"
        case "cursor", "cursor-agent": return "cursor"
        case "antigravity", "agy", "gemini": return "antigravity"
        case "windsurf", "devin": return "windsurf"
        case "copilot", "github-copilot": return "copilot"
        default: return raw.isEmpty ? "unknown" : raw
        }
    }

    static func compose(
        projects: [ProjectIndexRow],
        sessionsByProject: [String: [SessionInsight]],
        activity: ActivitySummary,
        selectedProjectIDs: Set<String>?,
        selectedAgent: String?,
        periodCutoff: Date?,
        recentLimit: Int = 7
    ) -> InsightsSnapshot {
        let projectNames = Dictionary(uniqueKeysWithValues: projects.map { ($0.id, $0.displayName) })
        let sessions = filteredSessions(
            projects: projects,
            sessionsByProject: sessionsByProject,
            selectedProjectIDs: selectedProjectIDs,
            selectedAgent: selectedAgent,
            periodCutoff: periodCutoff
        )
        let completed = sessions.filter(\.ended)
        let restored = completed.filter { $0.reliability == "reliable" && $0.passed == true }
        let trash = filteredTrash(
            activity: activity,
            sessions: sessions,
            selectedProjectIDs: selectedProjectIDs,
            selectedAgent: selectedAgent,
            periodCutoff: periodCutoff
        )
        let trashBySession = Dictionary(grouping: trash, by: \.sessionID)
        let trashBytesByAgent = Dictionary(grouping: trash, by: \.agentKey)
            .mapValues { $0.reduce(0) { $0 + $1.bytes } }

        let kpis = buildKPIs(
            restored: restored,
            completed: completed,
            sessions: sessions,
            trash: trash
        )
        let baseline: InsightsSnapshot.BaselineHealth? = {
            guard !completed.isEmpty else { return nil }
            let percent = Int((Double(restored.count) / Double(completed.count) * 100).rounded())
            return .init(restoredCount: restored.count, completedCount: completed.count, percent: percent)
        }()
        let agents = buildAgents(sessions: sessions, trashBytesByAgent: trashBytesByAgent)
        let recent = buildRecent(
            sessions: sessions.sorted { $0.date > $1.date },
            trashBySession: trashBySession,
            projectNames: projectNames,
            limit: recentLimit
        )

        return InsightsSnapshot(
            kpis: kpis,
            baseline: baseline,
            agents: agents,
            recent: recent,
            hasSessions: !sessions.isEmpty
        )
    }

    // MARK: - Filtering

    private struct SessionRow: Equatable {
        let id: String
        let sessionID: String
        let projectID: String
        let date: Date
        let agent: String
        let passed: Bool?
        let reliability: String?
        let ended: Bool
        let metrics: [SessionInsightMetric]
        let stopped: [String]
    }

    private struct TrashRow: Equatable {
        let id: String
        let sessionID: String
        let projectID: String
        let agentKey: String
        let date: Date
        let bytes: Int
    }

    private static func filteredSessions(
        projects: [ProjectIndexRow],
        sessionsByProject: [String: [SessionInsight]],
        selectedProjectIDs: Set<String>?,
        selectedAgent: String?,
        periodCutoff: Date?
    ) -> [SessionRow] {
        projects.flatMap { project in
            (sessionsByProject[project.id] ?? []).compactMap { value -> SessionRow? in
                guard let date = ActivitySummary.date(value.endedAt ?? value.startedAt) else { return nil }
                let agent = normalizeAgent(value.agent ?? "unknown")
                if let selectedProjectIDs, !selectedProjectIDs.contains(project.id) { return nil }
                if let selectedAgent, normalizeAgent(selectedAgent) != agent { return nil }
                if let periodCutoff, date < periodCutoff { return nil }
                return SessionRow(
                    id: "\(project.id):\(value.id)",
                    sessionID: value.id,
                    projectID: project.id,
                    date: date,
                    agent: agent,
                    passed: value.healthPassed,
                    reliability: value.healthReliability,
                    ended: value.endedAt != nil,
                    metrics: value.metrics,
                    stopped: value.stoppedWork
                )
            }
        }
    }

    private static func filteredTrash(
        activity: ActivitySummary,
        sessions: [SessionRow],
        selectedProjectIDs: Set<String>?,
        selectedAgent: String?,
        periodCutoff: Date?
    ) -> [TrashRow] {
        let sessionsByID = Dictionary(grouping: sessions, by: \.sessionID)
        return activity.items.compactMap { item -> TrashRow? in
            guard item.kind == .cleaned,
                  let sessionID = item.sessionId,
                  let projectID = item.projectId,
                  let bytes = item.bytes, bytes > 0,
                  let date = ActivitySummary.date(item.at)
            else { return nil }
            if let selectedProjectIDs, !selectedProjectIDs.contains(projectID) { return nil }
            if let periodCutoff, date < periodCutoff { return nil }
            let agentKey: String
            if let matched = sessionsByID[sessionID]?.first {
                agentKey = matched.agent
            } else if let agent = item.agent, !agent.isEmpty {
                agentKey = normalizeAgent(agent)
            } else {
                agentKey = "unknown"
            }
            if let selectedAgent, normalizeAgent(selectedAgent) != agentKey { return nil }
            return TrashRow(
                id: item.id,
                sessionID: sessionID,
                projectID: projectID,
                agentKey: agentKey,
                date: date,
                bytes: bytes
            )
        }
    }

    // MARK: - Sections

    private static func buildKPIs(
        restored: [SessionRow],
        completed: [SessionRow],
        sessions: [SessionRow],
        trash: [TrashRow]
    ) -> [InsightsSnapshot.KPI] {
        var values: [InsightsSnapshot.KPI] = []

        if !restored.isEmpty {
            let passRate = completed.isEmpty
                ? 100
                : Int((Double(restored.count) / Double(completed.count) * 100).rounded())
            values.append(.init(
                id: "baseline",
                title: "Back to Baseline",
                value: restored.count.formatted(),
                unit: quantity(restored.count, "session"),
                detail: "\(passRate)% pass rate",
                symbol: "shield.checkered",
                accessibility: "Reliable completed sessions that returned to baseline"
            ))
        }

        let conditionCounts = conditionOrder.compactMap { id -> (id: String, title: String, count: Int)? in
            let count = completed.reduce(0) { total, session in
                guard let reading = session.metrics.first(where: { $0.id == id }),
                      (reading.reliability ?? session.reliability) == "reliable",
                      !reading.off else { return total }
                return total + 1
            }
            return count > 0 ? (id, conditionTitle(id), count) : nil
        }
        if !conditionCounts.isEmpty {
            let total = conditionCounts.reduce(0) { $0 + $1.count }
            let detail = conditionCounts.map(\.title).joined(separator: " · ")
            values.append(.init(
                id: "conditions",
                title: "Conditions in Range",
                value: total.formatted(),
                unit: quantity(total, "reading"),
                detail: detail,
                symbol: "waveform.path.ecg",
                accessibility: "Reliable condition readings within tolerance. \(detail)"
            ))
        }

        let stoppedTotal = completed.reduce(0) { $0 + $1.stopped.count }
        if stoppedTotal > 0 {
            values.append(.init(
                id: "workloads",
                title: "Workloads Stopped",
                value: stoppedTotal.formatted(),
                unit: quantity(stoppedTotal, "process"),
                detail: "Verified during project work",
                symbol: "stop.circle.fill",
                accessibility: "Session-owned workloads stopped at session end"
            ))
        }

        if !trash.isEmpty {
            let bytes = trash.reduce(0) { $0 + $1.bytes }
            let byteLabel = ByteCountFormatter.string(fromByteCount: Int64(bytes), countStyle: .file)
            values.append(.init(
                id: "trash",
                title: "Moved to Trash",
                value: byteLabel,
                unit: "\(trash.count.formatted()) \(quantity(trash.count, "item"))",
                detail: "Trashed after approval",
                symbol: "trash.fill",
                accessibility: "Known positive bytes moved to Trash after approval. This is not a measurement of free space gained"
            ))
        }

        _ = sessions
        return values
    }

    private static func buildAgents(
        sessions: [SessionRow],
        trashBytesByAgent: [String: Int]
    ) -> [InsightsSnapshot.AgentBreakdown] {
        let ended = sessions.filter(\.ended)
        let grouped = Dictionary(grouping: ended, by: \.agent)
        return grouped.keys.sorted().compactMap { key in
            guard key != "unknown", let rows = grouped[key], !rows.isEmpty else { return nil }
            let kind = AgentKind(rawValue: key)
            return InsightsSnapshot.AgentBreakdown(
                id: key,
                title: kind?.title ?? key.capitalized,
                kind: kind,
                sessionCount: rows.count,
                trashedBytes: trashBytesByAgent[key] ?? 0
            )
        }
        .sorted { lhs, rhs in
            if lhs.sessionCount != rhs.sessionCount { return lhs.sessionCount > rhs.sessionCount }
            return lhs.title < rhs.title
        }
    }

    private static func buildRecent(
        sessions: [SessionRow],
        trashBySession: [String: [TrashRow]],
        projectNames: [String: String],
        limit: Int
    ) -> [InsightsSnapshot.SessionOutcome] {
        sessions.filter(\.ended).prefix(limit).map { session in
            let kind = AgentKind(rawValue: session.agent)
            let outcome: InsightsSnapshot.Outcome =
                (session.reliability == "reliable" && session.passed == true) ? .restored : .review
            let trashBytes = (trashBySession[session.sessionID] ?? []).reduce(0) { $0 + $1.bytes }
            return InsightsSnapshot.SessionOutcome(
                id: session.id,
                projectName: projectTitle(session.projectID, names: projectNames),
                agentKey: session.agent,
                agentTitle: kind?.title ?? session.agent.capitalized,
                outcome: outcome,
                impact: impactLabel(trashBytes: trashBytes, stopped: session.stopped),
                date: session.date,
                whenLabel: relativeWhen(session.date)
            )
        }
    }

    // MARK: - Labels

    private static func impactLabel(trashBytes: Int, stopped: [String]) -> String {
        if trashBytes > 0 {
            return ByteCountFormatter.string(fromByteCount: Int64(trashBytes), countStyle: .file)
        }
        guard !stopped.isEmpty else { return "—" }
        if stopped.count == 1, let only = stopped.first {
            let lower = only.lowercased()
            if lower.contains("worktree") { return "1 worktree" }
            if lower.contains("server") || lower.contains("dev-server") || lower.contains("devserver") {
                return "1 server"
            }
        }
        return "\(stopped.count) \(stopped.count == 1 ? "proc" : "procs")"
    }

    private static func conditionTitle(_ id: String) -> String {
        switch id {
        case "processes": return "Proc"
        case "memory_bytes": return "Mem"
        case "cpu_percent": return "CPU"
        case "disk_bytes": return "Disk"
        default: return id.replacingOccurrences(of: "_", with: " ").capitalized
        }
    }

    private static func quantity(_ count: Int, _ singular: String) -> String {
        count == 1 ? singular : "\(singular)s"
    }

    private static func projectTitle(_ id: String, names: [String: String]) -> String {
        if let title = names[id] { return title }
        if let range = id.range(of: "-[0-9a-fA-F]{4,16}$", options: .regularExpression) {
            let cleaned = String(id[..<range.lowerBound])
            if !cleaned.isEmpty { return cleaned }
        }
        return id
    }

}
