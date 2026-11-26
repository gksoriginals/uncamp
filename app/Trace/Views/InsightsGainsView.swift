import SwiftUI

struct InsightsView: View {
    @ObservedObject var model: AppModel
    @State private var selectedProjectIDs: Set<String>?
    @State private var selectedAgent: String?
    @State private var period: GainPeriod = .ninetyDays

    private var store: TraceStore { model.store }
    private var projectNames: [String: String] {
        Dictionary(uniqueKeysWithValues: store.projects.map { ($0.id, $0.displayName) })
    }

    private var sessions: [GainSession] {
        store.projects.flatMap { project in
            (store.sessionsByProject[project.id] ?? []).compactMap { value in
                guard let date = ActivitySummary.date(value.endedAt ?? value.startedAt) else { return nil }
                return GainSession(
                    id: "\(project.id):\(value.id)", sessionID: value.id, projectID: project.id,
                    projectName: project.displayName, date: date, agent: value.agent ?? "unknown",
                    passed: value.healthPassed, reliability: value.healthReliability, ended: value.endedAt != nil,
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
                      (reading.reliability ?? session.reliability) == "reliable", !reading.off else { return total }
                return total + 1
            }
            return count > 0 ? ConditionGain(id: id, title: metricTitle(id), count: count) : nil
        }
    }
    private var stopped: [GainSession] { completed.filter { $0.stopped > 0 } }
    private var trashReadings: [TrashGain] {
        let sessionsByID = Dictionary(grouping: sessions, by: \.sessionID)
        return store.activity.items.compactMap { item -> TrashGain? in
            guard item.kind == .cleaned, let sessionID = item.sessionId,
                  item.bytes.map({ $0 > 0 }) == true,
                  item.projectId.map({ selectedProjectIDs?.contains($0) ?? true }) ?? false,
                  selectedAgent == nil || sessionsByID[sessionID]?.first?.agent == selectedAgent,
                  let date = ActivitySummary.date(item.at), period.cutoff.map({ date >= $0 }) ?? true,
                  let projectID = item.projectId, let bytes = item.bytes else { return nil }
            return TrashGain(id: item.id, date: date, projectID: projectID, projectName: projectTitle(projectID), bytes: bytes)
        }
    }

    private var stoppedTotal: Int { stopped.reduce(0) { $0 + $1.stopped } }
    private var trashedBytes: Int { trashReadings.reduce(0) { $0 + $1.bytes } }
    private var insightMetrics: [InsightMetric] {
        var values: [InsightMetric] = []
        if !returned.isEmpty {
            values.append(InsightMetric(
                id: "baseline", title: "Back to baseline", value: returned.count.formatted(), unit: quantity(returned.count, "session"),
                symbol: "arrow.uturn.backward.circle.fill", detail: projectSummary(returned.map(\.projectID)),
                accessibility: "Reliable completed sessions that returned to baseline"
            ))
        }
        if !conditionGains.isEmpty {
            let total = conditionGains.reduce(0) { $0 + $1.count }
            let breakdown = conditionGains.map { "\($0.title) \($0.count)" }.joined(separator: " · ")
            values.append(InsightMetric(
                id: "conditions", title: "Conditions in range", value: total.formatted(), unit: quantity(total, "reading"),
                symbol: "waveform.path.ecg", detail: breakdown,
                accessibility: "Reliable condition readings within tolerance. \(breakdown)"
            ))
        }
        if stoppedTotal > 0 {
            values.append(InsightMetric(
                id: "workloads", title: "Workloads stopped", value: stoppedTotal.formatted(), unit: quantity(stoppedTotal, "workload"),
                symbol: "stop.circle.fill", detail: projectSummary(stopped.map(\.projectID)),
                accessibility: "Session-owned workloads stopped at session end"
            ))
        }
        if !trashReadings.isEmpty {
            let byteParts = ByteCountFormatter.string(fromByteCount: Int64(trashedBytes), countStyle: .file)
                .split(whereSeparator: \.isWhitespace)
            let value = byteParts.first.map(String.init) ?? trashedBytes.formatted()
            let unit = byteParts.dropFirst().map(String.init).joined(separator: " ")
            values.append(InsightMetric(
                id: "trash", title: "Moved to Trash", value: value, unit: unit,
                symbol: "trash.fill", detail: "\(trashReadings.count.formatted()) \(quantity(trashReadings.count, "item")) moved",
                accessibility: "Known positive bytes moved to Trash after approval. This is not a measurement of free space gained"
            ))
        }
        return values
    }

    private var metricRows: [InsightMetricRow] {
        stride(from: 0, to: insightMetrics.count, by: 2).map { index in
            InsightMetricRow(metrics: Array(insightMetrics[index..<min(index + 2, insightMetrics.count)]))
        }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: TraceSpace.md) {
                    if let error = store.loadError {
                        TraceStatusBanner(kind: .error, title: "Could not load local files", detail: error,
                            primaryTitle: "Try again", primaryAction: { Task { await store.refreshAutomatically() } })
                    }

                    filters

                    if sessions.isEmpty {
                        ContentUnavailableView("No session records", systemImage: "clock")
                            .frame(maxWidth: .infinity, minHeight: 260)
                    } else if insightMetrics.isEmpty {
                        ContentUnavailableView("No verified gains", systemImage: "sparkles")
                            .frame(maxWidth: .infinity, minHeight: 260)
                    } else {
                        outcomeGrid(minimumCardHeight: 176)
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

    private var filters: some View {
        HStack(spacing: TraceSpace.xs) {
            Menu {
                Button("All projects") { selectedProjectIDs = nil }
                Divider()
                ForEach(store.projects) { project in Toggle(project.displayName, isOn: projectBinding(project.id)) }
            } label: {
                FilterControlLabel(title: projectFilterTitle, symbol: "folder")
            }
            .menuStyle(.borderlessButton)
            .menuIndicator(.hidden)
            .accessibilityLabel("Project filter")
            .accessibilityValue(projectFilterTitle)
            .accessibilityHint("Choose which projects to include")

            Menu {
                ForEach(GainPeriod.allCases) { value in
                    Button {
                        period = value
                    } label: {
                        if period == value { Label(value.title, systemImage: "checkmark") }
                        else { Text(value.title) }
                    }
                }
            } label: {
                FilterControlLabel(title: period.title, symbol: "calendar")
            }
            .menuStyle(.borderlessButton)
            .menuIndicator(.hidden)
            .accessibilityLabel("Period filter")
            .accessibilityValue(period.title)
            .accessibilityHint("Choose the date range")

            Menu {
                Button {
                    selectedAgent = nil
                } label: {
                    if selectedAgent == nil { Label("All agents", systemImage: "checkmark") }
                    else { Text("All agents") }
                }
                if !agents.isEmpty { Divider() }
                ForEach(agents, id: \.self) { agent in
                    let title = AgentKind(rawValue: agent)?.title ?? agent.capitalized
                    Button {
                        selectedAgent = agent
                    } label: {
                        if selectedAgent == agent { Label(title, systemImage: "checkmark") }
                        else { Text(title) }
                    }
                }
            } label: {
                FilterControlLabel(
                    title: selectedAgent.map { AgentKind(rawValue: $0)?.title ?? $0.capitalized } ?? "All agents",
                    symbol: "cpu"
                )
            }
            .menuStyle(.borderlessButton)
            .menuIndicator(.hidden)
            .accessibilityLabel("Agent filter")
            .accessibilityValue(selectedAgent.map { AgentKind(rawValue: $0)?.title ?? $0.capitalized } ?? "All agents")
            .accessibilityHint("Choose which agent sessions to include")
        }
        .font(TraceType.caption)
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var projectFilterTitle: String {
        guard let selectedProjectIDs else { return "All projects" }
        if selectedProjectIDs.count == 1, let id = selectedProjectIDs.first { return projectTitle(id) }
        return "\(selectedProjectIDs.count) projects"
    }

    private func outcomeGrid(minimumCardHeight: CGFloat) -> some View {
        ViewThatFits(in: .horizontal) {
            metricGrid(minimumCardHeight: minimumCardHeight)
                .frame(minWidth: 500)
            metricGrid(minimumCardHeight: minimumCardHeight)
                .frame(minWidth: 0)
        }
    }

    private func metricGrid(minimumCardHeight: CGFloat) -> some View {
        Grid(alignment: .leading, horizontalSpacing: TraceSpace.md, verticalSpacing: TraceSpace.md) {
            ForEach(metricRows) { row in
                GridRow {
                    ForEach(row.metrics) { metric in
                        InsightOutcomeCard(metric: metric, minimumHeight: minimumCardHeight)
                            .gridCellColumns(row.metrics.count == 1 ? 2 : 1)
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func projectBinding(_ id: String) -> Binding<Bool> {
        Binding(get: { selectedProjectIDs?.contains(id) ?? true }) { selected in
            let all = Set(store.projects.map(\.id))
            var selection = selectedProjectIDs ?? all
            if selected { selection.insert(id) } else { selection.remove(id) }
            selectedProjectIDs = selection == all ? nil : selection
        }
    }

    private func projectSummary(_ ids: [String]) -> String? {
        let names = Array(Set(ids.map(projectTitle))).sorted()
        guard !names.isEmpty else { return nil }
        if names.count == 1 { return names[0] }
        return "Across \(names.count) projects"
    }

    private func projectTitle(_ id: String) -> String {
        if let title = projectNames[id] { return title }
        if let range = id.range(of: "-[0-9a-fA-F]{4,16}$", options: .regularExpression) {
            let cleaned = String(id[..<range.lowerBound])
            if !cleaned.isEmpty { return cleaned }
        }
        return id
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

    private func quantity(_ count: Int, _ singular: String) -> String {
        count == 1 ? singular : "\(singular)s"
    }
}

private struct InsightOutcomeCard: View {
    let metric: InsightMetric
    let minimumHeight: CGFloat

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            HStack(spacing: TraceSpace.sm) {
                Image(systemName: metric.symbol)
                    .font(.system(size: 22, weight: .medium))
                    .foregroundStyle(TraceColor.safe)
                    .accessibilityHidden(true)
                Text(metric.title)
                    .font(TraceType.section)
                    .foregroundStyle(TraceColor.textPrimary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }

            HStack(alignment: .firstTextBaseline, spacing: TraceSpace.xs) {
                Text(metric.value)
                    .font(TraceType.metric)
                    .foregroundStyle(TraceColor.textPrimary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.72)
                Text(metric.unit)
                    .font(TraceType.bodyMedium)
                    .foregroundStyle(TraceColor.textSecondary)
                    .lineLimit(1)
            }

            if let detail = metric.detail {
                Text(detail)
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textSecondary)
                    .lineLimit(1)
                    .padding(.top, TraceSpace.xs)
            }
        }
        .padding(TraceSpace.lg)
        .frame(maxWidth: .infinity, minHeight: minimumHeight, alignment: .leading)
        .background(TracePanelSurface(radius: 12))
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(metric.accessibility)
        .accessibilityValue([metric.value, metric.unit, metric.detail].compactMap { $0 }.joined(separator: ", "))
        .accessibilityHint(metric.id == "trash" ? "Moved to Trash is not a measurement of free space gained." : "")
    }
}

private struct FilterControlLabel: View {
    let title: String
    let symbol: String

    var body: some View {
        HStack(spacing: TraceSpace.xs) {
            Image(systemName: symbol)
                .accessibilityHidden(true)
            Text(title)
                .lineLimit(1)
        }
        .font(TraceType.caption)
        .foregroundStyle(TraceColor.textSecondary)
        .padding(.horizontal, TraceSpace.sm)
        .padding(.vertical, 6)
        .background(TraceColor.elevated, in: Capsule())
        .contentShape(Capsule())
    }
}

private struct InsightMetric: Identifiable {
    let id: String
    let title: String
    let value: String
    let unit: String
    let symbol: String
    let detail: String?
    let accessibility: String
}

private struct InsightMetricRow: Identifiable {
    let metrics: [InsightMetric]
    var id: String { metrics.first?.id ?? "empty" }
}

private struct GainSession: Identifiable {
    let id: String
    let sessionID: String
    let projectID: String
    let projectName: String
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
    let projectID: String
    let projectName: String
    let bytes: Int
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
