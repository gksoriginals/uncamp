import SwiftUI

struct HomeView: View {
    @ObservedObject var model: AppModel
    @State private var showingAllProjects = false
    private var store: TraceStore { model.store }
    private var supervisor: SessionSupervisor { model.supervisor }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                Text("Trace").font(TraceType.screen)
                if let error = store.loadError {
                    TraceStatusBanner(kind: .error, title: "Could not load local files", detail: error,
                        primaryTitle: "Try again", primaryAction: { Task { await store.refreshAutomatically() } })
                }
                agentBanner
                Text("Projects").font(TraceType.section).foregroundStyle(TraceColor.textSecondary)
                if store.projects.isEmpty {
                    Text("Add a project to see its items and actions.")
                        .font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                }
                ForEach(showingAllProjects ? store.projects : Array(store.projects.prefix(3))) { project in
                    ProjectItemsCard(project: project, items: store.itemsByProject[project.id] ?? [],
                        reclaimed: store.activity.reclaimedByProject[project.id]?.bytes ?? 0,
                        unknown: store.activity.reclaimedByProject[project.id]?.unknownCount ?? 0,
                        agent: AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor, model: model)
                }
                if store.projects.count > 3 {
                    Button(showingAllProjects ? "Show fewer projects" : "Show all projects") {
                        showingAllProjects.toggle()
                    }.buttonStyle(.plain).font(TraceType.meta)
                }
            }
            .padding(.horizontal, 20).padding(.vertical, 8)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .background(Color.clear)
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

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 12) {
                Text(project.displayName).font(TraceType.section).lineLimit(1)
                Spacer()
                AgentBadge(kind: agent, compact: true)
                Text("\(unknown > 0 ? "≥ " : "")\(ByteCountFormatter.string(fromByteCount: reclaimed, countStyle: .file)) reclaimed")
                    .font(TraceType.meta).foregroundStyle(TraceColor.textSecondary)
            }
            if items.isEmpty {
                Text("No items recorded yet. Use /trace in your coding agent or Run to review this project.")
                    .font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
            } else {
                HStack(alignment: .top, spacing: 20) {
                    Text("Item").frame(width: 180, alignment: .leading)
                    Text("Actions").frame(maxWidth: .infinity, alignment: .leading)
                    Text("Edit").hidden()
                }.font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
                ForEach(items) { item in
                    ItemActionRow(item: item, project: project, model: model)
                }
            }
        }
        .padding(14).frame(maxWidth: .infinity, alignment: .leading)
        .background(TraceGlassCard())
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
                            Image(systemName: update?.saved == true ? "doc.text.fill" : "doc.text")
                        }
                        .accessibilityLabel("Read detailed memory for \(item.name)")
                        if !editing {
                            Button("Edit") { draft = item.action; editing = true }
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
