import SwiftUI

/// Transparent window controls share one treatment; Chat remains at bottom-right.
struct AppChrome: View {
    @ObservedObject var model: AppModel
    let content: AnyView

    var body: some View {
        ZStack(alignment: .topTrailing) {
            content
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .padding(.top, 48)
                .padding(.bottom, 48)

            HStack(spacing: TraceSpace.sm) {
                chromeButton(title: "Home", symbol: TraceSymbol.home, selected: model.destination == .home) {
                    model.destination = .home
                }
                chromeButton(title: model.supervisor.isBusy ? "Reviewing" : "Run", symbol: TraceSymbol.run,
                             busy: model.supervisor.isBusy) {
                    Task { await model.runInPlace(.allPermitted) }
                }
                .disabled(model.store.projects.isEmpty || model.supervisor.isBusy)
                chromeButton(title: "Settings", symbol: TraceSymbol.settings, selected: model.destination == .settings) {
                    model.destination = .settings
                }
            }
            .padding(.top, 6)
            .padding(.trailing, TraceSpace.lg)

            VStack {
                Spacer(minLength: 0)
                HStack {
                    Spacer(minLength: 0)
                    chromeButton(title: model.showAskPanel ? "Close Ask" : "Ask Trace", symbol: TraceSymbol.ask,
                                 selected: model.showAskPanel) {
                        if model.showAskPanel { model.closeAskPanel() }
                        else { model.openAsk(projectId: nil, itemId: nil) }
                    }
                    .keyboardShortcut("k", modifiers: .command)
                }
            }
            .padding(TraceSpace.lg)

            if model.showAskPanel {
                VStack {
                    Spacer(minLength: 0)
                    HStack {
                        Spacer(minLength: 0)
                        AskFloatingPanel(model: model)
                    }
                }
                .padding(.trailing, TraceSpace.lg)
                .padding(.bottom, 60)
                .transition(.move(edge: .bottom).combined(with: .opacity))
                .zIndex(10)
            }
        }
        .background(TraceAmbientBackground())
        .ignoresSafeArea(.container, edges: .top)
        .tint(TraceColor.brand)
        .animation(.easeInOut(duration: 0.16), value: model.showAskPanel)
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
