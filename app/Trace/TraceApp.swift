import SwiftUI
import AppKit

@main
struct TraceApp: App {
    @StateObject private var model = AppModel()
    @NSApplicationDelegateAdaptor(TraceApplicationDelegate.self) private var delegate

    var body: some Scene {
        WindowGroup {
            RootView(model: model)
                .onAppear {
                    delegate.model = model
                    NSApp.setActivationPolicy(.regular)
                }
        }
        .windowStyle(.titleBar)
        .windowToolbarStyle(.unifiedCompact)
        .defaultSize(width: 920, height: 700)
        .windowResizability(.contentMinSize)
        .commands {
            CommandGroup(replacing: .newItem) {}
            CommandMenu("Navigate") {
                Button("Set Up Trace…") {
                    model.openSetup()
                }
                .keyboardShortcut(",", modifiers: [.command, .shift])
                Divider()
                Button("Insights") {
                    model.destination = .home
                    model.selectedProjectID = nil
                }
                .keyboardShortcut("1", modifiers: .command)
                if !model.store.projects.isEmpty {
                    Divider()
                    ForEach(model.store.projects) { project in
                        Button(project.displayName) {
                            model.destination = .home
                            model.selectedProjectID = project.id
                        }
                    }
                }
            }
            CommandMenu("Agent") {
                Divider()
                Button("Stop agent") {
                    Task { await model.supervisor.cancel() }
                }
                .keyboardShortcut(".", modifiers: [.command, .option])
                .disabled(!model.supervisor.isBusy)
            }
        }

        Settings {
            SettingsView(model: model)
                .frame(minWidth: 600, minHeight: 500)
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
