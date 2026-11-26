import AppKit
import Charts
import SwiftUI

struct InsightsView: View {
    @ObservedObject var model: AppModel
    @State private var selectedProjectIDs: Set<String>?
    @State private var selectedAgent: String?
    @State private var period: InsightPeriod = .ninetyDays
    @State private var outcome: InsightOutcome = .all

    private var store: TraceStore { model.store }
    private var allSessions: [InsightSession] {
        store.projects.flatMap { project in
            (store.sessionsByProject[project.id] ?? []).compactMap { session in
                guard let date = ActivitySummary.date(session.endedAt ?? session.startedAt) else { return nil }
                return InsightSession(
                    id: "\(project.id):\(session.id)", sessionID: session.id,
                    projectID: project.id, date: date,
                    agent: session.agent ?? "unknown", passed: session.healthPassed,
                    reliability: session.healthReliability, ended: session.endedAt != nil,
                    metrics: session.metrics, dimensions: session.dimensions,
                    stopped: session.stoppedWork.count,
                    kept: session.keptWorkCount, traceDirectTokens: session.traceDirectTokens,
                    traceContextTokens: session.traceContextTokens,
                    outsideProjectBytes: session.outsideProjectBytes,
                    outsideProjectLowerBound: session.outsideProjectLowerBound
                )
            }
        }
    }

    private var visibleSessions: [InsightSession] {
        let cutoff = period.cutoff
        return allSessions.filter { session in
            includesProject(session.projectID)
                && (selectedAgent == nil || selectedAgent == session.agent)
                && (cutoff == nil || session.date >= cutoff!)
                && outcome.includes(session)
        }.sorted { $0.date < $1.date }
    }

    private var agents: [String] {
        Array(Set(allSessions.map(\.agent).filter { !$0.isEmpty && $0 != "unknown" })).sorted()
    }

    private var baselineMetricIDs: [String] {
        ["processes", "memory_bytes", "cpu_percent", "disk_bytes"]
    }

    private var compositeMetricPoints: [BaselineMetricPoint] {
        visibleSessions.flatMap { session in
            let readings = Dictionary(session.metrics.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
            return baselineMetricIDs.map { metricID in
                let status: BaselineMetricStatus
                if let reading = readings[metricID] {
                    switch reading.reliability ?? session.reliability {
                    case "reliable": status = reading.off ? .offTolerance : .withinTolerance
                    case "partial": status = .partial
                    default: status = .unscored
                    }
                } else if session.reliability == "reliable" {
                    status = .missing
                } else if session.reliability == "partial" {
                    status = .partial
                } else {
                    status = .unscored
                }
                return BaselineMetricPoint(
                    id: "\(session.id):\(metricID)", date: session.date,
                    metricID: metricID, status: status
                )
            }
        }
    }

    private var dailyOutcomes: [DailyOutcome] {
        let grouped = Dictionary(grouping: visibleSessions.filter { $0.ended && $0.passed != nil }) {
            Calendar.current.startOfDay(for: $0.date)
        }
        return grouped.keys.sorted().map { date in
            let values = grouped[date] ?? []
            return DailyOutcome(id: date, date: date,
                                returned: values.filter { $0.passed == true }.count,
                                off: values.filter { $0.passed == false }.count)
        }
    }

    private var movedTrash: [TrashReading] {
        let allowed = Set(visibleSessions.map(\.sessionID))
        let sessionsByID = Dictionary(uniqueKeysWithValues: visibleSessions.map { ($0.sessionID, $0) })
        let items = store.activity.items.filter {
            $0.kind == .cleaned && $0.sessionId.map(allowed.contains) == true
                && $0.projectId.map { includesProject($0) } == true
                && (period.cutoff == nil || (ActivitySummary.date($0.at) ?? .distantPast) >= period.cutoff!)
                && (selectedAgent == nil || sessionsByID[$0.sessionId ?? ""]?.agent == selectedAgent)
        }
        return items.compactMap { item in
            guard let date = ActivitySummary.date(item.at), let bytes = item.bytes else { return nil }
            return TrashReading(id: item.id, date: date, megabytes: Double(bytes) / 1_000_000)
        }
    }

    private var outsideProjectFootprint: [FootprintReading] {
        visibleSessions.compactMap { session in
            guard let bytes = session.outsideProjectBytes else { return nil }
            return FootprintReading(id: session.id, date: session.date,
                                    megabytes: Double(bytes) / 1_000_000,
                                    lowerBound: session.outsideProjectLowerBound)
        }
    }

    private var chartColumns: [GridItem] {
        [GridItem(.adaptive(minimum: 360), spacing: TraceSpace.md)]
    }

    private func includesProject(_ projectID: String) -> Bool {
        selectedProjectIDs?.contains(projectID) ?? true
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: TraceSpace.md) {
                if let error = store.loadError {
                    TraceStatusBanner(kind: .error, title: "Could not load local files", detail: error,
                        primaryTitle: "Try again", primaryAction: { Task { await store.refreshAutomatically() } })
                }
                filters
                baselineSummary
                if visibleSessions.isEmpty {
                    ContentUnavailableView(
                        "No sessions in this view",
                        systemImage: "chart.xyaxis.line",
                        description: Text("Try a different period, project, agent, or outcome filter.")
                    )
                    .frame(maxWidth: .infinity, minHeight: 260)
                } else {
                InsightChartCard(title: "Baseline · \(baselineMetricIDs.count) metric types") {
                    Chart(compositeMetricPoints) { point in
                        PointMark(
                            x: .value("Session date", point.date),
                            y: .value("Baseline metric", metricTitle(point.metricID))
                        )
                        .symbolSize(100)
                        .foregroundStyle(by: .value("Metric outcome", point.status.title))
                    }
                    .chartForegroundStyleScale(
                        domain: BaselineMetricStatus.allCases.map(\.title),
                        range: BaselineMetricStatus.allCases.map(\.color)
                    )
                    .chartYScale(domain: baselineMetricIDs.map { metricTitle($0) })
                    .chartLegend(position: .bottom, alignment: .leading, spacing: 14)
                    .frame(height: max(220, CGFloat(baselineMetricIDs.count) * 40))
                    .accessibilityLabel("Combined per-session status for every scored baseline metric")
                }

                Text("Individual baseline metrics")
                    .font(TraceType.section)
                    .foregroundStyle(TraceColor.textPrimary)
                    .padding(.top, TraceSpace.xs)
                LazyVGrid(columns: chartColumns, alignment: .leading, spacing: TraceSpace.md) {
                    ForEach(baselineMetricIDs, id: \.self) { metricID in
                        InsightChartCard(title: metricTitle(metricID)) {
                            readingChart(metricID)
                        }
                    }
                }
                exactReadings

                Text("Other Trace outcomes")
                    .font(TraceType.section)
                    .foregroundStyle(TraceColor.textPrimary)
                    .padding(.top, TraceSpace.xs)
                LazyVGrid(columns: chartColumns, alignment: .leading, spacing: TraceSpace.md) {
                    InsightChartCard(title: "Overall session outcome") {
                        Chart(dailyOutcomes) { day in
                            BarMark(x: .value("Session date", day.date, unit: .day), y: .value("Sessions back to baseline", day.returned))
                                .foregroundStyle(by: .value("Outcome", "Back to baseline"))
                                .position(by: .value("Outcome", "Back to baseline"))
                            BarMark(x: .value("Session date", day.date, unit: .day), y: .value("Sessions off baseline", day.off))
                                .foregroundStyle(by: .value("Outcome", "Off baseline"))
                                .position(by: .value("Outcome", "Off baseline"))
                        }
                        .chartForegroundStyleScale(domain: ["Back to baseline", "Off baseline"], range: [TraceColor.safe, TraceColor.review])
                        .chartLegend(position: .bottom, alignment: .leading, spacing: 14)
                        .chartYAxis { AxisMarks(position: .leading) }
                        .frame(height: 185)
                        .accessibilityLabel("Reliable completed session outcomes by day")
                    }
                    InsightChartCard(title: "Setup cues") {
                        setupReadingChart()
                    }
                    InsightChartCard(title: "Session workloads") {
                        Chart(visibleSessions) { session in
                            BarMark(x: .value("Session date", session.date), y: .value("Workloads stopped", session.stopped))
                                .foregroundStyle(by: .value("Action", "Stopped"))
                                .position(by: .value("Action", "Stopped"))
                            BarMark(x: .value("Session date", session.date), y: .value("Workloads kept", session.kept))
                                .foregroundStyle(by: .value("Action", "Kept"))
                                .position(by: .value("Action", "Kept"))
                        }
                        .chartForegroundStyleScale(domain: ["Stopped", "Kept"], range: [TraceColor.safe, TraceColor.textSecondary])
                        .chartLegend(position: .bottom, alignment: .leading, spacing: 14)
                        .frame(height: 185)
                        .accessibilityLabel("Session-owned workloads stopped or kept")
                    }
                    InsightChartCard(title: "Moved to Trash") {
                        Chart(movedTrash) { item in
                            BarMark(x: .value("Action date", item.date), y: .value("Megabytes moved", item.megabytes))
                                .foregroundStyle(TraceColor.caches)
                        }
                        .chartYAxisLabel("MB")
                        .frame(height: 185)
                        .accessibilityLabel("Recorded bytes moved to Trash after approval")
                    }
                    InsightChartCard(title: "Outside-project footprint") {
                        Chart(outsideProjectFootprint) { item in
                            BarMark(x: .value("Session date", item.date), y: .value("Footprint megabytes", item.megabytes))
                                .foregroundStyle(by: .value("Measurement", item.lowerBound ? "Lower bound" : "Measured"))
                        }
                        .chartForegroundStyleScale(domain: ["Measured", "Lower bound"], range: [TraceColor.brand, TraceColor.review])
                        .chartLegend(position: .bottom, alignment: .leading, spacing: 14)
                        .chartYAxisLabel("MB")
                        .frame(height: 185)
                        .accessibilityLabel("Recorded outside-project footprint, including lower-bound measurements")
                    }
                    InsightChartCard(title: "Trace token estimates") {
                        Chart(visibleSessions.filter { $0.traceDirectTokens != nil || $0.traceContextTokens != nil }) { session in
                            if let direct = session.traceDirectTokens {
                                BarMark(x: .value("Session date", session.date), y: .value("Direct token estimate", direct))
                                    .foregroundStyle(by: .value("Estimate", "Direct"))
                                    .position(by: .value("Estimate", "Direct"))
                            }
                            if let context = session.traceContextTokens {
                                BarMark(x: .value("Session date", session.date), y: .value("Context token estimate", context))
                                    .foregroundStyle(by: .value("Estimate", "With context"))
                                    .position(by: .value("Estimate", "With context"))
                            }
                        }
                        .chartForegroundStyleScale(domain: ["Direct", "With context"], range: [TraceColor.textSecondary, TraceColor.brand])
                        .chartLegend(position: .bottom, alignment: .leading, spacing: 14)
                        .chartYAxisLabel("Tokens")
                        .frame(height: 185)
                        .accessibilityLabel("Trace direct and context token estimates per session")
                    }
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
            let all = Set(ids)
            selected.formIntersection(all)
            selectedProjectIDs = selected == all ? nil : selected
        }
    }

    private var baselineSummary: some View {
        let total = compositeMetricPoints.count
        return HStack(alignment: .center, spacing: 0) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Baseline status")
                    .font(TraceType.bodyMedium)
                    .foregroundStyle(TraceColor.textPrimary)
                Text("\(visibleSessions.count) sessions · \(total) metric readings")
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textSecondary)
            }
            Spacer(minLength: TraceSpace.md)
            HStack(spacing: TraceSpace.md) {
                ForEach(BaselineMetricStatus.allCases) { status in
                    let count = compositeMetricPoints.filter { $0.status == status }.count
                    VStack(alignment: .leading, spacing: 2) {
                        Text(count.formatted())
                            .font(TraceType.bodyMedium.monospacedDigit())
                            .foregroundStyle(status.color)
                        Text(status.title)
                            .font(TraceType.caption)
                            .foregroundStyle(TraceColor.textSecondary)
                    }
                    .accessibilityElement(children: .combine)
                }
            }
        }
        .padding(.vertical, TraceSpace.sm)
        .padding(.horizontal, TraceSpace.md)
        .background(TraceColor.elevated, in: RoundedRectangle(cornerRadius: TraceSpace.radius))
        .accessibilityElement(children: .contain)
    }

    private var exactReadings: some View {
        DisclosureGroup("View exact baseline readings") {
            VStack(alignment: .leading, spacing: 0) {
                ForEach(visibleSessions) { session in
                    VStack(alignment: .leading, spacing: 5) {
                        HStack {
                            Text(session.date.formatted(date: .abbreviated, time: .shortened))
                                .font(TraceType.bodyMedium)
                            Spacer()
                            Text(session.reliability?.capitalized ?? "Unscored")
                                .font(TraceType.caption)
                                .foregroundStyle(TraceColor.textSecondary)
                        }
                        ForEach(baselineMetricIDs, id: \.self) { metricID in
                            let reading = session.metrics.first { $0.id == metricID }
                            HStack(spacing: TraceSpace.sm) {
                                Text(metricTitle(metricID))
                                    .frame(width: 84, alignment: .leading)
                                if let reading {
                                    Text("\(reading.before.formatted()) → \(reading.after.formatted()) \(reading.unit ?? "")")
                                        .monospacedDigit()
                                    Spacer()
                                    Text(reading.off ? "Off tolerance" : (reading.reliability?.capitalized ?? "Recorded"))
                                        .foregroundStyle(reading.off ? TraceColor.critical : TraceColor.textSecondary)
                                } else {
                                    Text(session.reliability == "reliable" ? "Missing" : "Not available")
                                        .foregroundStyle(TraceColor.textSecondary)
                                    Spacer()
                                }
                            }
                            .font(TraceType.caption)
                            .padding(.vertical, 3)
                        }
                    }
                    .padding(.vertical, TraceSpace.sm)
                    if session.id != visibleSessions.last?.id { Divider() }
                }
            }
            .padding(.top, TraceSpace.sm)
        }
        .font(TraceType.bodyMedium)
        .padding(TraceSpace.md)
        .background(TraceColor.elevated, in: RoundedRectangle(cornerRadius: TraceSpace.radius))
    }

    private var filters: some View {
        HStack(spacing: TraceSpace.sm) {
            Menu {
                Button("All projects") { selectedProjectIDs = nil }
                Divider()
                ForEach(store.projects) { project in
                    Toggle(project.displayName, isOn: projectBinding(project.id))
                }
            } label: {
                filterLabel(selectedProjectIDs.map { "Projects (\($0.count))" } ?? "All projects")
            }
            Picker("Period", selection: $period) {
                ForEach(InsightPeriod.allCases) { value in Text(value.title).tag(value) }
            }
            .pickerStyle(.menu)
            .fixedSize()
            Picker("Agent", selection: $selectedAgent) {
                Text("All agents").tag(String?.none)
                ForEach(agents, id: \.self) { agent in Text(agentTitle(agent)).tag(Optional(agent)) }
            }
            .pickerStyle(.menu)
            .fixedSize()
            Picker("Outcome", selection: $outcome) {
                ForEach(InsightOutcome.allCases) { value in Text(value.title).tag(value) }
            }
            .pickerStyle(.menu)
            .fixedSize()
            Spacer(minLength: 0)
            Text("\(visibleSessions.count) sessions")
                .font(TraceType.caption.monospacedDigit())
                .foregroundStyle(TraceColor.textSecondary)
        }
        .font(TraceType.caption)
        .padding(.horizontal, TraceSpace.sm)
        .padding(.vertical, 4)
        .background(TracePanelSurface(elevated: true))
        .clipShape(RoundedRectangle(cornerRadius: TraceSpace.radius, style: .continuous))
    }

    private func filterLabel(_ title: String) -> some View {
        HStack(spacing: 5) {
            Image(systemName: "line.3.horizontal.decrease")
            Text(title)
            Image(systemName: "chevron.down").font(.system(size: 9, weight: .semibold))
        }
        .foregroundStyle(TraceColor.textPrimary)
        .padding(.horizontal, 8)
        .padding(.vertical, 5)
        .background(TraceColor.surface, in: RoundedRectangle(cornerRadius: 6))
    }

    private func projectBinding(_ id: String) -> Binding<Bool> {
        Binding(
            get: { selectedProjectIDs?.contains(id) ?? true },
            set: { selected in
                let all = Set(store.projects.map(\.id))
                var selection = selectedProjectIDs ?? all
                if selected {
                    selection.insert(id)
                } else {
                    selection.remove(id)
                }
                selectedProjectIDs = selection == all ? nil : selection
            }
        )
    }

    @ViewBuilder
    private func readingChart(_ metricID: String) -> some View {
        let rows = visibleSessions.compactMap { session -> ReadingPoint? in
            guard let reading = session.metrics.first(where: { $0.id == metricID }) else { return nil }
            return ReadingPoint(id: session.id, date: session.date, before: reading.before, after: reading.after,
                                unit: reading.unit)
        }
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            Chart(rows) { point in
                BarMark(x: .value("Session date", point.date), y: .value("Before session", point.before))
                    .foregroundStyle(by: .value("Reading", "Before"))
                    .position(by: .value("Reading", "Before"))
                BarMark(x: .value("Session date", point.date), y: .value("After session", point.after))
                    .foregroundStyle(by: .value("Reading", "After"))
                    .position(by: .value("Reading", "After"))
            }
            .chartForegroundStyleScale(domain: ["Before", "After"], range: [TraceColor.textSecondary, TraceColor.brand])
            .chartLegend(position: .bottom, alignment: .leading, spacing: 14)
            .chartYAxisLabel(rows.first?.unit == "bytes" ? "Bytes" : rows.first?.unit == "percent" ? "%" : "Reading")
            .frame(height: 185)
            .accessibilityLabel("\(metricTitle(metricID)) readings at session start and end")

            if let latest = rows.last {
                Text("Latest: \(latest.before.formatted()) → \(latest.after.formatted()) \(latest.unit ?? "") · \(rows.count) sessions")
                    .font(TraceType.caption.monospacedDigit())
                    .foregroundStyle(TraceColor.textSecondary)
            } else {
                Text("No readings for this metric in the selected sessions.")
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textSecondary)
            }
        }
    }

    @ViewBuilder
    private func setupReadingChart() -> some View {
        let rows = visibleSessions.compactMap { session -> ReadingPoint? in
            guard let reading = session.dimensions.first(where: { $0.id == "Setup" }) else { return nil }
            return ReadingPoint(id: session.id, date: session.date, before: reading.beforeValue,
                                after: reading.afterValue, unit: reading.unit)
        }
        Chart(rows) { point in
            BarMark(x: .value("Session date", point.date), y: .value("Setup cues at start", point.before))
                .foregroundStyle(by: .value("Reading", "Before"))
                .position(by: .value("Reading", "Before"))
            BarMark(x: .value("Session date", point.date), y: .value("Setup cues at end", point.after))
                .foregroundStyle(by: .value("Reading", "After"))
                .position(by: .value("Reading", "After"))
        }
        .chartForegroundStyleScale(domain: ["Before", "After"], range: [TraceColor.textSecondary, TraceColor.brand])
        .chartLegend(position: .bottom, alignment: .leading, spacing: 14)
        .chartYAxisLabel("Cues")
        .frame(height: 185)
        .accessibilityLabel("Setup cue counts at session start and end; separate from the scored baseline")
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

    private func agentTitle(_ agent: String) -> String {
        AgentKind(rawValue: agent)?.title ?? agent.capitalized
    }
}

private struct InsightChartCard<Content: View>: View {
    let title: String
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            Text(title)
                .font(TraceType.section)
                .foregroundStyle(TraceColor.textPrimary)
            content
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .traceCard(elevated: true)
    }
}

private struct InsightSession: Identifiable {
    let id: String
    let sessionID: String
    let projectID: String
    let date: Date
    let agent: String
    let passed: Bool?
    let reliability: String?
    let ended: Bool
    let metrics: [SessionInsightMetric]
    let dimensions: [SessionInsightDimension]
    let stopped: Int
    let kept: Int
    let traceDirectTokens: Int?
    let traceContextTokens: Int?
    let outsideProjectBytes: Int?
    let outsideProjectLowerBound: Bool
}

private struct BaselineMetricPoint: Identifiable {
    let id: String
    let date: Date
    let metricID: String
    let status: BaselineMetricStatus
}

private enum BaselineMetricStatus: String, CaseIterable, Identifiable {
    case withinTolerance = "Within tolerance"
    case offTolerance = "Off tolerance"
    case partial = "Partial"
    case missing = "Missing"
    case unscored = "Unscored"

    var id: String { rawValue }
    var title: String { rawValue }
    var color: Color {
        switch self {
        case .withinTolerance: TraceColor.safe
        case .offTolerance: TraceColor.critical
        case .partial: TraceColor.caches
        case .missing, .unscored: TraceColor.textSecondary
        }
    }
}

private struct DailyOutcome: Identifiable {
    let id: Date
    let date: Date
    let returned: Int
    let off: Int
}

private struct ReadingPoint: Identifiable {
    let id: String
    let date: Date
    let before: Double
    let after: Double
    let unit: String?
}

private struct TrashReading: Identifiable {
    let id: String
    let date: Date
    let megabytes: Double
}

private struct FootprintReading: Identifiable {
    let id: String
    let date: Date
    let megabytes: Double
    let lowerBound: Bool
}

private enum InsightPeriod: String, CaseIterable, Identifiable {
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

private enum InsightOutcome: String, CaseIterable, Identifiable {
    case all, returned, off, partial, active, unscored
    var id: String { rawValue }
    var title: String {
        switch self {
        case .all: "All outcomes"
        case .returned: "Back to baseline"
        case .off: "Off baseline"
        case .partial: "Partial baseline"
        case .active: "In progress"
        case .unscored: "Unscored"
        }
    }
    func includes(_ session: InsightSession) -> Bool {
        switch self {
        case .all: true
        case .returned: session.ended && session.passed == true
        case .off: session.ended && session.passed == false
        case .partial: session.reliability == "partial"
        case .active: !session.ended
        case .unscored: session.ended && session.passed == nil && session.reliability != "partial"
        }
    }
}

struct HomeView: View {
    @ObservedObject var model: AppModel
    @State private var expandedProjectIDs = Set<String>()
    private var store: TraceStore { model.store }
    private var supervisor: SessionSupervisor { model.supervisor }

    private var trackedProjectsByRecentTraceChange: [ProjectIndexRow] {
        store.projects.enumerated().sorted { left, right in
            let leftDate = store.latestTraceChangeAtByProject[left.element.id]
            let rightDate = store.latestTraceChangeAtByProject[right.element.id]
            switch (leftDate, rightDate) {
            case (.some(let leftDate), .some(let rightDate)) where leftDate != rightDate:
                return leftDate > rightDate
            case (.some, .none):
                return true
            case (.none, .some):
                return false
            default:
                return left.offset < right.offset
            }
        }.map(\.element)
    }

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 14) {
                if let error = store.loadError {
                    TraceStatusBanner(kind: .error, title: "Could not load local files", detail: error,
                        primaryTitle: "Try again", primaryAction: { Task { await store.refreshAutomatically() } })
                }
                agentBanner

                trackedProjectsView
            }
            .padding(.horizontal, 20).padding(.vertical, 8)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .scrollIndicators(.never)
        .background(Color.clear)
    }

    @ViewBuilder
    private var trackedProjectsView: some View {
        if store.projects.isEmpty {
            VStack(spacing: 10) {
                Text("No tracked projects yet.")
                    .font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                Button("Add a project in Settings") {
                    model.openMain(to: .settings)
                }
                .font(TraceType.caption)
                .buttonStyle(.plain)
                .foregroundStyle(TraceColor.brand)
            }
            .frame(maxWidth: .infinity, minHeight: 180)
        } else {
            ForEach(trackedProjectsByRecentTraceChange) { project in
                ProjectItemsCard(
                    project: project,
                    items: store.items(for: project),
                    isExpanded: expansionBinding(for: project),
                    model: model
                )
            }
        }
    }

    private func expansionBinding(for project: ProjectIndexRow) -> Binding<Bool> {
        let projectID = project.id
        return Binding(
            get: { expandedProjectIDs.contains(projectID) },
            set: { expanded in
                if expanded {
                    expandedProjectIDs.insert(projectID)
                } else {
                    expandedProjectIDs.remove(projectID)
                }
            }
        )
    }

    @ViewBuilder
    private var agentBanner: some View {
        Group {
            if supervisor.isBusy {
                let needsAnswer = supervisor.pendingPermission != nil
                TraceStatusBanner(
                    kind: .working,
                    title: needsAnswer ? "Needs your answer" : "Working · \(model.activeRunLabel ?? "your projects")",
                    detail: supervisor.pendingPermission?.message ?? supervisor.statusDetail.ifEmpty("Working…"),
                    primaryTitle: needsAnswer ? "Allow once" : "Stop",
                    primaryAction: {
                        if needsAnswer {
                            Task { await supervisor.replyToPermission(allow: true) }
                        } else {
                            Task { await supervisor.cancel() }
                        }
                    },
                    secondaryTitle: needsAnswer ? "Reject" : nil,
                    secondaryAction: needsAnswer ? { Task { await supervisor.replyToPermission(allow: false) } } : nil,
                    tertiaryTitle: needsAnswer ? "Stop" : nil,
                    tertiaryAction: needsAnswer ? { Task { await supervisor.cancel() } } : nil
                )
            }
        }
        .frame(maxWidth: .infinity, minHeight: supervisor.isBusy ? 88 : 0,
               alignment: .top)
    }
}

struct ProjectDetailView: View {
    let project: ProjectIndexRow
    @ObservedObject var model: AppModel
    @State private var isExpanded = true

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: TraceSpace.lg) {
                VStack(alignment: .leading, spacing: TraceSpace.xs) {
                    Text(project.displayName)
                        .font(TraceType.screen)
                        .foregroundStyle(TraceColor.textPrimary)
                    if let path = project.roots?.first {
                        Text(path)
                            .font(TraceType.path)
                            .foregroundStyle(TraceColor.textSecondary)
                            .textSelection(.enabled)
                    }
                    HStack(spacing: TraceSpace.md) {
                    Label(project.projectMode.detailTitle, systemImage: project.projectMode == .recordOnly ? "eye" : "checkmark.shield")
                        if !project.detectedAgents.isEmpty {
                            Label(project.detectedAgents.map(\.title).joined(separator: ", "), systemImage: "terminal")
                        }
                    }
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textSecondary)
                    Text(project.projectMode.helpText)
                        .font(TraceType.body)
                        .foregroundStyle(TraceColor.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }

                ProjectItemsCard(
                    project: project,
                    items: model.store.items(for: project),
                    isExpanded: $isExpanded,
                    model: model
                )
            }
            .padding(TraceSpace.windowPad)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .scrollIndicators(.automatic)
        .background(TraceColor.canvas)
    }
}

private extension String {
    func ifEmpty(_ fallback: String) -> String {
        trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? fallback : self
    }
}

struct ProjectItemsCard: View {
    @Namespace private var itemIconNamespace
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    let project: ProjectIndexRow
    let items: [ItemInstruction]
    @ObservedObject var model: AppModel
    @Binding private var isExpanded: Bool
    @State private var showUnconfigureDialog = false
    @State private var showIgnoredItems = false
    @State private var confirmCleanupMode = false

    init(
        project: ProjectIndexRow,
        items: [ItemInstruction],
        isExpanded: Binding<Bool>,
        model: AppModel
    ) {
        self.project = project
        self.items = items
        _isExpanded = isExpanded
        self.model = model
    }

    private var selectedMode: ProjectMode {
        project.projectMode
    }

    private var ignoredCount: Int {
        model.suppressedItems(for: project).count
    }

    private var compactItems: [ItemInstruction] {
        var seenSymbols = Set<String>()
        return items.filter { item in
            let symbol = model.store.category(id: item.categoryId, for: project).symbol
            return seenSymbols.insert(symbol).inserted
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: isExpanded ? 14 : 0) {
            HStack(spacing: 10) {
                Button {
                    withAnimation(reduceMotion ? nil : .spring(response: 0.34, dampingFraction: 0.88)) {
                        isExpanded.toggle()
                    }
                } label: {
                    HStack(spacing: 10) {
                        HStack(spacing: 9) {
                            Text(project.displayName)
                                .font(TraceType.section)
                                .lineLimit(1)
                                .truncationMode(.tail)
                            if !isExpanded && !compactItems.isEmpty {
                                ViewThatFits(in: .horizontal) {
                                    ForEach((1...compactItems.count).reversed(), id: \.self) { visibleCount in
                                        HStack(spacing: 5) {
                                            ForEach(Array(compactItems.prefix(visibleCount))) { item in
                                                ItemGlyph(
                                                    item: item,
                                                    category: model.store.category(id: item.categoryId, for: project),
                                                    namespace: itemIconNamespace,
                                                    size: 18
                                                )
                                            }
                                            let hiddenItemCount = items.count - visibleCount
                                            if hiddenItemCount > 0 {
                                                Text("+\(hiddenItemCount)")
                                                    .font(TraceType.meta.monospacedDigit())
                                                    .foregroundStyle(TraceColor.textSecondary)
                                                    .accessibilityLabel("and \(hiddenItemCount) more items")
                                            }
                                        }
                                    }
                                }
                                .fixedSize(horizontal: true, vertical: false)
                                .transition(.opacity)
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        AgentLogosRow(agents: project.detectedAgents, size: 16)
                            .accessibilityHidden(true)
                        Image(systemName: "chevron.down")
                            .font(.system(size: 10, weight: .semibold))
                            .foregroundStyle(TraceColor.textSecondary.opacity(0.8))
                            .rotationEffect(.degrees(isExpanded ? 180 : 0))
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("\(project.displayName), items: \(items.map(\.name).joined(separator: ", "))")
                .accessibilityHint(isExpanded ? "Collapse project details" : "Expand project details")
                .accessibilityAddTraits(.isButton)

                Menu {
                    Section("Project mode") {
                        Toggle("Cleanup", isOn: Binding(
                            get: { selectedMode == .standard },
                            set: { enabled in
                                selectMode(enabled ? .standard : .recordOnly)
                            }
                        ))
                    }
                    Divider()
                    Button {
                        showIgnoredItems = true
                    } label: {
                        Label(
                            ignoredCount > 0 ? "Ignored items (\(ignoredCount))" : "Ignored items…",
                            systemImage: "eye.slash"
                        )
                    }
                    Button(role: .destructive) {
                        showUnconfigureDialog = true
                    } label: {
                        Label("Unconfigure from Trace", systemImage: "minus.circle")
                    }
                } label: {
                    Image(systemName: "ellipsis")
                        .font(.system(size: 13, weight: .semibold))
                        .foregroundStyle(TraceColor.textSecondary)
                        .frame(width: 20, height: 20)
                        .contentShape(Rectangle())
                }
                .menuStyle(.borderlessButton)
                .menuIndicator(.hidden)
            }

            if isExpanded {
                Group {
                    if items.isEmpty {
                        Text("No items recorded yet.")
                            .font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                    } else {
                        ForEach(items) { item in
                            ItemActionRow(item: item, project: project, model: model, iconNamespace: itemIconNamespace)
                        }
                    }
                }
                .transition(.asymmetric(
                    insertion: .opacity.combined(with: .move(edge: .top)),
                    removal: .opacity
                ))
            }
        }
        .padding(14).frame(maxWidth: .infinity, alignment: .leading)
        .background(TraceGlassCard())
        .task { await model.loadSuppressedItems(for: project) }
        .animation(reduceMotion ? nil : .spring(response: 0.34, dampingFraction: 0.88), value: isExpanded)
        .confirmationDialog(
            "Unconfigure \(project.displayName) from Trace?",
            isPresented: $showUnconfigureDialog,
            titleVisibility: .visible
        ) {
            Button("Unconfigure", role: .destructive) {
                Task {
                    await model.unconfigureProject(project)
                }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("This disables Trace by removing rules and hooks from the coding agents for \(project.displayName). Prior recorded memories are preserved in .trace/memory, and your project files and git history are completely untouched.")
        }
        .confirmationDialog(
            "Allow cleanup for \(project.displayName)?",
            isPresented: $confirmCleanupMode,
            titleVisibility: .visible
        ) {
            Button("Enable cleanup") {
                Task { await model.setProjectMode(.standard, for: project) }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("Clean up lets coding agents research the exact lifecycle, identity, consumers, and risks, then asks for your explicit yes before removal. Files move to Trash after safety and fingerprint checks. Record only previews complete, explicitly requested pre-existing changes as ‘Would retire’ with evidence and reason, but takes no disk or tool-managed action. Trace reviews resources created or changed by the task; baseline resources require your exact direction. Eligible session-owned processes still stop at session end in both modes. This app does not perform cleanup.")
        }
        .sheet(isPresented: $showIgnoredItems) {
            IgnoredItemsSheet(project: project, model: model)
        }
    }

    private func selectMode(_ newMode: ProjectMode) {
        guard newMode != selectedMode else { return }
        if newMode == .standard {
            confirmCleanupMode = true
        } else {
            Task { await model.setProjectMode(newMode, for: project) }
        }
    }

}

private struct IgnoredItemsSheet: View {
    let project: ProjectIndexRow
    @ObservedObject var model: AppModel
    @Environment(\.dismiss) private var dismiss
    @State private var isLoading = true

    private var entries: [SuppressedItems.Entry] {
        model.suppressedItems(for: project)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Text("Ignored items").font(TraceType.section)
                Spacer()
                Button("Done") { dismiss() }
                    .keyboardShortcut(.defaultAction)
            }
            Text("Trace skills skip these until you restore them. Memory history is kept.")
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
            if isLoading {
                ProgressView("Loading ignored items…")
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            } else if entries.isEmpty {
                Text("Nothing ignored.")
                    .font(TraceType.body)
                    .foregroundStyle(TraceColor.textSecondary)
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
            } else {
                List {
                    ForEach(entries) { entry in
                        HStack(alignment: .top, spacing: 12) {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(entry.displayName).font(TraceType.bodyMedium)
                                Text(entry.location)
                                    .font(TraceType.caption)
                                    .foregroundStyle(TraceColor.textSecondary)
                                    .lineLimit(2)
                            }
                            Spacer(minLength: 8)
                            Button("Restore") {
                                Task {
                                    await model.unsuppressItem(location: entry.location, whatID: entry.what_id, project: project)
                                }
                            }
                            .font(TraceType.meta)
                        }
                        .padding(.vertical, 2)
                    }
                }
                .listStyle(.plain)
            }
        }
        .padding(16)
        .frame(minWidth: 420, minHeight: 280)
        .task {
            await model.loadSuppressedItems(for: project)
            isLoading = false
        }
    }
}

private extension ItemCategory {
    var accent: Color {
        switch id {
        case "caches": return TraceColor.caches
        case "builds": return TraceColor.builds
        case "worktrees": return TraceColor.worktrees
        case "containers": return TraceColor.containers
        case "models": return TraceColor.models
        case "data": return TraceColor.textSecondary
        case "skills": return TraceColor.brand
        case "apps": return TraceColor.brandFlowStart
        case "tests": return TraceColor.review
        default: return TraceColor.textSecondary
        }
    }
}

private struct ItemActionRow: View {
    let item: ItemInstruction
    let project: ProjectIndexRow
    @ObservedObject var model: AppModel
    let iconNamespace: Namespace.ID
    @State private var confirmIgnore = false

    private var update: ItemMemoryUpdate? { model.itemUpdate?.item.id == item.id && model.itemUpdate?.project.id == project.id ? model.itemUpdate : nil }

    private var actionSummary: String {
        let action = item.action.trimmingCharacters(in: .whitespacesAndNewlines)
        let sentenceBoundary = try? NSRegularExpression(pattern: #"[.!?](?=\s+[A-Z])"#)
        func firstSentence(in text: String) -> (String, String?) {
            guard let sentenceBoundary,
                  let match = sentenceBoundary.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)),
                  let range = Range(match.range, in: text) else { return (text, nil) }
            return (String(text[..<range.upperBound]), String(text[range.upperBound...]).trimmingCharacters(in: .whitespacesAndNewlines))
        }

        let (first, remainder) = firstSentence(in: action)
        let statusPrefixes = ["removed on ", "deleted on ", "trashed on ", "none left.", "no items left.", "already removed."]
        let firstIsPastStatus = statusPrefixes.contains { first.lowercased().hasPrefix($0) }
        guard firstIsPastStatus, let remainder, !remainder.isEmpty else { return first }
        return firstSentence(in: remainder).0
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(alignment: .top, spacing: 12) {
                ItemGlyph(
                    item: item,
                    category: model.store.category(id: item.categoryId, for: project),
                    namespace: iconNamespace,
                    size: 18
                )
                .padding(.top, 2)
                VStack(alignment: .leading, spacing: 2) {
                    Text(item.name).font(TraceType.bodyMedium).lineLimit(2)
                    if let anchor = item.anchor, !anchor.isEmpty {
                        Text(anchor)
                            .font(TraceType.caption)
                            .foregroundStyle(TraceColor.textSecondary)
                            .lineLimit(1)
                    }
                    if item.memberPaths.count > 1 {
                        Text("\(item.memberPaths.count) locations")
                            .font(TraceType.caption)
                            .foregroundStyle(TraceColor.textSecondary)
                    }
                }
                .frame(width: 160, alignment: .leading)
                VStack(alignment: .leading, spacing: 6) {
                    Text(actionSummary)
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(TraceColor.textPrimary)
                        .lineLimit(nil)
                        .fixedSize(horizontal: false, vertical: true)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .accessibilityElement(children: .ignore)
                        .accessibilityLabel(item.action)
                    if let update {
                        if let error = update.error {
                            Text(error).font(TraceType.caption).foregroundStyle(TraceColor.review)
                        }
                        if update.busy {
                            Text("Updating memory with \(update.agent.title)…")
                                .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
                        }
                    }
                }.frame(maxWidth: .infinity, alignment: .leading)
                HStack(spacing: 8) {
                    if update?.busy == true {
                        ProgressView().controlSize(.small).accessibilityLabel("Updating memory for \(item.name)")
                        Button("Stop") { Task { await model.cancelItemUpdate() } }.font(TraceType.meta)
                    } else {
                        Button {
                            model.showItemMemory(item, project: project)
                        } label: {
                            TraceMemoryLedgerGlyph(saved: update?.saved == true, size: 14)
                        }
                        .accessibilityLabel("Read detailed memory for \(item.name)")
                        Button {
                            confirmIgnore = true
                        } label: {
                            Image(systemName: "minus.circle")
                                .font(.system(size: 13, weight: .semibold))
                                .frame(width: 16, height: 16)
                                .contentShape(Rectangle())
                        }
                        .accessibilityLabel("Ignore \(item.name)")
                        .disabled(model.supervisor.isBusy || model.itemUpdate?.busy == true)
                    }
                }
                .buttonStyle(.plain)
                .font(TraceType.meta)
                .foregroundStyle(TraceColor.brand)
                .fixedSize(horizontal: true, vertical: false)
                .layoutPriority(1)
            }
            .padding(.vertical, 4)
        }
        .confirmationDialog(
            "Ignore \(item.name)?",
            isPresented: $confirmIgnore,
            titleVisibility: .visible
        ) {
            Button("Ignore", role: .destructive) {
                Task { await model.suppressItem(item, project: project) }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("Trace will hide this row and skills will not investigate, propose, or Trash it. Restore anytime from Ignored items in the project menu.")
        }
    }
}

private struct ItemGlyph: View {
    let item: ItemInstruction
    let category: ItemCategory
    let namespace: Namespace.ID
    let size: CGFloat

    var body: some View {
        Image(systemName: category.symbol)
            .font(.system(size: 13, weight: .medium))
            .foregroundStyle(category.accent)
            .frame(width: size, height: size)
            .matchedGeometryEffect(id: item.id, in: namespace)
            .accessibilityLabel(item.name)
    }
}
