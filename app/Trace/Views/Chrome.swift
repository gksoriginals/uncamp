import SwiftUI

/// Transparent window controls share one treatment; Run uses the bottom-right dock.
struct AppChrome<Content: View>: View {
    @ObservedObject var model: AppModel
    let content: Content

    private var store: TraceStore { model.store }
    private var decisionCount: Int { store.decideLater.count }

    var body: some View {
        ZStack(alignment: .topTrailing) {
            content
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .padding(.top, 48)
                .padding(.bottom, 48)

            HStack(spacing: TraceSpace.sm) {
                decisionsBell
                chromeButton(title: "Settings", symbol: TraceSymbol.settings, selected: model.destination == .settings) {
                    model.destination = .settings
                }
            }
            .frame(height: 48)
            .padding(.trailing, TraceSpace.lg)

            // Bottom chrome: Home stats lead; Run stays at the trailing edge.
            VStack {
                Spacer(minLength: 0)
                HStack(alignment: .center, spacing: TraceSpace.md) {
                    if model.destination == .home {
                        HomeStatusDock(store: store)
                            .layoutPriority(0)
                    }
                    if store.isRefreshing {
                        ProgressView().controlSize(.small)
                            .accessibilityLabel("Refreshing local memory")
                    }
                    Spacer(minLength: TraceSpace.lg)
                    chromeButton(title: model.supervisor.isBusy ? "Reviewing" : "Run", symbol: TraceSymbol.run,
                                 busy: model.supervisor.isBusy) {
                        Task { await model.runInPlace(.allPermitted) }
                    }
                    .disabled(store.projects.isEmpty || model.supervisor.isBusy || model.itemUpdate?.busy == true)

                }
            }
            .padding(.horizontal, TraceSpace.lg)
            .padding(.bottom, TraceSpace.lg)


        }
        .background(TraceAmbientBackground())
        .ignoresSafeArea(.container, edges: .top)
        .tint(TraceColor.brand)
    }

    private var decisionsBell: some View {
        Button {
            model.showDecisionsPopover.toggle()
        } label: {
            ZStack(alignment: .topTrailing) {
                Image(systemName: model.showDecisionsPopover || decisionCount > 0
                      ? TraceSymbol.decideLaterFill : TraceSymbol.decideLater)
                    .font(.system(size: 16, weight: .medium))
                    .foregroundStyle(TraceColor.textPrimary)
                    .frame(width: 36, height: 36)
                    .background(RoundedRectangle(cornerRadius: 8, style: .continuous)
                        .fill(model.showDecisionsPopover ? TraceColor.brand.opacity(0.18) : .clear))
                if decisionCount > 0 {
                    Text(decisionCount > 9 ? "9+" : "\(decisionCount)")
                        .font(.system(size: 9, weight: .bold))
                        .foregroundStyle(TraceColor.textPrimary)
                        .padding(.horizontal, 4)
                        .padding(.vertical, 1)
                        .background(Capsule().fill(TraceColor.review))
                        .offset(x: 2, y: -2)
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(decisionCount == 0 ? "Needs your decision" : "Needs your decision, \(decisionCount)")
        .popover(isPresented: $model.showDecisionsPopover, arrowEdge: .top) {
            DecisionsPopover(model: model)
        }
    }

    private func chromeButton(title: String, symbol: String, selected: Bool = false,
                              busy: Bool = false, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Group {
                if busy { ProgressView().controlSize(.mini) }
                else { Image(systemName: symbol) }
            }
            .font(.system(size: 16, weight: .medium))
            .foregroundStyle(TraceColor.textPrimary)
            .frame(width: 36, height: 36)
            .background(RoundedRectangle(cornerRadius: 8, style: .continuous)
                .fill(selected ? TraceColor.brand.opacity(0.18) : .clear))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(title)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

/// Compact Home totals beside Run; project cards carry their own per-project total.
struct HomeStatusDock: View {
    @ObservedObject var store: TraceStore

    var body: some View {
        HStack(spacing: TraceSpace.md) {
            statusFigure(value: "\(resourceCount)", label: "items")
            statusFigure(value: reclaimedLabel, label: "reclaimed")
            statusFigure(value: "\(store.projects.count)", label: "projects")
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(resourceCount) items, \(reclaimedLabel) reclaimed, \(store.projects.count) projects")
    }

    private var resourceCount: Int {
        store.itemsByProject.values.reduce(0) { $0 + $1.count }
    }

    private var reclaimedLabel: String {
        let bytes = store.activity.reclaimedByProject.values.reduce(Int64(0)) { $0 + $1.bytes }
        let unknown = store.activity.reclaimedByProject.values.reduce(0) { $0 + $1.unknownCount }
        let value = ByteCountFormatter.string(fromByteCount: bytes, countStyle: .file)
        return unknown > 0 ? (bytes > 0 ? "≥ \(value)" : "Unknown") : value
    }

    private func statusFigure(value: String, label: String) -> some View {
        HStack(spacing: 5) {
            Text(value)
                .font(.system(size: 13, weight: .semibold).monospacedDigit())
                .foregroundStyle(TraceColor.textPrimary)
            Text(label)
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
        }
    }
}
private struct DecisionsPopover: View {
    @ObservedObject var model: AppModel
    @State private var selected: Set<String> = []

    private var store: TraceStore { model.store }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack {
                Text("Needs your decision").font(TraceType.section)
                Text("\(store.decideLater.count)").font(TraceType.caption)
                    .padding(.horizontal, 6).padding(.vertical, 2)
                    .background(Capsule().fill(TraceColor.elevated))
                Spacer(minLength: TraceSpace.sm)
                if !selected.isEmpty {
                    Button("Keep") { resolve("kept") }.disabled(selected.isEmpty)
                    Button("Defer") { resolve("deferred") }.disabled(selected.isEmpty)
                }
            }
            .buttonStyle(.bordered)
            .padding(TraceSpace.md)
            if store.decideLater.isEmpty {
                Text("Nothing waiting.")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
                    .padding(.horizontal, TraceSpace.md)
                    .padding(.bottom, TraceSpace.md)
            } else {
                Divider().overlay(TraceColor.line.opacity(0.25))
                ScrollView {
                    LazyVStack(spacing: 0) {
                        ForEach(store.decideLater) { item in
                            DecisionChecklistRow(model: model, item: item, selected: Binding(
                                get: { selected.contains(item.id) },
                                set: { on in
                                    if on { selected.insert(item.id) }
                                    else { selected.remove(item.id) }
                                }
                            ))
                            Divider().overlay(TraceColor.line.opacity(0.2))
                        }
                    }
                }
                .frame(minWidth: 420, maxHeight: 280)
            }
        }
        .padding(.bottom, TraceSpace.sm)
        .onChange(of: store.decideLater.map(\.id)) { _, ids in
            selected.formIntersection(ids)
        }
    }

    private func resolve(_ status: String) {
        let ids = selected
        selected.removeAll()
        for id in ids { store.updateQueueStatus(id: id, status: status) }
    }
}

struct DecisionChecklistRow: View {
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

        }
        .padding(.horizontal, TraceSpace.md)
        .frame(height: 67)
        .background(selected ? TraceColor.elevated : Color.clear)
    }
}
