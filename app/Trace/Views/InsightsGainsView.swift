import SwiftUI

struct InsightsView: View {
    @ObservedObject var model: AppModel
    @State private var selectedProjectIDs: Set<String>?
    @State private var selectedAgent: String?
    @State private var period: GainPeriod = .ninetyDays
    @State private var cachedSnapshot: InsightsSnapshot?
    @State private var cachedAgents: [String] = []

    private var store: TraceStore { model.store }

    private var usesUnfilteredCLI: Bool {
        selectedProjectIDs == nil && selectedAgent == nil && period == .all
    }

    private var snapshot: InsightsSnapshot {
        cachedSnapshot ?? computeSnapshot()
    }

    private var agents: [String] {
        cachedAgents
    }

    private func computeSnapshot() -> InsightsSnapshot {
        if usesUnfilteredCLI, let insights = store.insights {
            return insights
        }
        return InsightsComposer.compose(
            projects: store.projects,
            sessionsByProject: store.sessionsByProject,
            activity: store.activity,
            selectedProjectIDs: selectedProjectIDs,
            selectedAgent: selectedAgent,
            periodCutoff: period.cutoff
        )
    }

    private func recomputeCache() {
        cachedSnapshot = computeSnapshot()
        cachedAgents = Array(Set(store.projects.flatMap { store.sessionsByProject[$0.id] ?? [] }
            .compactMap(\.agent).map(InsightsComposer.normalizeAgent)
            .filter { !$0.isEmpty && $0 != "unknown" })).sorted()
    }

    var body: some View {
        GeometryReader { proxy in
            let contentWidth = max(proxy.size.width - TraceSpace.windowPad * 2, 0)
            let isWide = contentWidth >= 680

            ScrollView {
                VStack(alignment: .leading, spacing: TraceSpace.md) {
                    if let error = store.loadError {
                        TraceStatusBanner(
                            kind: .error,
                            title: "Could not load local files",
                            detail: error,
                            primaryTitle: "Try again",
                            primaryAction: { Task { await store.refreshAutomatically() } },
                            secondaryTitle: "Open setup",
                            secondaryAction: { model.openSetup() }
                        )
                    }

                    if !snapshot.hasSessions && snapshot.kpis.isEmpty && store.insights == nil {
                        if store.loadError == nil {
                            if store.projects.isEmpty {
                                VStack(spacing: TraceSpace.md) {
                                    ContentUnavailableView(
                                        "Add your first project",
                                        systemImage: "folder.badge.plus",
                                        description: Text("Choose a project to connect it to your coding agents and start collecting project insights.")
                                    )
                                    Button {
                                        model.addNewProjectFromSidebar()
                                    } label: {
                                        Label("Add project", systemImage: "plus")
                                    }
                                    .buttonStyle(.borderedProminent)
                                    .tint(TraceColor.brand)
                                }
                                .frame(maxWidth: .infinity, maxHeight: .infinity)
                            } else {
                                ContentUnavailableView("No session records", systemImage: "clock")
                                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                            }
                        } else {
                            ContentUnavailableView(
                                "Insights unavailable",
                                systemImage: "chart.xyaxis.line",
                                description: Text("Trace could not load its current data. Use Try again above to refresh.")
                            )
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                        }
                    } else {
                        kpiStrip(snapshot.displayKPIs, isWide: isWide)

                        if isWide {
                            HStack(alignment: .top, spacing: TraceSpace.md) {
                                visualColumn(snapshot, fillHeight: true)
                                    .frame(width: min(max(contentWidth * 0.36, 260), 480))
                                    .frame(maxHeight: .infinity, alignment: .top)
                                recentOutcomes(snapshot.recent, fillHeight: true)
                                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
                            }
                            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
                        } else {
                            VStack(alignment: .leading, spacing: TraceSpace.md) {
                                visualColumn(snapshot, fillHeight: false)
                                recentOutcomes(snapshot.recent, fillHeight: false)
                            }
                            .frame(maxWidth: .infinity, alignment: .topLeading)
                        }
                    }
                }
                .padding(.horizontal, TraceSpace.windowPad)
                .padding(.vertical, TraceSpace.md)
                .frame(width: proxy.size.width, alignment: .topLeading)
                .frame(minHeight: proxy.size.height, alignment: .top)
            }
        }
        .scrollIndicators(.never)
        .background(TraceColor.canvas)
        .navigationTitle("Insights")
        .toolbarBackground(TraceColor.canvas, for: .windowToolbar)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                HStack(spacing: TraceSpace.md) {
                    filterMenus
                }
            }
            .hideSharedToolbarBackground()
        }
        .onAppear { recomputeCache() }
        .onChange(of: selectedProjectIDs) { _, _ in recomputeCache() }
        .onChange(of: selectedAgent) { _, _ in recomputeCache() }
        .onChange(of: period) { _, _ in recomputeCache() }
        .onChange(of: store.insights) { _, _ in recomputeCache() }
        .onChange(of: store.sessionsByProject) { _, _ in recomputeCache() }
        .onChange(of: store.activity) { _, _ in recomputeCache() }
        .onChange(of: store.projects.map(\.id)) { _, ids in
            guard var selected = selectedProjectIDs else {
                recomputeCache()
                return
            }
            selected.formIntersection(Set(ids))
            selectedProjectIDs = selected == Set(ids) ? nil : selected
            recomputeCache()
        }
    }

    // MARK: - Filters (toolbar, matching design)

    @ViewBuilder
    private var filterMenus: some View {
        Menu {
            Button("All projects") { selectedProjectIDs = nil }
            Divider()
            ForEach(store.projects) { project in
                Toggle(project.displayName, isOn: projectBinding(project.id))
            }
        } label: {
            FilterControlLabel(title: projectFilterTitle, symbol: "folder")
        }
        .menuStyle(.borderlessButton)
        .menuIndicator(.hidden)
        .accessibilityLabel("Project filter")
        .accessibilityValue(projectFilterTitle)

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
    }

    private var projectFilterTitle: String {
        guard let selectedProjectIDs else { return "All projects" }
        if selectedProjectIDs.count == 1, let id = selectedProjectIDs.first {
            return store.projects.first(where: { $0.id == id })?.displayName ?? id
        }
        return "\(selectedProjectIDs.count) projects"
    }

    private func projectBinding(_ id: String) -> Binding<Bool> {
        Binding(get: { selectedProjectIDs?.contains(id) ?? true }) { selected in
            let all = Set(store.projects.map(\.id))
            var selection = selectedProjectIDs ?? all
            if selected { selection.insert(id) } else { selection.remove(id) }
            selectedProjectIDs = selection == all ? nil : selection
        }
    }

    // MARK: - KPI strip

    private func kpiStrip(_ metrics: [InsightsSnapshot.KPI], isWide: Bool) -> some View {
        Group {
            if isWide {
                HStack(alignment: .top, spacing: TraceSpace.md) {
                    ForEach(metrics) { metric in
                        InsightKPICard(metric: metric)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
            } else {
                LazyVGrid(
                    columns: [GridItem(.flexible()), GridItem(.flexible())],
                    spacing: TraceSpace.md
                ) {
                    ForEach(metrics) { metric in
                        InsightKPICard(metric: metric)
                    }
                }
            }
        }
    }

    // MARK: - Visual column + table

    @ViewBuilder
    private func visualColumn(_ snapshot: InsightsSnapshot, fillHeight: Bool) -> some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            BaselineHealthCard(baseline: snapshot.displayBaseline)
            AgentBreakdownCard(agents: snapshot.agents, fillHeight: fillHeight)
        }
        .frame(maxHeight: fillHeight ? .infinity : nil, alignment: .top)
    }

    private func recentOutcomes(_ rows: [InsightsSnapshot.SessionOutcome], fillHeight: Bool) -> some View {
        VStack(spacing: 0) {
            HStack(alignment: .firstTextBaseline) {
                Text("Recent Session Outcomes")
                    .font(TraceType.section)
                    .foregroundStyle(TraceColor.textPrimary)
                Spacer(minLength: 0)
                Text(rows.isEmpty ? "No sessions" : "Last \(rows.count) sessions")
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textSecondary)
            }
            .padding(.horizontal, TraceSpace.md)
            .padding(.vertical, TraceSpace.md)

            Divider().overlay(TraceColor.line)

            SessionOutcomeHeader()
            if rows.isEmpty {
                Text("No completed sessions in this filter.")
                    .font(TraceType.body)
                    .foregroundStyle(TraceColor.textSecondary)
                    .padding(TraceSpace.lg)
                    .frame(maxWidth: .infinity, alignment: .leading)
            } else {
                ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
                    SessionOutcomeRow(row: row)
                    if index < rows.count - 1 {
                        Divider().overlay(TraceColor.line)
                    }
                }
            }
            if fillHeight {
                Spacer(minLength: 0)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: fillHeight ? .infinity : nil, alignment: .topLeading)
        .background(TracePanelSurface(radius: 12))
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

// MARK: - Cards

private struct InsightKPICard: View {
    let metric: InsightsSnapshot.KPI

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            HStack(spacing: TraceSpace.sm) {
                Image(systemName: metric.symbol)
                    .font(.system(size: 14, weight: .semibold))
                    .foregroundStyle(TraceColor.textSecondary)
                    .accessibilityHidden(true)
                Text(metric.title)
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textPrimary)
                    .lineLimit(1)
            }

            HStack(alignment: .firstTextBaseline, spacing: TraceSpace.xs) {
                Text(metric.value)
                    .font(.system(size: 26, weight: .semibold).monospacedDigit())
                    .foregroundStyle(TraceColor.textPrimary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.75)
                Text(metric.unit)
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textSecondary)
                    .lineLimit(1)
            }

            Text(metric.detail)
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
                .lineLimit(1)
        }
        .padding(TraceSpace.md)
        .frame(maxWidth: .infinity, minHeight: 108, alignment: .leading)
        .background(TracePanelSurface(radius: 12))
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(metric.accessibility)
        .accessibilityValue([metric.value, metric.unit, metric.detail].joined(separator: ", "))
        .accessibilityHint(metric.id == "trash" ? "Moved to Trash is not a measurement of free space gained." : "")
    }
}

private struct BaselineHealthCard: View {
    let baseline: InsightsSnapshot.BaselineHealth

    var body: some View {
        HStack(spacing: TraceSpace.lg) {
            ZStack {
                Circle()
                    .stroke(TraceColor.elevated, lineWidth: 10)
                Circle()
                    .trim(from: 0, to: CGFloat(baseline.percent) / 100)
                    .stroke(
                        baseline.isHealthy ? TraceColor.safe : TraceColor.review,
                        style: StrokeStyle(lineWidth: 10, lineCap: .round)
                    )
                    .rotationEffect(.degrees(-90))
                Text("\(baseline.percent)%")
                    .font(.system(size: 18, weight: .bold).monospacedDigit())
                    .foregroundStyle(TraceColor.textPrimary)
            }
            .frame(width: 88, height: 88)
            .accessibilityHidden(true)

            VStack(alignment: .leading, spacing: TraceSpace.xs) {
                Text("Mac Idle Baseline")
                    .font(TraceType.section)
                    .foregroundStyle(TraceColor.textPrimary)
                Text(baseline.subtitle)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
                    .fixedSize(horizontal: false, vertical: true)
                Text(baseline.isHealthy ? "Healthy" : "Needs review")
                    .font(TraceType.caption)
                    .foregroundStyle(baseline.isHealthy ? TraceColor.safe : TraceColor.review)
            }
            Spacer(minLength: 0)
        }
        .padding(TraceSpace.lg)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(TracePanelSurface(radius: 12))
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Mac Idle Baseline")
        .accessibilityValue("\(baseline.percent) percent. \(baseline.subtitle). \(baseline.isHealthy ? "Healthy" : "Needs review")")
    }
}

private struct AgentBreakdownCard: View {
    let agents: [InsightsSnapshot.AgentBreakdown]
    var fillHeight = false

    private var maxSessions: Int {
        max(agents.map(\.sessionCount).max() ?? 1, 1)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            Text("Sessions by Coding Agent")
                .font(TraceType.section)
                .foregroundStyle(TraceColor.textPrimary)

            if agents.isEmpty {
                Text("No completed agent sessions in this filter.")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
            } else {
                ForEach(agents) { agent in
                    HStack(alignment: .center, spacing: TraceSpace.sm) {
                        if let kind = agent.kind {
                            CodingAgentLogoView(agent: kind, size: 18)
                        } else {
                            Image(systemName: "cpu")
                                .font(.system(size: 14, weight: .medium))
                                .foregroundStyle(TraceColor.textSecondary)
                                .frame(width: 18, height: 18)
                        }

                        VStack(alignment: .leading, spacing: 4) {
                            HStack {
                                Text(agent.title)
                                    .font(TraceType.caption)
                                    .foregroundStyle(TraceColor.textPrimary)
                                Spacer(minLength: 0)
                                Text(agent.meta)
                                    .font(TraceType.caption)
                                    .foregroundStyle(TraceColor.textSecondary)
                                    .lineLimit(1)
                            }
                            GeometryReader { geo in
                                ZStack(alignment: .leading) {
                                    Capsule().fill(TraceColor.elevated)
                                    Capsule()
                                        .fill(TraceColor.textPrimary.opacity(0.75))
                                        .frame(width: max(8, geo.size.width * CGFloat(agent.sessionCount) / CGFloat(maxSessions)))
                                }
                            }
                            .frame(height: 6)
                        }
                    }
                    .accessibilityElement(children: .ignore)
                    .accessibilityLabel(agent.title)
                    .accessibilityValue(agent.meta)
                }
            }
            if fillHeight {
                Spacer(minLength: 0)
            }
        }
        .padding(TraceSpace.lg)
        .frame(maxWidth: .infinity, maxHeight: fillHeight ? .infinity : nil, alignment: .topLeading)
        .background(TracePanelSurface(radius: 12))
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
    }
}

private struct SessionOutcomeHeader: View {
    var body: some View {
        HStack(spacing: TraceSpace.sm) {
            Text("Project").frame(maxWidth: .infinity, alignment: .leading)
            Text("Agent").frame(width: 110, alignment: .leading)
            Text("Outcome").frame(width: 88, alignment: .leading)
            Text("Impact").frame(width: 72, alignment: .trailing)
            Text("When").frame(width: 72, alignment: .trailing)
        }
        .font(TraceType.caption)
        .foregroundStyle(TraceColor.textSecondary)
        .padding(.horizontal, TraceSpace.md)
        .padding(.vertical, TraceSpace.sm)
    }
}

private struct SessionOutcomeRow: View {
    let row: InsightsSnapshot.SessionOutcome

    var body: some View {
        HStack(spacing: TraceSpace.sm) {
            HStack(spacing: 6) {
                Image(systemName: "folder")
                    .font(.system(size: 11, weight: .medium))
                    .foregroundStyle(TraceColor.textSecondary)
                    .accessibilityHidden(true)
                Text(row.projectName)
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textPrimary)
                    .lineLimit(1)
            }
            .frame(maxWidth: .infinity, alignment: .leading)

            HStack(spacing: 6) {
                if let kind = AgentKind(rawValue: row.agentKey) {
                    CodingAgentLogoView(agent: kind, size: 14)
                    Text(row.agentTitle)
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.textPrimary)
                        .lineLimit(1)
                } else {
                    Text(row.agentKey == "unknown" ? "—" : row.agentTitle)
                        .font(TraceType.caption)
                        .foregroundStyle(row.agentKey == "unknown" ? TraceColor.textSecondary : TraceColor.textPrimary)
                        .lineLimit(1)
                }
            }
            .frame(width: 110, alignment: .leading)

            OutcomeBadge(outcome: row.outcome)
                .frame(width: 88, alignment: .leading)

            Text(row.impact)
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textPrimary)
                .frame(width: 72, alignment: .trailing)
                .lineLimit(1)

            Text(row.whenLabel)
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
                .frame(width: 72, alignment: .trailing)
                .lineLimit(1)
        }
        .padding(.horizontal, TraceSpace.md)
        .padding(.vertical, 10)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(row.projectName), \(row.agentTitle), \(row.outcome.rawValue), \(row.impact), \(row.whenLabel)")
    }
}

private struct OutcomeBadge: View {
    let outcome: InsightsSnapshot.Outcome

    var body: some View {
        Text(outcome.rawValue)
            .font(TraceType.caption)
            .foregroundStyle(outcome == .restored ? TraceColor.safe : TraceColor.review)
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
        .padding(.horizontal, 4)
        .padding(.vertical, 4)
        .contentShape(Rectangle())
    }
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
