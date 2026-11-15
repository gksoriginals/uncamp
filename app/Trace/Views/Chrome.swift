import SwiftUI

/// Transparent window controls share one treatment; Run uses the bottom-right dock.
struct AppChrome<Content: View>: View {
    @ObservedObject var model: AppModel
    let content: Content

    private var store: TraceStore { model.store }
    private var pendingDecisions: [DecideLaterItem] {
        store.decideLater.filter { ($0.status ?? "open") == "open" || $0.status == "planned" }
    }
    private var decisionCount: Int { pendingDecisions.count }

    var body: some View {
        ZStack(alignment: .topTrailing) {
            content
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .padding(.top, 48)
                .padding(.bottom, 48)

            HStack {
                // Leading space reserved for window traffic lights
                Color.clear
                    .frame(width: 80, height: 28)

                Spacer()

                // Centered Segmented Control for Tracked vs Unconfigured
                if model.destination == .home {
                    HomeSegmentedPicker(model: model)
                        .allowsHitTesting(true)
                }

                Spacer()

                // Trailing controls: Notifications Bell + Settings
                HStack(spacing: 16) {
                    decisionsBell
                    Button {
                        withAnimation(.spring(response: 0.32, dampingFraction: 0.82)) {
                            model.showSettingsWindow.toggle()
                        }
                    } label: {
                        Image(systemName: "gearshape")
                            .font(.system(size: 15, weight: .medium))
                            .foregroundStyle(model.showSettingsWindow ? TraceColor.brand : TraceColor.textSecondary)
                            .frame(width: 28, height: 28)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Settings")
                }
                .frame(width: 80, alignment: .trailing)
                .allowsHitTesting(true)
            }
            .padding(.horizontal, TraceSpace.lg)
            .frame(height: 48)
            .allowsHitTesting(false)

            // Bottom chrome: Home stats lead; Scan for projects at trailing edge.
            VStack {
                Spacer(minLength: 0)
                HStack(alignment: .center, spacing: TraceSpace.md) {
                    if model.destination == .home {
                        HomeStatusDock(store: store)
                            .layoutPriority(0)
                    }
                    if store.isRefreshing || model.isScanningForProjects {
                        ProgressView().controlSize(.small)
                            .accessibilityLabel("Scanning projects and refreshing memory")
                    }
                    Spacer(minLength: TraceSpace.lg)
                    Button {
                        Task { await model.scanForProjects() }
                    } label: {
                        Image(systemName: "arrow.clockwise")
                            .font(.system(size: 13, weight: .medium))
                            .foregroundStyle(TraceColor.brand)
                            .rotationEffect(.degrees(model.isScanningForProjects ? 360 : 0))
                            .animation(model.isScanningForProjects ? .linear(duration: 1.0).repeatForever(autoreverses: false) : .default, value: model.isScanningForProjects)
                            .frame(width: 28, height: 28)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Scan for projects")
                    .disabled(model.isScanningForProjects)

                }
                .allowsHitTesting(true)
            }
            .padding(.horizontal, TraceSpace.lg)
            .padding(.bottom, TraceSpace.lg)
            .allowsHitTesting(false)

            // Centered Settings Window Overlay
            if model.showSettingsWindow {
                ZStack {
                    Color.black.opacity(0.52)
                        .ignoresSafeArea()
                        .onTapGesture {
                            withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
                                model.showSettingsWindow = false
                            }
                        }

                    VStack(spacing: 0) {
                        HStack {
                            Text("Settings")
                                .font(TraceType.section)
                                .foregroundStyle(TraceColor.textPrimary)
                            Spacer()
                            Button {
                                withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
                                    model.showSettingsWindow = false
                                }
                            } label: {
                                Image(systemName: "xmark")
                                    .font(.system(size: 12, weight: .semibold))
                                    .foregroundStyle(TraceColor.textSecondary)
                                    .frame(width: 24, height: 24)
                            }
                            .buttonStyle(.plain)
                            .keyboardShortcut(.cancelAction)
                        }
                        .padding(.horizontal, 20)
                        .padding(.top, 16)
                        .padding(.bottom, 12)

                        Divider().overlay(TraceColor.line.opacity(0.25))

                        SettingsView(model: model)
                            .frame(maxWidth: .infinity, maxHeight: .infinity)
                    }
                    .frame(width: 520, height: 500)
                    .background(TraceColor.surface)
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .overlay(
                        RoundedRectangle(cornerRadius: 12, style: .continuous)
                            .stroke(
                                LinearGradient(
                                    colors: [
                                        TraceColor.brandFlowStart.opacity(0.65),
                                        TraceColor.brandFlowMid.opacity(0.20),
                                        TraceColor.brandFlowEnd.opacity(0.50)
                                    ],
                                    startPoint: .topLeading,
                                    endPoint: .bottomTrailing
                                ),
                                lineWidth: 1.2
                            )
                    )
                    .shadow(color: Color.black.opacity(0.55), radius: 30, y: 14)
                    .shadow(color: TraceColor.glow.opacity(0.20), radius: 14)
                    .transition(.scale(scale: 0.95).combined(with: .opacity))
                }
                .zIndex(100)
            }

            // Centered Configure Project Agents Modal Overlay
            if let configuring = model.configuringProject {
                ConfigureProjectModal(project: configuring, model: model)
            }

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
                Image(systemName: model.showDecisionsPopover || decisionCount > 0 ? "bell.fill" : "bell")
                    .font(.system(size: 15, weight: .medium))
                    .foregroundStyle(decisionCount > 0 ? TraceColor.brand : TraceColor.textSecondary)
                    .frame(width: 28, height: 28)
                if decisionCount > 0 {
                    Text(decisionCount > 9 ? "9+" : "\(decisionCount)")
                        .font(.system(size: 8, weight: .bold))
                        .foregroundStyle(TraceColor.onBrand)
                        .padding(.horizontal, 3.5)
                        .padding(.vertical, 1)
                        .background(Capsule().fill(TraceColor.brandFlowStart))
                        .offset(x: 4, y: -4)
                }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(decisionCount == 0 ? "Notifications" : "Notifications, \(decisionCount)")
        .popover(isPresented: $model.showDecisionsPopover, arrowEdge: .top) {
            DecisionsPopover(model: model)
        }
    }

    private func chromeButton(title: String, symbol: String, selected: Bool = false,
                              busy: Bool = false, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 6) {
                if busy {
                    ProgressView().controlSize(.mini)
                } else {
                    Image(systemName: symbol)
                        .font(.system(size: 13, weight: .semibold))
                        .foregroundStyle(TraceColor.brand)
                }
                if title != "Settings" && !title.isEmpty {
                    Text(title)
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.textPrimary)
                }
            }
            .padding(.horizontal, title == "Settings" ? 8 : 10)
            .padding(.vertical, 6)
            .frame(minHeight: 32)
            .background(
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .fill(TraceColor.surface)
                    .overlay(
                        RoundedRectangle(cornerRadius: 8, style: .continuous)
                            .stroke(TraceColor.brand.opacity(selected ? 0.65 : 0.30), lineWidth: 1)
                    )
                    .shadow(color: TraceColor.glow.opacity(selected ? 0.25 : 0.08), radius: 4, x: 0, y: 1)
            )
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
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(resourceCount) items, \(reclaimedLabel) reclaimed")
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
    private var pendingDecisions: [DecideLaterItem] {
        store.decideLater.filter { ($0.status ?? "open") == "open" || $0.status == "planned" }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack {
                Text("Needs your decision").font(TraceType.section)
                Text("\(pendingDecisions.count)").font(TraceType.caption)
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
            if pendingDecisions.isEmpty {
                Text("Nothing waiting.")
                    .font(TraceType.meta)
                    .foregroundStyle(TraceColor.textSecondary)
                    .padding(.horizontal, TraceSpace.md)
                    .padding(.bottom, TraceSpace.md)
            } else {
                Divider().overlay(TraceColor.line.opacity(0.25))
                ScrollView {
                    LazyVStack(spacing: 0) {
                        ForEach(pendingDecisions) { item in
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
        .onChange(of: pendingDecisions.map(\.id)) { _, ids in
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
            Button("Dismiss") {
                model.store.updateQueueStatus(id: item.id, status: "resolved")
            }
            .buttonStyle(.bordered)
        }
        .padding(.horizontal, TraceSpace.md)
        .frame(height: 67)
        .background(selected ? TraceColor.elevated : Color.clear)
    }
}

/// Centered top toolbar segmented picker switching between Tracked and Unconfigured projects.
struct HomeSegmentedPicker: View {
    @ObservedObject var model: AppModel

    var body: some View {
        HStack(spacing: 2) {
            segmentButton(
                title: "Tracked",
                count: model.store.projects.count,
                isSelected: model.homeTab == .tracked
            ) {
                withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
                    model.homeTab = .tracked
                }
            }

            segmentButton(
                title: "Unconfigured",
                count: model.discoveredProjects.count,
                isSelected: model.homeTab == .unconfigured
            ) {
                withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
                    model.homeTab = .unconfigured
                }
            }
        }
        .padding(3)
        .background(
            RoundedRectangle(cornerRadius: 8, style: .continuous)
                .fill(TraceColor.elevated)
                .overlay(
                    RoundedRectangle(cornerRadius: 8, style: .continuous)
                        .stroke(TraceColor.line.opacity(0.35), lineWidth: 1)
                )
        )
    }

    private func segmentButton(title: String, count: Int, isSelected: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 6) {
                Text(title)
                    .font(.system(size: 12, weight: isSelected ? .semibold : .medium))
                    .foregroundStyle(isSelected ? TraceColor.textPrimary : TraceColor.textSecondary)

                if count > 0 {
                    Text("\(count)")
                        .font(.system(size: 10, weight: .bold))
                        .padding(.horizontal, 5)
                        .padding(.vertical, 1)
                        .background(
                            Capsule().fill(isSelected ? TraceColor.brand.opacity(0.18) : TraceColor.line.opacity(0.40))
                        )
                        .foregroundStyle(isSelected ? TraceColor.brand : TraceColor.textSecondary)
                }
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 4)
            .background(
                Group {
                    if isSelected {
                        RoundedRectangle(cornerRadius: 6, style: .continuous)
                            .fill(TraceColor.surface)
                            .shadow(color: Color.black.opacity(0.10), radius: 2, y: 1)
                    }
                }
            )
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}
