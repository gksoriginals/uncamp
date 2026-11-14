import SwiftUI
import AppKit

/// Cross-project outcomes and decisions. Projects are managed in Setup and Settings.
/// Layout matches the confirmed dogfood binary + Pencil “Home — two-col cards”.
struct HomeView: View {
    @ObservedObject var model: AppModel
    @Environment(\.scenePhase) private var scenePhase

    private var store: TraceStore { model.store }
    private var supervisor: SessionSupervisor { model.supervisor }

    @State private var showingAllActivity = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                Text("Trace").font(TraceType.screen)
                if let error = store.loadError {
                    TraceStatusBanner(kind: .error, title: "Could not load local files", detail: error,
                                      primaryTitle: "Try again", primaryAction: { store.refresh(reloadSettings: false) })
                }
                agentBanner
                actionsSection
            }
            .padding(.horizontal, 20)
            .padding(.top, 8)
            .padding(.bottom, 8)
            .frame(maxWidth: .infinity, alignment: .topLeading)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Color.clear)
        .onChange(of: model.pendingExpandActivityId) { _, id in
            guard let id else { return }
            if let index = store.activity.cards.firstIndex(where: { $0.id == id }), index > 0 {
                showingAllActivity = true
            }
            model.pendingExpandActivityId = nil
        }
        .task {
            while !Task.isCancelled {
                if scenePhase == .active, !supervisor.isBusy {
                    store.refresh(reloadSettings: false)
                }
                do { try await Task.sleep(for: .seconds(5)) } catch { break }
            }
        }
    }

    private var visibleCards: [ActivityCard] {
        let cards = store.activity.cards
        if showingAllActivity { return cards }
        return Array(cards.prefix(1))
    }

    private var actionsSection: some View {
        let cards = store.activity.cards
        let visible = visibleCards
        return VStack(alignment: .leading, spacing: 8) {
            Text("Actions")
                .font(TraceType.section)
                .foregroundStyle(TraceColor.textSecondary)
            if visible.isEmpty {
                Text("Nothing recorded yet.")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
            } else {
                VStack(spacing: 8) {
                    // Binary: ForEach(card) -> ActionSessionCard(model, card) only.
                    ForEach(visible) { card in
                        ActionSessionCard(model: model, card: card)
                    }
                }
                if cards.count > 1 {
                    Button(showingAllActivity ? "Show less" : "Show more") {
                        withAnimation(.easeInOut(duration: 0.2)) {
                            showingAllActivity.toggle()
                        }
                    }
                    .buttonStyle(.plain)
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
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
            }
        }
        .frame(maxWidth: .infinity, minHeight: supervisor.showsHomeBanner || model.lastRunOutcome != nil ? 88 : 0,
               alignment: .top)
    }
}

private extension String {
    func ifEmpty(_ fallback: String) -> String {
        trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? fallback : self
    }
}

/// Two-column glass card — matches dogfood binary members (`footerMeta`, `wrapWords`, fixed checklist width).
private struct ActionSessionCard: View {
    @ObservedObject var model: AppModel
    let card: ActivityCard

    @State private var confirmTrashPath: String?
    @State private var confirmRestoreStep: ActivityStep?
    @State private var statusMessage: String?

    /// Pencil checklist column width on the 520pt Home artboard.
    private static let checklistWidth: CGFloat = 168

    private var hasActions: Bool {
        card.showsCleanupActions || card.canRestore
    }

    private var primaryProposal: ActivityStep? {
        card.actionableSteps.first { $0.showsCleanupActions && $0.kind == .proposal }
    }

    private var dateLabel: String {
        ActivitySummary.date(card.at)?.formatted(.dateTime.day().month()) ?? "—"
    }

    private var projectName: String {
        guard let id = card.projectId else { return "" }
        return model.store.projects.first(where: { $0.id == id })?.displayName ?? id
    }

    /// Bottom-leading: `14 Nov · 140.5 MB · trace`.
    private var footerMeta: String {
        var parts = [dateLabel]
        if let bytes = card.bytes, bytes >= 0 {
            parts.append(ByteCountFormatter.string(fromByteCount: Int64(bytes), countStyle: .file))
        }
        if !projectName.isEmpty {
            parts.append(projectName)
        }
        return parts.joined(separator: " · ")
    }

    var body: some View {
        HStack(alignment: .top, spacing: 16) {
            // Story column (fills remaining width).
            VStack(alignment: .leading, spacing: 0) {
                Text(Self.wrapWords(card.summary, maxPerLine: 7))
                    .font(.system(size: 15, weight: .medium))
                    .foregroundStyle(TraceColor.textPrimary)
                    .lineSpacing(4)
                    .multilineTextAlignment(.leading)
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .accessibilityLabel(card.summary)
                Spacer(minLength: 8)
                Text(footerMeta)
                    .font(.system(size: 12, weight: .medium))
                    .foregroundStyle(TraceColor.textSecondary)
            }
            .frame(maxWidth: .infinity, alignment: .leading)

            // Checklist column — fixed 168pt (Pencil + binary frame(width:)).
            VStack(alignment: .leading, spacing: 8) {
                ActionStepChecklist(steps: card.steps)
                if hasActions {
                    cardButtons
                }
            }
            .frame(width: Self.checklistWidth, alignment: .leading)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(TraceGlassCard())
        .confirmationDialog("Move to Trash?", isPresented: Binding(
            get: { confirmTrashPath != nil },
            set: { if !$0 { confirmTrashPath = nil } }
        ), titleVisibility: .visible) {
            Button("Move to Trash", role: .destructive) {
                if let path = confirmTrashPath { trash(path) }
                confirmTrashPath = nil
            }
        } message: {
            Text(confirmTrashPath ?? "This item")
        }
        .confirmationDialog("Restore this item?", isPresented: Binding(
            get: { confirmRestoreStep != nil },
            set: { if !$0 { confirmRestoreStep = nil } }
        ), titleVisibility: .visible) {
            Button("Restore") {
                if let step = confirmRestoreStep { restore(step) }
                confirmRestoreStep = nil
            }
        } message: {
            Text("Restore to \(confirmRestoreStep?.path ?? "its original location"). An existing destination will never be overwritten.")
        }
        .alert("Trace", isPresented: Binding(get: { statusMessage != nil }, set: { if !$0 { statusMessage = nil } })) {
            Button("OK") { statusMessage = nil }
        } message: { Text(statusMessage ?? "") }
    }

    /// Soft line breaks so the story column stays dense (present in the dogfood binary).
    static func wrapWords(_ text: String, maxPerLine: Int) -> String {
        let words = text.split(whereSeparator: \.isWhitespace).map(String.init)
        guard !words.isEmpty, maxPerLine > 0 else { return text }
        var lines: [String] = []
        var line: [String] = []
        for word in words {
            line.append(word)
            if line.count >= maxPerLine {
                lines.append(line.joined(separator: " "))
                line = []
            }
        }
        if !line.isEmpty { lines.append(line.joined(separator: " ")) }
        return lines.joined(separator: "\n")
    }

    @ViewBuilder
    private var cardButtons: some View {
        if let proposal = primaryProposal {
            HStack(spacing: 6) {
                if proposal.path != nil {
                    Button("Move to Trash") { confirmTrashPath = proposal.path }
                        .buttonStyle(.borderedProminent)
                        .tint(TraceColor.brand)
                        .controlSize(.small)
                        .disabled(model.supervisor.isBusy)
                }
                Button("Review…") {
                    if let project = model.store.projects.first(where: { $0.id == card.projectId }) {
                        model.openCleanupReview(.project(project))
                    } else {
                        model.openCleanupReview(.allPermitted)
                    }
                }
                .buttonStyle(.bordered)
                .controlSize(.small)
                .disabled(model.supervisor.isBusy || model.store.projects.isEmpty)
                Button { model.openAsk(projectId: card.projectId, itemId: nil) } label: {
                    Image(systemName: TraceSymbol.ask)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Ask about this cleanup")
            }
        } else if let restoreStep = card.actionableSteps.first(where: \.canRestore) {
            Button("Restore") { confirmRestoreStep = restoreStep }
                .buttonStyle(.bordered)
                .controlSize(.small)
        }
    }

    private func trash(_ path: String) {
        let message = model.trashExactPath(path, projectId: card.projectId)
        if !message.isEmpty { statusMessage = message }
    }

    private func restore(_ step: ActivityStep) {
        guard let entry = step.journal else { return }
        if let error = TrashService.undo(entry: entry) {
            statusMessage = error
            return
        }
        do {
            try model.store.database.recordRestore(id: entry.id)
            statusMessage = "Restored to its original location."
        } catch {
            statusMessage = "Restored, but the local receipt could not be updated: \(error.localizedDescription)"
        }
        model.store.refresh(reloadSettings: false)
    }
}

/// Full session checklist — 12pt check + label; fixed column supplies width.
private struct ActionStepChecklist: View {
    let steps: [ActivityStep]

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            ForEach(steps) { step in
                HStack(alignment: .firstTextBaseline, spacing: 6) {
                    Image(systemName: "checkmark.circle.fill")
                        .font(.system(size: 14))
                        .foregroundStyle(TraceColor.brand)
                        .frame(width: 14, height: 14)
                        .padding(.top, 1)
                    Text(label(for: step))
                        .font(.system(size: 13, weight: .medium))
                        .foregroundStyle(TraceColor.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel(steps.map { label(for: $0) }.joined(separator: ", "))
    }

    private func label(for step: ActivityStep) -> String {
        let caption = step.shortCaption.trimmingCharacters(in: .whitespacesAndNewlines)
        if caption.isEmpty || caption.caseInsensitiveCompare(step.label) == .orderedSame {
            return step.label
        }
        return "\(step.label) \(caption)"
    }
}
