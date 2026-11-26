import SwiftUI

struct RootView: View {
    @ObservedObject var model: AppModel
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.openSettings) private var openSettings
    @State private var hasScannedOnLaunch = false

    var body: some View {
        Group {
            if !model.store.hasCompletedSetup || model.destination == .setup {
                // Full Setup without chrome so the 4-step wizard owns the window.
                destinationView
            } else {
                AppChrome(model: model, content: mainContent)
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: .traceOpenSettings)) { _ in
            openSettings()
        }
        .task(id: scenePhase) {
            guard scenePhase == .active else { return }
            if !hasScannedOnLaunch {
                hasScannedOnLaunch = true
                await model.scanForProjects()
            }
            while !Task.isCancelled {
                if !model.supervisor.isBusy {
                    await model.store.refreshAutomaticallyIfStale(minInterval: 60)
                }
                do {
                    try await Task.sleep(for: .seconds(120), tolerance: .seconds(15))
                } catch {
                    break
                }
            }
        }
        .frame(minWidth: 780, minHeight: 560)
        .preferredColorScheme(model.appearanceMode.colorScheme)
        .sheet(item: $model.configuringProject) { project in
            ConfigureProjectModal(project: project, model: model)
        }
        .sheet(item: $model.itemMemoryPresentation) { presentation in
            ItemMemoryView(model: model, item: presentation.item, project: presentation.project)
        }
    }

    private var mainContent: some View {
        VStack(spacing: 0) {
            AgentActivityBanner(model: model)
            destinationView
        }
        .navigationTitle("")
        .toolbarTitleDisplayMode(.inline)
    }

    @ViewBuilder
    private var destinationView: some View {
        switch model.destination {
        case .setup:
            SetupView(model: model)
        case .home, .settings:
            Group {
                if let projectID = model.selectedProjectID,
                          let project = model.store.projects.first(where: { $0.id == projectID }) {
                    ProjectDetailView(project: project, model: model)
                } else {
                    InsightsView(model: model)
                }
            }
                .onAppear {
                    if model.destination == .settings {
                        model.destination = .home
                        openSettings()
                    }
                }
        }
    }

}

private struct AgentActivityBanner: View {
    @ObservedObject var model: AppModel

    var body: some View {
        Group {
            if model.supervisor.isBusy {
                let needsAnswer = model.supervisor.pendingPermission != nil
                TraceStatusBanner(
                    kind: .working,
                    title: needsAnswer ? "Needs your answer" : "Working · \(model.activeRunLabel ?? "your projects")",
                    detail: model.supervisor.pendingPermission?.message ?? model.supervisor.statusDetail.ifEmpty("Working…"),
                    primaryTitle: needsAnswer ? "Allow once" : "Stop",
                    primaryAction: {
                        if needsAnswer {
                            Task { await model.supervisor.replyToPermission(allow: true) }
                        } else {
                            Task { await model.supervisor.cancel() }
                        }
                    },
                    secondaryTitle: needsAnswer ? "Reject" : nil,
                    secondaryAction: needsAnswer ? { Task { await model.supervisor.replyToPermission(allow: false) } } : nil,
                    tertiaryTitle: needsAnswer ? "Stop" : nil,
                    tertiaryAction: needsAnswer ? { Task { await model.supervisor.cancel() } } : nil
                )
                .padding(.horizontal, TraceSpace.windowPad)
                .padding(.top, TraceSpace.sm)
            }
        }
    }
}

private extension String {
    func ifEmpty(_ fallback: String) -> String {
        trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? fallback : self
    }
}
