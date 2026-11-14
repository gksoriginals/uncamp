import SwiftUI
import AppKit

/// Cross-project outcomes and decisions. Projects are managed in Setup and Settings.
struct HomeView: View {
    @ObservedObject var model: AppModel
    @Environment(\.scenePhase) private var scenePhase
    @State private var visibleActivityCount = 24

    private var store: TraceStore { model.store }
    private var supervisor: SessionSupervisor { model.supervisor }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: TraceSpace.lg) {
                TraceScreenHeader(title: "My Activity", subtitle: "Storage hygiene across your projects")
                if let error = store.loadError {
                    TraceStatusBanner(kind: .error, title: "Could not load local files", detail: error,
                                      primaryTitle: "Try again", primaryAction: { store.refresh(reloadSettings: false) })
                }
                agentBanner
                summary
                decisions
                activity
            }
            .tracePageColumn()
        }
        .background(TraceColor.canvas)
        .task {
            // Reload local records without spending agent quota or replacing staged Settings edits.
            while !Task.isCancelled {
                if scenePhase == .active { store.refresh(reloadSettings: false) }
                do { try await Task.sleep(for: .seconds(5)) } catch { break }
            }
        }
    }

    private var summary: some View {
        HStack(alignment: .top, spacing: TraceSpace.md) {
            VStack(alignment: .leading, spacing: TraceSpace.sm) {
                Label("Moved to Trash", systemImage: TraceSymbol.trash).font(TraceType.caption)
                Text(movedBytesLabel).font(TraceType.outcome).foregroundStyle(TraceColor.freed)
                Text(movedDetail).font(TraceType.meta).foregroundStyle(TraceColor.textSecondary)
            }
            .traceCard()
            VStack(alignment: .leading, spacing: TraceSpace.sm) {
                Label("Needs your decision", systemImage: TraceSymbol.decideLater).font(TraceType.caption)
                Text("\(store.decideLater.count)").font(TraceType.outcome).foregroundStyle(TraceColor.review)
                Text(store.decideLater.isEmpty ? "Nothing waiting for you" : "Review the items below")
                    .font(TraceType.meta).foregroundStyle(TraceColor.textSecondary)
            }
            .traceCard()
        }
        .frame(maxWidth: 680, alignment: .leading)
        .foregroundStyle(TraceColor.textPrimary)
    }

    private var movedBytesLabel: String {
        let activity = store.activity
        if activity.movedCount == 0 { return "—" }
        if activity.unknownSizeCount == activity.movedCount { return "—" }
        return ByteCountFormatter.string(fromByteCount: activity.recordedMovedBytes, countStyle: .file)
    }

    private var movedDetail: String {
        let activity = store.activity
        if activity.movedCount == 0 { return "No cleanup totals recorded yet. Skill updates appear below." }
        let unknown = activity.unknownSizeCount > 0 ? " · \(activity.unknownSizeCount) without a recorded size" : ""
        return "\(activity.movedCount) recorded moves\(unknown). Includes restored items; disk space recovered is separate."
    }

    private var decisions: some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            TraceSectionLabel(title: "Needs your decision")
            if store.decideLater.isEmpty {
                Text("Nothing waiting. Trace will bring doubtful storage choices here.")
                    .font(TraceType.body).foregroundStyle(TraceColor.textSecondary)

            } else {
                LazyVStack(spacing: TraceSpace.md) {
                    ForEach(store.decideLater) { item in
                        ActivityDecisionCard(model: model, item: item)
                    }
                }
            }
        }
    }

    private var activity: some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            TraceSectionLabel(title: "What Trace did")
            if store.activity.items.isEmpty {
                VStack(alignment: .leading, spacing: TraceSpace.sm) {
                    Text("No activity recorded yet")
                        .font(TraceType.bodyMedium).foregroundStyle(TraceColor.textPrimary)
                    Text(store.projects.isEmpty
                         ? "Choose the projects Trace can manage in Settings."
                         : "Skills record the outcome after reviewing your project, including when nothing needs cleanup.")
                        .font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                    if store.projects.isEmpty {
                        Button("Choose projects in Settings") { model.destination = .settings }
                            .buttonStyle(.bordered)
                    }
                }
                .padding(.vertical, TraceSpace.xs)
            } else {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 300), spacing: TraceSpace.md)],
                          alignment: .leading, spacing: TraceSpace.md) {
                    ForEach(store.activity.items.prefix(visibleActivityCount)) { item in
                        ActivityOutcomeCard(model: model, item: item)
                    }
                }
                if visibleActivityCount < store.activity.items.count {
                    Button("Show more activity") { visibleActivityCount += 24 }
                        .buttonStyle(.bordered)
                }
            }
        }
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

private struct ActivityDecisionCard: View {
    @ObservedObject var model: AppModel
    let item: DecideLaterItem
    @State private var expanded = false

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            HStack(alignment: .firstTextBaseline, spacing: TraceSpace.sm) {
                Image(systemName: TraceSymbol.decideLater).foregroundStyle(TraceColor.review)
                Text(item.action ?? item.artifact_id ?? "Storage decision")
                    .font(TraceType.bodyMedium).foregroundStyle(TraceColor.textPrimary)
                Spacer(minLength: 0)
                if let bytes = item.bytes, bytes >= 0 {
                    Text(ByteCountFormatter.string(fromByteCount: Int64(bytes), countStyle: .file))
                        .font(TraceType.meta).foregroundStyle(TraceColor.textSecondary)
                }
            }
            if let reason = item.why_doubtful {
                Text(reason).font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                    .lineLimit(expanded ? nil : 3)
            }
            HStack(spacing: TraceSpace.sm) {
                if let projectId = item.project_id {
                    Text(model.store.projects.first { $0.id == projectId }?.displayName ?? projectId)
                }
                if item.status == "deferred" { Text("Deferred") }
                if item.status == "planned" { Text("Planned") }
            }
            .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)

            DisclosureGroup("Details", isExpanded: $expanded) {
                VStack(alignment: .leading, spacing: TraceSpace.sm) {
                    if let resolution = item.would_resolve {
                        Text(resolution).font(TraceType.body).foregroundStyle(TraceColor.textPrimary)
                    }
                    if item.completeness != "known" {
                        Text("The size or supporting evidence may be incomplete.")
                            .font(TraceType.meta).foregroundStyle(TraceColor.textSecondary)
                    }
                    Text("Review cleanup checks candidates before you select and confirm an exact move to Trash.")
                        .font(TraceType.meta).foregroundStyle(TraceColor.textSecondary)
                }
                .padding(.top, TraceSpace.sm)
            }
            .font(TraceType.meta)

            HStack(spacing: TraceSpace.sm) {
                Button("Keep") { model.store.updateQueueStatus(id: item.id, status: "kept") }
                Button("Defer") { model.store.updateQueueStatus(id: item.id, status: "deferred") }
                    .disabled(item.status == "deferred")
                Button("Ask") { model.openAsk(projectId: item.project_id, itemId: item.id) }
                Spacer(minLength: 0)
                Button("Review cleanup") {
                    if let project = model.store.projects.first(where: { $0.id == item.project_id }) {
                        model.openCleanupReview(.project(project))
                    } else {
                        model.openCleanupReview(.allPermitted)
                    }
                }
                .disabled(model.supervisor.isBusy || model.store.projects.isEmpty)
            }
            .buttonStyle(.bordered)
        }
        .traceCard(compact: true)
    }
}

private struct ActivityOutcomeCard: View {
    @ObservedObject var model: AppModel
    let item: TraceActivity
    @State private var confirmRestore = false
    @State private var restoreMessage: String?

    var body: some View {
        VStack(alignment: .leading, spacing: TraceSpace.sm) {
            HStack(alignment: .firstTextBaseline) {
                Label(item.title, systemImage: symbol).font(TraceType.bodyMedium)
                    .foregroundStyle(item.kind == .attention ? TraceColor.review : TraceColor.textPrimary)
                Spacer(minLength: 0)
                if let bytes = item.bytes, bytes >= 0 {
                    Text(ByteCountFormatter.string(fromByteCount: Int64(bytes), countStyle: .file))
                        .font(TraceType.meta).foregroundStyle(TraceColor.freed)
                }
            }
            Text(item.detail).font(TraceType.body).foregroundStyle(TraceColor.textSecondary)
                .lineLimit(4).textSelection(.enabled)
            HStack(spacing: TraceSpace.sm) {
                if let id = item.projectId {
                    Text(model.store.projects.first { $0.id == id }?.displayName ?? id)
                }
                if let date = ActivitySummary.date(item.at) {
                    Text(date, format: .dateTime.day().month().year())
                }
            }
            .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
            DisclosureGroup("Details") {
                VStack(alignment: .leading, spacing: TraceSpace.sm) {
                    Text(item.detail).font(TraceType.body).textSelection(.enabled)
                    if let path = item.path { PathLabel(path: path) }
                    if let reason = item.journal?.reason {
                        Text(reason).font(TraceType.meta).foregroundStyle(TraceColor.review)
                    }
                    if item.kind == .cleanupUpdate {
                        Text("Reported by a skill. This note is not counted as measured cleanup.")
                            .font(TraceType.caption).foregroundStyle(TraceColor.textSecondary)
                    }
                    Button("Ask about this") { model.openAsk(projectId: item.projectId, itemId: nil) }
                        .buttonStyle(.bordered)
                }
                .padding(.top, TraceSpace.sm)
            }
            .font(TraceType.meta).foregroundStyle(TraceColor.textSecondary)
            if let entry = item.journal, entry.outcome == "moved", entry.restoredAt == nil {
                HStack {
                    Button("Restore…") { confirmRestore = true }
                        .disabled(entry.trashDestination == nil)
                    if let trash = entry.trashDestination {
                        Button("Show in Trash") {
                            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: trash)])
                        }
                    }
                }
                .buttonStyle(.bordered)
            }
            if let restoreMessage {
                Text(restoreMessage).font(TraceType.meta).foregroundStyle(TraceColor.review)
            }
        }
        .traceCard()
        .confirmationDialog("Restore this item?", isPresented: $confirmRestore, titleVisibility: .visible) {
            Button("Restore") { restore() }
        } message: {
            Text("Restore to \(item.path ?? "its original location"). An existing destination will never be overwritten.")
        }
    }

    private var symbol: String {
        switch item.kind {
        case .cleaned, .cleanupUpdate: return TraceSymbol.trash
        case .restored: return TraceSymbol.undo
        case .reviewed: return TraceSymbol.safe
        case .setup: return TraceSymbol.setup
        case .decision, .attention: return TraceSymbol.review
        }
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
