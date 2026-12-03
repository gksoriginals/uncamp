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
    @Namespace private var itemIconNamespace
    @State private var selectedItemID: String?
    @State private var showInspector = true
    @State private var showIgnoredItems = false
    @State private var confirmCleanupMode = false

    private var items: [ResourceGuidance] { model.store.items(for: project) }

    private var selectedItem: ResourceGuidance? {
        items.first(where: { $0.id == selectedItemID }) ?? items.first
    }

    private var selectedMode: ProjectMode { project.projectMode }

    private var pathLabel: String {
        guard let path = project.roots?.first else { return project.id }
        if path.hasPrefix(NSHomeDirectory()) {
            return "~" + path.dropFirst(NSHomeDirectory().count)
        }
        return path
    }

    private var ignoredCount: Int { model.suppressedItems(for: project).count }

    var body: some View {
        GeometryReader { windowProxy in
            HStack(spacing: 0) {
                GeometryReader { scrollProxy in
                    ScrollView {
                        VStack(alignment: .leading, spacing: TraceSpace.md) {
                            agentsStrip
                            resourceRows
                        }
                        .padding(TraceSpace.windowPad)
                        .frame(width: scrollProxy.size.width, alignment: .topLeading)
                        .frame(minHeight: scrollProxy.size.height, alignment: .top)
                    }
                    .scrollIndicators(.automatic)
                }

                if showInspector {
                    Divider().overlay(TraceColor.line)
                    ResourceInspectorPanel(
                        project: project,
                        item: selectedItem,
                        model: model
                    )
                    .frame(width: min(max(windowProxy.size.width * 0.28, 280), 420))
                    .transition(.move(edge: .trailing).combined(with: .opacity))
                }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(TraceColor.canvas)
        .navigationTitle(project.displayName)
        .toolbarBackground(TraceColor.canvas, for: .windowToolbar)
        .toolbar {
            ToolbarItem(placement: .primaryAction) {
                HStack(spacing: TraceSpace.md) {
                    Picker("Project mode", selection: modeBinding) {
                        Text("Record Only").tag(ProjectMode.recordOnly)
                        Text("Cleanup").tag(ProjectMode.standard)
                    }
                    .pickerStyle(.segmented)
                    .frame(width: 168)
                    .accessibilityLabel("Project mode")

                    Button {
                        withAnimation(.easeInOut(duration: 0.18)) { showInspector.toggle() }
                    } label: {
                        Label("Inspector", systemImage: "sidebar.trailing")
                    }
                    .foregroundStyle(showInspector ? TraceColor.textPrimary : TraceColor.textSecondary)
                    .accessibilityLabel("Inspector")
                    .accessibilityValue(showInspector ? "Visible" : "Hidden")
                }
            }
            .hideSharedToolbarBackground()
        }
        .task {
            await model.loadSuppressedItems(for: project)
            if selectedItemID == nil { selectedItemID = items.first?.id }
        }
        .onChange(of: items.map(\.id)) { _, ids in
            if let selectedItemID, ids.contains(selectedItemID) { return }
            selectedItemID = ids.first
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

    private var modeBinding: Binding<ProjectMode> {
        Binding(
            get: { selectedMode },
            set: { newMode in
                guard newMode != selectedMode else { return }
                if newMode == .standard {
                    confirmCleanupMode = true
                } else {
                    Task { await model.setProjectMode(newMode, for: project) }
                }
            }
        )
    }

    private var agentsStrip: some View {
        HStack(spacing: TraceSpace.sm) {
            Text("Agents")
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
                .lineLimit(1)
                .fixedSize(horizontal: true, vertical: false)
            if project.detectedAgents.isEmpty {
                Text("None configured")
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.textSecondary)
                    .lineLimit(1)
                    .fixedSize(horizontal: true, vertical: false)
                Spacer(minLength: 0)
            } else {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: TraceSpace.sm) {
                        ForEach(project.detectedAgents) { agent in
                            HStack(spacing: 6) {
                                CodingAgentLogoView(agent: agent, size: 14)
                                Text(agent.title)
                                    .font(TraceType.caption)
                                    .foregroundStyle(TraceColor.textPrimary)
                                    .lineLimit(1)
                            }
                            .fixedSize(horizontal: true, vertical: false)
                            .padding(.vertical, 3)
                        }
                    }
                }
            }
            Button {
                guard let path = project.roots?.first else { return }
                let discovered = DiscoveredProject(
                    id: project.id,
                    path: path,
                    displayName: project.displayName,
                    stack: "Repository",
                    detectedAgents: project.detectedAgents
                )
                Task { _ = await model.configureDiscoveredProject(discovered, agents: project.detectedAgents) }
            } label: {
                Image(systemName: "slider.horizontal.3")
                    .font(.system(size: 13, weight: .medium))
                    .foregroundStyle(TraceColor.textSecondary)
                    .frame(width: 24, height: 24)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Configure")
        }
        .padding(TraceSpace.md)
        .background(TracePanelSurface(radius: 12))
        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
    }

    private var resourceRows: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("Tracked Resources & Trace Decisions (\(items.count))")
                .font(TraceType.section)
                .foregroundStyle(TraceColor.textPrimary)
                .padding(.vertical, TraceSpace.md)
            Divider().overlay(TraceColor.line)
            if items.isEmpty {
                Text("No items recorded yet.")
                    .font(TraceType.body)
                    .foregroundStyle(TraceColor.textSecondary)
                    .padding(.vertical, TraceSpace.md)
            } else {
                ForEach(Array(items.enumerated()), id: \.element.id) { index, item in
                    ItemActionRow(
                        item: item,
                        project: project,
                        model: model,
                        iconNamespace: itemIconNamespace,
                        isSelected: selectedItem?.id == item.id,
                        usesInspectorEdit: true,
                        onSelect: {
                            selectedItemID = item.id
                            if !showInspector {
                                withAnimation(.easeInOut(duration: 0.18)) { showInspector = true }
                            }
                        }
                    )
                    if index < items.count - 1 {
                        Divider().padding(.leading, TraceSpace.xxl).overlay(TraceColor.line)
                    }
                }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }
}

private struct ItemActionRow: View {
    let item: ResourceGuidance
    let project: ProjectIndexRow
    @ObservedObject var model: AppModel
    let iconNamespace: Namespace.ID
    var isSelected = false
    var usesInspectorEdit = false
    var onSelect: (() -> Void)? = nil

    private var actionText: String {
        item.recommendations.map { "\($0.situation) — \($0.recommendation)" }.joined(separator: "\n")
    }

    var body: some View {
        Button { onSelect?() } label: {
            HStack(alignment: .top, spacing: TraceSpace.md) {
                ItemGlyph(item: item, namespace: iconNamespace, size: 18)
                    .padding(.top, 2)
                Text(item.name)
                    .font(TraceType.bodyMedium)
                    .foregroundStyle(TraceColor.textPrimary)
                    .frame(width: 190, alignment: .leading)
                    .fixedSize(horizontal: false, vertical: true)
                Text(actionText)
                    .font(TraceType.bodyMedium)
                    .foregroundStyle(TraceColor.textPrimary)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .fixedSize(horizontal: false, vertical: true)
            }
            .padding(.horizontal, TraceSpace.md)
            .padding(.vertical, TraceSpace.md)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(isSelected ? TraceColor.elevated.opacity(0.55) : Color.clear)
            .overlay(alignment: .leading) {
                if isSelected { Rectangle().fill(TraceColor.brand).frame(width: 3) }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel("\(item.name). \(actionText)")
    }
}

private struct ResourceInspectorPanel: View {
    let project: ProjectIndexRow
    let item: ResourceGuidance?
    @ObservedObject var model: AppModel
    @State private var recommendations: [MemoryEvent.SituationRecommendation] = []
    @State private var base: ResourceGuidance?
    @State private var confirmRemove = false

    private var update: ItemMemoryUpdate? {
        guard let item else { return nil }
        return model.itemUpdate?.item.id == item.id && model.itemUpdate?.project.id == project.id ? model.itemUpdate : nil
    }

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            if let item {
                HStack(spacing: TraceSpace.sm) {
                    Image(systemName: "folder")
                        .foregroundStyle(TraceColor.textSecondary)
                        .frame(width: 22, height: 22)
                    Text(item.name).font(TraceType.section).foregroundStyle(TraceColor.textPrimary).lineLimit(2)
                }
                Text("Instructions for Trace").font(TraceType.caption).foregroundStyle(TraceColor.textPrimary)
                ScrollView {
                    VStack(alignment: .leading, spacing: TraceSpace.md) {
                        ForEach(recommendations.indices, id: \.self) { index in
                            GuidanceRecommendationEditor(recommendation: $recommendations[index])
                            if index + 1 < recommendations.count { Divider().overlay(TraceColor.line) }
                        }
                    }
                }
                .background(TraceColor.elevated, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                HStack {
                    if update?.busy == true { ProgressView().controlSize(.small); Button("Stop") { Task { await model.cancelItemUpdate() } } }
                    else if update?.saved == true { Label("Saved", systemImage: "checkmark.circle").font(TraceType.caption) }
                    Spacer()
                    Button("Reset") { load(item) }.disabled(recommendations == (base?.recommendations ?? item.recommendations))
                    Button { guard let base else { return }; model.updateItem(base, project: project, recommendations: recommendations) } label: {
                        Label("Save", systemImage: "checkmark").foregroundStyle(TraceColor.primaryButtonFg)
                    }
                    .buttonStyle(.borderedProminent).tint(TraceColor.primaryButtonBg)
                    .disabled(update?.busy == true || recommendations.isEmpty || recommendations == (base?.recommendations ?? item.recommendations))
                }
                Spacer(minLength: 0)
                Button(role: .destructive) { confirmRemove = true } label: {
                    Label("Remove from Trace", systemImage: "trash").frame(maxWidth: .infinity)
                }.buttonStyle(.bordered).disabled(model.supervisor.isBusy || update?.busy == true)
            } else {
                Text("Resource Inspector").font(TraceType.section).foregroundStyle(TraceColor.textPrimary)
                Text("Select a tracked resource to inspect its instructions.").font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                Spacer()
            }
        }
        .padding(TraceSpace.lg).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(TraceColor.sidebar)
        .onAppear { load(item) }
        .onChange(of: item?.id) { _, _ in load(item) }
        .onChange(of: update?.saved) { _, saved in if saved == true { reloadSaved() } }
        .confirmationDialog("Remove \(item?.name ?? "resource") from Trace?", isPresented: $confirmRemove, titleVisibility: .visible) {
            Button("Remove from Trace", role: .destructive) { if let item { Task { await model.suppressItem(item, project: project) } } }
            Button("Cancel", role: .cancel) {}
        }
    }

    private func load(_ item: ResourceGuidance?) { base = item; recommendations = item?.recommendations ?? [] }
    private func reloadSaved() {
        guard let item, let latest = model.store.itemsByProject[project.id]?.first(where: { $0.id == item.id }) else { return }
        load(latest)
    }
}

private struct GuidanceRecommendationEditor: View {
    @Binding var recommendation: MemoryEvent.SituationRecommendation
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            TextField("Situation", text: $recommendation.situation).font(TraceType.bodyMedium)
            TextField("Recommendation", text: $recommendation.recommendation).font(TraceType.body)
            TextField("Scope", text: $recommendation.scope).font(TraceType.caption)
            TextField("Conditions (comma separated)", text: Binding(get: { recommendation.conditions.joined(separator: ", ") }, set: { recommendation.conditions = $0.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) } }))
                .font(TraceType.caption)
            TextField("Rechecks (comma separated)", text: Binding(get: { recommendation.rechecks.joined(separator: ", ") }, set: { recommendation.rechecks = $0.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) } }))
                .font(TraceType.caption)
            TextField("Evidence", text: $recommendation.evidence).font(TraceType.caption)
            TextField("Sources (comma separated)", text: Binding(get: { recommendation.sources.joined(separator: ", ") }, set: { recommendation.sources = $0.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) } }))
                .font(TraceType.caption)
        }
        .padding(TraceSpace.md)
        .textFieldStyle(.plain)
    }
}

private struct ItemGlyph: View {
    let item: ResourceGuidance
    let namespace: Namespace.ID
    let size: CGFloat
    var body: some View {
        Image(systemName: "folder")
            .font(.system(size: 13, weight: .medium))
            .foregroundStyle(TraceColor.textSecondary)
            .frame(width: size, height: size)
            .matchedGeometryEffect(id: item.id, in: namespace)
            .accessibilityLabel(item.name)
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
    let items: [ResourceGuidance]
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
        items: [ResourceGuidance],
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

    private var compactItems: [ResourceGuidance] {
        items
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
            Text("This disables Trace by removing project instructions from the coding agents for \(project.displayName). Prior recorded memories are preserved in .trace/memory, and your project files and git history are completely untouched.")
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
