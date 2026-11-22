import AppKit
import SwiftUI

struct HomeView: View {
    @ObservedObject var model: AppModel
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

                switch model.homeSection {
                case .projects:
                    trackedProjectsView
                case .insights:
                    ResourceInsightsView(store: store)
                }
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
                    model.showSettingsWindow = true
                }
                .font(TraceType.caption)
                .buttonStyle(.plain)
                .foregroundStyle(TraceColor.brand)
            }
            .frame(maxWidth: .infinity, minHeight: 180)
        } else {
            ForEach(Array(trackedProjectsByRecentTraceChange.enumerated()), id: \.element.id) { entry in
                let (index, project) = entry
                ProjectItemsCard(
                    project: project,
                    items: store.itemsByProject[project.id] ?? [],
                    agent: AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor,
                    model: model,
                    startsExpanded: index == 0
                )
            }
        }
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

private extension String {
    func ifEmpty(_ fallback: String) -> String {
        trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? fallback : self
    }
}

private struct ProjectItemsCard: View {
    @Namespace private var itemIconNamespace
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    let project: ProjectIndexRow
    let items: [ItemInstruction]
    let agent: AgentKind
    @ObservedObject var model: AppModel
    @State private var showUnconfigureDialog = false
    @State private var showIgnoredItems = false
    @State private var confirmCleanupMode = false
    @State private var isExpanded: Bool

    init(
        project: ProjectIndexRow,
        items: [ItemInstruction],
        agent: AgentKind,
        model: AppModel,
        startsExpanded: Bool = false
    ) {
        self.project = project
        self.items = items
        self.agent = agent
        self.model = model
        _isExpanded = State(initialValue: startsExpanded)
    }

    private var selectedMode: ProjectMode {
        project.projectMode
    }

    private var ignoredCount: Int {
        model.suppressedItems(for: project).count
    }

    private var compactItems: [ItemInstruction] {
        var seenSymbols = Set<String>()
        let projectRoot = model.store.projectRoot(for: project)
        return items.filter { item in
            let symbol = CategoryRegistry.category(id: item.categoryId, projectRoot: projectRoot).symbol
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
                            if !isExpanded && !items.isEmpty {
                                ViewThatFits(in: .horizontal) {
                                    ForEach((1...compactItems.count).reversed(), id: \.self) { visibleCount in
                                        HStack(spacing: 5) {
                                            ForEach(Array(compactItems.prefix(visibleCount))) { item in
                                                ItemGlyph(
                                                    item: item,
                                                    projectRoot: model.store.projectRoot(for: project),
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
                                .transition(.opacity)
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading)
                        Spacer(minLength: 8)
                        AgentLogosRow(agents: project.detectedAgents, size: 16)
                            .accessibilityHidden(true)
                        SessionScoreBadge(
                            session: model.store.latestSession(for: project.id),
                            showsEmptyState: !isExpanded
                        )
                        Image(systemName: "chevron.down")
                            .font(.system(size: 10, weight: .semibold))
                            .foregroundStyle(TraceColor.textSecondary.opacity(0.8))
                            .rotationEffect(.degrees(isExpanded ? 180 : 0))
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel("\(project.displayName), \(model.store.latestSession(for: project.id)?.baselineLabel ?? "No sessions yet"), items: \(items.map(\.name).joined(separator: ", "))")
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
                        .help("When checked, coding agents may move approved disk items to Trash. Session-owned workloads stop when the session ends.")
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
                .help("Project options")
            }

            if isExpanded {
                Group {
                    SessionLead(
                        project: project,
                        session: model.store.latestSession(for: project.id),
                        outsideReclaimed: model.store.activity.reclaimedByProject[ActivitySummary.outsideProjectId],
                        model: model
                    )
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
            "Allow cleanup with consent for \(project.displayName)?",
            isPresented: $confirmCleanupMode,
            titleVisibility: .visible
        ) {
            Button("Enable cleanup with consent") {
                model.setProjectMode(.standard, for: project)
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("Coding agents may move disk items to Trash after you approve that path, or when an exact path and fingerprint are already approved. Session-owned workloads stop when the session ends. This app does not Trash. Record only never Trashes—agents only find, decide, and fill Item / Actions.")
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
            model.setProjectMode(newMode, for: project)
        }
    }

}

private struct IgnoredItemsSheet: View {
    let project: ProjectIndexRow
    @ObservedObject var model: AppModel
    @Environment(\.dismiss) private var dismiss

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
            if entries.isEmpty {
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
                                model.unsuppressItem(location: entry.location, whatID: entry.what_id, project: project)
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
                    projectRoot: model.store.projectRoot(for: project),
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
                            .help(anchor)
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
                        .help("Ignore this item — Trace skills will stop acting on it")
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
                model.suppressItem(item, project: project)
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("Trace will hide this row and skills will not investigate, propose, or Trash it. Restore anytime from Ignored items in the project menu.")
        }
    }
}

private struct ItemGlyph: View {
    let item: ItemInstruction
    let projectRoot: String
    let namespace: Namespace.ID
    let size: CGFloat

    private var category: ItemCategory {
        CategoryRegistry.category(id: item.categoryId, projectRoot: projectRoot)
    }

    var body: some View {
        Image(systemName: category.symbol)
            .font(.system(size: 13, weight: .medium))
            .foregroundStyle(category.accent)
            .frame(width: size, height: size)
            .matchedGeometryEffect(id: item.id, in: namespace)
            .help(item.name)
            .accessibilityLabel(item.name)
    }
}

private struct SessionScoreBadge: View {
    let session: SessionRecord?
    var showsEmptyState: Bool = true

    var body: some View {
        if let session {
            let passed = session.health?.passed == true
            let score = session.health?.score
            HStack(spacing: 6) {
                ZStack {
                    Circle()
                        .stroke(TraceColor.line.opacity(0.45), lineWidth: 2.5)
                    Circle()
                        .trim(from: 0, to: CGFloat(score ?? 0) / 100)
                        .stroke(passed ? TraceColor.safe : TraceColor.review, style: StrokeStyle(lineWidth: 2.5, lineCap: .round))
                        .rotationEffect(.degrees(-90))
                    Text(score.map(String.init) ?? "–")
                        .font(.system(size: 8, weight: .bold, design: .rounded).monospacedDigit())
                        .foregroundStyle(TraceColor.textPrimary)
                }
                .frame(width: 26, height: 26)
                Text(session.baselineLabel)
                    .help(session.health?.reason ?? session.baselineLabel)
                    .font(TraceType.meta)
                    .foregroundStyle(passed ? TraceColor.safe : TraceColor.textSecondary)
                    .lineLimit(1)
            }
            .accessibilityElement(children: .combine)
            .accessibilityLabel(session.baselineLabel)
        } else if showsEmptyState {
            Text("No sessions yet")
                .font(TraceType.meta)
                .foregroundStyle(TraceColor.textSecondary)
                .lineLimit(1)
                .accessibilityLabel("No sessions yet")
        }
    }
}

private struct SessionLead: View {
    let project: ProjectIndexRow
    let session: SessionRecord?
    let outsideReclaimed: ActivitySummary.ReclaimedTotal?
    @ObservedObject var model: AppModel
    @State private var openChip: String?
    @State private var copied = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let session {
                HStack(spacing: 8) {
                    AgentLogosRow(agents: [AgentKind(rawValue: session.agent ?? "") ?? .cursor], size: 18)
                    Text(session.baselineLabel)
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(session.health?.passed == true ? TraceColor.safe : TraceColor.textPrimary)
                    if let tokens = session.tokens {
                        Text(tokens.label)
                            .font(TraceType.meta.monospacedDigit())
                            .foregroundStyle(TraceColor.textSecondary)
                            .lineLimit(1)
                    }
                }
                chipRow(session)
                if let openChip, let chip = session.dimensions?.ordered.first(where: { $0.0 == openChip })?.1, chip.off {
                    Text(chip.detail?.isEmpty == false ? chip.detail! : "Still off the baseline.")
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.review)
                }
                outsideChip(session)
                stoppedRows(session)
            } else {
                HStack(spacing: 8) {
                    AgentLogosRow(agents: [project.detectedAgents.first ?? .cursor], size: 18)
                    Text("No sessions yet")
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(TraceColor.textPrimary)
                }
                .accessibilityElement(children: .combine)
                .accessibilityLabel("No sessions yet")
            }
        }
    }

    private func chipRow(_ session: SessionRecord) -> some View {
        HStack(spacing: 6) {
            ForEach(session.dimensions?.ordered ?? [], id: \.0) { name, chip in
                Button {
                    openChip = chip.off && openChip != name ? name : nil
                } label: {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(name)
                            .font(TraceType.meta)
                        Text("\(chip.beforeText) → \(chip.afterText)")
                            .font(TraceType.meta.monospacedDigit())
                            .lineLimit(1)
                    }
                    .padding(.horizontal, 8)
                    .padding(.vertical, 5)
                    .background(
                        RoundedRectangle(cornerRadius: 8, style: .continuous)
                            .fill((chip.off ? TraceColor.review : TraceColor.safe).opacity(0.16))
                    )
                    .foregroundStyle(chip.off ? TraceColor.review : TraceColor.safe)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("\(name), \(chip.beforeText) to \(chip.afterText)\(chip.off ? ", off baseline" : "")")
            }
        }
    }

    private func outsideChip(_ session: SessionRecord) -> some View {
        let outside = session.outside_project
        let reclaimed = outsideReclaimed
        let text: String = {
            if let outside, outside.bytes != nil || outside.lower_bound == true {
                return outside.label
            }
            if let reclaimed {
                let bytes = ByteCountFormatter.string(fromByteCount: reclaimed.bytes, countStyle: .file)
                return reclaimed.unknownCount > 0 ? "≥ \(bytes)" : bytes
            }
            return "0 bytes"
        }()
        return HStack(spacing: 6) {
            Image(systemName: "externaldrive")
                .font(.system(size: 11, weight: .semibold))
            Text("Outside project")
                .font(TraceType.meta)
            Text(text)
                .font(TraceType.meta.monospacedDigit())
        }
        .foregroundStyle(TraceColor.textSecondary)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Outside project storage \(text)")
    }

    @ViewBuilder
    private func stoppedRows(_ session: SessionRecord) -> some View {
        let rows = session.stopped ?? []
        if !rows.isEmpty {
            ForEach(rows) { stop in
                HStack(alignment: .top, spacing: 8) {
                    Image(systemName: "stop.circle.fill")
                        .foregroundStyle(TraceColor.review)
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Stopped by Trace")
                            .font(TraceType.bodyMedium)
                        Text(stop.identityLabel)
                            .font(TraceType.caption)
                            .foregroundStyle(TraceColor.textSecondary)
                            .lineLimit(2)
                    }
                    Spacer(minLength: 8)
                    Button(copied ? "Copied" : "Restart") {
                        let command = stop.restartCommand
                        guard !command.isEmpty else { return }
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(command, forType: .string)
                        copied = true
                    }
                    .buttonStyle(.plain)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.brand)
                    Button("Always keep") {
                        let kind = stop.identity?.kind ?? "process"
                        model.keepWorkloadKind(kind, project: project)
                    }
                    .buttonStyle(.plain)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.brand)
                }
            }
        }
    }
}
