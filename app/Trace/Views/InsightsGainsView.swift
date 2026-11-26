import Charts
import SwiftUI

struct InsightsView: View {
    @ObservedObject var model: AppModel
    @State private var selectedProjectIDs: Set<String>?
    @State private var selectedAgent: String?
    @State private var period: GainPeriod = .ninetyDays

    private let twoColumns = [GridItem(.flexible(), spacing: TraceSpace.md), GridItem(.flexible(), spacing: TraceSpace.md)]
    private let oneColumn = [GridItem(.flexible(), spacing: TraceSpace.md)]
    private var store: TraceStore { model.store }
    private var projectNames: [String: String] { Dictionary(uniqueKeysWithValues: store.projects.map { ($0.id, $0.displayName) }) }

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
        return store.activity.items.compactMap { item in
            guard item.kind == .cleaned, let sessionID = item.sessionId,
                  item.bytes.map({ $0 > 0 }) == true,
                  item.projectId.map({ selectedProjectIDs?.contains($0) ?? true }) ?? false,
                  selectedAgent == nil || sessionsByID[sessionID]?.first?.agent == selectedAgent,
                  let date = ActivitySummary.date(item.at), period.cutoff.map({ date >= $0 }) ?? true,
                  let projectID = item.projectId, let bytes = item.bytes else { return nil }
            return TrashGain(id: item.id, date: date, projectID: projectID,
                             projectName: projectTitle(projectID), megabytes: Double(bytes) / 1_000_000)
        }
    }

    private var stoppedTotal: Int { stopped.reduce(0) { $0 + $1.stopped } }
    private var trashedMegabytes: Double { trashReadings.reduce(0) { $0 + $1.megabytes } }
    private var hasGains: Bool {
        !returned.isEmpty || !conditionGains.isEmpty || !stopped.isEmpty || !trashReadings.isEmpty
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
                    ContentUnavailableView("No session evidence in this view", systemImage: "chart.xyaxis.line",
                        description: Text("Try a different period, project, or agent filter."))
                        .frame(maxWidth: .infinity, minHeight: 260)
                } else if hasGains {
                    impactSummary
                    chartGrid
                    if !trashReadings.isEmpty {
                        Label("Trash volume is not a measurement of free space gained.", systemImage: "info.circle")
                            .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
                            .padding(.top, TraceSpace.xs)
                    }
                } else {
                    ContentUnavailableView("No verified gains in this view yet", systemImage: "chart.xyaxis.line",
                        description: Text("Positive outcomes will appear here when reliable session records are available."))
                        .frame(maxWidth: .infinity, minHeight: 200)
                }
            }
            .padding(.horizontal, TraceSpace.windowPad)
            .padding(.vertical, TraceSpace.md)
            .frame(maxWidth: 1_120, alignment: .leading)
            .frame(maxWidth: .infinity, alignment: .top)
        }
        .scrollIndicators(.never)
        .background(Color.clear)
        .onChange(of: store.projects.map(\.id)) { _, ids in
            guard var selected = selectedProjectIDs else { return }
            selected.formIntersection(Set(ids))
            selectedProjectIDs = selected == Set(ids) ? nil : selected
        }
    }

    private var impactSummary: some View {
        let metrics = impactMetrics
        return ViewThatFits(in: .horizontal) {
            HStack(spacing: 0) {
                ForEach(metrics.indices, id: \.self) { index in
                    let metric = metrics[index]
                    if index > 0 { Divider().frame(height: 34).padding(.horizontal, TraceSpace.sm) }
                    ImpactMetric(value: metric.value, title: metric.title, symbol: metric.symbol, accessibility: metric.accessibility)
                        .frame(minWidth: 126, alignment: .leading)
                }
            }
            .frame(maxWidth: .infinity)

            LazyVGrid(columns: twoColumns, alignment: .leading, spacing: TraceSpace.sm) {
                ForEach(metrics.indices, id: \.self) { index in
                    let metric = metrics[index]
                    ImpactMetric(value: metric.value, title: metric.title, symbol: metric.symbol, accessibility: metric.accessibility)
                }
            }
        }
        .padding(.horizontal, TraceSpace.sm)
        .padding(.vertical, TraceSpace.xs)
        .background(TracePanelSurface(elevated: true))
        .clipShape(RoundedRectangle(cornerRadius: TraceSpace.radius, style: .continuous))
        .accessibilityElement(children: .contain)
    }

    private var chartGrid: some View {
        VStack(alignment: .leading, spacing: TraceSpace.lg) {
            if !returned.isEmpty || !conditionGains.isEmpty {
                VStack(alignment: .leading, spacing: TraceSpace.sm) {
                    groupHeading("System outcomes", symbol: "waveform.path.ecg")
                    responsiveChartGrid {
                        if !returned.isEmpty { baselineTrend }
                        if !conditionGains.isEmpty { conditionsChart }
                    }
                }
            }
            if !stopped.isEmpty || !trashReadings.isEmpty {
                VStack(alignment: .leading, spacing: TraceSpace.sm) {
                    groupHeading("Trace actions", symbol: "checkmark.circle")
                    responsiveChartGrid {
                        if !stopped.isEmpty {
                            workloadProjectChart
                            workloadTrend
                        }
                        if !trashReadings.isEmpty {
                            trashProjectChart
                            trashVolumeTrend
                        }
                    }
                }
            }
        }
    }

    private var impactMetrics: [ImpactSummaryValue] {
        var values: [ImpactSummaryValue] = []
        if !returned.isEmpty {
            values.append(.init(value: returned.count.formatted(), title: "Baseline returns", symbol: "arrow.uturn.backward.circle", accessibility: "Reliable completed sessions returned to baseline"))
        }
        if !conditionGains.isEmpty {
            values.append(.init(value: conditionGains.reduce(0) { $0 + $1.count }.formatted(), title: "Readings in range", symbol: "waveform.path", accessibility: "Reliable condition readings within tolerance"))
        }
        if stoppedTotal > 0 {
            values.append(.init(value: stoppedTotal.formatted(), title: "Workloads stopped", symbol: "stop.circle", accessibility: "Session-owned workloads stopped at session end"))
        }
        if !trashReadings.isEmpty {
            values.append(.init(value: ByteCountFormatter.string(fromByteCount: Int64(trashedMegabytes * 1_000_000), countStyle: .file), title: "Moved to Trash", symbol: "trash", accessibility: "Known positive bytes moved to Trash after approval"))
        }
        return values
    }

    @ViewBuilder
    private func responsiveChartGrid<Content: View>(@ViewBuilder content: () -> Content) -> some View {
        ViewThatFits(in: .horizontal) {
            LazyVGrid(columns: twoColumns, alignment: .leading, spacing: TraceSpace.md) { content() }
                .frame(minWidth: 600)
            LazyVGrid(columns: oneColumn, alignment: .leading, spacing: TraceSpace.md) { content() }
        }
    }

    private func groupHeading(_ title: String, symbol: String) -> some View {
        HStack(spacing: TraceSpace.xs) {
            Image(systemName: symbol).foregroundStyle(TraceColor.textSecondary)
            Text(title).foregroundStyle(TraceColor.textSecondary)
        }
        .font(TraceType.caption)
        .padding(.top, TraceSpace.xs)
    }

    private var baselineTrend: some View {
        let values = weeklyCounts(returned.map(\.date))
        return chartPanel("arrow.uturn.backward.circle", "Baseline returns") {
            Chart(values) { value in
                if values.count == 1 {
                    BarMark(x: .value("Week", value.date, unit: .weekOfYear), y: .value("Sessions", value.count), width: .fixed(18))
                        .foregroundStyle(TraceColor.safe).cornerRadius(3)
                } else {
                    BarMark(x: .value("Week", value.date, unit: .weekOfYear), y: .value("Sessions", value.count))
                        .foregroundStyle(TraceColor.safe).cornerRadius(3)
                }
            }
            .chartYAxis { AxisMarks(position: .leading, values: .automatic(desiredCount: 3)) { AxisValueLabel().font(TraceType.caption) } }
            .chartXAxis { AxisMarks(values: .automatic(desiredCount: 3)) { AxisValueLabel(format: .dateTime.month(.abbreviated).day()).font(TraceType.caption) } }
            .frame(height: 128)
            .accessibilityLabel("Reliable completed sessions that returned to baseline, by week")
        }
    }

    private var conditionsChart: some View {
        chartPanel("waveform.path", "Conditions in range") {
            Chart(conditionGains) { gain in
                BarMark(x: .value("Readings", gain.count), y: .value("Condition", gain.title))
                    .foregroundStyle(TraceColor.safe)
                    .cornerRadius(3)
            }
            .chartXScale(domain: 0...Double(max(conditionGains.map(\.count).max() ?? 1, 1)) * 1.25)
            .chartXAxis { AxisMarks(position: .bottom, values: .automatic(desiredCount: 3)) { AxisValueLabel().font(TraceType.caption) } }
            .chartYAxis { AxisMarks(position: .leading) { AxisValueLabel().font(TraceType.caption) } }
            .frame(height: 128)
            .accessibilityLabel("Reliable readings within tolerance, by measured condition")
        }
    }

    private var workloadProjectChart: some View {
        let values = groupedStopsByProject()
        return chartPanel("stop.circle", "Workloads stopped by project") {
            Chart(values) { value in
                BarMark(x: .value("Workloads", value.count), y: .value("Project", value.title), height: .fixed(18))
                    .foregroundStyle(TraceColor.safe)
                    .cornerRadius(3)
            }
            .chartXScale(domain: 0...Double(max(values.map(\.count).max() ?? 1, 1)) * 1.25)
            .chartXAxis { AxisMarks(position: .bottom, values: .automatic(desiredCount: 3)) { AxisValueLabel().font(TraceType.caption) } }
            .chartYAxis { AxisMarks(position: .leading) { AxisValueLabel().font(TraceType.caption) } }
            .frame(height: chartHeight(for: values.count))
            .accessibilityLabel("Session-owned workloads stopped at session end, by project")
        }
    }

    private var workloadTrend: some View {
        let values = weeklyCounts(stopped.flatMap { Array(repeating: $0.date, count: $0.stopped) })
        return chartPanel("chart.xyaxis.line", "Stops over time") {
            Chart(values) { value in
                if values.count == 1 {
                    BarMark(x: .value("Week", value.date, unit: .weekOfYear), y: .value("Workloads", value.count), width: .fixed(18))
                        .foregroundStyle(TraceColor.safe).cornerRadius(3)
                } else {
                    AreaMark(x: .value("Week", value.date, unit: .weekOfYear), y: .value("Workloads", value.count))
                        .foregroundStyle(TraceColor.safe.opacity(0.14))
                    LineMark(x: .value("Week", value.date, unit: .weekOfYear), y: .value("Workloads", value.count))
                        .foregroundStyle(TraceColor.safe).lineStyle(StrokeStyle(lineWidth: 2))
                    PointMark(x: .value("Week", value.date, unit: .weekOfYear), y: .value("Workloads", value.count))
                        .foregroundStyle(TraceColor.safe).symbolSize(24)
                }
            }
            .chartYAxis { AxisMarks(position: .leading, values: .automatic(desiredCount: 3)) { AxisValueLabel().font(TraceType.caption) } }
            .chartXAxis { AxisMarks(values: .automatic(desiredCount: 3)) { AxisValueLabel(format: .dateTime.month(.abbreviated).day()).font(TraceType.caption) } }
            .frame(height: 128)
            .accessibilityLabel("Session-owned workloads stopped, grouped by week")
        }
    }

    private var trashProjectChart: some View {
        let values = groupedTrashByProject()
        return chartPanel("trash", "Items moved by project") {
            Chart(values) { value in
                BarMark(x: .value("Items", value.count), y: .value("Project", value.title), height: .fixed(18))
                    .foregroundStyle(TraceColor.safe)
                    .cornerRadius(3)
            }
            .chartXScale(domain: 0...Double(max(values.map(\.count).max() ?? 1, 1)) * 1.25)
            .chartXAxis { AxisMarks(position: .bottom, values: .automatic(desiredCount: 3)) { AxisValueLabel().font(TraceType.caption) } }
            .chartYAxis { AxisMarks(position: .leading) { AxisValueLabel().font(TraceType.caption) } }
            .frame(height: chartHeight(for: values.count))
            .accessibilityLabel("Approved items with known size moved to Trash, by project")
        }
    }

    private var trashVolumeTrend: some View {
        let values = weeklyMegabytes()
        return chartPanel("externaldrive", "Trash volume over time") {
            Chart(values) { value in
                BarMark(x: .value("Week", value.date, unit: .weekOfYear), y: .value("Megabytes", value.megabytes))
                    .foregroundStyle(TraceColor.safe)
                    .cornerRadius(3)
            }
            .chartYAxis { AxisMarks(position: .leading, values: .automatic(desiredCount: 3)) { AxisValueLabel().font(TraceType.caption) } }
            .chartXAxis { AxisMarks(values: .automatic(desiredCount: 3)) { AxisValueLabel(format: .dateTime.month(.abbreviated).day()).font(TraceType.caption) } }
            .chartYAxisLabel("MB moved")
            .frame(height: 128)
            .accessibilityLabel("Known bytes moved to Trash after approval, grouped by week")
        }
    }

    private var filters: some View {
        HStack(spacing: TraceSpace.sm) {
            Menu {
                Button("All projects") { selectedProjectIDs = nil }
                Divider()
                ForEach(store.projects) { project in Toggle(project.displayName, isOn: projectBinding(project.id)) }
            } label: {
                filterLabel("All projects", selected: selectedProjectIDs.map { "Projects (\($0.count))" }, symbol: "folder")
            }
            Picker("Period", selection: $period) {
                ForEach(GainPeriod.allCases) { value in Text(value.title).tag(value) }
            }.pickerStyle(.menu).fixedSize()
            Picker("Agent", selection: $selectedAgent) {
                Text("All agents").tag(String?.none)
                ForEach(agents, id: \.self) { agent in Text(AgentKind(rawValue: agent)?.title ?? agent.capitalized).tag(Optional(agent)) }
            }.pickerStyle(.menu).fixedSize()
            Spacer(minLength: 0)
            Image(systemName: "checkmark.seal.fill")
                .foregroundStyle(TraceColor.safe)
                .accessibilityLabel("Verified positive records only")
                .help("Only verified positive records are shown.")
        }
        .font(TraceType.caption)
        .padding(.horizontal, TraceSpace.sm)
        .padding(.vertical, 3)
        .background(TracePanelSurface(elevated: true))
        .clipShape(RoundedRectangle(cornerRadius: TraceSpace.radius, style: .continuous))
    }

    private func chartPanel<Content: View>(_ symbol: String, _ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            Label(title, systemImage: symbol)
                .font(TraceType.section)
                .foregroundStyle(TraceColor.textPrimary)
                .labelStyle(CompactInsightLabelStyle())
            content()
        }
        .padding(TraceSpace.md)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(TracePanelSurface())
        .clipShape(RoundedRectangle(cornerRadius: TraceSpace.radius, style: .continuous))
    }

    private func filterLabel(_ title: String, selected: String?, symbol: String) -> some View {
        HStack(spacing: 5) {
            Image(systemName: symbol)
            Text(selected ?? title)
            Image(systemName: "chevron.down").font(.system(size: 9, weight: .semibold))
        }
        .foregroundStyle(TraceColor.textPrimary)
        .padding(.horizontal, TraceSpace.sm).padding(.vertical, 5)
        .background(TraceColor.surface, in: RoundedRectangle(cornerRadius: 6))
    }

    private func projectBinding(_ id: String) -> Binding<Bool> {
        Binding(get: { selectedProjectIDs?.contains(id) ?? true }) { selected in
            let all = Set(store.projects.map(\.id))
            var selection = selectedProjectIDs ?? all
            if selected { selection.insert(id) } else { selection.remove(id) }
            selectedProjectIDs = selection == all ? nil : selection
        }
    }

    private func groupedStopsByProject() -> [ProjectCount] {
        Dictionary(grouping: stopped, by: \.projectID).map { projectID, values in
            ProjectCount(id: projectID, title: values.first?.projectName ?? projectTitle(projectID),
                         count: values.reduce(0) { $0 + $1.stopped })
        }.sorted { $0.count == $1.count ? $0.title < $1.title : $0.count > $1.count }
    }

    private func groupedTrashByProject() -> [ProjectCount] {
        Dictionary(grouping: trashReadings, by: \.projectID).map { projectID, values in
            ProjectCount(id: projectID, title: values.first?.projectName ?? projectTitle(projectID), count: values.count)
        }.sorted { $0.count == $1.count ? $0.title < $1.title : $0.count > $1.count }
    }

    private func weeklyCounts(_ dates: [Date]) -> [WeeklyCount] {
        let calendar = Calendar.current
        let values = Dictionary(grouping: dates) { calendar.dateInterval(of: .weekOfYear, for: $0)?.start ?? calendar.startOfDay(for: $0) }
        return values.map { WeeklyCount(date: $0.key, count: $0.value.count) }.sorted { $0.date < $1.date }
    }

    private func weeklyMegabytes() -> [WeeklyMegabytes] {
        let calendar = Calendar.current
        let values = Dictionary(grouping: trashReadings) { calendar.dateInterval(of: .weekOfYear, for: $0.date)?.start ?? calendar.startOfDay(for: $0.date) }
        return values.map { WeeklyMegabytes(date: $0.key, megabytes: $0.value.reduce(0) { $0 + $1.megabytes }) }.sorted { $0.date < $1.date }
    }

    private func chartHeight(for rows: Int) -> CGFloat { min(180, max(128, CGFloat(rows) * 24)) }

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
}

private struct ImpactMetric: View {
    let value: String
    let title: String
    let symbol: String
    let accessibility: String

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.xs) {
            HStack(spacing: TraceSpace.xs) {
                Image(systemName: symbol).font(.system(size: 13, weight: .medium)).foregroundStyle(TraceColor.safe)
                Text(value).font(TraceType.outcome).foregroundStyle(TraceColor.textPrimary).lineLimit(1).minimumScaleFactor(0.7)
            }
            Text(title).font(TraceType.caption).foregroundStyle(TraceColor.textSecondary).lineLimit(1)
        }
        .frame(maxWidth: .infinity, minHeight: 54, alignment: .leading)
        .padding(.horizontal, TraceSpace.sm)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(accessibility)
        .accessibilityValue(value)
    }
}

private struct ImpactSummaryValue {
    let value: String
    let title: String
    let symbol: String
    let accessibility: String
}

private struct CompactInsightLabelStyle: LabelStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack(spacing: TraceSpace.sm) {
            configuration.icon.foregroundStyle(TraceColor.safe)
            configuration.title
        }
    }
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
    let megabytes: Double
}
private struct ProjectCount: Identifiable {
    let id: String
    let title: String
    let count: Int
}
private struct WeeklyCount: Identifiable {
    var id: Date { date }
    let date: Date
    let count: Int
}
private struct WeeklyMegabytes: Identifiable {
    var id: Date { date }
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
