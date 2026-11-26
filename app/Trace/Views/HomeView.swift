import AppKit
import Charts
import SwiftUI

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
            VStack(alignment: .leading, spacing: TraceSpace.md) {
                ProjectItemsCard(
                    project: project,
                    items: model.store.items(for: project),
                    isExpanded: $isExpanded,
                    model: model,
                    showsProjectTitle: false,
                    showsCardSurface: false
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
    private let showsProjectTitle: Bool
    private let showsCardSurface: Bool
    @State private var showUnconfigureDialog = false
    @State private var showIgnoredItems = false
    @State private var confirmCleanupMode = false
    @State private var showProjectInfo = false

    init(
        project: ProjectIndexRow,
        items: [ItemInstruction],
        isExpanded: Binding<Bool>,
        model: AppModel,
        showsProjectTitle: Bool = true,
        showsCardSurface: Bool = true
    ) {
        self.project = project
        self.items = items
        _isExpanded = isExpanded
        self.model = model
        self.showsProjectTitle = showsProjectTitle
        self.showsCardSurface = showsCardSurface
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
        VStack(alignment: .leading, spacing: isExpanded ? (showsCardSurface ? 14 : TraceSpace.xs) : 0) {
            HStack(spacing: 10) {
                if showsProjectTitle {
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
                } else {
                    Spacer(minLength: 0)
                    Button {
                        showProjectInfo = true
                    } label: {
                        Image(systemName: "info.circle")
                            .font(.system(size: 14, weight: .medium))
                            .frame(width: TraceSpace.hit, height: TraceSpace.hit)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .foregroundStyle(TraceColor.textSecondary)
                    .accessibilityLabel("Project details")
                    .popover(isPresented: $showProjectInfo, arrowEdge: .top) {
                        ProjectInfoPopover(project: project)
                    }
                }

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
                if items.isEmpty {
                    Text("No items recorded yet.")
                        .font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                } else {
                    ForEach(Array(items.enumerated()), id: \.element.id) { index, item in
                        ItemActionRow(item: item, project: project, model: model, iconNamespace: itemIconNamespace)
                        if !showsCardSurface && index < items.count - 1 {
                            Divider().padding(.leading, TraceSpace.xxl)
                        }
                    }
                    .transition(.asymmetric(
                        insertion: .opacity.combined(with: .move(edge: .top)),
                        removal: .opacity
                    ))
                }
            }
        }
        .padding(showsCardSurface ? 14 : 0)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background {
            if showsCardSurface { TraceGlassCard() }
        }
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

private struct ProjectInfoPopover: View {
    let project: ProjectIndexRow

    private var agentNames: String {
        let names = project.detectedAgents.map(\.title)
        return names.isEmpty ? "None configured" : names.joined(separator: ", ")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            Text(project.displayName)
                .font(TraceType.section)
                .foregroundStyle(TraceColor.textPrimary)
                .accessibilityAddTraits(.isHeader)

            if let path = project.roots?.first {
                Text(path)
                    .font(TraceType.path)
                    .foregroundStyle(TraceColor.textSecondary)
                    .textSelection(.enabled)
                    .fixedSize(horizontal: false, vertical: true)
            }

            Divider()

            VStack(alignment: .leading, spacing: TraceSpace.xs) {
                Label(project.projectMode.title,
                      systemImage: project.projectMode == .recordOnly ? "eye" : "checkmark.shield")
                    .font(TraceType.bodyMedium)
                    .foregroundStyle(TraceColor.textPrimary)
                Text(project.projectMode.helpText)
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textSecondary)
                    .fixedSize(horizontal: false, vertical: true)
            }

            Text("Agents: \(agentNames)")
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
        }
        .padding(TraceSpace.lg)
        .frame(width: 320, alignment: .leading)
        .background(TraceColor.canvas)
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
