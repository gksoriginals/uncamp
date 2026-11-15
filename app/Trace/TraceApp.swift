import SwiftUI
import AppKit

@main
struct TraceApp: App {
    @StateObject private var model = AppModel()
    @NSApplicationDelegateAdaptor(TraceApplicationDelegate.self) private var delegate

    var body: some Scene {
        WindowGroup {
            RootView(model: model)
                .unifiedTitleBar(mode: model.appearanceMode)
                .onAppear {
                    delegate.model = model
                    NSApp.setActivationPolicy(.regular)
                }
        }
        .windowStyle(.hiddenTitleBar)
        .defaultSize(width: 920, height: 700)
        .commands {
            CommandGroup(replacing: .newItem) {}
            CommandMenu("Trace") {
                Button("Home") {
                    model.openMain(to: .home)
                }
                Button("Settings…") {
                    model.openMain(to: .settings)
                }
                Divider()
                Button("Stop agent") {
                    Task { await model.supervisor.cancel() }
                }
            }
        }

        Settings {
            SettingsView(model: model)
                .frame(minWidth: 480, minHeight: 420)
        }
    }
}

/// Drain only Trace-owned agent work before quitting the window app.
@MainActor
final class TraceApplicationDelegate: NSObject, NSApplicationDelegate {
    weak var model: AppModel?
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let model, model.itemUpdate?.busy == true || model.supervisor.isBusy else { return .terminateNow }
        Task {
            await model.cancelItemUpdate()
            await model.supervisor.cancel()
            sender.reply(toApplicationShouldTerminate: true)
        }
        return .terminateLater
    }
}
