import SwiftUI
import AppKit

/// Merges the system title bar into Trace chrome: traffic lights sit over the canvas,
/// with no separate title strip, adapting to light and dark mode.
struct UnifiedTitleBar: ViewModifier {
    var mode: AppearanceMode = .system

    func body(content: Content) -> some View {
        content
            .background(WindowChromeConfigurator(mode: mode))
    }
}

extension View {
    func unifiedTitleBar(mode: AppearanceMode = .system) -> some View {
        modifier(UnifiedTitleBar(mode: mode))
    }
}

private struct WindowChromeConfigurator: NSViewRepresentable {
    var mode: AppearanceMode

    func makeNSView(context: Context) -> NSView {
        let view = NSView(frame: .zero)
        view.isHidden = true
        DispatchQueue.main.async { Self.apply(to: view.window, mode: mode) }
        return view
    }

    func updateNSView(_ nsView: NSView, context: Context) {
        DispatchQueue.main.async { Self.apply(to: nsView.window, mode: mode) }
    }

    private static func apply(to window: NSWindow?, mode: AppearanceMode) {
        guard let window else { return }
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent = true
        window.styleMask.insert(.fullSizeContentView)
        window.isMovableByWindowBackground = true
        window.toolbar = nil

        switch mode {
        case .system:
            window.appearance = nil
        case .light:
            window.appearance = NSAppearance(named: .aqua)
        case .dark:
            window.appearance = NSAppearance(named: .darkAqua)
        }
        window.backgroundColor = NSColor(name: nil) { appearance in
            let match = appearance.bestMatch(from: [.darkAqua, .aqua])
            return match == .darkAqua ? NSColor(hex: "0E1013") : NSColor(hex: "F8F9FA")
        }
    }
}
