import SwiftUI

/// Floating controls sit over the canvas without a toolbar or dock background.
struct AppChrome<Content: View>: View {
    @ObservedObject var model: AppModel
    let content: Content

    private var store: TraceStore { model.store }
    private var pendingDecisions: [DecideLaterItem] {
        store.decideLater.filter { ($0.status ?? "open") == "open" || $0.status == "planned" }
    }
    private var decisionCount: Int { pendingDecisions.count }

    var body: some View {
        ZStack {
            content
                .safeAreaInset(edge: .top, spacing: 0) { Color.clear.frame(height: 48) }
                .safeAreaInset(edge: .bottom, spacing: 0) { Color.clear.frame(height: 48) }
                .frame(maxWidth: .infinity, maxHeight: .infinity)

            VStack(spacing: 0) {
                topToolbar.frame(height: 48)
                Spacer(minLength: 0)
                bottomDock.frame(height: 48)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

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

    private var topToolbar: some View {
        ZStack {
            HStack {
                // Leading space reserved for window traffic lights
                Color.clear
                    .frame(width: 80, height: 28)

                Spacer()

                // Trailing controls: deferred notes + Settings
                HStack(spacing: 12) {
                    decisionsBell
                    Button {
                        withAnimation(.spring(response: 0.32, dampingFraction: 0.82)) {
                            model.showSettingsWindow.toggle()
                        }
                    } label: {
                        ZStack(alignment: .topTrailing) {
                            Image(systemName: "gearshape")
                                .font(.system(size: 15, weight: .medium))
                                .foregroundStyle(model.showSettingsWindow ? TraceColor.brand : TraceColor.textSecondary)
                                .frame(width: 28, height: 28)
                            if !model.discoveredProjects.isEmpty {
                                Circle()
                                    .fill(TraceColor.brandFlowStart)
                                    .frame(width: 7, height: 7)
                                    .offset(x: -2, y: 2)
                            }
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(model.discoveredProjects.isEmpty
                        ? "Settings"
                        : "Settings, \(model.discoveredProjects.count) unconfigured projects")
                }
                .traceGlassPill(interactive: true)
                .fixedSize()
            }
            .padding(.horizontal, TraceSpace.lg)

            if model.destination == .home {
                HomeSectionPicker(model: model)
            }
        }
        .frame(maxWidth: .infinity)
    }

    private var bottomDock: some View {
        HStack(alignment: .center, spacing: TraceSpace.md) {
            if store.isRefreshing || model.isScanningForProjects {
                ProgressView().controlSize(.small)
                    .accessibilityLabel("Scanning projects and refreshing memory")
            }
            Spacer(minLength: TraceSpace.lg)
        }
        .padding(.horizontal, TraceSpace.lg)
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
        .accessibilityLabel(decisionCount == 0 ? "Deferred notes" : "Deferred notes, \(decisionCount)")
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
                Text("Deferred notes").font(TraceType.section)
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
                .scrollIndicators(.never)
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

/// Top-centered destination switch for the two Home surfaces.
struct HomeSectionPicker: View {
    @ObservedObject var model: AppModel

    var body: some View {
        HStack(spacing: 2) {
            segmentButton(title: "Projects", symbol: "square.grid.2x2", section: .projects)
            segmentButton(title: "Insights", symbol: "chart.bar.xaxis", section: .insights)
        }
        .padding(3)
        .traceGlassPill(interactive: true)
    }

    private func segmentButton(title: String, symbol: String, section: AppModel.HomeSection) -> some View {
        let isSelected = model.homeSection == section
        return Button {
            withAnimation(.spring(response: 0.28, dampingFraction: 0.88)) {
                model.homeSection = section
            }
        } label: {
            HStack(spacing: 6) {
                Image(systemName: symbol)
                    .font(.system(size: 11, weight: .medium))
                Text(title)
                    .font(.system(size: 12, weight: isSelected ? .semibold : .medium))
                    .foregroundStyle(isSelected ? TraceColor.textPrimary : TraceColor.textSecondary)
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 4)
            .foregroundStyle(isSelected ? TraceColor.textPrimary : TraceColor.textSecondary)
            .background(
                Group {
                    if isSelected {
                        RoundedRectangle(cornerRadius: 6, style: .continuous)
                            .fill(TraceColor.elevated)
                    }
                }
            )
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(title)
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }
}
