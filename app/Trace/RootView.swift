import SwiftUI

struct RootView: View {
    @ObservedObject var model: AppModel
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        Group {
            if !model.store.hasCompletedSetup || model.destination == .setup {
                // Full Setup without chrome so the 4-step wizard owns the window.
                destinationView
            } else {
                AppChrome(model: model, content: destinationView)
            }
        }
        .task(id: scenePhase) {
            guard scenePhase == .active else { return }
            await model.scanForProjects()
            while !Task.isCancelled {
                if !model.supervisor.isBusy {
                    await model.store.refreshAutomatically()
                }
                do { try await Task.sleep(for: .seconds(15)) } catch { break }
            }
        }
        .frame(minWidth: 720, minHeight: 560)
        .preferredColorScheme(model.appearanceMode.colorScheme)
        .sheet(item: $model.itemMemoryPresentation) { presentation in
            ItemMemoryView(model: model, item: presentation.item, project: presentation.project)
        }
    }

    @ViewBuilder
    private var destinationView: some View {
        switch model.destination {
        case .setup:
            SetupView(model: model)
        case .home, .settings:
            Group {
                switch model.mainSection {
                case .insights:
                    InsightsView(model: model)
                case .projects:
                    HomeView(model: model)
                }
            }
                .onAppear {
                    if model.destination == .settings {
                        model.destination = .home
                        model.showSettingsWindow = true
                    }
                }
        }
    }

}
