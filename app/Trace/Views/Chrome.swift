import SwiftUI

/// Content + narrow right icon rail. Destinations first, then actions, Ask at the bottom.
struct AppChrome: View {
    @ObservedObject var model: AppModel
    let content: AnyView

    private let railWidth: CGFloat = 56

    var body: some View {
        ZStack(alignment: .bottomTrailing) {
            HStack(spacing: 0) {
                content
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(TraceColor.canvas)
                    .padding(.top, 28)

                Rectangle()
                    .fill(TraceColor.line.opacity(0.35))
                    .frame(width: 1)

                rightRail
                    .frame(width: railWidth)
                    .frame(maxHeight: .infinity)
                    .background(TraceColor.surface)
            }

            if model.showAskPanel {
                AskFloatingPanel(model: model)
                    .padding(.trailing, railWidth + TraceSpace.md)
                    .padding(.bottom, TraceSpace.lg)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
                    .zIndex(10)
            }
        }
        .background(TraceColor.canvas)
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

            // Destinations — project memory/history live on Home cards, not a separate rail icon.
            railIcon(title: "Home", symbol: TraceSymbol.home, selected: isHomeSelected) {
                model.destination = .home
            }
            railIcon(title: "Settings", symbol: TraceSymbol.settings, selected: isSettingsSelected) {
                model.destination = .settings
            }

            Spacer(minLength: TraceSpace.md)

            if supervisor.isBusy {
                ProgressView()
                    .controlSize(.small)
                    .accessibilityLabel(supervisor.pendingPermission != nil ? "Needs your answer" : "Agent working")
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
            .buttonStyle(.plain)
            .disabled(store.projects.isEmpty || supervisor.isBusy)
            .accessibilityLabel("Run")

            askChatButton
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
