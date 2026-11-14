import SwiftUI

struct RootView: View {
    @ObservedObject var model: AppModel

    var body: some View {
        Group {
            if !model.store.hasCompletedSetup || model.destination == .setup {
                // Full Setup without chrome so the 4-step wizard owns the window.
                SetupView(model: model)
            } else {
                AppChrome(model: model, content: AnyView(destinationView))
            }
        }
        .frame(minWidth: 980, minHeight: 680)
        .preferredColorScheme(colorScheme)
        .sheet(item: $model.reviewPresentation) { presentation in
            RunView(model: model, scope: presentation.scope)
                .frame(minWidth: 880, minHeight: 620)
                .interactiveDismissDisabled(model.supervisor.isBusy)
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

    private var colorScheme: ColorScheme? {
        switch model.store.settings.appearance {
        case "light": return .light
        case "dark": return .dark
        default: return nil
        }
    }
}
