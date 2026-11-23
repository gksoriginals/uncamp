import Foundation

struct ProjectIndexRow: Codable, Identifiable, Hashable {
    var id: String
    var display_name: String?
    var roots: [String]?
    var memory_log: String
    var memory_dir: String?
    var opt_out: Bool?
    var updated_at: String?
    var agents: [String]?
    /// default | record_only — mirrored from `.trace/preferences.json` for Home binding.
    var mode: String?
    /// Throwaway clone indexed under /tmp, /private/tmp, or /var/folders.
    var ephemeral: Bool? = nil

    var projectMode: ProjectMode {
        ProjectMode.parse(mode)
    }

    /// Coding agents configured for this specific project by tracectl.
    var detectedAgents: [AgentKind] {
        if let agents, !agents.isEmpty {
            return agents.compactMap(AgentKind.init(rawValue:))
        }
        return []
    }

    /// Clean, human-readable project folder name (stripping internal hashes like `trace-a3f8` to `trace`).
    var displayName: String {
        // 1. If roots is available, resolve to the actual project folder name
        if let roots, let firstRoot = roots.first, !firstRoot.isEmpty {
            let folder = URL(fileURLWithPath: firstRoot).lastPathComponent
            if !folder.isEmpty && folder != "/" {
                return folder
            }
        }
        // 2. If display_name is present and does not end with a hash suffix
        if let display_name, !display_name.isEmpty {
            if let range = display_name.range(of: "-[0-9a-fA-F]{4,16}$", options: .regularExpression) {
                let candidate = String(display_name[..<range.lowerBound])
                if !candidate.isEmpty { return candidate }
            }
            return display_name
        }
        // 3. If id has a hyphen-hex suffix (e.g. "trace-a3f8" or "project-99139ff7")
        if let range = id.range(of: "-[0-9a-fA-F]{4,16}$", options: .regularExpression) {
            let candidate = String(id[..<range.lowerBound])
            if !candidate.isEmpty { return candidate }
        }
        return id
    }

    var isThrowawayClone: Bool {
        if ephemeral == true { return true }
        let paths = roots ?? []
        guard !paths.isEmpty else { return false }
        return paths.allSatisfy(Self.isEphemeralPath)
    }

    static func isEphemeralPath(_ path: String) -> Bool {
        let resolved = URL(fileURLWithPath: path).resolvingSymlinksInPath().path
        if resolved == "/tmp" || resolved.hasPrefix("/tmp/") { return true }
        if resolved == "/private/tmp" || resolved.hasPrefix("/private/tmp/") { return true }
        if resolved.hasPrefix("/var/folders/") || resolved.hasPrefix("/private/var/folders/") { return true }
        return false
    }

    enum CodingKeys: String, CodingKey {
        case id, display_name, roots, memory_log, memory_dir, opt_out, updated_at, agents, mode, ephemeral
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = try c.decode(String.self, forKey: .id)
        display_name = try c.decodeIfPresent(String.self, forKey: .display_name)
        roots = try c.decodeIfPresent([String].self, forKey: .roots)
        memory_dir = try c.decodeIfPresent(String.self, forKey: .memory_dir)
        memory_log = try c.decodeIfPresent(String.self, forKey: .memory_log)
            ?? memory_dir
            ?? ""
        opt_out = try c.decodeIfPresent(Bool.self, forKey: .opt_out)
        updated_at = try c.decodeIfPresent(String.self, forKey: .updated_at)
        agents = try c.decodeIfPresent([String].self, forKey: .agents)
        mode = try c.decodeIfPresent(String.self, forKey: .mode)
        ephemeral = try c.decodeIfPresent(Bool.self, forKey: .ephemeral)
    }

    init(
        id: String,
        display_name: String? = nil,
        roots: [String]? = nil,
        memory_log: String,
        memory_dir: String? = nil,
        opt_out: Bool? = nil,
        updated_at: String? = nil,
        agents: [String]? = nil,
        mode: String? = nil,
        ephemeral: Bool? = nil
    ) {
        self.id = id
        self.display_name = display_name
        self.roots = roots
        self.memory_log = memory_log
        self.memory_dir = memory_dir
        self.opt_out = opt_out
        self.updated_at = updated_at
        self.agents = agents
        self.mode = mode
        self.ephemeral = ephemeral
    }
}

struct MemoryEvent: Codable, Identifiable, Hashable {
    var schema_version: Int?
    var event_id: String
    var event_type: String?
    var action: String? = nil
    var status: String? = nil
    var what: What?
    var why: String?
    var claim: String?
    var agent: AgentRef?
    var project: ProjectRef?
    var created: CreatedRef?
    var can_go_when: String?
    var evidence_ids: [String]?
    var correction_of: String?
    var attribution: AttributionRef?
    var cleanup: CleanupRef? = nil
    var proposal: ProposalRef? = nil
    var review: ReviewRef? = nil
    var resource_observation: ResourceObservation? = nil

    struct ResourceObservation: Codable, Hashable {
        var scope: String
        var observed_at: String
        var source: String
        var attribution: String?
        var readings: [ResourceReading]
    }

    struct ResourceReading: Codable, Hashable {
        var dimension: String
        var name: String
        var value: Double
        var unit: String
        var qualifier: String?
    }

    struct ReviewRef: Codable, Hashable {
        var status: String
        var inspected: [String]
        var unreviewed: [String]
    }

    struct ProposalRef: Codable, Hashable {
        var action: String
        var reason: String
    }

    struct CleanupRef: Codable, Hashable {
        var outcome: String
        var operation_id: String
        var trash_destination: String?
        var scope_complete: Bool?
        var reviewed_paths: [String]?
        /// True when unique content now lives only in macOS Trash (no Trace rescue copy).
        var only_copy_in_trash: Bool? = nil
        var rescued_copy_kept: Bool? = nil
        var runtime_identity: RuntimeIdentity? = nil
    }

    struct RuntimeIdentity: Codable, Hashable {
        var kind: String
        var id: String
        var started_at: String?
        var executable: String?
        var name: String?
    }

    var id: String { event_id }

    struct What: Codable, Hashable {
        var id: String?
        var anchor: String? = nil
        var kind: String?
        var location: String?
        var bytes: Int?
        var completeness: String?
        var name: String? = nil
        var runtime_identity: RuntimeIdentity? = nil
    }

    struct AgentRef: Codable, Hashable {
        var harness: String?
        var session_id: String?
    }

    struct ProjectRef: Codable, Hashable {
        var id: String?
        var consumers: [String]?
    }

    struct CreatedRef: Codable, Hashable {
        var at: String?
        var source: String?
    }

    struct AttributionRef: Codable, Hashable {
        var source: String?
        var label: String?
        var counts: Bool?
    }
}

struct DecideLaterItem: Codable, Identifiable, Hashable {
    var schema_version: Int?
    var id: String
    var project_id: String?
    var agent: String?
    var session_id: String?
    var artifact_id: String?
    var action: String?
    var why_doubtful: String?
    var bytes: Int?
    var completeness: String?
    var evidence_ids: [String]?
    var would_resolve: String?
    var first_observed: String?
    var last_observed: String?
    var status: String?
}

struct DecideLaterFile: Codable {
    var items: [DecideLaterItem]
}


struct AgentSkillsOptIn: Codable, Equatable {
    var hygienicSetup: Bool = true
    var sessionEnd: Bool = true
    var memoryWriter: Bool = true

    var anyEnabled: Bool { hygienicSetup || sessionEnd || memoryWriter }

    /// Skill directory names under `skills/` (product skills only).
    var skillDirectoryNames: [String] {
        var names: [String] = []
        if hygienicSetup { names.append("hygienic-setup") }
        if sessionEnd { names.append("session-end-cleanup") }
        if memoryWriter { names.append("memory-writer") }
        return names
    }

    var summaryLabel: String {
        let parts = skillDirectoryNames
        return parts.isEmpty ? "None" : parts.joined(separator: ", ")
    }
}

/// Per-agent skill opt-in. Migrates the older flat `SkillsOptIn` shape on load.
struct SkillsOptIn: Codable, Equatable {
    var agents: [String: AgentSkillsOptIn]

    init(agents: [String: AgentSkillsOptIn]? = nil) {
        if let agents, !agents.isEmpty {
            self.agents = agents
        } else {
            self.agents = [
                AgentKind.cursor.rawValue: AgentSkillsOptIn(),
                AgentKind.codex.rawValue: AgentSkillsOptIn(),
            ]
        }
    }

    subscript(_ kind: AgentKind) -> AgentSkillsOptIn {
        get { agents[kind.rawValue] ?? AgentSkillsOptIn() }
        set { agents[kind.rawValue] = newValue }
    }

    private enum CodingKeys: String, CodingKey {
        case agents, hygienicSetup, sessionEnd, memoryWriter
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        if let agents = try c.decodeIfPresent([String: AgentSkillsOptIn].self, forKey: .agents), !agents.isEmpty {
            self.agents = agents
            return
        }
        let flat = AgentSkillsOptIn(
            hygienicSetup: try c.decodeIfPresent(Bool.self, forKey: .hygienicSetup) ?? true,
            sessionEnd: try c.decodeIfPresent(Bool.self, forKey: .sessionEnd) ?? true,
            memoryWriter: try c.decodeIfPresent(Bool.self, forKey: .memoryWriter) ?? true
        )
        self.agents = [
            AgentKind.cursor.rawValue: flat,
            AgentKind.codex.rawValue: flat,
        ]
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encode(agents, forKey: .agents)
    }

    static func load() -> SkillsOptIn {
        guard let data = UserDefaults.standard.data(forKey: "trace.skillsOptIn"),
              let value = try? JSONDecoder().decode(SkillsOptIn.self, from: data) else {
            return SkillsOptIn()
        }
        return value
    }

    func save() {
        if let data = try? JSONEncoder().encode(self) {
            UserDefaults.standard.set(data, forKey: "trace.skillsOptIn")
        }
    }
}

enum AgentKind: String, CaseIterable, Identifiable, Codable {
    case cursor
    case codex
    case claude
    case antigravity
    case windsurf
    case copilot

    var id: String { rawValue }
    var title: String {
        switch self {
        case .cursor: return "Cursor"
        case .codex: return "Codex"
        case .claude: return "Claude Code"
        case .antigravity: return "Antigravity"
        case .windsurf: return "Windsurf"
        case .copilot: return "GitHub Copilot"
        }
    }
}

enum AgentAuthStatus: String, Codable {
    case ready, unknown, unsupported, termsUnmet
}

struct ActionCard: Identifiable, Hashable {
    var id: String
    var title: String
    var summary: String
    var paths: [String]
    var bytes: Int?
    var safety: SafetyState
    var projectId: String
    var agent: String
    var selected: Bool
    var fingerprints: [String: String]

    enum SafetyState: String, Hashable {
        case verifiedDisposable
        case needsReview
        case protected
        case shared
        case unknown
    }
}

struct JournalEntry: Codable, Identifiable, Hashable {
    var id: String
    var selectionId: String
    var path: String
    var fingerprintAtConfirm: String
    var fingerprintBeforeMove: String?
    var trashDestination: String?
    var outcome: String
    var reason: String?
    var at: String
    /// Optional for compatibility with existing journal rows. Prose never supplies these values.
    var bytes: Int?
    var projectId: String?
    var restoredAt: String?
}

/// One finished (or cancelled/failed) Reviewing pass from Home/Run.
struct RunHistoryEntry: Codable, Identifiable, Hashable {
    var id: String
    /// ISO-8601 start time.
    var startedAt: String
    /// ISO-8601 end time.
    var finishedAt: String
    /// `completed`, `failed`, or `cancelled`.
    var status: String
    var agent: String
    var scopeLabel: String
    var projectIds: [String]
    var rootPath: String?
    var summary: String
    var openDecideLaterCount: Int
    var logTail: [String]
    var usage: UsageReport?
}

struct SessionCheckpoint: Codable, Hashable {
    var projectId: String
    var agent: String
    var model: String?
    var protocolVersion: String
    var sessionId: String?
    var cursor: String?
    var scopeHash: String
    var pendingRequestIds: [String]
    var usage: UsageReport?
}

struct UsageReport: Codable, Hashable {
    var inputTokens: Int?
    var outputTokens: Int?
    var totalTokens: Int?
    var cost: Double?
    var available: Bool
    var cachedInputTokens: Int? = nil

    static let unavailable = UsageReport(
        inputTokens: nil, outputTokens: nil, totalTokens: nil, cost: nil, available: false
    )

    var resolvedTotal: Int? {
        if let totalTokens { return totalTokens }
        switch (inputTokens, outputTokens) {
        case let (i?, o?): return i + o
        case let (i?, nil): return i
        case let (nil, o?): return o
        default: return nil
        }
    }

    var display: String {
        guard available else { return "unavailable" }
        var parts: [String] = []
        if let inputTokens { parts.append("in \(inputTokens)") }
        if let cachedInputTokens { parts.append("\(cachedInputTokens) cached input") }
        if let outputTokens { parts.append("out \(outputTokens)") }
        if let resolvedTotal, inputTokens == nil || outputTokens == nil {
            parts.append("\(resolvedTotal) tokens")
        } else if let resolvedTotal, parts.isEmpty {
            parts.append("\(resolvedTotal) tokens")
        }
        if let cost { parts.append(String(format: "$%.4f", cost)) }
        return parts.isEmpty ? "unavailable" : parts.joined(separator: " · ")
    }

    func merged(with other: UsageReport) -> UsageReport {
        guard other.available else { return self }
        guard available else { return other }
        return UsageReport(
            inputTokens: sum(inputTokens, other.inputTokens),
            outputTokens: sum(outputTokens, other.outputTokens),
            totalTokens: sum(resolvedTotal, other.resolvedTotal),
            cost: sum(cost, other.cost),
            available: true
        )
    }

    private func sum(_ a: Int?, _ b: Int?) -> Int? {
        switch (a, b) {
        case let (x?, y?): return x + y
        case let (x?, nil): return x
        case let (nil, y?): return y
        default: return nil
        }
    }

    private func sum(_ a: Double?, _ b: Double?) -> Double? {
        switch (a, b) {
        case let (x?, y?): return x + y
        case let (x?, nil): return x
        case let (nil, y?): return y
        default: return nil
        }
    }
}

/// A short projection of the full instruction; history remains in memory events.
/// Kind-scoped memories (`category:<id>`) are preferred; same-kind path items with the same
/// action coalesce into one Home row; divergent actions split out as separate rows.
struct ItemInstruction: Identifiable, Hashable {
    let id: String
    let name: String
    let action: String
    let path: String
    let event: MemoryEvent
    let isLegacy: Bool
    /// Resource kind id (builds, skills, …).
    var categoryId: String = "other"
    /// True when this row is the kind-scoped project policy (location `category:<id>`).
    var isKindScoped: Bool = false
    /// Filesystem paths represented by a coalesced row (empty for a single path item).
    var memberPaths: [String] = []
    /// Stable finding anchor within a shared source file.
    var anchor: String? = nil

}
