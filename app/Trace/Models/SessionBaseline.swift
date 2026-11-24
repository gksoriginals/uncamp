import Foundation

/// Session file written by the skills (`cli/trace_runtime/session.schema.json`).
struct SessionRecord: Codable, Identifiable, Hashable {
    var schema_version: Int?
    var session_id: String
    var project_id: String?
    var project_root: String?
    var agent: String?
    var started_at: String?
    var ended_at: String?
    var health: SessionHealth?
    var late_open: Bool?
    var tokens: SessionTokens?
    var outside_project: OutsideProject?
    var dimensions: SessionDimensions?
    var stopped: [SessionStop]?
    var kept: [SessionStop]?

    var id: String { session_id }

    var baselineLabel: String {
        health?.label ?? "No score yet"
    }
}

struct SessionHealth: Codable, Hashable {
    var score: Int?
    var reliability: String?
    var reason: String?
    var passed: Bool
    var off_count: Int
    var label: String
    var metrics: [SessionMetric]?
}

struct SessionMetric: Codable, Hashable, Identifiable, Sendable {
    let id: String
    let dimension: String
    let before: Double
    let after: Double
    let unit: String?
    let off: Bool
    let detail: String?
}

struct SessionChip: Codable, Hashable {
    var before: Double
    var after: Double
    var unit: String?
    var off: Bool
    var detail: String?
    var reliability: String? = nil
    var reason: String? = nil

    var beforeText: String { SessionChip.format(before, unit: unit) }
    var afterText: String { SessionChip.format(after, unit: unit) }

    static func format(_ value: Double, unit: String?) -> String {
        if unit == "bytes" {
            if value == 0 { return "0 B" }
            return ByteCountFormatter.string(fromByteCount: Int64(value), countStyle: .file)
        }
        if unit == "percent" {
            return "\(Int(value))%"
        }
        return "\(Int(value))"
    }
}

struct SessionDimensions: Codable, Hashable {
    var storage: SessionChip?
    var workloads: SessionChip?
    var setup: SessionChip?
    var health: SessionChip?

    var ordered: [(String, SessionChip)] {
        [("Storage", storage), ("Workloads", workloads), ("Setup", setup), ("Health", health)]
            .compactMap { name, chip in chip.map { (name, $0) } }
    }
}

struct SessionTokens: Codable, Hashable {
    var trace: Int?
    var traceDirectEstimate: Int?
    var traceContextEstimate: Int?
    var traceEstimateMethod: String?
    var traceEstimateCalls: Int?
    var session: Int?
    var input: Int?
    var output: Int?
    var total: Int?
    var status: String?
    var reason: String?

    private enum CodingKeys: String, CodingKey {
        case host, trace, session, input, output, total, status, reason
    }

    private struct HostUsage: Decodable {
        let input: Int?
        let output: Int?
        let total: Int?
        let status: String?
        let reason: String?
    }

    private struct TraceEstimate: Codable {
        let direct_estimate: Int
        let context_estimate: Int
        let method: String
        let calls: Int
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        let host = try values.decodeIfPresent(HostUsage.self, forKey: .host)
        if let estimate = try? values.decode(TraceEstimate.self, forKey: .trace) {
            trace = estimate.context_estimate
            traceDirectEstimate = estimate.direct_estimate
            traceContextEstimate = estimate.context_estimate
            traceEstimateMethod = estimate.method
            traceEstimateCalls = estimate.calls
        } else {
            trace = try values.decodeIfPresent(Int.self, forKey: .trace)
            traceDirectEstimate = trace
            traceContextEstimate = nil
            traceEstimateMethod = nil
            traceEstimateCalls = nil
        }
        session = try values.decodeIfPresent(Int.self, forKey: .session)
        input = try host?.input ?? values.decodeIfPresent(Int.self, forKey: .input)
        output = try host?.output ?? values.decodeIfPresent(Int.self, forKey: .output)
        total = try host?.total ?? values.decodeIfPresent(Int.self, forKey: .total)
        status = try host?.status ?? values.decodeIfPresent(String.self, forKey: .status)
        reason = try host?.reason ?? values.decodeIfPresent(String.self, forKey: .reason)
    }

    func encode(to encoder: Encoder) throws {
        var values = encoder.container(keyedBy: CodingKeys.self)
        if let direct = traceDirectEstimate, let context = traceContextEstimate,
           let method = traceEstimateMethod, let calls = traceEstimateCalls {
            try values.encode(TraceEstimate(direct_estimate: direct, context_estimate: context,
                                            method: method, calls: calls), forKey: .trace)
        } else {
            try values.encodeIfPresent(trace, forKey: .trace)
        }
        try values.encodeIfPresent(session, forKey: .session)
        try values.encodeIfPresent(input, forKey: .input)
        try values.encodeIfPresent(output, forKey: .output)
        try values.encodeIfPresent(total, forKey: .total)
        try values.encodeIfPresent(status, forKey: .status)
        try values.encodeIfPresent(reason, forKey: .reason)
    }

    var label: String {
        if let count = total ?? session, trace == nil { return "Session \(count) tokens" }
        if input != nil || output != nil {
            return [input.map { "Input \($0)" }, output.map { "Output \($0)" }].compactMap { $0 }.joined(separator: " · ")
        }
        switch (trace, session) {
        case let (trace?, session?):
            return "Trace \(trace) · session \(session)"
        case let (trace?, nil):
            return "Trace \(trace)"
        case let (nil, session?):
            return "Session \(session)"
        default:
            return reason.map { "Tokens unavailable · \($0)" } ?? "Tokens unavailable"
        }
    }
}

struct OutsideProject: Codable, Hashable {
    var bytes: Int?
    var lower_bound: Bool?
    var parts: [OutsidePart]?

    var label: String {
        let prefix = lower_bound == true ? "≥ " : ""
        guard let bytes else { return lower_bound == true ? "≥" : "0 bytes" }
        return prefix + ByteCountFormatter.string(fromByteCount: Int64(bytes), countStyle: .file)
    }
}

struct OutsidePart: Codable, Hashable {
    var name: String?
    var bytes: Int?
    var lower_bound: Bool?
}

struct SessionStop: Codable, Hashable, Identifiable {
    var outcome: String?
    var pid: Int?
    var pgid: Int?
    var command: String?
    var cwd: String?
    var started_at: String?
    var identity: MemoryEvent.RuntimeIdentity?

    var id: String { "\(pid ?? 0)|\(started_at ?? "")|\(command ?? "")" }

    var identityLabel: String {
        let executable = identity?.executable ?? command ?? "process"
        let when = identity?.started_at ?? started_at ?? ""
        let number = identity?.id ?? pid.map(String.init) ?? ""
        return [number.isEmpty ? nil : "pid \(number)", when.isEmpty ? nil : when, executable]
            .compactMap { $0 }
            .joined(separator: " · ")
    }

    var restartCommand: String {
        if let executable = identity?.executable, executable.hasPrefix("/") { return executable }
        return command ?? ""
    }
}

enum SessionStore {
    static func load(projectRoot: String, fileManager: FileManager = .default) -> [SessionRecord] {
        let directory = URL(fileURLWithPath: projectRoot, isDirectory: true)
            .appendingPathComponent(".trace/sessions", isDirectory: true)
        guard let names = try? fileManager.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil) else {
            return []
        }
        let decoder = JSONDecoder()
        return names.compactMap { url -> SessionRecord? in
            guard url.pathExtension == "json", !url.lastPathComponent.contains("workloads") else { return nil }
            guard let data = try? Data(contentsOf: url) else { return nil }
            return try? decoder.decode(SessionRecord.self, from: data)
        }.sorted {
            (date($0.ended_at ?? $0.started_at) ?? .distantPast)
                > (date($1.ended_at ?? $1.started_at) ?? .distantPast)
        }
    }

    private static func date(_ value: String?) -> Date? {
        guard let value else { return nil }
        let parser = ISO8601DateFormatter()
        parser.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = parser.date(from: value) { return date }
        parser.formatOptions = [.withInternetDateTime]
        return parser.date(from: value)
    }

    static func loadInsights(projectRoot: String, fileManager: FileManager = .default) -> [SessionInsight] {
        load(projectRoot: projectRoot, fileManager: fileManager).map(SessionInsight.init)
    }
}

struct SessionInsightDimension: Identifiable, Equatable, Sendable {
    let id: String
    let beforeValue: Double
    let afterValue: Double
    let unit: String?
    let before: String
    let after: String
    let off: Bool
    let detail: String?
    let reliability: String?
    let reason: String?
}

struct SessionInsightMetric: Identifiable, Equatable, Sendable {
    let id: String
    let dimension: String
    let before: Double
    let after: Double
    let unit: String?
    let off: Bool
    let reliability: String?
}

/// Sendable, display-ready fields copied from the durable session receipt.
struct SessionInsight: Identifiable, Equatable, Sendable {
    let id: String
    let startedAt: String?
    let endedAt: String?
    let agent: String?
    let healthLabel: String?
    let healthReliability: String?
    let healthPassed: Bool?
    let offCount: Int?
    let healthReason: String?
    let metrics: [SessionInsightMetric]
    let dimensions: [SessionInsightDimension]
    let outsideProjectBytes: Int?
    let outsideProjectLowerBound: Bool
    let stoppedWork: [String]
    let keptWorkCount: Int
    let traceDirectTokens: Int?
    let traceContextTokens: Int?

    init(record: SessionRecord) {
        id = record.id
        startedAt = record.started_at
        endedAt = record.ended_at
        agent = record.agent
        healthLabel = record.health?.label
        healthReliability = record.health?.reliability
        healthPassed = record.health?.reliability == "reliable" && record.health?.score != nil
            ? record.health?.passed
            : nil
        offCount = record.health?.off_count
        healthReason = record.health?.reason
        metrics = record.health?.metrics?.map { metric in
            let reliability: String?
            switch metric.dimension {
            case "storage": reliability = record.dimensions?.storage?.reliability ?? record.health?.reliability
            case "workloads": reliability = record.dimensions?.workloads?.reliability ?? record.health?.reliability
            case "health": reliability = record.dimensions?.health?.reliability ?? record.health?.reliability
            default: reliability = record.health?.reliability
            }
            return SessionInsightMetric(id: metric.id, dimension: metric.dimension,
                                        before: metric.before, after: metric.after,
                                        unit: metric.unit, off: metric.off, reliability: reliability)
        } ?? []
        dimensions = record.dimensions?.ordered.map { name, chip in
            SessionInsightDimension(
                id: name,
                beforeValue: chip.before,
                afterValue: chip.after,
                unit: chip.unit,
                before: SessionChip.format(chip.before, unit: chip.unit),
                after: SessionChip.format(chip.after, unit: chip.unit),
                off: chip.off,
                detail: chip.detail,
                reliability: chip.reliability ?? record.health?.reliability,
                reason: chip.reason ?? record.health?.reason
            )
        } ?? []
        outsideProjectBytes = record.outside_project?.bytes
        outsideProjectLowerBound = record.outside_project?.lower_bound == true
        stoppedWork = (record.stopped ?? []).map(\.identityLabel)
        keptWorkCount = record.kept?.count ?? 0
        traceDirectTokens = record.tokens?.traceDirectEstimate
        traceContextTokens = record.tokens?.traceContextEstimate
    }
}
