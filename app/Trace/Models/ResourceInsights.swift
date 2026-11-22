import Foundation

/// Open dimension so a reading the schema accepts is not dropped on decode.
struct ResourceDimension: Hashable, Identifiable, RawRepresentable {
    let rawValue: String
    var id: String { rawValue }

    init(rawValue: String) {
        self.rawValue = rawValue
    }

    static let cpu = ResourceDimension(rawValue: "cpu")
    static let gpu = ResourceDimension(rawValue: "gpu")
    static let memory = ResourceDimension(rawValue: "memory")
    static let temperature = ResourceDimension(rawValue: "temperature")
    static let battery = ResourceDimension(rawValue: "battery")
    static let processes = ResourceDimension(rawValue: "processes")
    static let ports = ResourceDimension(rawValue: "ports")
    static let containers = ResourceDimension(rawValue: "containers")
    static let disk = ResourceDimension(rawValue: "disk")
    static let tokens = ResourceDimension(rawValue: "tokens")
    static let energy = ResourceDimension(rawValue: "energy")

    /// Original chart set. Other dimensions still render when a reading has them.
    static let chartDimensions: [ResourceDimension] = [.cpu, .gpu, .memory, .temperature, .battery]

    var title: String {
        switch rawValue {
        case "cpu": "CPU"
        case "gpu": "GPU"
        case "memory": "System memory"
        case "temperature": "Temperature"
        case "battery": "Battery"
        case "processes": "Processes"
        case "ports": "Ports"
        case "containers": "Containers"
        case "simulators": "Simulators"
        case "disk": "Disk"
        case "tokens": "Tokens"
        case "energy": "Energy"
        default: rawValue.capitalized
        }
    }

    var symbol: String {
        switch rawValue {
        case "cpu": "cpu"
        case "gpu": "chart.bar.fill"
        case "memory": "memorychip"
        case "temperature": "thermometer.medium"
        case "battery": "battery.75percent"
        case "processes": "point.3.connected.trianglepath.dotted"
        case "ports": "network"
        case "containers": "shippingbox"
        case "disk": "internaldrive"
        case "tokens": "number"
        case "energy": "bolt"
        default: "circle.fill"
        }
    }
}

enum ResourceAttribution: String, Hashable {
    case host
    case projectProcess = "project_process"
    case session
    case unknown

    var label: String {
        switch self {
        case .host: "Host context"
        case .projectProcess: "Project process"
        case .session: "This session"
        case .unknown: "Attribution not recorded"
        }
    }
}

struct ResourceInsightReading: Identifiable, Equatable {
    let id: String
    let projectId: String
    let projectName: String
    let attribution: ResourceAttribution
    let dimension: ResourceDimension
    let name: String
    let value: Double
    let unit: String
    let qualifier: String?
    let scope: String
    let source: String
    let observedAt: Date
    let sessionId: String?

    var formattedValue: String {
        let number = value.formatted(.number.precision(.fractionLength(0...1)))
        return unit == "%" ? "\(number)%" : "\(number) \(unit)"
    }

    var observedLabel: String {
        observedAt.formatted(date: .abbreviated, time: .shortened)
    }
}

struct ResourceInsightSummary {
    let readings: [ResourceInsightReading]
    let completedActionsByKind: [ResourceActionCount]
    let retiredCount: Int
    let stoppedCount: Int
    let setupChangesCount: Int

    init(
        readings: [ResourceInsightReading] = [],
        completedActionsByKind: [ResourceActionCount] = [],
        retiredCount: Int = 0,
        stoppedCount: Int = 0,
        setupChangesCount: Int = 0
    ) {
        self.readings = readings
        self.completedActionsByKind = completedActionsByKind
        self.retiredCount = retiredCount
        self.stoppedCount = stoppedCount
        self.setupChangesCount = setupChangesCount
    }

    static func make(
        events: [MemoryEvent],
        projects: [ProjectIndexRow],
        activity: ActivitySummary
    ) -> ResourceInsightSummary {
        let projectNames = Dictionary(uniqueKeysWithValues: projects.map { ($0.id, $0.displayName) })
        let projectRoots = Dictionary(uniqueKeysWithValues: projects.map { ($0.id, $0.roots?.first ?? "/") })
        let supersededObservations = Set(events
            .filter { $0.event_type == "resource_observation" }
            .compactMap(\.correction_of))
        var readings: [ResourceInsightReading] = []

        for event in events where event.event_type == "resource_observation"
            && (event.claim == "observed" || event.claim == "verified")
            && !supersededObservations.contains(event.event_id) {
            guard let observation = event.resource_observation,
                  let observedAt = ActivitySummary.date(observation.observed_at) else { continue }
            let sessionId = event.agent?.session_id?.trimmingCharacters(in: .whitespacesAndNewlines)
            let attribution: ResourceAttribution = {
                if let raw = observation.attribution, let parsed = ResourceAttribution(rawValue: raw), parsed != .unknown {
                    return parsed
                }
                if let sessionId, !sessionId.isEmpty, sessionId != "unknown" {
                    return .session
                }
                return .unknown
            }()
            for (index, reading) in observation.readings.enumerated() {
                let dimension = ResourceDimension(rawValue: reading.dimension)
                guard !dimension.rawValue.isEmpty,
                      reading.value.isFinite,
                      !reading.unit.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { continue }
                let entry = ResourceInsightReading(
                    id: "\(event.event_id):\(index)",
                    projectId: event.project?.id ?? "unknown-project",
                    projectName: event.project?.id.flatMap { projectNames[$0] } ?? "Project",
                    attribution: attribution,
                    dimension: dimension,
                    name: reading.name,
                    value: reading.value,
                    unit: reading.unit,
                    qualifier: reading.qualifier,
                    scope: observation.scope,
                    source: observation.source,
                    observedAt: observedAt,
                    sessionId: sessionId,
                )
                readings.append(entry)
            }
        }
        var actionGroups: [String: ResourceActionCount] = [:]
        var retiredCount = 0
        var stoppedCount = 0
        for item in activity.items where item.kind == .cleaned || item.kind == .stopped {
            let rawKind = item.resourceKind?.trimmingCharacters(in: .whitespacesAndNewlines)
            let kind = (rawKind?.isEmpty == false ? rawKind! : "other")
            let key = kind.lowercased()
            let root = item.projectId.flatMap { projectRoots[$0] } ?? "/"
            let title = CategoryRegistry.category(id: kind.lowercased(), projectRoot: root).title
            var group = actionGroups[key] ?? ResourceActionCount(kind: key, title: title)
            if item.kind == .cleaned {
                group.retired += 1
                retiredCount += 1
            } else {
                group.stopped += 1
                stoppedCount += 1
            }
            actionGroups[key] = group
        }

        let corrected = Set(events.filter { $0.event_type != "item_instruction" }.compactMap(\.correction_of))
        let setupChangesCount = Set(events.compactMap { event -> String? in
            guard event.event_type == "setup_change",
                  event.claim == "observed" || event.claim == "verified",
                  !corrected.contains(event.event_id) else { return nil }
            return event.event_id
        }).count

        return ResourceInsightSummary(
            readings: readings.sorted { $0.observedAt < $1.observedAt },
            completedActionsByKind: actionGroups.values.sorted {
                if $0.total != $1.total { return $0.total > $1.total }
                return $0.title.localizedCaseInsensitiveCompare($1.title) == .orderedAscending
            },
            retiredCount: retiredCount,
            stoppedCount: stoppedCount,
            setupChangesCount: setupChangesCount
        )
    }
}

struct ResourceActionCount: Identifiable {
    let kind: String
    let title: String
    var retired = 0
    var stopped = 0

    var id: String { kind }
    var total: Int { retired + stopped }

    var detail: String {
        [retired > 0 ? "\(retired) retired" : nil,
         stopped > 0 ? "\(stopped) stopped" : nil]
            .compactMap { $0 }
            .joined(separator: " · ")
    }
}
