import Foundation

enum ResourceDimension: String, CaseIterable, Hashable, Identifiable {
    case cpu
    case gpu
    case memory
    case temperature
    case battery

    var id: String { rawValue }

    var title: String {
        switch self {
        case .cpu: "CPU"
        case .gpu: "GPU"
        case .memory: "System memory"
        case .temperature: "Temperature"
        case .battery: "Battery"
        }
    }

    var symbol: String {
        switch self {
        case .cpu: "cpu"
        case .gpu: "chart.bar.fill"
        case .memory: "memorychip"
        case .temperature: "thermometer.medium"
        case .battery: "battery.75percent"
        }
    }
}

struct ResourceInsightReading: Identifiable, Equatable {
    let id: String
    let dimension: ResourceDimension
    let name: String
    let value: Double
    let unit: String
    let qualifier: String?
    let scope: String
    let source: String
    let observedAt: Date
    let projectName: String

    var formattedValue: String {
        let number = value.formatted(.number.precision(.fractionLength(0...1)))
        return unit == "%" ? "\(number)%" : "\(number) \(unit)"
    }

    var observedLabel: String {
        observedAt.formatted(date: .abbreviated, time: .shortened)
    }
}

struct ResourceInsightSummary {
    let latestByDimension: [ResourceDimension: ResourceInsightReading]

    static func make(events: [MemoryEvent], projects: [ProjectIndexRow]) -> ResourceInsightSummary {
        let projectNames = Dictionary(uniqueKeysWithValues: projects.map { ($0.id, $0.displayName) })
        var latest: [ResourceDimension: ResourceInsightReading] = [:]

        for event in events where event.event_type == "resource_observation"
            && (event.claim == "observed" || event.claim == "verified") {
            guard let observation = event.resource_observation,
                  let observedAt = ActivitySummary.date(observation.observed_at) else { continue }
            for (index, reading) in observation.readings.enumerated() {
                guard let dimension = ResourceDimension(rawValue: reading.dimension),
                      reading.value.isFinite,
                      !reading.unit.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { continue }
                let entry = ResourceInsightReading(
                    id: "\(event.event_id):\(index)",
                    dimension: dimension,
                    name: reading.name,
                    value: reading.value,
                    unit: reading.unit,
                    qualifier: reading.qualifier,
                    scope: observation.scope,
                    source: observation.source,
                    observedAt: observedAt,
                    projectName: event.project?.id.flatMap { projectNames[$0] } ?? "Project"
                )
                if latest[dimension].map({ $0.observedAt < observedAt }) ?? true {
                    latest[dimension] = entry
                }
            }
        }
        return ResourceInsightSummary(latestByDimension: latest)
    }
}
