import SwiftUI
import AppKit

/// Merges the system title bar into Trace chrome: traffic lights sit over the canvas,
/// with no separate black title strip.
struct UnifiedTitleBar: ViewModifier {
    func body(content: Content) -> some View {
        content
            .background(WindowChromeConfigurator())
    }
}

extension View {
    func unifiedTitleBar() -> some View {
        modifier(UnifiedTitleBar())
    }
}

private struct WindowChromeConfigurator: NSViewRepresentable {
    func makeNSView(context: Context) -> NSView {
        let view = NSView(frame: .zero)
        view.isHidden = true
        DispatchQueue.main.async { Self.apply(to: view.window) }
        return view
    }

    func updateNSView(_ nsView: NSView, context: Context) {
        DispatchQueue.main.async { Self.apply(to: nsView.window) }
    }

    private static func apply(to window: NSWindow?) {
        guard let window else { return }
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.styleMask.insert(.fullSizeContentView)
        window.isMovableByWindowBackground = true
        window.toolbar = nil
        // Transparent title bars otherwise fall back to a black system strip.
        window.appearance = NSAppearance(named: .darkAqua)
        window.backgroundColor = NSColor(TraceColor.canvas)
    }
}
