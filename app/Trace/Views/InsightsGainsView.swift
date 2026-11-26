import Charts
import SwiftUI

struct InsightsView: View {
    @ObservedObject var model: AppModel
    @State private var selectedProjectIDs: Set<String>?
    @State private var selectedAgent: String?
    @State private var period: GainPeriod = .ninetyDays

    private var store: TraceStore { model.store }
    private var sessions: [GainSession] {
        store.projects.flatMap { project in
            (store.sessionsByProject[project.id] ?? []).compactMap { value in
                guard let date = ActivitySummary.date(value.endedAt ?? value.startedAt) else { return nil }
                return GainSession(
                    id: "\(project.id):\(value.id)", sessionID: value.id, projectID: project.id,
                    date: date, agent: value.agent ?? "unknown", passed: value.healthPassed,
                    reliability: value.healthReliability, ended: value.endedAt != nil,
                    metrics: value.metrics, stopped: value.stoppedWork.count
                )
            }
        }.filter { session in
            (selectedProjectIDs?.contains(session.projectID) ?? true)
                && (selectedAgent == nil || selectedAgent == session.agent)
                && (period.cutoff.map { session.date >= $0 } ?? true)
        }.sorted { $0.date < $1.date }
    }
    private var completed: [GainSession] { sessions.filter(\.ended) }
    private var returned: [GainSession] {
        completed.filter { $0.reliability == "reliable" && $0.passed == true }
    }
    private var agents: [String] {
        Array(Set(store.projects.flatMap { store.sessionsByProject[$0.id] ?? [] }
            .compactMap(\.agent).filter { !$0.isEmpty && $0 != "unknown" })).sorted()
    }
    private var conditionGains: [ConditionGain] {
        ["processes", "memory_bytes", "cpu_percent", "disk_bytes"].compactMap { id in
            let count = completed.reduce(0) { total, session in
                guard let reading = session.metrics.first(where: { $0.id == id }),
                      (reading.reliability ?? session.reliability) == "reliable",
                      !reading.off else { return total }
                return total + 1
            }
            return count > 0 ? ConditionGain(id: id, title: metricTitle(id), count: count) : nil
        }
    }
    private var stopped: [GainSession] { completed.filter { $0.stopped > 0 } }
    private var trashReadings: [TrashGain] {
        let allowed = Set(sessions.map(\.sessionID))
        let sessionByID = Dictionary(uniqueKeysWithValues: sessions.map { ($0.sessionID, $0) })
        return store.activity.items.compactMap { item in
            guard item.kind == .cleaned, let sessionID = item.sessionId,
                  allowed.contains(sessionID), item.bytes.map({ $0 > 0 }) == true,
                  item.projectId.map({ selectedProjectIDs?.contains($0) ?? true }) ?? false,
                  selectedAgent == nil || sessionByID[sessionID]?.agent == selectedAgent,
                  let date = ActivitySummary.date(item.at),
                  period.cutoff.map({ date >= $0 }) ?? true,
                  let bytes = item.bytes else { return nil }
            return TrashGain(id: item.id, date: date, megabytes: Double(bytes) / 1_000_000)
        }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: TraceSpace.lg) {
                if let error = store.loadError {
                    TraceStatusBanner(kind: .error, title: "Could not load local files", detail: error,
                        primaryTitle: "Try again", primaryAction: { Task { await store.refreshAutomatically() } })
                }
                filters
                if sessions.isEmpty {
                    ContentUnavailableView("No session evidence in this view", systemImage: "chart.xyaxis.line",
                        description: Text("Try a different period, project, or agent filter."))
                        .frame(maxWidth: .infinity, minHeight: 260)
                } else {
                    if !returned.isEmpty || !conditionGains.isEmpty { systemGains }
                    if !stopped.isEmpty || !trashReadings.isEmpty { traceGains }
                    if returned.isEmpty && conditionGains.isEmpty && stopped.isEmpty && trashReadings.isEmpty {
                        ContentUnavailableView("No verified gains in this view yet", systemImage: "chart.xyaxis.line",
                            description: Text("Positive outcomes will appear here when reliable session records are available."))
                            .frame(maxWidth: .infinity, minHeight: 200)
                    }
                }
            }
            .padding(.horizontal, TraceSpace.windowPad)
            .padding(.vertical, TraceSpace.md)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .scrollIndicators(.never)
        .background(Color.clear)
        .onChange(of: store.projects.map(\.id)) { _, ids in
            guard var selected = selectedProjectIDs else { return }
            selected.formIntersection(Set(ids))
            selectedProjectIDs = selected == Set(ids) ? nil : selected
        }
    }

    private var systemGains: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            heading("System gains", detail: "Only verified positive outcomes appear here.")
            if !returned.isEmpty { gainCard("How many sessions returned to baseline?") {
                VStack(alignment: .leading, spacing: TraceSpace.sm) {
                    HStack(alignment: .firstTextBaseline, spacing: TraceSpace.sm) {
                        Text(returned.count.formatted()).font(TraceType.outcome).foregroundStyle(TraceColor.safe)
                        Text("reliable sessions returned").font(TraceType.bodyMedium).foregroundStyle(TraceColor.textSecondary)
                    }
                    Chart(returned) { session in
                        PointMark(x: .value("Session date", session.date), y: .value("Gain", "Returned"))
                            .symbolSize(90).foregroundStyle(TraceColor.safe)
                    }
                    .chartYScale(domain: ["Returned"]).chartYAxis(.hidden)
                    .chartXAxisLabel("Reliable completed sessions returned to baseline")
                    .frame(height: 150)
                    .accessibilityLabel("Reliable completed sessions recorded as returned to baseline, by date")
                }
            } }
            if !conditionGains.isEmpty { gainCard("Which measured conditions returned within tolerance?") {
                Chart(conditionGains) { gain in
                    BarMark(x: .value("Reliable readings within tolerance", gain.count),
                            y: .value("Measured condition", gain.title))
                        .foregroundStyle(TraceColor.safe)
                }
                .chartXAxisLabel("Reliable readings within tolerance")
                .chartYAxis { AxisMarks(position: .leading) }
                .frame(height: 175)
                .accessibilityLabel("Count of reliable readings within tolerance by measured condition")
            } }
        }
    }

    private var traceGains: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            heading("Trace’s recorded contribution",
                    detail: "Verified positive actions. These records do not prove an action caused the system result.")
            if !stopped.isEmpty { gainCard("How many session-owned workloads did Trace stop?") {
                let total = stopped.reduce(0) { $0 + $1.stopped }
                VStack(alignment: .leading, spacing: TraceSpace.sm) {
                    HStack(alignment: .firstTextBaseline, spacing: TraceSpace.sm) {
                        Text(total.formatted()).font(TraceType.outcome).foregroundStyle(TraceColor.safe)
                        Text("workloads stopped at session end").font(TraceType.bodyMedium).foregroundStyle(TraceColor.textSecondary)
                    }
                    Chart(stopped) { session in
                        BarMark(x: .value("Session date", session.date), y: .value("Workloads stopped", session.stopped))
                            .foregroundStyle(TraceColor.safe)
                    }
                    .chartYAxisLabel("Workloads stopped").frame(height: 160)
                    .accessibilityLabel("Session-owned workloads recorded as stopped per completed session")
                }
            } }
            if !trashReadings.isEmpty { gainCard("How much approved storage did Trace move to Trash?") {
                VStack(alignment: .leading, spacing: TraceSpace.sm) {
                    Text("\(trashReadings.reduce(0) { $0 + $1.megabytes }.formatted(.number.precision(.fractionLength(0...1))) ) MB moved to Trash")
                        .font(TraceType.bodyMedium.monospacedDigit()).foregroundStyle(TraceColor.textPrimary)
                    Chart(trashReadings) { item in
                        BarMark(x: .value("Action date", item.date), y: .value("Megabytes moved", item.megabytes))
                            .foregroundStyle(TraceColor.safe)
                    }
                    .chartYAxisLabel("MB moved to Trash").frame(height: 160)
                    .accessibilityLabel("Recorded bytes moved to Trash after approval, by date")
                    Text("Bytes moved to Trash are not a measurement of free space gained.")
                        .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
                }
            } }
        }
    }

    private var filters: some View {
        HStack(spacing: TraceSpace.sm) {
            Menu {
                Button("All projects") { selectedProjectIDs = nil }
                Divider()
                ForEach(store.projects) { project in Toggle(project.displayName, isOn: projectBinding(project.id)) }
            } label: {
                HStack(spacing: 5) {
                    Image(systemName: "line.3.horizontal.decrease")
                    Text(selectedProjectIDs.map { "Projects (\($0.count))" } ?? "All projects")
                    Image(systemName: "chevron.down").font(.system(size: 9, weight: .semibold))
                }
                .foregroundStyle(TraceColor.textPrimary)
                .padding(.horizontal, 8).padding(.vertical, 5)
                .background(TraceColor.surface, in: RoundedRectangle(cornerRadius: 6))
            }
            Picker("Period", selection: $period) {
                ForEach(GainPeriod.allCases) { value in Text(value.title).tag(value) }
            }.pickerStyle(.menu).fixedSize()
            Picker("Agent", selection: $selectedAgent) {
                Text("All agents").tag(String?.none)
                ForEach(agents, id: \.self) { agent in Text(AgentKind(rawValue: agent)?.title ?? agent.capitalized).tag(Optional(agent)) }
            }.pickerStyle(.menu).fixedSize()
            Spacer(minLength: 0)
            Text("\(sessions.count) sessions").font(TraceType.caption.monospacedDigit()).foregroundStyle(TraceColor.textSecondary)
        }
        .font(TraceType.caption).padding(.horizontal, TraceSpace.sm).padding(.vertical, 4)
        .background(TracePanelSurface(elevated: true))
        .clipShape(RoundedRectangle(cornerRadius: TraceSpace.radius, style: .continuous))
    }

    private func projectBinding(_ id: String) -> Binding<Bool> {
        Binding(get: { selectedProjectIDs?.contains(id) ?? true }) { selected in
            let all = Set(store.projects.map(\.id))
            var selection = selectedProjectIDs ?? all
            if selected { selection.insert(id) } else { selection.remove(id) }
            selectedProjectIDs = selection == all ? nil : selection
        }
    }

    private func heading(_ title: String, detail: String) -> some View {
        VStack(alignment: .leading, spacing: TraceSpace.xs) {
            Text(title).font(TraceType.section).foregroundStyle(TraceColor.textPrimary)
            Text(detail).font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
        }.padding(.top, TraceSpace.xs)
    }
    private func noGain(_ text: String) -> some View {
        Text(text).font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
            .frame(maxWidth: .infinity, minHeight: 100, alignment: .center)
    }
    private func gainCard<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            Text(title).font(TraceType.section).foregroundStyle(TraceColor.textPrimary)
            content()
        }.frame(maxWidth: .infinity, alignment: .leading).traceCard(elevated: true)
    }
    private func metricTitle(_ id: String) -> String {
        switch id {
        case "processes": "Processes"
        case "memory_bytes": "Memory"
        case "cpu_percent": "CPU"
        case "disk_bytes": "Disk"
        default: id.replacingOccurrences(of: "_", with: " ").capitalized
        }
    }
}

private struct GainSession: Identifiable {
    let id: String
    let sessionID: String
    let projectID: String
    let date: Date
    let agent: String
    let passed: Bool?
    let reliability: String?
    let ended: Bool
    let metrics: [SessionInsightMetric]
    let stopped: Int
}
private struct ConditionGain: Identifiable {
    let id: String
    let title: String
    let count: Int
}
private struct TrashGain: Identifiable {
    let id: String
    let date: Date
    let megabytes: Double
}
private enum GainPeriod: String, CaseIterable, Identifiable {
    case sevenDays, thirtyDays, ninetyDays, all
    var id: String { rawValue }
    var title: String {
        switch self {
        case .sevenDays: "7 days"
        case .thirtyDays: "30 days"
        case .ninetyDays: "90 days"
        case .all: "All time"
        }
    }
    var cutoff: Date? {
        let days: Int
        switch self {
        case .sevenDays: days = 7
        case .thirtyDays: days = 30
        case .ninetyDays: days = 90
        case .all: return nil
        }
        return Calendar.current.date(byAdding: .day, value: -days, to: .now)
    }
}
