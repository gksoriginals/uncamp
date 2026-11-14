import SwiftUI

/// Home, Run and Ask at the top of the right rail; Settings at the bottom.
struct AppChrome: View {
    @ObservedObject var model: AppModel
    let content: AnyView

    private let railWidth: CGFloat = 56

    var body: some View {
        ZStack(alignment: .bottomTrailing) {
            HStack(spacing: 0) {
                content
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(Color.clear)
                    .padding(.top, 28)

                rightRail
                    .frame(width: railWidth)
                    .frame(maxHeight: .infinity)
                    .background(LinearGradient(colors: [TraceColor.elevated.opacity(0.65), TraceColor.surface.opacity(0.88)],
                                                startPoint: .top, endPoint: .bottom))
            }

            if model.showAskPanel {
                AskFloatingPanel(model: model)
                    .padding(.trailing, railWidth + TraceSpace.md)
                    .padding(.bottom, TraceSpace.lg)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
                    .zIndex(10)
            }
        }
        .background(TraceAmbientBackground())
        .tint(TraceColor.brand)
        .animation(.easeInOut(duration: 0.16), value: model.showAskPanel)
    }

    private var store: TraceStore { model.store }
    private var supervisor: SessionSupervisor { model.supervisor }

    private var rightRail: some View {
        VStack(spacing: TraceSpace.sm) {
            Color.clear
                .frame(height: TraceSpace.md)
                .accessibilityHidden(true)

            railIcon(title: "Home", symbol: TraceSymbol.home, selected: isHomeSelected) {
                model.destination = .home
            }
            // Actions
            Button {
                Task { await model.runInPlace(.allPermitted) }
            } label: {
                Group {
                    if supervisor.isBusy {
                        ProgressView().controlSize(.mini)
                    } else {
                        Image(systemName: TraceSymbol.run)
                    }
                }
                .font(.system(size: 14, weight: .semibold))
                .foregroundStyle(TraceColor.onBrand)
                .frame(width: TraceSpace.hit, height: TraceSpace.hit)
                .background(
                    RoundedRectangle(cornerRadius: 8, style: .continuous)
                        .fill(TraceColor.brand)
                )
                .contentShape(Rectangle())
            }
            .shadow(color: TraceColor.brand.opacity(0.32), radius: 10)
            .buttonStyle(.plain)
            .disabled(store.projects.isEmpty || supervisor.isBusy)
            .accessibilityLabel(supervisor.isBusy ? "Reviewing" : "Run")

            askChatButton
            Spacer(minLength: TraceSpace.md)
            railIcon(title: "Settings", symbol: TraceSymbol.settings, selected: isSettingsSelected) {
                model.destination = .settings
            }
        }
        .padding(.vertical, TraceSpace.md)
        .frame(maxWidth: .infinity)
    }

    private var askChatButton: some View {
        Button {
            if model.showAskPanel {
                model.closeAskPanel()
            } else {
                model.openAsk(projectId: nil, itemId: nil)
            }
        } label: {
            Image(systemName: TraceSymbol.ask)
                .font(.system(size: 16, weight: .semibold))
                .foregroundStyle(model.showAskPanel ? TraceColor.onBrand : TraceColor.textPrimary)
                .frame(width: 36, height: 36)
                .background(
                    Circle()
                        .fill(model.showAskPanel ? TraceColor.brand : TraceColor.elevated)
                )
                .overlay(
                    Circle()
                        .stroke(TraceColor.brand.opacity(model.showAskPanel ? 0 : 0.45), lineWidth: 1)
                )
                .contentShape(Circle())
        }
        .shadow(color: TraceColor.brand.opacity(model.showAskPanel ? 0.3 : 0.12), radius: 10)
        .buttonStyle(.plain)
        .keyboardShortcut("k", modifiers: .command)
        .accessibilityLabel(model.showAskPanel ? "Close Ask" : "Ask Trace")
        .accessibilityAddTraits(model.showAskPanel ? .isSelected : [])
        .padding(.top, TraceSpace.xs)
    }

    private func railIcon(title: String, symbol: String, selected: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: 14, weight: selected ? .semibold : .medium))
                .foregroundStyle(selected ? TraceColor.brand : TraceColor.textPrimary)
                .frame(width: TraceSpace.hit, height: TraceSpace.hit)
                .background(
                    RoundedRectangle(cornerRadius: 8, style: .continuous)
                        .fill(selected ? TraceColor.elevated : Color.clear)
                )
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(title)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private var isHomeSelected: Bool { model.destination == .home }
    private var isSettingsSelected: Bool { model.destination == .settings }
}
