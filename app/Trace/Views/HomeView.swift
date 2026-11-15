import SwiftUI

struct HomeView: View {
    @ObservedObject var model: AppModel
    @State private var discoveredExpanded = false
    private var store: TraceStore { model.store }
    private var supervisor: SessionSupervisor { model.supervisor }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                if let error = store.loadError {
                    TraceStatusBanner(kind: .error, title: "Could not load local files", detail: error,
                        primaryTitle: "Try again", primaryAction: { Task { await store.refreshAutomatically() } })
                }
                agentBanner

                if !model.discoveredProjects.isEmpty {
                    discoveredSection
                }

                if store.projects.isEmpty && model.discoveredProjects.isEmpty {
                    Text("No projects tracked yet.")
                        .font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                }
                ForEach(store.projects) { project in
                    ProjectItemsCard(project: project, items: store.itemsByProject[project.id] ?? [],
                        reclaimed: store.activity.reclaimedByProject[project.id]?.bytes ?? 0,
                        unknown: store.activity.reclaimedByProject[project.id]?.unknownCount ?? 0,
                        agent: AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor, model: model)
                }
            }
            .padding(.horizontal, 20).padding(.vertical, 8)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .background(Color.clear)
    }

    @ViewBuilder
    private var discoveredSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Button {
                withAnimation(.spring(response: 0.35, dampingFraction: 0.8)) {
                    discoveredExpanded.toggle()
                }
            } label: {
                HStack(spacing: 10) {
                    TraceBeaconGlyph(size: 15)
                    Text("\(model.discoveredProjects.count) unconfigured project\(model.discoveredProjects.count == 1 ? "" : "s") found")
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(TraceColor.textPrimary)

                    let totalBytes = model.discoveredProjects.reduce(Int64(0)) { $0 + $1.estimatedBytes }
                    if totalBytes > 0 {
                        Text("~\(ByteCountFormatter.string(fromByteCount: totalBytes, countStyle: .file))")
                            .font(.system(size: 11, weight: .semibold))
                            .padding(.horizontal, 6).padding(.vertical, 2)
                            .background(TraceColor.review.opacity(0.18), in: Capsule())
                            .foregroundStyle(TraceColor.review)
                    }

                    Spacer()

                    Image(systemName: discoveredExpanded ? "chevron.up" : "chevron.down")
                        .font(.system(size: 12, weight: .semibold))
                        .foregroundStyle(TraceColor.textSecondary)
                }
                .padding(.horizontal, 14)
                .padding(.vertical, 10)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(
                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                        .fill(TraceColor.surface)
                        .overlay(
                            RoundedRectangle(cornerRadius: 10, style: .continuous)
                                .stroke(TraceColor.brand.opacity(0.40), lineWidth: 1)
                        )
                        .shadow(color: TraceColor.glow.opacity(0.18), radius: 6, x: 0, y: 1)
                )
            }
            .buttonStyle(.plain)

            if discoveredExpanded {
                LazyVStack(spacing: 10) {
                    ForEach(model.discoveredProjects) { discovered in
                        DiscoveredProjectCard(project: discovered, model: model)
                    }
                }
                .transition(.opacity.combined(with: .move(edge: .top)))
            }
        }
        .onAppear {
            if store.projects.isEmpty {
                discoveredExpanded = true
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
                    title: needsAnswer ? "Needs your answer" : "Reviewing · \(model.activeRunLabel ?? "your projects")",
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
    let project: ProjectIndexRow
    let items: [ItemInstruction]
    let reclaimed: Int64
    let unknown: Int
    let agent: AgentKind
    @ObservedObject var model: AppModel
    @State private var showUnconfigureDialog = false

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 12) {
                Text(project.displayName).font(TraceType.section).lineLimit(1)
                Spacer()
                AgentLogosRow(agents: project.detectedAgents, size: 16)
                Text("\(unknown > 0 ? "≥ " : "")\(ByteCountFormatter.string(fromByteCount: reclaimed, countStyle: .file))")
                    .font(TraceType.meta).foregroundStyle(TraceColor.textSecondary)

                Menu {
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
            if items.isEmpty {
                Text("No items recorded yet.")
                    .font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
            } else {
                ForEach(items) { item in
                    ItemActionRow(item: item, project: project, model: model)
                }
            }
        }
        .padding(14).frame(maxWidth: .infinity, alignment: .leading)
        .background(TraceGlassCard())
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
    }
}

private struct ItemActionRow: View {
    let item: ItemInstruction
    let project: ProjectIndexRow
    @ObservedObject var model: AppModel
    @State private var editing = false
    @State private var draft = ""

    private var update: ItemMemoryUpdate? { model.itemUpdate?.item.id == item.id && model.itemUpdate?.project.id == project.id ? model.itemUpdate : nil }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(alignment: .top, spacing: 20) {
                Text(item.name).font(TraceType.bodyMedium).lineLimit(3)
                    .frame(width: 180, alignment: .leading)
                VStack(alignment: .leading, spacing: 6) {
                    if editing {
                        TextEditor(text: $draft).font(TraceType.body).frame(minHeight: 70, maxHeight: 100)
                            .scrollContentBackground(.hidden).padding(6)
                            .background(TraceColor.elevated, in: RoundedRectangle(cornerRadius: 6))
                            .accessibilityLabel("Action for \(item.name)")
                        HStack {
                            Button("Save") {
                                model.updateItem(item, project: project, action: draft, memory: nil)
                                editing = false
                            }.disabled(draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || draft == item.action)
                            Button("Cancel") { editing = false }
                        }.font(TraceType.meta)
                    } else {
                        Text(item.action).font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                            .lineLimit(3).fixedSize(horizontal: false, vertical: true)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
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
                HStack(spacing: 10) {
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
                        if !editing {
                            Button {
                                draft = item.action
                                editing = true
                            } label: {
                                TraceEditGlyph(size: 13)
                            }
                            .accessibilityLabel("Edit action for \(item.name)")
                            .disabled(model.supervisor.isBusy || model.itemUpdate?.busy == true)
                        }
                    }
                }.buttonStyle(.plain).font(TraceType.meta).foregroundStyle(TraceColor.brand)
            }
            .padding(.vertical, 4)
        }
    }
}

private struct DiscoveredProjectCard: View {
    let project: DiscoveredProject
    @ObservedObject var model: AppModel
    @State private var selectedResources: Set<String>

    init(project: DiscoveredProject, model: AppModel) {
        self.project = project
        self.model = model
        _selectedResources = State(initialValue: Set(project.heavyResources))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .top, spacing: 12) {
                VStack(alignment: .leading, spacing: 4) {
                    HStack(spacing: 8) {
                        Text(project.displayName).font(TraceType.section).lineLimit(1)
                        Text(project.stack)
                            .font(.system(size: 11, weight: .semibold))
                            .padding(.horizontal, 7).padding(.vertical, 2)
                            .background(TraceColor.brand.opacity(0.18), in: Capsule())
                            .foregroundStyle(TraceColor.brand)
                        AgentLogosRow(agents: project.detectedAgents, size: 16)
                        Text("Discovered")
                            .font(.system(size: 10, weight: .semibold))
                            .padding(.horizontal, 6).padding(.vertical, 2)
                            .background(TraceColor.review.opacity(0.2), in: Capsule())
                            .foregroundStyle(TraceColor.review)
                    }
                    Text(project.path)
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                        .lineLimit(1)
                        .truncationMode(.middle)
                }
                Spacer()
                Text("~\(ByteCountFormatter.string(fromByteCount: project.estimatedBytes, countStyle: .file))")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
            }

            if !project.detectedAgents.isEmpty {
                HStack(spacing: 6) {
                    Text("Configures skills & rules for:")
                        .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
                    AgentLogosRow(agents: project.detectedAgents, size: 14)
                    Text(project.detectedAgents.map(\.title).joined(separator: ", "))
                        .font(TraceType.caption).foregroundStyle(TraceColor.textPrimary)
                }
            }

            if !project.heavyResources.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    Text("Detected storage footprints:")
                        .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)

                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 6) {
                            ForEach(project.heavyResources, id: \.self) { resource in
                                let selected = selectedResources.contains(resource)
                                Button {
                                    if selected {
                                        selectedResources.remove(resource)
                                    } else {
                                        selectedResources.insert(resource)
                                    }
                                } label: {
                                    HStack(spacing: 5) {
                                        Image(systemName: selected ? "checkmark.square.fill" : "square")
                                            .font(.system(size: 10))
                                            .foregroundStyle(selected ? TraceColor.brand : TraceColor.textSecondary)
                                        Text(resource)
                                            .font(.system(size: 11, weight: .medium, design: .monospaced))
                                            .foregroundStyle(TraceColor.textPrimary)
                                    }
                                    .padding(.horizontal, 7).padding(.vertical, 3.5)
                                    .background(TraceColor.elevated, in: RoundedRectangle(cornerRadius: 6))
                                }
                                .buttonStyle(.plain)
                            }
                        }
                    }
                }
            }

            HStack {
                Spacer()
                Button("Dismiss") {
                    model.dismissDiscoveredProject(project)
                }
                .buttonStyle(.plain)
                .font(TraceType.meta)
                .foregroundStyle(TraceColor.textSecondary)

                Button {
                    withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
                        model.configuringProject = project
                    }
                } label: {
                    HStack(spacing: 6) {
                        if project.isConfiguring {
                            ProgressView().controlSize(.small)
                            Text("Configuring…")
                        } else {
                            TraceInitializeGlyph(size: 13, color: TraceColor.onBrand)
                            Text("Configure Trace…")
                        }
                    }
                }
                .buttonStyle(.traceGlowing)
                .disabled(project.isConfiguring)
            }
        }
        .padding(14).frame(maxWidth: .infinity, alignment: .leading)
        .background(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .fill(TraceColor.surface)
                .overlay(
                    RoundedRectangle(cornerRadius: 12, style: .continuous)
                        .stroke(TraceColor.brand.opacity(0.35), lineWidth: 1)
                )
        )
    }
}
