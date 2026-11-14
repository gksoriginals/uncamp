import SwiftUI
import AppKit

/// S7–S9 Run — Reviewing → Actions → Execute. Per-project or all permitted projects.
struct RunView: View {
    @Environment(\.dismiss) private var dismiss
    @ObservedObject var model: AppModel
    let scope: AppModel.RunScope

    @State private var agent: AgentKind = .cursor
    @State private var useAgent = true

    private var store: TraceStore { model.store }
    private var supervisor: SessionSupervisor { model.supervisor }
    private var conductor: RunConductor { model.conductor }

    private var projects: [ProjectIndexRow] {
        switch scope {
        case .project(let p): return [p]
        case .allPermitted: return store.projects
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: TraceSpace.lg) {
                    header
                    if supervisor.isFailed {
                        TraceStatusBanner(
                            kind: .error,
                            title: "Reviewing failed — \(agent.title)",
                            detail: supervisor.lastMessage ?? "Unknown error",
                            primaryTitle: "Retry Reviewing",
                            primaryAction: { Task { await startReview() } },
                            secondaryTitle: "Dismiss",
                            secondaryAction: { supervisor.dismissStatus() }
                        )
                    } else if supervisor.isBusy {
                        let needsAnswer = supervisor.pendingPermission != nil
                        TraceStatusBanner(
                            kind: .working,
                            title: needsAnswer ? "Needs your answer" : "Reviewing with \(agent.title)…",
                            detail: supervisor.pendingPermission?.message ?? supervisor.lastMessage,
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
                    switch conductor.stage {
                    case .reviewing: reviewingBody
                    case .actions, .execute, .done: actionsList
                    }
                }
                .tracePageColumn(maxWidth: .infinity)
            }
            if conductor.stage == .actions {
                executeFooter
            }
        }
        .background(TraceAmbientBackground())
        .task {
            agent = AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor
            // Local consent sheet: show Actions cards immediately (no Reviewing stage theatre).
            if conductor.stage == .actions || (!conductor.cards.isEmpty && !supervisor.isBusy) {
                return
            }
            if conductor.stage == .reviewing && conductor.cards.isEmpty && !supervisor.isBusy {
                conductor.buildLocalOnly(store: store, projects: projects, agent: agent)
            }
        }
        .onChange(of: conductor.stage) { _, stage in
            if stage == .done || stage == .execute {
                model.finishCleanupReview()
            }
        }
    }

    private var header: some View {
        HStack(alignment: .center, spacing: TraceSpace.md) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Review cleanup")
                    .font(TraceType.screen)
                    .foregroundStyle(TraceColor.textPrimary)
                Text(scopeSubtitle)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
            }
            Spacer()
            Button("Close") {
                supervisor.dismissStatus()
                dismiss()
            }
            .buttonStyle(.bordered)
            .disabled(supervisor.isBusy)
        }
    }

    private var scopeSubtitle: String {
        switch scope {
        case .project(let p):
            return "\(p.displayName) · select items, then Move to Trash"
        case .allPermitted:
            return "\(projects.count) projects · select items, then Move to Trash"
        }
    }

    private var reviewingBody: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            Toggle("Use coding agent", isOn: $useAgent)
                .font(TraceType.body)
            if !conductor.milestones.isEmpty {
                VStack(alignment: .leading, spacing: 4) {
                    ForEach(conductor.milestones.suffix(6), id: \.self) { milestone in
                        Text("· \(milestone)")
                            .font(TraceType.meta)
                            .foregroundStyle(TraceColor.textSecondary)
                    }
                }
            }
            if !supervisor.isBusy {
                Button {
                    Task { await startReview() }
                } label: {
                    Label(supervisor.isFailed ? "Retry Reviewing" : "Start Reviewing", systemImage: TraceSymbol.run)
                }
                .buttonStyle(.borderedProminent)
                .tint(TraceColor.brand)
                .keyboardShortcut(.defaultAction)
            }
        }
    }

    private var actionsList: some View {
        VStack(alignment: .leading, spacing: TraceSpace.md) {
            Text("Select the items to review, then confirm with Move to Trash.")
                .font(TraceType.meta)
                .foregroundStyle(TraceColor.textSecondary)

            if conductor.cards.isEmpty {
                TraceStatusBanner(
                    kind: .info,
                    title: "No action cards yet",
                    detail: "Memory had nothing conservative to propose. Run Reviewing again after skills write events.",
                    primaryTitle: "Start Reviewing",
                    primaryAction: { Task { await startReview() } }
                )
            }

            ForEach(conductor.cards) { card in
                ActionCardRow(card: card) {
                    conductor.toggle(id: card.id)
                }
            }
        }
    }

    private var executeFooter: some View {
        let selected = conductor.cards.filter(\.selected)
        let bytes = selected.compactMap(\.bytes).reduce(0, +)
        return VStack(spacing: 0) {
            Divider().overlay(TraceColor.line.opacity(0.35))
            HStack(alignment: .center, spacing: TraceSpace.lg) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(selected.isEmpty
                          ? "Nothing selected"
                          : "\(selected.count) selected")
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(TraceColor.textPrimary)
                    Text(bytes > 0
                          ? "\(ByteCountFormatter.string(fromByteCount: Int64(bytes), countStyle: .file)) selected · reversible via Trash"
                          : "Exact selection is consent. Protected cards stay locked.")
                        .font(TraceType.meta)
                        .foregroundStyle(TraceColor.textSecondary)
                }
                Spacer()
                Button {
                    conductor.execute(store: store)
                } label: {
                    Label("Move \(selected.count) to Trash", systemImage: TraceSymbol.trash)
                }
                .buttonStyle(.borderedProminent)
                .tint(TraceColor.brand)
                .disabled(selected.isEmpty)
                .keyboardShortcut(.defaultAction)
            }
            .padding(.horizontal, TraceSpace.xxl)
            .padding(.vertical, TraceSpace.lg)
            .background(TraceColor.surface)
        }
    }

    private func startReview() async {
        guard !projects.isEmpty else {
            conductor.stage = .reviewing
            conductor.milestones = ["No projects in scope. Add a root in Setup or Settings."]
            return
        }
        conductor.stage = .reviewing
        conductor.cards = []
        conductor.results = []
        conductor.usage = .unavailable

        if useAgent {
            let payload = SkillComposer.reviewingPayload(projects: projects, store: store)
            let prompt = SkillComposer.compose(payload)
            let root = projects.first.map { store.projectRoot(for: $0) } ?? FileManager.default.homeDirectoryForCurrentUser.path
            conductor.milestones = [
                "Starting Reviewing for \(projects.count) project(s)…",
                "Opening \(agent.title) session…",
            ]
            await supervisor.start(kind: agent, projectRoot: root, resumeId: nil, prompt: prompt)
            conductor.usage = .unavailable
            store.refresh()

            // Stay on Reviewing when the agent never ran — do not fake an Actions pass.
            if supervisor.status == "error" || supervisor.status == "cancelled" {
                conductor.milestones.append("Agent session \(supervisor.status). Fix the session, then Start Reviewing again.")
                return
            }
            conductor.milestones.append("Agent finished: \(supervisor.status)")
            conductor.applyCards(from: projects, store: store, agent: agent, advanceToActions: true)
        } else {
            conductor.buildLocalOnly(store: store, projects: projects, agent: agent)
        }
    }

}

private struct ActionCardRow: View {
    let card: ActionCard
    let onToggle: () -> Void

    var body: some View {
        HStack(alignment: .top, spacing: TraceSpace.md) {
            Toggle("Select \(card.title)", isOn: Binding(
                get: { card.selected },
                set: { _ in onToggle() }
            ))
            .disabled(card.safety == .protected)
            .labelsHidden()
            .frame(width: TraceSpace.hit, height: TraceSpace.hit)

            CategoryLeadingMark(category: category(for: card))

            VStack(alignment: .leading, spacing: TraceSpace.sm) {
                HStack(alignment: .firstTextBaseline) {
                    Text(card.title)
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(TraceColor.textPrimary)
                    Spacer()
                    SafetyBadge(state: card.safety)
                }
                Text(card.summary)
                    .font(TraceType.body)
                    .foregroundStyle(TraceColor.textSecondary)
                ForEach(card.paths.prefix(3), id: \.self) { path in
                    PathLabel(path: path)
                }
                HStack(spacing: TraceSpace.sm) {
                    Text(card.projectId)
                        .font(TraceType.path)
                        .foregroundStyle(TraceColor.textSecondary)
                    OriginBadge(origin: .app)
                    if let bytes = card.bytes {
                        Text(ByteCountFormatter.string(fromByteCount: Int64(bytes), countStyle: .file))
                            .font(TraceType.path)
                            .foregroundStyle(TraceColor.freed)
                            .monospacedDigit()
                    }
                    if card.reversible {
                        Label("Trash-reversible", systemImage: TraceSymbol.trash)
                            .font(TraceType.caption)
                            .foregroundStyle(TraceColor.textSecondary)
                    }
                }
            }
        }
        .traceCard(selected: card.selected)
    }

    private func category(for card: ActionCard) -> StorageCategory {
        let lower = (card.title + card.summary).lowercased()
        if lower.contains("cache") { return .caches }
        if lower.contains("build") || lower.contains("dist") { return .builds }
        if lower.contains("worktree") { return .worktrees }
        if lower.contains("container") || lower.contains("docker") { return .containers }
        if lower.contains("model") { return .models }
        return .data
    }
}

