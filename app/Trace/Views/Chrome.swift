import SwiftUI

/// Floating controls sit over the canvas without a toolbar or dock background.
struct AppChrome<Content: View>: View {
    @ObservedObject var model: AppModel
    let content: Content

    var body: some View {
        ZStack {
            content
                .safeAreaInset(edge: .top, spacing: 0) { Color.clear.frame(height: 48) }
                .safeAreaInset(edge: .bottom, spacing: 0) {
                    Color.clear.frame(height: 48)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)

            VStack(spacing: 0) {
                topToolbar.frame(height: 48)
                Spacer(minLength: 0)
                bottomDock.frame(height: bottomDockHeight, alignment: .bottom)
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

                HStack(spacing: 12) {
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
                Picker("Main view", selection: $model.mainSection) {
                    ForEach(AppModel.MainSection.allCases) { section in
                        Text(section.title).tag(section)
                    }
                }
                .labelsHidden()
                .pickerStyle(.segmented)
                .frame(width: 236)
                .accessibilityLabel("Main view")
                .accessibilityHint("Choose Insights or Projects")
                .transition(.opacity)
            }

        }
        .frame(maxWidth: .infinity)
    }

    private var bottomDock: some View {
        HStack(alignment: .bottom, spacing: TraceSpace.md) {
            Spacer(minLength: TraceSpace.lg)
            RefreshActivityIndicator(state: model.store.refreshIndicator,
                                     isScanning: model.isScanningForProjects)
        }
        .padding(.horizontal, TraceSpace.lg)
    }
    private var bottomDockHeight: CGFloat { 48 }
}

private struct RefreshActivityIndicator: View {
    @ObservedObject var state: TraceRefreshIndicator
    let isScanning: Bool

    var body: some View {
        if state.isRefreshing || isScanning {
            ProgressView().controlSize(.small)
                .accessibilityLabel("Scanning projects and refreshing memory")
        }
    }
}
