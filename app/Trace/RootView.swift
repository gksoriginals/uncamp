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
            while !Task.isCancelled {
                if !model.supervisor.isBusy {
                    await model.store.refreshAutomatically()
                }
                do { try await Task.sleep(for: .seconds(5)) } catch { break }
            }
        }
        .frame(minWidth: 720, minHeight: 560)
        .preferredColorScheme(.dark)
        .sheet(item: $model.reviewPresentation) { presentation in
            RunView(model: model, scope: presentation.scope)
                .frame(minWidth: 720, minHeight: 560)
                .interactiveDismissDisabled(model.supervisor.isBusy)
        }
        .sheet(item: $model.itemMemoryPresentation) { presentation in
            ItemMemoryView(model: model, item: presentation.item, project: presentation.project)
        }
        .onChange(of: model.store.settings.backgroundReviewEnabled) { _, _ in
            model.background.restart()
        }
    }

    @ViewBuilder
    private var destinationView: some View {
        switch model.destination {
        case .setup:
            SetupView(model: model)
        case .home:
            HomeView(model: model)
        case .settings:
            SettingsView(model: model)
        }
    }

}
