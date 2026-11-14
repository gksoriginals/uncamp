import SwiftUI
import AppKit

/// Cross-project outcomes and decisions. Projects are managed in Setup and Settings.
struct HomeView: View {
    @ObservedObject var model: AppModel
    @Environment(\.scenePhase) private var scenePhase

    private var store: TraceStore { model.store }
    private var supervisor: SessionSupervisor { model.supervisor }

    @State private var selectedDecisions: Set<String> = []
    @State private var selectedActivityID: String?
    @State private var decisionsExpanded = false
    @State private var activityLimit = 5

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.lg) {
            HStack {
                Text("Trace").font(TraceType.screen)
                Spacer()
                Text("\(store.projects.count) projects")
                    .font(TraceType.meta).foregroundStyle(TraceColor.textSecondary)
            }
            if let error = store.loadError {
                TraceStatusBanner(kind: .error, title: "Could not load local files", detail: error,
                                  primaryTitle: "Try again", primaryAction: { store.refresh(reloadSettings: false) })
            }
            agentBanner
            summary
            decisions
            activity
        }
        .padding(TraceSpace.windowPad)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Color.clear)
        .onChange(of: store.decideLater.map(\.id)) { _, ids in
            selectedDecisions.formIntersection(ids)
            if ids.isEmpty { decisionsExpanded = false }
        }
        .task {
            while !Task.isCancelled {
                if scenePhase == .active { store.refresh(reloadSettings: false) }
                do { try await Task.sleep(for: .seconds(5)) } catch { break }
            }
        }
    }

    private var summary: some View {
        HStack(spacing: TraceSpace.md) {
            DashboardMetric(title: "Moved to Trash",
                            value: "\(store.activity.movedCount)", detail: "items", accent: TraceColor.textPrimary)
            DashboardMetric(title: "Recorded size",
                            value: movedBytesLabel,
                            detail: store.activity.unknownSizeCount > 0 ? "\(store.activity.unknownSizeCount) unknown" : "",
                            accent: TraceColor.textPrimary)
            DashboardMetric(title: "Setup changes",
                            value: "\(store.activity.items.filter { $0.kind == .setup }.count)",
                            detail: "", accent: TraceColor.textPrimary)
        }
        .frame(height: 96)
    }

    private var movedBytesLabel: String {
        let activity = store.activity
        guard activity.movedCount > activity.unknownSizeCount else { return "—" }
        return ByteCountFormatter.string(fromByteCount: activity.recordedMovedBytes, countStyle: .file)
    }

    private var decisions: some View {
        VStack(spacing: 0) {
            HStack(spacing: TraceSpace.sm) {
                Button {
                    decisionsExpanded.toggle()
                    if !decisionsExpanded { selectedDecisions.removeAll() }
                } label: {
                    HStack(spacing: TraceSpace.sm) {
                        if !store.decideLater.isEmpty {
                            Image(systemName: decisionsExpanded ? "chevron.down" : "chevron.right")
                        }
                        Text("Needs your decision").font(TraceType.section)
                        Text("\(store.decideLater.count)").font(TraceType.caption)
                            .padding(.horizontal, 6).padding(.vertical, 2)
                            .background(Capsule().fill(TraceColor.elevated))
                        Spacer()
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .disabled(store.decideLater.isEmpty)
                .accessibilityLabel(store.decideLater.isEmpty ? "Needs your decision" : decisionsExpanded ? "Collapse decisions" : "Expand decisions")
                if decisionsExpanded && !store.decideLater.isEmpty {
                    if !selectedDecisions.isEmpty {
                        Text("\(selectedDecisions.count) selected").font(TraceType.caption)
                            .foregroundStyle(TraceColor.textSecondary)
                    }
                    Button("Keep") { resolveSelection("kept") }.disabled(selectedDecisions.isEmpty)
                    Button("Defer") { resolveSelection("deferred") }.disabled(selectedDecisions.isEmpty)
                }
            }
            .buttonStyle(.bordered)
            .padding(TraceSpace.md)
            if decisionsExpanded && !store.decideLater.isEmpty {
                Divider().overlay(TraceColor.line.opacity(0.25))
                ScrollView {
                    LazyVStack(spacing: 0) {
                        ForEach(store.decideLater) { item in
                            DecisionChecklistRow(model: model, item: item, selected: Binding(
                                get: { selectedDecisions.contains(item.id) },
                                set: { on in
                                    if on { selectedDecisions.insert(item.id) }
                                    else { selectedDecisions.remove(item.id) }
                                }
                            ))
                            Divider().overlay(TraceColor.line.opacity(0.2))
                        }
                    }
                }
                .frame(height: min(CGFloat(store.decideLater.count) * 68, 136))
            }
        }
        .dashboardPanel()
    }

    private func resolveSelection(_ status: String) {
        let ids = selectedDecisions
        selectedDecisions.removeAll()
        for id in ids { store.updateQueueStatus(id: id, status: status) }
    }

    private var activity: some View {
        VStack(spacing: 0) {
            HStack {
                Text("What Trace did").font(TraceType.section)
                Text(activityLimit < store.activity.items.count
                     ? "\(activityLimit) of \(store.activity.items.count)"
                     : "\(store.activity.items.count)")
                    .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
                Spacer()
                if let item = store.activity.items.first(where: { $0.id == selectedActivityID }) {
                    ActivityRowActions(model: model, item: item)
                }
            }
            .padding(TraceSpace.md)
            if !store.activity.items.isEmpty {
                Divider().overlay(TraceColor.line.opacity(0.25))
                ActivityAccordionTable(items: Array(store.activity.items.prefix(activityLimit)),
                    projectNames: Dictionary(uniqueKeysWithValues: store.projects.map { ($0.id, $0.displayName) }),
                    selection: $selectedActivityID)
                    .frame(height: min(288, CGFloat(min(activityLimit, store.activity.items.count)) * 48 + 28))
                if activityLimit < store.activity.items.count {
                    Divider().overlay(TraceColor.line.opacity(0.25))
                    HStack {
                        Spacer()
                        Button("Show more") { activityLimit += 5 }.buttonStyle(.plain)
                        Spacer()
                    }
                    .padding(TraceSpace.sm)
                }
            }
        }
        .dashboardPanel()
    }

    @ViewBuilder
    private var agentBanner: some View {
        if supervisor.isBusy {
            TraceStatusBanner(
                kind: .working,
                title: supervisor.pendingPermission != nil ? "Needs your answer" : "Reviewing · \(model.activeRunLabel ?? "your projects")",
                detail: supervisor.pendingPermission?.message ?? supervisor.lastMessage ?? "Opening agent session…",
                primaryTitle: "Stop", primaryAction: { Task { await supervisor.cancel() } }
            )
            if supervisor.pendingPermission != nil {
                HStack {
                    Button("Allow once") { Task { await supervisor.replyToPermission(allow: true) } }
                    Button("Reject") { Task { await supervisor.replyToPermission(allow: false) } }
                }
            }
        } else if supervisor.isFailed || supervisor.isCancelled || model.lastRunOutcome != nil {
            TraceStatusBanner(
                kind: supervisor.isFailed ? .error : .info,
                title: supervisor.isFailed ? "Review needs attention" : supervisor.isCancelled ? "Review stopped" : "Review finished",
                detail: model.lastRunOutcome ?? supervisor.lastMessage,
                primaryTitle: supervisor.isFailed || supervisor.isCancelled ? "Try again" : "Review cleanup",
                primaryAction: {
                    if supervisor.isFailed || supervisor.isCancelled {
                        Task { await model.runInPlace(.allPermitted) }
                    } else {
                        model.openCleanupReview(.allPermitted)
                    }
                },
                secondaryTitle: "Dismiss", secondaryAction: { model.clearRunBanner() }
            )
            Text("Usage: \(supervisor.usage.display)")
                .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
        }
    }
}

private struct DashboardMetric: View {
    let title: String
    let value: String
    let detail: String
    let accent: Color

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            Text(title).font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
            HStack(alignment: .firstTextBaseline, spacing: TraceSpace.sm) {
                Text(value).font(TraceType.outcome).foregroundStyle(accent).lineLimit(1)
                if !detail.isEmpty {
                    Text(detail).font(TraceType.caption).foregroundStyle(TraceColor.textSecondary).lineLimit(1)
                }
                Spacer(minLength: 0)
            }
        }
        .padding(TraceSpace.lg)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        .dashboardPanel()
    }
}

private extension View {
    func dashboardPanel() -> some View {
        clipShape(RoundedRectangle(cornerRadius: TraceSpace.radius))
            .background(TracePanelSurface())
    }
}

private struct DecisionChecklistRow: View {
    @ObservedObject var model: AppModel
    let item: DecideLaterItem
    @Binding var selected: Bool

    var body: some View {
        HStack(spacing: TraceSpace.md) {
            Toggle("Select \(item.action ?? "decision")", isOn: $selected)
                .toggleStyle(.checkbox).labelsHidden()
            VStack(alignment: .leading, spacing: TraceSpace.xs) {
                Text(item.action ?? item.artifact_id ?? "Storage decision").font(TraceType.bodyMedium).lineLimit(1)
                if let reason = item.why_doubtful {
                    Text(reason).font(TraceType.meta).foregroundStyle(TraceColor.textSecondary).lineLimit(1)
                }
            }
            Spacer(minLength: TraceSpace.sm)
            if item.status == "deferred" {
                Text("Deferred").font(TraceType.caption).foregroundStyle(TraceColor.review)
            }
            if let projectId = item.project_id {
                Text(model.store.projects.first { $0.id == projectId }?.displayName ?? projectId)
                    .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary).lineLimit(1)
                    .frame(maxWidth: 120)
            }
            Text(item.bytes.flatMap { $0 >= 0 ? ByteCountFormatter.string(fromByteCount: Int64($0), countStyle: .file) : nil } ?? "—")
                .font(TraceType.meta).monospacedDigit().frame(width: 75, alignment: .trailing)
            Button("Review…") {
                if let project = model.store.projects.first(where: { $0.id == item.project_id }) {
                    model.openCleanupReview(.project(project))
                } else { model.openCleanupReview(.allPermitted) }
            }
            .buttonStyle(.bordered)
            .disabled(model.supervisor.isBusy || model.store.projects.isEmpty)
            Button { model.openAsk(projectId: item.project_id, itemId: item.id) } label: {
                Image(systemName: TraceSymbol.ask)
            }
            .buttonStyle(.plain).accessibilityLabel("Ask about \(item.action ?? "decision")")
        }
        .padding(.horizontal, TraceSpace.md)
        .frame(height: 67)
        .background(selected ? TraceColor.elevated : Color.clear)
        .accessibilityElement(children: .contain)
    }
}

private struct ActivityRowActions: View {
    @ObservedObject var model: AppModel
    let item: TraceActivity
    @State private var confirmRestore = false
    @State private var restoreMessage: String?

    var body: some View {
        HStack(spacing: TraceSpace.sm) {
            Button { model.openAsk(projectId: item.projectId, itemId: nil) } label: {
                Image(systemName: TraceSymbol.ask)
            }
            .accessibilityLabel("Ask about \(item.title)")
            if let entry = item.journal, entry.outcome == "moved", entry.restoredAt == nil {
                Button { confirmRestore = true } label: { Image(systemName: TraceSymbol.undo) }
                    .disabled(entry.trashDestination == nil)
                    .accessibilityLabel("Restore \(item.detail)")
            }
        }
        .buttonStyle(.plain)
        .confirmationDialog("Restore this item?", isPresented: $confirmRestore, titleVisibility: .visible) {
            Button("Restore") { restore() }
        } message: {
            Text("Restore to \(item.path ?? "its original location"). An existing destination will never be overwritten.")
        }
        .alert("Restore", isPresented: Binding(get: { restoreMessage != nil }, set: { if !$0 { restoreMessage = nil } })) {
            Button("OK") { restoreMessage = nil }
        } message: { Text(restoreMessage ?? "") }
    }

    private func restore() {
        guard let entry = item.journal else { return }
        if let error = TrashService.undo(entry: entry) {
            restoreMessage = error
            return
        }
        do {
            try model.store.database.recordRestore(id: entry.id)
            restoreMessage = "Restored to its original location."
        } catch {
            restoreMessage = "Restored, but the local receipt could not be updated: \(error.localizedDescription)"
        }
        model.store.refresh(reloadSettings: false)
    }
}
