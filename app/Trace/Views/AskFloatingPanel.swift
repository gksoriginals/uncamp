import SwiftUI

/// Corner mini-chat for Ask Trace — composer open, floats over the current surface.
struct AskFloatingPanel: View {
    @ObservedObject var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            AskTraceView(
                model: model,
                initialProjectId: model.askProjectId,
                initialItemId: model.askItemId,
                compact: true,
                onClose: { model.closeAskPanel() }
            )
            .id(AskPanelIdentity(projectId: model.askProjectId, itemId: model.askItemId))
        }
        .frame(width: 380, height: 520)
        .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
        .background(TracePanelSurface(elevated: true, radius: 14)
            .shadow(color: TraceColor.glow.opacity(0.2), radius: 24, y: 6))
        .accessibilityElement(children: .contain)
        .accessibilityLabel("Ask Trace")
    }
}

private struct AskPanelIdentity: Hashable {
    let projectId: String?
    let itemId: String?
}
